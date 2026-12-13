"""Manage database startup, sessions, rollback, status, and shutdown.

Services remain responsible for committing successful changes.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.v1.database_config import DatabaseConfig, db_config
from config.v1.foundation_config import foundation_config
from utils.v1.connections.schema import (
    verify_rls_runtime,
    verify_schema_compatibility,
)
from utils.v1.connections.state import DatabaseState, PoolStatus
from utils.v1.constant import DEFAULT_ENVIRONMENT

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manage one worker's engine, readiness, sessions, and shutdown."""

    def __init__(
        self,
        config: DatabaseConfig,
        *,
        engine_factory: Callable[..., AsyncEngine] = create_async_engine,
        session_factory: Callable[
            ..., async_sessionmaker[AsyncSession]
        ] = async_sessionmaker,
    ) -> None:
        """Initialize the database manager with its required dependencies."""
        self._config = config
        self._engine_factory = engine_factory
        self._session_factory_builder = session_factory
        self._lifecycle_lock = asyncio.Lock()
        self._lifecycle_changed = asyncio.Condition(self._lifecycle_lock)
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None
        self._state = DatabaseState.DISCONNECTED
        self._active_sessions = 0

    @property
    def state(self) -> DatabaseState:
        """Return the current database lifecycle state."""
        return self._state

    @property
    def is_initialized(self) -> bool:
        """Return whether the manager is ready to create sessions."""
        return self._state is DatabaseState.READY

    @property
    def pool_status(self) -> PoolStatus:
        """Return current pool capacity, usage, and session counts."""
        return PoolStatus.capture(self._engine, self._state, self._active_sessions)

    async def connect(self) -> None:
        """Create the engine and session factory once for this worker."""
        async with self._lifecycle_changed:
            if self._state is DatabaseState.READY:
                return
            if self._state is not DatabaseState.DISCONNECTED:
                raise RuntimeError(f"Database cannot start while {self._state.value}.")
            self._state = DatabaseState.STARTING
            engine: AsyncEngine | None = None
            try:
                engine = self._engine_factory(
                    self._config.get_database_url(),
                    pool_pre_ping=True,
                    pool_size=self._config.POSTGRES_POOL_SIZE,
                    max_overflow=self._config.POSTGRES_MAX_OVERFLOW,
                    pool_timeout=self._config.POSTGRES_POOL_TIMEOUT_SECONDS,
                    pool_recycle=self._config.POSTGRES_POOL_RECYCLE_SECONDS,
                    connect_args=self._config.asyncpg_connect_args,
                )
                factory = self._session_factory_builder(
                    bind=engine,
                    class_=AsyncSession,
                    autoflush=False,
                    expire_on_commit=False,
                )
            except BaseException:
                if engine is not None:
                    self._engine = engine
                    try:
                        async with asyncio.timeout(
                            self._config.POSTGRES_SHUTDOWN_TIMEOUT_SECONDS
                        ):
                            await engine.dispose()
                    except BaseException:
                        self._state = DatabaseState.FAILED
                        logger.exception("Partial engine disposal failed.")
                    else:
                        self._engine = None
                        self._state = DatabaseState.DISCONNECTED
                else:
                    self._state = DatabaseState.DISCONNECTED
                self._lifecycle_changed.notify_all()
                raise
            self._engine, self._session_factory = engine, factory
            self._state = DatabaseState.READY
            self._lifecycle_changed.notify_all()
            logger.info(
                "PostgreSQL engine initialized: pool_ceiling_per_process=%d.",
                self._config.max_pool_connections_per_process,
            )

    async def check_connection(self) -> None:
        """Check database identity, connectivity, and migration version."""
        async with self._lifecycle_lock:
            engine = self._engine
            if self._state is not DatabaseState.READY or engine is None:
                raise RuntimeError("Database is not ready.")
            timeout = self._config.POSTGRES_CONNECT_TIMEOUT_SECONDS
            try:
                async with asyncio.timeout(timeout), engine.connect() as connection:
                    name = await connection.scalar(text("SELECT current_database()"))
                    if name != self._config.POSTGRES_DB_NAME:
                        raise RuntimeError(
                            f"Connected to {name!r}; expected "
                            f"{self._config.POSTGRES_DB_NAME!r}."
                        )
                    await verify_schema_compatibility(connection)
                    if foundation_config.APP_ENVIRONMENT != DEFAULT_ENVIRONMENT:
                        await verify_rls_runtime(connection)
            except TimeoutError as error:
                raise TimeoutError(
                    f"PostgreSQL startup check timed out after {timeout:g} seconds."
                ) from error
        logger.info("PostgreSQL connectivity and schema checks passed.")

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Give a service one session and clean it up after use.

        Services commit successful changes. If service work fails, this method
        rolls it back, closes the session, and preserves the original error.
        """
        async with self._lifecycle_changed:
            if self._state is not DatabaseState.READY or self._session_factory is None:
                raise RuntimeError(
                    f"Database is not initialized or accepting sessions: {self._state}."
                )
            session = self._session_factory()
            self._active_sessions += 1
        body_error: BaseException | None = None
        try:
            yield session
        except BaseException as error:
            body_error = error
            try:
                await session.rollback()
            except BaseException:
                logger.exception("Database session rollback failed.")
            raise
        finally:
            try:
                await session.close()
            except BaseException:
                if body_error is None:
                    raise
                logger.exception("Database session close failed.")
            finally:
                async with self._lifecycle_changed:
                    self._active_sessions -= 1
                    self._lifecycle_changed.notify_all()

    async def disconnect(self) -> None:
        """Stop new sessions, wait for active work, and close the pool."""
        async with self._lifecycle_changed:
            while self._state is DatabaseState.STOPPING:
                await self._lifecycle_changed.wait()
            if self._state is DatabaseState.DISCONNECTED:
                return
            if self._engine is None:
                self._state = DatabaseState.DISCONNECTED
                return
            self._state = DatabaseState.STOPPING
            self._lifecycle_changed.notify_all()
            try:
                async with asyncio.timeout(
                    self._config.POSTGRES_SHUTDOWN_TIMEOUT_SECONDS
                ):
                    await self._lifecycle_changed.wait_for(
                        lambda: self._active_sessions == 0
                    )
                    await self._engine.dispose()
            except BaseException:
                self._state = DatabaseState.FAILED
                self._lifecycle_changed.notify_all()
                raise
            self._engine = None
            self._session_factory = None
            self._state = DatabaseState.DISCONNECTED
            self._lifecycle_changed.notify_all()
            logger.info("PostgreSQL connection pool disposed.")


database = DatabaseManager(db_config)
