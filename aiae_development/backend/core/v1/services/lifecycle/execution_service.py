"""Safe lifecycle persistence for external AI executions.

This service creates, completes and fails execution records around external AI calls. It
gives every generation attempt a durable status, timing and error trail.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.claim import require_session_claim
from core.v1.services.agents.runtime.contracts import AIResult
from core.v1.services.agents.runtime.stage_time import (
    bind_stage_clock,
    finish_stage_clock,
)
from model.database.v1 import Execution
from utils.v1.async_cleanup import finish_before_cancel
from utils.v1.errors import ProviderUnavailableError

_SAFE_ERROR_CODES = frozenset(
    {
        "provider_authentication",
        "provider_disabled",
        "provider_invalid_response",
        "provider_not_configured",
        "provider_quota",
        "provider_safety",
        "provider_timeout",
        "provider_unavailable",
        "large_pdf_requires_text_extraction",
        "persistence_failed",
        "stage_recovery_budget_exhausted",
        "generation_failed",
        "source_evidence_incomplete",
        "source_evidence_invalid_quote",
        "source_evidence_too_dense",
        "stale_input",
        "execution_blocked",
    }
)


@dataclass(frozen=True, slots=True)
class ExecutionHandle:
    """Identify a started execution and its input fingerprint."""

    id: UUID
    system_id: UUID
    input_hash: str


class SaveInterrupted(ProviderUnavailableError):
    """A confirmed transaction abort can resume through the normal graph."""

    recoverable_response = True

    def __init__(self) -> None:
        """Signal that an interrupted write can resume from saved work."""
        super().__init__(
            "persistence_failed", message="Save interrupted. Retrying from saved work."
        )


def check_save_failure(error: BaseException, *, committing: bool) -> None:
    """Replay only known aborted writes or a disconnect before commit."""
    if isinstance(error, DBAPIError) and (
        getattr(error.orig, "sqlstate", None) in {"40001", "40P01"}
        or (error.connection_invalidated and not committing)
    ):
        raise SaveInterrupted() from error


class ExecutionService:
    """Manage the lifecycle and durable evidence of model executions."""

    @staticmethod
    async def start(
        session: AsyncSession,
        *,
        system_id: UUID,
        system_version_id: UUID,
        run_type: str,
        agent_key: str,
        step_key: str,
        input_hash: str,
        source_selection_text: str | None,
        thread_id: str,
        model_name: str,
        prompt_version: str,
        correlation_id: UUID,
    ) -> ExecutionHandle:
        """Create and commit a running execution before provider work begins."""
        handles = await ExecutionService.start_tasks(
            session,
            task_ids=[step_key],
            system_id=system_id,
            system_version_id=system_version_id,
            run_type=run_type,
            agent_key=agent_key,
            input_hash=input_hash,
            thread_id=thread_id,
            model_name=model_name,
            prompt_version=prompt_version,
            correlation_id=correlation_id,
            selections={step_key: source_selection_text},
        )
        return handles[step_key]

    @staticmethod
    async def start_tasks(
        session: AsyncSession,
        *,
        task_ids: list[str],
        system_id: UUID,
        system_version_id: UUID,
        run_type: str,
        agent_key: str,
        input_hash: str,
        thread_id: str,
        model_name: str,
        prompt_version: str,
        correlation_id: UUID,
        selections: dict[str, str | None] | None = None,
    ) -> dict[str, ExecutionHandle]:
        """Publish all sibling starts in one transaction before dispatching any work."""
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("Duplicate execution step")
        if not task_ids:
            return {}
        handles = {
            key: ExecutionHandle(id=uuid4(), system_id=system_id, input_hash=input_hash)
            for key in task_ids
        }
        rows = [
            Execution(
                id=handle.id,
                system_id=system_id,
                system_version_id=system_version_id,
                run_type=run_type,
                agent_key=agent_key,
                step_key=key,
                status="running",
                input_hash=input_hash,
                source_selection_text=key if selections is None else selections[key],
                thread_id=thread_id,
                model_name=model_name,
                prompt_version=prompt_version,
                correlation_id=correlation_id,
            )
            for key, handle in handles.items()
        ]
        try:
            await bind_stage_clock(
                session,
                system_id,
                system_version_id,
                run_type,
                prompt_version,
                task_ids[0],
            )
            await require_session_claim(session, system_id)
            session.add_all(rows)
            await session.commit()
        except BaseException:
            await session.rollback()
            raise
        return handles

    @staticmethod
    async def commit_result(
        session: AsyncSession,
        handle: ExecutionHandle,
        checkpoint_id: UUID,
        artifact_id: UUID | None = None,
    ) -> None:
        """Publish only for a live claim and reconcile a lost acknowledgement."""
        finish_stage_clock()
        try:
            await require_session_claim(session, handle.system_id)
            await session.commit()
        except DBAPIError as error:
            if not error.connection_invalidated:
                raise
            await session.rollback()
            # Locking waits for the original transaction to finish before reading.
            saved = await session.scalar(
                select(Execution)
                .where(
                    Execution.id == handle.id,
                    Execution.system_id == handle.system_id,
                    Execution.input_hash == handle.input_hash,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            confirmed = (
                saved is not None
                and saved.status == "succeeded"
                and saved.checkpoint_id == str(checkpoint_id)
                and saved.output_artifact_id == artifact_id
            )
            aborted = saved is not None and saved.status == "running"
            await session.rollback()
            if confirmed:
                return
            if aborted:
                raise SaveInterrupted() from error
            raise

    @staticmethod
    async def complete(
        session: AsyncSession,
        handle: ExecutionHandle,
        result: AIResult,
        *,
        checkpoint_id: UUID,
        result_summary: str,
    ) -> None:
        """Mark an execution successful and save its provider evidence."""
        finish_stage_clock()
        execution = await session.get(Execution, handle.id)
        if execution is None:
            raise RuntimeError("Execution record is missing.")
        execution.status = "succeeded"
        execution.state_version += 1
        execution.provider_key = result.provider
        execution.model_name = result.model
        execution.input_token_count = result.input_token_count
        execution.output_token_count = result.output_token_count
        execution.latency_ms = result.latency_ms
        execution.output_hash = result.response_hash
        execution.checkpoint_id = str(checkpoint_id)
        execution.result_summary = result_summary
        execution.error_code = None
        execution.completed_at = datetime.now(UTC)

    @staticmethod
    async def fail(
        session: AsyncSession,
        handle: ExecutionHandle,
        *,
        error_code: str,
        result_summary: str,
        blocked: bool = False,
    ) -> None:
        """Roll back pending work and record a failure or an unmet prerequisite."""

        async def record_failure() -> None:
            """Keep exclusive use of the session until commit or rollback finishes."""
            await session.rollback()
            try:
                await session.execute(
                    update(Execution)
                    .where(Execution.id == handle.id, Execution.status == "running")
                    .values(
                        status="blocked" if blocked else "failed",
                        state_version=Execution.state_version + 1,
                        error_code=ExecutionService.safe_error_code(error_code),
                        result_summary=result_summary,
                        completed_at=datetime.now(UTC),
                    )
                )
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

        await finish_before_cancel(record_failure())

    @staticmethod
    def safe_error_code(error_code: str) -> str:
        """Return an allow-listed public error code or a safe fallback."""
        if error_code in _SAFE_ERROR_CODES:
            return error_code
        return "provider_unavailable"

    @staticmethod
    def encode_source_selection(artifact_ids: list[UUID] | None) -> str | None:
        """Serialize an exact source selection for durable execution evidence."""
        if artifact_ids is None:
            return None
        return "\n".join(str(artifact_id) for artifact_id in artifact_ids)

    @staticmethod
    def decode_source_selection(value: str | None) -> list[UUID] | None:
        """Restore an exact source selection from durable execution evidence."""
        if value is None:
            return None
        return [UUID(item) for item in value.splitlines()] if value else []
