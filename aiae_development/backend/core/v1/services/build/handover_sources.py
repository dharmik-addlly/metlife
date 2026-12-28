"""Include only source documents bound to the approved Context Package.

The export revalidates source permissions and hashes rather than collecting every
project upload. Raw binary documents retain their exact bytes and safe archive names.
"""

from functools import partial
from pathlib import PurePosixPath
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject, Conversation, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError


async def read_source_documents(
    storage: ArtifactStorage, refs: list[tuple[str, ArtifactObject]]
) -> list[tuple[str, bytes, bool]]:
    """Fetch four authorized binaries at a time and retain the archive order."""
    payloads = await run_independent(
        (
            partial(ArtifactEvidenceService.read_verified, storage, obj)
            for _, obj in refs
        ),
        limit=4,
    )
    return [(path, data, False) for (path, _), data in zip(refs, payloads, strict=True)]


async def source_document_refs(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    bundle: BuildBundle,
    storage: ArtifactStorage,
) -> list[tuple[str, ArtifactObject]]:
    """Validate lineage and visibility without downloading original files."""
    context = next(item for item in bundle.inputs if item.kind == "context_package")
    execution = await session.scalar(
        select(Execution).where(
            Execution.system_id == system_id,
            Execution.output_artifact_id == context.artifact_id,
            Execution.run_type == "context_package",
            Execution.status == "succeeded",
        )
    )
    # Imported legacy baselines can lack generation lineage; never guess their sources.
    if execution is None:
        return []
    conversation = await session.get(Conversation, UUID(execution.thread_id))
    artifact = await session.get(Artifact, context.artifact_id)
    if conversation is None or artifact is None:
        raise ConflictError("Context source lineage is unavailable.")
    understanding = await ContextApprovalService.require_fresh_evidence(
        session, system_id, conversation, artifact, at_generation=True
    )
    selected = await SourceContextBuilder().build(
        session,
        principal,
        system_id,
        conversation.system_version_id,
        storage,
        ExecutionService.decode_source_selection(execution.source_selection_text),
        large_corpus=True,
        defer_content=True,
    )
    identities = {item.artifact_id: item for item in selected.object_identities}
    source_ids = {used.artifact_id for used in selected.sources_used}
    object_ids = {
        identities[identity].object_id
        for identity in source_ids
        if identity in identities
    }
    sources = {
        row.id: row
        for row in await session.scalars(
            select(Artifact).where(
                Artifact.id.in_(source_ids), Artifact.system_id == system_id
            )
        )
    }
    objects = {
        row.id: row
        for row in await session.scalars(
            select(ArtifactObject).where(
                ArtifactObject.id.in_(object_ids),
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
        )
    }
    selected_files = []
    for used in selected.sources_used:
        identity = used.artifact_id
        source = sources.get(identity)
        pinned = identities.get(identity)
        obj = objects.get(pinned.object_id) if pinned else None
        if (
            source is None
            or obj is None
            or source.system_id != system_id
            or obj.checksum_sha256 != pinned.checksum_sha256
            or obj.artifact_id != identity
        ):
            raise ConflictError("An approved source document is unavailable.")
        name = PurePosixPath((used.filename or "source").replace("\\", "/")).name
        if name in {"", ".", ".."}:
            name = "source"
        selected_files.append(("sources/" + str(identity) + "-" + name, obj))
    if understanding is not None:
        obj = await session.scalar(
            select(ArtifactObject)
            .where(
                ArtifactObject.artifact_id == understanding.artifact.id,
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
        )
        if obj is None:
            raise ConflictError("Reviewed Understanding is unavailable.")
        selected_files.append(("documents/understanding.md", obj))
    await ContextApprovalService.require_fresh_evidence(
        session, system_id, conversation, artifact, at_generation=True
    )
    await session.commit()
    return selected_files
