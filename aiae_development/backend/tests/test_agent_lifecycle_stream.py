"""Single governed agent-stream API tests."""

from uuid import UUID, uuid4

from sqlalchemy import func, select

from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.conversation.message_service import MessageService
from model.api.v1.conversation import MessageCreateRequest
from model.database.v1 import Artifact, Conversation, Message
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
)
from utils.v1.enum import (
    LifecycleStage,
    MessageKind,
)


class AgentLifecycleRegressionTests(AgentLifecycleCase):
    async def test_start_context_with_no_questions_prepares_review(self) -> None:
        self.provider.results[0] = _agent_result(
            ClarificationBatchOutput(questions=[]), "c"
        )

        response = await self._stream({"action": "start_context"})

        self.assertEqual(response.status_code, 200)
        names = [event for event, _ in parse_sse(response.text)]
        self.assertIn("clarification_completed", names)
        self.assertIn("understanding_completed", names)
        self.assertNotIn("waiting_for_answers", response.text)
        self.assertIn("waiting_for_understanding_approval", response.text)

    async def test_start_context_advances_intake_and_creates_conversation(
        self,
    ) -> None:
        self.system.current_stage = LifecycleStage.INTAKE
        await self.session.commit()

        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_context"},
        )

        self.assertEqual(response.status_code, 200)
        progress = [
            data
            for name, data in parse_sse(response.text)
            if name == "workflow_progress"
        ]
        self.assertEqual(
            [item["message"] for item in progress],
            [
                "Preparing your documents",
                "Organizing the information",
                "Finding questions that need your input",
                "Checking the questions for accuracy",
                "Saving the questions",
                "Your questions are ready",
            ],
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)
        conversation_id = UUID(
            str(
                self._event_data(response, "clarification_completed")["conversation_id"]
            )
        )
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(conversation.stage_key, LifecycleStage.CONTEXT)

    async def test_complete_context_lifecycle_preserves_exact_approval_target(
        self,
    ) -> None:
        started = await self._stream({"action": "start_context"})
        self.assertEqual(started.status_code, 200)
        question_batch_id = UUID(
            str(
                self._event_data(started, "clarification_completed")[
                    "question_batch_id"
                ]
            )
        )
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.question_batch_id == question_batch_id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        assert question is not None

        answered = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": str(question_batch_id),
                "answers": [
                    {
                        "question_id": str(question.id),
                        "custom_answer": "India lead nurturing.",
                    }
                ],
            }
        )
        self.assertEqual(answered.status_code, 200)
        progress_stages = [
            data["stage"]
            for name, data in parse_sse(answered.text)
            if name == "workflow_progress"
        ]
        self.assertIn("understanding", progress_stages)
        understanding_response = answered
        understanding_id = self._event_data(answered, "understanding_completed")[
            "understanding_artifact_id"
        ]
        self.assertIn("waiting_for_understanding_approval", answered.text)
        answered = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": understanding_id,
                "decision": "approve",
            }
        )
        self.assertIn("context_package_completed", answered.text)
        self.assertIn(
            "Building a clear understanding of your request",
            [
                data["message"]
                for name, data in parse_sse(understanding_response.text)
                if name == "workflow_progress"
            ],
        )
        first_package_id = UUID(
            str(
                self._event_data(answered, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )

        wrong_target = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            }
        )
        self.assertEqual(wrong_target.status_code, 409)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)

        changes = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(first_package_id),
                "decision": "request_changes",
                "comment": "Use the confirmed India channel rule.",
            }
        )
        self.assertEqual(changes.status_code, 200)
        self.assertEqual(parse_sse(changes.text)[-1][0], "revision_discussion")
        feedback = await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            MessageCreateRequest(body="The approved channel for this version is SMS."),
            uuid4(),
        )
        self.assertEqual(feedback.body, "The approved channel for this version is SMS.")

        revised = await self._stream({"action": "revise_context_package"})
        self.assertEqual(revised.status_code, 200)
        revised_understanding_id = self._event_data(revised, "understanding_completed")[
            "understanding_artifact_id"
        ]
        revised = await self._stream(
            {
                "action": "decide_understanding",
                "artifact_id": revised_understanding_id,
                "decision": "approve",
            }
        )
        revised_package_id = UUID(
            str(
                self._event_data(revised, "context_package_completed")[
                    "context_package_artifact_id"
                ]
            )
        )
        self.assertNotEqual(revised_package_id, first_package_id)
        package_count = await self.session.scalar(
            select(func.count(Artifact.id)).where(
                Artifact.system_id == self.system.id,
                Artifact.kind == "context_package",
            )
        )
        self.assertEqual(package_count, 2)

        stale_approval = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(first_package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(stale_approval.status_code, 409)
        self.provider = LifecycleProvider([requirements_result(revised_package_id)])
        approved = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(revised_package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(approved.status_code, 200)
        self.assertIsNotNone(self._event_data(approved, "requirements_completed"))
        self.assertEqual(
            parse_sse(approved.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.REQUIREMENTS)
        self.assertEqual(len(self.provider.requests), 1)
