"""Persist ordered events and state transitions for durable agent runs.

Callers lock existing runs before appending events. Each append allocates a monotonic
sequence and updates the current-progress projection used by run status reads.
"""

import re
from collections.abc import Mapping
from contextlib import suppress
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import is_build_execution
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.dependencies import get_artifact_storage
from core.v1.storage.json_cache import read_json
from model.api.v1.agent_run import AgentRunEventResponse
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Execution
from utils.v1.errors import DomainError, NotFoundError


async def _draft_preview(key: object) -> str | None:
    """Read the working copy without publishing it as a project artifact."""
    if not isinstance(key, str) or not re.fullmatch(
        r"context-review/[a-f0-9]{64}\.json", key
    ):
        return None
    with suppress(DomainError, ValidationError, OSError):
        saved = await read_json(get_artifact_storage(), key, 5_000_000)
        if saved and saved.get("pending") is False:
            package = ContextPackageOutput.model_validate(saved.get("draft"))
            return "\n\n".join(
                "\n".join(
                    [section.heading, *(f"• {r.text}" for r in section.statements)]
                )
                for section in package.sections
            )
    return None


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
            select(AgentRun)
            .where(AgentRun.id == run_id, AgentRun.system_id == system_id)
            .execution_options(populate_existing=True)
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
        # Preserve the active prototype step when a concurrent preparation
        # finishes or is cancelled. Its progress remains in the event stream.
        background = event_type == "workflow_progress" and (
            payload.get("background") is True
            or (
                stage == "prototype"
                and step
                in (
                    "prepare_synthetic_data",
                    "prepare_planning_outcomes",
                    "prepare_planning_tasks",
                )
            )
            or (stage == "planning" and step == "prepare_build_contract")
        )
        if event_type != "workflow_observation" and not background:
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
        events = []
        for row in rows:
            event = AgentRunEventResponse.model_validate(
                row, context={"build": is_build_execution(run)}
            )
            if (
                status == "running"
                and run.created_by_id == principal.user_id
                and row.event_type == "workflow_progress"
                and row.payload.get("step") == "draft_ready"
                and (
                    preview := await _draft_preview(row.payload.get("draft_checkpoint"))
                )
            ):
                event.payload["draft_preview"] = preview
            events.append(event)
        return events, status, sequence

    @staticmethod
    async def interrupt_executions(
        session: AsyncSession, run: AgentRun, *, cancelled: bool = False
    ) -> None:
        """Close unfinished work under the run lock, including parallel siblings."""
        # A replacement worker may arrive hours after the last lease ended.
        # Bound each interval by the old lease and tolerate clock skew at start.
        cutoff = datetime.now(UTC)
        if run.lease_expires_at is not None:
            cutoff = min(cutoff, run.lease_expires_at)
        # A publishing worker can hold an execution row while awaiting its final
        # claim check. Never wait in the opposite order during lease recovery.
        thread = Execution.thread_id.is_(None)
        if run.conversation_id is not None:
            thread = or_(thread, Execution.thread_id == str(run.conversation_id))
        unfinished = (
            select(Execution.id)
            .where(
                Execution.system_id == run.system_id,
                Execution.system_version_id == run.system_version_id,
                Execution.correlation_id == run.correlation_id,
                thread,
                Execution.status == "running",
            )
            .with_for_update(nowait=True)
        )
        await session.execute(
            update(Execution)
            .where(Execution.id.in_(unfinished))
            .values(
                status="cancelled" if cancelled else "failed",
                completed_at=func.greatest(Execution.started_at, cutoff),
                error_code=None if cancelled else "worker_interrupted",
                result_summary=(
                    "The request was cancelled."
                    if cancelled
                    else "Execution interrupted before the worker could finish."
                ),
                state_version=Execution.state_version + 1,
            )
            .execution_options(synchronize_session="fetch")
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
        rejection_key: str | None = None,
        review_repair: bool = False,
    ) -> None:
        """Release the run for its next claim in the caller's transaction."""
        if run.status == "running":
            await AgentRunStore.interrupt_executions(session, run)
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
                "stage": "build" if event.startswith("build_") else run.current_stage,
                "step": event,
                "status": "queued",
                "message": message,
                **({"error_code": error_code} if error_code else {}),
                **({"rejection_key": rejection_key} if rejection_key else {}),
                **({"failure_category": "evidence_review"} if review_repair else {}),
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
        if status in {"cancelled", "failed"} and run.status == "running":
            await AgentRunStore.interrupt_executions(
                session, run, cancelled=status == "cancelled"
            )
        run.status = status
        run.error_code = error_code
        run.lease_owner = None
        run.lease_expires_at = None
        run.completed_at = datetime.now(UTC)
        await session.commit()
