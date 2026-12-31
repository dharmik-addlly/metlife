"""Database queries and stage rules for exact approved lifecycle evidence.

Queries load approved inputs, artifact objects, and review comments for an exact system
version. The stage rules define the inputs and reviewer roles for each deliverable.
"""

import re
from collections.abc import Collection
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.expression import Exists

from core.v1.storage.artifact_storage import StoredArtifactObject
from model.database.v1 import (
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    Message,
    WorkItem,
)
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactStorageStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError
from utils.v1.review_gates import required_roles as required_roles

RETIRED_SOURCE_ROLES = ("context_replaced_source", "context_removed_source")


def retired_source(roles: tuple[str, ...], status: ApprovalStatus) -> Exists:
    """Match decisions about this exact source in its original project version."""
    return (
        select(ApprovalInput.id)
        .join(Approval, Approval.id == ApprovalInput.approval_id)
        .where(
            ApprovalInput.artifact_id == Artifact.id,
            Approval.system_id == Artifact.system_id,
            Approval.system_version_id == Artifact.introduced_in_version_id,
            ApprovalInput.input_role.in_(roles),
            Approval.status == status,
            *(
                (Approval.superseded_by_id.is_(None), Approval.invalidated_at.is_(None))
                if status == ApprovalStatus.PENDING
                else ()
            ),
        )
        .correlate(Artifact)
        .exists()
    )


def superseded_source() -> Exists:
    """Exclude retired documents from future default source sets."""
    return retired_source(RETIRED_SOURCE_ROLES, ApprovalStatus.APPROVED)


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
    await require_approved_artifacts(
        session,
        system_id,
        version_id,
        [artifact],
        hashes={artifact.id: artifact_object.checksum_sha256},
    )
    return artifact, artifact_object


async def approved_inputs(
    session: AsyncSession, system_id: UUID, version_id: UUID, kinds: tuple[str, ...]
) -> list[tuple[Artifact, ArtifactObject]]:
    """Check every requested gate in two queries and retain fingerprint order."""
    if not kinds:
        return []
    if len(kinds) == 1:
        return [await approved_input(session, system_id, version_id, kinds[0])]
    by_kind, _ = await approved_snapshot(session, system_id, version_id, kinds)
    return [by_kind[kind] for kind in kinds]


async def approved_snapshot(
    session: AsyncSession, system_id: UUID, version_id: UUID, kinds: tuple[str, ...]
) -> tuple[dict[str, tuple[Artifact, ArtifactObject]], dict[UUID, Approval]]:
    """Return current objects and the sign-offs that verified those exact bytes."""
    # Match approved_input's tie break: choose the artifact before its newest object.
    regression = "build_candidate" in kinds
    by_kind = await latest_artifact_objects(
        session, system_id, version_id, kinds, artifact_first=True, refresh=regression
    )
    for kind in kinds:
        if kind not in by_kind:
            raise ConflictError(f"No {kind.replace('_', ' ')} is available.")
        if (
            regression
            and by_kind[kind][1].storage_status != ArtifactStorageStatus.AVAILABLE
        ):
            raise ConflictError(
                f"The approved {kind.replace('_', ' ')} is unavailable."
            )
    approvals = await require_approved_artifacts(
        session,
        system_id,
        version_id,
        [a for a, _ in by_kind.values()],
        hashes={a.id: obj.checksum_sha256 for a, obj in by_kind.values()},
        refresh=regression,
    )
    return by_kind, approvals


async def require_approved_artifacts(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifacts: list[Artifact],
    *,
    hashes: dict[UUID, str] | None = None,
    refresh: bool = False,
) -> dict[UUID, Approval]:
    """Require one eligible sign-off on every completed review gate."""
    if not artifacts:
        return {}
    eligible = {artifact.id: required_roles(artifact.kind) for artifact in artifacts}
    approved = {}
    incomplete = set()
    # A legacy signature identifies the reviewed bytes only if every stored
    # copy agrees. COALESCE evaluates the correlated query only for legacy rows.
    bound_hash = Approval.subject_hash
    if hashes is not None:
        first = func.min(ArtifactObject.checksum_sha256)
        legacy_hash = (
            select(first)
            .where(ArtifactObject.artifact_id == Approval.subject_id)
            .having(first == func.max(ArtifactObject.checksum_sha256))
            .correlate(Approval)
            .scalar_subquery()
        )
        bound_hash = func.coalesce(Approval.subject_hash, legacy_hash)
    rows = await session.execute(
        select(Approval, bound_hash)
        .execution_options(populate_existing=refresh)
        .where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.subject_id.in_(eligible),
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
        )
    )
    for approval, reviewed_hash in rows:
        artifact_id = approval.subject_id
        if approval.required_role_key in eligible[artifact_id]:
            if approval.status == ApprovalStatus.APPROVED:
                if hashes is not None and reviewed_hash != hashes[artifact_id]:
                    raise ConflictError(
                        "The approved input differs from the reviewed artifact."
                    )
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
    refresh: bool = False,
) -> dict[str, tuple[Artifact, ArtifactObject]]:
    """Select the latest object per kind in one project-version snapshot."""
    if not kinds:
        return {}
    rows = await session.execute(
        select(Artifact, ArtifactObject)
        .ext(distinct_on(Artifact.kind))
        .execution_options(populate_existing=refresh)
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
