"""Resolve older test-plan approval holds using the exact two saved artifacts.

The review page and the approval handlers apply the same policy without editing
historical decisions or regenerating a test plan.
"""

import re
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.v1.services.lifecycle.deliverable import PENDING_TEST_DECISIONS
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.database.v1 import Approval, ApprovalInput, Artifact, ArtifactObject
from utils.v1.errors import DomainError


async def saved_test_plan_coverage(
    session: AsyncSession,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage | None = None,
) -> dict[str, list[dict]] | None:
    """Only read objects bound to the pending decision and its requirements input."""
    from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
    from core.v1.services.requirements.baseline_contract import saved_cases
    from core.v1.services.requirements.case_coverage import assess_test_coverage

    requirements = aliased(ArtifactObject)
    rows = (
        await session.execute(
            select(ArtifactObject, requirements)
            .select_from(Approval)
            .join(Artifact, Artifact.id == Approval.subject_id)
            .join(
                ArtifactObject,
                (ArtifactObject.artifact_id == Artifact.id)
                & (ArtifactObject.checksum_sha256 == Approval.subject_hash),
            )
            .join(ApprovalInput, ApprovalInput.approval_id == Approval.id)
            .join(
                requirements,
                (requirements.id == ApprovalInput.artifact_object_id)
                & (requirements.checksum_sha256 == ApprovalInput.input_hash),
            )
            .where(
                Approval.system_id == system_id,
                Artifact.system_id == system_id,
                Artifact.kind == "test_case_baseline",
                Artifact.id == artifact_id,
                Approval.status == "pending",
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
                Approval.scope_text == PENDING_TEST_DECISIONS,
                ApprovalInput.input_role == "requirement_baseline",
            )
            .distinct()
        )
    ).all()
    if len(rows) != 1:
        return None
    case_obj, req_obj = rows[0]
    try:
        case_md, req_md = await ArtifactEvidenceService.read_texts(
            storage or get_artifact_storage(), [case_obj, req_obj]
        )
    except DomainError, OSError, UnicodeError:
        return None
    cases = saved_cases(case_md)
    keys = set(re.findall(r"(?m)^### (REQ-\d+-SC-\d+)\b", req_md))
    if not keys or not cases:
        return None
    return assess_test_coverage(req_md, keys, cases.values())


async def case_approval_blocked(
    session: AsyncSession,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage | None = None,
) -> bool:
    """Keep an existing hold when the signed inputs cannot establish its scope."""
    coverage = await saved_test_plan_coverage(session, system_id, artifact_id, storage)
    return coverage is None or bool(coverage["blocked"])
