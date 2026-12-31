"""Exercise a final reviewer rejection after every local mapping check succeeds."""

import hashlib
import json
import unittest
from collections import Counter
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    compact_flow_sources,
    compact_mapping_sources,
)
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
    _edit_context,
    _local_mapping_fix,
    _mapping_repair,
    _mapping_review,
    _revise_design,
    _simple_catalog,
    _simple_mapping,
    _start_revision,
)
from core.v1.services.data_design.mapping_repair import (
    MappingRepair,
    TargetFieldsPatch,
    mapping_group_sources,
    mapping_scope,
)
from core.v1.services.data_design.mapping_review import (
    _binding_consumers,
    can_review_groups,
    local_mapping_edit,
    record_mapping_review,
    review_mapping,
    selected_mapping_scope,
)
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.revisions import MappingRevision
from core.v1.services.data_design.schemas import (
    MappingFeasibilityDesign,
    UnmappedSourceField,
)
from core.v1.services.data_design.specs import MAPPING_SPEC
from core.v1.services.requirements.baseline_contract import compact_scenario_rows
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import data_sources_result, mapping_result
from utils.v1.enum import ArtifactClassification


def rejection(location):
    return QualityReviewError(
        ArtifactQualityReview.model_validate(
            {
                "coverage": [
                    {
                        "evidence": "Import references",
                        "status": "covered",
                        "candidate_location": "mappings",
                        "explanation": "Source rows present.",
                    }
                ],
                "decision_checks": [],
                "findings": [
                    {
                        "item_key": "REQ-001",
                        "location": location,
                        "issue": "The conversion loses the original reference.",
                        "evidence": "REQ-001 retains the original reference.",
                        "correction": "Keep the original reference.",
                        "severity": "material",
                        "confidence": "high",
                    }
                ],
            }
        )
    )


