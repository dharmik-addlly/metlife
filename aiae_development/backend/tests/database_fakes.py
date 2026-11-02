import asyncio

from config.v1.database_config import DatabaseConfig


class FakeScalarResult:
    def __init__(self, values: list[str]) -> None:
        self.values = values

    def all(self) -> list[str]:
        return self.values


class FakeResult:
    def __init__(self, values: list[str]) -> None:
        self.values = values

    def scalars(self) -> FakeScalarResult:
        return FakeScalarResult(self.values)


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
    def __init__(
        self,
        database_name: str = "AIAE",
        delay: float = 0,
        schema_heads: list[str] | None = None,
    ) -> None:
        self.database_name = database_name
        self.delay = delay
        self.schema_heads = schema_heads or ["20261102_15"]

    async def scalar(self, _statement) -> str:
        if self.delay:
            await asyncio.sleep(self.delay)
        return self.database_name

    async def execute(self, _statement) -> FakeResult:
        return FakeResult(self.schema_heads)


class FakeConnectionContext:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    async def __aenter__(self) -> FakeConnection:
        return self.connection

    async def __aexit__(self, *_args) -> None:
        return None


class FakeEngine:
    def __init__(
        self,
        connection: FakeConnection | None = None,
        dispose_error: Exception | None = None,
    ) -> None:
        self.connection = connection or FakeConnection()
        self.dispose_error = dispose_error
        self.dispose_count = 0
        self.pool = FakePool()

    def connect(self) -> FakeConnectionContext:
        return FakeConnectionContext(self.connection)

    async def dispose(self) -> None:
        self.dispose_count += 1
        if self.dispose_error is not None:
            raise self.dispose_error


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
