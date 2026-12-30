"""Preserve the current project upload inventory independently of prompt selection.

The authenticated source metadata query already supplies every current and
replaced object. This record stores identities and eligibility only and never
opens an unselected document or exposes its contents to a provider.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from core.v1.services.context.source_context_builder import _SourceMetadata


@dataclass(frozen=True, slots=True)
class ProjectSource:
    """Identify a version of a governed upload with its eligibility attributes."""

    artifact_id: str
    category: str
    object_id: str | None
    checksum: str | None
    scan: str
    storage: str | None
    classification: str
    superseded: bool


@dataclass(frozen=True, slots=True)
class ProjectSourceManifest:
    """Identify the complete source metadata observed under one authorized project."""

    project: str
    version: str
    identity: str
    sources: tuple[ProjectSource, ...]

    def record(self) -> dict:
        """Return the metadata-only historical inventory for a private checkpoint."""
        return {
            "project": self.project,
            "version": self.version,
            "sha256": self.identity,
            "sources": [asdict(source) for source in self.sources],
        }


def project_manifest(
    project: UUID, version: UUID, metadata: list[_SourceMetadata]
) -> ProjectSourceManifest:
    """Snapshot the full project metadata before applying the caller's selection."""
    sources = tuple(
        ProjectSource(
            str(item.artifact_id),
            item.category,
            str(item.object_id) if item.object_id else None,
            item.checksum_sha256,
            item.scan_status.value,
            item.storage_status.value if item.storage_status else None,
            item.classification.value,
            item.superseded,
        )
        for item in metadata
    )
    projection = [str(project), str(version), [asdict(source) for source in sources]]
    digest = hashlib.sha256(
        json.dumps(projection, separators=(",", ":")).encode()
    ).hexdigest()
    return ProjectSourceManifest(str(project), str(version), digest, sources)
