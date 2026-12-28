"""Signal a recipient's open browser streams when notification data changes.

One PostgreSQL listener per API process wakes local subscribers. The browser
then reads the inbox through the authenticated notification API.
"""

import asyncio
from collections.abc import AsyncIterator
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from utils.v1.connections.signals import PostgresSignals

CHANNEL = "aiae_notifications_changed"
_READY = "event: notifications-ready\ndata: {}\n\n"
_OFFLINE = "event: notifications-offline\ndata: {}\n\n"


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


class NotificationSignals(PostgresSignals):
    """Share one API listener for inbox refreshes and durable run cursors."""

    def __init__(self) -> None:
        """Use the existing channel with disjoint inbox and run keys."""
        super().__init__(CHANNEL)

    async def stream(self, key: str, *, duration: float = 300) -> AsyncIterator[str]:
        """Report listener health separately from recipient-specific refresh hints."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + duration
        with self.subscribe(key) as changed:
            connected = self.connected
            yield "retry: 3000\n" + (_READY if connected else _OFFLINE)
            while (remaining := deadline - loop.time()) > 0:
                try:
                    await asyncio.wait_for(changed.wait(), timeout=min(15, remaining))
                except TimeoutError:
                    if loop.time() < deadline:
                        yield ": keepalive\n\n"
                else:
                    changed.clear()
                    if connected != self.connected:
                        connected = self.connected
                        yield _READY if connected else _OFFLINE
                    elif connected:
                        # A rapid disconnect/reconnect can coalesce into one wakeup.
                        yield "event: notifications-changed\ndata: {}\n\n"
                    else:
                        # Failed listener retries can wake us before the idle timeout.
                        yield ": keepalive\n\n"


signals = NotificationSignals()
