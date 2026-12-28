"""Store lifecycle reservations under a version row lock and the current worker claim.

Concurrent stages share one ledger. Only successful transactions publish changes.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.claim import current_claim, require_claim
from model.database.v1 import LifecycleBudget


@asynccontextmanager
async def locked_budget(
    session_factory: Callable[[], AsyncSession],
    system_id: UUID,
    version_id: UUID,
    initial: Callable[[float], dict],
) -> AsyncIterator[tuple[LifecycleBudget, datetime]]:
    """Keep row acquisition and commit inside the same short transaction."""
    async with session_factory() as session:
        if claim := current_claim.get():
            await require_claim(session, claim, system_id)
        row = await session.get(LifecycleBudget, version_id, with_for_update=True)
        if row is None:
            started = await session.scalar(select(func.clock_timestamp()))
            await session.execute(
                insert(LifecycleBudget)
                .values(
                    system_version_id=version_id,
                    body=initial(started.timestamp()),
                )
                .on_conflict_do_nothing()
            )
            row = await session.get(LifecycleBudget, version_id, with_for_update=True)
        now = await session.scalar(select(func.clock_timestamp()))
        if row is None:
            raise RuntimeError("Missing lifecycle ledger after reservation")
        yield row, now
        await session.commit()
