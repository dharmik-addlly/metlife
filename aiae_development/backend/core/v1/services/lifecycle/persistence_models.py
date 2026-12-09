"""Build lifecycle persistence records from a validated deliverable.

These builders convert validated drafts into database work items, approvals, inputs and
traceability links. They construct records only; transaction control remains with
ArtifactPersistence.
"""

import hashlib
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from model.database.v1 import (
    Approval,
    ApprovalInput,
    Artifact,
    EvidenceLink,
    WorkItem,
    WorkItemDependency,
)
from utils.v1.enum import ApprovalStatus, RoleKey
from utils.v1.errors import ConflictError


def work_items(
    version_id: UUID,
    revision: int,
    rendered: RenderedDeliverable,
) -> list[WorkItem]:
    """Build the work-item records for items."""
    return [
        WorkItem(
            id=uuid4(),
            system_version_id=version_id,
            item_revision=revision,
            item_type=draft.item_type,
            item_key=draft.item_key,
            title=draft.title,
            description=draft.description,
            acceptance_criteria=draft.acceptance_criteria,
            status="pending_review",
        )
        for draft in rendered.work_items
    ]


def approvals(
    system_id: UUID,
    evidence: ApprovedEvidence,
    artifact_id: UUID,
    artifact_hash: str,
    requested_by_id: UUID,
    artifact_kind: str,
    gate_key: str,
    roles: tuple[RoleKey, ...],
    *,
    review_optional: bool = False,
    assigned_user_ids: list[str] | None = None,
) -> list[Approval]:
    """Build the approval records for module."""
    group_id = uuid4()
    return [
        Approval(
            id=uuid4(),
            approval_group_id=group_id,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            gate_key=gate_key,
            subject_type=artifact_kind,
            subject_id=artifact_id,
            required_role_key=role,
            evidence_artifact_id=artifact_id,
            requested_by_id=requested_by_id,
            status=ApprovalStatus.PENDING,
            review_optional=review_optional,
            assigned_user_ids=assigned_user_ids,
            subject_hash=artifact_hash,
            input_fingerprint=evidence.fingerprint,
            scope_text=f"Exact {artifact_kind.replace('_', ' ')} revision",
        )
        for role in roles
    ]


def approval_inputs(
    system_id: UUID,
    evidence: ApprovedEvidence,
    records: list[Approval],
) -> list[ApprovalInput]:
    """Build the approval input records for inputs."""
    evidence_items = (
        (
            evidence.artifact_id,
            evidence.object_id,
            evidence.source.category,
            evidence.checksum_sha256,
        ),
        *(
            (
                item.artifact_id,
                item.object_id,
                item.source.category,
                item.checksum_sha256,
            )
            for item in evidence.additional
        ),
    )
    records_by_approval = [
        ApprovalInput(
            system_id=system_id,
            approval_id=approval.id,
            artifact_id=artifact_id,
            artifact_object_id=object_id,
            input_role=category,
            input_hash=checksum,
        )
        for approval in records
        for artifact_id, object_id, category, checksum in evidence_items
    ]
    if evidence.prior is None:
        return records_by_approval
    records_by_approval.extend(
        ApprovalInput(
            system_id=system_id,
            approval_id=approval.id,
            artifact_id=evidence.prior.artifact_id,
            artifact_object_id=evidence.prior.object_id,
            input_role=evidence.prior.source.category,
            input_hash=evidence.prior.checksum_sha256,
        )
        for approval in records
    )
    return records_by_approval


async def add_traceability(
    session: AsyncSession,
    system_id: UUID,
    evidence: ApprovedEvidence,
    rendered: RenderedDeliverable,
    records: list[WorkItem],
) -> None:
    """Record traceability in the authoritative store."""
    by_key: dict[str, UUID] = {item.item_key: item.id for item in records}
    if any(draft.dependency_keys for draft in rendered.work_items):
        baseline = await session.get(Artifact, evidence.artifact_id)
        requirements = await session.execute(
            select(WorkItem.item_key, WorkItem.id).where(
                WorkItem.system_version_id == evidence.system_version_id,
                WorkItem.item_type == "requirement",
                WorkItem.status == "approved",
                WorkItem.item_revision == baseline.artifact_revision,
            )
        )
        by_key.update({key: item_id for key, item_id in requirements})
    links: list[EvidenceLink] = []
    dependencies: list[WorkItemDependency] = []
    for draft, item in zip(rendered.work_items, records, strict=True):
        locator = ", ".join(draft.references)
        for artifact_id, object_id in (
            (evidence.artifact_id, evidence.object_id),
            *((value.artifact_id, value.object_id) for value in evidence.additional),
        ):
            links.append(
                EvidenceLink(
                    system_id=system_id,
                    work_item_id=item.id,
                    artifact_id=artifact_id,
                    artifact_object_id=object_id,
                    locator_type="artifact_reference",
                    locator_value=locator,
                    evidence_role="supports",
                    excerpt_hash=hashlib.sha256(
                        f"{artifact_id}:{locator}".encode()
                    ).hexdigest(),
                )
            )
        for key in draft.dependency_keys:
            target_id = by_key.get(key)
            if target_id is None:
                raise ConflictError(
                    "A work item references an unavailable requirement."
                )
            dependencies.append(
                WorkItemDependency(
                    system_version_id=evidence.system_version_id,
                    work_item_id=item.id,
                    depends_on_work_item_id=target_id,
                    dependency_type=(
                        "requires"
                        if draft.item_type == "implementation_task"
                        else "validates"
                    ),
                )
            )
        for key in draft.prerequisite_keys:
            target_id = by_key.get(key)
            if target_id is None:
                raise ConflictError("A task prerequisite is unavailable.")
            dependencies.append(
                WorkItemDependency(
                    system_version_id=evidence.system_version_id,
                    work_item_id=item.id,
                    depends_on_work_item_id=target_id,
                    dependency_type="requires",
                )
            )
    session.add_all([*links, *dependencies])
