"""Generated Context document routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.ai.contracts import AIProvider
from core.v1.ai.dependencies import get_ai_provider
from core.v1.services.auth import get_current_principal
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ContextDecisionResponse,
    ContextPackageDecisionRequest,
    ContextPackageGenerateRequest,
    ContextPackageResponse,
    GeneratedDocumentResponse,
    UnderstandingGenerateRequest,
)
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/conversations/{conversation_id}/understanding",
    response_model=APIResponse[GeneratedDocumentResponse],
    status_code=status.HTTP_201_CREATED,
)
async def generate_understanding(
    system_id: UUID,
    conversation_id: UUID,
    payload: UnderstandingGenerateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> APIResponse[GeneratedDocumentResponse]:
    document = await UnderstandingService.generate(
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
        message="Understanding created.",
        data=document,
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/{system_id}/conversations/{conversation_id}/context-package",
    response_model=APIResponse[ContextPackageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def generate_context_package(
    system_id: UUID,
    conversation_id: UUID,
    payload: ContextPackageGenerateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
) -> APIResponse[ContextPackageResponse]:
    package = await ContextPackageService.generate(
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
        message="Context Package created for Data Owner review.",
        data=package,
        status_code=status.HTTP_201_CREATED,
    )


@router.post(
    "/{system_id}/conversations/{conversation_id}/context-package/decision",
    response_model=APIResponse[ContextDecisionResponse],
)
async def decide_context_package(
    system_id: UUID,
    conversation_id: UUID,
    payload: ContextPackageDecisionRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> APIResponse[ContextDecisionResponse]:
    decision = await ContextApprovalService.decide(
        session,
        principal,
        system_id,
        conversation_id,
        payload,
        get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message=(
            "Context Package approved."
            if payload.decision.value == "approve"
            else "Changes requested for the Context Package."
        ),
        data=decision,
        status_code=status.HTTP_200_OK,
    )
