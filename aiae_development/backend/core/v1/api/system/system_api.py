"""Governed system endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.system import SystemService
from core.v1.services.system.project_activity_service import (
    ActivitySection,
    ProjectActivityService,
)
from model.api.v1 import APIResponse, Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.project_activity import ProjectActivityEntry, ProjectActivityMessage
from model.api.v1.system import (
    SystemCreateRequest,
    SystemDetailResponse,
    SystemSummaryResponse,
    SystemUpdateRequest,
)
from utils.v1.connections import get_db
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.get("", response_model=APIResponse[Page[SystemSummaryResponse]])
async def list_systems(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[SystemSummaryResponse]]:
    """Return the systems the signed-in user can access."""
    systems = await SystemService.list_visible(
        session,
        principal,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        success=True,
        message="Systems loaded.",
        data=systems,
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "",
    response_model=APIResponse[SystemDetailResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_system(
    payload: SystemCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemDetailResponse]:
    """Create a system and its first working version."""
    system = await SystemService.create(
        session,
        principal,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="System created.",
        data=system,
        status_code=status.HTTP_201_CREATED,
    )


@router.get(
    "/{system_id}",
    response_model=APIResponse[SystemDetailResponse],
)
async def get_system(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemDetailResponse]:
    """Return one system and its current version details."""
    system = await SystemService.get_visible(session, principal, system_id)
    return APIResponse(
        success=True,
        message="System loaded.",
        data=system,
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/{system_id}",
    response_model=APIResponse[SystemDetailResponse],
)
async def update_system(
    system_id: UUID,
    payload: SystemUpdateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemDetailResponse]:
    """Update the editable details of a system."""
    system = await SystemService.update(
        session,
        principal,
        system_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="System updated.",
        data=system,
        status_code=status.HTTP_200_OK,
    )


@router.delete("/{system_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_system(
    system_id: UUID,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Delete a project from the active workspace."""
    await SystemService.delete(
        session, principal, system_id, get_request_correlation_id(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{system_id}/activity", response_model=APIResponse[Page[ProjectActivityEntry]]
)
async def project_activity(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    section: ActivitySection = "conversations",
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[ProjectActivityEntry]]:
    """List human activity for workspace administrators and project owners."""
    data = await ProjectActivityService.list_activity(
        session, principal, system_id, section, limit=limit, offset=offset
    )
    return APIResponse(
        success=True, message="Project activity loaded.", data=data, status_code=200
    )


@router.get(
    "/{system_id}/activity/conversations/{conversation_id}",
    response_model=APIResponse[Page[ProjectActivityMessage]],
)
async def project_activity_messages(
    system_id: UUID,
    conversation_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    answer_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[ProjectActivityMessage]]:
    """Read saved messages with sender attribution; workspace admins only."""
    data = await ProjectActivityService.messages(
        session,
        principal,
        system_id,
        conversation_id,
        limit=limit,
        offset=offset,
        answer_id=answer_id,
    )
    return APIResponse(
        success=True, message="Conversation history loaded.", data=data, status_code=200
    )
