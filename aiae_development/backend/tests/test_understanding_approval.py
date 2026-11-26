"""Review Understanding before generating the Context Package and preserve feedback."""

from sqlalchemy import select

from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from model.database.v1 import Message
from utils.v1.enum import MessageKind


class UnderstandingApprovalTests(RequirementsLifecycleCase):
    async def test_request_changes_revises_understanding_then_approval_generates_package(
        self,
    ):
        started = await self._stream({"action": "start_context"})
        batch = self._event_data(started, "clarification_completed")[
            "question_batch_id"
        ]
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        answered = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": batch,
                "answers": [
                    {"question_id": str(question.id), "custom_answer": "India"}
                ],
            }
        )
        self.assertNotIn("context_package_completed", answered.text)
        first = self._event_data(answered, "understanding_completed")[
            "understanding_artifact_id"
        ]
        changed = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": first,
                "decision": "request_changes",
                "comment": "Clarify the channel rule before packaging.",
            }
        )
        self.assertIn("understanding_revision_requested", changed.text)
        # No Context Package was consumed before the review; supply revised model outputs.
        self.provider.results.pop(0)
        revised = await self._stream({"action": "revise_understanding"})
        self.assertNotIn("workflow_failed", revised.text, revised.text)
        second = self._event_data(revised, "understanding_completed")[
            "understanding_artifact_id"
        ]
        self.assertNotEqual(first, second)
        stale = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": first,
                "decision": "approve",
            }
        )
        self.assertEqual(stale.status_code, 409)
        approved = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": second,
                "decision": "approve",
            }
        )
        self.assertIn("context_package_completed", approved.text, approved.text)
