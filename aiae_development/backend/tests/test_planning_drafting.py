"""Verify source-first planning, semantic repair and reuse of fully reviewed drafts."""

import asyncio
import hashlib
import json
import re
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    ReviewCoveragePatch,
    ReviewFinding,
    SubjectReview,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.services.planning.drafting import (
    _approved_scenario_outcomes,
    _expand_outcomes,
    _outcomes,
    _placement_review_subset,
    _planning_fixtures,
    _planning_sources,
    _prior_audit,
    _prior_bundle,
    draft_implementation_plan,
    draft_planning_outcomes,
    prerequisite_targets,
)
from core.v1.services.planning.feedback import CONTROL_FEEDBACK
from core.v1.services.planning.revisions import (
    _setup_data,
    apply_obligation_revision,
    apply_task_revision,
    task_revision_request,
)
from core.v1.services.planning.schemas import (
    ObligationRevision,
    PlanningBundle,
    PlanningInput,
    PlanningObligations,
    SetupRevision,
    TaskCriterion,
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.planning.task_reviews import finish_review, group_review_jobs
from core.v1.services.planning.test_dependencies import repair_test_placement
from core.v1.services.planning.validation import validate_obligations
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.requirements.rendering import RequirementsRenderer
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.planning_results import task_plan
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError


class PlanningDraftingTests(unittest.IsolatedAsyncioTestCase):
    async def test_reuse_exact_approved_scenarios_and_preserve_qualifiers(self):
        evidence = self.evidence()
        stories = requirements_result(evidence.artifact_id).output
        story = stories.requirements[0]
        story.dependencies = ["Permission register"]
        approved = RequirementsRenderer.requirements(stories, evidence).markdown
        evidence = replace(evidence, source=replace(evidence.source, content=approved))
        outcomes = _approved_scenario_outcomes(evidence)
        validate_obligations(outcomes.criteria, {"REQ-001"}, approved)
        self.assertEqual(
            {row.source_quote for row in outcomes.criteria},
            {
                story.description,
                story.implementation_details[0].detail,
                "Permission register",
                story.acceptance_scenarios[0].then,
                "Non-India leads",
            },
        )
        self.assertTrue(
            all(
                any(
                    case.scenario_id in row.acceptance_criteria[0]
                    for row in outcomes.criteria
                )
                for case in story.acceptance_scenarios
            )
        )
        brd = AISource(
            uuid4(),
            "Approved original",
            "business_rules",
            "text/plain",
            "Apply withdrawal immediately.",
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            self.verdict("REQ-001"), "review"
        )
        reviewed = await draft_planning_outcomes(evidence, provider, None, (brd,), [])
        self.assertEqual(reviewed, outcomes)
        provider.generate.assert_awaited_once()
        call = provider.generate.await_args.args[0]
        self.assertIsNot(call.response_schema, PlanningObligations)
        self.assertIn(brd, call.sources)
        for invalid in [
            approved.replace("**Then:**", "**Missing:**"),
            approved.replace("SC-01", "SC-XX"),
            approved.replace("(specified)", "(decision required)"),
            approved.replace("REQ-001-SC", "REQ-002-SC"),
            approved + approved,
            approved.replace(
                "## Open questions\n\n- None recorded",
                "## Open questions\n\n- Which role?",
            ),
            approved.replace(
                "## Assumptions\n\n- None recorded",
                "## Assumptions\n\n- Source is unique.",
            ),
            approved + "\n## Shared rules\nOnly supervisors may release.",
        ]:
            value = replace(evidence, source=replace(evidence.source, content=invalid))
            self.assertIsNone(_approved_scenario_outcomes(value))

    async def test_one_obligation_can_have_two_independent_missing_clauses(self):
        plan = task_plan()
        request = AIRequest("Review", (), (), TaskPlan, "test", "v1", "low")
        focus = load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN_REVIEW)
        for count, schema in ((1, ArtifactQualityReview), (16, SubjectReview)):
            with self.subTest(schema=schema.__name__):
                subjects = {
                    f"OBL-{i:03}": ("tasks[0]", f"Outcome {i}")
                    for i in range(1, count + 1)
                }
                result = self.verdict(*subjects)
                result.coverage[0].status = "missing"
                result.coverage[0].evidence = "OBL-001 Missing outcomes"
                result.coverage[0].explanation = "Both required outcomes are absent."
                result.findings = [
                    ReviewFinding(
                        item_key="REQ-001",
                        location="tasks[0]",
                        issue=clause,
                        evidence=f"OBL-001 {clause}",
                        correction=f"Require {clause}",
                        severity="material",
                        confidence="high",
                    )
                    for clause in ("Preserve the draft", "Display the optional field")
                ]
                if schema is SubjectReview:
                    result = SubjectReview(
                        coverage=[
                            dict(
                                evidence=key,
                                status=row.status,
                                explanation=row.explanation,
                            )
                            for key, row in zip(subjects, result.coverage, strict=True)
                        ],
                        findings=result.findings,
                        decision_checks=[],
                    )
                provider = AsyncMock()
                provider.generate.return_value = _agent_result(result, "review")
                with self.assertRaises(QualityReviewError) as rejected:
                    await review_artifact(
                        provider,
                        request,
                        plan,
                        coverage_subjects=subjects,
                        focus=focus,
                    )
                provider.generate.assert_awaited_once()
                sent = provider.generate.await_args.args[0]
                self.assertIs(sent.response_schema, schema)
                self.assertNotIn(
                    "one missing verdict and two separate findings",
                    sent.system_instruction,
                )
                self.assertIn(
                    "one missing verdict and two separate findings",
                    "\n".join(m.text for m in sent.messages),
                )
                self.assertIn("separate findings", sent.messages[-1].text)
                rejected_review = rejected.exception.review
                self.assertEqual(len(rejected_review.coverage), len(subjects))
                self.assertEqual(
                    rejected_review.coverage[0].candidate_location, "tasks[0]"
                )
                for finding in result.findings:
                    self.assertIn(finding, rejected_review.findings)

    def test_recheck_changed_assignment_and_outcomes_only_with_complete_proof(self):
        before = task_plan()
        before.tasks[0].test_ids = []
        after = before.model_copy(deep=True)
        after.tasks[0].test_ids = ["TC-032"]
        subjects = {
            "OBL-001": ("tasks[0].source_criteria[0]", "REQ-001"),
            "OBL-002": ("tasks[1].source_criteria[0]", "REQ-002"),
            "TC-032": ("test_dependencies[TC-032]", "row 32"),
        }
        review = self.verdict(*subjects)

        def scoped():
            return _placement_review_subset(subjects, before, after, review, {"TC-032"})

        self.assertEqual(scoped().keys(), {"TC-032", "OBL-001"})
        after.tasks[1].blockers.append("Missing integration")
        self.assertEqual(scoped(), subjects)
        after.tasks[1].blockers.pop()
        review.coverage[1].status = "conflict"
        self.assertEqual(scoped(), subjects)
        review.coverage.pop(1)
        self.assertEqual(scoped(), subjects)

    def test_disputed_placement_retains_the_real_hold(self):
        plan = task_plan()
        owner = plan.tasks[0]
        owner.blockers = ["Waiting for library"]
        owner.readiness = "blocked"
        owner.test_ids = []
        repair_test_placement(plan, [])
        review = self.verdict("TC-032")
        review.findings = [
            ReviewFinding(
                item_key="TC-032",
                location=location,
                issue="TC-032 has a valid owner.",
                correction="Map TC-032 to its task.",
                evidence="TC-032",
                severity="material",
                confidence="high",
            )
            for location in ("test_dependencies[TC-032]", "tasks[0]")
        ]

        def targets():
            return prerequisite_targets(plan, review, {"TC-032"})

        self.assertEqual(targets(), {"TC-032"})
        review.findings[1].issue = "Missing TC-099."
        self.assertFalse(targets())
        review.findings[1].issue = "TC-032"
        review.findings[1].location = "tasks[0].acceptance_criteria"
        self.assertFalse(targets())
        repair_test_placement(
            plan,
            [
                TestPrerequisite(
                    test_id="TC-032",
                    required_task_ids=[owner.task_id],
                    test_quote="Select a template",
                    reason="Uses the library after supply.",
                )
            ],
        )
        self.assertIn("TC-032", owner.test_ids)
        self.assertEqual(owner.blockers, ["Waiting for library"])
        self.assertEqual(owner.readiness, "blocked")
        review.findings[1].location = "tasks[0]"
        self.assertFalse(targets())

    async def test_missing_named_record_blocks_drafting_before_model_work(self):
        evidence = self.evidence(
            "## TC-001\n- **Preconditions:**\n- Accounts exist: owner@example.test.\n"
            "- **Expected result:** Access is granted.\n"
        )
        provider = AsyncMock()
        with self.assertRaises(ConflictError):
            await draft_implementation_plan(provider, evidence)
        provider.generate.assert_not_awaited()

    async def test_large_plan_overlaps_both_review_gates_and_reuses_the_cached_plan(
        self,
    ):
        await self._large_plan(change_dependencies=False)

    async def test_changed_dependencies_overlap_group_refresh_with_graph_review(self):
        await self._large_plan(change_dependencies=True)

    async def test_46_case_plan_overlaps_audit_and_reuses_exact_reviews(self):
        await self._large_plan(change_dependencies=False, case_count=46, capacity=4)

    async def test_stale_writer_is_drained_before_dispatching_the_reviewed_ledger(self):
        evidence = self.evidence(
            "".join(
                f"## TC-{n:03}\n- **Expected result:** Check.\n" for n in range(1, 47)
            )
        )
        reviewed = PlanningObligations(
            criteria=[task.source_criteria[0] for task in task_plan().tasks]
        )
        stale = reviewed.model_copy(deep=True)
        stale.criteria[0].acceptance_criteria.append("Obsolete outcome.")
        started = asyncio.Event()
        drained = asyncio.Event()
        provider = AsyncMock()
        provider.concurrency_limit = 2

        async def review(*args, on_checked, **kwargs):
            on_checked(stale)
            await asyncio.wait_for(started.wait(), 2)
            return reviewed

        async def write(request):
            ledger = next(
                s for s in request.sources if s.category == "planning_obligations"
            )
            if "Obsolete outcome." in ledger.content:
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    drained.set()
            self.assertTrue(drained.is_set())
            raise ProviderUnavailableError("provider_unavailable")

        provider.generate.side_effect = write
        with (
            patch(
                "core.v1.services.planning.drafting.draft_planning_outcomes",
                side_effect=review,
            ),
            self.assertRaises(ProviderUnavailableError),
        ):
            await asyncio.wait_for(draft_implementation_plan(provider, evidence), 2)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_low_live_capacity_or_budget_disables_speculation(self):
        evidence = self.evidence(
            "".join(
                f"## TC-{n:03}\n- **Expected result:** Check.\n" for n in range(1, 47)
            )
        )
        provider = AsyncMock()
        with patch(
            "core.v1.services.planning.drafting.draft_planning_outcomes",
            side_effect=ProviderUnavailableError("provider_unavailable"),
        ) as review:
            for width, budget in ((1, None), (8, 1000)):
                provider.concurrency_limit = width
                with (
                    patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", budget),
                    self.assertRaises(ProviderUnavailableError),
                ):
                    await draft_implementation_plan(provider, evidence)
                self.assertIsNone(review.await_args.kwargs["on_checked"])
        provider.generate.assert_not_awaited()

    async def _large_plan(self, *, change_dependencies, case_count=64, capacity=8):
        plan = task_plan()
        plan.tasks[0].depends_on = []
        for i in (3, 4):
            task = plan.tasks[0].model_copy(deep=True)
            task.task_id = f"TASK-{i:03}"
            task.acceptance_criteria = [f"Result {i}."]
            task.source_criteria[0].acceptance_criteria = task.acceptance_criteria
            plan.tasks.append(task)
            plan.coverage[0].task_ids.append(task.task_id)
        ledger = PlanningObligations(
            criteria=[t.source_criteria[0] for t in plan.tasks]
        )
        evidence = self.evidence(
            "".join(
                f"## TC-{i:03}\n- **Requirements:** REQ-001\n"
                f"- **Expected result:** Check result {i}.\n"
                for i in range(1, case_count + 1)
            )
        )
        seen = []
        draft_started = asyncio.Event()
        audit_started = asyncio.Event()
        group_started = asyncio.Event()
        refresh_started = asyncio.Event()
        graph_started = asyncio.Event()
        tasks = []
        provider = AsyncMock()
        provider.concurrency_limit = capacity

        async def send(req):
            schema = req.response_schema
            seen.append(schema)
            if schema is PlanningObligations:
                output = ledger
            elif schema is TaskPlan:
                draft_started.set()
                output = plan.model_copy(deep=True)
            elif schema is TestPrerequisites:
                audit_started.set()
                await asyncio.wait_for(group_started.wait(), 2)
                body = next(
                    s.content for s in req.sources if s.category == "test_case_baseline"
                )
                output = TestPrerequisites(
                    cases=[
                        TestPrerequisite(
                            test_id=k,
                            test_quote="@expected",
                            required_task_ids=["TASK-001", "TASK-002"]
                            if change_dependencies and k == "TC-001"
                            else [plan.tasks[(int(k[3:]) - 1) % 4].task_id],
                            reason="Required capability.",
                        )
                        for k in re.findall(r"TC-\d+", body)
                    ]
                )
            elif schema is SubjectReview:
                group_started.set()
                await asyncio.wait_for(audit_started.wait(), 2)
                keys = re.findall(r'"(OBL-\d+|TC-\d+)"\s*:', req.messages[-1].text)
                if change_dependencies and "TC-001" in keys:
                    graph_started.set()
                    await asyncio.wait_for(refresh_started.wait(), 2)
                output = SubjectReview(
                    coverage=[
                        dict(evidence=k, status="covered", explanation="Checked")
                        for k in keys
                    ],
                    findings=[],
                    decision_checks=[],
                )
            elif schema is ArtifactQualityReview:
                if "assigned outcome IDs" in req.system_instruction:
                    group_started.set()
                    await asyncio.wait_for(audit_started.wait(), 2)
                    keys = re.findall(r'"(OBL-\d+)"\s*:', req.messages[-1].text)
                    tasks.append(keys)
                    if change_dependencies and len(tasks) > 2:
                        refresh_started.set()
                        await asyncio.wait_for(graph_started.wait(), 2)
                    output = self.verdict(*keys)
                else:
                    await asyncio.wait_for(draft_started.wait(), 2)
                    output = self.verdict("REQ-001")
            else:
                raise AssertionError(schema)
            return _agent_result(output, "offline")

        provider.generate.side_effect = send
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        self.assertEqual(seen.count(TaskPlan), 1)
        self.assertEqual(seen.count(TestPrerequisites), 3)
        self.assertEqual(len(tasks), 3 if change_dependencies else 2)
        self.assertEqual(graph_started.is_set(), change_dependencies)
        self.assertEqual(len(result.output.test_dependencies), case_count)
        self.assertEqual(
            sum(len(t.test_ids) for t in result.output.plan.tasks), case_count
        )
        with patch(
            "core.v1.services.planning.drafting.group_review_jobs",
            side_effect=AssertionError("A validated cache hit cannot start reviews."),
        ):
            cached = await draft_implementation_plan(
                provider, evidence, storage=storage
            )
        self.assertEqual(result.output, cached.output)
        self.assertEqual(seen.count(TaskPlan), 1)

    async def test_task_group_cache_reuses_unrelated_appends_but_checks_links(self):
        plan = task_plan()
        request = AIRequest("Plan", (), (), TaskPlan, "fixture", "v1", "medium")
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        reviewed = []

        async def send(req):
            ids = re.findall(r'"(OBL-\d+)"\s*:', req.messages[-1].text)
            reviewed.append(tuple(ids))
            return _agent_result(self.verdict(*ids), "fixture")

        provider.generate.side_effect = send

        def append_group(number):
            owner = f"REQ-{number:03}"
            ids = []
            for original in plan.tasks[:2]:
                task = original.model_copy(deep=True)
                task.task_id = f"TASK-{len(plan.tasks) + 1:03}"
                task.requirement_ids = [owner]
                task.source_criteria[0].requirement_id = owner
                plan.tasks.append(task)
                ids.append(task.task_id)
            plan.coverage.append(
                plan.coverage[0].model_copy(
                    update={"requirement_id": owner, "task_ids": ids}
                )
            )

        async def check_groups():
            reviewed.clear()
            subjects = {
                f"OBL-{i + 1:03}": (
                    f"tasks[{i}].source_criteria[0].acceptance_criteria[0]",
                    task.requirement_ids[0],
                )
                for i, task in enumerate(plan.tasks)
            }
            jobs = group_review_jobs(provider, request, plan, subjects, [], storage)
            results = await asyncio.gather(*(job() for job in jobs))
            self.assertTrue(all(passed for _, passed in results))
            return sorted(reviewed)

        append_group(2)
        self.assertEqual(len(await check_groups()), 2)
        append_group(3)
        self.assertEqual(await check_groups(), [("OBL-005", "OBL-006")])
        plan.tasks[0].depends_on.append("TASK-006")
        self.assertEqual(await check_groups(), [("OBL-001", "OBL-002")])
        plan.coverage[1].rationale = "Updated ownership explanation."
        self.assertEqual(await check_groups(), [("OBL-003", "OBL-004")])
        self.assertEqual(await check_groups(), [])

    async def test_graph_and_group_rejections_reach_one_repair(self):
        subjects = {"OBL-001": ("tasks[0]", "REQ-001"), "TC-001": ("case", "row")}
        usage = []
        request = AIRequest("Plan", (), (), TaskPlan, "fixture", "v1", "medium")

        def rejection(key):
            review = self.verdict(key)
            review.coverage[0].status = "conflict"
            return QualityReviewError(review)

        shared = AsyncMock(side_effect=rejection("TC-001"))
        with patch(
            "core.v1.services.planning.task_reviews.review_artifact",
            side_effect=rejection("OBL-001"),
        ) as group:
            jobs = group_review_jobs(
                AsyncMock(), request, task_plan(), subjects, usage, None
            )
            with self.assertRaises(QualityReviewError) as failed:
                await finish_review([], shared, subjects, usage, pending=jobs)
        self.assertEqual(
            [row.candidate_location for row in failed.exception.review.coverage],
            ["OBL-001", "TC-001"],
        )
        group.assert_awaited_once()
        shared.assert_awaited_once()
        self.assertEqual(
            shared.await_args.kwargs["coverage_subjects"].keys(), {"TC-001"}
        )

    async def test_obligation_only_groups_leave_a_full_graph_check_without_duplicates(
        self,
    ):
        subjects = {"OBL-001": ("tasks[0]", "REQ-001")}
        groups = [(self.verdict("OBL-001"), True)]
        shared = AsyncMock(return_value=_agent_result(self.verdict("Graph"), "graph"))
        await finish_review(groups, shared, subjects, [], pending=[])
        shared.assert_awaited_once()
        self.assertIsNone(shared.await_args.kwargs["coverage_subjects"])
        self.assertIn("complete graph", shared.await_args.kwargs["focus"])

    async def test_rejected_local_review_is_reported_once_and_not_retained(self):
        subjects = {"OBL-001": ("tasks[0]", "REQ-001"), "TC-001": ("case", "row")}
        rejected = self.verdict("OBL-001")
        rejected.coverage[0].status = "conflict"
        groups = [(rejected, False)]
        shared = AsyncMock(return_value=_agent_result(self.verdict("TC-001"), "graph"))
        with self.assertRaises(QualityReviewError) as failure:
            await finish_review(groups, shared, subjects, [], pending=[])
        self.assertEqual(failure.exception.review.coverage[0].status, "conflict")
        self.assertEqual(groups, [])

    async def test_graph_failure_drains_local_review_and_does_not_start_queued_work(
        self,
    ):
        started = asyncio.Event()
        drained = asyncio.Event()

        async def blocked():
            started.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        async def fail():
            await asyncio.wait_for(started.wait(), 2)
            raise ProviderUnavailableError("provider_unavailable")

        queued = AsyncMock()
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
            self.assertRaises(ProviderUnavailableError),
        ):
            await finish_review([], fail, {}, [], pending=[blocked, queued])
        self.assertTrue(drained.is_set())
        queued.assert_not_called()

    async def test_unresolved_task_owner_keeps_one_complete_graph_gate(self):
        subjects = {"OBL-001": ("tasks[9]", "REQ-001"), "TC-001": ("case", "row")}
        request = AIRequest("Plan", (), (), TaskPlan, "fixture", "v1", "medium")
        usage = []
        jobs = group_review_jobs(
            AsyncMock(), request, task_plan(), subjects, usage, None
        )
        shared = AsyncMock(return_value=_agent_result(self.verdict(*subjects), "all"))
        await finish_review([], shared, subjects, usage, pending=jobs)
        shared.assert_awaited_once_with()
        self.assertEqual(usage, [shared.return_value])

    async def test_blocked_task_stays_in_shared_review_while_clean_tasks_split(self):
        plan = task_plan()
        if len(plan.tasks) < 2:
            plan.tasks.append(
                plan.tasks[0].model_copy(update={"task_id": "TASK-002"})
            )
        plan.tasks[1] = plan.tasks[1].model_copy(
            update={"blockers": ["External template pending"]}
        )
        plan.open_decisions = ["Confirm external template delivery date."]
        subjects = {
            "OBL-001": ("tasks[0]", "REQ-001"),
            "OBL-002": ("tasks[1]", "REQ-001"),
            "TC-001": ("case", "row"),
        }
        request = AIRequest("Plan", (), (), TaskPlan, "fixture", "v1", "medium")
        usage = []
        shared = AsyncMock(
            return_value=_agent_result(self.verdict("OBL-002", "TC-001"), "graph")
        )
        with patch(
            "core.v1.services.planning.task_reviews.review_artifact",
            return_value=_agent_result(self.verdict("OBL-001"), "group"),
        ) as group:
            jobs = group_review_jobs(AsyncMock(), request, plan, subjects, usage, None)
            self.assertEqual(len(jobs), 1)
            await finish_review([], shared, subjects, usage, pending=jobs)
        group.assert_awaited_once()
        self.assertEqual(
            group.await_args.kwargs["coverage_subjects"].keys(), {"OBL-001"}
        )
        shared.assert_awaited_once()
        self.assertEqual(
            shared.await_args.kwargs["coverage_subjects"].keys(),
            {"OBL-002", "TC-001"},
        )

    async def test_bad_quote_patches_one_row_and_rechecks_merged_obligations(self):
        def criterion(quote):
            return TaskCriterion(
                requirement_id="REQ-001",
                source_quote=quote,
                acceptance_criteria=[quote],
            )

        first, second = criterion("Sign in"), criterion("Sign out")
        ledger = PlanningObligations(criteria=[first, criterion("Sign off")])
        patch = ObligationRevision(replacements=[dict(index=1, criterion=second)])
        request = AIRequest(
            "Plan", (), (), PlanningObligations, "fixture", "v1", "medium"
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "original"),
            _agent_result(patch, "patch"),
        ]
        checks = []

        def check(output):
            checks.append(output)
            validate_obligations(output.criteria, {"REQ-001"}, "Sign in. Sign out.")

        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            MemoryArtifactStorage(),
            stage="planning",
        )
        self.assertEqual(result.criteria, [first, second])
        self.assertEqual(checks, [ledger, result])
        repair = provider.generate.await_args.args[0]
        self.assertIs(repair.response_schema, ObligationRevision)
        self.assertIn("Sign off", repair.messages[-1].text)
        self.assertEqual(ledger.criteria[1].source_quote, "Sign off")
        for indices in ([1], [-1], [2], [0, 0]):
            with self.assertRaises(ProviderUnavailableError):
                apply_obligation_revision(
                    ledger, patch.model_copy(update={"remove_indices": indices})
                )

    def test_outcomes_restore_exact_evidence_once_and_reject_unknown_ids(self):
        original = task_plan()
        ledger = PlanningObligations(
            criteria=[
                source for task in original.tasks for source in task.source_criteria
            ]
        )
        outcomes = _outcomes(ledger)
        draft = original.model_copy(deep=True)
        draft.tasks[0].source_criteria = []
        draft.tasks[0].acceptance_criteria = ["OBL-001"]
        draft.tasks[1].acceptance_criteria = ["OBL-002"]
        _expand_outcomes(draft, outcomes)
        _expand_outcomes(draft, outcomes)
        self.assertEqual(draft, original)
        draft.tasks[0].acceptance_criteria.append("OBL-999")
        with self.assertRaises(ProviderUnavailableError):
            _expand_outcomes(draft, outcomes)

    def test_planning_keeps_the_screen_contract_and_falls_back_for_legacy_previews(
        self,
    ):
        plan = prototype_plan().model_dump(mode="json")
        bundle = {
            "inputs": [],
            "prompt_version": "v1",
            "plan": plan,
            "application": application_output().model_dump(mode="json"),
        }
        source = AISource(
            uuid4(),
            "preview.json",
            "html_prototype",
            "application/json",
            json.dumps(bundle),
        )
        legacy = replace(source, content='{"html":"only preview"}')
        scoped, fallback = _planning_sources((source, legacy))
        sent = json.loads(scoped.content)
        self.assertEqual(set(sent), {"plan"})
        self.assertEqual(
            type(prototype_plan()).model_validate(sent["plan"]), prototype_plan()
        )
        self.assertIs(fallback, legacy)
        self.assertEqual(json.loads(source.content), bundle)

    @staticmethod
    def verdict(*ids):
        return ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"{key} Confirmed consent",
                    candidate_location=key,
                    status="covered",
                    explanation="Required permission outcomes represented",
                )
                for key in ids
            ],
            decision_checks=[],
            findings=[],
        )

    def evidence(self, test_text="TC-001: Check permission before contact."):
        identifier, test_identifier = uuid4(), uuid4()
        return ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256="fixture",
            fingerprint="fixture",
            classification=ArtifactClassification.INTERNAL,
            prior=None,
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                "# REQ-001\nOnly contact leads with confirmed consent.",
            ),
            additional=(
                PriorEvidence(
                    artifact_id=test_identifier,
                    object_id=test_identifier,
                    checksum_sha256="test-fixture",
                    classification=ArtifactClassification.INTERNAL,
                    source=AISource(
                        test_identifier,
                        "tests.md",
                        "test_case_baseline",
                        "text/markdown",
                        test_text,
                    ),
                ),
            ),
            review_messages=(
                AIMessage(role="user", text="Preserve the original scope."),
            ),
        )

    def test_revision_reuse_requires_exact_evidence_ledger_and_valid_mapping(self):
        evidence = self.evidence()
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[row for task in plan.tasks for row in task.source_criteria]
        )
        manifest = [
            PlanningInput(
                artifact_id=item.artifact_id,
                object_id=item.object_id,
                kind=item.source.category,
                checksum_sha256=item.checksum_sha256,
            )
            for item in (evidence, *evidence.additional)
        ]
        bundle = PlanningBundle(
            prompt_version="current",
            plan=plan,
            inputs=manifest,
            obligations=ledger.criteria,
            test_dependencies=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-002"],
                    reason="Permission guard",
                )
            ],
        )
        raw = bundle.model_dump_json()
        prior = replace(
            evidence.additional[0],
            source=replace(
                evidence.additional[0].source,
                category="prior_implementation_plan",
                content=raw,
            ),
            checksum_sha256=hashlib.sha256(raw.encode()).hexdigest(),
        )
        evidence = replace(evidence, prior=prior)
        self.assertEqual(_prior_bundle(evidence, manifest), bundle)
        self.assertIsNone(
            _prior_bundle(replace(evidence, revalidate_prior=True), manifest)
        )
        self.assertIsNone(_prior_bundle(evidence, manifest[:1]))
        self.assertIsNone(
            _prior_bundle(
                replace(evidence, prior=replace(prior, checksum_sha256="stale")),
                manifest,
            )
        )

        def seed(candidate, version="current"):
            return _prior_audit(
                candidate,
                ledger,
                evidence.source.content,
                evidence.additional[0].source.content,
                version,
            )

        self.assertEqual(seed(bundle), (plan, bundle.test_dependencies))
        self.assertEqual(seed(bundle, "new"), (None, []))
        self.assertEqual(
            seed(bundle.model_copy(update={"obligations": []})), (None, [])
        )
        bundle.test_dependencies[0].test_quote = "A fabricated outcome."
        self.assertEqual(seed(bundle), (None, []))

    def test_setup_patch_rejects_unrequested_controls_and_preserves_scope(self):
        plan = task_plan()
        original = plan.model_copy(deep=True)
        feedback = [CONTROL_FEEDBACK + "\nTC-002: Missing test clock."]
        patch = SetupRevision(
            controls=[
                dict(test_id="TC-001", task_id="TASK-001", setup="Unexpected setup")
            ]
        )
        with self.assertRaises(ProviderUnavailableError) as err:
            apply_task_revision(plan, patch, feedback)
        feedback.append(err.exception.detail)
        patch.controls[0].test_id = "TC-002"
        result = apply_task_revision(plan, patch, feedback)
        self.assertEqual(plan, original)
        self.assertEqual(result.tasks[1], plan.tasks[1])
        self.assertEqual(
            result.tasks[0].description,
            plan.tasks[0].description + "\nTest control TC-002: Unexpected setup",
        )

    async def test_missing_clock_control_patches_owner_once_then_reuses_audit(self):
        for mandatory in ("Yes", "No"):
            with self.subTest(mandatory=mandatory):
                await self._check_clock_repair(mandatory)

    async def _check_clock_repair(self, mandatory):
        evidence = self.evidence(
            "## TC-001 · Review\n- **Expected result:** Permission shown.\n"
            f"## TC-002 · Guard\n- **Mandatory:** {mandatory}\n- **Preconditions:**\n"
            "- An authorized authentication clock test fixture is configured.\n"
            "- **Steps:**\n1. Advance time.\n"
            "- **Expected result:** Reject missing permission.\n"
        )
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[c for task in plan.tasks for c in task.source_criteria]
        )
        ui = TestPrerequisite(
            test_id="TC-001",
            test_quote="Permission shown.",
            required_task_ids=["TASK-001"],
            reason="Displays permission.",
        )
        missing = TestPrerequisite(
            test_id="TC-002",
            test_quote="authentication clock test fixture",
            status="unmapped",
            required_task_ids=[],
            reason="Missing clock setup.",
        )
        mapped = TestPrerequisite(
            test_id="TC-002",
            test_quote="Reject missing permission.",
            required_task_ids=["TASK-002"],
            reason="Guard owns the isolated clock.",
        )
        setup = SetupRevision(
            controls=[
                dict(
                    test_id="TC-002",
                    task_id="TASK-002",
                    setup="Inject the clock in isolated tests only.",
                )
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                TestPrerequisites(cases=[ui, missing]),
                setup,
                TestPrerequisites(cases=[mapped]),
                self.verdict("OBL-001", "OBL-002", "TC-001", "TC-002"),
            )
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        calls = [c.args[0] for c in provider.generate.call_args_list]
        self.assertEqual([r.response_schema for r in calls].count(TaskPlan), 1)
        self.assertIn("TC-002", calls[2].messages[-1].text)
        self.assertIs(calls[4].response_schema, SetupRevision)
        retry = task_revision_request(
            calls[2],
            plan,
            [
                CONTROL_FEEDBACK + "\nTC-001: Already addressed.",
                CONTROL_FEEDBACK + "\nTC-002: Missing clock setup.",
                "Invalid setup patch. Retry only the clock.",
            ],
        )
        prompt = retry.messages[-1].text
        self.assertNotIn("Already addressed.", prompt)
        self.assertIn("Missing clock setup.", prompt)
        self.assertIn("Retry only the clock.", prompt)
        self.assertNotIn("source_criteria", retry.messages[-2].text)
        self.assertIn("Preserve the original scope.", [m.text for m in retry.messages])

        self.assertEqual(
            result.output.plan.tasks[1].description,
            plan.tasks[1].description
            + "\nTest control TC-002: Inject the clock in isolated tests only.",
        )
        body = next(
            s.content for s in calls[4].sources if s.category == "test_case_baseline"
        )
        self.assertIn("authentication clock", body)
        self.assertNotIn("TC-001", body)
        audit = next(
            s.content for s in calls[5].sources if s.category == "test_case_baseline"
        )
        self.assertIn("TC-002", audit)
        self.assertNotIn("TC-001", audit)
        self.assertEqual(result.output.test_dependencies, [ui, mapped])
        self.assertEqual(result.output.plan.tasks[1].title, plan.tasks[1].title)
        self.assertFalse(result.output.plan.open_decisions)
        cached = AsyncMock()
        warm = await draft_implementation_plan(cached, evidence, storage=storage)
        cached.generate.assert_not_awaited()
        self.assertEqual(warm.output, result.output)

    def test_planning_only_projects_verified_assignments_and_scopes_repairs(self):
        dataset = SyntheticDataset(
            title="Approved fixture",
            tables=[
                dict(
                    entity_id="ENT-001",
                    columns=["name"],
                    rows=[["stored value " * 25] for _ in range(20)],
                    record_count_rationale="Twenty active members.",
                )
            ],
            scenario_coverage=[
                CaseFixture(
                    test_id="TC-001",
                    rows=[dict(entity_id="ENT-001", row=20)],
                    seed_mode="isolated",
                    execution_input="Advance the clock.",
                ),
                CaseFixture(
                    test_id="TC-002",
                    rows=[],
                    disposition="no_data",
                    reason="Checks only the permission guard.",
                ),
            ],
            limitations=["No real members."],
        )
        source = AISource(
            uuid4(),
            "data.json",
            "synthetic_dataset",
            "application/json",
            dataset.model_dump_json(),
        )
        cases = {"TC-001": "Check date.", "TC-002": "Check permissions."}
        (index,), checks = _planning_fixtures((source,), cases)
        self.assertEqual(checks, ())
        self.assertEqual(index.category, "planning_fixture_index")
        self.assertEqual(index.artifact_id, source.artifact_id)
        self.assertLess(len(index.content), len(source.content))
        self.assertNotIn("stored value", index.content)
        self.assertIn("stored value", source.content)
        data = json.loads(index.content)
        self.assertEqual(data["tables"][0]["row_count"], 20)
        self.assertEqual(
            data["scenario_coverage"], dataset.model_dump()["scenario_coverage"]
        )
        self.assertEqual(data["limitations"], dataset.limitations)
        self.assertNotIn("TC-002", _setup_data(index, {"TC-001"}).content)
        self.assertIs(_setup_data(index, {"TC-099"}), index)
        dataset.tables[0].rows[0][0] = "new"
        (changed,), _ = _planning_fixtures(
            (replace(source, content=dataset.model_dump_json()),), cases
        )
        self.assertNotEqual(
            json.loads(changed.content)["dataset_sha256"], data["dataset_sha256"]
        )
        uploaded = dataset.model_copy(
            update={"origin": "uploaded", "source_sha256": "a" * 64}
        )
        (indexed,), findings = _planning_fixtures(
            (replace(source, content=uploaded.model_dump_json()),), cases
        )
        self.assertFalse(findings)
        self.assertEqual(indexed.category, "planning_fixture_index")
        self.assertEqual(
            json.loads(indexed.content)["source_sha256"], uploaded.source_sha256
        )
        for alternative in (
            "{}",
            dataset.model_copy(update={"origin": "uploaded"}).model_dump_json(),
        ):
            raw = replace(source, content=alternative)
            self.assertEqual(_planning_fixtures((raw,), cases), ((raw,), ()))
        dataset.tables[0].rows.pop()
        broken = replace(source, content=dataset.model_dump_json())
        inputs, findings = _planning_fixtures((broken,), cases)
        self.assertEqual(inputs, (broken,))
        self.assertIn("TC-001", findings[0].content)

    def test_only_exact_approved_holds_can_use_the_compact_fixture_index(self):
        active = CaseFixture(test_id="TC-001", rows=[], execution_input="Send request.")
        held = CaseFixture(
            test_id="TC-002", rows=[], disposition="blocked", reason="Await access."
        )
        dataset = SyntheticDataset(
            title="Fixture", tables=[], scenario_coverage=[active, held], limitations=[]
        )
        source = AISource(
            uuid4(),
            "data.json",
            "synthetic_dataset",
            "application/json",
            dataset.model_dump_json(),
        )
        cases = {"TC-001": "Send request.", "TC-002": "Verify connected mode."}
        holds = {"TC-002": "Await access."}
        (index,), checks = _planning_fixtures((source,), cases, holds)
        self.assertEqual(checks, ())
        self.assertEqual(index.category, "planning_fixture_index")
        self.assertEqual(
            json.loads(index.content)["scenario_coverage"],
            dataset.model_dump()["scenario_coverage"],
        )
        self.assertEqual(_planning_fixtures((source,), cases), ((source,), ()))
        for assignments in (
            [active],
            [active, held, held],
            [active, held.model_copy(update={"reason": "Different reason."})],
            [active, held.model_copy(update={"execution_input": "Connect."})],
        ):
            dataset.scenario_coverage = assignments
            raw = replace(source, content=dataset.model_dump_json())
            self.assertEqual(_planning_fixtures((raw,), cases, holds), ((raw,), ()))
        dataset.scenario_coverage = [held]
        raw = replace(source, content=dataset.model_dump_json())
        inputs, checks = _planning_fixtures((raw,), cases, holds)
        self.assertEqual(inputs, (raw,))
        self.assertIn("TC-001", checks[0].content)

    async def test_pinned_brd_and_failed_fixture_check_reach_the_existing_reviews(self):
        evidence = self.evidence(
            "## TC-001\n- **Preconditions:**\n- The database is empty.\n"
            "- **Expected result:** Seeding succeeds.\n"
            "## TC-002\n- **Expected result:** A prohibited action is blocked."
        )
        brd = AISource(
            uuid4(),
            "requirements.txt",
            "business_requirements",
            "text/plain",
            "Original business requirements for repeatable seeding.",
        )
        dataset = SyntheticDataset(
            title="Approved fixture",
            tables=[],
            scenario_coverage=[
                CaseFixture(test_id="TC-001", rows=[], execution_input="Seed data."),
                CaseFixture(
                    test_id="TC-002",
                    rows=[],
                    disposition="no_data",
                    reason="Checks only the permission guard.",
                ),
            ],
            limitations=[],
        )
        identifier = uuid4()
        evidence = replace(
            evidence,
            additional=(
                *evidence.additional,
                PriorEvidence(
                    artifact_id=identifier,
                    object_id=identifier,
                    checksum_sha256="fixture-data",
                    classification=ArtifactClassification.INTERNAL,
                    source=AISource(
                        identifier,
                        "fixtures.json",
                        "synthetic_dataset",
                        "application/json",
                        dataset.model_dump_json(),
                    ),
                ),
            ),
        )
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        prerequisites = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Seeding succeeds.",
                    required_task_ids=[task.task_id for task in plan.tasks],
                    reason="Open an isolated empty database before running the test.",
                ),
                TestPrerequisite(
                    test_id="TC-002",
                    test_quote="A prohibited action is blocked.",
                    required_task_ids=["TASK-002"],
                    reason="Exercises the backend guard independently.",
                ),
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                prerequisites,
                self.verdict("OBL-001", "OBL-002", "TC-001", "TC-002"),
            )
        ]
        result = await draft_implementation_plan(
            provider, evidence, source_documents=(brd,)
        )
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(len(requests), 5)
        for index in (0, 1, 4):
            self.assertIn(brd, requests[index].sources)
        self.assertIn(brd, requests[2].sources)
        self.assertIn("planning_obligations", {s.category for s in requests[2].sources})
        for index in (2, 3, 4):
            checks = next(
                s
                for s in requests[index].sources
                if s.category == "planning_fixture_checks"
            )
            self.assertIn("TC-001 requires an empty isolated seed", checks.content)
        self.assertNotIn(brd.artifact_id, {i.artifact_id for i in result.output.inputs})

    @patch(
        "core.v1.services.planning.drafting.audit_test_dependencies",
        new_callable=AsyncMock,
    )
    async def test_source_ledger_survives_task_repair_and_is_cached_with_evidence(
        self, audit
    ):
        audit.return_value = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-002"],
                    reason="Fixture permission guard",
                )
            ]
        )
        evidence = self.evidence()
        architecture_id = uuid4()
        architecture = PriorEvidence(
            artifact_id=architecture_id,
            object_id=architecture_id,
            checksum_sha256="architecture-fixture",
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                architecture_id,
                "architecture.json",
                "architecture_design",
                "application/json",
                '{"build_profile_id": "react-fastapi", "deployment": "PostgreSQL"}',
            ),
        )
        evidence = replace(evidence, additional=(*evidence.additional, architecture))
        profiles = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        )
        configure_build = patch(
            "core.v1.services.planning.drafting.BuildConfig", return_value=profiles
        )
        configure_build.start()
        self.addCleanup(configure_build.stop)
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        defect = clear.model_copy(deep=True)
        defect.coverage[0].status = "missing"
        defect.coverage[0].explanation = "Clarify the affected permission outcome."
        repaired = task_plan()
        repaired.tasks[
            0
        ].description = "Display the reviewed permission before contact."
        revision = TaskPlanRevision(tasks=[repaired.tasks[0]], remove_task_ids=[])
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "o"),
            _agent_result(self.verdict("REQ-001"), "r"),
            _agent_result(plan, "p"),
            _agent_result(defect, "q"),
            _agent_result(revision, "s"),
            _agent_result(clear, "t"),
        ]
        storage = MemoryArtifactStorage()
        with patch(
            "core.v1.services.planning.drafting.perf_counter", side_effect=[10, 11.25]
        ):
            result = await draft_implementation_plan(
                provider, evidence, storage=storage
            )
        self.assertEqual(result.latency_ms, 1250)
        self.assertEqual(result.output.obligations, ledger.criteria)
        self.assertEqual(result.output.plan, repaired)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertIs(requests[0].response_schema, PlanningObligations)
        self.assertEqual([r.response_schema for r in requests].count(TaskPlan), 1)
        self.assertIs(requests[4].response_schema, TaskPlanRevision)
        task_request = requests[2]
        self.assertEqual(task_request.sources[-1].category, "planning_obligations")
        self.assertEqual(
            json.loads(task_request.sources[-1].content),
            [
                {
                    "requirement_id": "REQ-001",
                    "source_quote": ledger.criteria[0].source_quote,
                    "outcomes": {
                        "OBL-001": ledger.criteria[0].acceptance_criteria[0],
                        "OBL-002": ledger.criteria[1].acceptance_criteria[0],
                    },
                }
            ],
        )
        self.assertNotIn("SQLite", requests[0].system_instruction)
        self.assertIn(
            "Architecture pins Build profile react-fastapi",
            task_request.system_instruction,
        )
        self.assertIn("SQLite", task_request.system_instruction)
        self.assertIn(
            "provides no PostgreSQL service or driver", task_request.system_instruction
        )
        self.assertIn(
            "Independent implementation planning review",
            "\n".join(m.text for m in requests[3].messages),
        )
        self.assertIn(
            "Clarify the affected permission outcome", requests[4].messages[-1].text
        )
        final_review_context = "\n".join(m.text for m in requests[5].messages)
        self.assertIn("SQLite", final_review_context)
        self.assertIn("provides no PostgreSQL service or driver", final_review_context)
        self.assertIn("Clarify the affected permission outcome", final_review_context)
        self.assertIn("Preserve the original scope.", final_review_context)
        from core.v1.services.planning.schemas import compact_plan_payload

        self.assertEqual(
            requests[5].sources[-1].content,
            json.dumps(
                compact_plan_payload(repaired.model_dump(mode="json")),
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )
        self.assertEqual(len(result.output.inputs), 3)
        cached_provider = AsyncMock()
        cached = await draft_implementation_plan(
            cached_provider, evidence, storage=storage
        )
        cached_provider.generate.assert_not_called()
        self.assertEqual(cached.output, result.output)
        audit.side_effect = ProviderUnavailableError("provider_unavailable")
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(cached_provider, evidence, storage=storage)
        cached_provider.generate.assert_not_called()

    async def test_five_calls_keep_a_real_test_gap_visible_to_final_review(self):
        evidence = self.evidence()
        plan = task_plan()
        plan.tasks[0].readiness = "ready"
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        prerequisites = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Check permission before contact.",
                    required_task_ids=["TASK-001"],
                    reason="This case verifies the UI outcome only.",
                )
            ]
        )
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (ledger, self.verdict("REQ-001"), plan, prerequisites, clear)
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [r.response_schema for r in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertEqual(requests[0].sources, (evidence.source,))
        self.assertNotIn(
            "test_case_baseline", [s.category for s in requests[1].sources]
        )
        self.assertIn("test_case_baseline", [s.category for s in requests[-1].sources])
        self.assertNotIn("Preserve the original scope.", requests[0].messages[-1].text)
        for request in (requests[2], requests[-1]):
            self.assertTrue(
                any("Preserve the original scope." in m.text for m in request.messages)
            )
        audit = next(
            s
            for s in requests[-1].sources
            if s.category == "planning_test_prerequisites"
        )
        self.assertIn("This case verifies the UI outcome only.", audit.content)
        from core.v1.services.planning.schemas import expand_plan_payload

        reviewed = TaskPlan.model_validate(
            expand_plan_payload(json.loads(requests[-1].sources[-1].content))
        )
        reviewer_instructions = " ".join(
            [requests[-1].system_instruction, *(m.text for m in requests[-1].messages)]
        )
        self.assertNotIn("Return an empty `test_ids` list", reviewer_instructions)
        dependent, blocked = reviewed.tasks
        self.assertEqual(dependent.test_ids, ["TC-001"])
        self.assertEqual(dependent.readiness, "proposed")
        self.assertEqual(blocked.test_ids, [])
        self.assertEqual(blocked.readiness, "blocked")
        self.assertIn("No approved acceptance test", blocked.open_decisions[0])
        self.assertEqual(blocked.blockers, blocked.open_decisions)
        self.assertEqual(result.output.plan, reviewed)

        cached_provider = AsyncMock()
        cached = await draft_implementation_plan(
            cached_provider, evidence, storage=storage
        )
        cached_provider.generate.assert_not_called()
        self.assertEqual(cached.output, result.output)

        # Replacing intermediate evidence cannot silently reuse final review approval.
        audit_key = next(
            key for key, raw in storage.values.items() if "cases" in json.loads(raw)
        )
        del storage.values[audit_key]
        prerequisites.cases[0].reason = "Recreated audit still verifies the UI only."
        recovered_provider = AsyncMock()
        recovered_provider.generate.side_effect = [
            _agent_result(prerequisites, "audit"),
            _agent_result(clear, "review"),
        ]
        recovered = await draft_implementation_plan(
            recovered_provider, evidence, storage=storage
        )
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in recovered_provider.generate.call_args_list
            ],
            [TestPrerequisites, ArtifactQualityReview],
        )
        self.assertEqual(recovered.output.test_dependencies, prerequisites.cases)

    async def test_link_errors_share_one_patch_and_resume_after_interrupted_audit(self):
        evidence = self.evidence()
        good = task_plan()
        ledger = PlanningObligations(
            criteria=[c for t in good.tasks for c in t.source_criteria]
        )
        broken = good.model_copy(deep=True)
        broken.tasks[0].source_criteria[0].source_quote = "invented"
        broken.tasks[0].depends_on = ["TASK-999"]
        broken.coverage[0].task_ids = ["TASK-002"]
        revision = TaskPlanRevision(
            tasks=[good.tasks[0]], remove_task_ids=[], coverage=good.coverage
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ledger, "ledger"),
            _agent_result(self.verdict("REQ-001"), "review"),
            _agent_result(broken, "plan"),
            _agent_result(revision, "patch"),
            ProviderUnavailableError("provider_unavailable"),
        ]
        storage = MemoryArtifactStorage()
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            with self.assertRaises(ProviderUnavailableError):
                await draft_implementation_plan(provider, evidence, storage=storage)
            requests = [call.args[0] for call in provider.generate.call_args_list]
            self.assertEqual(requests[1].thinking_level, "medium")
            self.assertIs(requests[3].response_schema, TaskPlanRevision)
            self.assertEqual(
                [s.category for s in requests[3].sources],
                ["requirement_baseline", "planning_obligations"],
            )
            findings = requests[3].messages[-1].text
            for issue in (
                "unknown task",
                "coverage must match",
                "Missing source-first",
                "invented",
            ):
                self.assertIn(issue, findings)
            resumed = AsyncMock()
            audit = TestPrerequisites(
                cases=[
                    TestPrerequisite(
                        test_id="TC-001",
                        test_quote="Check permission before contact.",
                        required_task_ids=["TASK-001"],
                        reason="Only the UI exposes this permission.",
                    )
                ]
            )
            resumed.generate.side_effect = [
                _agent_result(audit, "audit"),
                _agent_result(self.verdict("OBL-001", "OBL-002", "TC-001"), "review"),
            ]
            result = await draft_implementation_plan(resumed, evidence, storage=storage)
        audit_request, final = [
            call.args[0] for call in resumed.generate.call_args_list
        ]
        self.assertIs(audit_request.response_schema, TestPrerequisites)
        self.assertIs(final.response_schema, ArtifactQualityReview)
        self.assertEqual(final.thinking_level, "high")
        self.assertEqual(result.output.plan.tasks[0].depends_on, ["TASK-002"])
        self.assertNotIn("planning_obligations", {s.category for s in final.sources})
        checklist = final.messages[-1].text
        self.assertIn("tasks[1].source_criteria[0].criterion_indexes[0]", checklist)
        self.assertIn("test-prerequisites.json[0]", checklist)
        self.assertNotIn(audit.cases[0].reason, checklist)
        self.assertNotIn(ledger.criteria[0].source_quote, checklist)

    async def test_repeated_bad_patch_stops_without_full_regeneration(self):
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[c for t in plan.tasks for c in t.source_criteria]
        )
        plan.tasks[0].depends_on = ["TASK-999"]
        empty = TaskPlanRevision(tasks=[], remove_task_ids=[])
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (ledger, self.verdict("REQ-001"), plan, empty, empty)
        ]
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(provider, self.evidence())
        self.assertEqual(
            [c.args[0].response_schema for c in provider.generate.call_args_list],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TaskPlanRevision,
                TaskPlanRevision,
            ],
        )

    async def test_later_executable_case_triggers_task_patch_before_plan_review(self):
        evidence = self.evidence()
        split = task_plan()
        ui, guard = split.tasks
        ledger = PlanningObligations(
            criteria=[*ui.source_criteria, *guard.source_criteria]
        )
        combined = split.model_copy(deep=True)
        combined.tasks = [
            ui.model_copy(
                update={
                    "title": "Review and enforce contact permission",
                    "description": f"{ui.description} {guard.description}",
                    "acceptance_criteria": [
                        *ui.acceptance_criteria,
                        *guard.acceptance_criteria,
                    ],
                    "source_criteria": ledger.criteria,
                    "depends_on": [],
                }
            )
        ]
        combined.coverage[0].task_ids = [ui.task_id]
        case = TestPrerequisite(
            test_id="TC-001",
            test_quote="Check permission before contact.",
            required_task_ids=[guard.task_id, ui.task_id],
            reason="The same case checks both capabilities.",
        )
        combined_case = case.model_copy(update={"required_task_ids": [ui.task_id]})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(item, "fixture")
            for item in (
                ledger,
                self.verdict("REQ-001"),
                split,
                TestPrerequisites(cases=[case]),
                TaskPlanRevision(
                    tasks=combined.tasks,
                    remove_task_ids=[guard.task_id],
                    coverage=combined.coverage,
                ),
                TestPrerequisites(cases=[combined_case]),
                self.verdict("OBL-001", "OBL-002", "TC-001"),
            )
        ]

        result = await draft_implementation_plan(provider, evidence)

        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                TaskPlanRevision,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertIn("TASK-002", requests[4].messages[-1].text)
        self.assertIn("TC-001", requests[4].messages[-1].text)
        (task,) = result.output.plan.tasks
        self.assertEqual(task.test_ids, ["TC-001"])
        self.assertEqual(task.source_criteria, ledger.criteria)
        self.assertEqual(task.blockers, [])
        self.assertEqual(result.output.test_dependencies, [combined_case])

    async def test_review_omissions_retry_only_the_reviewer_and_wrong_mapping_reaudits(
        self,
    ):
        evidence = self.evidence("TC-001: Send a marketing notice after contact.")
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        mapped = TestPrerequisites(
            cases=[
                dict(
                    test_id="TC-001",
                    test_quote="Send a marketing notice after contact.",
                    required_task_ids=["TASK-002"],
                    reason="Incorrectly attributes the acceptance check to the guard.",
                )
            ]
        )
        unmapped = mapped.model_copy(deep=True)
        unmapped.cases[0].status = "unmapped"
        unmapped.cases[0].required_task_ids = []
        unmapped.cases[
            0
        ].reason = "No approved requirement authorizes marketing notices."
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        defect = clear.model_copy(deep=True)
        defect.coverage[-1].status = "conflict"
        defect.coverage[-1].explanation = "TC-001 requires a capability outside scope."
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                mapped,
                self.verdict("OBL-001"),
                ReviewCoveragePatch(
                    corrections=[], missing_coverage=defect.coverage[1:]
                ),
                unmapped,
                clear,
            )
        ]
        storage = MemoryArtifactStorage()
        result = await draft_implementation_plan(provider, evidence, storage=storage)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [r.response_schema for r in requests],
            [
                PlanningObligations,
                ArtifactQualityReview,
                TaskPlan,
                TestPrerequisites,
                ArtifactQualityReview,
                ReviewCoveragePatch,
                TestPrerequisites,
                ArtifactQualityReview,
            ],
        )
        self.assertIn("OBL-002", requests[5].messages[-1].text)
        self.assertIn("outside scope", requests[6].messages[-1].text)
        self.assertEqual(result.output.test_dependencies, unmapped.cases)
        self.assertTrue(all(not task.test_ids for task in result.output.plan.tasks))
        self.assertIn("TC-001", result.output.plan.open_decisions[0])
        cached = AsyncMock()
        self.assertEqual(
            (await draft_implementation_plan(cached, evidence, storage=storage)).output,
            result.output,
        )
        cached.generate.assert_not_called()

        # If mapping generation is interrupted, resume from the rejected evidence.
        expected = result.output.model_copy(deep=True)
        interrupted = AsyncMock()
        interrupted.generate.side_effect = [
            *(
                _agent_result(output, "fixture")
                for output in (
                    ledger,
                    self.verdict("REQ-001"),
                    task_plan(),
                    mapped,
                    defect,
                )
            ),
            ProviderUnavailableError("provider_unavailable"),
        ]
        storage = MemoryArtifactStorage()
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(interrupted, evidence, storage=storage)
        resumed = AsyncMock()
        resumed.generate.side_effect = [
            _agent_result(unmapped, "audit"),
            _agent_result(clear, "review"),
        ]
        restored = await draft_implementation_plan(resumed, evidence, storage=storage)
        self.assertEqual(restored.output, expected)
        self.assertEqual(
            [call.args[0].response_schema for call in resumed.generate.call_args_list],
            [TestPrerequisites, ArtifactQualityReview],
        )

    async def test_prerequisite_source_stays_uncacheable_and_repair_loop_is_bounded(
        self,
    ):
        evidence = self.evidence("TC-001: Send a marketing notice after contact.")
        plan = task_plan()
        ledger = PlanningObligations(
            criteria=[source for task in plan.tasks for source in task.source_criteria]
        )
        mapped = TestPrerequisites(
            cases=[
                dict(
                    test_id="TC-001",
                    test_quote="Send a marketing notice after contact.",
                    required_task_ids=["TASK-002"],
                    reason="Initial prerequisite mapping.",
                )
            ]
        )
        alt_one = mapped.model_copy(deep=True)
        alt_one.cases[0].reason = "First revised prerequisite mapping."
        alt_two = mapped.model_copy(deep=True)
        alt_two.cases[0].reason = "Second revised prerequisite mapping."
        clear = self.verdict("OBL-001", "OBL-002", "TC-001")
        def _defect(note: str) -> ArtifactQualityReview:
            item = clear.model_copy(deep=True)
            item.coverage[-1].status = "missing"
            item.coverage[-1].explanation = note
            item.findings = [
                ReviewFinding(
                    item_key="TC-001",
                    location="test_dependencies[TC-001]",
                    issue=note,
                    correction="Re-verify TC-001 prerequisites.",
                    evidence="TC-001",
                    severity="material",
                    confidence="high",
                )
            ]
            return item

        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "fixture")
            for output in (
                ledger,
                self.verdict("REQ-001"),
                plan,
                mapped,
                _defect("First disputed prerequisite mapping."),
                alt_one,
                _defect("Second disputed prerequisite mapping."),
                alt_two,
                _defect("Third disputed prerequisite mapping."),
                TaskPlanRevision(tasks=[], remove_task_ids=[]),
                TaskPlanRevision(tasks=[], remove_task_ids=[]),
            )
        ]
        with self.assertRaises(ProviderUnavailableError):
            await draft_implementation_plan(provider, evidence)
        calls = [call.args[0] for call in provider.generate.call_args_list]
        first_review = next(
            r
            for r in calls
            if r.response_schema is ArtifactQualityReview
            and any(s.category == "planning_test_prerequisites" for s in r.sources)
        )
        cats = [s.category for s in first_review.sources]
        links_idx = cats.index("planning_checked_links")
        prereq_idx = cats.index("planning_test_prerequisites")
        self.assertLess(links_idx, prereq_idx)
        self.assertFalse(first_review.sources[prereq_idx].cacheable)
        self.assertIn(
            "latest prerequisite task", first_review.sources[links_idx].content
        )
        self.assertIn(
            "Do not mark a test",
            load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN_REVIEW),
        )
        # Exactly 1 initial TestPrerequisites + 2 capped repairs, then escalates to
        # TaskPlanRevision instead of spinning indefinitely on TestPrerequisites.
        schemas = [r.response_schema for r in calls]
        self.assertEqual(schemas.count(TestPrerequisites), 3)
        self.assertIn(TaskPlanRevision, schemas)
