"""Exercise durable observation ordering, cancellation and worker resource sharing."""

import asyncio
import unittest
from contextlib import aclosing, nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from core.v1.api.agents.agent_run_api import stream_agent_run_events
from core.v1.services.agents.graph import manager
from core.v1.services.agents.jobs import AgentRunService
from core.v1.services.agents.jobs.worker_state import (
    AgentRunLeaseLost,
    AgentRunWorkerState,
)
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.memory import summarize
from core.v1.services.agents.runtime.transitions import execute_step
from core.v1.services.build import image_provisioning
from core.v1.services.build.container_process import (
    bounded_check,
    check_slots,
    image_inspections,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture


class StageOptimizations(unittest.IsolatedAsyncioTestCase):
    async def test_abandoned_observation_cannot_start_a_model_call(self):
        for abandon in (True, False):
            provider = SimpleNamespace(
                generate=AsyncMock(return_value=_agent_result(architecture(), "ok"))
            )
            observed = ObservedProvider(provider, WorkflowObservations())

            async def node(state, step, observed=observed):
                await observed.generate(
                    AIRequest("a", (), (), ArchitectureDesign, "test", "v1", "low")
                )
                return {}

            context = SimpleNamespace(agent_run_id=uuid4())
            async with aclosing(
                execute_step("requirements", node, {}, context, None, 2)
            ) as stream:
                mode, start = await anext(stream)
                self.assertEqual((mode, start["status"]), ("custom", "running"))
                await asyncio.sleep(0)
                provider.generate.assert_not_called()
                if not abandon:
                    rest = [row async for row in stream]
                    self.assertEqual(rest[-1], ("result", {}))
            self.assertEqual(provider.generate.await_count, int(not abandon))

    async def test_pressure_preserves_final_message_and_never_replaces_another_task(
        self,
    ):
        for conflict in (False, True):

            async def node(state, step, conflict=conflict):
                for i in range(4100):
                    step.stream_writer(
                        dict(
                            kind="workflow_progress",
                            status="running",
                            stage="build",
                            step="draft",
                            task_id="B" if conflict and i >= 4096 else "A",
                            message=str(i),
                        )
                    )
                return {}

            async def consume():
                return [
                    row["message"]
                    async for mode, row in execute_step(
                        "build", node, {}, None, None, 5
                    )
                    if mode == "custom"
                ]

            if conflict:
                with self.assertRaises(BufferError):
                    await consume()
            else:
                self.assertEqual((await consume())[-1], "4099")

    async def test_progress_is_bounded_and_failures_stop_the_next_observation(self):
        worker = AgentRunWorkerState()
        worker._persist_events = AsyncMock()
        uid = uuid4()
        async with worker._progress_scope():
            for i in range(34):
                await worker._record_event(
                    uid, "workflow_progress", {"message": str(i)}
                )
            await worker._record_event(uid, "workflow_observation", {})
            self.assertEqual(
                [len(c.args[1]) for c in worker._persist_events.await_args_list],
                [32, 2, 1],
            )
        worker._persist_events = AsyncMock(side_effect=AgentRunLeaseLost())
        with self.assertRaises(AgentRunLeaseLost):
            async with worker._progress_scope():
                await worker._record_event(uid, "workflow_progress", {})
                await worker._record_event(uid, "workflow_observation", {})
        worker._persist_events.assert_awaited_once()

    async def test_concurrent_claims_keep_separate_ordered_batches(self):
        worker = AgentRunWorkerState()
        worker._persist_events = AsyncMock()

        async def claim(uid):
            async with worker._progress_scope():
                await worker._record_event(
                    uid, "workflow_progress", {"message": str(uid)}
                )
                await asyncio.sleep(0)
                await worker._record_event(
                    uid, "workflow_progress", {"message": str(uid)}
                )

        await asyncio.gather(claim(uuid4()), claim(uuid4()))
        rows = [
            (call.args[0], row["message"])
            for call in worker._persist_events.await_args_list
            for _, row in call.args[1]
        ]
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(str(uid) == message for uid, message in rows))

    async def test_shared_container_limit_releases_permits_on_cancel(self):
        entered = asyncio.Event()

        @bounded_check
        async def run():
            entered.set()
            await asyncio.Event().wait()

        slots = asyncio.Semaphore(1)
        with check_slots.set(slots):
            first = asyncio.create_task(run())
            await asyncio.wait_for(entered.wait(), 1)
            entered.clear()
            second = asyncio.create_task(run())
            await asyncio.sleep(0)
            self.assertFalse(entered.is_set())
            first.cancel()
            await asyncio.wait_for(entered.wait(), 1)
            second.cancel()
            await asyncio.gather(first, second, return_exceptions=True)
            self.assertFalse(slots.locked())

    async def test_image_lookup_lives_only_until_completion(self):
        release = asyncio.Event()

        async def inspect(image):
            await release.wait()
            return image

        with (
            image_inspections.set({}),
            patch.object(image_provisioning, "_inspect", side_effect=inspect) as lookup,
        ):
            first, second = [
                asyncio.create_task(image_provisioning._installed("tag"))
                for _ in range(2)
            ]
            await asyncio.sleep(0)
            first.cancel()
            release.set()
            await asyncio.gather(first, return_exceptions=True)
            self.assertEqual(await second, "tag")
            self.assertEqual(lookup.await_count, 1)
            await image_provisioning._installed("tag")
            self.assertEqual(lookup.await_count, 2)

    async def test_native_only_requires_no_legacy_checkpoint(self):
        session = SimpleNamespace(
            scalar=AsyncMock(side_effect=[True, True, True, False])
        )
        graph = manager.AgentGraphManager()
        with (
            patch.object(agent_run_config, "AIAE_AGENT_NATIVE_ONLY", True),
            patch.object(agent_run_config, "AIAE_AGENT_ENGINE", "native"),
            patch.object(
                manager.database, "session", return_value=nullcontext(session)
            ),
            patch.object(manager.AsyncPostgresSaver, "from_conn_string") as legacy,
        ):
            with self.assertRaisesRegex(RuntimeError, "Legacy checkpoints"):
                await graph.connect()
            self.assertFalse(graph.is_connected)
            await graph.connect()
            self.assertTrue(graph.is_connected)
            legacy.assert_not_called()
            await graph.disconnect()

    async def test_agent_stream_releases_transactions_and_drains_pages(self):
        session = SimpleNamespace(rollback=AsyncMock())
        request = SimpleNamespace(
            headers={"last-event-id": "5"},
            is_disconnected=AsyncMock(return_value=False),
        )

        def row(i):
            return SimpleNamespace(
                sequence=i, event_type="progress", model_dump_json=lambda: "{}"
            )

        with (
            patch.object(
                AgentRunService,
                "read",
                return_value=SimpleNamespace(action="start_build", event_sequence=206),
            ),
            patch.object(
                AgentRunService,
                "event_page",
                side_effect=[
                    ([row(i) for i in range(6, 206)], "running", 206),
                    ([row(206)], "completed", 206),
                ],
            ) as fetch,
        ):
            response = await stream_agent_run_events(
                uuid4(), uuid4(), request, None, session, after=0
            )
            async with asyncio.timeout(0.5), aclosing(response.body_iterator) as frames:
                for i in range(6, 207):
                    self.assertTrue(
                        (await anext(frames)).startswith(f"id: {i}\n".encode())
                    )
                    self.assertEqual(session.rollback.await_count, 1 if i < 206 else 2)
            self.assertEqual([c.args[-1] for c in fetch.await_args_list], [5, 205])

    def test_long_paragraph_keeps_complete_decisions_and_source(self):
        for note in ("Never approve your own order.", "自己承認は禁止。"):
            summary = summarize([(17, "Neutral text. " * 320 + note)], "approve", 512)
            self.assertIn(note, summary)
            self.assertIn('"sequence":17', summary)
            self.assertLessEqual(len(summary.encode()), 512)
