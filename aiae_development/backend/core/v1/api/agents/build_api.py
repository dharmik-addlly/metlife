"""Read generated application builds and download their complete source folders.

Build execution and decisions use the existing durable agent commands. These endpoints
only expose authorized, integrity-checked saved artifacts and source archives.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.api.agents.build_review_api import router as review_router
from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.build import (
    BuildBundle,
    BuildReader,
    read_build_task_activity,
)
from core.v1.services.build.handover import AZURE_SETUP_GUIDE
from core.v1.services.github import TaskBuildReader, deliver_build, delivery_status
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
router.include_router(review_router)
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.get("/reference/azure-setup.html", response_class=FileResponse)
async def azure_setup_guide(principal: Principal) -> FileResponse:
    """Serve the same operator guide that ships in the handover package."""
    return FileResponse(AZURE_SETUP_GUIDE, media_type="text/html")


@router.get("/{system_id}/build/task-activity")
async def get_build_task_activity(
    system_id: UUID, principal: Principal, session: Session, storage: Storage
) -> dict:
    """Return task status and recent logs during and after Build."""
    return await read_build_task_activity(session, principal, system_id, storage)


@router.get("/{system_id}/build-tasks")
async def list_task_builds(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """List partial task evidence separately from final application candidates."""
    return await TaskBuildReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/build-tasks/{artifact_id}")
async def read_task_build(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> BuildBundle:
    """Expose actual task scope, pending cases and cumulative execution evidence."""
    return await TaskBuildReader.bundle(
        session, principal, system_id, artifact_id, storage
    )


@router.post("/{system_id}/build-tasks/{artifact_id}/delivery")
async def retry_task_delivery(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    request: Request,
    client: Annotated[GitHubClient, Depends(get_github_client)],
) -> dict:
    """Retry the same task PR without generating another feature branch."""
    return await deliver_build(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        client,
        get_request_correlation_id(request),
        task=True,
    )


@router.post("/{system_id}/builds/{artifact_id}/delivery")
async def publish_build(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    request: Request,
    client: Annotated[GitHubClient, Depends(get_github_client)],
) -> dict:
    """Run development-only delivery after exact-build QA and approval gates."""
    return await deliver_build(
        session,
        principal,
        system_id,
        artifact_id,
        storage,
        client,
        get_request_correlation_id(request),
    )


@router.get("/{system_id}/builds/{artifact_id}/delivery")
async def read_delivery(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
) -> dict:
    """Read a receipt without returning GitHub credentials."""
    return await delivery_status(session, principal, system_id, artifact_id)


@router.get("/{system_id}/builds")
async def list_builds(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """List source candidates for the visible system's current version."""
    return await BuildReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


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
