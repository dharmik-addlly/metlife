"""Read and qualify actual final regression evidence for handover exports.

The handover boundary requires a current QA decision on matching source and test
hashes. Artifact reads use the same tenant and checksum checks as other
deliverables.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.final_testing import (
    FinalTestReport,
    require_matching_runtime,
)
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.lifecycle.artifact_reader import ReviewedArtifactReader
from core.v1.services.lifecycle.decision_records import require_fresh
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.database.v1 import Approval, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError


class FinalTestReader(ReviewedArtifactReader[FinalTestReport]):
    """Expose immutable native test results through the standard artifact boundary."""

    artifact_kind = "final_test_report"
    schema = FinalTestReport


async def approved_final_report(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    build_artifact_id: UUID,
    bundle: BuildBundle,
    storage: ArtifactStorage,
) -> tuple[FinalTestReport, tuple[UUID, str]]:
    """Return exact QA evidence for an already-authorized project version."""
    artifact, obj = await approved_input(
        session, system_id, version_id, "final_test_report"
    )
    if obj.storage_status != ArtifactStorageStatus.AVAILABLE:
        raise ConflictError("The approved final regression is unavailable.")
    report = FinalTestReport.model_validate_json(
        await ArtifactEvidenceService.read_verified(storage, obj)
    )
    require_matching_runtime(report.check, bundle.checks[-1])
    approval = await session.scalar(
        select(Approval).where(
            Approval.subject_id == artifact.id,
            Approval.system_version_id == version_id,
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
            Approval.system_id == system_id,
            Approval.gate_key == "final_tests",
            Approval.status == "approved",
        )
    )
    execution = await session.scalar(
        select(Execution).where(
            Execution.output_artifact_id == artifact.id,
            Execution.system_id == system_id,
        )
    )
    if (
        not report.passed
        or not report.check.passed
        or report.build_artifact_id != build_artifact_id
        or report.source_sha256 != files_hash(bundle.project.files)
        or report.check.project_sha256 != report.source_sha256
        or report.check.verification_sha256 != files_hash(bundle.verification.files)
        or approval is None
        or execution is None
    ):
        raise ConflictError(
            "Run and approve final regression on the current build before handover."
        )
    await require_fresh(session, artifact, approval, UUID(execution.thread_id))
    return report, (obj.id, obj.checksum_sha256)
