"""Unified governed agent workflow service tests."""

import unittest
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.graph import AgentGraphManager
from core.v1.services.agents.jobs import AgentRunWorker
from core.v1.services.agents.jobs.worker_state import AgentRunLeaseLost
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.controller import MemoryStore
from core.v1.services.agents.workflow import AgentWorkflowService
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.telemetry.observations import WorkflowObservations
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    DecideContextPackageAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.data_design import StartDataDesignAction
from tests.agent_stream_fakes import _iterator
from utils.v1.enum import ContextDecision, RoleKey
from utils.v1.errors import ConflictError


class RecordingGraph:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object], object | None]] = []

    async def prepare_stream(self, state, runtime):
        self.calls.append(("start", state, None))
        return _iterator([])

    async def prepare_answers_stream(self, state, payload, runtime):
        self.calls.append(("answers", state, payload))
        return _iterator([])

    async def prepare_decision_stream(self, state, payload, runtime):
        self.calls.append(("decision", state, payload))
        return _iterator([])

    async def prepare_retry_stream(
        self, state, runtime, *, recovery_checkpoint_id=None
    ):
        self.calls.append(("retry", state, None))
        return _iterator([])

    async def prepare_data_sources_stream(self, state, payload, runtime):
        self.calls.append(("data_sources", state, payload))
        return _iterator([])


class AgentWorkflowServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.system_id = uuid4()
        self.version_id = uuid4()
        self.conversation_id = uuid4()
        self.correlation_id = uuid4()
        self.principal = CurrentPrincipal(
            user_id=uuid4(),
            tenant_id="tenant",
            object_id="object",
            email="owner@metlife.com",
            workspace_id=uuid4(),
            workspace_role=RoleKey.DATA_OWNER,
            is_workspace_admin=False,
        )
        self.session = cast(AsyncSession, object())
        self.provider = cast(AIProvider, object())
        self.storage = cast(ArtifactStorage, object())
        self.graph = RecordingGraph()
        self.scope = SimpleNamespace(
            conversation=SimpleNamespace(system_version_id=self.version_id)
        )
        lock = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
        lock_patch = patch(
            "core.v1.services.agents.workflow.service.ConversationExecutionLock",
            return_value=lock,
        )
        lock_patch.start()
        self.addCleanup(lock_patch.stop)

    async def test_each_action_dispatches_through_one_exact_scope(self) -> None:
        actions = (
            StartContextAction(
                action="start_context",
                conversation_id=self.conversation_id,
            ),
            SubmitAnswersAction(
                action="submit_answers",
                conversation_id=self.conversation_id,
                question_batch_id=uuid4(),
                answers=[],
            ),
            DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=self.conversation_id,
                package_artifact_id=uuid4(),
                decision=ContextDecision.APPROVE,
            ),
            ReviseContextPackageAction(
                action="revise_context_package",
                conversation_id=self.conversation_id,
            ),
            RetryCurrentStepAction(
                action="retry_current_step",
                conversation_id=self.conversation_id,
            ),
            StartDataDesignAction(
                action="start_data_design",
                conversation_id=self.conversation_id,
            ),
        )
        expected_calls = (
            "start",
            "answers",
            "decision",
            "start",
            "retry",
            "data_sources",
        )

        with patch(
            "core.v1.services.agents.workflow.context."
            "ConversationScopeService.load_visible",
            AsyncMock(return_value=self.scope),
        ) as load_visible:
            for action, expected_call in zip(actions, expected_calls, strict=True):
                with self.subTest(action=action.action):
                    prepared = await AgentWorkflowService.prepare_stream(
                        session=self.session,
                        principal=self.principal,
                        system_id=self.system_id,
                        payload=action,
                        provider=self.provider,
                        storage=self.storage,
                        graph=cast(object, self.graph),
                        correlation_id=self.correlation_id,
                    )
                    await prepared.aclose()
                    call_name, state, _payload = self.graph.calls[-1]
                    self.assertEqual(call_name, expected_call)
                    self.assertEqual(state["actor_id"], str(self.principal.user_id))
                    self.assertEqual(
                        state["workspace_id"],
                        str(self.principal.workspace_id),
                    )
                    self.assertEqual(
                        state["system_version_id"],
                        str(self.version_id),
                    )

        self.assertEqual(load_visible.await_count, len(actions))

    async def test_graph_scope_and_stale_identifier_errors_propagate(self) -> None:
        graph = RecordingGraph()
        graph.prepare_answers_stream = AsyncMock(
            side_effect=ConflictError("Answers target a stale batch.")
        )
        with (
            patch(
                "core.v1.services.agents.workflow.context."
                "ConversationScopeService.load_visible",
                AsyncMock(return_value=self.scope),
            ),
            self.assertRaisesRegex(ConflictError, "stale batch"),
        ):
            await AgentWorkflowService.prepare_stream(
                session=self.session,
                principal=self.principal,
                system_id=self.system_id,
                payload=SubmitAnswersAction(
                    action="submit_answers",
                    conversation_id=self.conversation_id,
                    question_batch_id=uuid4(),
                    answers=[],
                ),
                provider=self.provider,
                storage=self.storage,
                graph=cast(object, graph),
                correlation_id=self.correlation_id,
            )

    async def test_retry_request_cannot_choose_a_graph_node(self) -> None:
        payload = RetryCurrentStepAction(
            action="retry_current_step",
            conversation_id=self.conversation_id,
        )
        self.assertEqual(
            payload.model_dump(),
            {
                "action": "retry_current_step",
                "conversation_id": self.conversation_id,
            },
        )

        with patch(
            "core.v1.services.agents.workflow.context."
            "ConversationScopeService.load_visible",
            AsyncMock(return_value=self.scope),
        ):
            prepared = await AgentWorkflowService.prepare_stream(
                session=self.session,
                principal=self.principal,
                system_id=self.system_id,
                payload=payload,
                provider=self.provider,
                storage=self.storage,
                graph=cast(object, self.graph),
                correlation_id=self.correlation_id,
            )
            await prepared.aclose()

        self.assertEqual(self.graph.calls[-1][0], "retry")

    async def test_worker_lost_after_gate_publish_recovers_without_redrafting(self):
        manager = AgentGraphManager(native_store=MemoryStore())
        await manager.connect()
        self.addAsyncCleanup(manager.disconnect)
        worker = AgentRunWorker(
            None,
            manager,
            None,
            self.storage,
            worker_id="test",
            lease_seconds=60,
            poll_seconds=1,
        )
        worker._complete = AsyncMock()
        request = StartContextAction(
            action="start_context", conversation_id=self.conversation_id
        )
        run = SimpleNamespace(
            id=uuid4(),
            action=request.action,
            conversation_id=self.conversation_id,
            request_payload=request.model_dump(mode="json"),
            correlation_id=self.correlation_id,
            system_id=self.system_id,
            system_version_id=self.version_id,
            attempt_count=1,
        )
        session = AsyncMock(spec=AsyncSession)
        session.info = {}
        session.scalar.return_value = self.version_id
        session.scalars.return_value = []
        events = []

        async def record(_run, name, _data):
            if name == "waiting_for_answers" and run.attempt_count == 1:
                raise AgentRunLeaseLost
            events.append(name)

        worker._record_event = record
        with (
            patch(
                "core.v1.services.agents.jobs.worker.require_command_editor"
            ) as authorize,
            patch(
                "core.v1.services.agents.workflow.context.ConversationScopeService.load_visible",
                return_value=self.scope,
            ),
            patch.object(WorkflowObservations, "load_timings"),
            patch.object(
                ClarificationService,
                "generate",
                return_value=SimpleNamespace(
                    question_batch_id=uuid4(),
                    questions=[SimpleNamespace(is_required=True)],
                ),
            ) as ask,
        ):
            with self.assertRaises(AgentRunLeaseLost):
                await worker.execute_claimed(
                    session, run, self.principal, self.provider
                )
            run.attempt_count = 2
            await worker.execute_claimed(session, run, self.principal, self.provider)
            self.assertEqual(
                events,
                [
                    "clarification_started",
                    "clarification_completed",
                    "waiting_for_answers",
                ],
            )
            ask.assert_awaited_once()
            self.assertEqual(authorize.await_count, 2)
            worker._complete.assert_awaited_once_with(run.id, waiting=True)
            session.scalar.return_value = uuid4()
            with self.assertRaisesRegex(ConflictError, "earlier project version"):
                await worker.execute_claimed(
                    session, run, self.principal, self.provider
                )
