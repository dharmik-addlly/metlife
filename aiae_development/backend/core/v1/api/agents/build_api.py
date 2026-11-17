"""Read generated application builds and download their complete source folders.

Build execution and decisions use the existing durable agent commands. These endpoints
only expose authorized, integrity-checked saved artifacts and source archives.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.build import BuildBundle, BuildReader
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.get("/{system_id}/builds")
async def list_builds(
    system_id: UUID, principal: Principal, session: Session
) -> list[dict]:
    """List source candidates for the visible system's current version."""
    return await BuildReader.versions(session, principal, system_id)


@router.get("/{system_id}/builds/{artifact_id}")
async def get_build(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> BuildBundle:
    """Return source, task links, test evidence and repair attempts."""
    return await BuildReader.bundle(session, principal, system_id, artifact_id, storage)


@router.get("/{system_id}/builds/{artifact_id}/source.zip")
async def download_build(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> Response:
    """Download saved source without exposing worker filesystem paths."""
    bundle = await BuildReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return Response(
        BuildReader.source_zip(bundle),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="build-{artifact_id}.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get("/{system_id}/builds/{artifact_id}/qa.zip")
async def download_build_qa(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> Response:
    """Download frozen QA and diagnostics through the same artifact access checks."""
    bundle = await BuildReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return Response(
        BuildReader.qa_zip(bundle),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="build-{artifact_id}-qa.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
