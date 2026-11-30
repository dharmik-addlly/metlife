"""Record an exact-source Understanding decision before Context Package generation.

Source selection, clarification answers and stored document hashes are rechecked
before a reviewer can approve. That decision is required before drafting the
Context Package.
"""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.requirements.decision_records import add_feedback
from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import (
    RequirementsDecisionRequest,
    RequirementsDecisionResponse,
)
from model.database.v1 import AccessAssignment, Approval, ArtifactObject, AuditEvent
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)
from utils.v1.errors import ConflictError


async def decide_understanding(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    request: RequirementsDecisionRequest,
    correlation_id: UUID,
) -> RequirementsDecisionResponse:
    """Recheck current answers, source identities, artifact bytes and reviewer
    authority.
    """
    scope = await ConversationScopeService.load_visible(
        session, principal, system_id, conversation_id=conversation_id
    )
    conversation = scope.conversation
    await SystemVersionLockService.lock_exact(
        session, system_id, conversation.system_version_id
    )
    ContextApprovalService.require_current_context(scope.system, conversation)
    if conversation.status != ConversationStatus.OPEN:
        raise ConflictError("Understanding review requires an open conversation.")
    await ContextApprovalService.require_data_owner(session, principal, system_id)
    understanding = await ContextPackageService.load_latest_understanding(
        session, conversation
    )
    if understanding.artifact.id != request.artifact_id:
        raise ConflictError("Review the current Understanding revision.")
    selection = ExecutionService.decode_source_selection(
        understanding.execution.source_selection_text
    )
    sources = await SourceContextBuilder().load_fingerprint_state(
        session, system_id, conversation.system_version_id, selection
    )
    grounding = await UnderstandingService.load_grounding(session, conversation_id)
    fingerprint = InputFingerprint.build_from_state(
        conversation.system_version_id,
        sources.state_hash,
        sources.selected_artifact_ids,
        grounding.records,
    )
    if fingerprint != understanding.execution.input_hash:
        raise ConflictError(
            "Understanding sources or answers changed; regenerate and review."
        )
    approval = await session.scalar(
        select(Approval)
        .where(
            Approval.system_id == system_id,
            Approval.subject_id == request.artifact_id,
            Approval.gate_key == "understanding",
        )
        .with_for_update()
    )
    obj = await session.scalar(
        select(ArtifactObject)
        .where(ArtifactObject.artifact_id == request.artifact_id)
        .order_by(ArtifactObject.created_at.desc())
        .limit(1)
    )
    if approval is None or obj is None or approval.subject_hash != obj.checksum_sha256:
        raise ConflictError("Understanding approval evidence is unavailable.")
    if approval.status != ApprovalStatus.PENDING:
        raise ConflictError("This Understanding revision has already been decided.")
    assignment = await session.scalar(
        select(AccessAssignment).where(
            AccessAssignment.system_id == system_id,
            AccessAssignment.user_id == principal.user_id,
            AccessAssignment.role_key == RoleKey.DATA_OWNER,
            AccessAssignment.status == "active",
        )
    )
    if assignment is None:
        raise ConflictError("An active Data Owner assignment is required.")
    approval.status = (
        ApprovalStatus.APPROVED
        if request.decision is ContextDecision.APPROVE
        else ApprovalStatus.CHANGES_REQUESTED
    )
    approval.authority_assignment_id = assignment.id
    approval.approver_id = principal.user_id
    approval.decided_at = datetime.now(UTC)
    approval.comment = request.comment
    if request.decision is ContextDecision.REQUEST_CHANGES:
        await add_feedback(session, conversation_id, principal.user_id, request.comment)
    session.add(
        AuditEvent(
            id=uuid4(),
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type="understanding.decision_recorded",
            subject_type="approval",
            subject_id=approval.id,
            correlation_id=correlation_id,
        )
    )
    await session.commit()
    return RequirementsDecisionResponse(
        approval_id=approval.id,
        status=approval.status,
        remaining_roles=[],
        current_stage=LifecycleStage.CONTEXT,
        conversation_status=ConversationStatus.OPEN,
    )
