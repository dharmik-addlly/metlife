"""Database queries and stage rules for exact approved lifecycle evidence.

Queries load approved inputs, artifact objects, and review comments for an exact system
version. The stage rules define the inputs and reviewer roles for each deliverable.
"""

import re
from collections.abc import Collection
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.storage.artifact_storage import StoredArtifactObject
from model.database.v1 import Approval, Artifact, ArtifactObject, Message, WorkItem
from utils.v1.enum import (
    ApprovalStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError
from utils.v1.review_gates import required_roles as required_roles


async def requirement_titles(
    session: AsyncSession, version_id: UUID, revisions: set[int]
) -> dict[int, dict[str, str]]:
    """Return the display labels for each exact revision."""
    titles: dict[int, dict[str, str]] = {}
    if revisions:
        rows = await session.execute(
            select(WorkItem.item_revision, WorkItem.item_key, WorkItem.title).where(
                WorkItem.system_version_id == version_id,
                WorkItem.item_type == "requirement",
                WorkItem.item_revision.in_(revisions),
            )
        )
        for revision, key, title in rows:
            titles.setdefault(revision, {})[key] = title
    return titles


def display_titles(markdown: str, titles: dict[str, str]) -> str:
    """Project labels onto headings only, preserving the original evidence bytes."""
    return re.sub(
        r"(?m)^## (REQ-[0-9]{3,}) · [^\n]+",
        lambda m: f"## {m[1]} · {titles[m[1]]}" if m[1] in titles else m[0],
        markdown,
    )


def approved_requirement_items(
    version_id: UUID, artifact_id: UUID
) -> Select[tuple[WorkItem]]:
    """Query the approved stories belonging to an exact requirement baseline."""
    revision = (
        select(Artifact.artifact_revision)
        .where(
            Artifact.id == artifact_id,
            Artifact.introduced_in_version_id == version_id,
            Artifact.kind == "requirement_baseline",
        )
        .scalar_subquery()
    )
    return select(WorkItem).where(
        WorkItem.system_version_id == version_id,
        WorkItem.item_type == "requirement",
        WorkItem.status == "approved",
        WorkItem.item_revision == revision,
    )


async def artifact_for_stored_object(
    session: AsyncSession, stored: StoredArtifactObject
) -> UUID | None:
    """Find the durable owner before deleting bytes after an uncertain commit."""
    return await session.scalar(
        select(ArtifactObject.artifact_id)
        .where(
            ArtifactObject.container_name == stored.container_name,
            ArtifactObject.object_key == stored.object_key,
        )
        .limit(1)
    )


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


async def approved_inputs(
    session: AsyncSession, system_id: UUID, version_id: UUID, kinds: tuple[str, ...]
) -> list[tuple[Artifact, ArtifactObject]]:
    """Check every requested gate in two queries and retain fingerprint order."""
    if not kinds:
        return []
    if len(kinds) == 1:
        return [await approved_input(session, system_id, version_id, kinds[0])]
    # Match approved_input's tie break: choose the artifact before its newest object.
    by_kind = await latest_artifact_objects(
        session, system_id, version_id, kinds, artifact_first=True
    )
    for kind in kinds:
        if kind not in by_kind:
            raise ConflictError(f"No {kind.replace('_', ' ')} is available.")
    await require_approved_artifacts(
        session, system_id, version_id, [a for a, _ in by_kind.values()]
    )
    return [by_kind[kind] for kind in kinds]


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


async def latest_artifact_objects(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    kinds: Collection[str],
    *,
    artifact_first: bool = False,
) -> dict[str, tuple[Artifact, ArtifactObject]]:
    """Select the latest object per kind in one project-version snapshot."""
    if not kinds:
        return {}
    rows = await session.execute(
        select(Artifact, ArtifactObject)
        .ext(distinct_on(Artifact.kind))
        .join(ArtifactObject, ArtifactObject.artifact_id == Artifact.id)
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            Artifact.kind.in_(kinds),
        )
        .order_by(
            Artifact.kind,
            Artifact.artifact_revision.desc(),
            *([Artifact.id.desc()] if artifact_first else []),
            ArtifactObject.created_at.desc(),
            ArtifactObject.id.desc(),
        )
    )
    return {artifact.kind: (artifact, stored) for artifact, stored in rows}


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
                ArtifactObject.id.desc(),
            )
            .limit(1)
        )
    ).one_or_none()
    return None if row is None else (row[0], row[1])


async def require_current_draft(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    kind: str,
    expected_id: UUID | None,
) -> None:
    """Compare the draft read before generation under the version write lock."""
    latest = await latest_artifact_object(session, system_id, version_id, kind)
    if (latest[0].id if latest else None) != expected_id:
        raise ConflictError("A newer artifact was saved during this operation.")


async def review_comments(
    session: AsyncSession, conversation_id: UUID, *, limit: int | None = None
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
            .limit(limit)
        )
    )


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
