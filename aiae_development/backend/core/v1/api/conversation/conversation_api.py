"""Conversation creation, lookup, listing, and status routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.services.auth import get_current_principal
from core.v1.services.conversation.conversation_service import ConversationService
from model.api.v1 import APIResponse, Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationStatusUpdateRequest,
)
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/versions/{version_id}/conversations",
    response_model=APIResponse[ConversationResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    system_id: UUID,
    version_id: UUID,
    payload: ConversationCreateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ConversationResponse]:
    conversation = await ConversationService.create(
        session,
        principal,
        system_id,
        version_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Conversation created.",
        data=conversation,
        status_code=status.HTTP_201_CREATED,
    )


@router.get(
    "/{system_id}/versions/{version_id}/conversations",
    response_model=APIResponse[Page[ConversationResponse]],
)
async def list_conversations(
    system_id: UUID,
    version_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[Page[ConversationResponse]]:
    conversations = await ConversationService.list_visible(
        session,
        principal,
        system_id,
        version_id,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        success=True,
        message="Conversations loaded.",
        data=conversations,
        status_code=status.HTTP_200_OK,
    )


@router.get(
    "/{system_id}/conversations/{conversation_id}",
    response_model=APIResponse[ConversationResponse],
)
async def get_conversation(
    system_id: UUID,
    conversation_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ConversationResponse]:
    conversation = await ConversationService.get_visible(
        session,
        principal,
        system_id,
        conversation_id,
    )
    return APIResponse(
        success=True,
        message="Conversation loaded.",
        data=conversation,
        status_code=status.HTTP_200_OK,
    )


@router.patch(
    "/{system_id}/conversations/{conversation_id}/status",
    response_model=APIResponse[ConversationResponse],
)
async def change_conversation_status(
    system_id: UUID,
    conversation_id: UUID,
    payload: ConversationStatusUpdateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ConversationResponse]:
    conversation = await ConversationService.change_status(
        session,
        principal,
        system_id,
        conversation_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Conversation status updated.",
        data=conversation,
        status_code=status.HTTP_200_OK,
    )
