"""Database queries and stage rules for exact approved lifecycle evidence.

Queries load approved inputs, artifact objects, and review comments for an exact system
version. The stage rules define the inputs and reviewer roles for each deliverable.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import Approval, Artifact, ArtifactObject, Message
from utils.v1.enum import (
    ApprovalStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ConflictError


async def approved_input(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact_kind: str,
) -> tuple[Artifact, ArtifactObject]:
    """Load and return the approved input."""
    latest_object = (
        select(ArtifactObject.id)
        .where(ArtifactObject.artifact_id == Artifact.id)
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
        .correlate(Artifact)
        .scalar_subquery()
    )
    row = (
        await session.execute(
            select(Artifact, ArtifactObject)
            .join(ArtifactObject, ArtifactObject.id == latest_object)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == artifact_kind,
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
            .limit(1)
        )
    ).one_or_none()
    if row is None:
        label = artifact_kind.replace("_", " ")
        raise ConflictError(f"No {label} is available.")
    artifact, artifact_object = row
    await require_approved_artifacts(session, system_id, version_id, [artifact])
    return artifact, artifact_object


async def require_approved_artifacts(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifacts: list[Artifact],
) -> dict[UUID, Approval]:
    """Require one eligible sign-off on every completed review gate."""
    if not artifacts:
        return {}
    eligible = {artifact.id: required_roles(artifact.kind) for artifact in artifacts}
    approved = {}
    incomplete = set()
    for approval in await session.scalars(
        select(Approval).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.subject_id.in_(eligible),
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
    ):
        artifact_id = approval.subject_id
        if approval.required_role_key in eligible[artifact_id]:
            if approval.status == ApprovalStatus.APPROVED:
                approved.setdefault(artifact_id, approval)
            else:
                incomplete.add(artifact_id)
    if incomplete or eligible.keys() - approved.keys():
        raise ConflictError("The required input approvals are incomplete.")
    return approved


async def latest_artifact_object(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact_kind: str,
) -> tuple[Artifact, ArtifactObject] | None:
    """Load and return the latest artifact object."""
    row = (
        await session.execute(
            select(Artifact, ArtifactObject)
            .join(ArtifactObject, ArtifactObject.artifact_id == Artifact.id)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == artifact_kind,
            )
            .order_by(
                Artifact.artifact_revision.desc(),
                ArtifactObject.created_at.desc(),
            )
            .limit(1)
        )
    ).one_or_none()
    return None if row is None else (row[0], row[1])


async def review_comments(
    session: AsyncSession, conversation_id: UUID
) -> tuple[Message, ...]:
    """Review comments and return its evidence."""
    return tuple(
        await session.scalars(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.sender_type == MessageSenderType.USER,
                Message.message_kind == MessageKind.COMMENT,
            )
            .order_by(Message.sequence_no)
        )
    )


def required_roles(artifact_kind: str) -> tuple[RoleKey, ...]:
    """Return the roles eligible to approve the artifact."""
    if artifact_kind == "final_test_report":
        return (RoleKey.QA_LEAD,)
    if artifact_kind == "architecture_design":
        return (RoleKey.TECHNICAL_OWNER, RoleKey.BUSINESS_OWNER)
    if artifact_kind == "synthetic_dataset":
        return (RoleKey.DATA_OWNER, RoleKey.QA_LEAD)
    if artifact_kind == "build_candidate":
        return (RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD)
    if artifact_kind == "understanding":
        return (RoleKey.DATA_OWNER,)
    if artifact_kind == "context_package":
        return (RoleKey.DATA_OWNER,)
    if artifact_kind == "requirement_baseline":
        return (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
    if artifact_kind in {"html_prototype", "implementation_plan"}:
        return (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
    if artifact_kind == "test_case_baseline":
        return (RoleKey.QA_LEAD, RoleKey.BUSINESS_OWNER)
    if artifact_kind == "data_mapping_feasibility":
        return (RoleKey.DATA_OWNER, RoleKey.BUSINESS_OWNER)
    if artifact_kind in {"data_flow_design", "entity_relationship_design"}:
        return (RoleKey.DATA_OWNER, RoleKey.TECHNICAL_OWNER)
    raise ValueError("Unsupported Requirements evidence kind.")


def deliverable_inputs(artifact_kind: str) -> tuple[str, ...]:
    """Return the exact supplemental evidence required by each reviewed deliverable."""
    design = (
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
    )
    common = ("context_package", *design)
    if artifact_kind == "architecture_design":
        return common
    if artifact_kind == "test_case_baseline":
        return (*design, "architecture_design")
    if artifact_kind == "html_prototype":
        return (*common, "architecture_design", "test_case_baseline")
    if artifact_kind == "synthetic_dataset":
        return (*common, "architecture_design", "test_case_baseline", "html_prototype")
    if artifact_kind == "implementation_plan":
        return (
            *common,
            "architecture_design",
            "test_case_baseline",
            "html_prototype",
            "synthetic_dataset",
        )
    if artifact_kind == "final_test_report":
        return (*deliverable_inputs("build_candidate"), "build_candidate")
    if artifact_kind in {"build_candidate", "task_build_candidate"}:
        return (
            *common,
            "architecture_design",
            "test_case_baseline",
            "html_prototype",
            "synthetic_dataset",
            "implementation_plan",
        )
    return ()


def deliverable_stage(artifact_kind: str) -> LifecycleStage:
    """Select the owning stage for a generated baseline, plan or prototype."""
    return {
        "understanding": LifecycleStage.CONTEXT,
        "context_package": LifecycleStage.CONTEXT,
        "build_candidate": LifecycleStage.BUILD,
        "task_build_candidate": LifecycleStage.BUILD,
        "requirement_baseline": LifecycleStage.REQUIREMENTS,
        "implementation_plan": LifecycleStage.PLANNING,
        "html_prototype": LifecycleStage.INTERACTIVE_PROTOTYPE,
        "architecture_design": LifecycleStage.SOLUTION_DESIGN,
        "synthetic_dataset": LifecycleStage.SYNTHETIC_DATA,
        "test_case_baseline": LifecycleStage.TEST_CASES,
        "final_test_report": LifecycleStage.TEST,
    }.get(artifact_kind, LifecycleStage.DATA_DESIGN)
