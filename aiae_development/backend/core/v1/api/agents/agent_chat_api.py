"""Advisory-only chat endpoint for an AIAE conversation."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.database import get_db
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.agents.workflow_service import AgentWorkflowService
from core.v1.services.auth import get_current_principal
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1 import APIResponse
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ContextResponseGenerateRequest
from model.api.v1.conversation import MessageResponse
from utils.v1.request_context import get_request_correlation_id

router = APIRouter()


@router.post(
    "/{system_id}/conversations/{conversation_id}/agent-chat",
    response_model=APIResponse[MessageResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_chat_response(
    system_id: UUID,
    conversation_id: UUID,
    payload: ContextResponseGenerateRequest,
    request: Request,
    principal: Annotated[CurrentPrincipal, Depends(get_current_principal)],
    session: Annotated[AsyncSession, Depends(get_db)],
    provider: Annotated[AIProvider, Depends(get_ai_provider)],
    storage: Annotated[ArtifactStorage, Depends(get_artifact_storage)],
    graph: Annotated[AgentGraphManager, Depends(get_agent_graph)],
) -> APIResponse[MessageResponse]:
    """Create an AIAE reply without approving work or moving to the next stage."""
    message = await AgentWorkflowService.chat(
        session=session,
        principal=principal,
        system_id=system_id,
        conversation_id=conversation_id,
        payload=payload,
        provider=provider,
        storage=storage,
        graph=graph,
        correlation_id=get_request_correlation_id(request),
    )
    return APIResponse(
        success=True,
        message="Context response created.",
        data=message,
        status_code=status.HTTP_201_CREATED,
    )
