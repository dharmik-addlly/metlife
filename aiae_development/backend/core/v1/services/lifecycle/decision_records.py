"""Persistence helpers for human decisions across lifecycle stages.

These helpers load current artifacts and approval records, verify freshness and record
reviewer feedback for generated deliverables and their exact inputs.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from model.database.v1 import (
    AccessAssignment,
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    Conversation,
    Message,
    System,
    User,
    WorkItem,
)
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
    UserStatus,
)
from utils.v1.errors import AuthorizationError, ConflictError, NotFoundError

POLICY_REVIEW_EVENT = "lifecycle.review_waived"
POLICY_REVIEW_NOTE = "Human review was optional when this version was created."


def dependent_artifact_ids(
    system_id: UUID,
    version_id: UUID,
    base_id: UUID,
    *,
    replacement_id: UUID | None = None,
) -> Select[tuple[UUID]]:
    """Find the transitive consumers of an exact artifact from stored evidence."""
    dependencies = (
        select(Artifact.id)
        .where(
            Artifact.id == base_id,
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
        )
        .cte("dependent_artifacts", recursive=True)
    )
    direct = (
        select(Approval.subject_id)
        .join(
            ApprovalInput,
            ApprovalInput.approval_id == Approval.id,
        )
        .join(dependencies, dependencies.c.id == ApprovalInput.artifact_id)
        .where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            ApprovalInput.input_role.not_in(
                (
                    "context_refresh_base",
                    "context_replaced_source",
                    "context_removed_source",
                )
            ),
        )
    )
    if replacement_id is not None:
        direct = direct.where(Approval.subject_id != replacement_id)
    dependencies = dependencies.union(direct)
    return select(dependencies.c.id).where(dependencies.c.id != base_id)


async def invalidate_dependent_reviews(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    base_id: UUID,
    replacement_id: UUID,
    now: datetime,
) -> None:
    """Mark dependent reviews stale without altering their historic decisions."""
    await session.execute(
        update(Approval)
        .where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.subject_id.in_(
                dependent_artifact_ids(
                    system_id, version_id, base_id, replacement_id=replacement_id
                )
            ),
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
            Approval.status.in_((ApprovalStatus.APPROVED, ApprovalStatus.PENDING)),
        )
        .values(invalidated_at=now)
    )


async def invalidate_replaced_inputs(
    session: AsyncSession, artifact: Artifact, now: datetime
) -> None:
    """Flag dependent reviews when a newer revision of their input is approved."""
    if artifact.artifact_revision <= 1:
        return
    prior_id = await session.scalar(
        select(Artifact.id)
        .join(Approval, Approval.subject_id == Artifact.id)
        .where(
            Artifact.system_id == artifact.system_id,
            Artifact.introduced_in_version_id == artifact.introduced_in_version_id,
            Artifact.kind == artifact.kind,
            Artifact.artifact_revision < artifact.artifact_revision,
            Approval.system_id == artifact.system_id,
            Approval.system_version_id == artifact.introduced_in_version_id,
            Approval.status == ApprovalStatus.APPROVED,
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
        .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
        .limit(1)
    )
    if prior_id is not None:
        await invalidate_dependent_reviews(
            session,
            artifact.system_id,
            artifact.introduced_in_version_id,
            prior_id,
            artifact.id,
            now,
        )


def policy_approval(records: list[Approval], decision: ContextDecision) -> Approval:
    """Select a pending group only when its recorded project policy allows it."""
    pending = sorted(
        (item for item in records if item.status == ApprovalStatus.PENDING),
        key=lambda item: item.required_role_key,
    )
    if (
        decision is not ContextDecision.APPROVE
        or not pending
        or not all(item.review_optional and not item.reviewer_ids for item in pending)
    ):
        raise ConflictError("This version needs a human review.")
    return pending[0]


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
            select(AccessAssignment)
            .join(User, User.id == AccessAssignment.user_id)
            .where(
                User.id == user_id,
                User.status == UserStatus.ACTIVE,
                or_(
                    AccessAssignment.system_id == system_id,
                    and_(
                        AccessAssignment.workspace_id
                        == select(System.workspace_id)
                        .where(System.id == system_id)
                        .scalar_subquery(),
                        AccessAssignment.role_key == RoleKey.WORKSPACE_ADMIN,
                    ),
                ),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
    )
    by_role = {
        RoleKey(item.role_key): item
        for item in assignments
        if item.workspace_id is None
    }
    pending = sorted(
        (item for item in records if item.status == ApprovalStatus.PENDING),
        key=lambda item: item.required_role_key,
    )
    if not pending:
        raise ConflictError("This baseline has already been decided.")
    actor_id = str(user_id)

    def in_scope(item: Approval) -> bool:
        """Check whether the review is assigned to this actor."""
        return not item.reviewer_ids or actor_id in item.reviewer_ids

    def authority(item: Approval) -> AccessAssignment | None:
        """Find the active assignment that grants this review."""
        if not in_scope(item):
            return None
        return by_role.get(RoleKey(item.required_role_key)) or (
            by_role.get(RoleKey.REVIEWER) if item.reviewer_ids else None
        )

    if not any(in_scope(item) for item in pending):
        raise AuthorizationError("This review is assigned to other reviewers.")
    eligible = [
        (item, assignment)
        for item in pending
        if (assignment := authority(item)) is not None
    ]
    if decision is ContextDecision.APPROVE:
        for item in records:
            if (
                item.status == ApprovalStatus.APPROVED
                and item.approver_id == user_id
                and item.approval_group_id == pending[0].approval_group_id
                and in_scope(item)
            ):
                assignment = eligible[0][1] if eligible else authority(item)
                if assignment is not None:
                    return item, assignment
    if not eligible:
        raise AuthorizationError("A required approval role is missing.")
    return eligible[0]


def record_review_decision(
    records: list[Approval],
    approval: Approval,
    assignment: AccessAssignment | None,
    decision: ContextDecision,
    comment: str | None,
    now: datetime,
) -> bool:
    """Record one human decision and close the other eligible role requests."""
    recorded = approval.status == ApprovalStatus.PENDING
    if recorded:
        if assignment is None:
            policy_approval(records, decision)
        approval.approver_id = assignment.user_id if assignment else None
        approval.authority_assignment_id = assignment.id if assignment else None
        approval.comment = comment if assignment else POLICY_REVIEW_NOTE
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
) -> tuple[ArtifactObject, dict[str, ArtifactObject]]:
    """Return the reviewed object and the inputs used to verify its fingerprint."""
    artifact_object = await session.scalar(
        select(ArtifactObject)
        .execution_options(populate_existing=True)
        .where(ArtifactObject.artifact_id == artifact.id)
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
    )
    if (
        artifact_object is None
        or artifact_object.storage_status != ArtifactStorageStatus.AVAILABLE
        or artifact_object.checksum_sha256 != approval.subject_hash
    ):
        raise ConflictError("The baseline evidence has changed.")
    input_kind = (
        "context_package"
        if artifact.kind == "requirement_baseline"
        else "requirement_baseline"
    )
    current, inputs = await ArtifactEvidenceService.current_inputs(
        session,
        artifact.system_id,
        artifact.introduced_in_version_id,
        conversation_id,
        input_kind,
        deliverable_inputs(artifact.kind),
    )
    if current != approval.input_fingerprint:
        raise ConflictError("The baseline inputs have changed.")
    return artifact_object, inputs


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
    *,
    message_id: UUID | None = None,
    revision_scope: dict | None = None,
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
            **({"id": message_id} if message_id is not None else {}),
            conversation_id=conversation_id,
            sender_id=user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=sequence_no,
            body=body,
            revision_scope=revision_scope,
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
