"""Safe lifecycle persistence for external AI executions.

This service creates, completes and fails execution records around external AI calls. It
gives every generation attempt a durable status, timing and error trail.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIResult
from model.database.v1 import Execution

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
        "generation_failed",
        "source_evidence_incomplete",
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
        execution = Execution(
            id=uuid4(),
            system_id=system_id,
            system_version_id=system_version_id,
            run_type=run_type,
            agent_key=agent_key,
            step_key=step_key,
            status="running",
            input_hash=input_hash,
            source_selection_text=source_selection_text,
            thread_id=thread_id,
            model_name=model_name,
            prompt_version=prompt_version,
            correlation_id=correlation_id,
        )
        try:
            session.add(execution)
            await session.commit()
        except BaseException:
            await session.rollback()
            raise
        return ExecutionHandle(
            id=execution.id,
            system_id=system_id,
            input_hash=input_hash,
        )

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
    ) -> None:
        """Roll back pending work and persist a terminal execution failure."""
        await session.rollback()
        try:
            await session.execute(
                update(Execution)
                .where(Execution.id == handle.id, Execution.status != "succeeded")
                .values(
                    status="failed",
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