class ReviewRepairTests(unittest.IsolatedAsyncioTestCase):
    async def test_published_binding_review_scopes_only_an_exact_decision_snapshot(
        self,
    ):
        catalog = data_sources_result().output
        draft = mapping_result().output
        src, entity = catalog.sources[0], draft.target_entities[0]
        row, assessment = draft.mappings[0], draft.feature_feasibility[0]
        sibling = "independent_value"
        src.fields.append(
            src.fields[0].model_copy(
                update={"name": sibling, "source_references": ["REQ-002"]}
            )
        )
        entity.fields.append(entity.fields[0].model_copy(update={"name": sibling}))
        draft.mappings.append(
            row.model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "source_field": sibling,
                    "target_field": sibling,
                    "requirement_ids": ["REQ-002"],
                    "source_references": ["REQ-002"],
                }
            )
        )
        draft.feature_feasibility.append(
            assessment.model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            )
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Consent\nApply the customer choice.\n"
            "## REQ-002 Independent entry\n" + "Separate business rule. " * 80,
        )
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )

        def item(source):
            return EvidenceItem(
                source.artifact_id,
                uuid4(),
                hashlib.sha256(source.content.encode()).hexdigest(),
                source,
            )

        question = draft.unresolved_questions[0]
        decision = AIMessage(
            "user",
            "Approved consent policy",
            decision_records=(("Q1", question, "Explicit permission"),),
        )
        initial = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "first",
            (item(baseline), item(supplied)),
            None,
            (),
            None,
            decision_messages=(decision,),
            catalog_answers=((question, "Explicit permission"),),
        )
        required = {"REQ-001", "REQ-002"}
        storage = MemoryArtifactStorage()
        writes, reviews = [], []
        edit = MappingRevision(
            mappings=[
                row.model_copy(
                    update={
                        "null_handling": "Hold contact until permission is recorded."
                    }
                )
            ]
        )

        async def generate(req):
            writes.append(req)
            return _agent_result(
                edit if req.response_schema is MappingRevision else draft, "g"
            )

        async def review(provider, req, candidate, **opts):
            reviews.append((req, opts))
            return _agent_result(candidate, "r")

        provider = SimpleNamespace(generate=generate)

        async def run(evidence):
            return await DataDesignGenerationService._draft(
                provider,
                _design_request(MAPPING_SPEC, evidence, (), None),
                evidence,
                MAPPING_SPEC,
                required,
                (),
                None,
                None,
                storage=storage,
            )

        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            side_effect=review,
        ):
            _, first = await run(initial)
            self.assertEqual(reviews[-1][1]["required_coverage_ids"], required)
            prior = item(
                AISource(
                    uuid4(),
                    "mapping.json",
                    "data_mapping_feasibility",
                    "application/json",
                    first.structured_json,
                )
            )
            selected = AIMessage(
                "user", "Clarify missing values.", revision_target=row.mapping_id
            )
            revision = replace(
                initial, prior=prior, prior_reviewed=True, review_messages=(selected,)
            )
            await run(revision)
            self.assertNotIn("review_rows", reviews[-1][1])
            await record_mapping_review(
                storage,
                prior.artifact_id,
                first.mapping_review_binding,
                prior.checksum_sha256,
            )
            count = len(writes), len(reviews)
            result, published = await run(revision)
            self.assertEqual((len(writes), len(reviews)), (count[0] + 1, count[1] + 1))
            self.assertEqual(
                published.mapping_review_binding, first.mapping_review_binding
            )
            self.assertEqual(result.output.mappings[1], draft.mappings[1])
            req, opts = reviews[-1]
            self.assertEqual(opts["required_coverage_ids"], {"REQ-001"})
            self.assertEqual(opts["review_rows"]["mappings"], {0})
            for scoped in (writes[-1], req):
                self.assertIn(decision, scoped.messages)
                self.assertNotIn("Independent entry", scoped.sources[0].content)
                self.assertLess(len(scoped.sources[0].content), len(baseline.content))
            changed_decisions = replace(
                revision,
                decision_messages=(replace(decision, text="New approved decision"),),
            )
            variants = (
                changed_decisions,
                replace(
                    revision,
                    inputs=(
                        replace(initial.inputs[0], object_id=uuid4()),
                        initial.inputs[1],
                    ),
                ),
                replace(
                    revision,
                    inputs=(
                        replace(
                            initial.inputs[0],
                            source=replace(
                                baseline, content=baseline.content + "another condition"
                            ),
                        ),
                        initial.inputs[1],
                    ),
                ),
                replace(
                    revision,
                    prior=replace(
                        prior,
                        source=replace(
                            prior.source, content=prior.source.content + " "
                        ),
                    ),
                ),
                replace(revision, prior_reviewed=False),
                replace(
                    revision,
                    review_messages=(
                        selected,
                        replace(selected, revision_target="MAP-002"),
                    ),
                ),
            )
            for variant in variants:
                await run(variant)
                self.assertNotIn("review_rows", reviews[-1][1])
                self.assertIn("Independent entry", writes[-1].sources[0].content)
            with patch.object(
                gemini_config, "GEMINI_REVIEW_MODEL", "different-review-model"
            ):
                await run(revision)
                self.assertNotIn("review_rows", reviews[-1][1])
            edit.design_rationale = "Global policy was updated."
            await run(revision)
            self.assertNotIn("review_rows", reviews[-1][1])
            edit.design_rationale = None
            edit.unresolved_questions = []
            broad = replace(
                changed_decisions,
                review_messages=(
                    AIMessage("user", "Remove the answered consent question."),
                ),
            )
            await run(broad)
            self.assertNotIn("review_rows", reviews[-1][1])
            await run(replace(broad, decision_messages=initial.decision_messages))
            self.assertEqual(reviews[-1][1]["required_coverage_ids"], {"REQ-001"})

        shared = draft.model_copy(deep=True)
        shared.mappings[1].source_field = row.source_field
        self.assertIsNone(
            selected_mapping_scope(
                shared,
                row.mapping_id,
                _design_request(MAPPING_SPEC, initial, (), None),
                catalog,
                required,
            )
        )
        rebound = draft.model_copy(deep=True)
        rebound.mappings[0].target_field = sibling
        self.assertFalse(local_mapping_edit(draft, rebound, row.mapping_id))

    async def test_selected_binding_patch_excludes_unrelated_rows_and_preserves_them(
        self,
    ):
        draft = mapping_result().output
        row = draft.mappings[0]
        sibling = row.model_copy(
            update={
                "mapping_id": "MAP-002",
                "source_field": "sibling_field",
                "target_field": "sibling_field",
            }
        )
        draft.mappings.append(sibling)
        request = AIRequest(
            "Map", (), (), MappingFeasibilityDesign, "fake", "v1", "medium"
        )
        message = AIMessage(
            "user", "Clarify missing values.", revision_target="MAP-001"
        )
        evidence = SimpleNamespace(
            review_messages=(message,), generation_messages=(message,)
        )
        patch_request, _, _ = _start_revision(
            request, evidence, draft, {"REQ-001"}, False
        )
        self.assertEqual(patch_request.revision_binding, ("mapping", "MAP-001"))
        self.assertNotIn("sibling_field", patch_request.messages[-2].text)
        change = row.model_copy(
            update={"null_handling": "Hold contact if permission is missing."}
        )

        async def generate(request):
            return _agent_result(MappingRevision(mappings=[change]), "m")

        output = await _revise_design(
            SimpleNamespace(generate=generate), patch_request, draft, False
        )
        self.assertEqual(output.output.mappings, [change, sibling])
        with self.assertRaises(DataDesignValidationError):
            MappingRevision(remove_mapping_ids=["MAP-002"]).require_selected_row(
                draft, "MAP-001"
            )
        MappingRevision(remove_mapping_ids=["MAP-001"]).require_selected_row(
            draft, "MAP-001"
        )
        evidence.review_messages += (AIMessage("user", "Review all bindings."),)
        broad, _, _ = _start_revision(request, evidence, draft, {"REQ-001"}, False)
        self.assertIn("sibling_field", broad.messages[-2].text)

    def test_group_keeps_direct_scenarios_and_prerequisite_outcomes(self):
        story = (
            "## REQ-001 · First\n- **Type:** functional\n- Keep REQ-002.\n"
            "### Acceptance scenarios\n### REQ-001-SC-01 · Positive · Save\n\n"
            "- **Coverage status:** specified\n- **Coverage rationale:** Verify.\n"
            "- **Given:** First record\n- **When:** Save\n- **Then:** Stored\n"
        )
        linked = (
            story.replace("REQ-001", "REQ-002")
            .replace("First record", "A separate record is selected for inspection.")
            .replace("Stored", "Validated")
        )
        raw = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n" + story + linked,
        )
        original = compact_scenario_rows(raw, keep_headings=True)
        catalog = data_sources_result().output
        catalog.unresolved_questions.clear()
        args = ((original,), {"REQ-001"}, {"REQ-001", "REQ-002"}, catalog)
        (scoped,) = mapping_group_sources(*args, original=raw)
        self.assertIn("First record", scoped.content)
        self.assertIn("Validated", scoped.content)
        self.assertNotIn("separate record", scoped.content)
        self.assertIn("separate record", original.content)
        stale = replace(raw, content=raw.content.replace("Validated", "Changed"))
        self.assertEqual(mapping_group_sources(*args, original=stale), (original,))
        catalog.unresolved_questions.append("Which record is valid?")
        self.assertEqual(mapping_group_sources(*args, original=raw), (original,))

    def test_selected_binding_tracks_transitive_join_consumers_and_ambiguous_joins(
        self,
    ):
        mapping = mapping_result().output
        root = mapping.mappings[0]
        dependent = root.model_copy(
            update={"mapping_id": "MAP-002", "target_field": "joined"}
        )
        indirect = root.model_copy(
            update={
                "mapping_id": "MAP-003",
                "source_field": "variant",
                "target_field": "bucket",
                "transformation": "Use MAP-002.",
            }
        )
        unrelated = root.model_copy(
            update={
                "mapping_id": "MAP-004",
                "source_field": "other",
                "target_field": "other",
            }
        )
        mapping.mappings = [root, dependent, indirect, unrelated]
        self.assertEqual(
            _binding_consumers(mapping, root.mapping_id),
            {"MAP-001", "MAP-002", "MAP-003"},
        )
        indirect.transformation = "Lookup the corresponding consumer."
        self.assertIsNone(_binding_consumers(mapping, root.mapping_id))

    def test_mixed_groups_require_disjoint_owners_and_retain_shared_evidence(self):
        catalog = data_sources_result().output
        catalog.unresolved_questions.clear()
        source = catalog.sources[0]
        catalog.sources.append(
            source.model_copy(
                update={"source_id": "SRC-002", "origin": "application_created"}
            )
        )
        draft = mapping_result().output
        draft.unresolved_questions.clear()
        draft.target_entities.append(
            draft.target_entities[0].model_copy(update={"entity_id": "ENT-002"})
        )
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "source_id": "SRC-002",
                    "target_entity_id": "ENT-002",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            )
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 · First\n## REQ-002 · Second\n",
        )
        context = replace(
            baseline,
            artifact_id=uuid4(),
            category="context_package",
            content=(
                "# Context Package\n\n## REQ-001 One\n\n"
                "- **Supported:** REQ-001 first. [source 1]\n\n"
                "## REQ-002 Two\n\n- **Supported:** REQ-002 second. [source 1]\n\n"
                "## Shared\n\n- **Supported:** Shared rule. [source 1]\n\n"
                f"## Source register\n- Source: [source 1] [input.md | {uuid4()}]"
            ),
        )
        request = AIRequest(
            "Review",
            (),
            (baseline, context),
            MappingFeasibilityDesign,
            "fake",
            "v1",
            "low",
        )
        ids = {"REQ-001", "REQ-002"}
        self.assertTrue(can_review_groups(request, catalog, draft, ids))
        scoped = mapping_group_sources(request.sources, {"REQ-001"}, ids, catalog)
        self.assertNotIn("REQ-002", scoped[1].content)
        self.assertIn("Shared rule", scoped[1].content)
        self.assertIn("REQ-002", context.content)
        linked = replace(baseline, content=baseline.content + "Requires REQ-001.")
        self.assertFalse(
            can_review_groups(
                replace(request, sources=(linked, context)), catalog, draft, ids
            )
        )
        catalog.unresolved_questions.append("Who supplies the records?")
        self.assertFalse(can_review_groups(request, catalog, draft, ids))

    def test_wrapped_feasibility_location_requires_matching_owner(self):
        draft = mapping_result().output
        review = rejection("https://example.invalid/feature_feasibility/0").review
        patch = MappingRepair.from_review(draft, review)
        self.assertEqual(patch.feasibility_ids, {"REQ-001"})
        review.findings[0].item_key = "REQ-002"
        self.assertIsNone(MappingRepair.from_review(draft, review))
        review.findings[0].item_key = "REQ-001"
        review.findings[0].location = "https://example.invalid/feature_feasibility/3"
        self.assertIsNone(MappingRepair.from_review(draft, review))

    async def test_appended_binding_keeps_unrelated_review_and_rechecks_shared_rules(
        self,
    ):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        other = entity.model_copy(update={"entity_id": "ENT-002", "name": "History"})
        draft.target_entities.append(other)
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "target_entity_id": "ENT-002",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            )
        )
        catalog = data_sources_result().output
        source = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        request = AIRequest(
            "Review", (), (source,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        storage = MemoryArtifactStorage()
        calls = Counter()

        async def generate(sent):
            candidate = json.loads(sent.sources[-1].content)
            rows = [
                (i, row)
                for i, row in enumerate(candidate["feature_feasibility"])
                if row
            ]
            calls[rows[0][1]["requirement_id"] if len(rows) == 1 else "shared"] += 1
            self.assertEqual(sent.recovery, request.recovery and len(rows) > 1)
            self.assertEqual(
                any(
                    "This is the shared consistency pass." in m.text
                    for m in sent.messages
                ),
                len(rows) > 1,
            )
            self.assertIn("candidate_contract", {s.category for s in sent.sources})
            if len(rows) == 1:
                messages = "\n".join(m.text for m in sent.messages)
                for source_row in catalog.sources:
                    self.assertIn(source_row.source_id, messages)
                    for field in source_row.fields:
                        self.assertTrue(
                            field.name in messages
                            or any(
                                field.name in src.content
                                for src in sent.sources
                                if src.category == "data_source_catalog"
                            )
                        )
                for target in draft.target_entities:
                    self.assertIn(target.entity_id, messages)
                    self.assertIn(target.name, messages)
                self.assertEqual(len([r for r in candidate["target_entities"] if r]), 1)
            review = ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=row["requirement_id"],
                        candidate_location=f"/feature_feasibility/{i}/feasible_scope",
                        candidate_quote=row["feasible_scope"],
                        status="covered",
                        explanation="Access is scoped.",
                    )
                    for i, row in rows
                ],
                decision_checks=[],
                findings=[],
            )
            return _agent_result(review, "review")

        async def run():
            reviewed = await review_mapping(
                SimpleNamespace(generate=generate),
                request,
                draft,
                catalog=catalog,
                required_coverage_ids={"REQ-001", "REQ-002"},
                focus="Check",
                storage=storage,
                enforce_source_inventory=False,
                require_candidate_quotes=True,
            )
            self.assertEqual(
                {r.evidence for r in reviewed.output.coverage}, {"REQ-001", "REQ-002"}
            )

        # Start the full consistency check immediately when reviews queue.
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            await run()
        self.assertIn("shared", list(calls)[:2])
        other.fields = [
            *other.fields,
            other.fields[0].model_copy(update={"name": "snapshot"}),
        ]
        draft.mappings.append(
            draft.mappings[1].model_copy(
                update={"mapping_id": "MAP-003", "target_field": "snapshot"}
            )
        )
        draft.feature_feasibility[1].mapping_ids.append("MAP-003")
        request = replace(request, recovery=True)
        await run()
        self.assertEqual(calls, {"REQ-001": 1, "REQ-002": 2, "shared": 2})
        calls.clear()
        draft.unresolved_questions.append("Who can read consent history?")
        await run()
        self.assertEqual(calls, {"REQ-001": 1, "REQ-002": 1, "shared": 1})

    async def test_shared_failure_blocks_parallel_mapping_reviews(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        request = AIRequest(
            "Review", (), (), MappingFeasibilityDesign, "fake", "test", "low"
        )
        owners = set()

        async def review(provider, request, candidate, **options):
            ids = options["required_coverage_ids"]
            if not ids:
                raise rejection("MAP-001")
            owners.update(ids)
            return replace(
                mapping_result(),
                output=rejection("MAP-001").review.model_copy(update={"findings": []}),
            )

        with (
            patch(
                "core.v1.services.data_design.mapping_review.review_artifact",
                side_effect=review,
            ),
            self.assertRaises(QualityReviewError) as caught,
        ):
            await review_mapping(
                SimpleNamespace(),
                request,
                draft,
                catalog=data_sources_result().output,
                required_coverage_ids={"REQ-001", "REQ-002"},
                focus="Check",
            )
        self.assertEqual(owners, {"REQ-001", "REQ-002"})
        self.assertEqual(len(caught.exception.review.findings), 1)

    def test_answer_only_rechecks_changed_bindings_and_consumers(self):
        draft = mapping_result().output
        draft.unresolved_questions = ["Which channel?"]
        original = draft.feature_feasibility[0]
        draft.feature_feasibility.extend(
            [
                original.model_copy(update={"requirement_id": "REQ-002"}),
                original.model_copy(
                    update={"requirement_id": "REQ-003", "mapping_ids": []}
                ),
            ]
        )
        updated = draft.model_copy(deep=True)
        updated.mappings[0].transformation = "Use the selected channel."
        updated.unresolved_questions = []
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 First\n## REQ-002 Second\n## REQ-003 Other\n",
        )
        repair = MappingRepair(
            draft,
            frozenset(),
            verified_ids=frozenset({"REQ-001", "REQ-002", "REQ-003"}),
            resolved_questions=frozenset({"which channel"}),
        )
        owners, _, rows = repair.review_scope(updated, (baseline,))
        self.assertEqual(owners, {"REQ-001", "REQ-002"})
        self.assertEqual(rows["feature_feasibility"], {0, 1})
        self.assertIsNone(
            replace(repair, resolved_questions=frozenset()).review_scope(
                updated, (baseline,)
            )
        )
        updated.unresolved_questions = ["Another question?"]
        self.assertIsNone(repair.review_scope(updated, (baseline,)))

    def test_shared_default_repair_includes_named_consumers(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={"mapping_id": "MAP-002", "source_field": "default_setting"}
            )
        )
        finding = rejection("mappings/0").review
        finding.findings[0].correction = "Apply MAP-002 when MAP-001 is absent."
        repair = MappingRepair.from_review(draft, finding)
        self.assertEqual(
            repair.fields, {(m.source_id, m.source_field) for m in draft.mappings}
        )

    def test_patch_review_retains_only_explicit_independent_passes(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "source_field": "region",
                    "target_field": "region",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
            )
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Consent\n### REQ-001-SC-01 Decision\n"
            "## REQ-002 Region\n## Assumptions\nShared rule",
        )
        request = AIRequest(
            "Map", (), (baseline,), MappingFeasibilityDesign, "fake", "test", "low"
        )
        options = {"focus": "Review", "required_coverage_ids": {"REQ-001", "REQ-002"}}
        review = rejection("MAP-001").review
        fixed = draft.model_copy(deep=True)
        fixed.mappings[0].transformation = "Preserve the original decision."
        uncertain = MappingRepair.from_review(draft, review)
        self.assertIsNone(uncertain.review_scope(fixed, request.sources))
        review.coverage[0].evidence = "REQ-002 region"
        repair = MappingRepair.from_review(draft, review)
        scoped, checks = _mapping_review(request, options, repair, fixed)
        self.assertEqual(checks["required_coverage_ids"], {"REQ-001"})
        self.assertEqual(
            checks["review_rows"], {"mappings": {0}, "feature_feasibility": {0}}
        )
        self.assertIn("REQ-001-SC-01", scoped.sources[0].content)
        self.assertIn("Shared rule", scoped.sources[0].content)
        self.assertNotIn("REQ-002", scoped.sources[0].content)
        self.assertIn("REQ-002", request.sources[0].content)
        self.assertNotIn("thinking_level", checks)
        verdict = draft.model_copy(deep=True)
        verdict.feature_feasibility[0].feasible_scope = "Only verified permissions."
        assessment = replace(repair, fields=frozenset(), target_fields=frozenset())
        _, local = _mapping_review(request, options, assessment, verdict)
        self.assertNotIn("thinking_level", local)
        _, explicit = _mapping_review(
            request, {**options, "thinking_level": "high"}, assessment, verdict
        )
        self.assertEqual(explicit["thinking_level"], "high")
        verdict.unresolved_questions = ["Which source is authoritative?"]
        _, broad = _mapping_review(request, options, assessment, verdict)
        self.assertEqual(broad, options)
        doc = AISource(uuid4(), "policy.pdf", "business_rules", "text/plain", "Rules")
        full = replace(request, sources=(*request.sources, doc))
        selected = replace(repair, supplemental_ids=frozenset())
        limited, _ = _mapping_review(full, options, selected, fixed)
        self.assertNotIn(doc, limited.sources)
        broader, _ = _mapping_review(
            full, options, replace(selected, verified_ids=frozenset()), fixed
        )
        self.assertEqual(broader, full)
        self.assertIsNone(repair.review_scope(fixed, ()))
        upstream = replace(
            baseline,
            content=baseline.content.replace("Consent", "Consent depends on REQ-002"),
        )
        self.assertEqual(
            mapping_scope((upstream,), {"REQ-001"}, options["required_coverage_ids"]),
            ({"REQ-001"}, (upstream,)),
        )
        for text in (
            "## REQ-001 Only one story",
            baseline.content.replace("Region", "Uses REQ-001"),
        ):
            self.assertEqual(
                mapping_scope(
                    (replace(baseline, content=text),),
                    {"REQ-001"},
                    options["required_coverage_ids"],
                )[0],
                options["required_coverage_ids"],
            )
        fixed.unresolved_questions.append("Which regions may be served?")
        self.assertIsNone(repair.review_scope(fixed, request.sources))
        with patch.object(gemini_config, "AIAE_MAPPING_SCOPED_REPAIR_ENABLED", True):
            next_repair = _mapping_repair(
                data_sources_result().output,
                _agent_result(fixed, "new"),
                rejection("MAP-001"),
                options["required_coverage_ids"],
                1,
                repair,
                request.sources,
            )
        self.assertFalse(next_repair.verified_ids)
        fixed.unresolved_questions.pop()
        fixed.mappings[0].target_field = "region"
        self.assertIsNone(repair.review_scope(fixed, request.sources))

    def test_citation_key_survives_removal_of_last_story(self):
        citation = f"[policy.pdf | {uuid4()}]"
        text = (
            f"## REQ-001 First\nKeep this {citation}\n"
            f"## REQ-002 Last\nSkip this {citation}\nAnother {citation}"
        )
        baseline = AISource(
            uuid4(), "requirements.md", "requirement_baseline", "text/markdown", text
        )
        compact = compact_mapping_sources((baseline,))
        _, (filtered,) = mapping_scope(compact, {"REQ-001"}, {"REQ-001", "REQ-002"})
        self.assertIn("Keep this [cite-1]", filtered.content)
        self.assertIn(f"[cite-1] = {citation}", filtered.content)
        self.assertNotIn("Skip this", filtered.content)
        self.assertEqual(baseline.content, text)

    def test_supplemental_evidence_requires_valid_selection(self):
        source = AISource(uuid4(), "notes", "source_document", "text/plain", "Notes")
        shared = replace(source, artifact_id=uuid4(), category="context_package")
        review = rejection("MAP-001").review
        for ids, expected in (
            (None, (shared, source)),
            (["unknown"], (shared, source)),
            ([], (shared,)),
            ([str(source.artifact_id)], (shared, source)),
        ):
            review.findings[0].repair_source_ids = ids
            repair = MappingRepair.from_review(mapping_result().output, review)
            self.assertEqual(repair.patch_sources((shared, source)), expected)

    def test_patch_filters_real_business_upload_categories(self):
        brd = AISource(uuid4(), "BRD", "business_requirements", "text/plain", "BRD")
        rules = replace(brd, artifact_id=uuid4(), category="business_rules")
        review = rejection("MAP-001").review
        review.findings[0].repair_source_ids = [str(rules.artifact_id)]
        repair = MappingRepair.from_review(mapping_result().output, review)
        self.assertEqual(repair.patch_sources((brd, rules)), (rules,))

    def test_light_review_requires_known_application_data_and_confirmed_bindings(self):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.origin = "application_created"
        source.creation_authority = "The application stores this record."
        source.fields[0].availability = "described"
        self.assertTrue(_simple_catalog(catalog, {"REQ-001"}))
        source.fields[0].availability = "unknown"
        self.assertFalse(_simple_catalog(catalog, {"REQ-001"}))
        draft = mapping_result().output
        draft.mappings[0].status = "confirmed"
        self.assertTrue(_simple_mapping(draft))
        draft.mappings[0].status = "suggested"
        self.assertFalse(_simple_mapping(draft))

    def test_locations_include_exclusions_and_multi_target_inputs_once(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={"mapping_id": "MAP-002", "target_field": "permission_history"}
            )
        )
        draft.unmapped_fields = [
            UnmappedSourceField(
                source_id="SRC-002",
                source_field="bounce_flag",
                reason="No current use.",
            )
        ]
        findings = [
            rejection("mappings -> MAP-001 and MAP-002").review.findings[0],
            rejection("$.unmapped_fields[0].reason").review.findings[0],
        ]
        repair = MappingRepair.from_findings(draft, findings)
        self.assertEqual(
            repair.fields, {("SRC-001", "consent_status"), ("SRC-002", "bounce_flag")}
        )
        findings.append(rejection("target_entities[0]").review.findings[0])
        self.assertIsNone(MappingRepair.from_findings(draft, findings))

    def test_missing_binding_uses_exact_inputs_or_falls_back(self):
        draft = mapping_result().output
        finding = rejection("mappings").review.findings[0]
        finding.correction = "Also map SRC-001.consent_status to the history."
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(repair.fields, {("SRC-001", "consent_status")})
        synthesized = finding.model_copy(
            update={
                "issue": "SRC-001 lacks a required binding.",
                "correction": "Resolve the gap.",
            }
        )
        self.assertEqual(
            MappingRepair.from_findings(draft, [synthesized]).fields, repair.fields
        )
        for extra in (" And SRC-001.unknown", " And SRC-999", " And REQ-999"):
            invalid = finding.model_copy(
                update={"correction": finding.correction + extra}
            )
            self.assertIsNone(MappingRepair.from_findings(draft, [invalid]))

    def test_synthesized_coverage_keeps_a_qualified_binding_local(self):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={"mapping_id": "MAP-002", "source_field": "survey_answers"}
            )
        )
        finding = rejection("/mappings").review.findings[0]
        finding.correction = "Resolve the missing binding."
        finding.issue = "MAP-002 copies SRC-001.survey_answers in raw form only."
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(repair.fields, {("SRC-001", "survey_answers")})
        finding.issue = "Missing SRC-001.unknown."
        self.assertIsNone(MappingRepair.from_findings(draft, [finding]))

    def test_repair_groups_explicit_sibling_edits_in_one_correction(self):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        first = entity.fields[0]
        entity.fields.extend(
            first.model_copy(update={"name": name}) for name in ("owner", "accepted_at")
        )
        finding = rejection(r"\/target_entities\/0\/fields\/0").review.findings[0]
        finding.correction = (
            "Change required to false on /target_entities/0/fields/0, "
            "/target_entities/0/fields/1 and /target_entities/0/fields/2."
        )
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(
            repair.target_fields, {(entity.entity_id, f.name) for f in entity.fields}
        )
        finding.correction = "See /target_entities/0/fields/1 for comparison."
        repair = MappingRepair.from_findings(draft, [finding])
        self.assertEqual(repair.target_fields, {(entity.entity_id, first.name)})

    async def run_repair(
        self,
        locations,
        enabled=True,
        patch_field=None,
        extra=False,
        questions=(),
        expect_full=False,
        invalid_assessment=None,
    ):
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.fields = [
            source.fields[0].model_copy(update={"name": f"ref_{i}"}) for i in range(75)
        ]
        sample = mapping_result().output
        assessments = []
        if extra:
            sample.feature_feasibility.append(
                sample.feature_feasibility[0].model_copy(
                    update={
                        "requirement_id": "REQ-002",
                        "mapping_ids": [],
                        "data_dependency": "none",
                        "data_dependency_rationale": "No data input.",
                        "status": "fully_feasible",
                        "additional_data_needed": [],
                    }
                )
            )
        entity = sample.target_entities[0]
        entity.fields = [
            entity.fields[0].model_copy(update={"name": field.name})
            for field in source.fields
        ]
        supplied = AISource(
            uuid4(),
            "catalog.json",
            "data_source_catalog",
            "application/json",
            catalog.model_dump_json(),
        )
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            (EvidenceItem(supplied.artifact_id, uuid4(), "hash", supplied),),
            None,
            (),
            None,
        )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 References\n## REQ-002 Independent story",
        )
        request = AIRequest(
            "Map",
            (),
            (baseline, supplied) if extra else (supplied,),
            MappingFeasibilityDesign,
            "fake",
            "test",
            "low",
        )
        counts = Counter()
        scopes = []
        reviewed = []

        async def generate(req):
            schema = req.response_schema
            counts[schema.__name__] += 1
            if schema.__name__ == "MappingPlan":
                output = schema(
                    target_entities=[entity], design_rationale="Preserve references."
                )
            elif schema.__name__ == "MappingRevision":
                row = reviewed[-1].mappings[0]
                output = schema(
                    mappings=[
                        row.model_copy(
                            update={"transformation": "Keep the original reference."}
                        )
                    ]
                )
            elif schema.__name__ == "TargetFieldsPatch":
                output = schema.model_validate(
                    {
                        "edits": [
                            {
                                "entity_id": entity.entity_id,
                                "field": {
                                    **entity.fields[0].model_dump(),
                                    "name": patch_field or "advisor_brief_priority",
                                    "business_meaning": "Revised field definition",
                                },
                            }
                        ],
                        "source_fields": [],
                    }
                )
            elif schema.__name__ == "MappingBatch":
                fields = json.loads(req.sources[-1].content)["sources"][0]["fields"]
                scopes.append([f["name"] for f in fields])
                output = schema(
                    mappings=[
                        sample.mappings[0].model_copy(
                            update={
                                "mapping_id": f"MAP-{i:03}",
                                "source_field": field["name"],
                                "target_field": field["name"],
                                "transformation": f"Conversion {len(reviewed)}",
                            }
                        )
                        for i, field in enumerate(fields, 1)
                    ],
                    unmapped_fields=[],
                )
            else:
                revision = schema.__name__ == "AssessmentRevision"
                if revision:
                    self.assertTrue(reviewed and expect_full)
                    self.assertIn("unchanged_ids", req.messages[-1].text)
                else:
                    self.assertEqual(schema.__name__, "MappingAssessment")
                text = req.messages[-1].text.split("Approved requirement IDs\n", 1)[1]
                ids = json.loads(text.splitlines()[0])
                assessments.append(set(ids))
                if not reviewed and len(assessments) == 1:
                    raw = req.messages[-1].text.split("Final mapping index\n", 1)[1]
                    packed = json.loads(raw)
                    decoded = [
                        dict(zip(packed["columns"], row, strict=True))
                        for row in packed["rows"]
                    ]
                    self.assertEqual(len(decoded), 75)
                    self.assertEqual(decoded[-1]["mapping_id"], "MAP-075")
                    self.assertIn("null_handling", decoded[0])
                    self.assertLess(
                        len(raw), len(json.dumps(decoded, separators=(",", ":")))
                    )
                output = schema(
                    **({"unchanged_ids": ["REQ-002"]} if revision else {}),
                    feature_feasibility=[
                        row
                        for row in sample.feature_feasibility
                        if row.requirement_id in ids
                        and not (revision and row.requirement_id == "REQ-002")
                    ],
                    unresolved_questions=list(questions) if not reviewed else ["New?"],
                )
                if invalid_assessment:
                    if len(assessments) == 1 and invalid_assessment == "missing":
                        output.feature_feasibility.pop(0)
                    elif len(assessments) == 1:
                        output.feature_feasibility[0] = output.feature_feasibility[
                            0
                        ].model_copy(update={"mapping_ids": ["MAP-999"]})
                    else:
                        self.assertEqual(ids, ["REQ-001"])
                        self.assertNotIn("REQ-002", req.sources[0].content)
                        self.assertIn(
                            "Missing" if invalid_assessment == "missing" else "MAP-999",
                            str(req.messages),
                        )
            return _agent_result(output, "x")

        async def review(provider, req, candidate, **kwargs):
            if (
                reviewed
                and extra
                and not expect_full
                and candidate.unresolved_questions == reviewed[0].unresolved_questions
            ):
                self.assertEqual(kwargs["required_coverage_ids"], {"REQ-001"})
                self.assertEqual(kwargs["review_rows"]["feature_feasibility"], {0})
                self.assertNotIn("REQ-002", req.sources[0].content)
            else:
                self.assertNotIn("review_rows", kwargs)
                self.assertEqual(
                    req, replace(request, sources=compact_flow_sources(request.sources))
                )
            self.assertEqual(len(candidate.mappings), 75)
            reviewed.append(candidate)
            if len(reviewed) <= len(locations):
                error = rejection(locations[len(reviewed) - 1])
                if extra and "review_rows" not in kwargs:
                    error.review.coverage[0].evidence = "REQ-002 Independent story"
                raise error
            return _agent_result(sample, "y")

        with (
            patch.object(gemini_config, "AIAE_MAPPING_SCOPED_REPAIR_ENABLED", enabled),
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                side_effect=review,
            ),
        ):
            result, _ = await DataDesignGenerationService._draft(
                SimpleNamespace(generate=generate),
                request,
                evidence,
                MAPPING_SPEC,
                {"REQ-001", "REQ-002"} if extra else {"REQ-001"},
                (),
                None,
                None,
            )
        if extra:
            all_ids = {"REQ-001", "REQ-002"}
            repeated = [all_ids if expect_full else {"REQ-001"}] * max(
                1, len(locations)
            )
            self.assertEqual(assessments, [all_ids, *repeated])
            self.assertIn(
                sample.feature_feasibility[1], reviewed[-1].feature_feasibility
            )
        self.assertEqual(len(reviewed), len(locations) + 1)
        self.assertEqual(result.output, reviewed[-1])
        return counts, scopes, reviewed

    async def test_invalid_batched_assessment_retries_only_bad_story_before_full_review(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(
            [], extra=True, invalid_assessment="unknown_id"
        )
        self.assertEqual((counts["MappingPlan"], len(scopes), len(reviewed)), (1, 2, 1))
        self.assertNotIn("MAP-999", reviewed[0].feature_feasibility[0].mapping_ids)

    async def test_missing_batched_assessment_retains_other_story(self):
        _, _, reviewed = await self.run_repair(
            [], extra=True, invalid_assessment="missing"
        )
        self.assertEqual(
            {f.requirement_id for f in reviewed[0].feature_feasibility},
            {"REQ-001", "REQ-002"},
        )

    async def test_changed_field_reassesses_only_its_feasibility_owner(self):
        await self.run_repair(["mappings[67] (MAP-068)"], extra=True)

    async def test_second_local_repair_retains_independent_verified_story(self):
        await self.run_repair(
            ["/mappings/67", "/mappings/66"], extra=True, questions=["New?"]
        )

    async def test_unrelated_questions_survive_scoped_reassessment(self):
        _, _, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"],
            patch_field="ref_67",
            extra=True,
            questions=["Previous?", "New?"],
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["Previous?", "New?"])

    async def test_review_of_question_allows_replacing_it(self):
        _, _, reviewed = await self.run_repair(
            ["/unresolved_questions/0"],
            extra=True,
            questions=["Obsolete?"],
            expect_full=True,
        )
        self.assertEqual(reviewed[-1].unresolved_questions, ["New?"])

    def test_generated_field_requires_verified_owners_and_reopens_dependents(self):
        draft = mapping_result().output
        entity = draft.target_entities[0]
        for owner in ("REQ-002", "REQ-003"):
            draft.feature_feasibility.append(
                draft.feature_feasibility[0].model_copy(
                    update={"requirement_id": owner}
                )
            )
        baseline = AISource(
            uuid4(),
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Batch\n## REQ-002 Needs REQ-001\n## REQ-003 Unrelated",
        )
        review = rejection("/target_entities/0/fields").review
        review.findings[
            0
        ].correction = (
            f"Add an application-created batch_id field to {entity.entity_id}."
        )
        review.coverage[0].evidence = "REQ-001"
        review.coverage[0].status = "missing"
        review.coverage[0].candidate_location = review.findings[0].location
        for i, row in enumerate(draft.feature_feasibility[1:], start=1):
            path = f"/feature_feasibility/{i}/feasible_scope"
            review.coverage.append(
                review.coverage[0].model_copy(
                    update={
                        "evidence": row.requirement_id,
                        "status": "covered",
                        "candidate_location": path,
                        "candidate_quote": row.feasible_scope,
                    }
                )
            )
        repair = MappingRepair.from_review(draft, review)
        self.assertTrue(repair.simple_target_addition)
        edited = draft.model_copy(deep=True)
        edited.target_entities[0].fields.append(
            entity.fields[0].model_copy(
                update={
                    "name": "batch_id",
                    "business_meaning": "Application-created batch identifier.",
                }
            )
        )
        owners, sources, rows = repair.review_scope(edited, (baseline,))
        self.assertEqual(owners, {"REQ-001", "REQ-002"})
        self.assertEqual(rows["target_entities"], {0})
        self.assertEqual(rows["feature_feasibility"], {0, 1})
        self.assertNotIn("REQ-003", sources[0].content)
        self.assertIsNone(
            repair.review_scope(
                edited,
                (
                    replace(
                        baseline,
                        content=baseline.content.replace("Unrelated", "Uses batch_id"),
                    ),
                ),
            )
        )
        for stale in ("wrong quote", None):
            review.coverage[-1].candidate_quote = stale
            unsafe = MappingRepair.from_review(draft, review)
            self.assertFalse(unsafe.simple_target_addition)
            self.assertIsNone(unsafe.review_scope(edited, (baseline,)))
        edited.target_entities[0].fields[0].business_meaning = "Revised"
        self.assertIsNone(repair.review_scope(edited, (baseline,)))

    async def test_new_unbound_field_cannot_borrow_neighboring_dependencies(self):
        await self.run_repair(
            ["/target_entities/0/fields"], extra=True, expect_full=True
        )

    def test_include_review_owner_even_if_missing_from_binding(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        finding = rejection("MAP-001").review.findings[0]
        finding.item_key = "REQ-002"
        self.assertEqual(
            MappingRepair.from_findings(draft, [finding]).feasibility_ids, {"REQ-002"}
        )
        finding.item_key = None
        self.assertTrue(MappingRepair.from_findings(draft, [finding]).whole_assessment)

    async def test_repair_changes_only_the_cited_input_then_reassesses_and_reviews_all(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["mappings[67] (MAP-068)"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 3)
        self.assertEqual(scopes[-1], ["ref_67"])
        changed = [
            a.mapping_id
            for a, b in zip(reviewed[0].mappings, reviewed[1].mappings, strict=True)
            if a != b
        ]
        self.assertEqual(changed, ["MAP-068"])

    async def test_nested_limitation_keeps_all_completed_groups(self):
        counts, scopes, _ = await self.run_repair(
            ["/feature_feasibility/0/limitations/0"], extra=True
        )
        self.assertEqual((counts["MappingPlan"], len(scopes)), (1, 2))

    def test_nested_references_require_an_existing_list_item(self):
        draft = mapping_result().output
        for path in (
            "$.feature_feasibility[0].additional_data_needed[0]",
            "#/feature_feasibility/0/mapping_ids/0",
            "/mappings/0/requirement_ids/0",
        ):
            with self.subTest(path=path):
                self.assertIsNotNone(
                    MappingRepair.from_review(draft, rejection(path).review)
                )
        for path in (
            "/feature_feasibility/0/limitations/1",
            "/mappings/0/status/0",
            "/mappings/0/source_references/-1",
            "/feature_feasibility/0/limits/0",
        ):
            with self.subTest(path=path):
                self.assertIsNone(
                    MappingRepair.from_review(draft, rejection(path).review)
                )

    def test_supplementary_failed_coverage_preserves_verified_neighbors(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        review = rejection("/feature_feasibility/0").review
        review.coverage[0].evidence = "REQ-002 unrelated"
        path = "/feature_feasibility/0/limitations/0"
        evidence = "REQ-001 missing restriction"
        review.coverage.append(
            review.coverage[0].model_copy(
                update={
                    "candidate_location": path,
                    "evidence": evidence,
                    "status": "missing",
                }
            )
        )
        review.findings.append(
            review.findings[0].model_copy(
                update={"location": path, "evidence": evidence, "item_key": None}
            )
        )
        repair = MappingRepair.from_review(draft, review)
        self.assertFalse(repair.whole_assessment)
        self.assertEqual(repair.verified_ids, {"REQ-002"})
        self.assertEqual(repair.feasibility_ids, {"REQ-001"})
        self.assertIsNone(review.findings[-1].item_key)
        self.assertTrue(_local_mapping_fix(repair, QualityReviewError(review), False))
        review.findings[0].severity = "blocker"
        self.assertFalse(_local_mapping_fix(repair, QualityReviewError(review), False))
        review.findings[-1].evidence = "Unrelated"
        self.assertTrue(MappingRepair.from_review(draft, review).whole_assessment)

    def test_conflict_summary_needs_matching_owner_and_full_recheck(self):
        draft = mapping_result().output
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002"}
            )
        )
        review = rejection("/feature_feasibility/0").review
        review.coverage[0].evidence = "REQ-002 has no consent."
        review.findings[
            0
        ].issue = (
            "REQ-001 treats ENT-001.consent_status as available, contrary to REQ-002."
        )
        row = review.coverage[0].model_copy(
            update=dict(
                status="conflict",
                evidence="Current recipient required before delivery.",
                candidate_location="ref",
                explanation="REQ-002 and REQ-001 conflict on ENT-001.consent_status.",
            )
        )
        review.coverage.append(row)
        review.findings.append(
            review.findings[0].model_copy(
                update=dict(
                    item_key=None,
                    location="ref",
                    issue=row.explanation,
                    evidence=row.evidence,
                    correction=row.coverage_correction,
                )
            )
        )
        snapshot = review.model_dump_json()
        repair = MappingRepair.from_review(draft, review)
        self.assertEqual(repair.feasibility_ids, {"REQ-001"})
        self.assertEqual(repair.verified_ids, {"REQ-002"})
        self.assertFalse(repair.whole_assessment)
        self.assertFalse(repair.fields or repair.target_fields)
        self.assertEqual(review.model_dump_json(), snapshot)
        baseline = AISource(
            uuid4(),
            "r.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 Delivery\n## REQ-002 Consent",
        )
        fixed = draft.model_copy(deep=True)
        fixed.feature_feasibility[0].feasible_scope = "Consent required."
        self.assertIsNone(repair.review_scope(fixed, (baseline,)))
        scoped = replace(repair, recheck_shared=False)
        self.assertEqual(scoped.review_scope(fixed, (baseline,))[0], {"REQ-001"})
        for index, change in (
            (0, dict(location="/feature_feasibility/1")),
            (0, dict(issue="REQ-001 and REQ-002 disagree about ENT-001.phone.")),
            (0, dict(issue="REQ-001 contradicts ENT-001.consent_status.")),
            (0, dict(correction="Reassign MAP-001 to a different source.")),
            (1, dict(correction="Also add the missing source.")),
        ):
            with self.subTest(index=index, change=change):
                different = review.model_copy(deep=True)
                different.findings[index] = different.findings[index].model_copy(
                    update=change
                )
                self.assertIsNone(MappingRepair.from_review(draft, different))
        review.findings.append(rejection("/mappings/0").review.findings[0])
        self.assertIsNone(MappingRepair.from_review(draft, review))

    async def test_assessment_finding_reuses_all_field_bindings(self):
        counts, scopes, _ = await self.run_repair(["feature_feasibility[0]"])
        self.assertEqual(
            (counts["MappingPlan"], len(scopes), counts["MappingAssessment"]), (1, 2, 2)
        )

    async def test_missing_target_field_is_patched_without_rebuilding_mapping_groups(
        self,
    ):
        counts, scopes, reviewed = await self.run_repair(["/target_entities/0/fields"])
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(counts["MappingAssessment"], 2)
        self.assertEqual(len(scopes), 2)
        before, after = reviewed
        self.assertEqual(before.mappings, after.mappings)
        self.assertEqual(
            before.target_entities[0],
            after.target_entities[0].model_copy(
                update={"fields": after.target_entities[0].fields[:-1]}
            ),
        )
        self.assertEqual(
            after.target_entities[0].fields[-1].name, "advisor_brief_priority"
        )

    async def test_target_field_edit_rechecks_only_its_dependent_binding(self):
        counts, scopes, reviewed = await self.run_repair(
            ["/target_entities/0/fields/67/business_meaning"], patch_field="ref_67"
        )
        self.assertEqual(counts["MappingPlan"], 1)
        self.assertEqual(counts["TargetFieldsPatch"], 1)
        self.assertEqual(scopes[-1], ["ref_67"])
        before, after = reviewed
        self.assertEqual(before.mappings[:67], after.mappings[:67])
        self.assertEqual(before.mappings[68:], after.mappings[68:])
        self.assertEqual(before.mappings[67].mapping_id, after.mappings[67].mapping_id)

    def test_target_field_patch_rejects_unrelated_fields_and_unknown_inputs(self):
        draft = mapping_result().output
        field = draft.target_entities[0].fields[0]
        entity_id = draft.target_entities[0].entity_id
        repair = MappingRepair.from_findings(
            draft, rejection("/target_entities/0/fields").review.findings
        )
        self.assertIsNotNone(repair)
        catalog = data_sources_result().output
        for edit, inputs in (
            (field.model_copy(update={"business_meaning": "Uncited update"}), []),
            (
                field.model_copy(update={"name": "priority"}),
                [{"source_id": "SRC-999", "source_field": "missing"}],
            ),
        ):
            patch = TargetFieldsPatch.model_validate(
                {
                    "edits": [{"entity_id": entity_id, "field": edit.model_dump()}],
                    "source_fields": inputs,
                }
            )
            with self.assertRaises(DataDesignValidationError):
                repair.apply_target_patch(patch, catalog)
        self.assertEqual(draft.target_entities[0].fields, [field])

    async def test_repeated_rejection_stops_without_another_plan(self):
        with self.assertRaises(QualityReviewError):
            await self.run_repair(["mappings[0]", "mappings[0]"])

    async def test_flag_off_and_unresolvable_findings_use_named_edits(self):
        for location, enabled in [
            ("mappings[0]", False),
            ("mappings[0] (MAP-002)", True),
            ("target_entities[0] and mappings[0]", True),
            ("unmapped_fields[9]", True),
        ]:
            with self.subTest(location=location):
                counts, scopes, reviewed = await self.run_repair([location], enabled)
                self.assertEqual((counts["MappingPlan"], len(scopes)), (1, 2))
                self.assertEqual(counts["MappingRevision"], 1)
                original = reviewed[0]
                compact = _edit_context(original, set())
                self.assertLess(len(compact), len(original.model_dump_json()))
                table = json.loads(compact)["mappings"]
                self.assertEqual(
                    [
                        dict(zip(table["columns"], row, strict=True))
                        for row in table["rows"]
                    ],
                    original.model_dump()["mappings"],
                )
