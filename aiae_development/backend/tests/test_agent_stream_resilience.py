"""Single governed agent-stream API tests."""

import asyncio
from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import HTTPException

from core.v1.api.agents.agent_stream_api import _event_body
from core.v1.services.agents.workflow import (
    AgentStreamEvent,
    PreparedAgentStream,
)
from core.v1.services.auth import get_current_principal
from tests.agent_stream_fakes import (
    AgentStreamApiCase,
    FailingGraph,
    FakeGraph,
    _iterator,
    parse_sse,
)
from utils.v1.errors import AuthorizationError


class AgentStreamResilienceTests(AgentStreamApiCase):
    async def test_long_step_sends_keepalive_until_next_event(self) -> None:
        class ConnectedRequest:
            async def is_disconnected(self) -> bool:
                return False

        async def events() -> AsyncIterator[AgentStreamEvent]:
            await asyncio.sleep(0.01)
            yield AgentStreamEvent(name="clarification_completed", data={})

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        with patch(
            "core.v1.api.agents.agent_stream_api._STREAM_HEARTBEAT_SECONDS",
            0.001,
        ):
            chunks = [
                chunk
                async for chunk in _event_body(
                    ConnectedRequest(), prepared, self.system_id
                )
            ]
        self.assertIn(b": keepalive\n\n", chunks)
        self.assertIn(b"event: clarification_completed", chunks[-1])

    async def test_unknown_action_and_cross_action_fields_are_rejected(self) -> None:
        unknown = await self._post({"action": "unknown"}, FakeGraph([]))
        extra = await self._post(
            {"action": "start_context", "question_batch_id": str(uuid4())},
            FakeGraph([]),
        )

        self.assertEqual(unknown.status_code, 422)
        self.assertEqual(extra.status_code, 422)

    async def test_preflight_domain_and_auth_errors_return_http_status(self) -> None:
        graph = FakeGraph([])
        graph.prepare_stream = AsyncMock(
            side_effect=AuthorizationError("Conversation is outside this system.")
        )
        response = await self._post({"action": "start_context"}, graph)
        self.assertEqual(response.status_code, 403)

        def unauthenticated():
            raise HTTPException(status_code=401)

        self.app.dependency_overrides[get_current_principal] = unauthenticated
        response = await self._post({"action": "start_context"}, FakeGraph([]))
        self.assertEqual(response.status_code, 401)

    async def test_failure_event_redacts_raw_exception(self) -> None:
        response = await self._post(
            {"action": "start_context"},
            FailingGraph([]),
        )

        events = parse_sse(response.text)
        self.assertEqual(events[-1][0], "workflow_failed")
        self.assertEqual(events[-1][1]["error_code"], "workflow_failed")
        self.assertNotIn("postgresql", response.text.lower())
        self.assertNotIn("secret", response.text.lower())
        self.assertNotIn("private key", response.text.lower())

    async def test_disconnect_closes_prepared_stream(self) -> None:
        class DisconnectedRequest:
            async def is_disconnected(self) -> bool:
                return True

        closed = False

        async def events() -> AsyncIterator[AgentStreamEvent]:
            nonlocal closed
            try:
                yield AgentStreamEvent(name="clarification_started", data={})
                yield AgentStreamEvent(name="clarification_completed", data={})
            finally:
                closed = True

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        chunks = [
            chunk
            async for chunk in _event_body(
                DisconnectedRequest(),
                prepared,
                self.system_id,
            )
        ]

        self.assertEqual(len(chunks), 1)
        self.assertIn(b"event: clarification_started", chunks[0])
        self.assertTrue(closed)

    async def test_code_stream_failure_identifies_run(self) -> None:
        class ConnectedRequest:
            async def is_disconnected(self) -> bool:
                return False

        async def events() -> AsyncIterator[AgentStreamEvent]:
            yield AgentStreamEvent(name="code_run_started", data={})
            raise RuntimeError("secret provider failure")

        run_id = uuid4()
        prepared = PreparedAgentStream(
            conversation_id=None,
            run_id=run_id,
            events=events(),
            updates=None,
        )
        chunks = [
            chunk
            async for chunk in _event_body(ConnectedRequest(), prepared, self.system_id)
        ]
        failure = parse_sse(b"".join(chunks).decode())[-1]
        self.assertEqual(failure[0], "workflow_failed")
        self.assertEqual(failure[1]["run_id"], str(run_id))
        self.assertNotIn("conversation_id", failure[1])
        self.assertNotIn("secret", b"".join(chunks).decode())
