"""Persistence helpers for Requirements-stage human decisions.

These helpers load current artifacts and approval records, verify freshness and record
reviewer feedback. They are shared by requirement and test-case decision paths.
"""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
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
) -> tuple[Approval, AccessAssignment]:
    """Load the approval assigned to the current actor for approval."""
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
    approval = next(
        (
            item
            for item in records
            if ApprovalStatus(item.status) is ApprovalStatus.PENDING
            and RoleKey(item.required_role_key) in by_role
        ),
        None,
    )
    if approval is None:
        if any(
            ApprovalStatus(item.status) is ApprovalStatus.PENDING for item in records
        ):
            raise AuthorizationError("A required approval role is missing.")
        raise ConflictError("This baseline has already been decided.")
    return approval, by_role[RoleKey(approval.required_role_key)]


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
    current = await RequirementsEvidenceService.current_fingerprint(
        session,
        artifact.system_id,
        artifact.introduced_in_version_id,
        conversation_id,
        input_kind,
        (
            (
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
            )
            if artifact.kind == "test_case_baseline"
            else ()
        ),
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
