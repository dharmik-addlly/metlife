"""Persistence helpers for human decisions across lifecycle stages.

These helpers load current artifacts and approval records, verify freshness and record
reviewer feedback for generated deliverables and their exact inputs.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    Conversation,
    Message,
    System,
    WorkItem,
)
from utils.v1.enum import (
    ApprovalStatus,
    AssignmentStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError


async def actor_approval(
    session: AsyncSession,
    user_id: UUID,
    system_id: UUID,
    records: list[Approval],
    decision: ContextDecision,
) -> tuple[Approval, AccessAssignment]:
    """Resolve an eligible reviewer and reuse a prior sign-off on an open gate."""
    assignments = list(
        await session.scalars(
            select(AccessAssignment).where(
                AccessAssignment.user_id == user_id,
                AccessAssignment.system_id == system_id,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
    )
    by_role = {RoleKey(item.role_key): item for item in assignments}
    pending = sorted(
        (item for item in records if item.status == ApprovalStatus.PENDING),
        key=lambda item: item.required_role_key,
    )
    if not pending:
        raise ConflictError("This baseline has already been decided.")
    eligible = [item for item in pending if item.required_role_key in by_role]
    if decision is ContextDecision.APPROVE:
        for item in records:
            if (
                item.status == ApprovalStatus.APPROVED
                and item.approval_group_id == pending[0].approval_group_id
                and (eligible or item.required_role_key in by_role)
            ):
                role = (eligible[0] if eligible else item).required_role_key
                return item, by_role[role]
    if not eligible:
        raise AuthorizationError("A required approval role is missing.")
    approval = eligible[0]
    return approval, by_role[approval.required_role_key]


def record_review_decision(
    records: list[Approval],
    approval: Approval,
    assignment: AccessAssignment,
    decision: ContextDecision,
    comment: str | None,
    now: datetime,
) -> bool:
    """Record one human decision and close the other eligible role requests."""
    recorded = approval.status == ApprovalStatus.PENDING
    if recorded:
        approval.approver_id = assignment.user_id
        approval.authority_assignment_id = assignment.id
        approval.comment = comment
        approval.decided_at = now
        approval.status = (
            ApprovalStatus.APPROVED
            if decision is ContextDecision.APPROVE
            else ApprovalStatus.CHANGES_REQUESTED
        )
    for item in records:
        if (
            item is not approval
            and item.status == ApprovalStatus.PENDING
            and item.approval_group_id == approval.approval_group_id
        ):
            item.superseded_by_id = approval.id
    return recorded


async def latest_artifact(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    kind: str,
) -> Artifact:
    """Load and return the latest artifact."""
    artifact = await session.scalar(
        select(Artifact)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            Artifact.kind == kind,
        )
        .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
        .limit(1)
    )
    if artifact is None:
        raise NotFoundError("Requirements baseline not found.")
    return artifact


async def require_fresh(
    session: AsyncSession,
    artifact: Artifact,
    approval: Approval,
    conversation_id: UUID,
) -> None:
    """Require fresh before allowing the operation to continue."""
    artifact_object = await session.scalar(
        select(ArtifactObject)
        .where(ArtifactObject.artifact_id == artifact.id)
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
    )
    if (
        artifact_object is None
        or artifact_object.checksum_sha256 != approval.subject_hash
    ):
        raise ConflictError("The baseline evidence has changed.")
    input_kind = (
        "context_package"
        if artifact.kind == "requirement_baseline"
        else "requirement_baseline"
    )
    current = await ArtifactEvidenceService.current_fingerprint(
        session,
        artifact.system_id,
        artifact.introduced_in_version_id,
        conversation_id,
        input_kind,
        deliverable_inputs(artifact.kind),
    )
    if current != approval.input_fingerprint:
        raise ConflictError("The baseline inputs have changed.")


async def set_item_status(
    session: AsyncSession,
    version_id: UUID,
    item_type: str,
    revision: int,
    status: str,
) -> None:
    """Update item status using the validated input."""
    await session.execute(
        update(WorkItem)
        .where(
            WorkItem.system_version_id == version_id,
            WorkItem.item_type == item_type,
            WorkItem.item_revision == revision,
        )
        .values(status=status)
    )


async def add_feedback(
    session: AsyncSession,
    conversation_id: UUID,
    user_id: UUID,
    body: str,
) -> None:
    """Record feedback in the authoritative store."""
    sequence_no = (
        int(
            await session.scalar(
                select(func.max(Message.sequence_no)).where(
                    Message.conversation_id == conversation_id
                )
            )
            or 0
        )
        + 1
    )
    session.add(
        Message(
            conversation_id=conversation_id,
            sender_id=user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=sequence_no,
            body=body,
            message_kind=MessageKind.COMMENT,
        )
    )


def require_current(
    system: System,
    conversation: Conversation,
    stage: LifecycleStage = LifecycleStage.REQUIREMENTS,
) -> None:
    """Require current before allowing the operation to continue."""
    if (
        system.working_version_id != conversation.system_version_id
        or LifecycleStage(system.current_stage) is not stage
        or LifecycleStage(conversation.stage_key) is not stage
        or ConversationStatus(conversation.status) is not ConversationStatus.OPEN
    ):
        raise ConflictError("Requirements work is no longer current.")
