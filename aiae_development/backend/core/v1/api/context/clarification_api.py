"""Governed clarification generation and answer routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.ai.contracts import AIProvider
from core.v1.ai.dependencies import get_ai_provider
from core.v1.services.auth import get_current_principal
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationAnswerBatchResponse,
    ClarificationAnswersRequest,
    ClarificationBatchResponse,
    ClarificationGenerateRequest,
)
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/conversations/{conversation_id}/clarifications",
    response_model=APIResponse[ClarificationBatchResponse],
    status_code=status.HTTP_201_CREATED,
)
async def generate_clarifications(
    system_id: UUID,
    conversation_id: UUID,
    payload: ClarificationGenerateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> APIResponse[ClarificationBatchResponse]:
    batch = await ClarificationService.generate(
        session,
        principal,
        system_id,
        conversation_id,
        payload,
        provider,
        storage,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Clarification questions created.",
        data=batch,
        status_code=status.HTTP_201_CREATED,
    )


@router.put(
    "/{system_id}/conversations/{conversation_id}/clarifications/answers",
    response_model=APIResponse[ClarificationAnswerBatchResponse],
)
async def save_clarification_answers(
    system_id: UUID,
    conversation_id: UUID,
    payload: ClarificationAnswersRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ClarificationAnswerBatchResponse]:
    answers = await ClarificationService.save_answers(
        session,
        principal,
        system_id,
        conversation_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Clarification answers saved.",
        data=answers,
        status_code=status.HTTP_200_OK,
    )
