"""Read immutable HTML prototypes and isolated browser previews.

Generation and human decisions use agent-stream or durable agent-runs. These routes
provide version history, traceable manifests, saved screen documents and safe previews.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.prototype import PrototypeReader
from core.v1.services.prototype.preview import render_preview
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]
Storage = Annotated[ArtifactStorage, Depends(get_artifact_storage)]


@router.get("/{system_id}/prototypes")
async def list_prototypes(
    system_id: UUID, principal: Principal, session: Session
) -> list[dict]:
    """Return current-version history and actual recorded reviewer decisions."""
    return await PrototypeReader.versions(session, principal, system_id)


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


@router.get(
    "/{system_id}/prototypes/{artifact_id}/preview", response_class=HTMLResponse
)
async def preview_prototype(
    system_id: UUID,
    artifact_id: UUID,
    principal: Principal,
    session: Session,
    storage: Storage,
) -> HTMLResponse:
    """Render a trusted navigator with opaque-origin sandboxed business screens."""
    bundle = await PrototypeReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    return HTMLResponse(
        render_preview(bundle),
        headers={
            "Content-Security-Policy": (
                "default-src 'none'; script-src 'unsafe-inline'; "
                "style-src 'unsafe-inline'; frame-src 'self' about:; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        },
    )
