"""Production-grade asynchronous PostgreSQL database management.

This module owns the lazy SQLAlchemy async engine, connection pool, session
factory, startup connectivity check, and graceful shutdown disposal.
"""

import asyncio
import logging
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from config.v1.database_config import DatabaseConfig, db_config

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PoolStatus:
    """Point-in-time SQLAlchemy connection-pool usage."""

    initialized: bool
    size: int = 0
    checked_in: int = 0
    checked_out: int = 0
    overflow: int = 0


class DatabaseManager:
    """Manage the application's asynchronous PostgreSQL lifecycle."""

    def __init__(
        self,
        config: DatabaseConfig,
        *,
        engine_factory: Callable[..., AsyncEngine] = create_async_engine,
        session_factory: Callable[
            ..., async_sessionmaker[AsyncSession]
        ] = async_sessionmaker,
    ) -> None:
        self._config = config
        self._engine_factory = engine_factory
        self._session_factory_builder = session_factory
        self._lifecycle_lock = asyncio.Lock()
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    @property
    def is_initialized(self) -> bool:
        """Return whether the engine and connection pool are initialized."""
        return self._engine is not None

    @property
    def pool_status(self) -> PoolStatus:
        """Return an observable snapshot of pool utilization."""
        engine = self._engine
        if engine is None:
            return PoolStatus(initialized=False)

        pool = engine.pool
        return PoolStatus(
            initialized=True,
            size=pool.size(),
            checked_in=pool.checkedin(),
            checked_out=pool.checkedout(),
            overflow=pool.overflow(),
        )

    async def connect(self) -> None:
        """Initialize exactly one engine and session factory concurrently."""
        async with self._lifecycle_lock:
            if self._engine is not None:
                logger.debug("Database engine is already initialized.")
                return

            engine = self._engine_factory(
                self._config.get_database_url(),
                pool_pre_ping=True,
                pool_size=self._config.POSTGRES_POOL_SIZE,
                max_overflow=self._config.POSTGRES_MAX_OVERFLOW,
                pool_timeout=self._config.POSTGRES_POOL_TIMEOUT_SECONDS,
                pool_recycle=self._config.POSTGRES_POOL_RECYCLE_SECONDS,
                connect_args={
                    "timeout": self._config.POSTGRES_CONNECT_TIMEOUT_SECONDS,
                    "command_timeout": self._config.POSTGRES_COMMAND_TIMEOUT_SECONDS,
                    "server_settings": {
                        "application_name": self._config.POSTGRES_APPLICATION_NAME
                    },
                },
            )

            try:
                session_factory = self._session_factory_builder(
                    bind=engine,
                    class_=AsyncSession,
                    autoflush=False,
                    expire_on_commit=False,
                )
            except BaseException:
                await engine.dispose()
                raise

            self._engine = engine
            self._session_factory = session_factory
            logger.info("PostgreSQL async database engine initialized.")

    async def check_connection(self) -> None:
        """Verify PostgreSQL connectivity and the configured database name."""
        async with self._lifecycle_lock:
            engine = self._engine
            if engine is None:
                raise RuntimeError(
                    "Database engine is not initialized. "
                    "Call connect() before check_connection()."
                )

            timeout_seconds = self._config.POSTGRES_CONNECT_TIMEOUT_SECONDS
            try:
                async with asyncio.timeout(timeout_seconds):
                    async with engine.connect() as connection:
                        database_name = await connection.scalar(
                            text("SELECT current_database()")
                        )
            except TimeoutError as error:
                raise TimeoutError(
                    "PostgreSQL connection check timed out after "
                    f"{timeout_seconds:g} seconds."
                ) from error

        expected_database = self._config.POSTGRES_DB_NAME
        if database_name != expected_database:
            raise RuntimeError(
                f"Connected to database {database_name!r}, "
                f"but expected {expected_database!r}."
            )

        logger.info("PostgreSQL connectivity check passed: database=%s", database_name)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a request session with rollback and close guarantees."""
        session_factory = self._session_factory
        if session_factory is None:
            raise RuntimeError(
                "Database engine is not initialized. "
                "Call connect() before creating sessions."
            )

        session = session_factory()
        try:
            yield session
        except BaseException:
            await session.rollback()
            raise
        finally:
            await session.close()

    async def disconnect(self) -> None:
        """Dispose pooled connections and reset the manager safely."""
        async with self._lifecycle_lock:
            engine = self._engine
            self._engine = None
            self._session_factory = None

            if engine is None:
                logger.debug("Database engine was not initialized.")
                return

            await engine.dispose()
            logger.info("PostgreSQL connection pool disposed.")


database = DatabaseManager(db_config)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Yield one automatically closed AsyncSession per FastAPI request."""
    async with database.session() as session:
        yield session
