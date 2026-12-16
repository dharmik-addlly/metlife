"""Persist worker heartbeats, progress events, completion, and safe failures.

These operations use sessions separate from the agent workflow so live progress writes
cannot commit, roll back, or otherwise interfere with long-running business work.
"""

import asyncio
import logging
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from random import uniform
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import (
    is_build_execution,
    recorded_build_revision,
)
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.store import AgentRunStore
from model.database.v1 import AgentRun, AgentRunEvent, Approval
from utils.v1.connections import DatabaseManager
from utils.v1.enum import ApprovalStatus, ContextDecision, LifecycleStage, ReviewGate
from utils.v1.errors import (
    AuthorizationError,
    BuildChecksFailedError,
    BuildDecisionRequired,
    ConversationBusyError,
    DomainError,
    ProviderUnavailableError,
    error_path,
)

logger = logging.getLogger(__name__)
_AUTOMATIC_RETRY_LIMIT = 3


async def _scheduled_retries(
    session: AsyncSession, run_id: UUID, event_type: str, *, build: bool = False
) -> int:
    """Count attempts after the last newly completed Build task, if applicable."""
    events = AgentRunEvent
    count = (
        select(func.count())
        .select_from(events)
        .where(events.run_id == run_id, events.event_type == event_type)
    )
    if build:
        task_id = events.payload["task_id"].as_string()
        first_completions = (
            select(func.min(events.sequence).label("sequence"))
            .where(
                events.run_id == run_id,
                events.event_type == "workflow_progress",
                events.payload["step"].as_string() == "task_completed",
                task_id.is_not(None),
            )
            .group_by(task_id)
            .subquery()
        )
        last_progress = select(func.max(first_completions.c.sequence)).scalar_subquery()
        count = count.where(events.sequence > func.coalesce(last_progress, 0))
    return int(await session.scalar(count) or 0)


class AgentRunCancellationRequested(Exception):
    """Signal that the run owner requested cooperative worker cancellation."""


class AgentRunLeaseLost(RuntimeError):
    """Signal that another worker may now recover this run."""


