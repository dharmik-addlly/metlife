"""Project-scoped GitHub connection endpoints for the browser application.

Existing identity dependencies authorize project operators; only non-secret metadata
crosses the API boundary. Authorization cookies remain HttpOnly and short-lived.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.github_config import GitHubConfig, get_github_config
from core.v1.api.system.github_review_api import router as review_router
from core.v1.integrations.github.client import GitHubClient, get_github_client
from core.v1.services.auth import get_current_principal
from core.v1.services.github import GitHubService
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.github import (
    GitHubBindRequest,
    GitHubCompleteRequest,
    GitHubConnectionResponse,
    GitHubConnectResponse,
    GitHubFlowResponse,
    GitHubRepositoryResponse,
)
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()
router.include_router(review_router)
Session = Annotated[AsyncSession, Depends(get_db)]
Principal = Annotated[CurrentPrincipal, Depends(get_current_principal)]
Settings = Annotated[GitHubConfig, Depends(get_github_config)]
Client = Annotated[GitHubClient, Depends(get_github_client)]


def result[T](data: T) -> APIResponse[T]:
    """Keep integration metadata responses out of browser and intermediary caches."""
    return APIResponse(
        success=True, message="GitHub connection updated.", data=data, status_code=200
    )


@router.get("/{system_id}/github", response_model=APIResponse[GitHubConnectionResponse])
async def get_connection(
    system_id: UUID, session: Session, principal: Principal, settings: Settings
) -> APIResponse[GitHubConnectionResponse]:
    """Read project connection metadata, including disabled installations."""
    return result(await GitHubService.status(session, principal, system_id, settings))


@router.post(
    "/{system_id}/github/connect", response_model=APIResponse[GitHubConnectResponse]
)
async def connect(
    system_id: UUID,
    request: Request,
    response: Response,
    session: Session,
    principal: Principal,
    settings: Settings,
) -> APIResponse[GitHubConnectResponse]:
    """Start a browser-bound installation and user authorization flow."""
    data, secret = await GitHubService.begin(
        session, principal, system_id, settings, get_request_correlation_id(request)
    )
    response.set_cookie(
        GitHubService.cookie_name(data.flow_id),
        secret,
        max_age=settings.GITHUB_FLOW_TTL_SECONDS,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
        path="/api/v1",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return result(data)


@router.get(
    "/{system_id}/github/flows/{flow_id}",
    response_model=APIResponse[GitHubFlowResponse],
)
async def flow_status(
    system_id: UUID, flow_id: UUID, session: Session, principal: Principal
) -> APIResponse[GitHubFlowResponse]:
    """Read progress only as the operator who initiated this connection."""
    return result(
        await GitHubService.flow_status(session, principal, system_id, flow_id)
    )


@router.post(
    "/{system_id}/github/complete", response_model=APIResponse[GitHubConnectionResponse]
)
async def complete(
    system_id: UUID,
    payload: GitHubCompleteRequest,
    request: Request,
    response: Response,
    session: Session,
    principal: Principal,
    client: Client,
) -> APIResponse[GitHubConnectionResponse]:
    """Confirm a verified flow under the initiating AIAE identity and browser."""
    data = await GitHubService.complete(
        session,
        principal,
        system_id,
        payload.flow_id,
        request.cookies,
        client,
        get_request_correlation_id(request),
    )
    response.delete_cookie(
        GitHubService.cookie_name(payload.flow_id),
        path="/api/v1",
        secure=client.settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return result(data)


@router.get(
    "/{system_id}/github/repositories",
    response_model=APIResponse[list[GitHubRepositoryResponse]],
)
async def repositories(
    system_id: UUID, session: Session, principal: Principal, client: Client
) -> APIResponse[list[GitHubRepositoryResponse]]:
    """Return current repository access intersected with the authorized user grant."""
    return result(
        await GitHubService.repositories(session, principal, system_id, client)
    )


@router.put(
    "/{system_id}/github/repository",
    response_model=APIResponse[GitHubConnectionResponse],
)
async def bind_repository(
    system_id: UUID,
    payload: GitHubBindRequest,
    request: Request,
    session: Session,
    principal: Principal,
    client: Client,
) -> APIResponse[GitHubConnectionResponse]:
    """Bind a granted repository's existing development branch."""
    return result(
        await GitHubService.bind(
            session,
            principal,
            system_id,
            payload,
            client,
            get_request_correlation_id(request),
        )
    )


@router.delete(
    "/{system_id}/github", response_model=APIResponse[GitHubConnectionResponse]
)
async def disconnect(
    system_id: UUID,
    request: Request,
    session: Session,
    principal: Principal,
    settings: Settings,
) -> APIResponse[GitHubConnectionResponse]:
    """Disconnect this project without uninstalling shared GitHub installations."""
    return result(
        await GitHubService.disconnect(
            session, principal, system_id, settings, get_request_correlation_id(request)
        )
    )
