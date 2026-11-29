import unittest
from datetime import UTC, datetime
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.graph.resume import prepare_requirements_decision_resume
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    create_context_state,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_chat_service import ContextChatService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.requirements.generation_service import (
    RequirementsGenerationService,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationAnswerBatchResponse,
    ClarificationAnswersRequest,
    ClarificationBatchResponse,
    ContextDecisionResponse,
    ContextPackageDecisionRequest,
    ContextPackageResponse,
    GeneratedDocumentResponse,
)
from model.api.v1.conversation import MessageResponse
from model.api.v1.delivery_stage import DecideUnderstandingAction
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
    RequirementsDecisionResponse,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ConflictError


class FailingCheckpointSaver:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def setup(self) -> None:
        self.events.append("setup")
        raise RuntimeError("checkpoint setup failed")


class FakeCheckpointContext:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.saver = FailingCheckpointSaver(events)

    async def __aenter__(self) -> FailingCheckpointSaver:
        self.events.append("enter")
        return self.saver

    async def __aexit__(
        self,
        _exception_type: type[BaseException] | None,
        _exception: BaseException | None,
        _traceback: object | None,
    ) -> None:
        self.events.append("exit")


class AgentGraphTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.workspace_id = uuid4()
        self.system_id = uuid4()
        self.version_id = uuid4()
        self.conversation_id = uuid4()
        self.actor_id = uuid4()
        self.correlation_id = uuid4()
        self.artifact_ids = [uuid4()]
        self.session = cast(AsyncSession, object())
        self.provider = cast(AIProvider, object())
        self.storage = cast(ArtifactStorage, object())
        self.checkpointer = InMemorySaver()
        self.manager = AgentGraphManager(checkpointer=self.checkpointer)
        await self.manager.connect()

    async def asyncTearDown(self) -> None:
        await self.manager.disconnect()

    async def test_lifecycle_pauses_for_answers_then_for_data_owner(self) -> None:
        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(), questions=[]
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            started = await self.manager.invoke(
                self._state("lifecycle"), self._runtime()
            )

        self.assertEqual(started.state["phase"], "waiting_for_answers")
        self.assertEqual(started.interrupts[0]["kind"], "clarification_answers")

        answers = ClarificationAnswerBatchResponse(
            question_batch_id=clarification.question_batch_id,
            answers=[],
        )
        understanding = self._understanding()
        package = self._package()
        runtime = self._runtime()
        with (
            patch.object(
                ClarificationService,
                "save_answers",
                AsyncMock(return_value=answers),
            ),
            patch.object(
                UnderstandingService,
                "generate",
                AsyncMock(return_value=understanding),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=package),
            ),
        ):
            reviewed = await self.resume_and_approve_understanding(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=clarification.question_batch_id,
                    answers=[],
                ),
                runtime,
            )

        self.assertEqual(reviewed.state["phase"], "waiting_for_approval")
        self.assertEqual(reviewed.interrupts[0]["kind"], "data_owner_decision")
        self.assertIs(
            runtime.results.require("answers", type(answers)),
            answers,
        )
        self.assertIs(
            runtime.results.require("understanding", type(understanding)),
            understanding,
        )
        self.assertIs(
            runtime.results.require("context_package", type(package)),
            package,
        )

    async def test_approval_by_same_actor_continues_to_requirements(self) -> None:
        package = await self._advance_to_decision()
        decision = ContextDecisionResponse(
            approval_id=package.approval_id,
            status=ApprovalStatus.APPROVED,
            current_stage=LifecycleStage.REQUIREMENTS,
            conversation_status=ConversationStatus.OPEN,
        )
        requirements = RequirementsArtifactResponse(
            message=self._message(MessageKind.AGENT_RESPONSE),
            artifact_id=uuid4(),
            approval_ids=[uuid4()],
        )
        resume_state = self._state("lifecycle")
        runtime = self._runtime()
        decide = AsyncMock(return_value=decision)

        with (
            patch.object(ContextApprovalService, "decide", decide),
            patch.object(
                RequirementsGenerationService,
                "generate_requirements",
                AsyncMock(return_value=requirements),
            ),
        ):
            completed = await self.manager.resume_decision(
                resume_state,
                ContextPackageDecisionRequest(
                    package_artifact_id=package.artifact_id,
                    decision=ContextDecision.APPROVE,
                ),
                runtime,
            )

        self.assertEqual(completed.state["phase"], "waiting_for_requirements_approval")
        self.assertEqual(completed.interrupts[0]["kind"], "requirements_decision")
        self.assertEqual(decide.await_args.args[1].user_id, self.actor_id)
        self.assertIs(runtime.results.require("decision", type(decision)), decision)

    async def test_request_changes_waits_for_explicit_revision_action(self) -> None:
        package = await self._advance_to_decision()
        decision = ContextDecisionResponse(
            approval_id=package.approval_id,
            status=ApprovalStatus.CHANGES_REQUESTED,
            current_stage=LifecycleStage.CONTEXT,
            conversation_status=ConversationStatus.OPEN,
        )
        understanding_generate = AsyncMock()
        package_generate = AsyncMock()

        with (
            patch.object(
                ContextApprovalService,
                "decide",
                AsyncMock(return_value=decision),
            ),
            patch.object(UnderstandingService, "generate", understanding_generate),
            patch.object(ContextPackageService, "generate", package_generate),
        ):
            changed = await self.manager.resume_decision(
                self._state("lifecycle"),
                ContextPackageDecisionRequest(
                    package_artifact_id=package.artifact_id,
                    decision=ContextDecision.REQUEST_CHANGES,
                    comment="Confirm the India consent owner.",
                ),
                self._runtime(),
            )

        self.assertEqual(changed.state["phase"], "revision_discussion")
        self.assertEqual(changed.interrupts, ())
        understanding_generate.assert_not_awaited()
        package_generate.assert_not_awaited()

    async def test_revision_generates_new_artifacts_and_returns_to_approval(
        self,
    ) -> None:
        package = await self._advance_to_decision()
        with patch.object(
            ContextApprovalService,
            "decide",
            AsyncMock(
                return_value=ContextDecisionResponse(
                    approval_id=package.approval_id,
                    status=ApprovalStatus.CHANGES_REQUESTED,
                    current_stage=LifecycleStage.CONTEXT,
                    conversation_status=ConversationStatus.OPEN,
                )
            ),
        ):
            await self.manager.resume_decision(
                self._state("lifecycle"),
                ContextPackageDecisionRequest(
                    package_artifact_id=package.artifact_id,
                    decision=ContextDecision.REQUEST_CHANGES,
                    comment="Update the source mapping.",
                ),
                self._runtime(),
            )

        new_understanding = self._understanding()
        new_package = self._package()
        runtime = self._runtime()
        with (
            patch.object(
                UnderstandingService,
                "generate",
                AsyncMock(return_value=new_understanding),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=new_package),
            ),
        ):
            revised = await self.manager.invoke(self._state("revision"), runtime)
            revised = await self.approve_understanding(revised, runtime)

        self.assertEqual(revised.state["phase"], "waiting_for_approval")
        self.assertEqual(
            revised.state["context_package_artifact_id"],
            str(new_package.artifact_id),
        )
        self.assertNotEqual(new_package.artifact_id, package.artifact_id)
        self.assertEqual(revised.interrupts[0]["kind"], "data_owner_decision")

    async def test_chat_uses_an_isolated_thread_and_cannot_resume_answers(
        self,
    ) -> None:
        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(), questions=[]
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            await self.manager.invoke(self._state("lifecycle"), self._runtime())

        chat_message = self._message(MessageKind.AGENT_RESPONSE)
        with patch.object(
            ContextChatService,
            "respond",
            AsyncMock(return_value=chat_message),
        ):
            chat = await self.manager.invoke(self._state("chat"), self._runtime())

        self.assertEqual(chat.state["phase"], "chat_completed")

        with (
            patch.object(
                ClarificationService,
                "save_answers",
                AsyncMock(
                    return_value=ClarificationAnswerBatchResponse(
                        question_batch_id=clarification.question_batch_id,
                        answers=[],
                    )
                ),
            ),
            patch.object(
                UnderstandingService,
                "generate",
                AsyncMock(return_value=self._understanding()),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=self._package()),
            ),
        ):
            lifecycle = await self.resume_and_approve_understanding(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=clarification.question_batch_id,
                    answers=[],
                ),
                self._runtime(),
            )

        self.assertEqual(lifecycle.state["phase"], "waiting_for_approval")

    async def test_duplicate_or_cross_scope_resume_is_rejected_before_service(
        self,
    ) -> None:
        package = await self._advance_to_decision()
        save_answers = AsyncMock()

        with (
            patch.object(ClarificationService, "save_answers", save_answers),
            self.assertRaisesRegex(ConflictError, "waiting for answers"),
        ):
            await self.resume_and_approve_understanding(
                self._state("lifecycle"),
                ClarificationAnswersRequest(question_batch_id=uuid4(), answers=[]),
                self._runtime(),
            )
        save_answers.assert_not_awaited()

        mismatched = self._state("lifecycle")
        mismatched["system_id"] = str(uuid4())
        decide = AsyncMock()
        with (
            patch.object(ContextApprovalService, "decide", decide),
            self.assertRaisesRegex(ConflictError, "checkpoint scope"),
        ):
            await self.manager.resume_decision(
                mismatched,
                ContextPackageDecisionRequest(
                    package_artifact_id=package.artifact_id,
                    decision=ContextDecision.APPROVE,
                ),
                self._runtime(),
            )
        decide.assert_not_awaited()

        different_actor_id = uuid4()
        decide = AsyncMock()
        with (
            patch.object(ContextApprovalService, "decide", decide),
            self.assertRaisesRegex(ConflictError, "checkpoint scope"),
        ):
            await self.manager.resume_decision(
                self._state("lifecycle", actor_id=different_actor_id),
                ContextPackageDecisionRequest(
                    package_artifact_id=package.artifact_id,
                    decision=ContextDecision.APPROVE,
                ),
                self._runtime(actor_id=different_actor_id),
            )
        decide.assert_not_awaited()

    async def test_prepare_answers_rejects_stale_batch_before_streaming(
        self,
    ) -> None:
        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(),
            questions=[],
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            updates = await self.manager.prepare_stream(
                self._state("lifecycle"),
                self._runtime(),
            )
            _ = [update async for update in updates]

        with self.assertRaisesRegex(ConflictError, "current question batch"):
            await self.manager.prepare_answers_stream(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=uuid4(),
                    answers=[],
                ),
                self._runtime(),
            )

    async def test_retry_resumes_only_a_failed_pending_agent_task(self) -> None:
        failed_state = self._state("lifecycle")
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(side_effect=RuntimeError("temporary provider failure")),
        ):
            updates = await self.manager.prepare_stream(
                failed_state,
                self._runtime(),
            )
            with self.assertRaisesRegex(RuntimeError, "temporary provider failure"):
                _ = [update async for update in updates]

        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(),
            questions=[],
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            retry_updates = await self.manager.prepare_retry_stream(
                failed_state,
                self._runtime(),
            )
            retried = [update async for update in retry_updates]

        self.assertEqual(
            retried[-1]["__interrupt__"][0].value["kind"],
            "clarification_answers",
        )
        with self.assertRaisesRegex(ConflictError, "no failed agent step"):
            await self.manager.prepare_retry_stream(
                failed_state,
                self._runtime(),
            )

    async def test_direct_recovery_operations_stop_after_requested_agent(self) -> None:
        understanding = self._understanding()
        package = self._package()
        with patch.object(
            UnderstandingService,
            "generate",
            AsyncMock(return_value=understanding),
        ):
            result = await self.manager.invoke(
                self._state("understanding"), self._runtime()
            )
        self.assertEqual(result.state["phase"], "waiting_for_understanding_approval")
        self.assertEqual(result.interrupts[0]["kind"], "understanding_decision")

        with patch.object(
            ContextPackageService,
            "generate",
            AsyncMock(return_value=package),
        ):
            result = await self.manager.invoke(
                self._state("context_package"), self._runtime()
            )
        self.assertEqual(result.state["phase"], "waiting_for_approval")
        self.assertEqual(result.interrupts, ())

    async def test_manager_connect_and_disconnect_are_idempotent(self) -> None:
        await self.manager.connect()
        self.assertTrue(self.manager.is_connected)
        await self.manager.disconnect()
        await self.manager.disconnect()
        self.assertFalse(self.manager.is_connected)

    async def test_fresh_manager_resumes_the_existing_checkpoint(self) -> None:
        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(), questions=[]
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            await self.manager.invoke(self._state("lifecycle"), self._runtime())

        await self.manager.disconnect()
        self.manager = AgentGraphManager(checkpointer=self.checkpointer)
        await self.manager.connect()
        with (
            patch.object(
                ClarificationService,
                "save_answers",
                AsyncMock(
                    return_value=ClarificationAnswerBatchResponse(
                        question_batch_id=clarification.question_batch_id,
                        answers=[],
                    )
                ),
            ),
            patch.object(
                UnderstandingService,
                "generate",
                AsyncMock(return_value=self._understanding()),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=self._package()),
            ),
        ):
            resumed = await self.resume_and_approve_understanding(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=clarification.question_batch_id,
                    answers=[],
                ),
                self._runtime(),
            )

        self.assertEqual(resumed.state["phase"], "waiting_for_approval")

    async def test_failed_postgres_setup_closes_checkpoint_context(self) -> None:
        events: list[str] = []
        checkpoint_context = FakeCheckpointContext(events)
        manager = AgentGraphManager()

        with (
            patch(
                "core.v1.services.agents.graph.manager.AsyncPostgresSaver.from_conn_string",
                return_value=checkpoint_context,
            ),
            self.assertRaisesRegex(RuntimeError, "checkpoint setup failed"),
        ):
            await manager.connect()

        self.assertEqual(events, ["enter", "setup", "exit"])
        self.assertFalse(manager.is_connected)

    async def approve_understanding(self, result, runtime):
        self.assertEqual(result.state["phase"], "waiting_for_understanding_approval")
        response = RequirementsDecisionResponse(
            approval_id=uuid4(),
            status=ApprovalStatus.APPROVED,
            remaining_roles=[],
            current_stage=LifecycleStage.CONTEXT,
            conversation_status=ConversationStatus.OPEN,
        )
        request = DecideUnderstandingAction(
            action="decide_understanding",
            conversation_id=self.conversation_id,
            artifact_id=UUID(result.state["understanding_artifact_id"]),
            decision="approve",
        )
        with patch(
            "core.v1.services.context.understanding_approval.decide_understanding",
            AsyncMock(return_value=response),
        ):
            config, command = await prepare_requirements_decision_resume(
                self.manager._graph, self._state("lifecycle"), request, runtime
            )
            output = await self.manager._graph.ainvoke(
                command, config=config, context=runtime
            )
        return self.manager._run_result(output, runtime.results)

    async def resume_and_approve_understanding(self, state, request, runtime):
        result = await self.manager.resume_answers(state, request, runtime)
        return await self.approve_understanding(result, runtime)

    async def _advance_to_decision(self) -> ContextPackageResponse:
        clarification = ClarificationBatchResponse(
            question_batch_id=uuid4(), questions=[]
        )
        with patch.object(
            ClarificationService,
            "generate",
            AsyncMock(return_value=clarification),
        ):
            await self.manager.invoke(self._state("lifecycle"), self._runtime())

        package = self._package()
        with (
            patch.object(
                ClarificationService,
                "save_answers",
                AsyncMock(
                    return_value=ClarificationAnswerBatchResponse(
                        question_batch_id=clarification.question_batch_id,
                        answers=[],
                    )
                ),
            ),
            patch.object(
                UnderstandingService,
                "generate",
                AsyncMock(return_value=self._understanding()),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=package),
            ),
        ):
            await self.resume_and_approve_understanding(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=clarification.question_batch_id,
                    answers=[],
                ),
                self._runtime(),
            )
        return package

    def _state(
        self,
        operation: AgentOperation,
        *,
        actor_id: UUID | None = None,
    ) -> ContextAgentState:
        return create_context_state(
            operation=operation,
            workspace_id=self.workspace_id,
            system_id=self.system_id,
            system_version_id=self.version_id,
            conversation_id=self.conversation_id,
            actor_id=actor_id or self.actor_id,
            correlation_id=self.correlation_id,
            artifact_ids=self.artifact_ids,
            request_message_id=(uuid4() if operation == "chat" else None),
        )

    def _runtime(self, *, actor_id: UUID | None = None) -> AgentRuntimeContext:
        principal = CurrentPrincipal(
            user_id=actor_id or self.actor_id,
            tenant_id="tenant",
            object_id="object",
            email="owner@example.com",
            workspace_id=self.workspace_id,
            workspace_role=RoleKey.DATA_OWNER,
            is_workspace_admin=False,
        )
        return AgentRuntimeContext(
            session=self.session,
            principal=principal,
            provider=self.provider,
            storage=self.storage,
            correlation_id=self.correlation_id,
            results=AgentResultSink(),
        )

    def _understanding(self) -> GeneratedDocumentResponse:
        return GeneratedDocumentResponse(
            message=self._message(MessageKind.UNDERSTANDING),
            artifact_id=uuid4(),
        )

    def _package(self) -> ContextPackageResponse:
        return ContextPackageResponse(
            message=self._message(MessageKind.AGENT_RESPONSE),
            artifact_id=uuid4(),
            approval_id=uuid4(),
        )

    def _message(self, kind: MessageKind) -> MessageResponse:
        return MessageResponse(
            id=uuid4(),
            conversation_id=self.conversation_id,
            sender_id=None,
            reply_to_message_id=None,
            generated_by_execution_id=uuid4(),
            sender_type=MessageSenderType.AGENT,
            sequence_no=1,
            body="Governed generated content.",
            message_kind=kind,
            question_batch_id=None,
            question_topic=None,
            question_reason=None,
            question_answer_mode=None,
            question_source_references_text=None,
            suggested_answers_text=None,
            is_required=None,
            artifact_ids=[],
            created_at=datetime.now(UTC),
        )


if __name__ == "__main__":
    unittest.main()