class AgentRunWorkerState:
    """Own durable worker state operations outside workflow transactions."""

    _database: DatabaseManager
    _worker_id: str
    _lease_seconds: int

    def _owns_live_lease(self, run: AgentRun | None) -> bool:
        """Check the same ownership boundary before work and progress writes."""
        return (
            run is not None
            and run.status == "running"
            and run.lease_owner == self._worker_id
            and run.lease_expires_at is not None
            and run.lease_expires_at > datetime.now(UTC)
        )

    def _require_live_lease(self, run: AgentRun | None) -> None:
        """Stop work once its owner requests cancellation or the lease lapses."""
        if not self._owns_live_lease(run):
            raise AgentRunLeaseLost("Agent run ownership was lost during execution.")
        assert run is not None
        if run.cancel_requested_at is not None:
            raise AgentRunCancellationRequested

    async def _record_event(
        self,
        run_id: UUID,
        event_type: str,
        payload: Mapping[str, object],
    ) -> None:
        """Persist one live event in an isolated short transaction."""
        async with self._database.session() as session:
            run = await AgentRunStore.lock(session, run_id)
            self._require_live_lease(run)
            assert run is not None
            await AgentRunStore.append(session, run, event_type, payload)
            await session.commit()

    async def _complete(self, run_id: UUID, *, waiting: bool) -> None:
        """Persist the command outcome and release its renewable lease."""
        status = "waiting_human" if waiting else "completed"
        async with self._database.session() as session:
            run = await AgentRunStore.lock(session, run_id)
            self._require_live_lease(run)
            assert run is not None
            message = "Your request is complete"
            if waiting:
                awaiting_review = (run.current_step or "").endswith("approval")
                message = (
                    "Ready for your approval"
                    if awaiting_review
                    else "Your input is needed"
                )
            elif run.current_step == "source_already_covered":
                message = run.current_message
            await AgentRunStore.append(
                session,
                run,
                "agent_run_waiting" if waiting else "agent_run_completed",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "status": status,
                    "message": message,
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
                raise AgentRunLeaseLost(
                    "Agent run ownership was lost during execution."
                )

    async def _cancel(self, run_id: UUID) -> None:
        """Confirm cancellation only after active workflow work has stopped."""
        async with self._database.session() as session:
            run = await AgentRunStore.lock(session, run_id)
            if (
                run is None
                or run.status != "running"
                or run.lease_owner != self._worker_id
                or run.cancel_requested_at is None
            ):
                return
            await AgentRunStore.finish_cancelled(session, run)

    async def _fail(self, run_id: UUID, error: BaseException) -> None:
        """Resume recoverable runs or record their terminal outcome."""
        error_code = (
            error.error_code
            if isinstance(error, (BuildChecksFailedError, ProviderUnavailableError))
            else "section_read_only"
            if isinstance(error, AuthorizationError)
            else "workflow_failed"
        )
        async with self._database.session() as session:
            run = await AgentRunStore.lock(session, run_id)
            if not self._owns_live_lease(run):
                return
            assert run is not None
            if run.cancel_requested_at is not None:
                await AgentRunStore.finish_cancelled(session, run)
                return
            if (
                type(error) is ValueError
                and run.action == "decide_final_tests"
                and run.attempt_count == 1
                and run.request_payload.get("decision") == ContextDecision.APPROVE
                and await session.scalar(
                    select(Approval.id)
                    .where(
                        Approval.system_id == run.system_id,
                        Approval.system_version_id == run.system_version_id,
                        Approval.subject_id == run.request_payload.get("artifact_id"),
                        Approval.gate_key == ReviewGate.FINAL_TESTS,
                        Approval.status == ApprovalStatus.PENDING,
                        Approval.invalidated_at.is_(None),
                        Approval.superseded_by_id.is_(None),
                    )
                    .limit(1)
                )
            ):
                # Retry the same decision through normal authority and evidence checks.
                logger.warning(
                    "Retrying final test approval: run_id=%s correlation_id=%s "
                    "error_type=%s path=%s",
                    run.id,
                    run.correlation_id,
                    type(error).__name__,
                    error_path(error),
                )
                run.current_stage = LifecycleStage.TEST
                await AgentRunStore.requeue(
                    session,
                    run,
                    "stage_retry_scheduled",
                    "Trying to save your approval again. No action is needed.",
                )
                await session.commit()
                return
            is_build = is_build_execution(run) and (
                run.action != "decide_build"
                or await recorded_build_revision(session, run) is not None
            )
            if isinstance(error, ConversationBusyError):
                # The lock rejected this attempt before it performed any model work.
                event = "build_resumed" if is_build else "conversation_retry_scheduled"
                retries = await _scheduled_retries(session, run.id, event)
                delay = uniform(1, 2) * (2 ** min(retries, 4))
                await AgentRunStore.requeue(
                    session,
                    run,
                    event,
                    "Continuing once the current conversation work finishes.",
                    eligible_at=datetime.now(UTC) + timedelta(seconds=delay),
                )
                await session.commit()
                return
            if is_build and isinstance(error, BuildDecisionRequired):
                from core.v1.services.build.decisions import build_answer_messages

                replies = await build_answer_messages(
                    session, run.system_id, run.system_version_id, error.scope_key
                )
                latest = {item.question_topic: item for item in replies}
                pending = [
                    key
                    for key in error.decision_ids
                    if (latest[key].body if key in latest else None)
                    == error.reviewed_answers.get(key)
                ]
                if not pending:
                    # The owner already replied while readiness was being assessed.
                    await AgentRunStore.requeue(
                        session,
                        run,
                        "build_resumed",
                        "Answer saved. Build is queued to continue.",
                    )
                    await session.commit()
                    return
                await AgentRunStore.append(
                    session,
                    run,
                    "build_decision_required",
                    {
                        "stage": "build",
                        "message": error.message,
                        "scope_key": error.scope_key,
                        "decision_ids": pending,
                        "previous_answer_ids": {
                            key: str(latest[key].id) for key in pending if key in latest
                        },
                    },
                )
                await AgentRunStore.finish(
                    session, run, "waiting_human", error_code="build_decision_required"
                )
                return
            repair_key = candidate_key = None
            if isinstance(error, BuildChecksFailedError):
                repair_key, candidate_key = error.repair_key, error.candidate_key
            elif (
                isinstance(error, ProviderUnavailableError)
                and error.rejected_build_checkpoint is not None
            ):
                repair_key, candidate_key = error.rejected_build_checkpoint
            provider_retry = isinstance(error, ProviderUnavailableError) and (
                error.recoverable
                or error.error_code
                in {"provider_invalid_response", "provider_output_truncated"}
            )
            if (
                is_build
                and run.conversation_id
                and ((repair_key and candidate_key) or provider_retry)
            ):
                repeated_failure = False
                retry_history = select(AgentRunEvent).where(
                    AgentRunEvent.run_id == run.id,
                    AgentRunEvent.event_type == "build_retry_scheduled",
                )
                if repair_key and candidate_key:
                    refreshed_at = (
                        select(AgentRunEvent.sequence)
                        .where(
                            AgentRunEvent.run_id == run.id,
                            AgentRunEvent.event_type == "workflow_progress",
                            AgentRunEvent.payload["step"].as_string()
                            == "refresh_inputs",
                        )
                        .order_by(AgentRunEvent.sequence.desc())
                        .limit(1)
                    )
                    # A new diagnosis or changed candidate can advance the build.
                    repeated_failure = (
                        await session.scalar(
                            retry_history.where(
                                AgentRunEvent.payload["repair_key"].as_string()
                                == repair_key,
                                AgentRunEvent.payload["candidate_key"].as_string()
                                == candidate_key,
                                AgentRunEvent.sequence
                                > func.coalesce(refreshed_at.scalar_subquery(), 0),
                            ).limit(1)
                        )
                        is not None
                    )
                elif error_code == "provider_quota":
                    # Retrying immediately cannot resolve a continuing quota stop.
                    prior_retry = await session.scalar(
                        retry_history.order_by(AgentRunEvent.sequence.desc()).limit(1)
                    )
                    repeated_failure = (
                        prior_retry is not None
                        and prior_retry.payload.get("error_code") == "provider_quota"
                    )
                if not repeated_failure and (
                    await _scheduled_retries(
                        session, run.id, "build_retry_scheduled", build=True
                    )
                    < _AUTOMATIC_RETRY_LIMIT
                ):
                    await AgentRunStore.requeue(
                        session,
                        run,
                        "build_retry_scheduled",
                        "AIAE is continuing the build from saved work."
                        if repair_key
                        else "AIAE is retrying the build.",
                        error_code=error_code,
                        repair_key=repair_key,
                        candidate_key=candidate_key,
                    )
                    await session.commit()
                    return
            if (
                not is_build
                and run.conversation_id
                and isinstance(error, ProviderUnavailableError)
                and error.retryable_generation
                and (checkpoint := error.recovery_checkpoint_id)
                and await _scheduled_retries(session, run.id, "stage_retry_scheduled")
                < _AUTOMATIC_RETRY_LIMIT
            ):
                run.request_payload = {
                    **run.request_payload,
                    "_recovery_checkpoint_id": checkpoint,
                }
                await AgentRunStore.requeue(
                    session,
                    run,
                    "stage_retry_scheduled",
                    "AIAE is preparing to resume this step automatically.",
                    error_code=error_code,
                )
                await session.commit()
                return
            await AgentRunStore.append(
                session,
                run,
                "workflow_failed",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "error_code": error_code,
                    **(
                        {"task_id": error.task_id, "artifact_id": error.artifact_id}
                        if isinstance(error, BuildChecksFailedError)
                        and error.task_id
                        and error.artifact_id
                        else {}
                    ),
                    "message": (
                        error.message
                        if isinstance(error, DomainError)
                        else "The workflow could not complete this action."
                    ),
                },
            )
            await AgentRunStore.finish(session, run, "failed", error_code=error_code)
            logger.error(
                "Agent run failed: run_id=%s correlation_id=%s action=%s stage=%s "
                "error_code=%s error_type=%s path=%s",
                run.id,
                run.correlation_id,
                run.action,
                run.current_stage,
                error_code,
                type(error).__name__,
                error_path(error),
            )
