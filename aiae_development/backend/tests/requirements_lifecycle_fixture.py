"""Reusable setup helpers for Requirements lifecycle integration tests."""

from collections.abc import Callable, Sequence
from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.runtime.contracts import AIResult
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
    async def approve_context(
        self,
        next_results: Callable[[UUID], Sequence[AIResult]] | None = None,
    ) -> UUID:
        started = await self._stream({"action": "start_context"})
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
        understanding_id = self._event_data(answered, "understanding_completed")[
            "understanding_artifact_id"
        ]
        answered = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": understanding_id,
                "decision": "approve",
            }
        )
        package_id = UUID(
            str(
                self._event_data(answered, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )
        self.provider = LifecycleProvider(
            list(
                next_results(package_id)
                if next_results is not None
                else [requirements_result(package_id)]
            )
        )
        approved = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(package_id),
                "decision": "approve",
            }
        )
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
