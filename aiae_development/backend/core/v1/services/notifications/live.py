"""Signal a recipient's open browser streams when notification data changes.

One PostgreSQL listener per API process wakes local subscribers. The browser
then reads the inbox through the authenticated notification API.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from uuid import UUID

import asyncpg
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database_config import db_config

CHANNEL = "aiae_notifications_changed"
logger = logging.getLogger(__name__)


def recipient_key(workspace_id: UUID, user_id: UUID) -> str:
    """Identify a user's notification stream within one workspace."""
    return f"{workspace_id}:{user_id}"


async def signal_recipient(
    session: AsyncSession, workspace_id: UUID, user_id: UUID
) -> None:
    """Postgres delivers this only if the current notification transaction commits."""
    await session.execute(
        select(func.pg_notify(CHANNEL, recipient_key(workspace_id, user_id)))
    )


class NotificationSignals:
    """Use one Postgres listener per API process, not one per browser connection."""

    def __init__(self) -> None:
        """Track local browser subscriptions by recipient."""
        self._subscribers: dict[str, set[asyncio.Event]] = defaultdict(set)

    @contextmanager
    def subscribe(self, key: str) -> Iterator[asyncio.Event]:
        """Register a wake-up event for the lifetime of one browser connection."""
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
        """Wake local subscribers for the recipient in the PostgreSQL message."""
        for changed in self._subscribers.get(key, ()):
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
                await connection.add_listener(CHANNEL, self.received)
                for listeners in self._subscribers.values():
                    for changed in listeners:
                        changed.set()
                await disconnected.wait()
            except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                logger.warning("Notification listener unavailable; will reconnect.")
            finally:
                if connection is not None and not connection.is_closed():
                    try:
                        await connection.close(timeout=5)
                    except OSError, asyncpg.PostgresError, asyncpg.InterfaceError:
                        connection.terminate()
            await asyncio.sleep(5)

    async def stream(self, key: str, *, duration: float = 300) -> AsyncIterator[str]:
        """Only send refresh signals. The existing API authorizes every inbox read."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + duration
        with self.subscribe(key) as changed:
            yield "retry: 3000\nevent: notifications-changed\ndata: {}\n\n"
            while (remaining := deadline - loop.time()) > 0:
                try:
                    await asyncio.wait_for(changed.wait(), timeout=min(15, remaining))
                except TimeoutError:
                    if loop.time() < deadline:
                        yield ": keepalive\n\n"
                else:
                    changed.clear()
                    yield "event: notifications-changed\ndata: {}\n\n"


signals = NotificationSignals()
