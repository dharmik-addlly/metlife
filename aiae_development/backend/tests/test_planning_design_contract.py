"""Verify the approved cross-stage inputs delivered to the first TaskPlan writer.

Compare the governed artifacts and the compact request. Exercise recovery,
legacy evidence, unique-field overrides, and the independent review boundary.
"""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.model_draft import expand_model
from core.v1.services.delivery_stages.schemas import ArchitectureEvidence
from core.v1.services.lifecycle.evidence_service import PriorEvidence
from core.v1.services.planning.design_contract import plan_design_sources
from core.v1.services.planning.drafting import (
    _draft_tasks,
    _planning_fixtures,
    _planning_sources,
)
from core.v1.services.planning.schemas import PlanningObligations, TaskPlan
from core.v1.services.prototype.draft_cache import _initial_draft_request
from tests import test_planning_drafting as planning
from tests.delivery_stage_results import dataset
from tests.planning_results import task_plan
from tests.test_architecture_review import large_design as architecture
from tests.test_architecture_review import request
from tests.test_data_design_lifecycle import flow_result
from tests.test_er_decisions import large_design


def source(kind, body):
    return AISource(uuid4(), kind, kind, "application/json", body)


def unpack(value):
    if isinstance(value, dict):
        if value.keys() == {"columns", "rows"}:
            return [
                dict(zip(value["columns"], map(unpack, row), strict=True))
                for row in value["rows"]
            ]
        return {key: unpack(item) for key, item in value.items()}
    return [unpack(v) for v in value] if isinstance(value, list) else value


class PlanningDesignContractTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        mapping, decisions = large_design()
        mapping.unresolved_questions = []
        model = expand_model(decisions, mapping)
        model.unresolved_questions = []
        for f in model.entities[0].fields:
            f.rationale = "Preserve the ER-specific decision for " + f.name
        model.entities[0].fields[0].unique = True
        model.entities[0].fields[0].required = not model.entities[0].fields[0].required
        self.clause = "Verify the selected workspace role before performing the action."
        arch = architecture()
        baseline = source(
            "requirement_baseline", "## REQ-001 · Example\n" + self.clause
        )
        for view in arch.views:
            for node in view.nodes:
                node.evidence.append(
                    ArchitectureEvidence(
                        reference_id=str(baseline.artifact_id), quote=self.clause
                    )
                )
        self.raw = (
            baseline,
            source("architecture_design", arch.model_dump_json()),
            source("data_mapping_feasibility", mapping.model_dump_json()),
            source("entity_relationship_design", model.model_dump_json()),
            source("data_flow_design", flow_result().output.model_dump_json()),
            source("synthetic_dataset", dataset().model_dump_json()),
        )
        self.approved, checks = _planning_fixtures(
            self.raw, {"TC-001": "Use a contact without confirmed consent."}
        )
        self.assertFalse(checks)
        self.assertIn("planning_fixture_index", [s.category for s in self.approved])
        self.review = _planning_sources(self.approved)
        self.request = replace(request(*self.review), response_schema=TaskPlan)

    def test_first_writer_inherits_exact_contracts_and_keeps_overrides(self):
        draft = _initial_draft_request(
            self.request,
            self.request,
            (),
            recheck=False,
            first_application=False,
            light_first_review=False,
            planning_inputs=self.approved,
        )
        by_kind = {s.category: s for s in draft.sources}
        er = by_kind["entity_relationship_design"].content
        self.assertIn("mapped_field_contracts", er)
        self.assertIn("ER-specific decision", er)
        self.assertIn("unique", er)
        expected = {s.category: s for s in self.raw}
        projected = json.loads(er)
        decoded = unpack(projected["evidence"])
        decoded.pop("mapped_field_contract")
        mapping = json.loads(expected["data_mapping_feasibility"].content)
        bindings = {}
        for item in mapping["mappings"]:
            bindings.setdefault(
                (item["target_entity_id"], item["target_field"]), []
            ).append(item["mapping_id"])
        fields = {
            (entity["entity_id"], field["name"]): field
            for entity in mapping["target_entities"]
            for field in entity["fields"]
        }
        for entity in decoded["entities"]:
            if entity.pop("mapped_field_contracts", False):
                overrides = entity.pop("field_contract_overrides", {})
                for field in entity["fields"]:
                    name = field["name"]
                    key = entity["entity_id"], name
                    if name in overrides:
                        field.update(overrides[name])
                    else:
                        field.update(
                            {
                                prop: fields[key][prop]
                                for prop in ("data_type", "required")
                            }
                        )
                        field["mapping_ids"] = bindings[key]
        self.assertEqual(
            decoded, json.loads(expected["entity_relationship_design"].content)
        )
        arch = by_kind["architecture_design"].content
        self.assertIn("evidence_by_number", arch)
        self.assertEqual(arch.count(self.clause), 1)
        fixture = json.loads(by_kind["planning_fixture_index"].content)
        self.assertIn("TC-001", str(fixture["scenario_coverage"]))
        self.assertNotIn("rows", fixture["tables"][0])
        self.assertNotIn(
            "mapped_field_contracts",
            next(
                s.content
                for s in self.review
                if s.category == "entity_relationship_design"
            ),
        )
        self.assertGreater(
            sum(len(s.content) for s in self.review),
            sum(len(s.content) for s in draft.sources),
        )

    async def test_review_receives_all_original_fixture_rows(self):
        evidence = planning.PlanningDraftingTests().evidence(
            "## TC-001\n- **Expected result:** Use a contact without confirmed consent."
        )
        baseline, *design = self.raw
        evidence = replace(
            evidence,
            artifact_id=baseline.artifact_id,
            object_id=baseline.artifact_id,
            source=baseline,
            additional=(
                *evidence.additional,
                *(
                    PriorEvidence(
                        artifact_id=s.artifact_id,
                        object_id=s.artifact_id,
                        source=s,
                        checksum_sha256="fixture",
                        classification=evidence.classification,
                    )
                    for s in design
                ),
            ),
        )
        plan = task_plan()
        outcomes = PlanningObligations(
            criteria=[c for task in plan.tasks for c in task.source_criteria]
        )
        with patch(
            "core.v1.services.planning.drafting.reviewed_draft", new_callable=AsyncMock
        ) as review:
            review.return_value = plan
            await _draft_tasks(
                AsyncMock(),
                evidence,
                None,
                storage=None,
                source_documents=(),
                prepared_outcomes=outcomes,
            )
        call = review.await_args
        self.assertIn(self.raw[-1], call.kwargs["review_request"].sources)
        self.assertNotIn(self.raw[-1], call.args[1].sources)
        self.assertIn(
            "planning_fixture_index", {s.category for s in call.args[1].sources}
        )

    def test_recheck_ambiguous_identity_and_unverified_fixtures_preserve_evidence(self):
        self.assertIs(
            _initial_draft_request(
                self.request,
                self.request,
                (),
                recheck=True,
                first_application=False,
                light_first_review=False,
                planning_inputs=self.approved,
            ),
            self.request,
        )
        for raw in (
            self.approved[:-1],
            (*self.approved, self.approved[2]),
            tuple(
                replace(s, content=s.content.encode())
                if s.category == "entity_relationship_design"
                else s
                for s in self.approved
            ),
            tuple(
                replace(s, artifact_id=uuid4())
                if s.category == "data_mapping_feasibility"
                else s
                for s in self.approved
            ),
        ):
            self.assertIs(plan_design_sources(raw, self.review), self.review)
        recovery = replace(self.request, recovery=True)
        self.assertIs(
            _initial_draft_request(
                recovery,
                recovery,
                (),
                recheck=False,
                first_application=False,
                light_first_review=False,
                planning_inputs=self.approved,
            ),
            recovery,
        )

    def test_unknown_architecture_evidence_and_er_field_owner_widen_locally(self):
        for category in ("architecture_design", "data_mapping_feasibility"):
            original = next(s for s in self.approved if s.category == category)
            data = json.loads(original.content)
            if category == "architecture_design":
                data["views"][0]["nodes"][0]["evidence"] = [
                    {"reference_id": str(uuid4()), "quote": self.clause}
                ]
                audited = category
            else:
                data["target_entities"].append(data["target_entities"][0])
                audited = "entity_relationship_design"
            inputs = tuple(
                replace(s, content=json.dumps(data)) if s is original else s
                for s in self.approved
            )
            request = _planning_sources(inputs)
            after = plan_design_sources(inputs, request)
            before = next(s for s in request if s.category == audited)
            self.assertIs(next(s for s in after if s.category == audited), before)
