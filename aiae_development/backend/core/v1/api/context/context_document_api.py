"""Generated Context document routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.invocation import create_agent_invocation
from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.auth import get_current_principal
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ContextDecisionResponse,
    ContextPackageDecisionRequest,
    ContextPackageGenerateRequest,
    ContextPackageResponse,
    ContextRevisionRequest,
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
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> APIResponse[GeneratedDocumentResponse]:
    invocation = await create_agent_invocation(
        operation="understanding",
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        provider=provider,
        storage=storage,
        correlation_id=get_request_correlation_id(request),
        artifact_ids=payload.artifact_ids,
    )
    run = await graph.invoke(invocation.state, invocation.runtime)
    document = run.results.require("understanding", GeneratedDocumentResponse)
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
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> APIResponse[ContextPackageResponse]:
    invocation = await create_agent_invocation(
        operation="context_package",
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        provider=provider,
        storage=storage,
        correlation_id=get_request_correlation_id(request),
        artifact_ids=payload.artifact_ids,
    )
    run = await graph.invoke(invocation.state, invocation.runtime)
    package = run.results.require("context_package", ContextPackageResponse)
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
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> APIResponse[ContextDecisionResponse]:
    invocation = await create_agent_invocation(
        operation="lifecycle",
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        provider=provider,
        storage=storage,
        correlation_id=get_request_correlation_id(request),
    )
    run = await graph.resume_decision(
        invocation.state,
        payload,
        invocation.runtime,
    )
    decision = run.results.require("decision", ContextDecisionResponse)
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


@router.post(
    "/{system_id}/conversations/{conversation_id}/context-package/revision",
    response_model=APIResponse[ContextPackageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def revise_context_package(
    system_id: UUID,
    conversation_id: UUID,
    payload: ContextRevisionRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> APIResponse[ContextPackageResponse]:
    invocation = await create_agent_invocation(
        operation="revision",
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        provider=provider,
        storage=storage,
        correlation_id=get_request_correlation_id(request),
        artifact_ids=payload.artifact_ids,
    )
    run = await graph.invoke(invocation.state, invocation.runtime)
    package = run.results.require("context_package", ContextPackageResponse)
    return APIResponse(
        success=True,
        message="Context Package revision created for Data Owner review.",
        data=package,
        status_code=status.HTTP_201_CREATED,
    )
