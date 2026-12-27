"""Exercise subscription timing, lane isolation and durable event page rechecks."""

import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.api.agents.agent_run_api import stream_agent_run_events
from core.v1.services.agents.jobs import AgentRunService, AgentRunWorker
from core.v1.services.notifications import signals


class WakeupTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_commit_during_empty_scan_wakes_only_matching_lane(self):
        worker = AgentRunWorker(
            None,
            None,
            None,
            None,
            worker_id="example",
            lease_seconds=60,
            poll_seconds=30,
        )
        scanned = asyncio.Event()
        again = asyncio.Event()

        async def scan(*, chat_only):
            self.assertFalse(chat_only)
            if scanned.is_set():
                again.set()
                await asyncio.Event().wait()
            scanned.set()
            worker._signals.received(None, 0, "aiae_agent_work", "chat")
            await asyncio.sleep(0)
            return False

        worker.run_once = scan
        lane = asyncio.create_task(worker._poll_lane(chat_only=False))
        try:
            await asyncio.wait_for(scanned.wait(), 1)
            await asyncio.sleep(0.01)
            self.assertFalse(again.is_set())
            worker._signals.received(None, 0, "aiae_agent_work", "workflow")
            await asyncio.wait_for(again.wait(), 0.25)
        finally:
            lane.cancel()
            await asyncio.gather(lane, return_exceptions=True)

    async def test_signal_during_read_rechecks_authorized_page_without_poll_delay(self):
        from utils.v1.connections.signals import run_key

        uid = uuid4()
        session = SimpleNamespace(rollback=AsyncMock())
        request = SimpleNamespace(
            headers={"last-event-id": "3"},
            is_disconnected=AsyncMock(return_value=False),
        )
        row = SimpleNamespace(
            sequence=4, event_type="agent_run_completed", model_dump_json=lambda: "{}"
        )
        calls = []

        async def read_page(*args):
            calls.append(args[-1])
            if len(calls) == 1:
                signals.received(None, 0, "aiae_notifications_changed", run_key(uid))
                return [], "running", 3
            return [row], "completed", 4

        with (
            patch.object(
                AgentRunService,
                "read",
                return_value=SimpleNamespace(action="start_context", event_sequence=3),
            ),
            patch.object(AgentRunService, "event_page", side_effect=read_page),
        ):
            response = await stream_agent_run_events(
                uuid4(), uid, request, None, session, after=0
            )
            async with asyncio.timeout(0.25):
                frames = [frame async for frame in response.body_iterator]
        self.assertEqual(calls, [3, 3])
        self.assertEqual(len(frames), 1)
        self.assertTrue(frames[0].startswith(b"id: 4"))
        self.assertEqual(session.rollback.await_count, 2)
        self.assertNotIn(run_key(uid), signals._subscribers)

    async def test_idle_stream_rechecks_after_listener_loss_and_ignores_other_runs(
        self,
    ):
        from utils.v1.connections.signals import run_key

        uid = uuid4()
        registered = asyncio.Event()
        request = SimpleNamespace(
            headers={}, is_disconnected=AsyncMock(return_value=False)
        )
        session = SimpleNamespace(rollback=AsyncMock())
        pages = []

        async def read_page(*args):
            pages.append(args[-1])
            registered.set()
            return [], "running" if len(pages) == 1 else "cancelled", 0

        with (
            patch.object(
                AgentRunService,
                "read",
                return_value=SimpleNamespace(action="chat", event_sequence=0),
            ),
            patch.object(AgentRunService, "event_page", side_effect=read_page),
            patch.object(signals, "connected", True),
        ):
            response = await stream_agent_run_events(
                uuid4(), uid, request, None, session, after=0
            )

            async def consume():
                return [frame async for frame in response.body_iterator]

            task = asyncio.create_task(consume())
            await asyncio.wait_for(registered.wait(), 1)
            signals.received(None, 0, "aiae_notifications_changed", run_key(uuid4()))
            await asyncio.sleep(0.01)
            self.assertEqual(pages, [0])
            signals.connected = False
            signals._wake_all()
            self.assertEqual(await asyncio.wait_for(task, 0.25), [])
        self.assertEqual(pages, [0, 0])
        self.assertNotIn(run_key(uid), signals._subscribers)

    async def test_polling_recovers_without_a_listener(self):
        worker = AgentRunWorker(
            None,
            None,
            None,
            None,
            worker_id="fixture",
            lease_seconds=60,
            poll_seconds=0.01,
        )
        retried = asyncio.Event()

        async def scan(*, chat_only):
            if worker.run_once.await_count == 2:
                retried.set()
            return False

        worker.run_once = AsyncMock(side_effect=scan)
        task = asyncio.create_task(worker._poll_lane(chat_only=True))
        try:
            await asyncio.wait_for(retried.wait(), 0.5)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.assertFalse(worker._signals._subscribers)
