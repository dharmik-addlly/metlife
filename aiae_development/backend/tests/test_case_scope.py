"""Budget and correctness checks for scoped test-case generation and review."""

import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    _require_review_pass,
)
from core.v1.services.data_design.schemas import ScenarioPath
from core.v1.services.requirements.case_design import case_design_sources
from core.v1.services.requirements.story_generation import (
    _case_batches,
    case_review_focus,
    patch_review_level,
)
from tests.agent_stream_results import test_cases_result
from tests.test_data_design_lifecycle import flow_result, mapping_result, model_result


def designs():
    graph = flow_result().output
    graph.scenario_paths = [
        ScenarioPath(
            scenario_id=f"REQ-{n:03}-SC-01",
            trigger_step_id="STEP-001",
            result_step_ids=["STEP-002"],
        )
        for n in (1, 2)
    ]
    mapping = mapping_result().output
    mapping.target_entities.append(
        mapping.target_entities[0].model_copy(update={"entity_id": "ENT-002"})
    )
    mapping.mappings.append(
        mapping.mappings[0].model_copy(
            update={
                "mapping_id": "MAP-002",
                "source_id": "SRC-002",
                "target_entity_id": "ENT-002",
                "status": "confirmed",
                "requirement_ids": ["REQ-002"],
            }
        )
    )
    mapping.feature_feasibility.append(
        mapping.feature_feasibility[0].model_copy(
            update={"requirement_id": "REQ-002", "mapping_ids": ["MAP-002"]}
        )
    )
    model = model_result().output
    other = model.entities[0].model_copy(deep=True)
    other.entity_id = "ENT-002"
    other.fields[0].name = "unrelated_label"
    other.fields[0].mapping_ids = ["MAP-002"]
    other.fields.append(
        other.fields[0].model_copy(update={"name": "retained_key", "primary_key": True})
    )
    model.entities.append(other)
    return graph, mapping, model


def sources(graph, mapping, model):
    return tuple(
        AISource(uuid4(), kind, kind, "application/json", data.model_dump_json())
        for kind, data in (
            ("data_flow_design", graph),
            ("data_mapping_feasibility", mapping),
            ("entity_relationship_design", model),
        )
    )


