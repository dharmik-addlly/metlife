"""Receive a repository-scoped PAT through the authenticated browser API.

Only authorized project operators can connect credentials. The response contains
connection metadata; tokens never enter artifacts, model prompts or public responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.github import GitHubService
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import GitHubConnectionResponse, GitHubPATRequest
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/github/pat", response_model=APIResponse[GitHubConnectionResponse]
)
async def connect_pat(
    system_id: UUID,
    payload: GitHubPATRequest,
    request: Request,
    response: Response,
    session: Annotated[AsyncSession, Depends(get_db)],
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    client: Annotated[GitHubClient, Depends(get_github_client)],
) -> APIResponse[GitHubConnectionResponse]:
    """Validate live access and retain only encrypted server-side credentials."""
    data = await GitHubService.connect_pat(
        session,
        principal,
        system_id,
        payload,
        client,
        get_request_correlation_id(request),
    )
    response.headers["Cache-Control"] = "no-store"
    return APIResponse(
        success=True, message="GitHub repository connected.", data=data, status_code=200
    )
