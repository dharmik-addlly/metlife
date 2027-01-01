import asyncio
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.graph.streaming import AgentGraphStreaming
from core.v1.services.agents.graph.validation import graph_config
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.controller import MemoryStore
from core.v1.services.agents.runtime.preparation import private_drafts
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    create_context_state,
)
from core.v1.services.agents.runtime.transitions import Admission, Transition
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_chat_service import ContextChatService
from core.v1.services.context.context_package_service import ContextPackageService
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
)
from model.api.v1.context_source import ClarificationQuestionResponse
from model.api.v1.conversation import MessageResponse
from model.api.v1.data_design import DecideDataDesignAction
from model.api.v1.delivery_stage import DecideArchitectureAction
from model.api.v1.requirements import (
    RequirementsArtifactResponse,
)
from model.database.v1 import AccessAssignment, Approval
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, ConflictError, ProviderUnavailableError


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
    async def test_closing_updates_drains_graph_before_caller_releases_session(self):
        started, closed = asyncio.Event(), asyncio.Event()

        async def graph_stream(*args, **kwargs):
            async def database_work():
                started.set()
                await asyncio.Future()

            task = asyncio.create_task(database_work())
            try:
                await started.wait()
                yield "custom", {"stage": "prototype"}
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                closed.set()

        updates = AgentGraphStreaming._updates(
            SimpleNamespace(astream=graph_stream),
            None,
            {},
            SimpleNamespace(correlation_id=self.correlation_id),
        )
        await anext(updates)
        await updates.aclose()
        self.assertTrue(closed.is_set())

    async def asyncSetUp(self) -> None:
        self.workspace_id = uuid4()
        self.system_id = uuid4()
        self.version_id = uuid4()
        self.conversation_id = uuid4()
        self.actor_id = uuid4()
        self.correlation_id = uuid4()
        self.artifact_ids = [uuid4()]
        self.session = cast(AsyncSession, AsyncMock(spec=AsyncSession))
        self.session.scalar.return_value = None
        self.provider = cast(AIProvider, object())
        self.storage = cast(ArtifactStorage, object())
        self.checkpointer = InMemorySaver()
        self.manager = AgentGraphManager(checkpointer=self.checkpointer)
        await self.manager.connect()

    async def asyncTearDown(self) -> None:
        await self.manager.disconnect()

    async def test_lifecycle_pauses_for_answers_then_for_data_owner(self) -> None:
        clarification = self._clarification()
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
        package = self._package()
        runtime = self._runtime()
        with (
            patch.object(
                ClarificationService,
                "save_answers",
                AsyncMock(return_value=answers),
            ),
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=package),
            ),
        ):
            reviewed = await self.manager.resume_answers(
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
            patch.object(ContextApprovalService, "require_fresh_evidence", AsyncMock()),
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
        package_generate = AsyncMock()
        drafts = Mock()

        with (
            private_drafts.set(drafts),
            patch.object(
                ContextApprovalService,
                "decide",
                AsyncMock(return_value=decision),
            ),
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
        package_generate.assert_not_awaited()
        drafts.finish.assert_called_once_with(
            (self.system_id, self.version_id, self.conversation_id), package.artifact_id
        )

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

        new_package = self._package()
        runtime = self._runtime()
        with (
            patch.object(
                ContextPackageService,
                "generate",
                AsyncMock(return_value=new_package),
            ),
        ):
            revised = await self.manager.invoke(self._state("revision"), runtime)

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
        clarification = self._clarification()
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
                ContextPackageService,
                "generate",
                AsyncMock(return_value=self._package()),
            ),
        ):
            lifecycle = await self.manager.resume_answers(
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
            await self.manager.resume_answers(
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
            self.assertRaisesRegex(AuthorizationError, "assigned to other reviewers"),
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
        clarification = self._clarification()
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

    async def test_data_revision_resumes_only_its_failed_automatic_edit(self):
        graph = self.manager._require_graph()
        owner, checkpoint = str(uuid4()), str(uuid4())
        for step in ("mapping", "flow", "model"):
            state = self._state(f"data_{step}_revision")
            node = f"data_{step}_agent"
            head = SimpleNamespace(
                values={
                    **state,
                    "operation": "requirements",
                    "phase": "data_design_revising",
                    "data_design_step": step,
                },
                tasks=(
                    SimpleNamespace(
                        name=node, error="QualityReviewError", id=checkpoint
                    ),
                ),
                metadata={"aiae_workflow_correlation_id": owner},
                config={"configurable": {"checkpoint_id": checkpoint}},
                interrupts=(),
            )
            with (
                patch.object(graph, "aget_state", AsyncMock(return_value=head)),
                patch.object(self.manager, "_updates") as updates,
            ):
                await self.manager.prepare_stream(state, self._runtime())
                self.assertIsNone(updates.call_args.args[1])
                self.assertEqual(
                    updates.call_args.args[3].data_review_origin, (node, UUID(owner))
                )
                self.assertEqual(
                    updates.call_args.kwargs["retry_target"],
                    (checkpoint, (owner, node, checkpoint)),
                )
                updates.reset_mock()
                for invalid in (
                    {"interrupts": ({"gate": 1},)},
                    {"tasks": ()},
                    {
                        "tasks": (
                            SimpleNamespace(
                                name="architecture_agent",
                                error="Failure",
                                id=checkpoint,
                            ),
                        )
                    },
                    {"values": {**head.values, "data_design_step": "sources"}},
                ):
                    with (
                        patch.multiple(head, **invalid),
                        self.assertRaises(ConflictError),
                    ):
                        await self.manager.prepare_stream(state, self._runtime())
                updates.assert_not_called()

    async def test_reclaimed_change_cannot_take_over_another_retry(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("lifecycle")
        runtime = replace(self._runtime(), agent_run_id=uuid4())
        request = DecideDataDesignAction(
            action="decide_data_design",
            conversation_id=self.conversation_id,
            artifact_id=uuid4(),
            step="flow",
            decision="request_changes",
            comment="Correct the audit write.",
            revise_after_request=True,
        )
        await store.save(
            Transition(
                thread=graph_config(state)["configurable"]["thread_id"],
                command=str(uuid4()),
                kind="started",
                node="data_flow_agent",
                admission=Admission(
                    id=str(uuid4()),
                    command=str(runtime.correlation_id),
                    error="CancelledError",
                ),
                values={
                    **state,
                    "data_design_artifact_id": str(request.artifact_id),
                    "phase": "data_design_revising",
                    "data_design_step": "flow",
                    "approval_id": str(uuid4()),
                },
            ),
            None,
        )
        with self.assertRaisesRegex(ConflictError, "superseded"):
            await manager.prepare_data_design_decision_stream(
                state, request, runtime, reclaim_revision=True
            )

    async def test_reclaim_data_design_approval_resumes_next_step_only_for_owner(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("lifecycle")
        session = AsyncMock()
        approval_id = uuid4()
        session.scalar.return_value = approval_id
        runtime = replace(self._runtime(), agent_run_id=uuid4(), session=session)
        request = DecideDataDesignAction(
            action="decide_data_design",
            conversation_id=self.conversation_id,
            artifact_id=uuid4(),
            step="flow",
            decision="approve",
            revise_after_request=False,
        )
        await store.save(
            Transition(
                thread=graph_config(state)["configurable"]["thread_id"],
                command=str(runtime.correlation_id),
                kind="started",
                node="data_model_agent",
                values={
                    **state,
                    "data_design_artifact_id": str(request.artifact_id),
                    "phase": "data_model_started",
                    "data_design_step": "model",
                    "approval_id": str(approval_id),
                },
            ),
            None,
        )
        with patch.object(manager, "_updates", return_value="resumed") as updates:
            result = await manager.prepare_data_design_decision_stream(
                state, request, runtime, reclaim_revision=True
            )
        self.assertEqual(result, "resumed")
        updates.assert_called_once()
        # Different command owner cannot reclaim this approved handoff.
        other = replace(runtime, correlation_id=uuid4())
        with self.assertRaisesRegex(ConflictError, "superseded"):
            await manager.prepare_data_design_decision_stream(
                state, request, other, reclaim_revision=True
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

        clarification = self._clarification()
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
        with patch.object(self.manager._require_graph(), "astream") as stream:
            updates = await self.manager.prepare_retry_stream(
                failed_state,
                self._runtime(),
            )
            replayed = [update async for update in updates]
        self.assertEqual(replayed[-1]["__interrupt__"], retried[-1]["__interrupt__"])
        stream.assert_not_called()

    async def test_reclaim_resumes_unfinished_generation_then_replays_saved_gate(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("lifecycle")
        runtime = replace(self._runtime(), agent_run_id=uuid4())
        question = self._clarification().model_copy(update={"questions": []})
        with (
            patch.object(
                ClarificationService, "generate", return_value=question
            ) as ask,
            patch.object(
                ContextPackageService, "generate", return_value=self._package()
            ) as draft,
        ):
            started = await manager.prepare_stream(state, runtime)
            self.assertIn("clarification_agent", await anext(started))
            await started.aclose()
            resumed = await manager.prepare_generation_reclaim(state, runtime)
            self.assertIn("context_package_agent", await anext(resumed))
            await resumed.aclose()
            next_gate = await manager.prepare_generation_reclaim(state, runtime)
            waiting = [event async for event in next_gate]
            self.assertEqual(
                waiting[0]["__interrupt__"][0]["kind"], "data_owner_decision"
            )
            replay = await manager.prepare_generation_reclaim(state, runtime)
            self.assertEqual([event async for event in replay], waiting)
            ask.assert_awaited_once()
            draft.assert_awaited_once()

    async def test_reclaim_after_answers_does_not_resubmit_the_same_batch(self):
        manager = AgentGraphManager(native_store=MemoryStore())
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("lifecycle")
        question = self._clarification()
        with patch.object(ClarificationService, "generate", return_value=question):
            await manager.invoke(state, self._runtime())
        runtime = replace(self._runtime(), agent_run_id=uuid4(), correlation_id=uuid4())
        request = ClarificationAnswersRequest(
            question_batch_id=question.question_batch_id, answers=[]
        )
        with (
            patch.object(ClarificationService, "save_answers") as save,
            patch.object(ClarificationService, "needs_follow_up", return_value=False),
            patch.object(
                ContextPackageService, "generate", return_value=self._package()
            ) as draft,
        ):
            self.assertIsNone(
                await manager.prepare_generation_reclaim(state, runtime, request)
            )
            started = await manager.prepare_answers_stream(state, request, runtime)
            self.assertIn("answer_gate", await anext(started))
            await started.aclose()
            with self.assertRaises(ConflictError):
                await manager.prepare_generation_reclaim(
                    state,
                    runtime,
                    request.model_copy(update={"question_batch_id": uuid4()}),
                )
            resumed = await manager.prepare_generation_reclaim(state, runtime, request)
            self.assertIn(
                "context_package_agent", [event async for event in resumed][0]
            )
            save.assert_awaited_once()
            draft.assert_awaited_once()

    async def test_reclaim_focused_answers_preserves_original_replacement(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("lifecycle")
        runtime = replace(self._runtime(), agent_run_id=uuid4())
        previous, batch = uuid4(), uuid4()
        await store.save(
            Transition(
                thread=graph_config(state)["configurable"]["thread_id"],
                command=str(runtime.correlation_id),
                kind="advanced",
                node="context_package_agent",
                values={
                    **state,
                    "phase": "context_draft_started",
                    "question_batch_id": str(batch),
                    "context_package_artifact_id": str(previous),
                    "replaces_context_package_id": str(previous),
                    "permission_scope_follow_up": True,
                },
            ),
            None,
        )
        request = ClarificationAnswersRequest(question_batch_id=batch, answers=[])
        for mismatch in (
            {"question_batch_id": uuid4()},
            {"replaces_package_id": uuid4()},
        ):
            with self.subTest(mismatch=mismatch), self.assertRaises(ConflictError):
                await manager.prepare_generation_reclaim(
                    state, runtime, request.model_copy(update=mismatch)
                )
        with patch.object(
            ContextPackageService, "generate", return_value=self._package()
        ) as draft:
            resumed = await manager.prepare_generation_reclaim(state, runtime, request)
            update = (await anext(resumed))["context_package_agent"]
            await resumed.aclose()
        self.assertEqual(draft.await_args.kwargs["replaces_package_id"], previous)
        self.assertEqual(draft.await_args.kwargs["permission_scope"], "defer")
        self.assertFalse(update["permission_scope_follow_up"])
        self.assertIsNone(update["replaces_context_package_id"])

    async def test_generation_reclaim_fences_scope_and_concurrent_updates(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("planning_revision")
        runtime = replace(self._runtime(), agent_run_id=uuid4())
        head = Transition(
            thread=graph_config(state)["configurable"]["thread_id"],
            command=str(runtime.correlation_id),
            kind="cancelled",
            node="planning_agent",
            error="CancelledError",
            values=state,
        )
        await store.save(head, None)
        for field, value in (
            ("actor_id", str(uuid4())),
            ("system_version_id", str(uuid4())),
            ("artifact_ids", [str(uuid4())]),
            ("operation", "lifecycle"),
        ):
            with self.subTest(field=field), self.assertRaises(ConflictError):
                await manager.prepare_generation_reclaim(
                    {**state, field: value}, runtime
                )
        resumed = await manager.prepare_generation_reclaim(state, runtime)
        await store.save(
            head.model_copy(update={"id": str(uuid4()), "command": str(uuid4())}),
            head.id,
        )
        with self.assertRaisesRegex(ConflictError, "advanced"):
            await anext(resumed)
        with self.assertRaisesRegex(ConflictError, "superseded"):
            await manager.prepare_generation_reclaim(self._state("planning"), runtime)

    async def test_reclaim_never_runs_external_delivery_or_skips_a_failed_verdict(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("prototype")
        runtime = replace(self._runtime(), agent_run_id=uuid4())
        head = Transition(
            thread=graph_config(state)["configurable"]["thread_id"],
            command=str(runtime.correlation_id),
            values=state,
            kind="failed",
            node="prototype_agent",
            error="QualityReviewError",
        )
        await store.save(head, None)
        with self.assertRaisesRegex(ConflictError, "cannot resume"):
            await manager.prepare_generation_reclaim(state, runtime)
        await store.save(
            head.model_copy(
                update={
                    "id": str(uuid4()),
                    "kind": "advanced",
                    "node": "build_delivery",
                    "error": None,
                }
            ),
            head.id,
        )
        with self.assertRaisesRegex(ConflictError, "cannot resume"):
            await manager.prepare_generation_reclaim(state, runtime)

    async def test_manual_recovery_requires_the_same_failed_task_and_checkpoint(self):
        state = self._state("lifecycle")
        owner, checkpoint, task_id = str(uuid4()), str(uuid4()), str(uuid4())
        task = SimpleNamespace(
            id=task_id, name="data_flow_agent", error="connection lost"
        )
        snapshot = SimpleNamespace(
            values=state,
            config={"configurable": {"checkpoint_id": checkpoint}},
            metadata={"aiae_workflow_correlation_id": owner},
            tasks=[task],
            interrupts=(),
        )
        graph = self.manager._require_graph()
        with (
            patch.object(graph, "aget_state", return_value=snapshot),
            patch.object(graph, "astream") as stream,
        ):
            for identifier, origin in (
                (checkpoint, None),
                (str(uuid4()), (owner, task.name, task_id)),
                (checkpoint, (str(uuid4()), task.name, task_id)),
                (checkpoint, (owner, "data_mapping_agent", task_id)),
                (checkpoint, (owner, task.name, str(uuid4()))),
            ):
                with self.subTest(origin=origin), self.assertRaises(ConflictError):
                    await self.manager.prepare_retry_stream(
                        state,
                        self._runtime(),
                        recovery_checkpoint_id=identifier,
                        recovery_origin=origin,
                    )
            snapshot.interrupts = ("approval",)
            with self.assertRaises(ConflictError):
                await self.manager.prepare_retry_stream(
                    state,
                    self._runtime(),
                    recovery_checkpoint_id=checkpoint,
                    recovery_origin=(owner, task.name, task_id),
                )
            stream.assert_not_called()

    async def test_baseline_retry_keeps_original_draft_and_new_execution_id(self):
        for stage in ("requirements", "test_cases"):
            with self.subTest(stage=stage):
                await self._check_baseline_retry(stage)

    async def _check_baseline_retry(self, stage):
        state = self._state(stage)
        origin = uuid4()
        head = SimpleNamespace(
            values=state,
            tasks=[
                SimpleNamespace(name=f"{stage}_agent", id=str(uuid4()), error="failure")
            ],
            metadata={
                "aiae_workflow_correlation_id": str(origin),
                "aiae_draft_origin": str(uuid4())
                if stage == "requirements"
                else str(origin),
            },
            config={"configurable": {"checkpoint_id": str(uuid4())}},
            interrupts=(),
        )
        with (
            patch.object(
                self.manager._require_graph(), "aget_state", return_value=head
            ),
            patch.object(self.manager, "_updates") as updates,
        ):
            await self.manager.prepare_retry_stream(state, self._runtime())
        retry = updates.call_args.args[3]
        self.assertEqual(retry.correlation_id, self.correlation_id)
        self.assertEqual(retry.data_review_origin, (f"{stage}_agent", origin))

    async def test_manual_retry_does_not_attach_to_checkpoint_changed_during_failure(
        self,
    ):
        state = self._state("lifecycle")
        owner = str(uuid4())
        task = SimpleNamespace(id=str(uuid4()), name="data_flow_agent", error="failure")

        def checkpoint():
            return SimpleNamespace(
                values=state,
                config={"configurable": {"checkpoint_id": str(uuid4())}},
                metadata={"aiae_workflow_correlation_id": owner},
                tasks=[task],
                interrupts=(),
            )

        async def disconnect(*args, **kwargs):
            yield "custom", {"stage": "data_flow"}
            raise ProviderUnavailableError("provider_unavailable")

        graph = self.manager._require_graph()
        with (
            patch.object(graph, "aget_state", side_effect=[checkpoint(), checkpoint()]),
            patch.object(graph, "astream", side_effect=disconnect),
        ):
            updates = await self.manager.prepare_retry_stream(state, self._runtime())
            with self.assertRaises(ProviderUnavailableError) as raised:
                _ = [update async for update in updates]
        self.assertIsNone(raised.exception.recovery_checkpoint_id)
        self.assertIsNone(raised.exception.recovery_origin)

    async def test_retry_replays_completed_work_without_executing_graph(self):
        state = self._state("lifecycle")
        snapshot = SimpleNamespace(
            values={**state, "phase": "completed"}, metadata={}, tasks=(), interrupts=()
        )
        graph = self.manager._require_graph()
        with (
            patch.object(graph, "aget_state", return_value=snapshot),
            patch.object(graph, "astream") as stream,
        ):
            updates = await self.manager.prepare_retry_stream(state, self._runtime())
            self.assertEqual([row async for row in updates], [{"__completed__": True}])
        stream.assert_not_called()

    async def test_retry_of_saved_blocked_architecture_gate_requires_current_review(
        self,
    ):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("architecture")
        gate = {"kind": "architecture_decision", "artifact_id": str(uuid4())}
        head = Transition(
            thread=graph_config(state)["configurable"]["thread_id"],
            command=str(uuid4()),
            kind="failed",
            node="architecture_decision_gate",
            values={
                **state,
                "architecture_artifact_id": gate["artifact_id"],
                "phase": "waiting_for_architecture_approval",
                "approval_ids": [str(uuid4())],
            },
            error="ConflictError",
            gate=gate,
        )
        await store.save(head, None)
        current = "core.v1.services.agents.graph.streaming.require_current_draft"
        with patch.object(manager, "_updates") as execute, patch(current) as check:
            self.session.scalar.return_value = uuid4()
            for _ in range(2):
                updates = await manager.prepare_retry_stream(
                    state, replace(self._runtime(), agent_run_id=uuid4())
                )
                self.assertEqual(
                    [event async for event in updates], [{"__interrupt__": (gate,)}]
                )
            self.assertEqual(head, await store.read(head.thread))
            check.assert_awaited_with(
                self.session,
                self.system_id,
                self.version_id,
                "architecture_design",
                UUID(gate["artifact_id"]),
            )
            self.session.scalar.return_value = None
            # A historical worker conflict must come from the blocked approval.
            with self.assertRaises(ConflictError):
                await manager.prepare_retry_stream(
                    state, replace(self._runtime(), agent_run_id=uuid4())
                )
            with self.assertRaises(ConflictError):
                await manager.prepare_retry_stream(state, self._runtime())
            self.session.scalar.return_value = uuid4()
            for delta in (
                {"gate": {**gate, "artifact_id": str(uuid4())}},
                {"error": "ProviderUnavailableError"},
            ):
                changed = head.model_copy(update={**delta, "id": str(uuid4())})
                await store.save(changed, head.id)
                with self.assertRaises(ConflictError):
                    await manager.prepare_retry_stream(state, self._runtime())
                await store.save(head, changed.id)
            execute.assert_not_called()
            check.side_effect = ConflictError("A newer artifact was saved")
            with self.assertRaisesRegex(ConflictError, "newer artifact"):
                await manager.prepare_retry_stream(state, self._runtime())
        # Submitting the owner's actual answer still consumes the original gate.
        self.session.scalar.return_value = None
        request = DecideArchitectureAction(
            action="decide_architecture",
            conversation_id=self.conversation_id,
            artifact_id=UUID(gate["artifact_id"]),
            decision=ContextDecision.REQUEST_CHANGES,
            comment="Use the existing assignment policy.",
        )
        with patch(
            "core.v1.services.agents.graph.delivery_stages.ArtifactDecisionService.decide",
            return_value=SimpleNamespace(
                approval_id=uuid4(),
                remaining_roles=[],
                status=ApprovalStatus.CHANGES_REQUESTED,
            ),
        ) as decide:
            updates = await manager.prepare_requirements_decision_stream(
                state, request, self._runtime()
            )
            _ = [event async for event in updates]
            self.assertEqual(
                (await store.read(head.thread)).values["phase"], "architecture_revision"
            )
            decide.assert_awaited_once()

    async def test_retry_by_another_reviewer_rechecks_section_authority(self):
        state = self._state("lifecycle")
        snapshot = SimpleNamespace(
            values={**state, "actor_id": str(uuid4())},
            metadata={},
            tasks=[
                SimpleNamespace(name="requirements_agent", error="provider failure")
            ],
            interrupts=(),
        )
        guard_path = "core.v1.services.agents.graph.streaming.require_command_editor"
        with patch.object(
            self.manager._require_graph(), "aget_state", return_value=snapshot
        ):
            with (
                patch(
                    guard_path,
                    AsyncMock(side_effect=ConflictError("Section is read-only")),
                ),
                self.assertRaisesRegex(ConflictError, "read-only"),
            ):
                await self.manager.prepare_retry_stream(state, self._runtime())
            with patch(guard_path, AsyncMock()) as guard:
                updates = await self.manager.prepare_retry_stream(
                    state, self._runtime()
                )
                guard.assert_awaited_once()
                await updates.aclose()

    async def test_reclaimed_build_can_resume_a_pending_node_without_an_error(self):
        state = self._state("build")
        runtime = self._runtime()
        snapshot = SimpleNamespace(
            values=state,
            metadata={"aiae_workflow_correlation_id": str(runtime.correlation_id)},
            tasks=[SimpleNamespace(name="build_agent", error=None)],
            interrupts=(),
        )
        with patch.object(
            self.manager._require_graph(), "aget_state", return_value=snapshot
        ):
            with self.assertRaisesRegex(ConflictError, "no failed agent step"):
                await self.manager.prepare_retry_stream(state, runtime)
            updates = await self.manager.prepare_retry_stream(
                state, runtime, resume_interrupted_build=True
            )
            await updates.aclose()
            snapshot.metadata["aiae_workflow_correlation_id"] = str(uuid4())
            with self.assertRaisesRegex(ConflictError, "superseded"):
                await self.manager.prepare_retry_stream(
                    state, runtime, resume_interrupted_build=True
                )

    async def test_manual_retry_resumes_cancelled_build_agent_head(self):
        store = MemoryStore()
        manager = AgentGraphManager(native_store=store)
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        state = self._state("build")
        prior_command = uuid4()
        session = AsyncMock()
        session.scalar.return_value = uuid4()
        runtime = replace(self._runtime(), session=session)
        await store.save(
            Transition(
                thread=graph_config(state)["configurable"]["thread_id"],
                command=str(prior_command),
                kind="started",
                node="build_agent",
                values={**state, "phase": "starting"},
            ),
            None,
        )
        # worker.py always passes BuildRetryOrigin(None) on manual Build retries.
        from core.v1.services.agents.runtime.state import BuildRetryOrigin

        with patch.object(manager, "_updates", return_value="resumed") as updates:
            result = await manager.prepare_retry_stream(
                state, runtime, build_retry_origin=BuildRetryOrigin(None)
            )
        self.assertEqual(result, "resumed")
        updates.assert_called_once()
        session.scalar.return_value = None
        with self.assertRaisesRegex(ConflictError, "no failed agent step"):
            await manager.prepare_retry_stream(
                state, runtime, build_retry_origin=BuildRetryOrigin(None)
            )

    async def test_manager_connect_and_disconnect_are_idempotent(self) -> None:
        await self.manager.connect()
        self.assertTrue(self.manager.is_connected)
        await self.manager.disconnect()
        await self.manager.disconnect()
        self.assertFalse(self.manager.is_connected)

    async def test_fresh_manager_resumes_the_existing_checkpoint(self) -> None:
        clarification = self._clarification()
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
                ContextPackageService,
                "generate",
                AsyncMock(return_value=self._package()),
            ),
        ):
            resumed = await self.manager.resume_answers(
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

    async def _advance_to_decision(self) -> ContextPackageResponse:
        clarification = self._clarification()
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
                ContextPackageService,
                "generate",
                AsyncMock(return_value=package),
            ),
        ):
            await self.manager.resume_answers(
                self._state("lifecycle"),
                ClarificationAnswersRequest(
                    question_batch_id=clarification.question_batch_id,
                    answers=[],
                ),
                self._runtime(),
            )
        approval = Approval(
            id=package.approval_id,
            subject_id=package.artifact_id,
            required_role_key=RoleKey.DATA_OWNER,
            assigned_user_id=self.actor_id,
            status=ApprovalStatus.PENDING,
        )
        self.enterContext(
            patch.object(
                ContextApprovalService,
                "pending_approval",
                AsyncMock(return_value=approval),
            )
        )
        self.session.scalars.return_value = [
            AccessAssignment(role_key=RoleKey.DATA_OWNER, user_id=self.actor_id)
        ]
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

    def _clarification(self) -> ClarificationBatchResponse:
        return ClarificationBatchResponse(
            question_batch_id=uuid4(),
            questions=[
                ClarificationQuestionResponse(
                    id=uuid4(),
                    question="What is in scope?",
                    topic="Scope",
                    reason="Confirm the expected outcome.",
                    answer_mode=QuestionAnswerMode.FREE_TEXT,
                    is_required=True,
                )
            ],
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
