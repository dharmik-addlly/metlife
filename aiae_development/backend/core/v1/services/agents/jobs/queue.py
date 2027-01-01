"""Claim and renew durable agent runs with PostgreSQL worker leases.

Workers use row locking to acquire one queued or abandoned run. Renewable leases allow
another process to recover work after a crash without imposing a workflow deadline.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import ColumnElement, case, false, func, or_, select, tuple_, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.orm.util import AliasedClass

from core.v1.services.agents.claim import Claim, current_claim
from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.agents.jobs.store import AgentRunStore
from model.database.v1 import AgentRun, System, SystemVersion


async def _reconcile_abandoned(session: AsyncSession, run: AgentRun) -> bool:
    """Release the run for a later poll if its former owner is still saving."""
    try:
        if run.cancel_requested_at is not None:
            await AgentRunStore.finish_cancelled(session, run)
        else:
            await AgentRunStore.interrupt_executions(session, run)
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) != "55P03":  # lock_not_available
            raise
        await session.rollback()
        return False
    return True


def _eligible(
    run: type[AgentRun] | AliasedClass[AgentRun],
    now: datetime,
    pending_context: ColumnElement[bool],
) -> ColumnElement[bool]:
    """Match claimable commands, including eligible recovery of abandoned work."""
    return or_(
        (run.status == "queued")
        & or_(
            run.lease_expires_at.is_(None),
            run.lease_expires_at <= now,
        ),
        (run.status == "running")
        & run.cancel_requested_at.is_(None)
        & (run.lease_expires_at < now),
    ) & or_(
        run.action != "refresh_context",
        run.status == "running",
        ~pending_context,
    )


def _owns_attempt(run_id: UUID, worker_id: str) -> ColumnElement[bool]:
    """Fence heartbeat and cancellation reads to the same exact worker attempt."""
    claim = current_claim.get()
    if claim and claim[:2] != (run_id, worker_id):
        return false()
    owned = (
        (AgentRun.id == run_id)
        & (AgentRun.status == "running")
        & (AgentRun.lease_owner == worker_id)
    )
    return owned & (AgentRun.attempt_count == claim[2]) if claim else owned


class AgentRunQueue:
    """Provide queue claiming and renewable ownership operations."""

    @staticmethod
    async def claim(
        session: AsyncSession,
        worker_id: str,
        lease_seconds: int,
        *,
        chat_only: bool | None = None,
    ) -> AgentRun | None:
        """Claim the oldest ready or abandoned run in the selected lane."""
        now = datetime.now(UTC)
        candidates = (
            select(AgentRun)
            .order_by(AgentRun.updated_at, AgentRun.created_at, AgentRun.id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
            .limit(1)
        )
        if chat_only is not None:
            candidates = candidates.where(
                AgentRun.action == "chat" if chat_only else AgentRun.action != "chat"
            )
        for _ in range(4):
            abandoned_cancellation = await session.scalar(
                candidates.where(
                    AgentRun.status == "running",
                    AgentRun.cancel_requested_at.is_not(None),
                    AgentRun.lease_expires_at.is_not(None),
                    AgentRun.lease_expires_at < now,
                )
            )
            if abandoned_cancellation is None:
                break
            await _reconcile_abandoned(session, abandoned_cancellation)
            now = datetime.now(UTC)
        else:
            return None
        sibling = aliased(AgentRun)
        prior_work = (
            select(sibling.id)
            .where(
                sibling.system_id == AgentRun.system_id,
                sibling.system_version_id == AgentRun.system_version_id,
                sibling.id != AgentRun.id,
                sibling.action != "chat",
                sibling.status == "running",
                sibling.lease_expires_at >= now,
            )
            .exists()
        )
        pending_context = (
            select(System.id)
            .where(
                System.id == AgentRun.system_id,
                System.working_version_id == AgentRun.system_version_id,
                System.current_stage.in_(("intake", "context")),
            )
            .correlate(AgentRun)
            .exists()
        )
        # Compare ready siblings before SKIP LOCKED. A second claim must skip the
        # version when its first command is locked by a claim that has yet to commit.
        # Refresh commands remain behind foreground work even if queued earlier.
        predecessor = (
            select(sibling.id)
            .where(
                sibling.system_id == AgentRun.system_id,
                sibling.system_version_id == AgentRun.system_version_id,
                sibling.action != "chat",
                _eligible(sibling, now, pending_context),
                tuple_(
                    case((sibling.action == "refresh_context", 1), else_=0),
                    sibling.updated_at,
                    sibling.created_at,
                    sibling.id,
                )
                < tuple_(
                    case((AgentRun.action == "refresh_context", 1), else_=0),
                    AgentRun.updated_at,
                    AgentRun.created_at,
                    AgentRun.id,
                ),
            )
            .exists()
        )
        # Project chat shares one checkpoint across stages and reviewers.
        # The earlier turn owns its place even during retry backoff. Otherwise
        # two workers can start sibling turns when the delay expires mid-claim.
        if chat_only is not False:
            chat_predecessor = (
                select(sibling.id)
                .where(
                    sibling.system_id == AgentRun.system_id,
                    sibling.conversation_id == AgentRun.conversation_id,
                    sibling.id != AgentRun.id,
                    sibling.action == "chat",
                    or_(
                        (sibling.status == "running")
                        & (sibling.lease_expires_at >= now),
                        sibling.status.in_(("queued", "running"))
                        & (
                            tuple_(sibling.created_at, sibling.id)
                            < tuple_(AgentRun.created_at, AgentRun.id)
                        ),
                    ),
                )
                .exists()
            )
            candidates = candidates.where(
                or_(AgentRun.action != "chat", ~chat_predecessor)
            )
        # A delayed sibling can become eligible between two workers' snapshots.
        # Serialize the short claim transaction per version, skipping busy projects.
        if chat_only is not True:
            candidates = candidates.join(
                SystemVersion, SystemVersion.id == AgentRun.system_version_id
            ).with_for_update(skip_locked=True, key_share=True)
        run = await session.scalar(
            candidates.where(
                or_(AgentRun.action == "chat", ~prior_work & ~predecessor),
                _eligible(AgentRun, now, pending_context),
            )
        )
        # Recheck under a fresh READ COMMITTED snapshot in case the previous
        # claim committed between this statement starting and locking the version.
        if run is None or (
            run.action != "chat"
            and await session.scalar(
                select(AgentRun.id).where(AgentRun.id == run.id, prior_work)
            )
            is not None
        ):
            await session.rollback()
            return None
        recovered = run.status == "running"
        if recovered and not await _reconcile_abandoned(session, run):
            return None
        recovering_build = (
            recovered
            and run.conversation_id is not None
            and is_build_execution(run)
            and (run.current_stage == "build" or run.action == "decide_build")
        )
        now = datetime.now(UTC)
        run.status = "running"
        run.attempt_count += 1
        run.lease_owner = worker_id
        run.lease_expires_at = now + timedelta(seconds=lease_seconds)
        run.started_at = run.started_at or now
        run.completed_at = None
        await AgentRunStore.append(
            session,
            run,
            "agent_run_recovered" if recovered else "agent_run_started",
            {
                "system_id": str(run.system_id),
                "run_id": str(run.id),
                "status": "running",
                "message": "Resuming your request" if recovered else "Work has started",
                **({"step": "build_resumed"} if recovering_build else {}),
            },
        )
        await session.commit()
        return run

    @staticmethod
    async def renew(
        session: AsyncSession,
        run_id: UUID,
        worker_id: str,
        lease_seconds: int,
    ) -> bool:
        """Renew ownership only while the same worker still owns a running run."""
        expiry = await session.scalar(
            select(AgentRun.lease_expires_at)
            .where(
                _owns_attempt(run_id, worker_id), AgentRun.cancel_requested_at.is_(None)
            )
            .with_for_update()
        )
        # A publisher may hold the row until after expiry. Check the time only
        # once this transaction has acquired the lock, just like require_claim.
        now = datetime.now(UTC)
        if expiry is None or expiry <= now:
            await session.commit()
            return False
        await session.execute(
            update(AgentRun)
            .where(AgentRun.id == run_id)
            .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
        )
        await session.commit()
        return True

    @staticmethod
    async def release(session: AsyncSession, claim: Claim) -> None:
        """Allow immediate recovery after a graceful shutdown has drained work."""
        run_id, worker_id, attempt = claim
        released = await session.scalar(
            update(AgentRun)
            .where(
                AgentRun.id == run_id,
                AgentRun.status == "running",
                AgentRun.lease_owner == worker_id,
                AgentRun.attempt_count == attempt,
            )
            .values(
                lease_expires_at=func.least(
                    AgentRun.lease_expires_at, datetime.now(UTC)
                )
            )
            .returning(AgentRun)
            .execution_options(populate_existing=True, synchronize_session=False)
        )
        # The detached claim may lack the conversation bound during execution.
        # Only a successful, fenced release may settle its unfinished rows.
        if released is not None:
            await AgentRunStore.interrupt_executions(
                session, released, cancelled=released.cancel_requested_at is not None
            )
        await session.commit()

    @staticmethod
    async def cancellation_requested(
        session: AsyncSession,
        run_id: UUID,
        worker_id: str,
    ) -> bool:
        """Report whether this worker still owns a requested cancellation."""
        value = await session.scalar(
            select(AgentRun.cancel_requested_at).where(_owns_attempt(run_id, worker_id))
        )
        await session.rollback()
        return value is not None
