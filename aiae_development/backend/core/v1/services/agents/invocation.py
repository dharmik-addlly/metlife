"""Build exact-scope state and runtime dependencies for agent invocations."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.provider_contracts import AIProvider
from core.v1.services.agents.state import (
    AgentOperation,
    AgentResultSink,
    AgentRuntimeContext,
    ContextAgentState,
    create_context_state,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal


@dataclass(frozen=True, slots=True)
class AgentInvocation:
    state: ContextAgentState
    runtime: AgentRuntimeContext


async def create_agent_invocation(
    *,
    operation: AgentOperation,
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    provider: AIProvider,
    storage: ArtifactStorage,
    correlation_id: UUID,
    artifact_ids: list[UUID] | None = None,
) -> AgentInvocation:
    """Resolve the current exact version and create checkpoint-safe inputs."""

    scope = await ConversationScopeService.load_visible(
        session,
        principal,
        system_id,
        conversation_id=conversation_id,
    )
    conversation = scope.conversation
    assert conversation is not None
    return AgentInvocation(
        state=create_context_state(
            operation=operation,
            workspace_id=principal.workspace_id,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            conversation_id=conversation_id,
            actor_id=principal.user_id,
            correlation_id=correlation_id,
            artifact_ids=artifact_ids,
        ),
        runtime=AgentRuntimeContext(
            session=session,
            principal=principal,
            provider=provider,
            storage=storage,
            correlation_id=correlation_id,
            results=AgentResultSink(),
        ),
    )
