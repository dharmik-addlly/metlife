"""Check field-only ER fixes, catalog boundaries and repeat review scope."""

import asyncio
import json
import unittest
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    _candidate_locations,
    _field_owners,
    _resolve_field_reference,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import (
    DataDesignEvidence,
    EvidenceItem,
    design_prompt_sources,
)
from core.v1.services.data_design.flow_key_contract import (
    accepts_feedback,
    publication_details,
    published_contract,
)
from core.v1.services.data_design.flow_write_history import (
    _unintended_removal,
    _verified_change,
)
from core.v1.services.data_design.flow_write_repair import verified_generated_write
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _apply_design_revision,
    _design_request,
    _design_review,
    _revise_design,
    _start_revision,
)
from core.v1.services.data_design.model_draft import QuestionDraft
from core.v1.services.data_design.model_integrity import (
    FlowRevisionRequired,
    VerifiedERWrite,
    creation_gaps,
    creation_issues,
    deletion_gaps,
    parent_mapping_blocker,
)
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
    UniqueRule,
)
from core.v1.services.data_design.specs import FLOW_SPEC, MODEL_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
    model_result,
)
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import MappingRevisionRequired


class ModelRepairTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.model = model_result().output
        self.mapping = mapping_result().output
        self.mapping.mappings[0].status = "confirmed"
        self.flow = flow_result().output
        self.catalog = data_sources_result().output.model_dump()
        self.catalog["sources"][0].update(
            origin="application_created", creation_authority="REQ-001"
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

    async def test_generated_write_requires_pinned_checkpoint_and_approved_inputs(
        self,
    ):
        entity = self.changed.entities[0]
        generated = entity.fields[-1]
        generated.required = True
        self.flow = self.flow.business_flow()
        self.flow.steps[0].record_writes = [
            RecordWrite(
                entity_id=entity.entity_id,
                operation="create",
                fields=[entity.fields[0].name],
            )
        ]

        def item(kind, content):
            identifier = uuid4()
            source = AISource(identifier, kind, kind, "text/plain", content)
            return EvidenceItem(identifier, uuid4(), "sha", source)

        inputs = (
            item("data_source_catalog", json.dumps(self.catalog)),
            item("data_mapping_feasibility", self.mapping.model_dump_json()),
            item("context_package", "Approved context"),
            item("requirement_baseline", "REQ-001"),
        )
        prior = item("data_flow_design", self.flow.model_dump_json())
        evidence = DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "test",
            (*inputs, prior),
            None,
            (),
            None,
        )
        request = AIRequest(
            "ER",
            (),
            tuple(i.source for i in evidence.inputs),
            MODEL_SPEC.schema,
            "fake",
            "v1",
            "low",
        )
        key = f"data-design/review/{uuid4()}/model/{'a' * 64}.json"
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(self.changed, "draft"))
        )
        storage = MemoryArtifactStorage()
        with self.assertRaises(FlowRevisionRequired) as raised:
            await DataDesignGenerationService._draft(
                provider,
                request,
                evidence,
                MODEL_SPEC,
                {"REQ-001"},
                (),
                None,
                None,
                storage=storage,
                review_checkpoint=key,
            )
        ref = raised.exception.generated_write_reference
        self.assertIsNotNone(ref)
        receiver = replace(evidence, inputs=inputs, prior=prior)
        change = await verified_generated_write(receiver, storage, ref)
        self.assertIsNotNone(change)
        self.assertEqual(
            (change.step_id, change.entity_id, change.field, change.source_id),
            ("STEP-001", "ENT-001", generated.name, "SRC-001"),
        )

        message = AIMessage("user", raised.exception.message)
        stale_note = AIMessage("user", "Review suggestion: remove the proposed key.")
        _, revision_base, result = _start_revision(
            replace(request, response_schema=FLOW_SPEC.schema),
            replace(
                receiver, generated_write=change, flow_repair_messages=(stale_note,)
            ),
            self.flow,
            {"REQ-001"},
            False,
        )
        self.assertIsNone(revision_base)
        self.assertEqual(result.input_token_count + result.output_token_count, 0)
        expected = self.flow.model_copy(deep=True)
        expected.steps[0].record_writes[0].fields.append(generated.name)
        self.assertEqual(result.output, expected)
        # Independent reviews of state, permissions and scenarios also need the
        # exact reason this application-owned extension was proposed.
        typed = replace(
            receiver, generated_write=change, flow_repair_messages=(stale_note,)
        )
        request = _design_request(FLOW_SPEC, typed, (), None)
        reviewer, _ = _design_review(
            FLOW_SPEC.step, request, typed, request.sources, {"REQ-001"}
        )
        for active in (request, reviewer):
            guidance = " ".join(m.text for m in active.messages)
            for value in (generated.name, "SRC-001", "STEP-001", entity.entity_id):
                self.assertIn(value, guidance)
        self.assertNotIn(stale_note, reviewer.messages)
        with self.assertRaises(DataDesignValidationError) as missing:
            DataDesignGenerationService._render(
                FLOW_SPEC, self.flow, typed, {"REQ-001"}
            )
        self.assertIn(generated.name, missing.exception.detail)
        # Stale machine advice cannot replace an owner's independent change.
        owner = AIMessage("user", "Also change the handoff description.")
        mixed = replace(
            typed, review_messages=(owner,), flow_repair_messages=(stale_note,)
        )
        edit, base, shortcut = _start_revision(
            _design_request(FLOW_SPEC, mixed, (), None),
            mixed,
            self.flow,
            {"REQ-001"},
            False,
        )
        self.assertIsNone(shortcut)
        self.assertEqual(base, expected)
        self.assertIn(owner, edit.messages)
        self.assertIn(stale_note, edit.messages)
        self.assertNotIn(generated.name, self.flow.steps[0].record_writes[0].fields)
        self.assertEqual(await verified_generated_write(mixed, storage, ref), change)
        for stale in (
            replace(receiver, system_version_id=uuid4()),
            replace(receiver, prior=replace(prior, object_id=uuid4())),
            replace(
                receiver,
                inputs=(replace(inputs[0], checksum_sha256="new"), *inputs[1:]),
            ),
            replace(receiver, decision_messages=(message,)),
        ):
            self.assertIsNone(await verified_generated_write(stale, storage, ref))
        self.assertIsNone(await verified_generated_write(receiver, storage, None))
        self.assertIsNone(
            await verified_generated_write(
                receiver, storage, {**ref, "binding": "0" * 64}
            )
        )
        saved = json.loads(storage.values[key])
        saved["output"]["entities"][0]["fields"][-1]["rationale"] += " Changed."
        storage.values[key] = json.dumps(saved).encode()
        self.assertIsNone(await verified_generated_write(receiver, storage, ref))
        self.flow.steps[0].record_writes[0].fields = []
        self.assertIsNone(
            creation_issues(self.changed, self.flow, {})[0].generated_write
        )
        self.flow.steps[0].record_writes = []
        self.flow.steps[0].description = "Create a new lead."
        self.assertIsNone(
            creation_issues(self.changed, self.flow, {})[0].generated_write
        )

    async def test_parallel_entity_reviews_cannot_override_a_failed_global_check(self):
        model = self.model
        model.entities = [
            model.entities[0].model_copy(update={"entity_id": f"ENT-{i:03}"})
            for i in range(1, 6)
        ]
        self.flow.scenario_paths = [
            self.flow.scenario_paths[0].model_copy(
                update={"scenario_id": f"REQ-001-SC-{i:02d}"}
            )
            for i in range(1, 31)
        ]
        flow = AISource(
            uuid4(),
            "Approved flow",
            "data_flow_design",
            "application/json",
            self.flow.model_dump_json(),
        )
        sources = design_prompt_sources((flow,))
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "model", "v1", "medium"
        )
        entered = asyncio.Event()
        groups = []

        async def check(provider, request, output, **kwargs):
            if "review_rows" in kwargs:
                self.assertEqual(request.prompt_version, "v1-entity-review")
                self.assertFalse(
                    any(s.category == flow.category for s in request.sources)
                )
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
            routes = json.loads(request.sources[0].content)["evidence"][
                "scenario_paths"
            ]
            self.assertEqual(len(routes["scenarios"]), len(self.flow.scenario_paths))
            self.assertEqual(request.prompt_version, "v1-routes-v1")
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

    async def test_entity_reviews_share_only_identical_approved_prefixes(self):
        from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
        from core.v1.integrations.gemini.provider import GeminiAIProvider

        self.model.entities = [
            self.model.entities[0].model_copy(update={"entity_id": f"ENT-{i:03}"})
            for i in range(1, 13)
        ]
        self.mapping.mappings = [
            self.mapping.mappings[0].model_copy(
                update={
                    "target_entity_id": f"ENT-{i:03}",
                    "mapping_id": f"MAP-{i:03}",
                    "requirement_ids": ["REQ-001" if i <= 8 else "REQ-002"],
                }
            )
            for i in range(1, 13)
        ]
        sources = (
            AISource(
                uuid4(),
                "mapping",
                "data_mapping_feasibility",
                "application/json",
                self.mapping.model_dump_json(),
            ),
            AISource(
                uuid4(), "context", "context_package", "text/plain", "Shared rules"
            ),
            AISource(
                uuid4(),
                "rules",
                "requirement_baseline",
                "text/markdown",
                "## REQ-001 Consent\n\n## REQ-002 Review\n",
            ),
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "model", "v1", "medium"
        )
        required = {"REQ-001", "REQ-002"}
        local = []

        async def check(sent):
            candidate = json.loads(sent.sources[-1].content)
            visible = [e["entity_id"] for e in candidate["entities"] if e]
            if len(visible) == len(self.model.entities):
                self.assertTrue(
                    any(
                        "shortest exact source clause" in m.text
                        for m in sent.messages
                    )
                )
                keys = required
            else:
                local.append(sent)
                keys = visible
            rows = [
                dict(
                    evidence=key,
                    candidate_location="/design_rationale",
                    candidate_quote=self.model.design_rationale,
                    status="covered",
                    explanation="Checked",
                )
                for key in keys
            ]
            return _agent_result(
                dict(coverage=rows, findings=[], decision_checks=[]), "r"
            )

        async def audit(current):
            local.clear()
            await review_model(
                SimpleNamespace(generate=check),
                current,
                self.model,
                mapping=self.mapping,
                required_coverage_ids=required,
                focus="Review",
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
            )
            self.assertEqual(len(local), 3)

        await audit(request)
        first, second, other = local
        self.assertEqual(first.sources[:2], second.sources[:2])
        self.assertNotEqual(first.sources[2], second.sources[2])
        self.assertNotIn("REQ-002", second.sources[1].content)
        self.assertIn("REQ-002", other.sources[1].content)
        cache = GeminiPromptCache()
        api = SimpleNamespace(
            create=AsyncMock(return_value=SimpleNamespace(name="cache/1"))
        )
        client = SimpleNamespace(aio=SimpleNamespace(caches=api))
        render = GeminiAIProvider._source_content
        self.assertEqual(await cache.get(client, first, render), (None, 2))
        self.assertEqual(await cache.get(client, second, render), ("cache/1", 2))
        self.assertEqual(await cache.get(client, other, render), (None, 2))
        await audit(
            replace(
                request, sources=(*sources[:2], replace(sources[2], cacheable=False))
            )
        )
        self.assertEqual(await cache.get(client, local[0], render), (None, 1))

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

        self.model.mapping_blockers = [
            MappingBlocker(
                flow_step_id="STEP-001",
                reason="Check the parent key created by STEP-002 on REQ-002-SC-01.",
            )
        ]
        excerpt = json.loads((await evaluate())["data_flow_design"])
        self.assertEqual(
            [s["step_id"] for s in excerpt["steps"]], ["STEP-001", "STEP-002"]
        )
        self.assertEqual(
            [p["scenario_id"] for p in excerpt["scenario_paths"]], ["REQ-002-SC-01"]
        )
        self.model.mapping_blockers[0].flow_step_id = "STEP-002"
        self.assertNotIn("data_flow_design", await evaluate())

    def _model_sources(self):
        return tuple(
            AISource(uuid4(), kind, kind, "application/json", json.dumps(data))
            for kind, data in (
                ("data_source_catalog", self.catalog),
                ("data_mapping_feasibility", self.mapping.model_dump(mode="json")),
                ("data_flow_design", self.flow.model_dump(mode="json")),
            )
        )

    async def _draft_model_with_questions(self, answers=(), *, approved_write=None):
        sources = self._model_sources()
        evidence = SimpleNamespace(
            inputs=[SimpleNamespace(source=s) for s in sources],
            prior=None,
            raw_context=None,
            generation_messages=(),
            decision_messages=(),
            review_messages=(),
            catalog_answers=answers,
        )
        request = AIRequest(
            "ER", (), sources, EntityRelationshipDesign, "model", "v1", "medium"
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(self.model, "q"))
        )
        result = await DataDesignGenerationService._draft(
            provider,
            request,
            evidence,
            MODEL_SPEC,
            {"REQ-001"},
            (),
            None,
            None,
            allow_question_draft=True,
            approved_write=approved_write,
        )
        provider.generate.assert_awaited_once()
        return result

    async def test_unreviewed_questions_are_saved_before_full_review(self):
        self.model.unresolved_questions.append("Which fields can the owner change?")
        result, _ = await self._draft_model_with_questions()
        self.assertIsInstance(result, QuestionDraft)

    async def test_question_draft_preserves_an_approved_runtime_write(self):
        self.flow = self.flow.business_flow()
        entity = self.changed.entities[0]
        mapped, generated = entity.fields
        generated.required = True
        generated.primary_key = generated.unique = True
        mapped.primary_key = mapped.unique = False
        self.model.entities[0].fields[0].primary_key = True
        self.model.entities[0].fields[0].unique = True
        step = self.flow.steps[0]
        step.record_writes = [
            RecordWrite(
                entity_id=entity.entity_id,
                operation="create",
                fields=[mapped.name],
            )
        ]
        change = creation_issues(self.changed, self.flow, {})[0].generated_write
        step.record_writes[0].fields.append(generated.name)
        proof = VerifiedERWrite.from_entity(change, entity, str(uuid4()), str(uuid4()))
        self.model.unresolved_questions.append("Which fields can the owner change?")
        with self.assertRaises(ModelValidationError) as gap:
            creation_issues(self.model, self.flow, {}, require_model_fields=True)
        self.assertEqual(gap.exception.entities, {entity.entity_id})
        self.changed.unresolved_questions = list(self.model.unresolved_questions)
        with patch(
            "core.v1.services.data_design.generation._revise_design",
            return_value=_agent_result(self.changed, "ER field correction"),
        ) as repair:
            repaired, _ = await self._draft_model_with_questions()
        repair.assert_awaited_once()
        self.assertIsInstance(repaired, QuestionDraft)
        self.assertIn(generated, repaired.output.entities[0].fields)

        result, _ = await self._draft_model_with_questions(approved_write=proof)
        self.assertIsInstance(result, QuestionDraft)
        fields = {f.name: f for f in result.output.entities[0].fields}
        self.assertEqual(fields[generated.name], generated)
        self.assertFalse(fields[mapped.name].primary_key)
        self.assertFalse(fields[mapped.name].unique)
        self.assertEqual(
            result.output.unresolved_questions, self.model.unresolved_questions
        )
        self.assertNotIn(
            generated.name, [f.name for f in self.model.entities[0].fields]
        )

        # A saved owner response must enter normal independent review with its
        # resolved candidate and the same approved write.
        self.model.unresolved_questions.clear()
        review_path = "core.v1.services.data_design.generation._DesignInputs.review"
        with patch(
            review_path, return_value=_agent_result(self.model, "review")
        ) as check:
            result, _ = await self._draft_model_with_questions(
                answers=(
                    ("Which fields can the owner change?", "Only the preferred name."),
                ),
                approved_write=proof,
            )
        self.assertNotIsInstance(result, QuestionDraft)
        candidate = check.await_args.args[1]
        self.assertEqual(candidate.unresolved_questions, [])
        self.assertEqual(candidate.entities[0].fields[-1], generated)

        generated.source_references = [proof.original_flow_id]
        restored = proof.restore(self.model)
        self.assertEqual(
            restored.entities[0].fields[-1].source_references, [proof.current_flow_id]
        )

    async def test_published_generated_key_survives_cold_cache_and_owner_changes(self):
        graph = self.flow.business_flow()
        entity = self.changed.entities[0]
        mapped, key = entity.fields
        mapped.primary_key = mapped.unique = False
        key.required = key.primary_key = key.unique = True
        step = graph.steps[0]
        step.record_writes = [
            RecordWrite(
                entity_id=entity.entity_id, operation="create", fields=[mapped.name]
            )
        ]
        change = creation_issues(self.changed, graph, {})[0].generated_write
        step.record_writes[0].fields.append(key.name)
        proof = VerifiedERWrite.from_entity(
            change,
            entity,
            str(uuid4()),
            str(uuid4()),
            f"data-design/review/{uuid4()}/model/{'a' * 64}.json",
            "b" * 64,
            VerifiedERWrite.writer_hash(graph, change),
        )

        evidence = DataDesignEvidence(
            uuid4(), ArtifactClassification.INTERNAL, "fingerprint", (), None, (), None
        )
        source = AISource(
            uuid4(),
            "flow",
            "data_flow_design",
            "application/json",
            graph.model_dump_json(),
        )
        flow = EvidenceItem(source.artifact_id, uuid4(), "c" * 64, source)
        data = publication_details(evidence, graph, flow.checksum_sha256, proof)
        self.assertNotIn("rationale", data["verified_er_write"]["definition"])
        session = SimpleNamespace(scalar=AsyncMock(return_value=data))
        # No storage or review checkpoint is needed after the creation audit commits.
        seen, loaded = await published_contract(session, uuid4(), evidence, flow)
        self.assertTrue(seen)
        self.assertEqual(loaded.change, change)
        self.assertEqual(loaded.current_flow_id, str(flow.artifact_id))
        self.assertEqual(loaded.writer_sha256, proof.writer_sha256)
        self.assertTrue(accepts_feedback(loaded, evidence))
        self.assertFalse(
            accepts_feedback(
                loaded,
                replace(
                    evidence,
                    review_messages=(AIMessage("user", "Keep the user unique."),),
                ),
            )
        )
        self.assertEqual(
            await published_contract(
                session,
                uuid4(),
                replace(evidence, catalog_answers=(("Question", "Different"),)),
                flow,
            ),
            (True, None),
        )
        self.assertEqual(
            await published_contract(
                session, uuid4(), evidence, replace(flow, checksum_sha256="d" * 64)
            ),
            (True, None),
        )

        for primary, unique in ((True, True), (False, True), (False, False)):
            candidate = self.changed.model_copy(deep=True)
            table = candidate.entities[0]
            table.fields[0].primary_key = primary
            table.fields[0].unique = unique
            table.fields[1].primary_key = False
            table.unique_rules = [
                UniqueRule(fields=[mapped.name]),
                UniqueRule(fields=[mapped.name], condition="active"),
            ]
            fixed = loaded.restore(candidate)
            self.assertFalse(fixed.entities[0].fields[0].primary_key)
            self.assertFalse(fixed.entities[0].fields[0].unique)
            self.assertTrue(fixed.entities[0].fields[1].primary_key)
            self.assertEqual(fixed.entities[0].fields[1].rationale, key.rationale)
            self.assertEqual(
                fixed.entities[0].unique_rules,
                [UniqueRule(fields=[mapped.name], condition="active")],
            )
            self.assertIs(fixed, loaded.restore(fixed))
        isolated = self.changed.model_copy(deep=True)
        isolated.entities[0].fields[-1].data_type = "other"
        self.assertIs(loaded.restore(isolated), isolated)
        # An independently verified unique rule on the mapped field survives.
        key_proof = replace(loaded, rules=(UniqueRule(fields=[mapped.name]),))
        self.assertIn(
            UniqueRule(fields=[mapped.name]),
            key_proof.restore(candidate).entities[0].unique_rules,
        )
        # A later explicitly unrelated Flow edit carries the same direct pointer.
        other = graph.model_copy(deep=True)
        other.unresolved_questions.append("Which label should the user see?")
        self.assertIsNotNone(
            publication_details(evidence, other, "d" * 64, loaded)["verified_er_write"]
        )
        other.steps[0].rules.append("New writer decision.")
        self.assertIsNone(
            publication_details(evidence, other, "d" * 64, loaded)["verified_er_write"]
        )
        self.assertEqual(
            await published_contract(
                session,
                uuid4(),
                evidence,
                replace(flow, source=replace(source, content=other.model_dump_json())),
            ),
            (True, None),
        )

    def test_answer_handoff_requires_exact_scope_correction_and_failure(self):
        candidate = self.flow.business_flow()
        entity = self.changed.entities[0]
        mapped, generated = entity.fields
        generated.required = True
        step = candidate.steps[0]
        step.record_writes = [
            RecordWrite(
                entity_id=entity.entity_id, operation="create", fields=[mapped.name]
            )
        ]
        change = creation_issues(self.changed, candidate, {})[0].generated_write
        proof = VerifiedERWrite.from_entity(change, entity, str(uuid4()), str(uuid4()))
        self.model.entities.append(
            self.model.entities[0].model_copy(update={"entity_id": "ENT-002"})
        )
        mapping = self.mapping.model_dump()
        mapping["target_entities"].append(
            {**mapping["target_entities"][0], "entity_id": "ENT-002"}
        )
        question = "Which deletion rule applies to ENT-002?"
        self.model.unresolved_questions = [question]
        parent = candidate.model_copy(deep=True)
        parent.steps[0].record_writes[0].fields.append(change.field)
        diagnostic = FlowRevisionRequired.from_gaps(
            creation_issues(self.model, parent, {})
        ).diagnosis

        def recover(
            comment="Apply restrict to ENT-002.",
            answer="Restrict deletion.",
            marker=diagnostic,
        ):
            return _unintended_removal(
                self.model,
                self.catalog,
                mapping,
                parent,
                candidate,
                proof,
                comment,
                ((question, answer),),
                marker,
            )

        self.assertEqual(recover(), change)
        self.assertIsNone(recover(marker="another failure"))
        self.assertIsNone(recover(comment=f"Remove the {change.field} from ENT-002."))
        self.assertIsNone(
            recover(answer=f"Restrict ENT-002 and remove {change.entity_id}.")
        )
        self.assertIsNone(recover(comment="Change all primary keys."))
        step.description += " Another owner change to the creation path."
        self.assertIsNone(recover())

    async def test_only_scoped_deletion_questions_can_skip_independent_review(self):
        question = (
            "If an enquiry record in ENT-001 is permanently deleted, what deletion "
            "rule (restrict, cascade, retain_parent, or retain_identifier) should "
            "govern dependent records?"
        )
        self.model.unresolved_questions.append(question)
        review_path = "core.v1.services.data_design.generation._DesignInputs.review"
        with patch(
            review_path, return_value=_agent_result(self.model, "review")
        ) as check:
            result, _ = await self._draft_model_with_questions()
            self.assertNotIsInstance(result, QuestionDraft)
            check.assert_awaited_once()
            self.assertIn(question, check.await_args.args[1].unresolved_questions)
        self.flow.steps[0].record_writes = [
            RecordWrite(entity_id="ENT-001", operation="delete")
        ]
        with patch(review_path) as check:
            result, _ = await self._draft_model_with_questions()
            self.assertIsInstance(result, QuestionDraft)
            check.assert_not_awaited()
        with patch(
            review_path, return_value=_agent_result(self.model, "review")
        ) as check:
            result, _ = await self._draft_model_with_questions(
                ((question, "Restrict"),)
            )
            self.assertNotIsInstance(result, QuestionDraft)
            check.assert_awaited_once()

    def _child_before_parent(self):
        parent = self.model.entities[0]
        parent.fields[0].primary_key = parent.fields[0].unique = True
        child = parent.model_copy(deep=True)
        child.entity_id, child.name = "ENT-002", "History"
        field = child.fields[0]
        field.name, field.mapping_ids = "lead_ref", []
        field.primary_key = field.unique = field.required = False
        field.evidence_status = "proposed"
        field.rationale = "Linked after intake when the lead exists."
        self.model.entities.append(child)
        target = self.mapping.target_entities[0].model_copy(deep=True)
        target.entity_id, target.name = child.entity_id, child.name
        target.fields[0].name = field.name
        self.mapping.target_entities.append(target)
        self.model.relationships = [
            Relationship(
                relationship_id="REL-001",
                from_entity_id=parent.entity_id,
                from_field=parent.fields[0].name,
                to_entity_id=child.entity_id,
                to_field=field.name,
                cardinality="one_to_many",
                from_minimum=0,
                to_minimum=0,
            )
        ]
        for step, entity in zip(self.flow.steps, [child, parent], strict=True):
            step.input_ids = []
            step.output_ids = [entity.entity_id]
            step.record_writes = [
                RecordWrite(
                    entity_id=entity.entity_id,
                    operation="create",
                    fields=[entity.fields[0].name],
                )
            ]

    def test_parent_mapping_change_needs_one_supported_conflict_and_ordered_writes(
        self,
    ):
        self._child_before_parent()
        self.assertIsNotNone(
            parent_mapping_blocker(self.model, self.mapping, self.flow)
        )
        field = self.model.entities[1].fields[0]
        link = self.model.relationships[0]
        first, last = self.flow.steps
        for obj, key, value in (
            (link, "from_minimum", 1),
            (link, "status", "proposed"),
            (field, "evidence_status", "unresolved"),
            (field, "data_type", "integer"),
            (field, "mapping_ids", ["MAP-002"]),
            (
                self.mapping,
                "mappings",
                [
                    self.mapping.mappings[0].model_copy(
                        update={
                            "target_entity_id": "ENT-002",
                            "target_field": "lead_ref",
                        }
                    )
                ],
            ),
            (self.model.entities[0].fields[0], "required", False),
            (first, "input_ids", ["ENT-001"]),
            (first, "input_ids", ["MAP-001"]),
            (first, "record_writes", [*first.record_writes, *last.record_writes]),
            (last.record_writes[0], "operation", "update"),
            (self.flow, "scenario_paths", []),
        ):
            with self.subTest(key=key, value=value), patch.object(obj, key, value):
                self.assertIsNone(
                    parent_mapping_blocker(self.model, self.mapping, self.flow)
                )
                with self.assertRaises(ModelValidationError):
                    DataDesignRenderer.check_field_contract(
                        self.model, self.mapping.model_dump()["target_entities"]
                    )

    def test_field_contract_repair_can_request_mapping_changes(self):
        self.catalog["sources"][0]["creation_authority"] = (
            "Users may create their own accounts."
        )
        field = self.model.entities[0].fields[0]
        field.required = False
        field.evidence_status = "proposed"
        with self.assertRaises(ModelValidationError) as issue:
            DataDesignRenderer.check_field_contract(
                self.model, self.mapping.model_dump()["target_entities"]
            )
        sources = (
            *self._model_sources(),
            AISource(
                uuid4(),
                "baseline",
                "requirement_baseline",
                "text/plain",
                "## REQ-001 Consent",
            ),
        )
        self.assertIsNotNone(
            structural_sources(
                ModelValidationError("Invalid key", {"ENT-001"}),
                self.model,
                sources,
                {"REQ-001"},
                self.mapping,
            )
        )
        self.assertIsNone(
            structural_sources(
                issue.exception, self.model, sources, {"REQ-001"}, self.mapping
            )
        )

    async def test_checkpoint_proposing_nullable_parent_goes_to_mapping_review(self):
        self._child_before_parent()
        sources = self._model_sources()
        request = AIRequest(
            "generate", (), sources, EntityRelationshipDesign, "model", "v1", "high"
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
        storage = MemoryArtifactStorage()
        saved = asdict(_agent_result(self.model, "a"))
        saved["output"] = self.model.model_dump(mode="json")
        storage.values["checkpoint"] = json.dumps(saved).encode()
        provider = SimpleNamespace(generate=AsyncMock(side_effect=AssertionError))
        with (
            patch(
                "core.v1.services.data_design.generation.review_artifact",
                return_value=_agent_result(self.model, "r"),
            ) as review,
            self.assertRaises(MappingRevisionRequired) as blocked,
        ):
            await DataDesignGenerationService._draft(
                provider,
                request,
                evidence,
                MODEL_SPEC,
                {"REQ-001"},
                (),
                None,
                None,
                storage=storage,
                review_checkpoint="checkpoint",
            )
        provider.generate.assert_not_awaited()
        review.assert_awaited_once()
        reviewed = review.await_args.args[2]
        (blocker,) = reviewed.mapping_blockers
        self.assertEqual(blocker.flow_step_id, "STEP-001")
        for fact in ("ENT-002.lead_ref", "STEP-002", "REQ-001-SC-01"):
            self.assertIn(fact, blocked.exception.message)
        persisted = json.loads(storage.values["checkpoint"])
        self.assertEqual(persisted["output"], reviewed.model_dump(mode="json"))
        self.assertNotEqual(persisted["response_hash"], saved["response_hash"])
        self.assertTrue(self.mapping.target_entities[1].fields[0].required)
        self.assertFalse(self.model.mapping_blockers)

    async def test_mapping_update_patches_blocked_model_but_rechecks_all_entities(self):
        sources = self._model_sources()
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
        checkpoint = blocked_model_key(updated, "v1", reference)
        self.assertEqual(checkpoint.key, key)
        self.assertEqual(checkpoint.original_flow, str(sources[2].artifact_id))
        self.assertIsNone(
            blocked_model_key(
                updated, "v1", reference.replace(checkpoint.original_flow, str(uuid4()))
            )
        )
        version = uuid4()
        bound = bind_evidence_selection(request, sources, version=version)
        rebound = bind_evidence_selection(updated, updated.sources, version=version)
        bound_ref = blocked_model_reference(bound, str(version), key)
        self.assertEqual(
            blocked_model_key(rebound, str(version), bound_ref), checkpoint
        )
        self.assertIsNone(
            blocked_model_key(
                replace(rebound, messages=(AIMessage("user", "New decision"),)),
                str(version),
                bound_ref,
            )
        )
        self.assertIsNone(
            blocked_model_key(
                bind_evidence_selection(updated, updated.sources, version=uuid4()),
                str(version),
                bound_ref,
            )
        )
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
            source_id = str((updated.sources if same_run else sources)[2].artifact_id)
            blocked = blocked.model_copy(deep=True)
            blocked.entities[0].fields[0].source_references = [source_id]
            saved = asdict(_agent_result(blocked, "a"))
            saved["output"] = blocked.model_dump(mode="json")
            self.changed.entities[0].fields[0].source_references = [
                str(updated.sources[2].artifact_id)
            ]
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
                    blocked_checkpoint=None if same_run else checkpoint,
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

    def test_flow_refresh_only_changes_exact_verified_citations(self):
        self._child_before_parent()
        sources = self._model_sources()
        request = AIRequest(
            "generate", (), sources, EntityRelationshipDesign, "model", "v1", "high"
        )
        key = f"data-design/review/{uuid4()}/model/{'b' * 64}.json"
        reference = blocked_model_reference(request, "v1", key)
        updated = (*sources[:2], replace(sources[2], artifact_id=uuid4()))
        checkpoint = blocked_model_key(
            replace(request, sources=updated), "v1", reference
        )
        link = self.model.relationships[0]
        other = [str(uuid4()), "REQ-001", checkpoint.original_flow + "#/steps/1"]
        link.source_references = [checkpoint.original_flow, *other]
        copy = checkpoint.refresh_flow(self.model, updated)
        self.assertEqual(
            copy.relationships[0].source_references,
            [str(updated[2].artifact_id), *other],
        )
        self.assertEqual(link.source_references[0], checkpoint.original_flow)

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

    def test_historical_flow_write_requires_the_same_generated_field_and_owner(self):
        parent = self.flow.business_flow()
        entity = self.changed.entities[0]
        original, generated = entity.fields[0].name, entity.fields[-1].name
        entity.fields[-1].required = True
        parent.steps[0].record_writes = [
            RecordWrite(
                entity_id=entity.entity_id, operation="create", fields=[original]
            )
        ]
        corrected = parent.model_copy(deep=True)
        corrected.steps[0].record_writes[0].fields.append(generated)

        def recover(current, correction=corrected):
            return _verified_change(
                self.changed,
                self.catalog,
                self.mapping.model_dump(),
                parent,
                correction,
                current,
            )

        for graph in (parent, corrected):
            saved = graph.model_dump()
            change = recover(graph)
            self.assertIsNotNone(change)
            self.assertEqual(change.field, generated)
            self.assertEqual(graph.model_dump(), saved)
        self.assertIsNone(recover(parent, correction=parent))
        for write in (
            RecordWrite(
                entity_id=entity.entity_id, operation="update", fields=[original]
            ),
            RecordWrite(
                entity_id=entity.entity_id, operation="create", fields=["unknown"]
            ),
        ):
            changed = corrected.model_copy(deep=True)
            changed.steps[0].record_writes = [write]
            self.assertIsNone(recover(changed))
        self.catalog["sources"][0]["origin"] = "existing"
        with self.assertRaises(ModelValidationError):
            recover(corrected)
