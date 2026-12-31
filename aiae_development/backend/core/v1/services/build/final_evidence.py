"""Read and qualify actual final regression evidence for handover exports.

The handover boundary requires a current QA decision on matching source and test
hashes. Artifact reads use the same tenant and checksum checks as other
deliverables.
"""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.final_testing import (
    FinalTestReport,
    require_build_inputs,
    require_matching_runtime,
    require_passing_regression,
)
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.github.delivery import lock_current_build, require_passing_build
from core.v1.services.lifecycle.artifact_reader import ReviewedArtifactReader
from core.v1.services.lifecycle.evidence_queries import (
    approved_snapshot,
    deliverable_inputs,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject, Execution
from utils.v1.errors import ConflictError


class FinalTestReader(ReviewedArtifactReader[FinalTestReport]):
    """Expose immutable native test results through the standard artifact boundary."""

    artifact_kind = "final_test_report"
    schema = FinalTestReport


@dataclass(frozen=True)
class HandoverEvidence:
    """The approved Build and QA result with their exact upstream objects."""

    bundle: BuildBundle
    report: FinalTestReport
    regression: ArtifactObject
    inputs: dict[UUID, ArtifactObject]
    baseline: Artifact


async def approved_final_report(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    build_artifact_id: UUID,
    storage: ArtifactStorage,
    *,
    verified_cache: Path,
) -> HandoverEvidence:
    """Check each approval and its own comments against one locked snapshot."""
    latest = await lock_current_build(
        session, principal, system_id, build_artifact_id, write=False
    )
    version_id = latest.introduced_in_version_id
    kinds = (
        "requirement_baseline",
        *deliverable_inputs("final_test_report"),
        "final_test_report",
    )
    rows, approvals = await approved_snapshot(session, system_id, version_id, kinds)
    objects = {kind: obj for kind, (_, obj) in rows.items()}
    build = objects["build_candidate"]
    final = objects["final_test_report"]
    if (
        build.artifact_id != build_artifact_id
        or approvals[final.artifact_id].gate_key != "final_tests"
    ):
        raise ConflictError("The approved build or its final evidence is unavailable.")
    threads = dict(
        (
            await session.execute(
                select(Execution.output_artifact_id, Execution.thread_id).where(
                    Execution.system_id == system_id,
                    Execution.system_version_id == version_id,
                    Execution.output_artifact_id.in_(
                        [build_artifact_id, final.artifact_id]
                    ),
                )
            )
        ).all()
    )
    for kind in ("build_candidate", "final_test_report"):
        obj = objects[kind]
        approval = approvals[obj.artifact_id]
        thread = threads.get(obj.artifact_id)
        if not thread or approval.subject_hash != obj.checksum_sha256:
            raise ConflictError("Approved execution evidence is missing or changed.")
        current = await ArtifactEvidenceService.snapshot_fingerprint(
            session,
            version_id,
            UUID(thread),
            objects,
            "requirement_baseline",
            deliverable_inputs(kind),
        )
        if current != approval.input_fingerprint:
            raise ConflictError("The baseline inputs have changed.")

    bundle, report = await read_verified_regression(
        storage, objects, final, verified_cache=verified_cache
    )
    inputs = {
        obj.id: obj
        for kind, obj in objects.items()
        if kind not in {"build_candidate", "final_test_report"}
    }
    return HandoverEvidence(
        bundle, report, final, inputs, rows["requirement_baseline"][0]
    )


async def read_verified_regression(
    storage: ArtifactStorage,
    objects: dict[str, ArtifactObject],
    final: ArtifactObject,
    *,
    verified_cache: Path | None = None,
) -> tuple[BuildBundle, FinalTestReport]:
    """Bind the stored report to the exact executable checks and approved source."""
    build = objects["build_candidate"]
    build_text, final_text = await ArtifactEvidenceService.read_texts(
        storage, [build, final], verified_cache=verified_cache
    )
    bundle = BuildBundle.model_validate_json(build_text)
    require_build_inputs(
        bundle,
        {
            kind: (obj.artifact_id, obj.id, obj.checksum_sha256)
            for kind, obj in objects.items()
            if kind not in {"build_candidate", "final_test_report"}
        },
    )
    require_passing_build(bundle)
    report = FinalTestReport.model_validate_json(final_text)
    require_matching_runtime(report.check, bundle.checks[-1])
    require_passing_regression(report, bundle)
    if (
        report.build_artifact_id != build.artifact_id
        or report.source_sha256 != files_hash(bundle.project.files)
        or report.check.project_sha256 != report.source_sha256
        or report.check.verification_sha256 != files_hash(bundle.verification.files)
    ):
        raise ConflictError(
            "Run and approve final regression on the current build before handover."
        )
    return bundle, report
