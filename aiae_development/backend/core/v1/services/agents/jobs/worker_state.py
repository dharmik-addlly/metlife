"""Persist worker heartbeats, progress events, completion, and safe failures.

These operations use sessions separate from the agent workflow so live progress writes
cannot commit, roll back, or otherwise interfere with long-running business work.
"""

import asyncio
import logging
from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.store import AgentRunStore
from model.database.v1 import AgentRun
from utils.v1.connections import DatabaseManager
from utils.v1.errors import DomainError, ProviderUnavailableError

logger = logging.getLogger(__name__)


class AgentRunCancellationRequested(Exception):
    """Signal that the run owner requested cooperative worker cancellation."""


class AgentRunWorkerState:
    """Own durable worker state operations outside workflow transactions."""

    _database: DatabaseManager
    _worker_id: str
    _lease_seconds: int

    async def _record_event(
        self,
        run_id: UUID,
        event_type: str,
        payload: Mapping[str, object],
    ) -> None:
        """Persist one live event in an isolated short transaction."""
        async with self._database.session() as session:
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == run_id).with_for_update()
            )
            if (
                run is None
                or run.status != "running"
                or run.lease_owner != self._worker_id
            ):
                raise RuntimeError("Agent run ownership was lost during execution.")
            await AgentRunStore.append(session, run, event_type, payload)
            await session.commit()

    async def _complete(self, run_id: UUID, *, waiting: bool) -> None:
        """Persist the command outcome and release its renewable lease."""
        status = "waiting_human" if waiting else "completed"
        async with self._database.session() as session:
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == run_id).with_for_update()
            )
            if (
                run is None
                or run.status != "running"
                or run.lease_owner != self._worker_id
            ):
                raise RuntimeError("Agent run ownership was lost before completion.")
            await AgentRunStore.append(
                session,
                run,
                "agent_run_waiting" if waiting else "agent_run_completed",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "status": status,
                    "message": (
                        "Your input is needed"
                        if waiting
                        else run.current_message
                        if run.current_step == "source_already_covered"
                        else "Your request is complete"
                    ),
                },
            )
            await AgentRunStore.finish(session, run, status)

    async def _heartbeat(self, run_id: UUID) -> None:
        """Renew the lease until execution finishes or ownership is lost."""
        interval = min(5.0, max(1.0, self._lease_seconds / 3))
        while True:
            await asyncio.sleep(interval)
            async with self._database.session() as session:
                renewed = await AgentRunQueue.renew(
                    session, run_id, self._worker_id, self._lease_seconds
                )
            if not renewed:
                async with self._database.session() as session:
                    if await AgentRunQueue.cancellation_requested(
                        session, run_id, self._worker_id
                    ):
                        raise AgentRunCancellationRequested
                raise RuntimeError("Agent run ownership was lost during execution.")

    async def _cancel(self, run_id: UUID) -> None:
        """Confirm cancellation only after active workflow work has stopped."""
        async with self._database.session() as session:
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == run_id).with_for_update()
            )
            if (
                run is None
                or run.status != "running"
                or run.lease_owner != self._worker_id
                or run.cancel_requested_at is None
            ):
                return
            await AgentRunStore.append(
                session,
                run,
                "agent_run_cancelled",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "status": "cancelled",
                    "message": "Your request was cancelled",
                },
            )
            await AgentRunStore.finish(session, run, "cancelled")

    async def _fail(self, run_id: UUID, error: BaseException) -> None:
        """Record a safe terminal failure without exposing exception details."""
        error_code = (
            error.error_code
            if isinstance(error, ProviderUnavailableError)
            else "workflow_failed"
        )
        async with self._database.session() as session:
            run = await session.scalar(
                select(AgentRun).where(AgentRun.id == run_id).with_for_update()
            )
            if (
                run is None
                or run.status != "running"
                or run.lease_owner != self._worker_id
            ):
                return
            await AgentRunStore.append(
                session,
                run,
                "workflow_failed",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "error_code": error_code,
                    "message": (
                        error.message
                        if isinstance(error, DomainError)
                        else "The workflow could not complete this action."
                    ),
                },
            )
            await AgentRunStore.finish(session, run, "failed", error_code=error_code)
