"""Return approved Build candidates to an audited correction conversation.

Role and exact-version governance remain in shared services; this router only
validates HTTP inputs and keeps the primary source/download router small.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.requirements.reopening import reopen_artifact_for_qa
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import ArtifactQAReopenRequest
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Session = Annotated[AsyncSession, Depends(get_db)]


@router.post("/{system_id}/builds/{artifact_id}/reopen")
async def reopen_build_for_qa(
    system_id: UUID,
    artifact_id: UUID,
    payload: ArtifactQAReopenRequest,
    principal: Principal,
    session: Session,
    request: Request,
) -> dict:
    """Return a completed build to repair while preserving delivery history."""
    return await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        artifact_id,
        payload.comment,
        get_request_correlation_id(request),
        artifact_kind="build_candidate",
    )
