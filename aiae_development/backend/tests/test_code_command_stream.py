"""Code-run commands use the agent stream and retain typed gates."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError

from core.v1.services.agents.workflow_service import AgentWorkflowService
from core.v1.services.code_change.build_workflow import CodeBuildWorkflow
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.context import AgentStreamRequest
from utils.v1.errors import ConflictError


class CodeCommandStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_plan_and_human_decisions_share_agent_stream(self) -> None:
        adapter = TypeAdapter(AgentStreamRequest)
        run_id = uuid4()
        system_id = uuid4()
        result = SimpleNamespace(
            id=run_id, state="awaiting_plan_approval", plan_hash="a" * 64
        )
        commands = (
            (
                {
                    "action": "start_code",
                    "system_version_id": str(uuid4()),
                    "context_package_id": str(uuid4()),
                    "repository": "pilot",
                    "intent": "Update the approved lead journey.",
                    "allowed_paths": ["src/journey.py"],
                },
                CodeChangeService,
                "create",
                "code_plan_proposed",
            ),
            (
                {
                    "action": "decide_code_plan",
                    "run_id": str(run_id),
                    "decision": "approve",
                    "plan_hash": "a" * 64,
                },
                CodeChangeService,
                "decide",
                "code_plan_decided",
            ),
            (
                {
                    "action": "decide_code_review",
                    "run_id": str(run_id),
                    "decision": "approve",
                    "diff_sha256": "b" * 64,
                },
                CodeBuildWorkflow,
                "decide_review",
                "code_review_decided",
            ),
        )
        for body, owner, method, event_name in commands:
            with self.subTest(action=body["action"]):
                with patch.object(owner, method, new_callable=AsyncMock) as called:
                    called.return_value = result
                    prepared = await AgentWorkflowService.prepare_stream(
                        session=object(),
                        principal=object(),
                        system_id=system_id,
                        payload=adapter.validate_python(body),
                        provider=object() if body["action"] == "start_code" else None,
                        storage=object(),
                        graph=object(),
                        correlation_id=uuid4(),
                    )
                    events = [event async for event in prepared.events]
                    await prepared.aclose()
                called.assert_awaited_once()
                self.assertEqual([event.name for event in events], [event_name])
                self.assertEqual(events[0].data["run_id"], str(run_id))
                self.assertIsNone(prepared.conversation_id)

    async def test_controls_dispatch_without_a_model_call(self) -> None:
        adapter = TypeAdapter(AgentStreamRequest)
        run_id = uuid4()
        for action, method, expected in (
            ("pause_code", "pause", "code_run_paused"),
            ("resume_code", "resume", "code_run_resumed"),
            ("cancel_code", "cancel", "code_run_cancelled"),
        ):
            with self.subTest(action=action):
                with patch.object(
                    CodeChangeService, method, new_callable=AsyncMock
                ) as called:
                    called.return_value = SimpleNamespace(
                        id=run_id, state="paused", plan_hash="a" * 64
                    )
                    prepared = await AgentWorkflowService.prepare_stream(
                        session=object(),
                        principal=object(),
                        system_id=uuid4(),
                        payload=adapter.validate_python(
                            {"action": action, "run_id": str(run_id)}
                        ),
                        provider=None,
                        storage=object(),
                        graph=object(),
                        correlation_id=uuid4(),
                    )
                    events = [event async for event in prepared.events]
                called.assert_awaited_once()
                self.assertEqual(events[0].name, expected)

    async def test_invalid_decision_and_gate_error_are_rejected(self) -> None:
        adapter = TypeAdapter(AgentStreamRequest)
        with self.assertRaises(ValidationError):
            adapter.validate_python(
                {"action": "decide_code_plan", "run_id": str(uuid4())}
            )
        payload = adapter.validate_python(
            {"action": "cancel_code", "run_id": str(uuid4())}
        )
        with (
            patch.object(
                CodeChangeService,
                "cancel",
                new_callable=AsyncMock,
                side_effect=ConflictError("Run cannot be cancelled."),
            ),
            self.assertRaises(ConflictError),
        ):
            await AgentWorkflowService.prepare_stream(
                session=object(),
                principal=object(),
                system_id=uuid4(),
                payload=payload,
                provider=None,
                storage=object(),
                graph=object(),
                correlation_id=uuid4(),
            )
