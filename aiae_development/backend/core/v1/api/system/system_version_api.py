"""System version endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.system import VersionService
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import (
    SystemVersionCreateRequest,
    SystemVersionResponse,
)
from utils.v1.connections import get_db
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.get(
    "/{system_id}/versions",
    response_model=APIResponse[list[SystemVersionResponse]],
)
async def list_system_versions(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[SystemVersionResponse]]:
    """Return all versions of a system."""
    versions = await VersionService.list_versions(
        session,
        principal,
        system_id,
    )
    return APIResponse(
        success=True,
        message="System versions loaded.",
        data=versions,
        status_code=status.HTTP_200_OK,
    )


@router.post(
    "/{system_id}/versions",
    response_model=APIResponse[SystemVersionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_system_version(
    system_id: UUID,
    payload: SystemVersionCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemVersionResponse]:
    """Create a working version from an existing system version."""
    version = await VersionService.create_version(
        session,
        principal,
        system_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="System version created.",
        data=version,
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/{system_id}/versions/{version_id}/activate",
    response_model=APIResponse[SystemVersionResponse],
)
async def activate_system_version(
    system_id: UUID,
    version_id: UUID,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[SystemVersionResponse]:
    """Make the selected version the system's active working version."""
    version = await VersionService.activate_working_version(
        session,
        principal,
        system_id,
        version_id,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Working version activated.",
        data=version,
        status_code=status.HTTP_200_OK,
    )
