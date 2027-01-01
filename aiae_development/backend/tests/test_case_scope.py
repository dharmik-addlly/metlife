"""Budget and correctness checks for scoped test-case generation and review."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    _group_item_findings,
    _require_review_pass,
)
from core.v1.services.agents.runtime.quality_review_models import ReviewFinding
from core.v1.services.data_design.evidence import compact_flow_sources
from core.v1.services.data_design.schemas import (
    DataFlowScenarioExclusion,
    RecordWrite,
    ScenarioPath,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.services.prototype.screen_review import screen_evidence
from core.v1.services.requirements import generation_service as gen
from core.v1.services.requirements.baseline_contract import enforce_case_policy
from core.v1.services.requirements.case_baseline import deferred_tests
from core.v1.services.requirements.case_design import case_design_sources
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_generation import (
    _case_assignments,
    _case_batches,
    _case_sources,
    case_patch_feedback,
    case_review_focus,
    case_review_scope,
    case_review_sources,
    group_case_review,
    independent_case_owners,
    owner_case_review_scope,
    patch_review_level,
    review_case_groups,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, test_cases_result
from tests.test_data_design_lifecycle import flow_result, mapping_result, model_result
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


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
    def test_case_evidence_keeps_exact_scenario_fields_and_sensitive_controls(self):
        fields = ("specified", "Check owner access", "User A", "Open a task", "Denied")
        labels = ("Coverage status", "Coverage rationale", "Given", "When", "Then")
        rows = "".join(
            f"- **{key}:** {value}\n" for key, value in zip(labels, fields, strict=True)
        )
        text = "# Requirement Story Baseline\n" + "".join(
            f"## REQ-{i:03} · Owner\n- **Type:** functional\n"
            f"### Acceptance scenarios\n### REQ-{i:03}-SC-01 · Permission · Access\n\n"
            + rows
            for i in range(1, 4)
        )
        source = AISource(uuid4(), "BRD", "requirement_baseline", "text/markdown", text)
        (packed,) = _case_sources((source,), {"REQ-001"})
        self.assertLess(len(packed.content), len(text))
        self.assertEqual(
            [
                json.loads(line)
                for line in packed.content.splitlines()
                if line.startswith("[")
            ],
            [list(fields)] * 3,
        )
        self.assertEqual(packed.content.count("· Permission · Access"), 3)
        self.assertEqual(case_review_sources((source,), None, None), (packed,))
        self.assertEqual(source.content, text)

    def test_balanced_assignments_keep_each_scenario_and_shared_rules(self):
        counts = (7, 8, 6, 14, 21, 5, 8, 6, 6, 5, 9, 5)
        scenarios = {
            f"REQ-{i:03}": {f"REQ-{i:03}-SC-{j:02}" for j in range(1, n + 1)}
            for i, n in enumerate(counts, 1)
        }
        text = "# Requirement Story Baseline\n" + "".join(
            f"## {owner} · Controls\n- **Type:** functional\n"
            "### Acceptance scenarios\n"
            + "".join(
                f"### {key} · Positive · Check\n\n"
                "- **Coverage status:** specified\n"
                "- **Coverage rationale:** Required\n"
                f"- **Given:** {key[-2:]}\n- **When:** Submit\n- **Then:** Accept\n"
                for key in sorted(ids)
            )
            for owner, ids in scenarios.items()
        )
        source = AISource(uuid4(), "BRD", "requirement_baseline", "text/markdown", text)
        batches = _case_batches(set(scenarios), scenarios, simple=False, width=8)
        jobs = _case_assignments(batches, scenarios, (source,), 8)
        self.assertEqual(len(jobs), 8)
        self.assertEqual(max(len(ids) for _, ids in jobs), 14)
        self.assertCountEqual(
            [key for _, ids in jobs for key in ids], set().union(*scenarios.values())
        )
        for owners, ids in jobs:
            self.assertTrue(ids <= set().union(*(scenarios[k] for k in owners)))
            if owners == ("REQ-005",):
                (scoped,) = _case_sources((source,), set(owners), assigned=ids)
                self.assertIn("Accept", scoped.content)
                for key in ids:
                    self.assertIn(f"### {key} · Positive · Check", scoped.content)
                self.assertEqual(
                    scoped.content.count('["specified"')
                    + scoped.content.count("**Given:**"),
                    len(ids),
                )
                self.assertLess(len(scoped.content), len(text))

    def test_pairing_small_stories_keeps_the_largest_draft_independent(self):
        scenarios = {
            f"REQ-{i:03}": set(map(str, range(count)))
            for i, count in enumerate((2, 3, 6, 11), 1)
        }
        groups = _case_batches(set(scenarios), scenarios, simple=False, width=3)
        self.assertEqual(groups, [("REQ-004",), ("REQ-003",), ("REQ-001", "REQ-002")])

    def test_large_business_documents_and_large_draft_need_room_for_parallel_review(
        self,
    ):
        draft = test_cases_result().output
        template = draft.cases[0]
        draft.cases = [
            template.model_copy(
                update={
                    "case_id": f"TC-{i:03d}",
                    "requirement_ids": [f"REQ-{i:03d}"],
                    "scenario_ids": [f"REQ-{i:03d}-SC-01"],
                }
            )
            for i in range(1, 4)
        ]
        scenarios = {case.scenario_ids[0] for case in draft.cases}
        docs = tuple(
            AISource(uuid4(), name, "business_requirements", "text/plain", name * 4000)
            for name in ("A", "B")
        )

        def grouped():
            return group_case_review(docs, draft, scenarios)

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4),
            patch.object(gemini_config, "GEMINI_EVIDENCE_CHUNK_BYTES", 7500),
        ):
            self.assertFalse(grouped())
            for case in draft.cases:
                case.steps = ["Check boundary and permission."] * 120
            self.assertTrue(grouped())
            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
                self.assertFalse(grouped())
            docs = docs[:1]
            self.assertFalse(grouped())

    def test_mandatory_proof_requires_explicit_exception(self):
        draft = test_cases_result().output
        case = draft.cases[0]
        draft.cases = [case]
        case.mandatory = False
        key = case.scenario_ids[0]
        case.scenario_ids = [key]
        approved = (
            f"### {key} · Negative · Blank input\n- **Coverage status:** specified"
        )
        self.assertTrue(enforce_case_policy(draft, approved, {key}).cases[0].mandatory)
        self.assertFalse(case.mandatory)
        explicit = approved + "\n- **Mandatory:** No"
        self.assertFalse(enforce_case_policy(draft, explicit, {key}).cases[0].mandatory)
        case.preconditions = ["Blocked until: Who can restore an archived record?"]
        self.assertFalse(enforce_case_policy(draft, approved, {key}).cases[0].mandatory)

    def test_optional_deferrals_do_not_block_test_plan_approval(self):
        from core.v1.services.requirements.case_coverage import assess_test_coverage

        case = test_cases_result().output.cases[0].model_copy(deep=True)
        key = case.scenario_ids[0]
        case.mandatory = False
        case.preconditions = ["Blocked until: access is confirmed."]
        approved = f"### {key} · Positive · Connected test"

        def coverage(approved=approved, cases=None):
            return assess_test_coverage(
                approved, {key}, [case] if cases is None else cases
            )

        self.assertEqual(coverage()["blocked"], [])
        self.assertEqual(coverage()["deferred"][0]["reasons"], case.preconditions)
        self.assertEqual(coverage(cases=[])["blocked"][0]["scenario_id"], key)
        self.assertTrue(coverage(approved + "\n- **Mandatory:** Yes")["blocked"])
        case.mandatory = True
        self.assertTrue(coverage()["blocked"])
        self.assertFalse(
            coverage(approved + "\n- **Test obligation:** optional")["blocked"]
        )
        case.preconditions = []
        self.assertEqual(coverage(), {"blocked": [], "deferred": []})

    def test_operational_measurement_preserves_mandatory_local_proof(self):
        draft = test_cases_result().output
        local, measurement = draft.cases[:2]
        local.mandatory = False
        measurement = measurement.model_copy(
            update={
                "scenario_ids": local.scenario_ids,
                "title": "Measure monthly availability",
                "mandatory": False,
                "audience": "technical",
                "business_workflow": None,
                "business_uat": None,
                "preconditions": [
                    "Post-deployment: Collect one month of service logs."
                ],
                "steps": ["Measure uptime for the full month."],
                "expected_result": "Availability is at least 99.9%.",
            }
        )
        draft.cases = [local, measurement]
        scenarios = set(local.scenario_ids)
        result = enforce_case_policy(draft, "", scenarios)
        self.assertTrue(result.cases[0].mandatory)
        self.assertFalse(result.cases[1].mandatory)
        rendered = RequirementsRenderer.test_cases(result, {"REQ-001"}, scenarios)
        self.assertEqual(
            deferred_tests(rendered.markdown),
            {measurement.case_id: measurement.preconditions[0]},
        )
        draft.cases = [measurement]
        focus = case_review_focus(draft, scenarios)
        self.assertIn(local.scenario_ids[0], focus)
        for prompt in (
            focus,
            render_prompt("test_cases/story_case_messages", "story_case_review"),
        ):
            self.assertIn("nonmandatory technical", prompt)
            self.assertIn("Post-deployment:", prompt)

    def test_owner_only_status_requires_independent_denial_and_preserves_other_cases(
        self,
    ):
        draft = test_cases_result().output
        case = draft.cases[0]
        owner = case.requirement_ids[0]
        draft.cases = [
            case.model_copy(
                update={
                    "category": "permission",
                    "title": "Prevent editing another user's record",
                    "steps": ["Update User B's record title as User A."],
                    "preconditions": ["Both accounts exist."],
                }
            )
        ]
        case = draft.cases[0]
        scenarios = set(case.scenario_ids)
        story = (
            f"## {owner} · Record management\n"
            "Users can manage only records belonging to their own account.\n"
            "An owner can change its status or update its title.\n"
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            enforce_case_policy(draft, story, scenarios)
        self.assertEqual(set(error.exception.item_reviews), {case.case_id})
        self.assertIn("status changes", error.exception.detail)
        enforce_case_policy(
            draft, story.replace("change its status", "read it"), scenarios
        )
        enforce_case_policy(draft, story.replace("manage only", "manage"), scenarios)
        case.steps.append("Check the response status code.")
        with self.assertRaises(ProviderUnavailableError):
            enforce_case_policy(draft, story, scenarios)
        case.steps.append("Change the status of User B's record as User A.")
        enforce_case_policy(draft, story, scenarios)

    def test_in_window_reminder_checks_each_recipient_and_accepts_boundary(self):
        draft = test_cases_result().output
        case = draft.cases[0]
        draft.cases = [case]
        case.preconditions = [
            "Test control: Fixed application clock set to 2026-05-10T12:00:00Z.",
            "Two tasks exist within their reminder window: "
            "(assigned to alice, due_date 2026-05-10T12:30:00Z) "
            "and (assigned to bob, due_date 2026-05-10T12:40:00Z).",
        ]
        case.steps = ["Set preferences for alice (60 minutes) and bob (15 minutes)."]
        with self.assertRaises(ProviderUnavailableError) as error:
            enforce_case_policy(draft, "", set(case.scenario_ids))
        self.assertIn("bob", error.exception.detail)
        self.assertEqual(set(error.exception.item_reviews), {case.case_id})
        case.preconditions[1] = case.preconditions[1].replace("12:40", "12:15")
        enforce_case_policy(draft, "", set(case.scenario_ids))
        case.preconditions[1] = case.preconditions[1].replace("within", "outside")
        case.preconditions[1] = case.preconditions[1].replace("12:15", "12:40")
        enforce_case_policy(draft, "", set(case.scenario_ids))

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

    def test_missing_scenario_expands_the_writer_design_even_when_owner_has_a_path(
        self,
    ):
        graph, mapping, model = designs()
        approved = sources(graph, mapping, model)
        assigned = {"REQ-001-SC-01", "REQ-001-SC-02"}
        projected = _case_sources(approved, {"REQ-001"}, assigned=assigned)
        for original in approved:
            outgoing = next(
                s for s in projected if s.artifact_id == original.artifact_id
            )
            if original.category == "data_flow_design":
                from core.v1.services.requirements.story_generation import case_evidence

                self.assertEqual(
                    outgoing.content, case_evidence((original,))[0].content
                )
            else:
                self.assertEqual(outgoing.content, original.content)
            self.assertEqual(outgoing.scope_fallback, "flow_scope")

    def test_mapping_scope_excludes_unrelated_confirmed_rows_on_shared_source(self):
        graph, mapping, model = designs()
        unrelated = mapping.mappings[0].model_copy(
            update={
                "mapping_id": "MAP-099",
                "target_entity_id": "ENT-099",
                "target_field": "other_field",
                "requirement_ids": ["REQ-099"],
                "status": "confirmed",
            }
        )
        mapping = mapping.model_copy(
            update={"mappings": [*mapping.mappings, unrelated]}
        )
        projected = _case_sources(
            sources(graph, mapping, model),
            {"REQ-001"},
            assigned={"REQ-001-SC-01"},
        )
        packed_mapping = next(
            s for s in projected if s.category == "data_mapping_feasibility"
        )
        self.assertNotIn("MAP-099", packed_mapping.content)

    def test_flow_scope_accepts_owner_whose_scenarios_are_all_non_flow(self):
        graph, mapping, model = designs()
        graph.scenario_paths = [
            p for p in graph.scenario_paths if not p.scenario_id.startswith("REQ-001-")
        ]
        graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(
                scenario_id="REQ-001-SC-01", reason="External release check"
            )
        ]
        projected = _case_sources(
            sources(graph, mapping, model),
            {"REQ-001"},
            assigned={"REQ-001-SC-01"},
        )
        flow = next(s for s in projected if s.category == "data_flow_design")
        self.assertIsNone(flow.scope_fallback)

    def test_external_scenario_needs_exactly_one_disposition(self):
        graph, mapping, model = designs()
        assigned = {"REQ-001-SC-01", "REQ-001-SC-02"}
        graph.non_flow_scenarios = [
            DataFlowScenarioExclusion(
                scenario_id="REQ-001-SC-02", reason="External release check"
            )
        ]
        approved = sources(graph, mapping, model)
        local = case_design_sources(approved, {"REQ-001"}, required_scenarios=assigned)
        self.assertNotEqual(local[0].content, approved[0].content)
        self.assertIn("External release check", local[0].content)
        graph.non_flow_scenarios.append(graph.non_flow_scenarios[0])
        ambiguous = sources(graph, mapping, model)
        self.assertIs(
            case_design_sources(ambiguous, {"REQ-001"}, required_scenarios=assigned),
            ambiguous,
        )

    def test_write_to_unknown_field_preserves_full_design(self):
        graph, mapping, model = designs()
        graph.steps[0].record_writes = [
            RecordWrite(
                entity_id="ENT-001", operation="update", fields=["missing_field"]
            )
        ]
        evidence = sources(graph, mapping, model)
        self.assertIs(case_design_sources(evidence, {"REQ-001"}), evidence)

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

    def test_screen_review_scopes_before_packing_and_keeps_shared_inputs(self):
        original = sources(*designs())
        packed = compact_flow_sources(original, include_flow=True, include_er=True)
        request = AIRequest(
            "Check", (), packed, ArtifactQualityReview, "offline", "v1", "medium"
        )
        self.assertNotEqual(packed, original)
        local = screen_evidence(request, {"REQ-001"}, original)
        self.assertIn("REQ-001-SC-01", local.sources[0].content)
        self.assertNotIn("REQ-002-SC-01", local.sources[0].content)
        self.assertIn("REQ-002-SC-01", request.sources[0].content)
        self.assertIn("retained_key", local.sources[2].content)
        self.assertEqual(
            screen_evidence(request, {"REQ-999"}, original).sources, packed
        )
        unrelated = tuple(replace(s, artifact_id=uuid4()) for s in original)
        self.assertEqual(
            screen_evidence(request, {"REQ-001"}, unrelated).sources, packed
        )

    def test_incomplete_or_inconsistent_design_keeps_original_input(self):
        graph, mapping, model = designs()
        original = sources(graph, mapping, model)
        partial = original[:2]
        self.assertIs(case_design_sources(partial, {"REQ-001"}), partial)
        self.assertIs(case_design_sources(original, {"REQ-003"}), original)
        mapping.feature_feasibility[0].mapping_ids.append("MAP-404")
        inconsistent = sources(graph, mapping, model)
        self.assertIs(case_design_sources(inconsistent, {"REQ-001"}), inconsistent)

    def test_legacy_architecture_keeps_scoped_data_and_reports_full_input(self):
        source = AISource(
            uuid4(), "Architecture", "architecture_design", "application/json", "{}"
        )
        original = (*sources(*designs()), source)
        flow, mapping, er, architecture = case_design_sources(
            original, {"REQ-001"}, observe=True
        )
        self.assertNotIn("REQ-002-SC-01", flow.content)
        self.assertNotIn("MAP-002", mapping.content)
        self.assertNotIn("unrelated_label", er.content)
        self.assertEqual(architecture.content, source.content)
        self.assertEqual(architecture.scope_fallback, "architecture_scope")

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


class ParallelCaseReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_selected_case_reuses_only_verified_unchanged_scenarios(self):
        draft = test_cases_result()
        draft.output.cases = draft.output.cases[:3]
        for i, case in enumerate(draft.output.cases, 1):
            case.requirement_ids = [f"REQ-{i:03}"]
            case.scenario_ids = [f"REQ-{i:03}-SC-01"]
        owners = {c.requirement_ids[0] for c in draft.output.cases}
        scenarios = {c.scenario_ids[0] for c in draft.output.cases}
        source = AISource(
            uuid4(), "requirements", "requirement_baseline", "text/markdown", "Rules"
        )
        storage = MemoryArtifactStorage()
        system_id, thread = uuid4(), uuid4()
        provider = AsyncMock()
        classification = list(ArtifactClassification)[0]
        evidence = ApprovedEvidence(
            uuid4(),
            source.artifact_id,
            uuid4(),
            "a" * 64,
            classification,
            "initial",
            source,
            (),
            None,
        )

        async def run(snapshot, session):
            return await gen.RequirementsGenerationService._compose(
                system_id,
                thread,
                provider,
                storage,
                uuid4(),
                snapshot,
                gen.TEST_CASES_SPEC,
                session=session,
            )

        review = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=next(iter(scenarios)),
                        candidate_location="/cases/0/steps/0",
                        status="covered",
                        explanation="Checked",
                    )
                ],
                findings=[],
                decision_checks=[],
            ),
            "review",
        )
        with (
            patch.object(gen, "_approved_case_scope", return_value=(owners, scenarios)),
            patch.object(gen, "approved_source_documents", return_value=None),
            patch.object(gen, "generate_cases", return_value=draft),
            patch.object(gen, "group_case_review", return_value=False),
            patch.object(gen, "review_artifact", return_value=review) as checker,
        ):
            rendered, _, _, state = await run(evidence, AsyncMock())
            checksum = hashlib.sha256(rendered.markdown.encode()).hexdigest()
            baseline = AISource(
                uuid4(),
                "cases",
                "prior_test_case_baseline",
                "text/markdown",
                rendered.markdown,
            )
            prior = PriorEvidence(
                baseline.artifact_id, uuid4(), checksum, classification, baseline
            )
            await gen.record_case_review(
                storage, prior.artifact_id, state["case_review_binding"], checksum
            )
            change = draft.output.cases[0].model_copy(
                update={"title": "Check withdrawal before release"}
            )
            target = AIMessage(
                "user", "Clarify the case title", revision_target=change.case_id
            )
            updated = replace(
                evidence, prior=prior, review_messages=(target,), fingerprint="next"
            )
            provider.generate.return_value = replace(
                draft, output=gen.TestCaseRevisionOutput(cases=[change], retirements=[])
            )

            async def preserve(_provider, _request, result, *args, **kwargs):
                return result

            with patch.object(gen, "ensure_case_instructions", side_effect=preserve):
                for live, expected in [
                    (updated, set(change.scenario_ids)),
                    (
                        replace(updated, object_id=uuid4(), fingerprint="stale"),
                        scenarios,
                    ),
                ]:
                    with self.subTest(expect=expected):
                        await run(live, AsyncMock())
                        self.assertEqual(
                            checker.call_args.kwargs["required_coverage_ids"], expected
                        )
                        prior_text = (
                            provider.generate.call_args.args[0].sources[-1].content
                        )
                        self.assertEqual(
                            "## TC-002" in prior_text, expected == scenarios
                        )

    def test_selected_case_expands_dependencies_and_widens_structural_edits(self):
        before = test_cases_result().output
        before.cases = before.cases[:3]
        for i, case in enumerate(before.cases, 1):
            case.requirement_ids = [f"REQ-{i:03}"]
            case.scenario_ids = [f"REQ-{i:03}-SC-01"]
        scenarios = {c.scenario_ids[0] for c in before.cases}
        after = before.model_copy(deep=True)
        after.cases[0].steps.append("Check the record from TC-002.")
        self.assertEqual(
            owner_case_review_scope(before, after, "TC-001", scenarios)[0],
            {c.scenario_ids[0] for c in before.cases[:2]},
        )
        after.cases[0].mandatory = not before.cases[0].mandatory
        self.assertEqual(
            owner_case_review_scope(before, after, "TC-001", scenarios), (scenarios, "")
        )

    async def test_interrupted_patch_resumes_with_all_prior_findings_visible(self):
        draft = test_cases_result()
        draft.output.cases = draft.output.cases[:3]
        for i, case in enumerate(draft.output.cases, 1):
            case.requirement_ids = [f"REQ-{i:03d}"]
            case.scenario_ids = [f"REQ-{i:03d}-SC-01"]
        owners = {c.requirement_ids[0] for c in draft.output.cases}
        scenarios = {c.scenario_ids[0] for c in draft.output.cases}
        source = AISource(
            uuid4(), "approved", "requirement_baseline", "text/markdown", "Rules"
        )
        evidence = SimpleNamespace(
            source=source,
            system_version_id=uuid4(),
            fingerprint="approved",
            generation_messages=(),
            review_messages=(),
            additional=(),
            prior=None,
        )
        fixed = draft.output.model_copy(deep=True)
        fixed.cases[0].expected_result = "The contact is blocked before scheduling."
        fixed.cases[1].steps = ["Verify the recorded denial."]
        rejection = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=c.scenario_ids[0],
                        candidate_location=c.case_id,
                        status="covered",
                        explanation="Checked",
                    )
                    for c in draft.output.cases
                ],
                findings=[
                    dict(
                        item_key="TC-001",
                        location="TC-001",
                        issue="Missing timing",
                        evidence="The check precedes scheduling.",
                        correction="State when this is blocked.",
                        confidence="high",
                        severity="material",
                    ),
                    dict(
                        item_key="TC-002",
                        location="TC-002",
                        issue="Missing audit check",
                        evidence="The denial must be recorded.",
                        correction="Verify the recorded denial.",
                        confidence="high",
                        severity="material",
                    ),
                ],
                decision_checks=[],
            )
        )
        rejection.item_reviews = _group_item_findings(
            rejection.review, draft.output, []
        )
        storage = MemoryArtifactStorage()
        args = (uuid4(), uuid4(), SimpleNamespace(), storage, uuid4())

        async def run():
            return await gen.RequirementsGenerationService._compose(
                *args, evidence, gen.TEST_CASES_SPEC, session=SimpleNamespace()
            )

        with (
            patch.object(gen, "_approved_case_scope", return_value=(owners, scenarios)),
            patch.object(gen, "approved_source_documents", return_value=None),
            patch.object(gen, "generate_cases", return_value=draft) as writer,
            patch.object(
                gen, "repair_baseline", return_value=replace(draft, output=fixed)
            ),
            patch.object(
                gen,
                "ensure_case_instructions",
                return_value=replace(draft, output=fixed),
            ),
            patch.object(gen, "group_case_review", return_value=True),
            patch.object(
                gen,
                "review_case_groups",
                side_effect=rejection,
            ) as grouped,
            patch.object(
                gen,
                "review_artifact",
                side_effect=ProviderUnavailableError("provider_timeout"),
            ) as check,
        ):
            with self.assertRaises(ProviderUnavailableError) as stopped:
                await run()
            self.assertEqual(stopped.exception.error_code, "provider_timeout")
            grouped.assert_awaited_once()
            affected = {"REQ-001-SC-01", "REQ-002-SC-01"}
            self.assertEqual(check.call_args.kwargs["required_coverage_ids"], affected)
            first = check.call_args.args[1].messages
            self.assertIn("Missing timing", first[-2].text)
            self.assertIn("Missing audit check", first[-2].text)
            check.side_effect = None
            check.return_value = _agent_result(
                ArtifactQualityReview(
                    coverage=rejection.review.coverage[:2],
                    findings=[],
                    decision_checks=[],
                ),
                "pass",
            )
            _, result, key, saved = await run()
            self.assertEqual(result.output, fixed)
            self.assertEqual(check.call_args.args[1].messages, first)
            self.assertEqual(check.call_args.kwargs["review_rows"], {"cases": {0, 1}})
            self.assertEqual(check.call_args.kwargs["required_coverage_ids"], affected)
            check.side_effect = ProviderUnavailableError("provider_timeout")
            for field in (
                "draft",
                "guidance",
                "checklist",
                "feedback",
                "legacy",
                "source",
            ):
                with self.subTest(field=field):
                    modified = json.loads(json.dumps(saved))
                    if field == "draft":
                        modified["draft"]["cases"][2]["title"] += " changed"
                    elif field == "legacy":
                        del modified["patch_review_id"]
                    elif field == "source":
                        evidence.source = replace(source, content="Changed evidence")
                    else:
                        modified[field] += (
                            " changed" if field == "guidance" else ["changed"]
                        )
                    storage.values[key] = json.dumps(modified).encode()
                    with self.assertRaises(ProviderUnavailableError):
                        await run()
                    self.assertEqual(
                        check.call_args.kwargs["required_coverage_ids"], scenarios
                    )
                    self.assertIsNone(check.call_args.kwargs["review_rows"])
                    evidence.source = source
            writer.assert_awaited_once()

    async def test_large_patch_routes_and_resumes_only_bound_owner_findings(self):
        sample = test_cases_result().output.cases[0]
        draft = test_cases_result().output
        draft.cases = []
        for owner, count in (
            ("REQ-001", 7),
            ("REQ-002", 5),
            ("REQ-003", 7),
            ("REQ-004", 1),
        ):
            for number in range(1, count + 1):
                draft.cases.append(
                    sample.model_copy(
                        update={
                            "case_id": f"TC-{len(draft.cases) + 1:03d}",
                            "requirement_ids": [owner],
                            "scenario_ids": [f"{owner}-SC-{number:02d}"],
                        }
                    )
                )
        scenarios = {case.scenario_ids[0] for case in draft.cases}
        fixed = draft.model_copy(deep=True)
        findings = []
        for index in (0, 7, 12):
            case = fixed.cases[index]
            case.expected_result = f"Corrected outcome {index}"
            findings.append(
                ReviewFinding(
                    item_key=case.case_id,
                    location=f"/cases/{index}/expected_result",
                    issue=f"Missing proof {index}",
                    evidence="Expected outcome",
                    correction="Verify the outcome",
                    confidence="high",
                    severity="material",
                )
            )
        rejected = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=case.scenario_ids[0],
                        candidate_location=case.case_id,
                        status="covered",
                        explanation="Checked",
                    )
                    for case in draft.cases
                ],
                findings=findings,
                decision_checks=[],
            )
        )
        rejected.item_reviews = _group_item_findings(rejected.review, draft, [])
        source = AISource(
            uuid4(), "stories", "requirement_baseline", "text/markdown", "Rules"
        )
        request = AIRequest(
            "Review cases",
            (AIMessage("user", "Approved rules"),),
            (source,),
            type(draft),
            "fixture",
            "test",
            "medium",
        )
        provider = SimpleNamespace()
        route, ids, guidance = gen._case_patch_route(
            gen._ReviewRoute(),
            request,
            provider,
            fixed,
            scenarios,
            resumed=None,
            previous=_agent_result(draft, "draft"),
            failure=rejected,
            previous_checklist=scenarios,
        )
        self.assertEqual(len(ids), 19)
        self.assertTrue(guidance)
        feedback = route.checkpoint["owner_feedback"]
        self.assertEqual(set(feedback), {"REQ-001", "REQ-002", "REQ-003"})
        restored, selected, _ = gen._case_patch_route(
            gen._ReviewRoute(),
            request,
            provider,
            fixed,
            scenarios,
            resumed=route.checkpoint,
            previous=None,
            failure=None,
            previous_checklist=scenarios,
        )
        self.assertEqual(restored.checkpoint, route.checkpoint)
        self.assertEqual(selected, ids)
        tampered = json.loads(json.dumps(route.checkpoint))
        tampered["owner_feedback"]["REQ-001"][0] += "Extra finding"
        self.assertEqual(
            gen._resume_case_patch(request, provider, fixed, scenarios, tampered),
            (scenarios, ""),
        )
        ready = asyncio.Event()
        seen = set()

        async def review(provider, scoped, baseline, **options):
            keys = options["required_coverage_ids"]
            owner = min(keys).partition("-SC-")[0]
            positions = options["review_rows"]["cases"]
            self.assertEqual(
                {baseline.cases[i].scenario_ids[0] for i in positions}, keys
            )
            self.assertEqual(scoped.messages[0], request.messages[0])
            instruction, index = (m.text for m in scoped.messages[-2:])
            self.assertIn(f"Missing proof {min(positions)}", instruction)
            for other in {0, 7, 12} - {min(positions)}:
                self.assertNotIn(f"Missing proof {other}", instruction)
                self.assertIn(f"Corrected outcome {other}", index)
            seen.add(owner)
            if len(seen) == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        row for row in rejected.review.coverage if row.evidence in keys
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "pass",
            )

        with patch(
            "core.v1.services.requirements.story_generation.review_artifact",
            side_effect=review,
        ):
            result = await review_case_groups(
                provider,
                request,
                fixed,
                ids,
                None,
                scoped_patch=True,
                owner_feedback=feedback,
            )
        self.assertEqual({row.evidence for row in result.output.coverage}, ids)
        self.assertEqual(seen, set(feedback))
        rejected.review.findings[0].correction = "Compare TC-008 with TC-001."
        self.assertFalse(case_patch_feedback(draft, fixed, rejected, ids))

    async def test_scoped_reviews_overlap_without_rechecking_unaffected_owners(self):
        draft = test_cases_result().output
        template = draft.cases[0]
        draft.cases = [
            template.model_copy(
                update={
                    "case_id": f"TC-{i:03d}",
                    "requirement_ids": [f"REQ-{i:03d}"],
                    "scenario_ids": [f"REQ-{i:03d}-SC-01"],
                }
            )
            for i in range(1, 4)
        ]
        scenarios = {draft.cases[i].scenario_ids[0] for i in (0, 2)}
        request = AIRequest(
            "test", (), sources(*designs()), type(draft), "fixture", "v1", "medium"
        )
        ready = asyncio.Event()
        seen = []

        async def review(provider, req, candidate, **kwargs):
            (index,) = kwargs["review_rows"]["cases"]
            (key,) = kwargs["required_coverage_ids"]
            seen.append(index)
            if len(seen) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=key,
                            status="covered",
                            explanation="Checked",
                            candidate_location=f"/cases/{index}/expected_result",
                        )
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "pass",
            )

        with patch(
            "core.v1.services.requirements.story_generation.review_artifact",
            side_effect=review,
        ):
            self.assertTrue(independent_case_owners(draft, scenarios))
            result = await review_case_groups(
                None, request, draft, scenarios, None, scoped_patch=True
            )
        self.assertCountEqual(seen, [0, 2])
        self.assertEqual({row.evidence for row in result.output.coverage}, scenarios)
        draft.cases[1].steps = ["Compare TC-001 with TC-003."]
        self.assertFalse(independent_case_owners(draft, scenarios))

    async def test_cross_story_and_local_findings_merge_and_recheck_only_owners(self):
        draft = test_cases_result().output
        template = draft.cases[0]
        draft.cases = [
            template.model_copy(
                update={
                    "case_id": f"TC-{i:03d}",
                    "requirement_ids": [f"REQ-{i:03d}"],
                    "scenario_ids": [f"REQ-{i:03d}-SC-01"],
                }
            )
            for i in range(1, 4)
        ]
        scenarios = {c.scenario_ids[0] for c in draft.cases}
        docs = tuple(
            AISource(uuid4(), "BRD", "business_requirements", "text/plain", body)
            for body in ("Permission rules", "Restoration rules")
        )
        request = AIRequest(
            "test",
            (),
            (*sources(*designs()), *docs),
            type(draft),
            "fixture",
            "v1",
            "medium",
        )
        seen = set()
        ready = asyncio.Event()

        async def review(provider, req, candidate, **kwargs):
            self.assertEqual(kwargs["thinking_level"], "high")
            received = tuple(
                s for s in req.sources if s.category == "business_requirements"
            )
            if "review_rows" in kwargs:
                self.assertEqual(received, docs)
                (index,) = kwargs["review_rows"]["cases"]
                (key,) = kwargs["required_coverage_ids"]
            else:
                self.assertEqual(received, docs)
                index = 1
                key = "REQ-002"
                self.assertEqual(len(candidate.cases), 3)
            seen.add(key)
            if len(seen) == 4:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            verdict = ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=key,
                        status="covered",
                        explanation="Checked",
                        candidate_location=f"/cases/{index}/expected_result",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
            if key in {"REQ-001-SC-01", "REQ-002"}:
                verdict.findings.append(
                    ReviewFinding(
                        item_key=draft.cases[index].case_id,
                        location=f"/cases/{index}/steps/0",
                        issue="Missing scope decision",
                        evidence=key,
                        correction="Confirm scope.",
                        severity="material",
                        confidence="high",
                        repair_source_ids=[],
                    )
                )
                raise QualityReviewError(verdict)
            return _agent_result(verdict, "pass")

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
            patch(
                "core.v1.services.requirements.story_generation.review_artifact",
                side_effect=review,
            ),
            self.assertRaises(QualityReviewError) as caught,
        ):
            await review_case_groups(None, request, draft, scenarios, None)
        error = caught.exception
        self.assertEqual(set(error.item_reviews), {"TC-001", "TC-002"})
        self.assertEqual(len(error.review.coverage), 3)
        after = draft.model_copy(deep=True)
        after.cases[0].steps = ["Check the approved scope."]
        affected, _ = case_review_scope(draft, after, error, scenarios)
        self.assertEqual(affected, {"REQ-001-SC-01", "REQ-002-SC-01"})
