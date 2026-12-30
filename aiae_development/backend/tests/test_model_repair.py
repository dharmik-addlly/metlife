"""Check field-only ER fixes, catalog boundaries and repeat review scope."""

import asyncio
import json
import unittest
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    _candidate_locations,
    _field_owners,
    _resolve_field_reference,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import design_prompt_sources
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
    _revise_design,
    _start_revision,
)
from core.v1.services.data_design.model_draft import QuestionDraft
from core.v1.services.data_design.model_integrity import creation_gaps, deletion_gaps
from core.v1.services.data_design.model_repair import (
    ModelRepair,
    blocked_model_key,
    blocked_model_reference,
    model_patch_view,
    require_local_edit,
    restore_bindings,
    structural_sources,
)
from core.v1.services.data_design.model_review import review_model
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    MappingValidationError,
    ModelValidationError,
)
from core.v1.services.data_design.schemas import (
    DataModelRevision,
    EntityRelationshipDesign,
    MappingBlocker,
    RecordWrite,
    RecoveryRecord,
    Relationship,
)
from core.v1.services.data_design.specs import MODEL_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
    model_result,
)


class ModelRepairTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.model = model_result().output
        self.mapping = mapping_result().output
        self.mapping.mappings[0].status = "confirmed"
        self.flow = flow_result().output
        self.catalog = data_sources_result().output.model_dump()
        self.catalog["sources"][0].update(
            origin="application_created", creation_authority=["REQ-001"]
        )
        field = self.model.entities[0].fields[0].model_dump()
        field.update(
            name="last_activity_at",
            data_type="datetime",
            mapping_ids=[],
            evidence_status="proposed",
            rationale="When the user last performed an action.",
            generated_by={"source_id": "SRC-001", "step_ids": ["STEP-001"]},
        )
        self.patch = DataModelRevision(
            entities=[],
            relationships=[],
            remove_ids=[],
            field_edits=[{"entity_id": "ENT-001", "field": field}],
        )
        self.changed = _apply_design_revision(self.model, self.patch)

    def test_required_fields_and_dependent_deletion_must_be_explicit(self):
        entity = self.changed.entities[0]
        field = entity.fields[-1]
        field.required = True
        step = self.flow.steps[0]
        step.record_writes = [
            RecordWrite(
                entity_id=entity.entity_id,
                operation="create",
                fields=[entity.fields[0].name],
            )
        ]
        gaps = creation_gaps(self.changed, self.flow, {})
        self.assertIn(field.name, gaps[0])
        step.record_writes[0].fields.append(field.name)
        self.assertEqual(creation_gaps(self.changed, self.flow, {}), [])
        step.record_writes = [
            RecordWrite(entity_id=entity.entity_id, operation="delete")
        ]
        self.changed.relationships = [
            Relationship(
                relationship_id="REL-001",
                from_entity_id=entity.entity_id,
                to_entity_id=entity.entity_id,
                from_field=entity.fields[0].name,
                to_field=field.name,
                cardinality="one_to_many",
                from_minimum=1,
                to_minimum=0,
            )
        ]
        self.assertEqual(len(deletion_gaps(self.changed, self.flow)), 1)
        link = self.changed.relationships[0]
        link.on_delete = "set_null"
        with self.assertRaises(ModelValidationError):
            deletion_gaps(self.changed, self.flow)
        link.on_delete = "retain_parent"
        self.assertEqual(deletion_gaps(self.changed, self.flow), [])
        link.on_delete = "cascade"
        self.assertEqual(len(deletion_gaps(self.changed, self.flow)), 1)
        link.source_references = ["  "]
        self.assertEqual(len(deletion_gaps(self.changed, self.flow)), 1)
        link.source_references = ["REQ-001-SC-02: remove dependent copies on deletion."]
        self.assertEqual(deletion_gaps(self.changed, self.flow), [])

    async def test_parallel_entity_reviews_cannot_override_a_failed_global_check(self):
        model = self.model
        model.entities = [
            model.entities[0].model_copy(update={"entity_id": f"ENT-{i:03}"})
            for i in range(1, 6)
        ]
        request = AIRequest(
            "ER", (), (), EntityRelationshipDesign, "model", "v1", "medium"
        )
        entered = asyncio.Event()
        groups = []

        async def check(provider, request, output, **kwargs):
            if "review_rows" in kwargs:
                groups.append(kwargs["review_rows"]["entities"])
                self.assertEqual(len(output.entities), max(groups[-1]) + 1)
                self.assertEqual(output.relationships, [])
                self.assertIn("ENT-005", kwargs["review_instruction"])
                self.assertIn("mapping_ids", kwargs["review_instruction"])
                if len(groups) == 2:
                    entered.set()
                verdict = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="ENT-001",
                            status="covered",
                            candidate_location="entities",
                            explanation="Checked",
                        )
                    ],
                    findings=[],
                    decision_checks=[],
                )
                return _agent_result(verdict, "g")
            self.assertIs(output, model)
            await asyncio.wait_for(entered.wait(), 1)
            raise QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            status="conflict",
                            candidate_location="relationships",
                            explanation="Missing dependent behavior",
                        )
                    ],
                    findings=[],
                    decision_checks=[],
                )
            )

        with (
            patch(
                "core.v1.services.data_design.model_review.review_artifact",
                side_effect=check,
            ),
            self.assertRaises(QualityReviewError),
        ):
            await review_model(
                SimpleNamespace(),
                request,
                model,
                mapping=self.mapping,
                required_coverage_ids={"REQ-001"},
                focus="Review",
            )
        self.assertEqual(groups, [{0, 1, 2, 3}, {4}])

    async def test_recovery_rule_change_reopens_owner_and_global_check(self):
        model = self.model
        model.unresolved_questions = []
        model.entities = [
            model.entities[0].model_copy(update={"entity_id": f"ENT-{i:03}"})
            for i in range(1, 6)
        ]
        model.recovery_records = [
            RecoveryRecord(
                entity_id=entity.entity_id,
                identity_fields=["consent_status"],
                resume_trigger="Resume after recovery.",
                recovery_rule="Preserve the recorded value.",
            )
            for entity in model.entities
        ]
        request = AIRequest(
            "ER", (), (), EntityRelationshipDesign, "model", "v1", "medium"
        )
        storage = MemoryArtifactStorage()
        seen = []

        async def check(sent):
            candidate = json.loads(sent.sources[-1].content)
            visible = [i for i, row in enumerate(candidate["entities"]) if row]
            records = [
                index for index, row in enumerate(candidate["recovery_records"]) if row
            ]
            self.assertEqual(visible, records)
            seen.append(visible)
            rows = [
                dict(
                    evidence=model.entities[i].entity_id,
                    status="covered",
                    candidate_location=f"/entities/{i}/purpose",
                    explanation="Verified.",
                )
                for i in visible
            ]
            if len(visible) == len(model.entities):
                rows = [
                    dict(
                        evidence="REQ-001",
                        status="covered",
                        candidate_location="/design_rationale",
                        candidate_quote=model.design_rationale,
                        explanation="Verified.",
                    )
                ]
            return _agent_result(
                ArtifactQualityReview(coverage=rows, findings=[], decision_checks=[]),
                "checked",
            )

        provider = SimpleNamespace(generate=check)

        async def audit():
            return await review_model(
                provider,
                request,
                model,
                mapping=self.mapping,
                required_coverage_ids={"REQ-001"},
                focus="Review",
                storage=storage,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
            )

        first = await audit()
        self.assertEqual(len(seen), 3)
        seen.clear()
        model.recovery_records[-1].recovery_rule = "Retain previous and current values."
        updated = await audit()
        self.assertCountEqual(seen, [[0, 1, 2, 3, 4], [4]])
        self.assertEqual(updated.output, first.output)
        seen.clear()
        await audit()
        self.assertFalse(seen)
        model.data_controls.append("Apply a shared limit.")
        await audit()
        self.assertEqual(len(seen), 3)

    async def test_unmapped_entity_review_keeps_writers_and_linked_scenarios(self):
        self.mapping.mappings = []
        self.model.entities[0].fields[0].mapping_ids = []
        self.model.unresolved_questions = []
        self.flow.unresolved_questions = []
        first, second = self.flow.steps
        first.record_writes = [
            RecordWrite(
                entity_id="ENT-001", operation="create", fields=["consent_status"]
            )
        ]
        second.input_ids = []
        second.requirement_ids = ["REQ-002"]
        linked, unrelated = self.flow.scenario_paths[:2]
        linked.scenario_id = "REQ-002-SC-01"
        unrelated.scenario_id = "REQ-002-SC-02"
        unrelated.trigger_step_id = second.step_id
        baseline = (
            "## REQ-001 Consent\n### REQ-001-SC-01 · Positive · Create\n"
            '["specified","owner case","given","when","then"]\n'
            "## REQ-002 Visibility\nShared rule.\n"
            "### REQ-002-SC-01 · Positive · Linked read\n"
            '["specified","linked case","given","when","then"]\n'
            "### REQ-002-SC-02 · Positive · Separate read\n"
            '["specified","unrelated case","given","when","then"]\n'
            "- **Exclusions:** do not change permissions.\n"
        )
        sources = (
            AISource(
                uuid4(),
                "flow",
                "data_flow_design",
                "application/json",
                self.flow.model_dump_json(),
            ),
            AISource(
                uuid4(), "requirements", "requirement_baseline", "text/plain", baseline
            ),
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "m", "v1", "low"
        )

        async def evaluate():
            seen = {}

            async def check(provider, scoped, candidate, **kwargs):
                if "review_rows" in kwargs:
                    seen.update({s.category: s.content for s in scoped.sources})
                else:
                    self.assertIs(scoped, request)
                return _agent_result(
                    ArtifactQualityReview(
                        coverage=[
                            dict(
                                evidence="ENT-001",
                                status="covered",
                                candidate_location="entities",
                                explanation="Checked",
                            )
                        ],
                        findings=[],
                        decision_checks=[],
                    ),
                    "r",
                )

            with patch(
                "core.v1.services.data_design.model_review.review_artifact",
                side_effect=check,
            ):
                await review_model(
                    SimpleNamespace(),
                    request,
                    self.model,
                    mapping=self.mapping,
                    flow=self.flow,
                    required_coverage_ids={"REQ-001", "REQ-002"},
                    focus="Check",
                )
            return seen

        scoped = await evaluate()
        self.assertIn("data_flow_design", scoped)
        self.assertIn("STEP-001", scoped["data_flow_design"])
        self.assertIn("consent_status", scoped["data_flow_design"])
        for fact in (
            "owner case",
            "linked case",
            "Separate read",
            "Shared rule",
            "Exclusions",
        ):
            self.assertIn(fact, scoped["requirement_baseline"])
        self.assertNotIn("unrelated case", scoped["requirement_baseline"])
        for ids, names in ((["REQ-999"], ["consent_status"]), (["REQ-001"], [])):
            first.requirement_ids = ids
            first.record_writes[0].fields = names
            self.assertEqual((await evaluate())["requirement_baseline"], baseline)

    async def test_unreviewed_questions_are_saved_before_full_review(self):
        self.model.unresolved_questions.append("Which fields can the owner change?")
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", json.dumps(data))
            for kind, data in (
                ("data_source_catalog", self.catalog),
                ("data_mapping_feasibility", self.mapping.model_dump(mode="json")),
                ("data_flow_design", self.flow.model_dump(mode="json")),
            )
        )
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in sources],
            prior=None,
            raw_context=None,
            generation_messages=(),
            decision_messages=(),
            review_messages=(),
            catalog_answers=(),
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "model", "v1", "medium"
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(self.model, "q"))
        )
        result, _ = await DataDesignGenerationService._draft(
            provider,
            request,
            evidence,
            MODEL_SPEC,
            {"REQ-001"},
            (),
            None,
            None,
            allow_question_draft=True,
        )
        self.assertIsInstance(result, QuestionDraft)
        provider.generate.assert_awaited_once()

    async def test_mapping_update_patches_blocked_model_but_rechecks_all_entities(self):
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", json.dumps(data))
            for kind, data in (
                ("data_source_catalog", self.catalog),
                ("data_mapping_feasibility", self.mapping.model_dump(mode="json")),
                ("data_flow_design", self.flow.model_dump(mode="json")),
            )
        )
        request = AIRequest(
            "generate", (), sources, EntityRelationshipDesign, "model", "v1", "high"
        )
        key = f"data-design/review/{uuid4()}/model/{'b' * 64}.json"
        reference = blocked_model_reference(request, "v1", key)
        updated = replace(
            request,
            sources=(
                sources[0],
                replace(sources[1], artifact_id=uuid4()),
                replace(sources[2], artifact_id=uuid4()),
            ),
        )
        self.assertEqual(blocked_model_key(updated, "v1", reference), key)
        self.assertIsNone(blocked_model_key(updated, "v2", reference))
        self.assertIsNone(blocked_model_key(updated, "v1", reference + "../"))
        self.flow.steps[0].rules.append("Require consent")
        changed = replace(
            updated,
            sources=(
                *sources[:2],
                replace(sources[2], content=self.flow.model_dump_json()),
            ),
        )
        self.assertIsNone(blocked_model_key(changed, "v1", reference))
        blocked = self.model.model_copy(
            update={
                "mapping_blockers": [
                    MappingBlocker(flow_step_id="STEP-001", reason="Missing time")
                ]
            }
        )
        saved = asdict(_agent_result(blocked, "a"))
        saved["output"] = blocked.model_dump(mode="json")
        self.patch.mapping_blockers = []
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(self.patch, "b"))
        )
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in updated.sources],
            prior=None,
            raw_context=None,
            generation_messages=(),
            decision_messages=(),
            review_messages=(),
        )
        for same_run in (False, True):
            provider.generate.reset_mock()
            with (
                patch(
                    "core.v1.services.data_design.generation.read_json",
                    return_value=saved,
                ),
                patch(
                    "core.v1.services.data_design.generation.review_artifact",
                    return_value=_agent_result(self.changed, "c"),
                ) as review,
            ):
                result, _ = await DataDesignGenerationService._draft(
                    provider,
                    updated,
                    evidence,
                    MODEL_SPEC,
                    {"REQ-001"},
                    (),
                    None,
                    None,
                    storage=AsyncMock(),
                    blocked_checkpoint=None if same_run else key,
                    review_checkpoint=key if same_run else None,
                )
            provider.generate.assert_awaited_once()
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, DataModelRevision
            )
            self.assertEqual(result.output, self.changed)
            review.assert_awaited_once()
            self.assertEqual(review.await_args.args[2], self.changed)
            self.assertIn(
                "previous ER draft reported mapping blockers",
                provider.generate.await_args.args[0].messages[-1].text,
            )

    def test_mapping_reference_must_resolve_to_an_offered_field_of_the_owner(self):
        from core.v1.services.agents.runtime.quality_review_models import CoverageCheck

        locations = _candidate_locations(self.mapping.model_dump())
        path = "/mappings/0/transformation"
        owners = _field_owners(locations)
        refs = {"R123-1": path}

        def resolves(ref):
            check = CoverageCheck(
                evidence="REQ-001",
                candidate_location="ref",
                candidate_reference=ref,
                status="covered",
                explanation="Conversion verified",
            )
            return _resolve_field_reference(check, refs, locations, owners)

        self.assertTrue(resolves("json_pointer:" + path))
        self.assertFalse(resolves("/mappings/0/null_handling"))
        self.assertFalse(resolves("Rstale-1"))
        owners["REQ-001"] = {"/mappings/1"}
        self.assertFalse(resolves(path))

    def test_feasibility_failure_reports_only_bounded_ids(self):
        failure = MappingValidationError(
            "private source text",
            section="feasibility",
            requirements={"REQ-002", "private field name"},
        )
        self.assertIn("REQ-002", failure.message)
        self.assertNotIn("private", failure.message)

    def check_writes(self):
        DataDesignRenderer.check_application_writes(
            self.changed,
            self.catalog,
            self.mapping.model_dump(),
            self.flow.model_dump(),
        )

    def test_field_patch_preserves_original_and_approved_mapping(self):
        self.check_writes()
        self.assertEqual(len(self.model.entities[0].fields), 1)
        self.assertEqual(
            self.changed.entities[0].fields[:-1], self.model.entities[0].fields
        )
        self.assertEqual(self.changed.entities[0].fields[-1].mapping_ids, [])
        self.assertNotIn("generated_by", self.model.entities[0].fields[0].model_dump())
        self.patch.field_edits *= 2
        with self.assertRaises(DataDesignValidationError):
            _apply_design_revision(self.model, self.patch)

    def test_write_requires_authorized_store_and_existing_flow(self):
        field = self.changed.entities[0].fields[-1]
        field.generated_by.step_ids = ["STEP-999"]
        with self.assertRaises(DataDesignValidationError):
            self.check_writes()
        field.generated_by.step_ids = ["STEP-001"]
        self.catalog["sources"][0]["origin"] = "external"
        with self.assertRaises(DataDesignValidationError):
            self.check_writes()
        self.catalog["sources"][0]["origin"] = "application_created"
        field.mapping_ids = ["MAP-001"]
        with self.assertRaises(DataDesignValidationError):
            self.check_writes()

    def test_review_rechecks_consumers_and_escalates_shared_changes(self):
        required = {"REQ-001", "REQ-002", "REQ-003"}
        issue = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=key,
                        status="covered",
                        candidate_location="/design_rationale",
                        explanation="Checked",
                    )
                    for key in sorted(required)
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key="REQ-001",
                        location="/entities/0",
                        issue="Missing time.",
                        evidence="Approved timeout.",
                        correction="Track activity.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
        )
        repair = ModelRepair.from_failure(self.model, issue, required)
        sources = tuple(
            AISource(uuid4(), category, category, "text/plain", body)
            for category, body in [
                ("data_mapping_feasibility", self.mapping.model_dump_json()),
                ("data_flow_design", self.flow.model_dump_json()),
                (
                    "requirement_baseline",
                    "## REQ-001 Activity\n## REQ-002 REQ-001\n## REQ-003 Unrelated",
                ),
            ]
        )
        request = AIRequest(
            "review", (), sources, EntityRelationshipDesign, "model", "v1", "high"
        )
        options = dict(required_coverage_ids=required, focus="Check the diagram.")
        review, scoped = repair.review(request, options, self.changed, sources)
        self.assertEqual(scoped["required_coverage_ids"], {"REQ-001", "REQ-002"})
        self.assertNotIn("Unrelated", review.sources[-1].content)
        self.changed.entities[0].fields[-1].unique = True
        self.assertEqual(
            repair.review(request, options, self.changed, sources), (request, options)
        )

    def test_restore_only_unambiguous_approved_contracts(self):
        field = self.changed.entities[0].fields[0]
        field.mapping_ids = []
        field.required = False
        field.data_type = "integer"
        bound = restore_bindings(self.changed, self.mapping)
        self.assertEqual(bound.entities[0].fields[0], self.model.entities[0].fields[0])
        self.assertEqual(
            bound.entities[0].fields[-1], self.changed.entities[0].fields[-1]
        )
        self.assertFalse(field.required)
        self.assertIs(restore_bindings(bound, self.mapping), bound)
        field.mapping_ids = ["MAP-999"]
        self.assertIs(restore_bindings(self.changed, self.mapping), self.changed)
        field.mapping_ids = []
        field.evidence_status = "unresolved"
        self.assertIs(restore_bindings(self.changed, self.mapping), self.changed)

    def test_answered_questions_are_filtered_only_in_prompt_copies(self):
        self.mapping.unresolved_questions = ["Who approves?", "Who approves refunds?"]
        original = AISource(
            uuid4(),
            "mapping",
            "data_mapping_feasibility",
            "application/json",
            self.mapping.model_dump_json(),
        )
        answer = AIMessage("user", "The owner.", (" Who approves! ",))
        (projected,) = design_prompt_sources((original,), (answer,))
        self.assertNotIn("Who approves?", projected.content)
        self.assertIn("Who approves refunds?", projected.content)
        self.assertIn("Who approves?", original.content)
        self.assertIn("Who approves?", design_prompt_sources((original,))[0].content)

    def test_patch_view_omits_unrelated_tables_and_merges_into_full_draft(self):
        other = self.model.entities[0].model_copy(update={"entity_id": "ENT-002"})
        self.model.entities.append(other)
        view = model_patch_view(self.model, {"ENT-001"})
        self.assertEqual([e.entity_id for e in view.entities], ["ENT-001"])
        self.assertEqual(view.data_controls, self.model.data_controls)
        merged = _apply_design_revision(self.model, self.patch)
        self.assertEqual(merged.entities[1], other)
        self.assertEqual(len(merged.entities[0].fields), 2)

    async def test_selected_entity_feedback_rejects_sibling_write(self):
        sibling = self.model.entities[0].model_copy(update={"entity_id": "ENT-002"})
        self.model.entities.append(sibling)
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", json.dumps(data))
            for kind, data in (
                (
                    "data_source_catalog",
                    data_sources_result().output.model_dump(mode="json"),
                ),
                ("data_mapping_feasibility", self.mapping.model_dump(mode="json")),
                ("data_flow_design", self.flow.model_dump(mode="json")),
            )
        )
        comment = AIMessage("user", "Explain this field.", revision_target="ENT-001")
        evidence = SimpleNamespace(
            review_messages=(comment,),
            generation_messages=(comment,),
            inputs=tuple(SimpleNamespace(source=s) for s in sources),
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "fake", "v1", "medium"
        )
        scoped, _, _ = _start_revision(
            request, evidence, self.model, {"REQ-001"}, False
        )
        self.assertEqual(scoped.revision_binding, ("entity", "ENT-001"))
        self.assertNotIn("ENT-002", scoped.messages[-2].text)
        self.patch.field_edits[0].entity_id = "ENT-002"

        async def generate(request):
            return _agent_result(self.patch, "e")

        with self.assertRaises(DataDesignValidationError):
            await _revise_design(
                SimpleNamespace(generate=generate), scoped, self.model, False
            )

    def test_local_edit_rejects_changes_to_unrelated_contracts(self):
        require_local_edit(self.patch, self.model, {"ENT-001"})
        with self.assertRaises(DataDesignValidationError):
            require_local_edit(self.patch, self.model, {"ENT-002"})
        self.patch.data_controls = []
        with self.assertRaises(DataDesignValidationError):
            require_local_edit(self.patch, self.model, {"ENT-001"})
        self.assertIsNone(
            structural_sources(
                ModelValidationError("Missing evidence", {"ENT-001"}),
                self.changed,
                (),
                {"REQ-001"},
                self.mapping,
            )
        )

    async def test_structural_patch_keeps_decisions_and_full_independent_review(self):
        self.catalog["sources"][0]["creation_authority"] = (
            "Users may create their own accounts."
        )
        invalid = self.changed.model_copy(deep=True)
        invalid.entities[0].fields[-1].generated_by.step_ids = ["STEP-999"]
        sources = tuple(
            AISource(uuid4(), kind, kind, "application/json", json.dumps(data))
            for kind, data in (
                ("data_source_catalog", self.catalog),
                ("data_mapping_feasibility", self.mapping.model_dump(mode="json")),
                ("data_flow_design", self.flow.model_dump(mode="json")),
            )
        ) + (
            AISource(
                uuid4(),
                "baseline",
                "requirement_baseline",
                "text/plain",
                "## REQ-001 Sign-in",
            ),
            AISource(
                uuid4(), "doc", "business_rules", "text/plain", "Original document"
            ),
        )
        decisions = (AIMessage("user", "Expire at 30 minutes.", ("Timeout?",)),)
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in sources],
            prior=None,
            raw_context=None,
            generation_messages=decisions,
            decision_messages=decisions,
            review_messages=(),
        )
        request = AIRequest(
            "generate",
            decisions,
            sources,
            EntityRelationshipDesign,
            "model",
            "v1",
            "high",
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    _agent_result(invalid, "a"),
                    _agent_result(self.patch, "b"),
                ]
            )
        )
        with patch(
            "core.v1.services.data_design.generation.review_artifact",
            return_value=_agent_result(self.changed, "c"),
        ) as review:
            result, _ = await DataDesignGenerationService._draft(
                provider,
                request,
                evidence,
                MODEL_SPEC,
                {"REQ-001"},
                (),
                None,
                None,
            )
        self.assertEqual(result.output, self.changed)
        first, repair = (call.args[0] for call in provider.generate.await_args_list)
        self.assertIs(repair.response_schema, DataModelRevision)
        self.assertIn(decisions[0], repair.messages)
        self.assertIn("STEP-999", repair.messages[-1].text)
        self.assertNotIn(sources[-1], repair.sources)
        self.assertLess(
            sum(len(s.content) for s in repair.sources),
            sum(len(s.content) for s in first.sources),
        )
        review.assert_awaited_once()
        self.assertIn(sources[-1], review.await_args.args[1].sources)
        self.assertEqual(review.await_args.args[2], self.changed)