class CaseScopeTests(unittest.TestCase):
    def test_bound_parallel_requests_and_keep_recovery_independent(self):
        counts = (6, 8, 6, 7, 8, 6, 11, 7, 5, 7, 6, 6)
        scenarios = {
            f"REQ-{n:03}": {str(i) for i in range(count)}
            for n, count in enumerate(counts, 1)
        }
        groups = _case_batches(set(scenarios), scenarios, simple=False, width=8)
        self.assertEqual(len(groups), 8)
        self.assertCountEqual(
            [key for group in groups for key in group], list(scenarios)
        )
        for group in groups:
            self.assertLessEqual(len(group), 2)
            self.assertLessEqual(sum(len(scenarios[key]) for key in group), 13)
        self.assertEqual(
            len(_case_batches(set(scenarios), scenarios, simple=False)), 12
        )
        large = {key: set(map(str, range(10))) for key in scenarios}
        self.assertEqual(
            len(_case_batches(set(large), large, simple=False, width=8)), 12
        )

    def test_scoped_design_keeps_rules_keys_and_referenced_entities(self):
        graph, mapping, model = designs()
        original = sources(graph, mapping, model)
        flow, fields, er = case_design_sources(original, {"REQ-001"})
        self.assertIn("REQ-001-SC-01", flow.content)
        self.assertNotIn("REQ-002-SC-01", flow.content)
        self.assertIn(graph.steps[0].failure_handling[0], flow.content)
        self.assertNotIn("MAP-002", fields.content)
        self.assertIn("MAP-001", fields.content)
        self.assertIn("retained_key", er.content)
        self.assertNotIn("unrelated_label", er.content)
        self.assertIn("unrelated_label", original[2].content)
        self.assertFalse(any(s.cacheable for s in (flow, fields, er)))
        graph.steps[0].input_ids.append("ENT-002")
        _, fields, er = case_design_sources(sources(graph, mapping, model), {"REQ-001"})
        self.assertIn("MAP-002", fields.content)
        self.assertIn("unrelated_label", er.content)

    def test_incomplete_or_inconsistent_design_keeps_original_input(self):
        graph, mapping, model = designs()
        original = sources(graph, mapping, model)
        partial = original[:2]
        self.assertIs(case_design_sources(partial, {"REQ-001"}), partial)
        self.assertIs(case_design_sources(original, {"REQ-003"}), original)
        mapping.feature_feasibility[0].mapping_ids.append("MAP-404")
        inconsistent = sources(graph, mapping, model)
        self.assertIs(case_design_sources(inconsistent, {"REQ-001"}), inconsistent)

    def test_legacy_design_with_omitted_defaults_is_left_intact(self):
        graph, mapping, model = sources(*designs())
        data = json.loads(graph.content)
        del data["non_flow_scenarios"]
        legacy = (replace(graph, content=json.dumps(data)), mapping, model)
        self.assertIs(case_design_sources(legacy, {"REQ-001"}), legacy)

    def test_review_calls_out_missing_branch_and_optional_only_proof(self):
        draft = test_cases_result().output
        draft.cases = draft.cases[:2]
        first, second = draft.cases
        first.title = "Select S6/S7"
        first.steps = ["Choose S6."]
        first.expected_result = "The S6 and S7 choices are shown."
        first.mandatory = False
        checklist = set(first.scenario_ids)
        focus = case_review_focus(draft, checklist)
        self.assertIn('"TC-001": ["S7"]', focus)
        self.assertIn(first.scenario_ids[0], focus)
        self.assertNotIn(second.scenario_ids[0], focus)
        first.steps.append("Choose S7.")
        second.scenario_ids = first.scenario_ids
        focus = case_review_focus(draft, checklist)
        self.assertNotIn(first.case_id, focus)
        self.assertNotIn(first.scenario_ids[0], focus)
        second.preconditions = ["Post-deployment: wait for operational data"]
        self.assertIn(first.scenario_ids[0], case_review_focus(draft, checklist))

    def test_only_small_routine_patches_use_normal_reasoning(self):
        draft = test_cases_result().output
        draft.cases = draft.cases[:1]
        case = draft.cases[0]
        checklist = set(case.scenario_ids)
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            self.assertEqual(patch_review_level(draft, checklist), "medium")
            self.assertEqual(
                patch_review_level(draft, checklist | {str(i) for i in range(17)}),
                "high",
            )
            case.preconditions.append("Blocked until: a decision is taken")
            self.assertEqual(patch_review_level(draft, checklist), "high")
            case.preconditions.clear()
            case.category = "permission"
            self.assertEqual(patch_review_level(draft, checklist), "high")

    def test_failed_coverage_stays_with_blocker_and_other_cases_still_block(self):
        draft = test_cases_result().output
        draft.cases = draft.cases[:2]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case.scenario_ids[0],
                    candidate_location=case.case_id,
                    status="missing",
                    explanation="No observed result",
                )
                for case in draft.cases
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="TC-001",
                    location="/cases/0/steps",
                    issue="Branch missing",
                    evidence="A route is required",
                    correction="Execute this route",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        with self.assertRaises(QualityReviewError) as caught:
            _require_review_pass(
                review,
                draft,
                draft.model_dump_json(),
                {},
                {c.scenario_ids[0] for c in draft.cases},
                bind_coverage_subjects=False,
            )
        failure = caught.exception
        self.assertEqual(len(failure.review.findings), 2)
        for case in draft.cases:
            repair = failure.item_reviews[case.case_id]
            self.assertEqual(len(repair.findings), 1)
            self.assertEqual(
                [check.evidence for check in repair.coverage], case.scenario_ids
            )
