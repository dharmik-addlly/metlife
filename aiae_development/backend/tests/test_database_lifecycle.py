import asyncio
import unittest

from tests.database_fakes import (
    FakeEngine,
    FakeEngineFactory,
    FakeSessionFactoryBuilder,
    make_config,
)
from utils.v1.connections import DatabaseManager, DatabaseState


class DatabaseLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_initialization_disposal_can_be_retried(self) -> None:
        engine = FakeEngine(dispose_error=RuntimeError("dispose failed"))
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(engine),
            session_factory=FakeSessionFactoryBuilder(
                error=RuntimeError("factory failed")
            ),
        )

        with self.assertRaisesRegex(RuntimeError, "factory failed"):
            await manager.connect()
        self.assertEqual(manager.state, DatabaseState.FAILED)
        self.assertIs(manager._engine, engine)

        engine.dispose_error = None
        await manager.disconnect()
        self.assertEqual(manager.state, DatabaseState.DISCONNECTED)

    async def test_disconnect_is_idempotent(self) -> None:
        engine = FakeEngine()
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(engine),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()

        await manager.disconnect()
        await manager.disconnect()

        self.assertFalse(manager.is_initialized)
        self.assertEqual(engine.dispose_count, 1)

    async def test_disconnect_drains_sessions_and_rejects_new_ones(self) -> None:
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def use_session() -> None:
            async with manager.session():
                entered.set()
                await release.wait()

        holder = asyncio.create_task(use_session())
        await entered.wait()
        shutdown = asyncio.create_task(manager.disconnect())
        await asyncio.sleep(0)
        self.assertEqual(manager.state, DatabaseState.STOPPING)
        with self.assertRaisesRegex(RuntimeError, "not initialized"):
            async with manager.session():
                pass
        release.set()
        await holder
        await shutdown
        self.assertEqual(manager.state, DatabaseState.DISCONNECTED)

    async def test_disposal_failure_retains_engine_for_retry(self) -> None:
        engine = FakeEngine(dispose_error=RuntimeError("dispose failed"))
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(engine),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()

        with self.assertRaisesRegex(RuntimeError, "dispose failed"):
            await manager.disconnect()
        self.assertEqual(manager.state, DatabaseState.FAILED)
        self.assertIs(manager._engine, engine)

        engine.dispose_error = None
        await manager.disconnect()
        self.assertEqual(manager.state, DatabaseState.DISCONNECTED)
        self.assertEqual(engine.dispose_count, 2)

    async def test_shutdown_deadline_applies_to_pool_disposal(self) -> None:
        release = asyncio.Event()

        class SlowEngine(FakeEngine):
            async def dispose(self) -> None:
                await release.wait()
                await super().dispose()

        engine = SlowEngine()
        config = make_config().model_copy(
            update={"POSTGRES_SHUTDOWN_TIMEOUT_SECONDS": 0.01}
        )
        manager = DatabaseManager(
            config,
            engine_factory=FakeEngineFactory(engine),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()
        shutdown = asyncio.create_task(manager.disconnect())
        try:
            done, _ = await asyncio.wait({shutdown}, timeout=0.5)
            self.assertIn(shutdown, done, "Pool disposal exceeded the shutdown budget")
            with self.assertRaises(TimeoutError):
                await shutdown
            self.assertEqual(manager.state, DatabaseState.FAILED)
            release.set()
            await manager.disconnect()
            self.assertEqual(manager.state, DatabaseState.DISCONNECTED)
        finally:
            release.set()
            await asyncio.gather(shutdown, return_exceptions=True)

    async def test_session_requires_an_initialized_engine(self) -> None:
        manager = DatabaseManager(make_config())

        with self.assertRaisesRegex(RuntimeError, "not initialized"):
            async with manager.session():
                pass


if __name__ == "__main__":
    unittest.main()
