"""Read immutable HTML prototypes and isolated browser previews.

Generation and human decisions use agent-stream or durable agent-runs. These routes
provide version history, traceable manifests, saved screen documents and safe previews.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.prototype import PrototypeReader
from core.v1.services.prototype.preview import (
    render_preview,
    render_screen_tour,
    standalone_html,
)
from core.v1.services.prototype.reopening import reopen_prototype
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ArtifactQAReopenRequest
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.post("/{system_id}/prototypes/{artifact_id}/reopen")
async def reopen_for_qa(
    system_id: UUID,
    artifact_id: UUID,
    payload: ArtifactQAReopenRequest,
    principal: Principal,
    session: Session,
    request: Request,
) -> dict:
    """Start an audited correction conversation without changing old approvals."""
    return await reopen_prototype(
        session,
        principal,
        system_id,
        artifact_id,
        payload.comment,
        get_request_correlation_id(request),
    )


@router.get("/{system_id}/prototypes")
async def list_prototypes(
    system_id: UUID,
    principal: Principal,
    session: Session,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    before: UUID | None = None,
) -> list[dict]:
    """Return current-version history and actual recorded reviewer decisions."""
    return await PrototypeReader.versions(
        session, principal, system_id, limit=limit, before=before
    )


@router.get("/{system_id}/prototypes/{artifact_id}")
async def get_prototype(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> PrototypeBundle:
    """Return the verified saved inventory, inputs and HTML documents."""
    return await PrototypeReader.bundle(
        session, principal, system_id, artifact_id, storage
    )


@router.get("/{system_id}/prototypes/{artifact_id}/review")
async def review_prototype(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> dict:
    """Read the verified application once for the screen picker and isolated preview."""
    bundle = await PrototypeReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return {"plan": bundle.plan, "preview": render_preview(bundle)}


@router.get(
    "/{system_id}/prototypes/{artifact_id}/download", response_class=HTMLResponse
)
async def download_prototype(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> HTMLResponse:
    """Download the same self-contained document used for handover."""
    bundle = await PrototypeReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return HTMLResponse(
        standalone_html(bundle),
        headers={
            "Content-Disposition": 'attachment; filename="index.html"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{system_id}/prototypes/{artifact_id}/preview", response_class=HTMLResponse
)
async def preview_prototype(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
    tour: bool = False,
) -> HTMLResponse:
    """Serve an opaque-origin preview, including direct navigation and tours."""
    bundle = await PrototypeReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return HTMLResponse(
        render_screen_tour(bundle) if tour else render_preview(bundle),
        headers={
            "Content-Security-Policy": (
                "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; frame-src 'self' about:; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'; "
                "sandbox allow-scripts allow-forms"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        },
    )
