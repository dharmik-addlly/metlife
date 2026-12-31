"""Serialize graph executions that share a conversation checkpoint.

A PostgreSQL session lock spans preparation and streaming, so concurrent API and
worker requests cannot write the same graph thread at once.
"""

from uuid import UUID

import asyncpg

from config.v1.database_config import db_config
from utils.v1.errors import ConversationBusyError


class ConversationExecutionLock:
    """Hold one PostgreSQL session lock for the lifetime of a graph stream."""

    def __init__(self, conversation_id: UUID) -> None:
        """Bind the lock to one collision-resistant conversation identity."""
        self._key = int.from_bytes(conversation_id.bytes[:8], "big", signed=True)
        self._connection: asyncpg.Connection | None = None

    async def acquire(self) -> None:
        """Reject a simultaneous execution before either changes checkpoint state."""
        connect_args = dict(db_config.asyncpg_connect_args)
        server_settings = dict(connect_args.get("server_settings") or {})
        server_settings.update(
            {
                "application_name": f"{db_config.POSTGRES_APPLICATION_NAME}-lock",
                # Reclaim locks quickly if a worker dies without closing TCP.
                "tcp_keepalives_idle": "30",
                "tcp_keepalives_interval": "10",
                "tcp_keepalives_count": "3",
            }
        )
        connect_args["server_settings"] = server_settings
        connection = await asyncpg.connect(
            db_config.get_psycopg_connection_string(),
            **connect_args,
        )
        try:
            acquired = await connection.fetchval(
                "SELECT pg_try_advisory_lock($1)", self._key
            )
            if not acquired:
                raise ConversationBusyError(
                    "This conversation is already being processed."
                )
            self._connection = connection
        except BaseException:
            try:
                await connection.close(timeout=5)
            except BaseException:
                connection.terminate()
            raise

    async def release(self) -> None:
        """Release the lock and discard a connection if unlocking fails."""
        connection, self._connection = self._connection, None
        if connection is None:
            return
        try:
            await connection.fetchval("SELECT pg_advisory_unlock($1)", self._key)
        except BaseException:
            connection.terminate()
            raise
        else:
            try:
                await connection.close(timeout=5)
            except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                connection.terminate()
            except BaseException:
                connection.terminate()
                raise
