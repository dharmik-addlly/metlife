"""Exercise additive acceptance repairs without rewriting the source ledger."""

import json
import unittest
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.planning.drafting import _expand_outcomes, _ledger_text, _outcomes
from core.v1.services.planning.revisions import (
    apply_task_revision,
    task_revision_request,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TaskPlanRevision,
)
from core.v1.services.planning.validation import validate_task_plan
from tests.planning_results import task_plan
from utils.v1.errors import ProviderUnavailableError


class CriterionAdditionTests(unittest.TestCase):
    def setUp(self):
        self.plan = task_plan()
        self.ledger = PlanningObligations(
            criteria=[row for t in self.plan.tasks for row in t.source_criteria]
        )
        self.outcomes = _outcomes(self.ledger)
        self.addition = dict(
            task_id="TASK-001",
            criterion_index=0,
            criterion="A missing permission blocks the contact button.",
        )

    def validate(self, plan):
        validate_task_plan(
            plan,
            {"REQ-001"},
            {"TC-001"},
            requirement_text="## REQ-001\nOnly contact leads with confirmed consent.",
            obligations=self.ledger.criteria,
        )

    def test_add_to_compact_outcome_preserving_quote_with_or_without_description(self):
        ledger = AISource(
            uuid4(),
            "ledger.json",
            "planning_obligations",
            "application/json",
            _ledger_text(self.outcomes),
        )
        request = AIRequest("Plan", (), (ledger,), TaskPlan, "fake", "test", "high")
        retry = task_revision_request(
            request, self.plan, ["tasks[0].acceptance_criteria[0] misses a control."]
        )
        self.assertIn("criterion_additions", retry.messages[-1].text)
        snapshot = TaskPlan.model_validate_json(retry.messages[-2].text)
        changed = snapshot.tasks[0]
        self.assertEqual(changed.acceptance_criteria, ["OBL-001"])
        changed.description += " Show unavailable actions."
        original = self.plan.model_dump_json()
        for tasks in ([], [changed]):
            edit = retry.response_schema(
                tasks=tasks, remove_task_ids=[], criterion_additions=[self.addition]
            )
            updated = apply_task_revision(self.plan, edit)
            _expand_outcomes(updated, self.outcomes)
            _expand_outcomes(updated, self.outcomes)
            self.validate(updated)
            task = updated.tasks[0]
            self.assertEqual(
                task.description,
                changed.description if tasks else self.plan.tasks[0].description,
            )
            self.assertEqual(
                task.acceptance_criteria,
                [*self.plan.tasks[0].acceptance_criteria, self.addition["criterion"]],
            )
            self.assertEqual(
                task.source_criteria[0].acceptance_criteria, task.acceptance_criteria
            )
            self.assertEqual(updated.tasks[1], self.plan.tasks[1])
            self.assertEqual(self.plan.model_dump_json(), original)
            self.assertNotIn(
                "criterion_additions", json.loads(updated.model_dump_json())
            )

    def test_shared_quote_extends_only_the_selected_outcome(self):
        first, second = self.plan.tasks
        first.acceptance_criteria.extend(second.acceptance_criteria)
        first.source_criteria.extend(second.source_criteria)
        patch = TaskPlanRevision(
            tasks=[],
            remove_task_ids=[],
            criterion_additions=[self.addition | {"criterion_index": 1}],
        )
        updated = apply_task_revision(self.plan, patch)
        self.validate(updated)
        untouched, extended = updated.tasks[0].source_criteria
        self.assertEqual(untouched, first.source_criteria[0])
        self.assertEqual(
            extended.acceptance_criteria,
            [*second.acceptance_criteria, self.addition["criterion"]],
        )

    def test_invalid_additions_do_not_mutate_original_or_bypass_validation(self):
        saved = self.plan.model_dump_json()
        for changes in (
            {"task_id": "TASK-999"},
            {"criterion_index": 1},
            {"criterion": "OBL-001"},
            {"criterion": "  "},
            {"criterion": self.plan.tasks[0].acceptance_criteria[0]},
        ):
            edit = TaskPlanRevision(
                tasks=[],
                remove_task_ids=[],
                criterion_additions=[self.addition | changes],
            )
            with self.assertRaises(ProviderUnavailableError):
                apply_task_revision(self.plan, edit)
        edit = TaskPlanRevision(
            tasks=[], remove_task_ids=[], criterion_additions=[self.addition]
        )
        for invalid in (
            edit.model_copy(update={"remove_task_ids": ["TASK-001"]}),
            edit.model_copy(
                update={"criterion_additions": edit.criterion_additions * 2}
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_task_revision(self.plan, invalid)
        ambiguous = self.plan.model_copy(deep=True)
        ambiguous.tasks[0].source_criteria *= 2
        with self.assertRaises(ProviderUnavailableError):
            apply_task_revision(ambiguous, edit)
        updated = apply_task_revision(self.plan, edit)
        updated.tasks[0].source_criteria[0].source_quote = "Invented evidence"
        with self.assertRaises(ProviderUnavailableError):
            self.validate(updated)
        self.assertEqual(self.plan.model_dump_json(), saved)
