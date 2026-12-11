"""Versioned architecture/data reads and validated existing-data intake."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from core.v1.services.auth import get_current_principal
from core.v1.services.delivery_stages.architecture_profile import (
    planned_profile,
    record_architecture_profile,
)
from core.v1.services.delivery_stages.project_dependencies import project_dependencies
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureReview,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.upload import import_dataset
from core.v1.services.lifecycle import ReviewedArtifactReader, reopen_artifact_for_qa
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ArtifactQAReopenRequest
from utils.v1.connections import get_db
from utils.v1.errors import ConflictError
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


class ArchitectureReader(ReviewedArtifactReader[ArchitectureDesign]):
    """Reuse the hash-checked artifact read boundary."""

    artifact_kind = "architecture_design"
    schema = ArchitectureDesign


class DatasetReader(ReviewedArtifactReader[SyntheticDataset]):
    """Reuse the hash-checked dataset read boundary."""

    artifact_kind = "synthetic_dataset"
    schema = SyntheticDataset


@router.get("/{system_id}/architectures")
async def architectures(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """List exact architecture revisions and review decisions."""
    return await ArchitectureReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/architectures/{artifact_id}")
async def architecture(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    include_configured_stack: bool = False,
) -> ArchitectureReview:
    """Read both architecture diagrams without exposing worker files."""
    bundle = await ArchitectureReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    review = ArchitectureReview(**bundle.model_dump())
    if not include_configured_stack:
        return review
    latest = await ArchitectureReader.versions(session, principal, system_id, limit=1)
    if not latest or latest[0]["artifact_id"] != str(artifact_id):
        return review
    profiles = BuildConfig().AIAE_BUILD_PROFILES
    profile = (
        next(
            (profile for profile in profiles if profile.id == bundle.build_profile_id),
            None,
        )
        if bundle.build_profile_id
        else planned_profile(profiles)
    )
    if profile is None:
        return review
    review.project_dependencies = project_dependencies(profile)
    if bundle.build_profile_id is None:
        recorded = record_architecture_profile(bundle, profile)
        review.configured_build_profile_id = profile.id
        review.configured_application_stack = [
            row for row in recorded.technology_stack if row.layer != "azure"
        ]
    return review


@router.post("/{system_id}/architectures/{artifact_id}/reopen")
async def reopen_architecture_for_qa(
    system_id: UUID,
    artifact_id: UUID,
    payload: ArtifactQAReopenRequest,
    principal: Principal,
    session: Session,
    request: Request,
) -> dict:
    """Return approved architecture to design review before test generation."""
    return await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        artifact_id,
        payload.comment,
        get_request_correlation_id(request),
        artifact_kind="architecture_design",
    )


@router.get("/{system_id}/synthetic-data")
async def datasets(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """List generated and uploaded dataset revisions with approval states."""
    return await DatasetReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/synthetic-data/{artifact_id}")
async def dataset(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> SyntheticDataset:
    """Preview exact saved table values; no silent regeneration."""
    return await DatasetReader.bundle(
        session, principal, system_id, artifact_id, storage
    )


@router.post("/{system_id}/synthetic-data/import")
async def upload_dataset(
    system_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    request: Request,
    conversation_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile | None, File()] = None,
    files: Annotated[list[UploadFile] | None, File()] = None,
    entity_id: Annotated[str | None, Form()] = None,
    save: Annotated[bool, Form()] = False,
) -> dict:
    """Preview Excel/CSV/JSON constraints; save only complete valid explicit
    imports.
    """
    if (not file and not files) or len(files or []) > 30:
        raise ConflictError("Supply one dataset or up to 30 ER table CSV files.")
    incoming = ([file] if file else []) + (files or [])
    total = 0
    contents = []
    for item in incoming:
        raw = await item.read(20_000_001 - total)
        total += len(raw)
        if total > 20_000_000:
            raise ConflictError("Combined dataset upload exceeds 20 MB.")
        contents.append((item.filename or "", raw))
    primary = contents[0] if file else ("", b"")
    additional = tuple(contents[1:] if file else contents)
    return await import_dataset(
        system_id,
        principal,
        session,
        storage,
        conversation_id,
        primary[1],
        primary[0],
        entity_id,
        save,
        get_request_correlation_id(request),
        additional_files=additional,
    )
