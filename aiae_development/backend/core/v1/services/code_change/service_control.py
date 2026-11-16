"""Governed local planning, editing, checking, and review for AIAE code runs.

This component applies allowed pause, resume, cancel and retry controls to a code run.
It validates current status before recording the control event.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.repository import git
from core.v1.services.code_change.service_core import _response
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeRunResponse,
)
from model.database.v1 import (
    Approval,
    CodeRunEvent,
)
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import (
    ConflictError,
)


class _CodeChangeControl:
    """Define the data and behavior for code change control."""

    @classmethod
    async def pause(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Pause code change control and save its checkpoint."""
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state in {"paused", "cancelled", "blocked"}:
            raise ConflictError("Run cannot be paused in its current state.")
        await cls._require_operator(session, principal, run)
        previous = run.state
        cls._set_state(run, "paused")
        cls._event(
            session,
            run,
            "RunPaused",
            {"resume_state": previous},
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)

    @classmethod
    async def resume(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Resume code change control from its saved checkpoint."""
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state != "paused":
            raise ConflictError("Run is not paused.")
        await cls._require_operator(session, principal, run)
        paused = await session.scalar(
            select(CodeRunEvent)
            .where(
                CodeRunEvent.run_id == run.id, CodeRunEvent.event_type == "RunPaused"
            )
            .order_by(CodeRunEvent.sequence.desc())
            .limit(1)
        )
        if paused is None:
            raise ConflictError("Run pause checkpoint is missing.")
        await cls._approved_package(
            session, system_id, run.system_version_id, run.context_package_id
        )
        repo = await cls._repository(system_id, run.repo_path)
        if await git("rev-parse", "HEAD", cwd=repo.repo) != run.base_sha:
            raise ConflictError("Repository HEAD changed since planning.")
        if run.worktree_path:
            repo.worktree(run.id, run.worktree_path)
        cls._set_state(run, paused.payload["resume_state"])
        cls._event(
            session,
            run,
            "RunResumed",
            {"state": run.state},
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)

    @classmethod
    async def cancel(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Cancel code change control and record its final state."""
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state in {"cancelled", "blocked"}:
            return _response(run)
        await cls._require_operator(session, principal, run)
        if run.state in {"awaiting_plan_approval", "awaiting_review_approval"}:
            gate = (
                "code_plan" if run.state == "awaiting_plan_approval" else "code_review"
            )
            approval = await session.scalar(
                select(Approval)
                .where(
                    Approval.subject_type == "code_run",
                    Approval.subject_id == run.id,
                    Approval.gate_key == gate,
                    Approval.status == ApprovalStatus.PENDING,
                )
                .with_for_update()
            )
            if approval:
                approval.status = ApprovalStatus.REJECTED
                approval.approver_id = principal.user_id
                approval.decided_at = datetime.now(UTC)
        cls._set_state(run, "cancelled")
        cls._event(session, run, "RunCancelled", {}, principal.user_id, correlation_id)
        await session.commit()
        await session.refresh(run)
        return _response(run)
