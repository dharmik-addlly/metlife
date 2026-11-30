"""Read and qualify actual final regression evidence for handover exports.

The handover boundary requires a current QA decision on matching source and test
hashes. Artifact reads use the same tenant and checksum checks as other
deliverables.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# final_testing imports handover CSV helpers only at run time.
from core.v1.services.build.final_testing import FinalTestReport
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.requirements.artifact_reader import ReviewedArtifactReader
from core.v1.services.requirements.decision_records import require_fresh
from core.v1.services.requirements.evidence_queries import approved_input
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Approval, Execution
from utils.v1.errors import ConflictError


class FinalTestReader(ReviewedArtifactReader[FinalTestReport]):
    """Expose immutable native test results through the standard artifact boundary."""

    artifact_kind = "final_test_report"
    schema = FinalTestReport


async def approved_final_report(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    version_id: UUID,
    build_artifact_id: UUID,
    bundle: BuildBundle,
    storage: ArtifactStorage,
) -> FinalTestReport:
    """Require current passing QA-approved evidence on these exact source bytes."""
    artifact, obj = await approved_input(
        session, system_id, version_id, "final_test_report"
    )
    report = await FinalTestReader.bundle(
        session, principal, system_id, artifact.id, storage
    )
    approval = await session.scalar(
        select(Approval).where(
            Approval.subject_id == artifact.id,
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
        or approval is None
        or execution is None
    ):
        raise ConflictError(
            "Run and approve final regression on the current build before handover."
        )
    await require_fresh(session, artifact, approval, UUID(execution.thread_id))
    return report
