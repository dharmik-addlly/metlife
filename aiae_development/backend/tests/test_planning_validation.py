"""Check flexible task decomposition and reject invalid coverage and dependencies."""

import unittest

from core.v1.services.planning.validation import (
    validate_obligations,
    validate_task_plan,
)
from core.v1.services.prototype.validation import bind_criterion_tasks, validate_plan
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ProviderUnavailableError


class PlanningValidationTests(unittest.TestCase):
    def test_source_first_outcomes_cannot_disappear_behind_requirement_coverage(self):
        plan = task_plan()
        obligations = [source for t in plan.tasks for source in t.source_criteria]
        text = "# REQ-001\nOnly contact leads with confirmed consent."
        validate_obligations(obligations, {"REQ-001"}, text)
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text=text,
            obligations=obligations,
        )
        changed = plan.model_copy(deep=True)
        changed.tasks[0].acceptance_criteria = ["A partial implementation."]
        changed.tasks[0].source_criteria[0].acceptance_criteria = [
            "A partial implementation."
        ]
        validate_task_plan(changed, {"REQ-001"}, {"TC-001"}, requirement_text=text)
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                changed,
                {"REQ-001"},
                {"TC-001"},
                requirement_text=text,
                obligations=obligations,
            )
        for source in ("# REQ-001\nUnrelated.", "# REQ-002\n" + text):
            with self.subTest(source=source):
                if source.startswith("# REQ-002"):
                    with self.assertRaises(ProviderUnavailableError):
                        validate_obligations(obligations, {"REQ-002"}, source)
                else:
                    with self.assertRaises(ProviderUnavailableError):
                        validate_obligations(obligations, {"REQ-001"}, source)

    def test_task_bookkeeping_uses_declared_criteria_without_creating_views(self):
        plan, tasks = prototype_plan(), task_plan()
        for screen in plan.screens:
            screen.task_ids = []
        original = [
            (screen.screen_id, screen.requirement_ids, screen.fields)
            for screen in plan.screens
        ]
        bind_criterion_tasks(plan, tasks)
        validate_plan(plan, {"REQ-001"}, tasks)
        self.assertEqual(
            original,
            [
                (screen.screen_id, screen.requirement_ids, screen.fields)
                for screen in plan.screens
            ],
        )
        plan.criterion_coverage[0].task_ids = ["TASK-999"]
        bind_criterion_tasks(plan, tasks)
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(plan, {"REQ-001"}, tasks)

    def test_every_task_outcome_has_verbatim_evidence_and_separate_readiness(self):
        source = "# REQ-001\nOnly contact leads with confirmed consent."
        plan = task_plan()
        validate_task_plan(plan, {"REQ-001"}, {"TC-001"}, requirement_text=source)
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text=source.replace("confirmed consent", "confirmed\nconsent"),
        )
        for mutate in [
            lambda p: p.tasks[0].source_criteria.clear(),
            lambda p: setattr(
                p.tasks[0].source_criteria[0], "source_quote", "Invented rule"
            ),
            lambda p: p.tasks[0].acceptance_criteria.append("Unsupported outcome"),
            lambda p: setattr(p.tasks[0], "ui_impact", "blocked"),
            lambda p: setattr(p.tasks[0], "readiness", "blocked"),
        ]:
            candidate = task_plan()
            mutate(candidate)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_task_plan(
                    candidate, {"REQ-001"}, {"TC-001"}, requirement_text=source
                )

    def test_blocked_prerequisite_prevents_ready_status(self):
        plan = task_plan()
        plan.tasks[0].readiness = "ready"
        plan.tasks[1].readiness = "blocked"
        plan.tasks[1].blockers = ["Approved consent definition pending"]
        plan.tasks[1].open_decisions = ["Define approved consent semantics"]
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                plan,
                {"REQ-001"},
                {"TC-001"},
                requirement_text="Only contact leads with confirmed consent.",
            )

    def test_quote_from_another_requirement_is_rejected(self):
        plan = task_plan()
        text = (
            "# REQ-001\nA different obligation.\n# REQ-002\n"
            "Only contact leads with confirmed consent."
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(plan, {"REQ-001"}, {"TC-001"}, requirement_text=text)

    def test_quote_ownership_handles_all_markdown_heading_levels(self):
        for level in range(1, 7):
            heading = "#" * level
            source = f"{heading} REQ-001\nOnly contact leads with confirmed consent."
            with self.subTest(level=level):
                validate_task_plan(
                    task_plan(), {"REQ-001"}, {"TC-001"}, requirement_text=source
                )
                for wrong_source in (
                    f"{heading} REQ-001\nUnrelated.\n{heading} REQ-002\n"
                    "Only contact leads with confirmed consent.",
                    f"{heading} REQ-002\nOnly contact leads with confirmed consent.",
                ):
                    with self.assertRaises(ProviderUnavailableError):
                        validate_task_plan(
                            task_plan(),
                            {"REQ-001"},
                            {"TC-001"},
                            requirement_text=wrong_source,
                        )

    def test_proposed_task_does_not_hide_a_transitive_blocker(self):
        plan = task_plan()
        middle = plan.tasks[1].model_copy(deep=True)
        middle.task_id = "TASK-003"
        middle.depends_on = ["TASK-002"]
        plan.tasks.append(middle)
        plan.coverage[0].task_ids.append("TASK-003")
        plan.tasks[0].depends_on = ["TASK-003"]
        plan.tasks[0].readiness = "ready"
        plan.tasks[1].readiness = "blocked"
        plan.tasks[1].blockers = ["Approved consent semantics pending"]
        plan.tasks[1].open_decisions = ["Approve consent semantics"]
        with self.assertRaises(ProviderUnavailableError):
            validate_task_plan(
                plan,
                {"REQ-001"},
                {"TC-001"},
                requirement_text="Only contact leads with confirmed consent.",
            )
        plan.tasks[0].readiness = "proposed"
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text="Only contact leads with confirmed consent.",
        )

    def test_prototype_cannot_drop_or_change_quoted_task_criteria(self):
        for mutate in [
            lambda p: p.criterion_coverage.clear(),
            lambda p: setattr(
                p.criterion_coverage[0], "source_quote", "Different rule"
            ),
            lambda p: p.criterion_coverage[0].task_ids.pop(),
            lambda p: p.criterion_coverage[0].screen_ids.append("SCR-999"),
        ]:
            plan = prototype_plan()
            mutate(plan)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_plan(plan, {"REQ-001"}, task_plan())

    def test_one_requirement_can_have_multiple_tasks_and_one_task_multiple_views(self):
        tasks = task_plan()
        validate_task_plan(tasks, {"REQ-001"}, {"TC-001"})
        validate_plan(prototype_plan(), {"REQ-001"}, tasks)
        self.assertEqual(len(tasks.coverage[0].task_ids), 2)

    def test_missing_invented_and_cyclic_task_links_are_rejected(self):
        for mutate in [
            lambda p: p.coverage.clear(),
            lambda p: p.coverage[0].task_ids.pop(),
            lambda p: p.tasks[0].requirement_ids.append("REQ-999"),
            lambda p: p.tasks[0].test_ids.append("TC-999"),
            lambda p: p.tasks[0].depends_on.append("TASK-999"),
            lambda p: p.tasks[1].depends_on.append("TASK-001"),
        ]:
            plan = task_plan()
            mutate(plan)
            with (
                self.subTest(change=mutate),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_task_plan(plan, {"REQ-001"}, {"TC-001"})

    def test_prototype_must_cover_every_ui_task_with_consistent_requirement_links(self):
        plan = prototype_plan()
        for screen in plan.screens:
            screen.task_ids = []
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(plan, {"REQ-001"}, task_plan())
