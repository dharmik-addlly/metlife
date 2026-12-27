"""Coalesce PostgreSQL commit hints while keeping durable state authoritative."""

import asyncio
import hashlib
import logging
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import asyncpg

from config.v1.database_config import db_config

logger = logging.getLogger(__name__)


def run_key(run_id: UUID) -> str:
    """Match the opaque routing key emitted by the agent run trigger."""
    return "run:" + hashlib.sha256(run_id.bytes).hexdigest()


def code_key(run_id: UUID) -> str:
    """Keep code change readers distinct from agent run subscribers."""
    return "code:" + hashlib.sha256(run_id.bytes).hexdigest()


class PostgresSignals:
    """Share one reconnecting PostgreSQL listener among local subscribers."""

    def __init__(self, channel: str) -> None:
        """Register independent local subscribers on a single channel."""
        self.channel = channel
        self.connected = False
        self._subscribers: dict[str, set[asyncio.Event]] = defaultdict(set)

    @contextmanager
    def subscribe(self, key: str) -> Iterator[asyncio.Event]:
        """Register a wake-up event for the lifetime of one consumer."""
        changed = asyncio.Event()
        self._subscribers[key].add(changed)
        try:
            yield changed
        finally:
            subscribers = self._subscribers[key]
            subscribers.discard(changed)
            if not subscribers:
                del self._subscribers[key]

    def received(
        self, _connection: asyncpg.Connection, _pid: int, _channel: str, key: str
    ) -> None:
        """Wake local subscribers for the routing key in the PostgreSQL message."""
        for changed in self._subscribers.get(key, ()):
            changed.set()

    def _wake_all(self) -> None:
        """Recheck durable state across both edges of a connection outage."""
        for listeners in self._subscribers.values():
            for changed in listeners:
                changed.set()

    async def listen(self) -> None:
        """Reconnect after a database disconnect and refresh waiting clients."""
        while True:
            connection = None
            try:
                disconnected = asyncio.Event()
                connection = await asyncpg.connect(
                    db_config.get_psycopg_connection_string(),
                    **db_config.asyncpg_connect_args,
                )
                connection.add_termination_listener(
                    lambda _, stopped=disconnected: stopped.set()
                )
                await connection.add_listener(self.channel, self.received)
                self.connected = True
                self._wake_all()
                await disconnected.wait()
            except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                logger.warning("Postgres listener unavailable. Reconnecting.")
            finally:
                self.connected = False
                self._wake_all()
                if connection is not None and not connection.is_closed():
                    try:
                        await connection.close(timeout=5)
                    except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                        connection.terminate()
            await asyncio.sleep(5)
