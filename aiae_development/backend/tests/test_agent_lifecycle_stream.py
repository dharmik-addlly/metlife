"""Single governed agent-stream API tests."""

from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import func, select

from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.build.handover_sources import (
    read_source_documents,
    source_document_refs,
)
from core.v1.services.conversation.message_service import MessageService
from model.api.v1.conversation import MessageCreateRequest
from model.database.v1 import Approval, Artifact, Conversation, Message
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
from utils.v1.errors import ProviderUnavailableError


class AgentLifecycleRegressionTests(AgentLifecycleCase):
    async def test_edit_answers_replaces_only_the_pending_context_review(self) -> None:
        clarification = self.provider.results[0].output
        first_question = clarification.questions[0]
        clarification.questions.append(
            first_question.model_copy(
                update={
                    "topic": "channel",
                    "question": "Which notification channel is in scope?",
                }
            )
        )
        started = await self._stream({"action": "start_context"})
        batch_id = UUID(
            str(
                self._event_data(started, "clarification_completed")[
                    "question_batch_id"
                ]
            )
        )
        questions = (
            await self.session.scalars(
                select(Message)
                .where(
                    Message.question_batch_id == batch_id,
                    Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
                .order_by(Message.sequence_no)
            )
        ).all()
        self.assertEqual(len(questions), 2)
        submit = {"action": "submit_answers", "question_batch_id": str(batch_id)}
        answered = await self._stream(
            {
                **submit,
                "answers": [
                    {
                        "question_id": str(questions[0].id),
                        "custom_answer": "India only.",
                    },
                    {"question_id": str(questions[1].id), "custom_answer": "Use SMS."},
                ],
            }
        )
        first_package_id = self._event_data(answered, "context_package_completed")[
            "context_package_artifact_id"
        ]
        edit = {
            **submit,
            "replaces_package_id": first_package_id,
            "answers": [
                {"question_id": str(questions[1].id), "custom_answer": "Use email."},
            ],
        }
        wrong_target = await self._stream({**edit, "replaces_package_id": str(uuid4())})
        self.assertEqual(wrong_target.status_code, 409)

        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_unavailable"),
        ):
            failed = await self._stream(edit)
        self.assertNotIn("context_package_completed", failed.text)
        self.assertEqual(parse_sse(failed.text)[-1][0], "workflow_failed")
        stale = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": first_package_id,
                "decision": "approve",
            }
        )
        self.assertEqual(stale.status_code, 409)

        revised = await self._stream({"action": "retry_current_step"})
        replacement_id = self._event_data(revised, "context_package_completed")[
            "context_package_artifact_id"
        ]
        self.assertNotEqual(replacement_id, first_package_id)
        answer_bodies = (
            await self.session.scalars(
                select(Message.body)
                .where(
                    Message.question_batch_id == batch_id,
                    Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                )
                .order_by(Message.sequence_no)
            )
        ).all()
        self.assertEqual(list(answer_bodies), ["India only.", "Use SMS.", "Use email."])
        package_prompt = "\n".join(
            message.text for message in self.provider.requests[-1].messages
        )
        self.assertIn("India only.", package_prompt)
        self.assertIn("Use email.", package_prompt)
        self.assertNotIn("Use SMS.", package_prompt)
        reviews = {
            str(item.subject_id): item
            for item in (
                await self.session.scalars(
                    select(Approval).where(Approval.system_id == self.system.id)
                )
            ).all()
        }
        self.assertEqual(len(reviews), 2)
        self.assertEqual(
            reviews[first_package_id].superseded_by_id, reviews[replacement_id].id
        )
        self.assertIsNone(reviews[replacement_id].superseded_by_id)
        self.assertEqual(reviews[replacement_id].status, "pending")

        self.provider = LifecycleProvider(
            [requirements_result(UUID(str(replacement_id)))]
        )
        approved = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": replacement_id,
                "decision": "approve",
            }
        )
        self.assertIn("requirements_completed", approved.text)
        late_edit = await self._stream({**edit, "replaces_package_id": replacement_id})
        self.assertEqual(late_edit.status_code, 409)

    async def test_start_context_with_no_questions_prepares_review(self) -> None:
        self.provider.results[0] = _agent_result(
            ClarificationBatchOutput(questions=[]), "c"
        )
        self.provider.results.insert(1, _agent_result(ClarificationBatchOutput(), "d"))

        response = await self._stream({"action": "start_context"})

        self.assertEqual(response.status_code, 200)
        names = [event for event, _ in parse_sse(response.text)]
        self.assertIn("clarification_completed", names)
        self.assertIn("context_package_completed", names)
        self.assertNotIn("understanding_completed", names)
        self.assertNotIn("waiting_for_answers", response.text)
        self.assertIn("waiting_for_approval", response.text)

    async def test_failed_context_start_rolls_back_stage_thread_and_audit(self):
        from core.v1.services.conversation import ConversationService
        from model.database.v1 import AuditEvent

        self.session.autoflush = False
        self.system.current_stage = LifecycleStage.INTAKE
        await self.session.commit()
        system_id = self.system.id
        correlation = uuid4()
        with (
            patch.object(
                ConversationService,
                "_response",
                side_effect=RuntimeError("interrupted"),
            ),
            self.assertRaisesRegex(RuntimeError, "interrupted"),
        ):
            await ConversationService.create_current(
                self.session,
                self.principal,
                system_id,
                stage_key=LifecycleStage.CONTEXT,
                view_key="context",
                start_context=True,
                correlation_id=correlation,
                commit=False,
            )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.INTAKE)
        self.assertIsNone(
            await self.session.scalar(
                select(Conversation.id).where(
                    Conversation.system_id == system_id,
                    Conversation.view_key == "context",
                )
            )
        )
        self.assertIsNone(
            await self.session.scalar(
                select(AuditEvent.id).where(AuditEvent.correlation_id == correlation)
            )
        )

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
        self.assertIn("context_package", progress_stages)
        self.assertNotIn("understanding", progress_stages)
        self.assertIn("waiting_for_approval", answered.text)
        self.assertNotIn("waiting_for_understanding_approval", answered.text)
        self.assertIn("coverage_review", answered.text)
        self.assertTrue(
            any(
                "Question: What is in scope?" in message.text
                and "India lead nurturing." in message.text
                for request in self.provider.requests
                for message in request.messages
            )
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

        feedback = await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            MessageCreateRequest(body="The approved channel for this version is SMS."),
            uuid4(),
        )
        self.assertEqual(feedback.body, "The approved channel for this version is SMS.")
        stale_input = await self._stream(
            {
                "action": "decide_context_package",
                "package_artifact_id": str(first_package_id),
                "decision": "approve",
            }
        )
        self.assertEqual(stale_input.status_code, 409)
        self.assertIn("evidence has changed", stale_input.text)
        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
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
        revised = await self._stream({"action": "revise_context_package"})
        self.assertEqual(revised.status_code, 200)
        self.assertNotIn("understanding_completed", revised.text)
        self.assertTrue(
            any(
                "The approved channel for this version is SMS." in message.text
                for request in self.provider.requests
                for message in request.messages
            )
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
        approvals = (
            await self.session.scalars(
                select(Approval).where(Approval.system_id == self.system.id)
            )
        ).all()
        self.assertEqual(
            {row.subject_id for row in approvals},
            {first_package_id, revised_package_id},
        )
        self.assertEqual(len(approvals), 2)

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
        refs = await source_document_refs(
            self.session,
            self.principal,
            self.system.id,
            SimpleNamespace(
                inputs=[
                    SimpleNamespace(
                        kind="context_package", artifact_id=revised_package_id
                    )
                ]
            ),
            self.storage,
        )
        self.assertEqual(refs, [])
        self.assertEqual(await read_source_documents(self.storage, refs), [])
