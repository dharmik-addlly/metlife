import asyncio
import unittest

from tests.database_fakes import (
    FakeConnection,
    FakeEngine,
    FakeEngineFactory,
    FakeSessionFactoryBuilder,
    make_config,
)
from utils.v1.connections import DatabaseManager


class DatabaseManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_connect_creates_one_engine(self) -> None:
        engine_factory = FakeEngineFactory()
        manager = DatabaseManager(
            make_config(),
            engine_factory=engine_factory,
            session_factory=FakeSessionFactoryBuilder(),
        )

        await asyncio.gather(*(manager.connect() for _ in range(20)))

        self.assertTrue(manager.is_initialized)
        self.assertEqual(engine_factory.call_count, 1)

    async def test_partial_initialization_disposes_engine(self) -> None:
        engine = FakeEngine()
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(engine),
            session_factory=FakeSessionFactoryBuilder(
                error=RuntimeError("factory failed")
            ),
        )

        with self.assertRaisesRegex(RuntimeError, "factory failed"):
            await manager.connect()

        self.assertFalse(manager.is_initialized)
        self.assertEqual(engine.dispose_count, 1)

    async def test_pool_options_come_from_configuration(self) -> None:
        engine_factory = FakeEngineFactory()
        manager = DatabaseManager(
            make_config(
                POSTGRES_POOL_SIZE=7,
                POSTGRES_MAX_OVERFLOW=4,
                POSTGRES_POOL_TIMEOUT_SECONDS=12,
                POSTGRES_POOL_RECYCLE_SECONDS=900,
                POSTGRES_CONNECT_TIMEOUT_SECONDS=8,
                POSTGRES_COMMAND_TIMEOUT_SECONDS=45,
                POSTGRES_APPLICATION_NAME="aiae-tests",
                AIAE_WORKSPACE_KEY="test-workspace",
            ),
            engine_factory=engine_factory,
            session_factory=FakeSessionFactoryBuilder(),
        )

        await manager.connect()

        self.assertEqual(engine_factory.options["pool_size"], 7)
        self.assertEqual(engine_factory.options["max_overflow"], 4)
        self.assertEqual(engine_factory.options["pool_timeout"], 12)
        self.assertEqual(engine_factory.options["pool_recycle"], 900)
        self.assertEqual(
            engine_factory.options["connect_args"],
            {
                "timeout": 8,
                "command_timeout": 45,
                "server_settings": {
                    "application_name": "aiae-tests",
                    "aiae.workspace_key": "test-workspace",
                },
            },
        )

    async def test_connection_check_has_a_timeout(self) -> None:
        manager = DatabaseManager(
            make_config(POSTGRES_CONNECT_TIMEOUT_SECONDS=0.01),
            engine_factory=FakeEngineFactory(FakeEngine(FakeConnection(delay=0.05))),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()

        with self.assertRaisesRegex(TimeoutError, "timed out"):
            await manager.check_connection()

    async def test_connection_check_rejects_stale_schema(self) -> None:
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(
                FakeEngine(FakeConnection(schema_heads=["20261027_12"]))
            ),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()

        with self.assertRaisesRegex(RuntimeError, "schema is incompatible"):
            await manager.check_connection()

    async def test_failed_session_rolls_back_and_closes(self) -> None:
        session_builder = FakeSessionFactoryBuilder()
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(),
            session_factory=session_builder,
        )
        await manager.connect()

        with self.assertRaisesRegex(ValueError, "request failed"):
            async with manager.session():
                raise ValueError("request failed")

        session = session_builder.factory.sessions[0]
        self.assertEqual(session.rollback_count, 1)
        self.assertEqual(session.close_count, 1)

    async def test_pool_status_reports_runtime_usage(self) -> None:
        manager = DatabaseManager(
            make_config(),
            engine_factory=FakeEngineFactory(),
            session_factory=FakeSessionFactoryBuilder(),
        )
        await manager.connect()

        status = manager.pool_status

        self.assertTrue(status.initialized)
        self.assertEqual(status.size, 5)
        self.assertEqual(status.checked_in, 3)
        self.assertEqual(status.checked_out, 2)
        self.assertEqual(status.overflow, 1)


if __name__ == "__main__":
    unittest.main()
