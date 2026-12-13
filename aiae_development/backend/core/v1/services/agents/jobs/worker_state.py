"""Persist worker heartbeats, progress events, completion, and safe failures.

These operations use sessions separate from the agent workflow so live progress writes
cannot commit, roll back, or otherwise interfere with long-running business work.
"""

import asyncio
import logging
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select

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
    SavedBuildRepairError,
    error_path,
)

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
        """Resume recoverable runs or record their terminal outcome."""
        error_code = (
            error.error_code
            if isinstance(error, (BuildChecksFailedError, ProviderUnavailableError))
            else "section_read_only"
            if isinstance(error, AuthorizationError)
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
            if run.cancel_requested_at is not None:
                await AgentRunStore.append(
                    session,
                    run,
                    "agent_run_cancelled",
                    {"status": "cancelled", "message": "Your request was cancelled"},
                )
                await AgentRunStore.finish(session, run, "cancelled")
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
                    eligible_at=datetime.now(UTC) + timedelta(seconds=2),
                )
                await session.commit()
                return
            is_build = is_build_execution(run) and (
                run.action != "decide_build"
                or await recorded_build_revision(session, run) is not None
            )
            if is_build and isinstance(error, ConversationBusyError):
                await AgentRunStore.requeue(
                    session,
                    run,
                    "build_resumed",
                    "Waiting for the previous worker to release the build.",
                    eligible_at=datetime.now(UTC) + timedelta(seconds=15),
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
            if (
                is_build
                and run.conversation_id
                and isinstance(error, BuildChecksFailedError)
                and error.repair_key
                and error.candidate_key
            ):
                prior_attempt = await session.scalar(
                    select(AgentRunEvent.id)
                    .where(
                        AgentRunEvent.run_id == run.id,
                        AgentRunEvent.event_type == "build_retry_scheduled",
                        (
                            AgentRunEvent.payload["repair_key"].as_string()
                            == error.repair_key
                        )
                        | (
                            AgentRunEvent.payload["candidate_key"].as_string()
                            == error.candidate_key
                        ),
                    )
                    .limit(1)
                )
                if prior_attempt is None:
                    await AgentRunStore.requeue(
                        session,
                        run,
                        "build_retry_scheduled",
                        "AIAE is continuing the build from the saved checks.",
                        error_code=error.error_code,
                        repair_key=error.repair_key,
                        candidate_key=error.candidate_key,
                    )
                    await session.commit()
                    return
            if isinstance(error, ProviderUnavailableError) and error.recoverable:
                checkpoint = (
                    error.recovery_checkpoint_id
                    if run.conversation_id and not is_build
                    else None
                )
                build_retry = is_build and (
                    not error.recoverable_response
                    or isinstance(error, SavedBuildRepairError)
                )
                if checkpoint or build_retry:
                    event = (
                        "build_retry_scheduled"
                        if build_retry
                        else "stage_retry_scheduled"
                    )
                    # A second, longer cooldown helps temporary provider outages.
                    # Invalid model verdicts keep the smaller recovery budget.
                    delays = (15,) if error.recoverable_response else (15, 60)
                    retry_count = (
                        select(func.count())
                        .select_from(AgentRunEvent)
                        .where(
                            AgentRunEvent.run_id == run.id,
                            AgentRunEvent.event_type == event,
                            AgentRunEvent.payload["repair_key"].as_string().is_(None),
                        )
                    )
                    if build_retry:
                        # A resumed graph may replay an earlier task's completion.
                        # Only its first completion advances durable build progress.
                        task_id = AgentRunEvent.payload["task_id"].as_string()
                        first_completion = func.min(AgentRunEvent.sequence)
                        last_progress = await session.scalar(
                            select(first_completion)
                            .where(
                                AgentRunEvent.run_id == run.id,
                                AgentRunEvent.event_type == "workflow_progress",
                                AgentRunEvent.payload["step"].as_string()
                                == "task_completed",
                                task_id.is_not(None),
                                task_id != "",
                            )
                            .group_by(task_id)
                            .order_by(first_completion.desc())
                            .limit(1)
                        )
                        retry_count = retry_count.where(
                            AgentRunEvent.sequence > (last_progress or 0)
                        )
                    retries = await session.scalar(retry_count)
                    if retries < len(delays):
                        delay = delays[retries]
                        if checkpoint:
                            run.request_payload = {
                                **run.request_payload,
                                "_recovery_checkpoint_id": checkpoint,
                            }
                        await AgentRunStore.requeue(
                            session,
                            run,
                            event,
                            f"Retrying the build in {delay} seconds."
                            if build_retry
                            else "AIAE is preparing to resume this step automatically.",
                            eligible_at=datetime.now(UTC) + timedelta(seconds=delay),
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
