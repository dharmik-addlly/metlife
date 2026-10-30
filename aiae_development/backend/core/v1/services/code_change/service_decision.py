"""Governed local planning, editing, checking, and review for AIAE code runs.

This component records approval or change decisions for generated code plans. It
verifies the decision maker, current plan and expected run state before continuing.
"""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.repository import git
from core.v1.services.code_change.service_core import _response
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeDecision,
    CodeRunResponse,
)
from model.database.v1 import (
    AccessAssignment,
    Approval,
    CodeRunWorkspace,
)
from utils.v1.enum import ApprovalStatus, AssignmentStatus, RoleKey
from utils.v1.errors import (
    AuthorizationError,
    ConflictError,
)


class _CodeChangeDecision:
    """Define the data and behavior for code change decision."""

    @classmethod
    async def decide(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        decision: CodeDecision,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Record and apply the decision for code change decision."""
        run = await cls._load(session, principal, system_id, run_id, lock=True)
        if run.state != "awaiting_plan_approval" or run.plan_hash != decision.plan_hash:
            raise ConflictError("Plan state or hash changed.")
        if not principal.is_workspace_admin:
            assignment = await session.scalar(
                select(AccessAssignment.id).where(
                    AccessAssignment.user_id == principal.user_id,
                    AccessAssignment.system_id == system_id,
                    AccessAssignment.role_key == RoleKey.TECHNICAL_OWNER,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
            )
            if assignment is None:
                raise AuthorizationError("Technical Owner approval is required.")
        approval = await session.scalar(
            select(Approval)
            .where(
                Approval.subject_type == "code_run",
                Approval.subject_id == run.id,
                Approval.gate_key == "code_plan",
                Approval.status == ApprovalStatus.PENDING,
            )
            .with_for_update()
        )
        if approval is None:
            raise ConflictError("Plan approval is no longer pending.")
        if decision.decision == "approve":
            context_object = await cls._approved_package(
                session, system_id, run.system_version_id, run.context_package_id
            )
            if (
                run.context_fingerprint
                and context_object.checksum_sha256 != run.context_fingerprint
            ):
                raise ConflictError("Context Package changed since planning.")
            scope = await ConversationScopeService.load_visible(
                session, principal, system_id, version_id=run.system_version_id
            )
            if scope.system.working_version_id != run.system_version_id:
                raise ConflictError("Working version changed since planning.")
            repo = await cls._repository(system_id, run.repo_path)
            current_sha = await git("rev-parse", "HEAD", cwd=repo.repo)
            if current_sha != run.base_sha:
                raise ConflictError("Repository HEAD changed since planning.")
            worktree = await repo.create_worktree(run.id, run.base_sha)
            run.worktree_path = str(worktree)
            cls._set_state(run, "workspace_ready")
            session.add(
                CodeRunWorkspace(
                    run_id=run.id,
                    repository_ref=run.repo_path,
                    worktree_path=run.worktree_path,
                    base_sha=run.base_sha,
                    cleanup_state="retained",
                )
            )
            approval.status = ApprovalStatus.APPROVED
        else:
            cls._set_state(
                run,
                "blocked" if decision.decision == "request_changes" else "cancelled",
            )
            approval.status = (
                ApprovalStatus.CHANGES_REQUESTED
                if decision.decision == "request_changes"
                else ApprovalStatus.REJECTED
            )
        approval.approver_id = principal.user_id
        approval.decided_at = datetime.now(UTC)
        approval.comment = decision.comment
        cls._event(
            session,
            run,
            "ApprovalRecorded",
            {
                "decision": decision.decision,
                "plan_hash": run.plan_hash,
            },
            principal.user_id,
            correlation_id,
        )
        if run.worktree_path:
            cls._event(
                session,
                run,
                "WorkspaceReady",
                {
                    "base_sha": run.base_sha,
                },
                principal.user_id,
                correlation_id,
            )
        await session.commit()
        await session.refresh(run)
        return _response(run)
