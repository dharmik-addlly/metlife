"""Preview item-level revision dependencies under the unchanged approval policy.

Start with authorized, current downstream approval records. Report narrower
verification candidates only from their exact checked bytes. Missing, unreadable
or ambiguous item links leave the corresponding stages on broader review.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.lifecycle.dependency_graph import REFERENCE
from core.v1.services.lifecycle.evidence_index import ProjectReferences, index_source
from core.v1.services.lifecycle.evidence_queries import latest_artifact_objects
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.database.v1 import Artifact
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus
from utils.v1.errors import BadRequestError, DomainError


async def item_impact(
    session: AsyncSession,
    storage: ArtifactStorage,
    system_id: UUID,
    version_id: UUID,
    base_id: UUID,
    target: str,
    affected: list[dict],
) -> list[dict]:
    """Report affected indexed owners, widening where the verified graph is
    incomplete.
    """
    if not REFERENCE.fullmatch(target) or len(target) > 80:
        raise BadRequestError("Choose a stable item ID from this artifact.")
    if not affected:
        return affected
    base = await session.get(Artifact, base_id)
    if (
        base is None
        or base.introduced_in_version_id != version_id
        or base.system_id != system_id
    ):
        raise BadRequestError("The artifact does not belong to this working version.")
    requested = {row["kind"]: row["artifact_id"] for row in affected}
    requested[base.kind] = base.id
    current = await latest_artifact_objects(
        session, system_id, version_id, requested.keys()
    )
    indexed = []
    for kind, expected in requested.items():
        row = current.get(kind)
        if not row or row[0].id != expected:
            continue
        artifact, obj = row
        if (
            artifact.scan_status != ArtifactScanStatus.CLEAN
            or obj.storage_status != ArtifactStorageStatus.AVAILABLE
            or artifact.file_extension not in {".md", ".txt", ".json"}
        ):
            continue
        try:
            raw = await ArtifactEvidenceService.read_verified(storage, obj)
            source = AISource(
                artifact.id,
                kind,
                kind,
                "application/json"
                if artifact.file_extension == ".json"
                else "text/markdown",
                raw.decode(),
            )
            entry = await index_source(
                storage, version_id, source, obj.id, obj.checksum_sha256
            )
        except DomainError, UnicodeDecodeError, OSError:
            continue
        if entry.evidence_index:
            indexed.append(entry)
    project = ProjectReferences.bind(tuple(indexed))
    if (
        not project
        or base.kind not in project.by_kind
        or target not in project.by_kind[base.kind].owners
        or len(indexed) != len(requested)
    ):
        return [
            dict(
                row,
                verification_scope="whole_stage",
                scope_reason="unresolved_dependencies",
            )
            for row in affected
        ]
    impact = project.impact({target})
    result = []
    for row in affected:
        owners = project.by_kind[row["kind"]].owners
        found = sorted(impact.owners.intersection(owners))
        narrow = bool(found) and not impact.widened
        result.append(
            dict(
                row,
                verification_scope="linked_items" if narrow else "whole_stage",
                scope_reason="typed_dependencies"
                if narrow
                else "unresolved_dependencies",
                item_ids=found if narrow else [],
            )
        )
    return result
