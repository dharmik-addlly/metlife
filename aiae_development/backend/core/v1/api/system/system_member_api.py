"""System membership endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.workspace import AccessService
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import (
    SystemMemberCreateRequest,
    SystemMemberResponse,
)
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.get(
    "/{system_id}/members",
    response_model=APIResponse[list[SystemMemberResponse]],
)
async def list_system_members(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[SystemMemberResponse]]:
    """Return the people assigned to a system."""
    members = await AccessService.list_system_members(
        session,
        principal,
        system_id,
    )
    return APIResponse(
        success=True,
        message="System members loaded.",
        data=members,
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/{system_id}/members",
    response_model=APIResponse[SystemMemberResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_system_member(
    system_id: UUID,
    payload: SystemMemberCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemMemberResponse]:
    """Assign a workspace member to a system."""
    member = await AccessService.add_system_member(
        session,
        principal,
        system_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="System member added.",
        data=member,
        status_code=status.HTTP_201_CREATED,
    )
