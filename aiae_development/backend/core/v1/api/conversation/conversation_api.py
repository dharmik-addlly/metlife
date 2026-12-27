"""Conversation history routes.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.auth import get_current_principal
from core.v1.services.conversation import ConversationService
from model.api.v1 import APIResponse, Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.conversation import (
    ConversationDetailResponse,
    ConversationResponse,
)
from utils.v1.connections import get_db
from utils.v1.constant import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from utils.v1.enum import ConversationStatus, LifecycleStage

router = APIRouter()


@router.get(
    "/{system_id}/conversations",
    response_model=APIResponse[Page[ConversationResponse]],
)
async def list_conversations(
    system_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = DEFAULT_PAGE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
    stage_key: LifecycleStage | None = None,
    version_id: UUID | None = None,
    view_key: str | None = None,
    conversation_status: Annotated[
        ConversationStatus | None, Query(alias="status")
    ] = None,
) -> APIResponse[Page[ConversationResponse]]:
    """Return the conversations visible for one system."""
    conversations = await ConversationService.list_visible(
        session,
        principal,
        system_id,
        limit=limit,
        offset=offset,
        stage_key=stage_key,
        status=conversation_status,
        version_id=version_id,
        view_key=view_key,
    )
    return APIResponse(
        success=True,
        message="Conversations loaded.",
        data=conversations,
        status_code=status.HTTP_200_OK,
    )


@router.get(
    "/{system_id}/conversations/{conversation_id}",
    response_model=APIResponse[ConversationDetailResponse],
)
async def get_conversation(
    system_id: UUID,
    conversation_id: UUID,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    message_limit: Annotated[int, Query(ge=1, le=MAX_PAGE_LIMIT)] = (
        DEFAULT_PAGE_LIMIT
    ),
    message_offset: Annotated[int, Query(ge=0)] = 0,
) -> APIResponse[ConversationDetailResponse]:
    """Return one conversation with its messages."""
    conversation = await ConversationService.get_detail(
        session,
        principal,
        system_id,
        conversation_id,
        message_limit=message_limit,
        message_offset=message_offset,
    )
    return APIResponse(
        success=True,
        message="Conversation loaded.",
        data=conversation,
        status_code=status.HTTP_200_OK,
    )
