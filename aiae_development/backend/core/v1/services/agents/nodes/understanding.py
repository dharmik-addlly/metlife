"""Understanding Agent LangGraph node.

This node creates the source-linked Understanding document after clarification is
complete. It records the generated message and artifact identifiers for later Context
Package generation.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.context.understanding_service import UnderstandingService
from model.api.v1.context import UnderstandingGenerateRequest


async def understanding_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Create the governed Understanding from sources and answered questions."""

    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    selected = state.get("artifact_ids")
    artifact_ids = None if selected is None else [UUID(value) for value in selected]
    response = await UnderstandingService.generate(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        UnderstandingGenerateRequest(artifact_ids=artifact_ids),
        context.provider,
        context.storage,
        context.correlation_id,
        allow_post_batch_evidence=state["operation"]
        in {"revision", "understanding_revision"},
        progress=runtime.stream_writer,
    )
    context.results.set("understanding", response)
    return {
        "understanding_message_id": str(response.message.id),
        "understanding_artifact_id": str(response.artifact_id),
        "phase": "waiting_for_understanding_approval",
    }
