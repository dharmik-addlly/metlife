"""Reusable setup helpers for Requirements lifecycle integration tests."""

from collections.abc import Callable, Sequence
from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.runtime.contracts import AIResult
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    AccessAssignment,
    Approval,
    ApprovalInput,
    Message,
)
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_results import LifecycleProvider, requirements_result
from utils.v1.enum import (
    ApprovalStatus,
    AssignmentStatus,
    MessageKind,
    RoleKey,
)


class RequirementsLifecycleCase(AgentLifecycleCase):
    async def draft_context(self) -> UUID:
        started = await self._stream({"action": "start_context"})
        self.assertEqual(started.status_code, 200, started.text)
        batch_id = self._event_data(started, "clarification_completed")[
            "question_batch_id"
        ]
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        assert question is not None
        answered = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": batch_id,
                "answers": [
                    {"question_id": str(question.id), "custom_answer": "India"}
                ],
            }
        )
        self.assertEqual(answered.status_code, 200, answered.text)
        return UUID(
            str(
                self._event_data(answered, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )

    async def approve_context(
        self,
        next_results: Callable[[UUID], Sequence[AIResult]] | None = None,
        *,
        reviewer: CurrentPrincipal | None = None,
    ) -> UUID:
        package_id = await self.draft_context()
        self.provider = LifecycleProvider(
            list(
                next_results(package_id)
                if next_results is not None
                else [requirements_result(package_id)]
            )
        )
        original = self.principal
        try:
            self.principal = reviewer or original
            approved = await self._stream(
                {
                    "action": "decide_context_package",
                    "package_artifact_id": str(package_id),
                    "decision": "approve",
                }
            )
        finally:
            self.principal = original
        self.assertEqual(approved.status_code, 200, approved.text)
        self.requirements_started_response = approved
        return package_id

    async def decide(self, conversation_id, action, artifact_id, **values):
        return await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": action,
                "conversation_id": str(conversation_id),
                "artifact_id": str(artifact_id),
                "decision": "approve",
                **values,
            },
        )

    async def assert_gate(self, artifact_id, input_ids, gate_key) -> None:
        approvals = list(
            await self.session.scalars(
                select(Approval).where(
                    Approval.subject_id == artifact_id,
                    Approval.gate_key == gate_key,
                )
            )
        )
        self.assertEqual(len(approvals), 2)
        self.assertTrue(
            all(item.status == ApprovalStatus.PENDING for item in approvals)
        )
        inputs = list(
            await self.session.scalars(
                select(ApprovalInput).where(
                    ApprovalInput.approval_id.in_(item.id for item in approvals)
                )
            )
        )
        self.assertEqual({item.artifact_id for item in inputs}, set(input_ids))

    def grant_roles(self, *roles: RoleKey) -> None:
        self.session.add_all(
            [
                AccessAssignment(
                    user_id=self.principal.user_id,
                    system_id=self.system.id,
                    role_key=role,
                    is_primary=True,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=self.principal.user_id,
                )
                for role in roles
            ]
        )
