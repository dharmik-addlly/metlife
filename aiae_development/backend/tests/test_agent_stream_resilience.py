"""Single governed agent-stream API tests."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing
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


class StreamRequest:
    def __init__(self, *, disconnected: bool = False) -> None:
        self.disconnected = disconnected

    async def is_disconnected(self) -> bool:
        return self.disconnected


class AgentStreamResilienceTests(AgentStreamApiCase):
    async def test_workflow_failure_rolls_back_after_graph_cleanup(self) -> None:
        order = []

        async def updates():
            try:
                yield {"__progress__": {"stage": "prototype", "step": "draft"}}
                raise RuntimeError("Generation failed")
            finally:
                order.append("graph closed")

        async def rollback():
            order.append("rollback")

        interrupted = FakeGraph([])
        interrupted.prepare_stream = AsyncMock(side_effect=lambda *_: updates())
        self.session.rollback.side_effect = rollback
        result = await self._post({"action": "start_context"}, interrupted)
        self.assertIn("event: workflow_failed", result.text)
        self.assertEqual(order, ["graph closed", "rollback"])
        followup = await self._post({"action": "start_context"}, FakeGraph([]))
        self.assertIn("event: clarification_started", followup.text)
        self.assertNotIn("workflow_failed", followup.text)

    async def test_long_step_sends_keepalive_until_next_event(self) -> None:
        release = asyncio.Event()

        async def events() -> AsyncIterator[AgentStreamEvent]:
            await release.wait()
            yield AgentStreamEvent(name="clarification_completed", data={})

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        with patch(
            "core.v1.api.agents.agent_stream_api._STREAM_HEARTBEAT_SECONDS", 0.001
        ):
            async with (
                asyncio.timeout(5),
                aclosing(
                    _event_body(StreamRequest(), prepared, self.system_id)
                ) as body,
            ):
                self.assertEqual(await anext(body), b": keepalive\n\n")
                release.set()
                chunks = [chunk async for chunk in body]
        self.assertIn(b"event: clarification_completed", chunks[-1])

    async def test_close_after_keepalive_drains_finished_producer_failure(self) -> None:
        release, failed = asyncio.Event(), asyncio.Event()

        async def events() -> AsyncIterator[AgentStreamEvent]:
            yield AgentStreamEvent(name="clarification_started", data={})
            await release.wait()
            failed.set()
            raise RuntimeError("Producer failed after the keepalive")

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        loop = asyncio.get_running_loop()
        previous_handler = loop.get_exception_handler()
        unhandled = []
        loop.set_exception_handler(lambda _loop, context: unhandled.append(context))
        try:
            with patch(
                "core.v1.api.agents.agent_stream_api._STREAM_HEARTBEAT_SECONDS", 0.001
            ):
                async with (
                    asyncio.timeout(5),
                    aclosing(
                        _event_body(StreamRequest(), prepared, self.system_id)
                    ) as body,
                ):
                    self.assertIn(b"event: clarification_started", await anext(body))
                    self.assertEqual(await anext(body), b": keepalive\n\n")
                    release.set()
                    await failed.wait()
        finally:
            loop.set_exception_handler(previous_handler)
        self.assertEqual(unhandled, [])

    async def test_idle_disconnect_cancels_the_event_producer(self) -> None:
        release, closed = asyncio.Event(), asyncio.Event()
        request = StreamRequest()

        async def events() -> AsyncIterator[AgentStreamEvent]:
            yield AgentStreamEvent(name="clarification_started", data={})
            try:
                await release.wait()
            finally:
                closed.set()

        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=events(),
            updates=_iterator([]),
        )
        with patch(
            "core.v1.api.agents.agent_stream_api._STREAM_HEARTBEAT_SECONDS", 0.001
        ):
            async with (
                asyncio.timeout(5),
                aclosing(_event_body(request, prepared, self.system_id)) as body,
            ):
                self.assertIn(b"event: clarification_started", await anext(body))
                self.assertEqual(await anext(body), b": keepalive\n\n")
                request.disconnected = True
                with self.assertRaises(StopAsyncIteration):
                    await anext(body)
        self.assertTrue(closed.is_set())

    async def test_stream_releases_updates_when_event_cleanup_fails(self) -> None:
        closed = []

        async def events():
            try:
                yield AgentStreamEvent(name="clarification_started", data={})
            finally:
                closed.append("events")
                raise RuntimeError("Event cleanup failed")

        async def updates():
            try:
                yield {}
            finally:
                closed.append("updates")

        async def release():
            closed.append("lease")

        event_stream, update_stream = events(), updates()
        await anext(event_stream)
        await anext(update_stream)
        prepared = PreparedAgentStream(
            conversation_id=self.conversation_id,
            events=event_stream,
            updates=update_stream,
            on_close=release,
        )
        with self.assertRaisesRegex(RuntimeError, "Event cleanup failed"):
            await prepared.aclose()
        self.assertEqual(closed, ["events", "updates", "lease"])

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
                StreamRequest(disconnected=True),
                prepared,
                self.system_id,
            )
        ]

        self.assertEqual(len(chunks), 1)
        self.assertIn(b"event: clarification_started", chunks[0])
        self.assertTrue(closed)

    async def test_code_stream_failure_identifies_run(self) -> None:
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
            async for chunk in _event_body(StreamRequest(), prepared, self.system_id)
        ]
        failure = parse_sse(b"".join(chunks).decode())[-1]
        self.assertEqual(failure[0], "workflow_failed")
        self.assertEqual(failure[1]["run_id"], str(run_id))
        self.assertNotIn("conversation_id", failure[1])
        self.assertNotIn("secret", b"".join(chunks).decode())
