"""Advisory Context Chat Agent LangGraph node.

This node produces an advisory, source-grounded response inside an open Context
conversation. Chat output is recorded separately and does not change formal lifecycle
approvals.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.context.context_chat_service import ContextChatService
from model.api.v1.context import ContextResponseGenerateRequest


async def context_chat_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Answer from governed evidence without changing lifecycle state."""

    context = require_agent_context(runtime.context)
    request_message_id = state.get("request_message_id")
    if request_message_id is None:
        raise RuntimeError("Context chat requires the accepted message ID.")
    selected = state.get("artifact_ids")
    artifact_ids = None if selected is None else [UUID(value) for value in selected]
    review_artifact = state.get("review_artifact_id")
    response = await ContextChatService.respond(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        UUID(request_message_id),
        ContextResponseGenerateRequest(artifact_ids=artifact_ids),
        context.provider,
        context.storage,
        context.correlation_id,
        review_intent=state.get("review_intent"),
        review_artifact_id=UUID(review_artifact) if review_artifact else None,
        review_section_kind=state.get("review_section_kind"),
        progress=runtime.stream_writer,
        stream_answer=lambda text: runtime.stream_writer(
            {"kind": "chat_delta", "text": text}
        ),
    )
    context.results.set("chat", response)
    return {
        "chat_message_id": str(response.id),
        "phase": "chat_completed",
        **(
            {"updated_display_artifact_id": str(response.updated_display_artifact_id)}
            if response.updated_display_artifact_id
            else {}
        ),
    }
