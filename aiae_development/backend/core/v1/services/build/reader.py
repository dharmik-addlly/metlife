"""Read source bundles and export Git-free applications as ZIP archives.

The shared reader enforces system visibility and verifies stored bytes. Export uses
saved source snapshots rather than trusting a client path or mutable worker folder.
"""

import hashlib
import json
from difflib import unified_diff
from io import BytesIO
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.schemas import BuildBundle, BuildDetails, ProjectFile
from core.v1.services.lifecycle.artifact_reader import ReviewedArtifactReader
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal


class BuildReader(ReviewedArtifactReader[BuildBundle]):
    """Expose versioned build source and real execution evidence."""

    artifact_kind = "build_candidate"
    schema = BuildBundle

    @classmethod
    async def detail(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
    ) -> BuildBundle:
        """Read display metadata independently of the executable runtime contract."""
        return await cls.bundle(
            session,
            principal,
            system_id,
            artifact_id,
            storage,
            view_schema=BuildDetails,
        )

    @staticmethod
    def source_zip(bundle: BuildBundle) -> bytes:
        """Deliver application files without duplicating source inside QA records."""
        summary = {
            "status": bundle.status,
            "blocking_reason": bundle.blocking_reason,
            "runtime_id": bundle.project.runtime_id,
            "source_manifest": BuildReader._manifest(bundle.project.files),
            "checks": [
                check.model_dump(exclude={"log", "test_reports", "command_results"})
                for check in bundle.checks
            ],
            "qa_download": "qa.zip",
        }
        return BuildReader._zip(
            [
                ("project/" + f.path, f.content, f.executable)
                for f in bundle.project.files
            ]
            + [("build-summary.json", json.dumps(summary, indent=2), False)]
        )

    @staticmethod
    def qa_zip(bundle: BuildBundle) -> bytes:
        """Preserve verification and diagnostics with source hashes and mutant diffs."""
        return BuildReader._zip(BuildReader.qa_files(bundle))

    @staticmethod
    def qa_files(bundle: BuildBundle) -> list[tuple[str, str | bytes, bool]]:
        """Return QA entries for direct inclusion in a larger handover archive."""
        evidence = bundle.model_dump(
            mode="json",
            exclude={
                "project": {"files"},
                "verification": {"files"},
                "verification_experiments": {"__all__": {"mutant": {"files"}}},
            },
        )
        evidence["source_manifest"] = BuildReader._manifest(bundle.project.files)
        files = [
            ("verification/" + f.path, f.content, f.executable)
            for f in bundle.verification.files
        ]
        baseline = {f.path: f.content for f in bundle.project.files}
        for index, experiment in enumerate(bundle.verification_experiments):
            mutant = {f.path: f.content for f in experiment.mutant.files}
            patch = "".join(
                line
                if line.endswith("\n")
                else line + "\n\\ No newline at end of file\n"
                for path in sorted(baseline.keys() | mutant.keys())
                for line in unified_diff(
                    baseline.get(path, "").splitlines(keepends=True),
                    mutant.get(path, "").splitlines(keepends=True),
                    fromfile="project/" + path,
                    tofile="mutant/" + path,
                )
            )
            files.append((f"mutations/{index}.patch", patch, False))
            evidence["verification_experiments"][index]["source_manifest"] = (
                BuildReader._manifest(experiment.mutant.files)
            )
        files.append(("build-evidence.json", json.dumps(evidence, indent=2), False))
        return files

    @staticmethod
    def _manifest(files: list[ProjectFile]) -> list[dict]:
        """Identify exact source bytes and executable modes without embedding code."""
        return [
            {
                "path": file.path,
                "sha256": hashlib.sha256(file.content.encode()).hexdigest(),
                "executable": file.executable,
            }
            for file in files
        ]

    @staticmethod
    def _zip(files: list[tuple[str, str | bytes, bool]]) -> bytes:
        """Preserve source bytes and executable permissions in either download."""
        output = BytesIO()
        with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            for path, content, executable in files:
                entry = ZipInfo(path)
                entry.create_system = 3
                entry.compress_type = ZIP_DEFLATED
                entry.external_attr = (0o100755 if executable else 0o100644) << 16
                archive.writestr(entry, content)
        return output.getvalue()
