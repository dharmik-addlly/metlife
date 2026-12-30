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
from model.database.v1 import AgentRun, Execution, LifecycleBudget

type StageInterval = tuple[str, str | None, datetime, datetime | None, str | None]


async def stage_intervals(
    session: AsyncSession,
    system: UUID,
    version: UUID,
    stages: frozenset[str],
) -> list[StageInterval]:
    """Read just the foreground stage intervals for one benchmark version."""
    # Another authorized thread may already be assessing a decision. Restrict
    # open time to its owner's lease, never the age of an orphaned execution.
    active_until = (
        select(
            func.max(func.least(AgentRun.lease_expires_at, func.statement_timestamp()))
        )
        .where(
            AgentRun.system_id == Execution.system_id,
            AgentRun.system_version_id == Execution.system_version_id,
            AgentRun.correlation_id == Execution.correlation_id,
            AgentRun.status == "running",
            AgentRun.lease_expires_at.is_not(None),
        )
        .correlate(Execution)
        .scalar_subquery()
    )
    rows = await session.execute(
        select(
            Execution.run_type,
            Execution.prompt_version,
            Execution.started_at,
            func.coalesce(Execution.completed_at, active_until),
            Execution.step_key,
        )
        .where(
            Execution.system_id == system,
            Execution.system_version_id == version,
            Execution.run_type.in_(stages),
        )
        .order_by(Execution.started_at, Execution.id)
    )
    return [tuple(row) for row in rows]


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
