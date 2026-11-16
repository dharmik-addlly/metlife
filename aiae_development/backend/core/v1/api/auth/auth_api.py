"""Development identity endpoints.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import foundation_config
from core.v1.services.auth import AuthService, get_current_principal
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal, CurrentUserResponse
from utils.v1.connections import get_db

router = APIRouter()


@router.get(
    "/me",
    response_model=APIResponse[CurrentUserResponse],
    status_code=status.HTTP_200_OK,
)
async def get_current_user(
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[CurrentUserResponse]:
    """Return the signed-in user and their accessible system count."""
    system_count = await AuthService(foundation_config).count_accessible_systems(
        session, principal
    )
    return APIResponse(
        success=True,
        message="Current user loaded.",
        data=CurrentUserResponse(
            principal=principal,
            accessible_system_count=system_count,
        ),
        status_code=status.HTTP_200_OK,
    )
