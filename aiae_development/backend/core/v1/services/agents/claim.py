"""Fence durable worker publications with the exact owner and attempt.

Workers propagate the claim to short transactions that publish native
checkpoints or artifacts. The database lease remains authoritative.
"""

from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import AgentRun
from utils.v1.errors import ConflictError

type Claim = tuple[UUID, str, int]
current_claim: ContextVar[Claim | None] = ContextVar("current_claim", default=None)


async def require_claim(session: AsyncSession, claim: Claim, system_id: UUID) -> None:
    """Lock only for the final transaction, after any model or sandbox work."""
    run_id, owner, attempt = claim
    expiry = await session.scalar(
        select(AgentRun.lease_expires_at)
        .where(
            AgentRun.id == run_id,
            AgentRun.system_id == system_id,
            AgentRun.status == "running",
            AgentRun.lease_owner == owner,
            AgentRun.attempt_count == attempt,
            AgentRun.cancel_requested_at.is_(None),
        )
        .with_for_update()
    )
    if expiry is None or expiry <= datetime.now(UTC):
        raise ConflictError("This run no longer owns the generation step.")
