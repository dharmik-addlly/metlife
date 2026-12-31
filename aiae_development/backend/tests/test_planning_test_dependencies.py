"""Reject integration tests scheduled before their actual feature prerequisites."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.planning.schemas import TestPrerequisite, TestPrerequisites
from core.v1.services.planning.test_dependencies import (
    TEST_PLACEMENT_FEEDBACK,
    _audit_parts,
    affected_test_dependencies,
    audit_test_dependencies,
    connect_test_prerequisites,
    include_destination_screens,
    repair_test_placement,
    review_prerequisite,
    validate_prerequisites,
    validate_test_placement,
)
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.requirements.case_baseline import case_sections
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ProviderUnavailableError


class TestDependencyAuditTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.plan = task_plan()
        self.text = (
            "## TC-001 · Review\nOpen the UI and confirm permission.\n"
            "## TC-002 · Guard\nReject missing consent."
        )
        self.cases = [
            TestPrerequisite(
                test_id="TC-001",
                test_quote="Open the UI and confirm permission.",
                required_task_ids=["TASK-001"],
                reason="Needs the UI capability",
            ),
            TestPrerequisite(
                test_id="TC-002",
                test_quote="Reject missing consent.",
                required_task_ids=["TASK-002"],
                reason="Needs the server guard",
            ),
        ]

    async def test_patch_keeps_valid_rows_and_expands_each_approved_result(self):
        body = "\n".join(
            f"## {case.test_id}\n- **Expected result:** {case.test_quote}\n"
            for case in self.cases
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", body
        )
        request = AIRequest(
            "Plan", (), (source,), type(self.plan), "fixture", "v1", "medium"
        )
        rows = [
            case.model_copy(update={"test_quote": "@expected"}) for case in self.cases
        ]
        wrong = rows[1].model_copy(update={"required_task_ids": ["TASK-999"]})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(TestPrerequisites(cases=[rows[0], wrong]), "draft"),
            _agent_result(TestPrerequisites(cases=[rows[1]]), "repair"),
        ]
        storage = MemoryArtifactStorage()
        result = await audit_test_dependencies(
            provider, request, self.plan, [], storage, review_with_plan=True
        )
        cached = await audit_test_dependencies(
            provider, request, self.plan, [], storage, review_with_plan=True
        )
        self.assertEqual(cached.cases, self.cases)
        self.assertEqual(
            review_prerequisite(result.cases[0], case_sections(body)["TC-001"])[
                "test_quote"
            ],
            "@expected",
        )
        self.assertEqual(result.cases, self.cases)
        self.assertEqual(provider.generate.await_count, 2)
        repair = provider.generate.call_args_list[-1].args[0]
        tc_source = next(
            s for s in repair.sources if s.category == "test_case_baseline"
        )
        self.assertIn("TC-002", tc_source.content)
        self.assertNotIn("TC-001", tc_source.content)
        self.assertNotIn(
            "TC-001", " ".join(message.text for message in repair.messages)
        )

    def test_destination_requires_positive_outcome_and_unique_downstream_owner(self):
        screen = (
            prototype_plan()
            .screens[0]
            .model_copy(update={"screen_id": "SCR-001", "title": "Personal Task List"})
        )
        ui, guard = self.plan.tasks
        ui.description = "Implement SCR-001."
        for outcome, move in (
            ("The app opens the Personal Task List.", True),
            ("The Personal Task List request succeeds.", True),
            ("The app never opens the Personal Task List.", False),
            ("The app displays the Personal Task List error.", False),
            ("Access to the Personal Task List is denied.", False),
        ):
            with self.subTest(outcome=outcome):
                case = self.cases[1].model_copy(deep=True)
                sections = {case.test_id: f"- **Expected result:** {outcome}"}
                include_destination_screens(
                    self.plan, [case], sections, [screen], set()
                )
                self.assertEqual(
                    case.required_task_ids,
                    [guard.task_id, ui.task_id] if move else [guard.task_id],
                )
        ui.depends_on = []
        sections = {
            "TC-002": "- **Expected result:** The app opens the Personal Task List."
        }
        include_destination_screens(
            self.plan, [self.cases[1]], sections, [screen], set()
        )
        self.assertEqual(self.cases[1].required_task_ids, [guard.task_id])
        self.assertEqual(ui.depends_on, [])

    def test_control_append_requires_exact_unchanged_outcomes_and_dependencies(self):
        updated = self.plan.model_copy(deep=True)
        updated.tasks[1].description += "\nTest control TC-002: Freeze time in tests."

        def affected():
            return affected_test_dependencies(
                self.plan, updated, self.cases, controls={"TC-002"}
            )

        self.assertEqual(affected(), {"TC-002"})
        updated.tasks[0].depends_on = []
        self.assertIsNone(affected())
        updated.tasks[0].depends_on = ["TASK-002"]
        updated.tasks[1].description += "\nChange the permission check."
        self.assertIsNone(affected())

    def test_ordering_change_reaudits_only_cases_on_that_dependency_path(self):
        updated = self.plan.model_copy(deep=True)
        updated.tasks[0].depends_on = []
        self.assertEqual(
            affected_test_dependencies(self.plan, updated, self.cases), {"TC-001"}
        )
        linked = "TC-001: Review.\nTC-002: Use TC-001.\n"
        self.assertEqual(
            affected_test_dependencies(self.plan, updated, self.cases, baseline=linked),
            {"TC-001", "TC-002"},
        )
        updated.tasks[1].description = "Implement different business behavior."
        self.assertIsNone(affected_test_dependencies(self.plan, updated, self.cases))

    def test_local_change_keeps_independent_owners_and_expands_linked_cases(self):
        self.plan.tasks[0].requirement_ids = ["REQ-002"]
        updated = self.plan.model_copy(deep=True)
        updated.tasks[0].description = "Show the revised permissions."
        baseline = "TC-001: REQ-002: Review.\nTC-002: REQ-001: Guard.\n"

        def scope(text):
            return affected_test_dependencies(
                self.plan, updated, self.cases, baseline=text
            )

        self.assertEqual(scope(baseline), {"TC-001"})
        self.assertEqual(scope(baseline + "Use TC-001."), {"TC-001", "TC-002"})
        self.assertIsNone(scope(baseline + "Use TC-099."))
        self.assertIsNone(scope(self.text))
        updated.tasks[1].description = "Check the revised permissions."
        self.assertEqual(scope(baseline), {"TC-001", "TC-002"})

    def test_future_feature_is_rejected_but_correct_placement_passes(self):
        audit = TestPrerequisites(cases=self.cases)
        validate_prerequisites(audit, self.plan, self.text)
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_test_placement(self.plan, self.cases)
        self.assertIn(
            "TASK-002 assigns TC-001 before required tasks TASK-001",
            error.exception.detail,
        )
        self.plan.tasks[1].test_ids = ["TC-002"]
        validate_test_placement(self.plan, self.cases)

    def test_new_audits_cite_the_effect_while_old_plans_keep_their_quote(self):
        text = self.text.replace(
            "Open the UI and confirm permission.",
            "- **Preconditions:**\n- Open the UI and confirm permission.\n"
            "- **Expected result:** Confirmation invokes the mock service.\n"
            "The response is recorded.",
        )
        audit = TestPrerequisites(cases=self.cases)
        validate_prerequisites(audit, self.plan, text)
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_prerequisites(audit, self.plan, text, require_outcome_quote=True)
        self.assertIn("TC-001: cite an exact clause", error.exception.detail)
        audit.cases[0].test_quote = "the mock service. The response is recorded."
        validate_prerequisites(audit, self.plan, text, require_outcome_quote=True)

    def test_transitive_prerequisites_are_available(self):
        third = self.plan.tasks[1].model_copy(
            update={"task_id": "TASK-003", "test_ids": []}
        )
        self.plan.tasks.append(third)
        self.plan.tasks[1].depends_on = ["TASK-003"]
        self.plan.tasks[1].test_ids = ["TC-002"]
        self.cases[0].required_task_ids = ["TASK-001", "TASK-003"]
        validate_test_placement(self.plan, self.cases)

    def test_repair_moves_the_test_to_its_earliest_valid_task(self):
        earlier, later = self.plan.tasks[1], self.plan.tasks[0]
        earlier.test_ids = ["TC-001", "TC-002"]
        later.test_ids = []
        graph = [task.depends_on for task in self.plan.tasks]

        self.assertTrue(repair_test_placement(self.plan, self.cases))
        self.assertEqual(earlier.test_ids, ["TC-002"])
        self.assertEqual(later.test_ids, ["TC-001"])
        self.assertEqual([task.depends_on for task in self.plan.tasks], graph)
        self.assertFalse(repair_test_placement(self.plan, self.cases))
        validate_test_placement(self.plan, self.cases)

    def test_repair_leaves_plan_intact_when_no_task_has_all_prerequisites(self):
        self.plan.tasks[0].depends_on = []
        self.cases[0].required_task_ids = ["TASK-001", "TASK-002"]
        original = self.plan.model_dump()

        self.assertFalse(repair_test_placement(self.plan, self.cases))
        self.assertEqual(self.plan.model_dump(), original)
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_test_placement(self.plan, self.cases)
        self.assertIn("TC-001 requires TASK-001, TASK-002", error.exception.detail)

    def test_executable_integration_case_connects_only_its_independent_prerequisite(
        self,
    ):
        self.plan.tasks[0].depends_on = []
        self.plan.tasks[0].test_ids = []
        self.plan.tasks[1].test_ids = []
        self.cases[0].required_task_ids = ["TASK-001", "TASK-002"]
        before = [
            task.model_dump(exclude={"depends_on", "test_ids"})
            for task in self.plan.tasks
        ]

        self.assertFalse(connect_test_prerequisites(self.plan, self.cases, {"TC-001"}))
        self.assertTrue(connect_test_prerequisites(self.plan, self.cases, set()))
        self.assertFalse(connect_test_prerequisites(self.plan, self.cases, set()))
        self.assertEqual(
            [
                task.model_dump(exclude={"depends_on", "test_ids"})
                for task in self.plan.tasks
            ],
            before,
        )
        self.assertEqual(sum(len(task.depends_on) for task in self.plan.tasks), 1)
        self.assertTrue(repair_test_placement(self.plan, self.cases))
        validate_test_placement(self.plan, self.cases)

    def test_repair_preserves_an_executable_test_for_each_delivery_task(self):
        self.plan.tasks[0].test_ids = ["TC-001", "TC-002"]
        self.plan.tasks[1].test_ids = ["TC-001"]

        self.assertTrue(repair_test_placement(self.plan, self.cases))
        self.assertEqual(self.plan.tasks[0].test_ids, ["TC-001", "TC-002"])
        self.assertEqual(self.plan.tasks[1].test_ids, ["TC-002"])

    def test_integration_case_stays_with_its_capability_owners(self):
        first, second = self.plan.tasks
        first.depends_on = []
        first.test_ids = []
        second.test_ids = []
        downstream = first.model_copy(
            update={
                "task_id": "TASK-003",
                "depends_on": [first.task_id, second.task_id],
                "test_ids": [],
            }
        )
        self.plan.tasks.append(downstream)
        self.cases[0].required_task_ids = [first.task_id, second.task_id]

        self.assertTrue(connect_test_prerequisites(self.plan, self.cases, set()))
        repair_test_placement(self.plan, self.cases)

        owner = next(task for task in (first, second) if task.depends_on)
        self.assertIn("TC-001", owner.test_ids)
        self.assertEqual(downstream.depends_on, [first.task_id, second.task_id])
        self.assertNotIn("TC-001", downstream.test_ids)
        validate_test_placement(self.plan, self.cases)

    async def test_saved_placement_rejection_is_repaired_without_redrafting(self):
        request = AIRequest(
            system_instruction="Plan",
            messages=(),
            sources=(),
            response_schema=type(self.plan),
            model="fixture",
            prompt_version="fixture",
            thinking_level="low",
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(self.plan, "draft")

        def validate(value):
            validate_test_placement(value, self.cases)

        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                provider,
                request,
                validate,
                "Coverage",
                [],
                None,
                storage,
                max_attempts=1,
            )

        def repair(value):
            repair_test_placement(value, self.cases)
            validate(value)

        recovered_provider = AsyncMock()
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            new_callable=AsyncMock,
        ) as reviewer:
            plan = await reviewed_draft(
                recovered_provider,
                request,
                repair,
                "Coverage",
                [],
                None,
                storage,
                recheck_rejected=lambda detail: detail.endswith(
                    TEST_PLACEMENT_FEEDBACK
                ),
            )
        recovered_provider.generate.assert_not_called()
        reviewer.assert_awaited_once()
        self.assertEqual(plan.tasks[0].test_ids, ["TC-001"])
        self.assertEqual(plan.tasks[1].test_ids, ["TC-002"])

    def test_failed_case_cannot_be_removed_from_every_task(self):
        self.plan.tasks[0].test_ids = []
        self.plan.tasks[1].test_ids = ["TC-002"]
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_test_placement(self.plan, self.cases)
        self.assertIn("no implementing task: TC-001", error.exception.detail)

    def test_cross_case_quotes_unknown_tasks_and_missing_cases_fail(self):
        for change in [
            {"test_quote": "   "},
            {"test_quote": "Reject missing consent."},
            {"required_task_ids": ["TASK-999"]},
            {"required_task_ids": ["TASK-001", "TASK-001"]},
        ]:
            bad = TestPrerequisites(
                cases=[self.cases[0].model_copy(update=change), self.cases[1]]
            )
            with self.assertRaises(ProviderUnavailableError):
                validate_prerequisites(bad, self.plan, self.text)
        with self.assertRaises(ProviderUnavailableError):
            validate_prerequisites(
                TestPrerequisites(cases=self.cases[:1]), self.plan, self.text
            )

    def test_only_explicitly_unmapped_cases_may_have_no_task_owners(self):
        unmapped = self.cases[1].model_copy(
            update={"status": "unmapped", "required_task_ids": []}
        )
        cases = [self.cases[0], unmapped]
        validate_prerequisites(TestPrerequisites(cases=cases), self.plan, self.text)
        repair_test_placement(self.plan, cases)
        validate_test_placement(self.plan, cases, allow_unmapped=True)
        with self.assertRaises(ProviderUnavailableError):
            validate_test_placement(self.plan, cases)
        with self.assertRaises(ProviderUnavailableError):
            validate_prerequisites(
                TestPrerequisites(
                    cases=[cases[0], unmapped.model_copy(update={"status": "mapped"})]
                ),
                self.plan,
                self.text,
            )

    async def test_one_task_planning_still_checks_for_unmapped_cases(self):
        plan = self.plan.model_copy(update={"tasks": [self.plan.tasks[1]]})
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", self.text
        )
        request = AIRequest(
            system_instruction="Plan",
            messages=(),
            sources=(source,),
            response_schema=type(plan),
            model="fixture",
            prompt_version="fixture",
            thinking_level="low",
        )
        cases = [
            self.cases[0].model_copy(
                update={"status": "unmapped", "required_task_ids": []}
            ),
            self.cases[1],
        ]
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            TestPrerequisites(cases=cases), "audit"
        )
        result = await audit_test_dependencies(
            provider, request, plan, [], review_with_plan=True
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(result.cases, cases)

    async def test_large_audit_reviews_independent_cases_and_reuses_finished_batches(
        self,
    ):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(32)
        ]
        text = "# Acceptance Test Case Baseline\n\n" + "".join(
            f"## {case.test_id} · Review\n{case.test_quote}\n"
            + "Review the saved reply. " * 20
            + "\n"
            for case in cases
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
        )
        request = AIRequest(
            "Plan", (), (source,), type(self.plan), "test", "v1", "high"
        )
        storage = MemoryArtifactStorage()
        reviews = []
        generated = []
        started = asyncio.Event()

        async def generate(current):
            body = next(
                s.content for s in current.sources if s.category == "test_case_baseline"
            )
            selected = [case for case in cases if case.test_id in body]
            self.assertIn("# Acceptance Test Case Baseline", body)
            self.assertEqual(len(selected), 16)
            if current.response_schema is TestPrerequisites:
                generated.append(selected[0].test_id)
                return _agent_result(TestPrerequisites(cases=selected), "draft")
            self.assertIs(current.response_schema, ArtifactQualityReview)
            reviews.append(selected[0].test_id)
            if len(reviews) == 2:
                started.set()
            await asyncio.wait_for(started.wait(), timeout=2)
            if len(reviews) == 2 and selected[0] == cases[16]:
                raise ProviderUnavailableError("provider_timeout")
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Verified each case",
                            candidate_location="cases",
                            status="covered",
                            explanation="Setup and outcomes assigned.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "review",
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with self.assertRaises(ProviderUnavailableError):
            await audit_test_dependencies(provider, request, self.plan, [], storage)
        result = await audit_test_dependencies(
            provider, request, self.plan, [], storage
        )
        self.assertEqual(result.cases, cases)
        self.assertCountEqual(generated, ["TC-000", "TC-016"])
        self.assertCountEqual(reviews, ["TC-000", "TC-016", "TC-016"])

    async def test_uneven_audit_balances_groups_and_preserves_case_order(self):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(27)
        ]
        text = "".join(
            f"## {case.test_id}\n{case.test_quote}\n" + "Verify the reply. " * 12 + "\n"
            for case in cases
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
        )
        request = AIRequest(
            "Plan", (), (source,), type(self.plan), "test", "v1", "medium"
        )
        sizes = []

        async def generate(current):
            body = next(
                s for s in current.sources if s.category == "test_case_baseline"
            ).content
            batch = [c for c in cases if c.test_id in body]
            sizes.append(len(batch))
            return _agent_result(TestPrerequisites(cases=batch), "audit")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            result = await audit_test_dependencies(
                provider, request, self.plan, [], review_with_plan=True
            )
        self.assertCountEqual(sizes, [14, 13])
        self.assertEqual(result.cases, cases)

    async def test_large_audit_uses_smaller_parallel_groups_with_bounded_duplication(
        self,
    ):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(96)
        ]
        text = "".join(
            f"## {case.test_id} · Review\n- **Requirements:** REQ-{i // 16 + 1:03}\n"
            f"{case.test_quote}\n" + "Check saved values. " * 12 + "\n"
            for i, case in enumerate(cases)
        )
        rules = "# Requirement Story Baseline\n" + "".join(
            f"## REQ-{i:03} · Group\n- **Type:** functional\n### Acceptance scenarios\n"
            f"### REQ-{i:03}-SC-01 · Positive · Save\n- **Then:** "
            + "Check persisted state. " * 600
            + "\n"
            for i in range(1, 7)
        )
        sources = (
            AISource(uuid4(), "cases.md", "test_case_baseline", "text/markdown", text),
            AISource(
                uuid4(), "rules.md", "requirement_baseline", "text/markdown", rules
            ),
        )
        request = AIRequest(
            "Plan", (), sources, type(self.plan), "test", "v1", "medium"
        )
        sizes = []
        ready = asyncio.Event()

        async def generate(current):
            body = next(
                s for s in current.sources if s.category == "test_case_baseline"
            ).content
            baseline = next(
                s for s in current.sources if s.category == "requirement_baseline"
            ).content
            selected = [c for c in cases if c.test_id in body]
            self.assertIn(len(selected), (16, 32))
            self.assertEqual(
                baseline.count("Check persisted state."), 600 * len(selected) // 16
            )
            sizes.append(sum(len(s.content) for s in current.sources))
            if len(sizes) == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(TestPrerequisites(cases=selected), "audit")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8):
            result = await audit_test_dependencies(
                provider, request, self.plan, [], review_with_plan=True
            )
        self.assertEqual(result.cases, cases)
        self.assertLess(max(sizes), (len(text) + len(rules)) / 2)
        self.assertLess(sum(sizes), (len(text) + len(rules)) * 1.2)

    def test_structured_audit_limits_shared_evidence_at_batch_boundaries(self):
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8):
            for count in (63, 64, 65, 100):
                with self.subTest(count=count):
                    text = "".join(
                        f"## TC-{i:03} · Review\n- **Requirements:** REQ-001\n"
                        "- **Expected result:** Verify the approved condition.\n"
                        for i in range(1, count + 1)
                    )
                    source = AISource(
                        uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
                    )
                    shared = replace(
                        source,
                        category="implementation_task_outcomes",
                        content="条件" * 11_000,
                    )
                    request = AIRequest(
                        "Plan",
                        (),
                        (source, shared),
                        TestPrerequisites,
                        "test",
                        "v1",
                        "medium",
                    )
                    sections = case_sections(text)
                    parts = _audit_parts(request, text, sections, True)
                    self.assertEqual(len(parts), 1 if count <= 64 else 2)
                    self.assertEqual(
                        [key for _, body in parts for key in case_sections(body)],
                        list(sections),
                    )
                    self.assertTrue(all(part.sources[1] == shared for part, _ in parts))

    async def test_medium_audit_packs_exact_evidence_and_limits_duplicate_input(self):
        """Keep traceable task text and independent owner coverage in both prompts."""
        rules = "# Requirement Story Baseline\n\n"
        text = "# Acceptance Test Case Baseline\n\n"
        criteria = []
        owner_ids = []
        for index in range(1, 47):
            owner = f"REQ-{(index - 1) // 8 + 1:03}"
            if owner not in owner_ids:
                owner_ids.append(owner)
                rules += f"## {owner} · Owner\n- **Type:** functional\n"
                rules += "### Acceptance scenarios\n"
            scenario = f"{owner}-SC-{index:02}"
            given = f"Record {index} exists. " + "The record has a saved state. " * 9
            when = "Update the value. " * 8
            then = "The change remains visible. " * 10
            rules += (
                f"### {scenario} · Positive · Update\n\n"
                "- **Coverage status:** specified\n"
                "- **Coverage rationale:** Verify the persisted value.\n"
                f"- **Given:** {given}\n- **When:** {when}\n- **Then:** {then}\n"
            )
            criteria.append(f"{scenario} · Given {given} When {when} Then {then}")
            text += (
                f"## TC-{index:03} · Review\n\n"
                f"- **Requirements:** {owner}\n- **Scenarios:** {scenario}\n"
                "- **Category:** positive\n- **Mandatory:** Yes\n"
                "- **Audience:** technical\n- **Preconditions:**\n"
                f"- {given}\n- **Steps:**\n1. {when}\n"
                f"- **Expected result:** {then}\n"
            )
        self.plan.tasks[0].requirement_ids = owner_ids
        self.plan.tasks[0].acceptance_criteria = [*criteria, "Nonmatching literal"]
        inputs = (
            AISource(uuid4(), "cases", "test_case_baseline", "text/markdown", text),
            AISource(uuid4(), "rules", "requirement_baseline", "text/markdown", rules),
        )
        request = AIRequest("Plan", (), inputs, type(self.plan), "test", "v1", "medium")
        received = []
        ready = asyncio.Event()

        async def generate(current):
            by_cat = {s.category: s.content for s in current.sources}
            body = by_cat["test_case_baseline"]
            baseline = by_cat["requirement_baseline"]
            tasks = by_cat["implementation_task_outcomes"]
            received.append(current)
            self.assertEqual(baseline.count("The record has a saved state."), 46 * 9)
            outcomes = json.loads(tasks)[0]["acceptance_criteria"]
            if len(case_sections(body)) <= 23:
                self.assertEqual(outcomes[0], {"s": "REQ-001-SC-01"})
            else:
                self.assertEqual(outcomes[0], criteria[0])
            self.assertEqual(outcomes[-1], "Nonmatching literal")
            if len(received) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(
                TestPrerequisites(
                    cases=[
                        self.cases[0].model_copy(
                            update={"test_id": key, "test_quote": "@expected"}
                        )
                        for key in case_sections(body)
                    ]
                ),
                "audit",
            )

        provider = AsyncMock()
        provider.concurrency_limit = 2
        provider.generate.side_effect = generate
        result = await audit_test_dependencies(
            provider, request, self.plan, [], review_with_plan=True
        )
        self.assertEqual(len(received), 2)
        self.assertEqual([c.test_id for c in result.cases], list(case_sections(text)))
        self.assertTrue(all(c.test_quote == then.strip() for c in result.cases))

        received.clear()
        ids = set(list(case_sections(text))[:43])
        partial = await audit_test_dependencies(
            provider, request, self.plan, [], review_with_plan=True, case_ids=ids
        )
        self.assertEqual(len(received), 2)
        self.assertEqual({c.test_id for c in partial.cases}, ids)
        received.clear()
        await audit_test_dependencies(
            provider,
            request,
            self.plan,
            [],
            review_with_plan=True,
            case_ids=ids,
            refresh_feedback="Review the assigned cases.",
        )
        self.assertEqual(len(received), 1)
        self.assertEqual(
            set(
                case_sections(
                    next(
                        s
                        for s in received[0].sources
                        if s.category == "test_case_baseline"
                    ).content
                )
            ),
            ids,
        )

    async def test_large_plan_audit_limits_repeated_evidence_to_two_batches(self):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(64)
        ]
        text = "".join(
            f"## {case.test_id}\n{case.test_quote}\n" + "Check the record. " * 30 + "\n"
            for case in cases
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
        )
        rules = replace(
            source, category="requirement_baseline", content="x" * len(text)
        )
        request = AIRequest(
            "Plan", (), (source, rules), type(self.plan), "test", "v1", "medium"
        )
        sizes = []

        async def generate(current):
            batch = [
                c
                for c in cases
                if c.test_id
                in next(
                    s for s in current.sources if s.category == "test_case_baseline"
                ).content
            ]
            sizes.append(len(batch))
            return _agent_result(TestPrerequisites(cases=batch), "audit")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            result = await audit_test_dependencies(
                provider, request, self.plan, [], review_with_plan=True
            )
            self.assertEqual(result.cases, cases)
            huge = replace(rules, content=rules.content * 2)
            await audit_test_dependencies(
                provider,
                replace(request, sources=(source, huge)),
                self.plan,
                [],
                review_with_plan=True,
            )
        self.assertEqual(sizes, [32, 32, 64])

    async def test_partial_links_keep_only_connected_cases_together(self):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(24)
        ]
        links = {0: "TC-022", 22: "TC-023", 23: "TC-000"}
        text = "".join(
            f"## {case.test_id} · Example\n{case.test_quote}\n"
            + "Use the result of "
            + links.get(i, "this case")
            + " Verify the result." * 12
            + "\n"
            for i, case in enumerate(cases)
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
        )
        request = AIRequest(
            "Plan", (), (source,), type(self.plan), "test", "v1", "medium"
        )
        seen = []
        ready = asyncio.Event()

        async def generate(current):
            body = next(
                s for s in current.sources if s.category == "test_case_baseline"
            ).content
            batch = [case for case in cases if f"## {case.test_id} " in body]
            seen.append({case.test_id for case in batch})
            if len(seen) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            return _agent_result(TestPrerequisites(cases=batch), "audit")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        result = await audit_test_dependencies(
            provider, request, self.plan, [], review_with_plan=True
        )
        self.assertEqual([len(keys) for keys in seen], [12, 12])
        self.assertTrue(any(set(links.values()) <= keys for keys in seen))
        self.assertEqual(result.cases, cases)

    async def test_linked_cases_stay_in_one_audit(self):
        cases = [
            self.cases[0].model_copy(update={"test_id": f"TC-{i:03d}"})
            for i in range(32)
        ]
        text = "".join(
            f"## {case.test_id} · Review\n{case.test_quote}\n"
            "Use the saved result of TC-001.\n"
            for case in cases
        )
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", text
        )
        request = AIRequest(
            "Plan", (), (source,), type(self.plan), "test", "v1", "high"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            TestPrerequisites(cases=cases), "draft"
        )
        result = await audit_test_dependencies(
            provider, request, self.plan, [], review_with_plan=True
        )
        self.assertEqual(result.cases, cases)
        provider.generate.assert_awaited_once()
        self.assertEqual(
            next(
                s
                for s in provider.generate.await_args.args[0].sources
                if s.category == "test_case_baseline"
            ).content,
            text,
        )

    async def test_audit_excludes_assignments_and_reuses_only_matching_outcomes(self):
        source = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", self.text
        )
        request = AIRequest(
            system_instruction="Plan",
            messages=(),
            sources=(source,),
            response_schema=type(self.plan),
            model="fixture",
            prompt_version="fixture",
            thinking_level="high",
        )
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001 and TC-002 prerequisites",
                    candidate_location="cases",
                    status="covered",
                    explanation="Fixture audit",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(TestPrerequisites(cases=self.cases), "a"),
            _agent_result(clear, "r"),
        ]
        storage = MemoryArtifactStorage()
        result = await audit_test_dependencies(
            provider, request, self.plan, [], storage
        )
        self.assertEqual(result.cases, self.cases)
        audit_request = provider.generate.call_args_list[0].args[0]
        outcomes = json.loads(
            next(
                s
                for s in audit_request.sources
                if s.category == "implementation_task_outcomes"
            ).content
        )
        self.assertTrue(all("test_ids" not in task for task in outcomes))
        fixed = self.plan.model_copy(deep=True)
        fixed.tasks[1].test_ids = ["TC-002"]
        cached = AsyncMock()
        await audit_test_dependencies(cached, request, fixed, [], storage)
        cached.generate.assert_not_called()
        changed = replace(
            request,
            sources=(replace(source, content=self.text + "\nA new expected outcome."),),
        )
        revised = AsyncMock()
        revised.generate.side_effect = [
            _agent_result(TestPrerequisites(cases=self.cases), "a"),
            _agent_result(clear, "r"),
        ]
        await audit_test_dependencies(revised, changed, self.plan, [], storage)
        self.assertEqual(revised.generate.await_count, 2)
