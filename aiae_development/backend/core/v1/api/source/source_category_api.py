"""Authenticated source-category reference endpoint.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.source import SourceCategoryService
from model.api.v1 import APIResponse, SourceCategoryResponse
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import get_db

router = APIRouter()


@router.get("", response_model=APIResponse[list[SourceCategoryResponse]])
async def list_source_categories(
    _principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[list[SourceCategoryResponse]]:
    """Return the supported categories for uploaded source files."""
    categories = await SourceCategoryService.list_active(session)
    return APIResponse(
        success=True,
        message="Source categories loaded.",
        data=categories,
        status_code=status.HTTP_200_OK,
    )
