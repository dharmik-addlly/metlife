import asyncio
import os
import unittest

os.environ.setdefault("POSTGRES_PASSWORD", "test-password")

from config.v1.database import DatabaseManager
from config.v1.database_config import DatabaseConfig


class FakePool:
    def size(self) -> int:
        return 5

    def checkedin(self) -> int:
        return 3

    def checkedout(self) -> int:
        return 2

    def overflow(self) -> int:
        return 1


class FakeConnection:
    def __init__(self, database_name: str = "AIAE", delay: float = 0) -> None:
        self.database_name = database_name
        self.delay = delay

    async def scalar(self, _statement) -> str:
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.database_name


class FakeConnectionContext:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeConnection:
        return self.connection

    async def __aexit__(self, *_args) -> None:
        return None


class FakeEngine:
    def __init__(self, connection: FakeConnection | None = None) -> None:
        self.connection = connection or FakeConnection()
        self.dispose_count = 0
        self.pool = FakePool()

    def connect(self) -> FakeConnectionContext:
        return FakeConnectionContext(self.connection)

    async def dispose(self) -> None:
        self.dispose_count += 1


class FakeEngineFactory:
    def __init__(self, engine: FakeEngine | None = None) -> None:
        self.engine = engine or FakeEngine()
        self.call_count = 0
        self.url = None
        self.options = {}

    def __call__(self, url, **options) -> FakeEngine:
        self.call_count += 1
        self.url = url
        self.options = options
        return self.engine


class FakeSession:
    def __init__(self) -> None:
        self.rollback_count = 0
        self.close_count = 0

    async def rollback(self) -> None:
        self.rollback_count += 1

    async def close(self) -> None:
        self.close_count += 1


class FakeSessionFactory:
    def __init__(self) -> None:
        self.sessions: list[FakeSession] = []

    def __call__(self) -> FakeSession:
        session = FakeSession()
        self.sessions.append(session)
        return session


class FakeSessionFactoryBuilder:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.factory = FakeSessionFactory()

    def __call__(self, **_options) -> FakeSessionFactory:
        if self.error:
            raise self.error
        return self.factory


def make_config(**overrides) -> DatabaseConfig:
    values = {
        "POSTGRES_DB_NAME": "AIAE",
        "POSTGRES_HOST": "127.0.0.1",
        "POSTGRES_PORT": 5432,
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "secret",
        "_env_file": None,
    }
    values.update(overrides)
    return DatabaseConfig(**values)


class DatabaseConfigTests(unittest.TestCase):
    def test_builds_postgresql_asyncpg_url(self) -> None:
        url = make_config().get_database_url().render_as_string(hide_password=False)

        self.assertEqual(
            url,
            "postgresql+asyncpg://postgres:secret@127.0.0.1:5432/AIAE",
        )

    def test_builds_psycopg_checkpoint_connection_string(self) -> None:
        connection_string = make_config().get_psycopg_connection_string()

        self.assertEqual(
            connection_string,
            "postgresql://postgres:secret@127.0.0.1:5432/AIAE",
        )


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
                "server_settings": {"application_name": "aiae-tests"},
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

    async def test_session_requires_an_initialized_engine(self) -> None:
        manager = DatabaseManager(make_config())

        with self.assertRaisesRegex(RuntimeError, "not initialized"):
            async with manager.session():
                pass


if __name__ == "__main__":
    unittest.main()
