"""Deterministic routing tests for Requirements approval gates."""

import unittest
from uuid import uuid4

from core.v1.services.agents.graph.requirements import (
    _after_requirements_decision,
    _after_test_case_decision,
    _decision_update,
)
from model.api.v1.requirements import RequirementsDecisionResponse
from utils.v1.enum import (
    ApprovalStatus,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)


class RequirementsWorkflowRoutingTests(unittest.TestCase):
    def _response(
        self,
        status: ApprovalStatus,
        roles: list[RoleKey],
    ) -> RequirementsDecisionResponse:
        return RequirementsDecisionResponse(
            approval_id=uuid4(),
            status=status,
            remaining_roles=roles,
            current_stage=LifecycleStage.REQUIREMENTS,
            conversation_status=ConversationStatus.OPEN,
        )

    def test_requirement_gate_can_read_remaining_roles_from_older_results(self) -> None:
        update = _decision_update(
            self._response(
                ApprovalStatus.APPROVED,
                [RoleKey.TECHNICAL_OWNER],
            ),
            "requirements_revision",
            "test_cases_started",
            "waiting_for_requirements_approval",
        )
        self.assertEqual(update["phase"], "waiting_for_requirements_approval")
        self.assertEqual(
            _after_requirements_decision(update),
            "requirements_decision_gate",
        )

    def test_change_request_ends_at_the_correct_revision_phase(self) -> None:
        update = _decision_update(
            self._response(ApprovalStatus.CHANGES_REQUESTED, []),
            "test_cases_revision",
            "completed",
            "waiting_for_test_case_approval",
        )
        self.assertEqual(update["phase"], "test_cases_revision")
        self.assertEqual(_after_test_case_decision(update), "end")

    def test_final_test_case_approval_completes(self) -> None:
        update = _decision_update(
            self._response(ApprovalStatus.APPROVED, []),
            "test_cases_revision",
            "completed",
            "waiting_for_test_case_approval",
        )
        self.assertEqual(update["phase"], "completed")
        self.assertEqual(_after_test_case_decision(update), "end")
