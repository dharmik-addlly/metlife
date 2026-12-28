"""AIAE build-stage sequence: code, check, repair, and independent review.

This component records governed human decisions made during the build lifecycle. It
checks role and run state before applying a decision or moving the workflow forward.
"""

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change.build_assessment import _latest_event
from core.v1.services.code_change.edit_authority import require_edit_authority
from core.v1.services.code_change.repository import LocalRepository, git
from core.v1.services.code_change.service import CodeChangeService
from core.v1.services.code_change.service_core import _response
from core.v1.services.conversation.scope_service import ConversationScopeService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.code_change import (
    CodeReviewAssessment,
    CodeReviewDecision,
    CodeRunResponse,
)
from model.database.v1 import AccessAssignment, Approval, CodeRunEvent
from utils.v1.enum import ApprovalStatus, AssignmentStatus, RoleKey
from utils.v1.errors import AuthorizationError, ConflictError


class _BuildDecision:
    """Define the data and behavior for build decision."""

    @classmethod
    async def decide_review(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        run_id: UUID,
        decision: CodeReviewDecision,
        correlation_id: UUID,
    ) -> CodeRunResponse:
        """Record the governed decision for review."""
        run = await CodeChangeService._load(
            session, principal, system_id, run_id, lock=True
        )
        if run.state != "awaiting_review_approval":
            raise ConflictError("Code review is not awaiting a decision.")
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
                raise AuthorizationError("Technical Owner review decision is required.")
        reviewed = await _latest_event(session, run.id, "CodeReviewAssessed")
        if reviewed is None or reviewed.payload["diff_sha256"] != decision.diff_sha256:
            raise ConflictError("Reviewed diff hash changed.")
        approval = await session.scalar(
            select(Approval)
            .where(
                Approval.subject_type == "code_run",
                Approval.subject_id == run.id,
                Approval.gate_key == "code_review",
                Approval.status == ApprovalStatus.PENDING,
            )
            .with_for_update()
        )
        if approval is None:
            raise ConflictError("Code review approval is no longer pending.")
        await CodeChangeService._approved_package(
            session, system_id, run.system_version_id, run.context_package_id
        )
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id, version_id=run.system_version_id
        )
        if scope.system.working_version_id != run.system_version_id:
            raise ConflictError("Working version changed after code review.")
        repo = await CodeChangeService._repository(system_id, run.repo_path)
        if await git("rev-parse", "HEAD", cwd=repo.repo) != run.base_sha:
            raise ConflictError("Repository HEAD changed after code review.")
        _, diff = await LocalRepository.diff(
            repo.worktree(run.id, run.worktree_path), run.allowed_paths
        )
        if hashlib.sha256(diff.encode()).hexdigest() != decision.diff_sha256:
            raise ConflictError("Candidate diff changed after code review.")
        if decision.decision == "approve":
            await require_edit_authority(
                CodeChangeService, session, principal, run, lock=True
            )
            assessment = CodeReviewAssessment.model_validate(
                reviewed.payload["assessment"]
            )
            if assessment.verdict != "ready":
                raise ConflictError("Reviewer findings need a change decision.")
            CodeChangeService._set_state(run, "ready_for_pr_ci")
            approval.status = ApprovalStatus.APPROVED
        elif decision.decision == "request_changes":
            attempts = (
                await session.scalars(
                    select(CodeRunEvent).where(
                        CodeRunEvent.run_id == run.id,
                        CodeRunEvent.event_type == "PatchApplied",
                    )
                )
            ).all()
            CodeChangeService._set_state(
                run,
                "repair_ready"
                if len(attempts) < CodeChangeConfig().AIAE_CODE_MAX_PATCH_ATTEMPTS
                else "stuck",
            )
            approval.status = ApprovalStatus.CHANGES_REQUESTED
        else:
            CodeChangeService._set_state(run, "cancelled")
            approval.status = ApprovalStatus.REJECTED
        approval.approver_id = principal.user_id
        approval.decided_at = datetime.now(UTC)
        approval.comment = decision.comment
        CodeChangeService._event(
            session,
            run,
            "ReviewDecisionRecorded",
            {
                "decision": decision.decision,
                "comment": decision.comment,
                "diff_sha256": decision.diff_sha256,
                "next_state": run.state,
            },
            principal.user_id,
            correlation_id,
        )
        await session.commit()
        await session.refresh(run)
        return _response(run)
