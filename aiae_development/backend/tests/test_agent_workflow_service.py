"""Unified governed agent workflow service tests."""

import unittest
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.agents.workflow_service import AgentWorkflowService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    AgentStreamRequest,
    DecideContextPackageAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from utils.v1.enum import ContextDecision, RoleKey
from utils.v1.errors import ConflictError


async def _updates() -> AsyncIterator[dict[str, object]]:
    if False:
        yield {}


class RecordingGraph:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object], object | None]] = []

    async def prepare_stream(self, state, runtime):
        self.calls.append(("start", state, None))
        return _updates()

    async def prepare_answers_stream(self, state, payload, runtime):
        self.calls.append(("answers", state, payload))
        return _updates()

    async def prepare_decision_stream(self, state, payload, runtime):
        self.calls.append(("decision", state, payload))
        return _updates()

    async def prepare_retry_stream(self, state, runtime):
        self.calls.append(("retry", state, None))
        return _updates()


class AgentActionContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = TypeAdapter(AgentStreamRequest)

    def test_action_discriminator_builds_each_command(self) -> None:
        question_id = uuid4()
        package_id = uuid4()
        cases = (
            ({"action": "start_context"}, StartContextAction),
            (
                {
                    "action": "submit_answers",
                    "conversation_id": str(uuid4()),
                    "question_batch_id": str(uuid4()),
                    "answers": [
                        {
                            "question_id": str(question_id),
                            "custom_answer": "Email",
                        }
                    ],
                },
                SubmitAnswersAction,
            ),
            (
                {
                    "action": "decide_context_package",
                    "conversation_id": str(uuid4()),
                    "package_artifact_id": str(package_id),
                    "decision": "approve",
                },
                DecideContextPackageAction,
            ),
            (
                {
                    "action": "revise_context_package",
                    "conversation_id": str(uuid4()),
                },
                ReviseContextPackageAction,
            ),
            (
                {
                    "action": "retry_current_step",
                    "conversation_id": str(uuid4()),
                },
                RetryCurrentStepAction,
            ),
        )

        for payload, expected_type in cases:
            with self.subTest(action=payload["action"]):
                self.assertIsInstance(
                    self.adapter.validate_python(payload),
                    expected_type,
                )

    def test_unknown_and_cross_action_fields_are_rejected(self) -> None:
        invalid_payloads = (
            {"action": "unknown"},
            {"action": "start_context", "question_batch_id": str(uuid4())},
            {"action": "submit_answers", "artifact_ids": []},
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
                "artifact_ids": [],
            },
            {"action": "retry_current_step", "node": "understanding_agent"},
        )

        for payload in invalid_payloads:
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                self.adapter.validate_python(payload)

    def test_request_changes_requires_a_comment(self) -> None:
        with self.assertRaises(ValidationError):
            self.adapter.validate_python(
                {
                    "action": "decide_context_package",
                    "conversation_id": str(uuid4()),
                    "package_artifact_id": str(uuid4()),
                    "decision": "request_changes",
                }
            )

    def test_chat_action_can_start_or_continue_one_conversation(self) -> None:
        started = self.adapter.validate_python(
            {
                "action": "chat",
                "message": "What information is still missing?",
            }
        )
        conversation_id = uuid4()
        continued = self.adapter.validate_python(
            {
                "action": "chat",
                "conversation_id": str(conversation_id),
                "message": "Use the uploaded BRD as well.",
            }
        )

        self.assertIsNone(started.conversation_id)
        self.assertEqual(started.message, "What information is still missing?")
        self.assertEqual(continued.conversation_id, conversation_id)

    def test_continuation_actions_require_a_conversation(self) -> None:
        for payload in (
            {
                "action": "submit_answers",
                "question_batch_id": str(uuid4()),
                "answers": [],
            },
            {
                "action": "decide_context_package",
                "package_artifact_id": str(uuid4()),
                "decision": "approve",
            },
            {"action": "revise_context_package"},
            {"action": "retry_current_step"},
        ):
            with self.subTest(action=payload["action"]), self.assertRaises(
                ValidationError
            ):
                self.adapter.validate_python(payload)

    def test_only_start_and_revision_accept_artifact_selection(self) -> None:
        artifact_id = uuid4()

        start = self.adapter.validate_python(
            {"action": "start_context", "artifact_ids": [str(artifact_id)]}
        )
        revision = self.adapter.validate_python(
            {
                "action": "revise_context_package",
                "conversation_id": str(uuid4()),
                "artifact_ids": [str(artifact_id)],
            }
        )

        self.assertEqual(start.artifact_ids, [artifact_id])
        self.assertEqual(revision.artifact_ids, [artifact_id])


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
        )
        expected_calls = ("start", "answers", "decision", "start", "retry")

        with patch(
            "core.v1.services.agents.workflow_service."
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
        with patch(
            "core.v1.services.agents.workflow_service."
            "ConversationScopeService.load_visible",
            AsyncMock(return_value=self.scope),
        ), self.assertRaisesRegex(ConflictError, "stale batch"):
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
            "core.v1.services.agents.workflow_service."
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


if __name__ == "__main__":
    unittest.main()
