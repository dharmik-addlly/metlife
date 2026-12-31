"""Exercise speculative writers, model allowances and cross-worker handoff."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import asyncpg

from config.v1.agent_run_config import agent_run_config
from config.v1.database_config import db_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.runtime import review_work
from core.v1.services.agents.runtime.contract_work import ContractWorkers
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.model_work import PendingPreparations
from core.v1.services.agents.runtime.preparation import ModelSlots, SpareCapacity
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.review_work import (
    ReviewCommand,
    ReviewWorkers,
    join_review_draft,
    offer_review_draft,
    review_command,
    review_workers,
    revoke_on_revision,
)
from core.v1.services.telemetry.observations import WorkflowObservations
from tests.agent_stream_results import _agent_result
from utils.v1.errors import ProviderUnavailableError


class ReviewWorkTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = str(uuid4())
        self.bind = Mock()
        self.command = ReviewCommand(uuid4(), uuid4(), uuid4(), self.bind)
        self.enterContext(review_command.set(self.command))
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3)
        )
        self.enterContext(
            patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None)
        )
        self.slots = SpareCapacity(ModelSlots(3), 3)
        self.database = SimpleNamespace(session=lambda: nullcontext(object()))
        self.provider = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result("x", "x"))
        )
        self.persisted = []

        async def persist(journal, session, system, version, correlation):
            self.assertEqual(
                (system, version, correlation),
                (
                    self.command.system_id,
                    self.command.version_id,
                    self.command.correlation_id,
                ),
            )
            self.persisted.extend(journal.rows)

        self.enterContext(patch.object(WorkflowObservations, "persist", persist))

    def pool(self, group):
        return ReviewWorkers(
            group, self.slots, self.database, lambda: nullcontext(self.provider)
        )

    async def test_private_writer_uses_one_slot_and_one_dispatch(self):
        entered, release = asyncio.Event(), asyncio.Event()
        request = AIRequest(
            "First writer", (), (), ArtifactQualityReview, "model", "v1", "low"
        )
        seen = []

        async def compose(provider, database):
            seen.append(current_claim.get())
            self.assertIs(self.database, database)
            await provider.generate(request)
            entered.set()
            await release.wait()
            with self.assertRaises(ProviderUnavailableError):
                await provider.generate(request)

        with (
            current_claim.set((uuid4(), "worker", 1)),
            patch.object(
                review_work, "_candidate_lock", lambda *a, **kw: nullcontext(True)
            ),
        ):
            async with asyncio.TaskGroup() as group:
                pool = self.pool(group)
                with review_workers.set(pool):
                    offer_review_draft("test_cases", self.key, compose)
                    await asyncio.wait_for(entered.wait(), 2)
                    offer_review_draft("test_cases", self.key, compose)
                    offer_review_draft("prototype", self.key, compose)
                    waiter = group.create_task(
                        join_review_draft("test_cases", self.key)
                    )
                    await asyncio.sleep(0)
                    self.assertFalse(waiter.done())
                    release.set()
                    self.assertTrue(await waiter)
        self.assertEqual(seen, [None])
        self.provider.generate.assert_awaited_once()
        self.bind.assert_called_once_with(self.provider)
        self.assertEqual(len(self.persisted), 1)
        row = self.persisted[0]
        self.assertTrue(row["background"])
        self.assertEqual(
            (row["execution_stage"], row["consuming_stage"]),
            ("solution_design", "test_cases"),
        )

    async def test_budget_and_worker_capacity_skip_speculation(self):
        compose = AsyncMock()
        async with asyncio.TaskGroup() as group:
            pool = self.pool(group)
            with review_workers.set(pool):
                for setting in (
                    patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
                    patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 100),
                    patch.object(
                        agent_run_config,
                        "AIAE_SMALL_BUDGET_VERSION_IDS",
                        {self.command.version_id},
                    ),
                ):
                    with setting:
                        offer_review_draft("prototype", self.key, compose)
                        self.assertFalse(await join_review_draft("prototype", self.key))
        compose.assert_not_awaited()
        self.bind.assert_not_called()

    async def test_saturated_worker_skips_private_work_without_delaying_approval(self):
        request = AIRequest(
            "first group", (), (), ArtifactQualityReview, "model", "v1", "low"
        )
        preparing, dispatch = asyncio.Event(), asyncio.Event()

        async def compose(provider, database):
            preparing.set()
            await dispatch.wait()
            await provider.generate(request)

        with patch.object(
            review_work, "_candidate_lock", lambda *a, **kw: nullcontext(True)
        ):
            async with asyncio.TaskGroup() as group:
                pool = self.pool(group)
                with review_workers.set(pool):
                    # The private permit is already occupied when the gate opens.
                    async with self.slots:
                        offer_review_draft("test_cases", self.key, compose)
                        self.assertIsNone(pool.job)
                    offer_review_draft("test_cases", self.key, compose)
                    await asyncio.wait_for(preparing.wait(), 2)
                    # Foreground calls take every shared slot during evidence loading.
                    for _ in range(self.slots.shared.limit):
                        await self.slots.shared.acquire()
                    try:
                        dispatch.set()
                        self.assertTrue(
                            await asyncio.wait_for(
                                join_review_draft("test_cases", self.key), 1
                            )
                        )
                        self.provider.generate.assert_not_awaited()
                        self.assertFalse(self.slots.private.locked())
                    finally:
                        for _ in range(self.slots.shared.limit):
                            self.slots.shared.release()

    async def test_expiry_releases_delayed_private_work_and_bounds_remote_join(self):
        started, released = asyncio.Event(), asyncio.Event()

        async def compose(provider, database):
            started.set()
            try:
                await asyncio.Future()
            finally:
                released.set()

        @asynccontextmanager
        async def slow_peer(command, stage, key, *, wait):
            if wait:
                await asyncio.Future()
            yield True

        with (
            patch.object(review_work, "_candidate_lock", slow_peer),
            patch.object(review_work, "_review_seconds", return_value=0.05),
        ):
            async with asyncio.TaskGroup() as group:
                pool = self.pool(group)
                pool.offer(self.command, "prototype", self.key, compose)
                await asyncio.wait_for(started.wait(), 1)
                await asyncio.wait_for(released.wait(), 1)
                self.assertTrue(
                    await asyncio.wait_for(
                        pool.join(self.command, "prototype", self.key), 1
                    )
                )
        self.provider.generate.assert_not_awaited()

    async def test_another_worker_joins_postgres_lock_and_skips_its_writer(self):
        entered, waiting, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        duplicate = AsyncMock()
        original_lock = review_work._candidate_lock

        @asynccontextmanager
        async def observe(command, stage, key, *, wait):
            if wait:
                waiting.set()
            async with original_lock(command, stage, key, wait=wait) as owned:
                yield owned

        async def compose(provider, database):
            entered.set()
            await release.wait()

        with patch.object(review_work, "_candidate_lock", observe):
            async with asyncio.TaskGroup() as group:
                owner, peer = self.pool(group), self.pool(group)
                owner.offer(self.command, "prototype", self.key, compose)
                try:
                    await asyncio.wait_for(entered.wait(), 3)
                    peer.offer(self.command, "prototype", self.key, duplicate)
                    self.assertFalse(await asyncio.wait_for(peer.job.task, 3))
                    joined = group.create_task(
                        peer.join(self.command, "prototype", self.key)
                    )
                    await asyncio.wait_for(waiting.wait(), 3)
                    self.assertFalse(joined.done())
                    release.set()
                    self.assertTrue(await asyncio.wait_for(joined, 3))
                finally:
                    release.set()
        duplicate.assert_not_awaited()

    async def test_synthetic_retry_on_another_worker_reuses_peer_checkpoint(self):
        started, waiting, release = asyncio.Event(), asyncio.Event(), asyncio.Event()
        run_id = uuid4()
        calls = []
        checkpoint = {}
        original = review_work._candidate_lock

        @asynccontextmanager
        async def observe(command, stage, key, **options):
            if started.is_set():
                waiting.set()
            async with original(command, stage, key, **options) as owned:
                yield owned

        async def compose(provider):
            if not checkpoint:
                calls.append("draft")
                started.set()
                await release.wait()
                checkpoint["result"] = "reviewed"
            return checkpoint["result"]

        async def start(group):
            pool = ContractWorkers(
                group, self.slots, self.database, lambda: nullcontext(self.provider)
            )
            return await pool.start_synthetic(
                run_id,
                self.command.system_id,
                self.command.correlation_id,
                (),
                self.command.version_id,
                compose,
                capacity=1,
            )

        with patch.object(review_work, "_candidate_lock", observe):
            async with asyncio.timeout(5), asyncio.TaskGroup() as group:
                first = await start(group)
                await started.wait()
                second = await start(group)
                try:
                    await asyncio.wait_for(waiting.wait(), 2)
                    self.assertFalse(second.done())
                finally:
                    release.set()
                self.assertEqual(await first, "reviewed")
                self.assertEqual(await second, "reviewed")
        self.assertEqual(calls, ["draft"])

    async def test_synthetic_lock_timeout_defers_before_opening_a_client(self):
        connection = SimpleNamespace(
            execute=AsyncMock(side_effect=TimeoutError),
            remove_termination_listener=Mock(),
            close=AsyncMock(),
        )
        factory, compose = Mock(), AsyncMock()
        async with asyncio.TaskGroup() as group:
            pool = ContractWorkers(group, self.slots, self.database, factory)
            with (
                patch.object(asyncpg, "connect", return_value=connection),
                self.assertLogs(
                    "core.v1.services.agents.runtime.contract_work", "WARNING"
                ),
            ):
                task = await pool.start_synthetic(
                    uuid4(),
                    self.command.system_id,
                    self.command.correlation_id,
                    (),
                    self.command.version_id,
                    compose,
                    capacity=1,
                )
                self.assertIsNone(await task)
        self.assertEqual(
            connection.execute.await_args.kwargs["timeout"],
            PendingPreparations.grace_seconds + 5,
        )
        connection.close.assert_awaited_once()
        factory.assert_not_called()
        compose.assert_not_awaited()

    async def test_exact_revision_cancels_private_writer(self):
        entered = asyncio.Event()
        session = AsyncMock()

        async def compose(provider, database):
            entered.set()
            await asyncio.Future()

        with patch.object(
            review_work, "_candidate_lock", lambda *a, **kw: nullcontext(True)
        ):
            async with asyncio.TaskGroup() as group:
                with review_workers.set(self.pool(group)):
                    offer_review_draft("prototype", self.key, compose)
                    await asyncio.wait_for(entered.wait(), 2)
                    task = review_workers.get().job.task
                    try:
                        await revoke_on_revision(
                            session, "decide_test_cases", "approve", self.key
                        )
                        await revoke_on_revision(
                            session, "decide_test_cases", "request_changes", uuid4()
                        )
                        self.assertFalse(task.cancelling())
                        await revoke_on_revision(
                            session, "decide_test_cases", "request_changes", self.key
                        )
                        self.assertTrue(task.cancelling())
                    finally:
                        task.cancel()
        self.assertTrue(task.cancelled())
        self.assertEqual(session.execute.await_count, 2)

    async def test_peer_revision_releases_the_database_lock(self):
        entered = asyncio.Event()

        async def compose(provider, database):
            entered.set()
            await asyncio.Future()

        async with asyncio.TaskGroup() as group:
            owner, peer = self.pool(group), self.pool(group)
            owner.offer(self.command, "prototype", self.key, compose)
            task = owner.job.task
            try:
                await asyncio.wait_for(entered.wait(), 3)
                connection = await asyncpg.connect(
                    db_config.get_psycopg_connection_string(),
                    **db_config.asyncpg_connect_args,
                )
                try:
                    channel = review_work._channel(self.command, "prototype")
                    await connection.execute(
                        "SELECT pg_notify($1, $2)", channel, self.key
                    )
                    done, _ = await asyncio.wait([task], timeout=3)
                    self.assertIn(task, done)
                    self.assertTrue(task.cancelled())
                    self.assertTrue(
                        await asyncio.wait_for(
                            peer.join(self.command, "prototype", self.key), 3
                        )
                    )
                finally:
                    await connection.close()
            finally:
                task.cancel()
