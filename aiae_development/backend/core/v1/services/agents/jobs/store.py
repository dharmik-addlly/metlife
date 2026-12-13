"""Persist ordered events and state transitions for durable agent runs.

Callers lock existing runs before appending events. Each append allocates a monotonic
sequence and updates the current-progress projection used by run status reads.
"""

from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.agent_run import AgentRunEventResponse
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent
from utils.v1.errors import NotFoundError


class AgentRunStore:
    """Provide consistent durable run and event persistence operations."""

    @staticmethod
    async def lock(session: AsyncSession, run_id: UUID) -> AgentRun | None:
        """Lock the run and refresh any snapshot read earlier in this session."""
        return await session.get(
            AgentRun, run_id, with_for_update=True, populate_existing=True
        )

    @staticmethod
    async def load_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
    ) -> AgentRun:
        """Load a run after enforcing the standard system visibility rule."""
        run = await session.scalar(
            select(AgentRun).where(
                AgentRun.id == run_id, AgentRun.system_id == system_id
            )
        )
        if run is None:
            raise NotFoundError("Agent run not found.")
        await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            version_id=run.system_version_id,
        )
        return run

    @staticmethod
    async def append(
        session: AsyncSession,
        run: AgentRun,
        event_type: str,
        payload: Mapping[str, object],
    ) -> AgentRunEvent:
        """Append one event and update the run's current progress projection."""
        run.event_sequence += 1
        stage = payload.get("stage")
        step = payload.get("step")
        message = payload.get("message")
        if event_type != "workflow_observation":
            if isinstance(stage, str):
                run.current_stage = stage
            if isinstance(step, str):
                run.current_step = step
            if isinstance(message, str):
                run.current_message = message
        conversation_id = payload.get("conversation_id")
        if run.conversation_id is None and isinstance(conversation_id, str):
            with suppress(ValueError):
                run.conversation_id = UUID(conversation_id)
        event = AgentRunEvent(
            id=uuid4(),
            run_id=run.id,
            sequence=run.event_sequence,
            event_type=event_type,
            payload=dict(payload),
            correlation_id=run.correlation_id,
        )
        session.add(event)
        return event

    @staticmethod
    async def event_page(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        after: int,
    ) -> tuple[list[AgentRunEventResponse], str, int]:
        """Authorize one replay page and capture the run state for its cursor."""
        run = await AgentRunStore.load_visible(session, principal, system_id, run_id)
        status, sequence = run.status, run.event_sequence
        if after >= sequence:
            return [], status, sequence
        rows = (
            await session.scalars(
                select(AgentRunEvent)
                .where(
                    AgentRunEvent.run_id == run_id,
                    AgentRunEvent.sequence > after,
                    AgentRunEvent.sequence <= sequence,
                )
                .order_by(AgentRunEvent.sequence)
                .limit(200)
            )
        ).all()
        return (
            [
                AgentRunEventResponse.model_validate(
                    row, context={"build": is_build_execution(run)}
                )
                for row in rows
            ],
            status,
            sequence,
        )

    @staticmethod
    async def requeue(
        session: AsyncSession,
        run: AgentRun,
        event: str,
        message: str,
        *,
        eligible_at: datetime | None = None,
        error_code: str | None = None,
        repair_key: str | None = None,
        candidate_key: str | None = None,
    ) -> None:
        """Release the run for its next claim in the caller's transaction."""
        run.status = "queued"
        run.error_code = None
        run.completed_at = None
        run.lease_owner = None
        run.lease_expires_at = eligible_at
        await AgentRunStore.append(
            session,
            run,
            event,
            {
                "stage": run.current_stage
                if event == "stage_retry_scheduled"
                else "build",
                "step": event,
                "status": "queued",
                "message": message,
                **({"error_code": error_code} if error_code else {}),
                **(
                    {"repair_key": repair_key, "candidate_key": candidate_key}
                    if repair_key
                    else {}
                ),
            },
        )

    @staticmethod
    async def finish_cancelled(session: AsyncSession, run: AgentRun) -> None:
        """Record cancellation and release ownership in one transaction."""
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

    @staticmethod
    async def finish(
        session: AsyncSession,
        run: AgentRun,
        status: str,
        *,
        error_code: str | None = None,
    ) -> None:
        """Finish one claimed command and release its worker lease."""
        run.status = status
        run.error_code = error_code
        run.lease_owner = None
        run.lease_expires_at = None
        run.completed_at = datetime.now(UTC)
        await session.commit()
