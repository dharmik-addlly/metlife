"""Claim and renew durable agent runs with PostgreSQL worker leases.

Workers use row locking to acquire one queued or abandoned run. Renewable leases allow
another process to recover work after a crash without imposing a workflow deadline.
"""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.agents.jobs.store import AgentRunStore
from model.database.v1 import AgentRun, System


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
            .limit(1)
        )
        if chat_only is not None:
            candidates = candidates.where(
                AgentRun.action == "chat" if chat_only else AgentRun.action != "chat"
            )
        abandoned_cancellation = await session.scalar(
            candidates.where(
                AgentRun.status == "running",
                AgentRun.cancel_requested_at.is_not(None),
                AgentRun.lease_expires_at.is_not(None),
                AgentRun.lease_expires_at < now,
            )
        )
        if abandoned_cancellation is not None:
            await AgentRunStore.append(
                session,
                abandoned_cancellation,
                "agent_run_cancelled",
                {
                    "system_id": str(abandoned_cancellation.system_id),
                    "run_id": str(abandoned_cancellation.id),
                    "status": "cancelled",
                    "message": "Your request was cancelled",
                },
            )
            await AgentRunStore.finish(session, abandoned_cancellation, "cancelled")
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
            .exists()
        )
        run = await session.scalar(
            candidates.where(
                or_(
                    AgentRun.action != "refresh_context",
                    (AgentRun.status == "running"),
                    (~pending_context & ~prior_work),
                ),
                or_(
                    (
                        (AgentRun.status == "queued")
                        & or_(
                            AgentRun.lease_expires_at.is_(None),
                            AgentRun.lease_expires_at <= now,
                            # Older workers stored their local recovery delay in
                            # the lease column after releasing ownership.
                            AgentRun.lease_owner.is_(None)
                            & AgentRun.current_step.in_(
                                (
                                    "build_retry_scheduled",
                                    "stage_retry_scheduled",
                                    "build_resumed",
                                )
                            ),
                        )
                    ),
                    (
                        (AgentRun.status == "running")
                        & (AgentRun.cancel_requested_at.is_(None))
                        & (AgentRun.lease_expires_at.is_not(None))
                        & (AgentRun.lease_expires_at < now)
                    ),
                ),
            )
        )
        if run is None:
            await session.rollback()
            return None
        recovered = run.status == "running"
        recovering_build = (
            recovered
            and run.conversation_id is not None
            and is_build_execution(run)
            and (run.current_stage == "build" or run.action == "decide_build")
        )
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
        now = datetime.now(UTC)
        result = await session.execute(
            update(AgentRun)
            .where(
                AgentRun.id == run_id,
                AgentRun.status == "running",
                AgentRun.lease_owner == worker_id,
                AgentRun.cancel_requested_at.is_(None),
            )
            .values(lease_expires_at=now + timedelta(seconds=lease_seconds))
        )
        await session.commit()
        return bool(result.rowcount)

    @staticmethod
    async def cancellation_requested(
        session: AsyncSession,
        run_id: UUID,
        worker_id: str,
    ) -> bool:
        """Report whether this worker still owns a requested cancellation."""
        value = await session.scalar(
            select(AgentRun.cancel_requested_at).where(
                AgentRun.id == run_id,
                AgentRun.status == "running",
                AgentRun.lease_owner == worker_id,
            )
        )
        await session.rollback()
        return value is not None
