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

    async def stream(self, key: str, *, duration: float = 30) -> AsyncIterator[str]:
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
