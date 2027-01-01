"""Persist worker heartbeats, progress events, completion, and safe failures.

These operations use sessions separate from the agent workflow so live progress writes
cannot commit, roll back, or otherwise interfere with long-running business work.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from random import uniform
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.jobs.build_runs import (
    is_build_execution,
    recorded_build_revision,
)
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.agents.runtime.budget import BudgetExhausted, Ledger
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.structured_response import (
    rejection_key,
    validation_summary,
)
from core.v1.services.lifecycle.review_draft import (
    FLOW_REVIEW_PENDING,
    MODEL_QUESTIONS_PENDING,
    REQUIREMENTS_REVIEW_PENDING,
)
from model.database.v1 import AgentRun, AgentRunEvent, Approval, LifecycleBudget
from utils.v1.connections import DatabaseManager
from utils.v1.connections.signals import PostgresSignals, run_key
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

EventRow = tuple[str, Mapping[str, object]]


async def _blocked_report(
    session: AsyncSession, run: AgentRun, error: BaseException
) -> dict[str, object]:
    """Describe what survived without treating a task receipt as app acceptance."""
    gaps = error.build_gaps if isinstance(error, DomainError) else None
    if isinstance(error, QualityReviewError):
        return {"failure_category": "evidence_review", **(gaps or {})}
    if not isinstance(error, BudgetExhausted):
        return gaps or {}
    row = await session.get(LifecycleBudget, run.system_version_id)
    verified = Ledger.model_validate(row.body).verified if row else {}
    return {
        "outcome": "blocked",
        "system_version_id": str(run.system_version_id),
        "blocked_stage": run.current_stage,
        "checked_task_receipts": verified,
        "fully_verified": False,
        **(gaps or {}),
    }


@dataclass
class _ProgressBatch:
    """Bound the number of uncommitted status messages per running claim."""

    run_id: UUID | None = None
    pending: list[EventRow] = field(default_factory=list)
    writer: asyncio.Task[None] | None = None

    async def flush(self) -> None:
        """Propagate any write failure before the next durable boundary."""
        if self.writer is not None:
            task, self.writer = self.writer, None
            await task


_progress: ContextVar[_ProgressBatch | None] = ContextVar("run_progress", default=None)


logger = logging.getLogger(__name__)
_AUTOMATIC_RETRY_LIMIT = 3
_CONVERSATION_BUSY_RETRY_LIMIT = 20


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


def _retry_after(error_code: str, attempts: int, minimum: int = 0) -> datetime | None:
    """Release the worker during sustained throttling, retaining the checkpoint."""
    if not minimum and error_code not in {
        "provider_quota",
        "provider_rate_limit",
        "provider_unavailable",
    }:
        return None
    seconds = min(120, 5 * 2 ** min(5, attempts) * uniform(0.8, 1.2))
    return datetime.now(UTC) + timedelta(seconds=max(seconds, minimum))


class AgentRunCancellationRequested(Exception):
    """Signal that the run owner requested cooperative worker cancellation."""


class AgentRunLeaseLost(RuntimeError):
    """Signal that another worker may now recover this run."""


class AgentRunWorkerState:
    """Own durable worker state operations outside workflow transactions."""

    _database: DatabaseManager
    _signals: PostgresSignals
    _worker_id: str
    _lease_seconds: int

    def _owns_live_lease(self, run: AgentRun | None) -> bool:
        """Check the same ownership boundary before work and progress writes."""
        return (
            run is not None
            and (
                current_claim.get() is None
                or current_claim.get() == (run.id, self._worker_id, run.attempt_count)
            )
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

    @asynccontextmanager
    async def _progress_scope(self) -> AsyncIterator[None]:
        """Join the writer before returning control to completion or recovery."""
        batch = _ProgressBatch()
        with _progress.set(batch):
            try:
                yield
            finally:
                await batch.flush()

    async def _drain_progress(self, run_id: UUID, batch: _ProgressBatch) -> None:
        """Commit available rows immediately, then collect arrivals during I/O."""
        while batch.pending:
            rows, batch.pending = batch.pending, []
            await self._persist_events(run_id, rows)

    async def _record_event(
        self,
        run_id: UUID,
        event_type: str,
        payload: Mapping[str, object],
    ) -> None:
        """Batch only transient progress. Keep observations and gates synchronous."""
        batch = _progress.get()
        if batch is not None:
            transient = (
                event_type == "workflow_progress"
                and payload.get("status", "running") == "running"
            )
            if (
                not transient
                or batch.run_id != run_id
                or (batch.writer and batch.writer.done())
            ):
                await batch.flush()
            if transient:
                batch.run_id = run_id
                batch.pending.append((event_type, dict(payload)))
                if batch.writer is None:
                    batch.writer = asyncio.create_task(
                        self._drain_progress(run_id, batch)
                    )
                if len(batch.pending) >= 32:
                    await batch.flush()
                return
        await self._persist_events(run_id, [(event_type, payload)])

    async def _persist_events(self, run_id: UUID, rows: list[EventRow]) -> None:
        """Assign contiguous sequence numbers under a single fenced row lock."""
        async with self._database.session() as session:
            run = await AgentRunStore.lock(session, run_id)
            self._require_live_lease(run)
            assert run is not None
            for event_type, payload in rows:
                if event_type == "workflow_progress" and payload.get("task_id"):
                    payload = {**payload, "attempt": run.attempt_count}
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
                    run.current_message
                    if (run.current_step, run.current_message)
                    in {
                        ("waiting_for_data_flow_approval", FLOW_REVIEW_PENDING),
                        ("waiting_for_data_model_approval", MODEL_QUESTIONS_PENDING),
                        (
                            "waiting_for_requirements_approval",
                            REQUIREMENTS_REVIEW_PENDING,
                        ),
                    }
                    else "Ready for your approval"
                    if awaiting_review
                    else "Your input is needed"
                )
            elif run.current_step in {
                "source_already_covered",
                "no_applicable_revision",
            }:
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
        interval = min(25.0, max(1.0, self._lease_seconds / 4))
        with self._signals.subscribe(run_key(run_id)) as changed:
            while True:
                # Treat a cancellation hint as a reason to recheck ownership.
                with suppress(TimeoutError):
                    await asyncio.wait_for(changed.wait(), interval)
                changed.clear()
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
                or (
                    current_claim.get() is not None
                    and current_claim.get()
                    != (run.id, self._worker_id, run.attempt_count)
                )
                or run.status != "running"
                or run.lease_owner != self._worker_id
                or run.cancel_requested_at is None
            ):
                return
            await AgentRunStore.finish_cancelled(session, run)

    async def _fail(self, run_id: UUID, error: BaseException) -> bool | None:
        """Return True only when a generation retry was committed."""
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
                if retries < _CONVERSATION_BUSY_RETRY_LIMIT:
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
                logger.warning(
                    "Conversation remained busy past retry limit: run_id=%s retries=%s",
                    run.id,
                    retries,
                )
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
                        **(error.build_gaps or {}),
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
            # Preserve actionable Build findings. An exhausted review with no
            # usable verdict must not restart the same generation cycle.
            provider_retry = isinstance(error, ProviderUnavailableError) and (
                error.retryable_generation or isinstance(error, QualityReviewError)
            )
            if (
                is_build
                and run.conversation_id
                and not isinstance(error, BudgetExhausted)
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
                        eligible_at=_retry_after(
                            error_code,
                            run.attempt_count - 1,
                            getattr(error, "retry_after_seconds", 0),
                        ),
                        repair_key=repair_key,
                        candidate_key=candidate_key,
                    )
                    await session.commit()
                    return
            failure_key = rejection_key(error)
            validation = validation_summary(error)
            review_repair = (
                isinstance(error, QualityReviewError)
                and not error.retryable_generation
                and error.can_repair_checkpoint
                and error.recovery_origin is not None
                and failure_key is not None
            )
            if (
                not is_build
                and run.conversation_id
                and isinstance(error, ProviderUnavailableError)
                and (error.retryable_generation or review_repair)
                and (checkpoint := error.recovery_checkpoint_id)
                and await _scheduled_retries(session, run.id, "stage_retry_scheduled")
                < _AUTOMATIC_RETRY_LIMIT
            ):
                prior = (
                    AgentRunEvent.payload["rejection_key"].as_string() == failure_key
                )
                if review_repair:
                    # One correction across the whole run, even when the next
                    # candidate or its review changes. Keep the shared retry cap.
                    prior |= (
                        AgentRunEvent.payload["failure_category"].as_string()
                        == "evidence_review"
                    )
                repeated = failure_key and await session.scalar(
                    select(AgentRunEvent.id)
                    .where(
                        AgentRunEvent.run_id == run.id,
                        AgentRunEvent.event_type == "stage_retry_scheduled",
                        prior,
                    )
                    .limit(1)
                )
                if repeated:
                    validation = (
                        f"{validation} Automatic correction stopped."
                        if review_repair
                        else f"{validation} The same output failed again. "
                        "Automatic retries stopped."
                    )
                    if any(
                        token in (validation or "").casefold()
                        for token in ("conflict", "contradict", "incompatible")
                    ):
                        validation += (
                            " Resolve the conflict in Conversation before retrying."
                        )
                else:
                    run.request_payload = {
                        **run.request_payload,
                        "_recovery_checkpoint_id": checkpoint,
                        "_recovery_origin": error.recovery_origin,
                    }
                    await AgentRunStore.requeue(
                        session,
                        run,
                        "stage_retry_scheduled",
                        (
                            "AIAE is retrying this step to address review findings."
                            if review_repair
                            else "Resuming synthetic data from the saved draft after "
                            f"{error.fixture_diagnostic['phase']}."
                            if getattr(error, "fixture_diagnostic", None)
                            else validation
                            or "AIAE is preparing to resume this step automatically."
                        ),
                        eligible_at=_retry_after(
                            error_code, run.attempt_count - 1, error.retry_after_seconds
                        ),
                        error_code=error_code,
                        rejection_key=failure_key,
                        review_repair=review_repair,
                    )
                    await session.commit()
                    return True
            await AgentRunStore.append(
                session,
                run,
                "workflow_failed",
                {
                    "system_id": str(run.system_id),
                    "run_id": str(run.id),
                    "error_code": error_code,
                    **await _blocked_report(session, run, error),
                    **(
                        {"task_id": error.task_id, "artifact_id": error.artifact_id}
                        if isinstance(error, BuildChecksFailedError)
                        and error.task_id
                        and error.artifact_id
                        else {}
                    ),
                    "message": (
                        validation or error.message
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
