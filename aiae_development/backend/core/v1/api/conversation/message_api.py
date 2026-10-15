"""Human conversation message routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.services.auth import get_current_principal
from core.v1.services.conversation.message_service import MessageService
from model.api.v1 import APIResponse, Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import MessageCreateRequest, MessageResponse
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/conversations/{conversation_id}/messages",
    response_model=APIResponse[MessageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_message(
    system_id: UUID,
    conversation_id: UUID,
    payload: MessageCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[MessageResponse]:
    """Save a human message in the conversation."""
    message = await MessageService.create(
        session,
        principal,
        system_id,
        conversation_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Message created.",
        data=message,
        status_code=status.HTTP_201_CREATED,
    )


@router.get(
    "/{system_id}/conversations/{conversation_id}/messages",
    response_model=APIResponse[Page[MessageResponse]],
)
async def list_messages(
    system_id: UUID,
    conversation_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[MessageResponse]]:
    """Return the conversation's messages in order."""
    messages = await MessageService.list_visible(
        session,
        principal,
        system_id,
        conversation_id,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        success=True,
        message="Messages loaded.",
        data=messages,
        status_code=status.HTTP_200_OK,
    )
