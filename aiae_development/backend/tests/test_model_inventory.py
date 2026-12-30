"""Prevent ambiguous field lineage from being mistaken for confirmed imports."""

from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.data_design.evidence import DataDesignEvidence, EvidenceItem
from core.v1.services.data_design.generation import (
    DataDesignGenerationService,
    _design_request,
    _DesignInputs,
    _DesignUsage,
)
from core.v1.services.data_design.mapping_batches import (
    QualifiedPlan,
    QualifiedRoute,
    RouteDecision,
    RouteDecisions,
    can_plan_entities,
    prepare_plan,
)
from core.v1.services.data_design.model_integrity import GeneratedCreationField
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import DataSourceCatalog, RecordWrite
from core.v1.services.data_design.specs import FLOW_SPEC
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
)
from utils.v1.enum import ArtifactClassification


class ModelInventoryTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.catalog = data_sources_result().output
        self.mapping = mapping_result().output
        self.flow = flow_result().output
        self.write = RecordWrite(
            entity_id="ENT-001", operation="create", fields=["consent_status"]
        )
        self.flow.steps[0].record_writes = [self.write]

    def inventory(self):
        return MappingInventory.build(
            self.catalog.model_dump(), self.mapping.model_dump()
        )

    def evidence(self):
        def source(kind, content):
            row = AISource(uuid4(), kind, kind, "application/json", content)
            return EvidenceItem(row.artifact_id, uuid4(), "hash", row)

        return DataDesignEvidence(
            uuid4(),
            ArtifactClassification.INTERNAL,
            "flow",
            (
                source("data_source_catalog", self.catalog.model_dump_json()),
                source("data_mapping_feasibility", self.mapping.model_dump_json()),
                source("context_package", "Context"),
                source("requirement_baseline", "## REQ-001 · Original"),
            ),
            None,
            (),
            None,
        )

    def test_each_creation_requires_its_own_mandatory_field(self):
        self.write.fields = ["other"]
        self.flow.steps[1].record_writes = [
            self.write.model_copy(update={"fields": ["consent_status"]})
        ]
        self.flow.steps[1].output_ids = ["ENT-001"]
        with self.assertRaises(DataDesignValidationError) as raised:
            DataDesignGenerationService._render(
                FLOW_SPEC, self.flow, self.evidence(), {"REQ-001"}
            )
        self.assertIn("STEP-001", raised.exception.detail)
        self.assertIn("consent_status", raised.exception.detail)
        self.assertNotIn("STEP-002", raised.exception.detail)
        self.mapping.target_entities[0].fields[0].required = False
        self.inventory().check_required(self.flow)
        self.write.operation = "delete"
        self.assertEqual(len(self.inventory().creations(self.flow)), 1)

    def test_update_requires_known_changed_fields_only(self):
        self.write.operation = "update"
        self.mapping.target_entities[0].fields.append(
            self.mapping.target_entities[0]
            .fields[0]
            .model_copy(update={"name": "other"})
        )
        self.inventory().check_required(self.flow)
        self.write.fields = ["unknown"]
        with self.assertRaises(DataDesignValidationError) as error:
            self.inventory().check_required(self.flow)
        self.assertIn("unknown fields", error.exception.detail)

    async def test_approved_generated_target_with_no_source_needs_review(self):
        self.mapping.mappings = []
        contract = self.inventory()
        job = contract.creations(self.flow)[0]
        self.assertEqual(job.unbound, {"consent_status"})
        self.assertFalse(job.owners)
        self.assertFalse(job.missing)
        self.assertIn("ENT-001", contract.review_focus(self.flow))
        contract.check_required(self.flow)
        evidence = self.evidence()
        request = _design_request(FLOW_SPEC, evidence, (), None)
        for total in (0, 100):
            inputs = _DesignInputs(
                request,
                FLOW_SPEC,
                evidence,
                {"REQ-001"},
                {f"REQ-001-SC-{i:02}" for i in range(total)},
            )
            reviewer = "review_flow" if inputs.split_flow else "review_artifact"
            with patch(
                "core.v1.services.data_design.generation." + reviewer,
                new_callable=AsyncMock,
                return_value=flow_result(),
            ) as review:
                await inputs.review(
                    _DesignUsage(AsyncMock()),
                    self.flow,
                    attempt=0,
                    recovery=False,
                    repair=None,
                    model_repair=None,
                    retrying_flow=False,
                    validation_error=None,
                    progress=None,
                    storage=None,
                )
            guidance = review.await_args.kwargs["write_focus" if total else "focus"]
            self.assertIn("STEP-001", guidance)
            self.assertIn("ENT-001", guidance)
            self.assertIn("without an import column", guidance)

    def test_ownership_requires_authority_and_confirmed_catalog_field(self):
        self.mapping.mappings[0].status = "confirmed"
        self.assertEqual(self.inventory().review_focus(self.flow), "")
        self.assertFalse(self.inventory().owners)
        s = self.catalog.sources[0]
        s.origin = "application_created"
        self.assertFalse(self.inventory().owners)
        s.creation_authority = "Application owns the business decision record."
        self.assertEqual(self.inventory().owners, {"ENT-001": {"SRC-001"}})
        self.write.fields.append("event_id")
        check = self.inventory().creations(self.flow)[0]
        self.assertEqual(check.extensions, {"event_id"})
        self.assertFalse(check.unbound)
        self.assertIn("SRC-001", self.inventory().review_focus(self.flow))
        self.mapping.mappings[0].status = "suggested"
        self.assertFalse(self.inventory().owners)
        self.assertIn("MAP-001", self.inventory().review_focus(self.flow))
        self.mapping.mappings[0].status = "confirmed"
        self.mapping.mappings[0].source_field = "invented"
        self.assertFalse(self.inventory().owners)

    def test_legacy_and_read_only_paths_do_not_imply_creation(self):
        self.flow.steps[0].record_writes = []
        self.mapping.target_entities[0].state_role = "review"
        self.flow.steps[0].output_ids = []
        self.flow.steps[1].input_ids = []
        self.assertEqual(self.inventory().missing_roles(self.flow), [])
        self.assertEqual(self.inventory().creations(self.flow), [])
        self.flow.steps[0].input_ids = []
        self.assertEqual(
            self.inventory().missing_roles(self.flow), ["ENT-001 (review)"]
        )

    def test_generated_write_only_explains_its_own_field_and_step(self):
        self.mapping.mappings[0].status = "confirmed"
        change = GeneratedCreationField(
            step_id="STEP-001",
            entity_id="ENT-001",
            field="event_id",
            source_id="SRC-001",
        )
        contract = self.inventory()
        self.write.fields.append("event_id")
        contract.check_required(self.flow, change)
        self.assertEqual(contract.review_focus(self.flow, change), "")
        self.write.fields.append("unknown_value")
        other = self.write.model_copy(update={"fields": ["consent_status", "event_id"]})
        self.flow.steps[1].record_writes = [other]
        guidance = contract.review_focus(self.flow, change)
        self.assertIn('["STEP-001","ENT-001",0,["unknown_value"],', guidance)
        self.assertIn('["STEP-002","ENT-001",0,["event_id"],', guidance)
        self.write.fields.remove("event_id")
        with self.assertRaises(DataDesignValidationError) as missing:
            contract.check_required(self.flow, change)
        self.assertIn("STEP-001", missing.exception.detail)
        self.assertIn("event_id", missing.exception.detail)

    async def test_owner_route_and_generated_write_need_fresh_reviews(self):
        graph = self.flow.business_flow()
        key = graph.scenario_paths[0].scenario_id
        source = AISource(
            uuid4(),
            "prior",
            "data_flow_design",
            "application/json",
            graph.model_dump_json(),
        )
        evidence = replace(
            self.evidence(),
            prior=EvidenceItem(source.artifact_id, uuid4(), "hash", source),
            prior_reviewed=True,
            review_messages=(
                AIMessage("user", "Clarify the outcome.", revision_target=key),
            ),
            generated_write=GeneratedCreationField(
                step_id="STEP-001",
                entity_id="ENT-001",
                field="event_id",
                source_id="SRC-001",
            ),
        )
        request = _design_request(FLOW_SPEC, evidence, (), None)
        cases = {key, *(f"REQ-001-SC-{n:02}" for n in range(50))}
        inputs = _DesignInputs(request, FLOW_SPEC, evidence, {"REQ-001"}, cases)
        self.assertIn(key, inputs.requested_paths)
        with patch(
            "core.v1.services.data_design.generation.review_flow",
            new_callable=AsyncMock,
            return_value=flow_result(),
        ) as reviewer:
            await inputs.review(
                _DesignUsage(AsyncMock()),
                graph,
                attempt=0,
                recovery=False,
                repair=None,
                model_repair=None,
                retrying_flow=False,
                validation_error=None,
                progress=None,
                storage=None,
            )
        self.assertNotIn("reviewed_parent", reviewer.await_args.kwargs)
        self.assertNotIn("selected_scenario", reviewer.await_args.kwargs)

    def test_route_selection_cannot_change_or_duplicate_a_binding(self):
        routes = [
            QualifiedRoute(
                source="SRC-001.a.b",
                target=f"ENT-{n:03}.t.f",
                consumers=["REQ-001", "REQ-005"],
            ).expand()
            for n in (1, 2)
        ]
        row = RouteDecision(
            route=1,
            transform="Map text.",
            nulls="Reject missing values.",
            status="suggested",
            citations=["[ref-1]"],
        )
        second = row.model_copy(update={"route": 2, "status": "missing"})
        decisions = RouteDecisions(mappings=[second, row])
        rows = decisions.expand(routes, {"[ref-1]": "original"}).mappings
        self.assertEqual([r.target_entity_id for r in rows], ["ENT-001", "ENT-002"])
        self.assertEqual([r.status for r in rows], ["suggested", "missing"])
        self.assertEqual(rows[0].source_field, "a.b")
        self.assertEqual(rows[1].target_field, "t.f")
        self.assertEqual(rows[0].requirement_ids, ["REQ-001", "REQ-005"])
        self.assertEqual(rows[1].source_references, ["original"])
        for bad in ([row], [row, row], [second, row.model_copy(update={"route": 3})]):
            with self.assertRaises(DataDesignValidationError):
                RouteDecisions(mappings=bad).expand(routes, {"[ref-1]": "original"})
        with self.assertRaises(DataDesignValidationError):
            decisions.expand(routes, {})
        with self.assertRaises(ValidationError):
            RouteDecision.model_validate({**row.model_dump(), "route": True})

    async def test_mixed_catalog_plan_reuses_only_verified_endpoints(self):
        first = self.catalog.sources[0]
        for n in (2, 3):
            self.catalog.sources.append(
                first.model_copy(
                    update={
                        "source_id": f"SRC-{n:03}",
                        "origin": "application_created",
                        "fields": [
                            first.fields[0].model_copy(update={"name": f"x.{i}"})
                            for i in range(33)
                        ],
                        "creation_authority": "Approved scope requires local state.",
                    }
                )
            )
        self.assertTrue(can_plan_entities(self.catalog))
        provider = AsyncMock()
        req = AIRequest(
            "Map",
            (),
            (
                AISource(
                    uuid4(), "req", "requirement_baseline", "text/plain", "REQ-001"
                ),
            ),
            DataSourceCatalog,
            "offline",
            "test",
            "low",
        )
        plan = QualifiedPlan(
            target_entities=self.mapping.target_entities,
            design_rationale="Preserve each field",
            routes=[
                QualifiedRoute(
                    source=f"{s.source_id}.{f.name}",
                    target="ENT-001.consent_status",
                    consumers=["REQ-001"],
                )
                for s in self.catalog.sources
                for f in s.fields
            ],
        )
        provider.generate.return_value = _agent_result(plan, "ok")
        storage = MemoryArtifactStorage()
        for _ in range(2):
            await prepare_plan(provider, req, self.catalog, {"REQ-001"}, storage)
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, QualifiedPlan
        )
        provider.generate.assert_awaited_once()
        self.catalog.sources[-1].creation_authority = None
        self.assertFalse(can_plan_entities(self.catalog))
