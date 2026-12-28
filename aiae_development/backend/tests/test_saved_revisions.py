"""Verify that a saved artifact can be edited without a replacement generation."""

import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.structured_response import validation_summary
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.data_design.generation import _revise_design
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.revisions import (
    MappingRevision,
    SourceCatalogRevision,
    UnchangedInventoryError,
    apply_inventory_revision,
)
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureCellEdit,
    InvalidFixtureRevisionError,
    SyntheticDatasetRevision,
    apply_fixture_revision,
)
from core.v1.services.lifecycle.evidence_service import comments_since_artifact
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_revision import (
    StoryRevision,
    revise_stories,
    saved_stories,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.delivery_stage_results import dataset
from tests.test_data_design_lifecycle import data_sources_result, mapping_result


def request_for(base, category):
    prior = AISource(
        uuid4(), "prior.json", category, "application/json", base.model_dump_json()
    )
    return AIRequest(
        "Revise",
        (AIMessage("user", "Apply the change."),),
        (prior,),
        type(base),
        "fake",
        "v1",
        "low",
    )


class SavedRevisionTests(unittest.IsolatedAsyncioTestCase):
    async def test_saved_dataset_uses_one_cell_edit_and_reuses_the_result(self):
        before = dataset()
        provider = AsyncMock()
        request = request_for(before, "prior_synthetic_dataset")
        edit = SyntheticDatasetRevision(
            dataset_sha256=hashlib.sha256(
                before.model_dump_json().encode()
            ).hexdigest(),
            cell_edits=[
                FixtureCellEdit(
                    entity_id="ENT-002", row=1, column="name", value="Updated"
                )
            ],
        )
        provider.generate.return_value = _agent_result(edit, "edit")
        storage = MemoryArtifactStorage()
        checks = []
        for _ in range(2):
            result = await reviewed_draft(
                provider,
                request,
                checks.append,
                None,
                [],
                None,
                storage,
                stage="synthetic_data",
                review_messages=request.messages,
            )
            self.assertEqual(result.tables[1].rows[0][2], "Updated")
            self.assertEqual(result.tables[1].rows[1:], before.tables[1].rows[1:])
        provider.generate.assert_awaited_once()
        sent = provider.generate.call_args.args[0]
        self.assertIs(sent.response_schema, SyntheticDatasetRevision)
        self.assertFalse(sent.sources)
        self.assertEqual(len(checks), 2)
        self.assertEqual(before.tables[1].rows[0][2], "Product 1")

    def test_retired_fixtures_cannot_be_removed_and_replaced_together(self):
        old = dataset()
        edit = SyntheticDatasetRevision(
            dataset_sha256=hashlib.sha256(old.model_dump_json().encode()).hexdigest(),
            remove_test_ids=["TC-001"],
            scenario_coverage=old.scenario_coverage,
        )
        with self.assertRaises(InvalidFixtureRevisionError):
            apply_fixture_revision(old, edit)
        self.assertEqual(len(old.scenario_coverage), 1)

    async def test_unchanged_generated_dataset_is_checked_without_generation(self):
        prior = dataset()
        provider = AsyncMock()
        checks = []
        result = await reviewed_draft(
            provider,
            request_for(prior, "prior_synthetic_dataset"),
            checks.append,
            None,
            [],
            None,
            stage="synthetic_data",
        )
        self.assertEqual(checks, [prior])
        self.assertEqual(result, prior)
        provider.generate.assert_not_called()

    async def test_catalog_patch_retains_fields_and_rejects_invalid_operations(self):
        old = data_sources_result().output
        provider = AsyncMock()
        change = SourceCatalogRevision(unresolved_questions=["Which timezone?"])
        provider.generate.return_value = _agent_result(change, "patch")
        result = await _revise_design(provider, request_for(old, "catalog"), old, False)
        self.assertIs(
            provider.generate.call_args.args[0].response_schema, SourceCatalogRevision
        )
        self.assertEqual(result.output.sources, old.sources)
        self.assertEqual(result.output.unresolved_questions, ["Which timezone?"])
        for invalid in (
            SourceCatalogRevision(remove_source_ids=["SRC-999"]),
            SourceCatalogRevision(sources=[old.sources[0]] * 2),
            SourceCatalogRevision(
                sources=old.sources, remove_source_ids=[old.sources[0].source_id]
            ),
        ):
            with self.assertRaises(DataDesignValidationError):
                apply_inventory_revision(old, invalid)

    def test_unchanged_inventory_blocks_review_with_stage_specific_feedback(self):
        catalog = data_sources_result().output
        mapping = mapping_result().output
        for base, edits, stage, location, hint in (
            (
                catalog,
                [
                    SourceCatalogRevision(),
                    SourceCatalogRevision(sources=catalog.sources),
                ],
                "Data Sources",
                "data_source_catalog",
                "non_data_requirements",
            ),
            (
                mapping,
                [MappingRevision(), MappingRevision(mappings=mapping.mappings)],
                "Field Mapping",
                "data_mapping_feasibility",
                "mapping ID",
            ),
        ):
            for edit in edits:
                with self.subTest(stage=stage, fields=edit.model_fields_set):
                    with self.assertRaises(UnchangedInventoryError) as caught:
                        apply_inventory_revision(base, edit)
                    error = caught.exception
                    self.assertEqual(error.validation_locations, (location,))
                    self.assertIn(hint, error.detail)
                    self.assertEqual(
                        validation_summary(error),
                        f"{stage} received a correction that made no changes. "
                        "The draft has not passed review. Retry this step.",
                    )

    def test_mapping_patch_keeps_unmentioned_links_and_validates_required_rows(self):
        old = mapping_result().output
        patch = MappingRevision(
            mappings=[
                old.mappings[0].model_copy(update={"transformation": "Copy consent."})
            ]
        )
        merged = apply_inventory_revision(old, patch)
        self.assertEqual(merged.feature_feasibility, old.feature_feasibility)
        self.assertEqual(merged.target_entities, old.target_entities)
        self.assertNotEqual(merged.mappings[0], old.mappings[0])
        with self.assertRaises(DataDesignValidationError):
            apply_inventory_revision(
                old, MappingRevision(remove_requirement_ids=["REQ-001"])
            )

    def test_context_restores_citations_and_rejects_unrecognized_content(self):
        first, second = uuid4(), uuid4()
        refs = " ".join(
            markdown_reference(f"Rule_[{i}] | {key}")
            for i, key in enumerate((first, second))
        )
        text = (
            f"# Context Package\n\n## Rules\n\n- **Supported:** Keep consent. {refs}"
            "\n\n## Source register\n"
        )
        saved = saved_package(text)
        self.assertEqual(
            saved.sections[0].statements[0].source_references, [str(first), str(second)]
        )
        self.assertIsNone(
            saved_package(
                text.replace("Keep consent.", "Keep consent.\nUnexpected content")
            )
        )

    async def test_question_only_story_patch_is_lossless_across_context_refresh(self):
        key = uuid4()
        original = requirements_result(key).output
        original.open_questions = ["What is the time limit?"]
        evidence = SimpleNamespace(
            artifact_id=key, source=SimpleNamespace(display_name="context.md")
        )
        markdown = RequirementsRenderer.requirements(original, evidence).markdown
        evidence.prior = SimpleNamespace(source=SimpleNamespace(content=markdown))
        evidence.artifact_id = uuid4()
        base = saved_stories(evidence)
        self.assertIsNotNone(base)
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            StoryRevision(open_questions=[]), "patch"
        )
        request = request_for(original, "prior_requirement_baseline")
        updated = await revise_stories(provider, request, base, request.messages, "")
        self.assertEqual(updated.output.open_questions, [])
        self.assertEqual(updated.output.requirements, base.requirements)
        self.assertEqual(base.open_questions, original.open_questions)
        self.assertFalse(provider.generate.call_args.args[0].sources)
        evidence.prior.source.content = markdown.replace(
            "## Assumptions", "Manual note\n## Assumptions"
        )
        self.assertIsNone(saved_stories(evidence))

    async def test_new_comments_only_with_known_execution_boundary(self):
        session = AsyncMock()
        comments = tuple(SimpleNamespace(sequence_no=i) for i in (1, 3, 6))
        session.scalar.return_value = 3
        self.assertEqual(
            await comments_since_artifact(session, uuid4(), uuid4(), comments),
            comments[2:],
        )
        session.scalar.return_value = None
        self.assertEqual(
            await comments_since_artifact(session, uuid4(), uuid4(), comments), comments
        )
