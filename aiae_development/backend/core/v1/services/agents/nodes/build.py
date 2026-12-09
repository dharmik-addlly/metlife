"""Generate a folder-based Build candidate through the public domain service.

Only durable identifiers enter graph state. The candidate artifact contains actual
check results; a failing candidate never creates approval requests or advances stage.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.build import BuildGenerationService


async def build_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build, check and repair the current approved plan and prototype."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    response = await BuildGenerationService.generate(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
        approved_plan_id=context.approved_plan_id,
    )
    context.results.set("build", response)
    return {
        "build_artifact_id": str(response.artifact_id),
        "approval_ids": [str(i) for i in response.approval_ids],
        "phase": "waiting_for_build_approval"
        if response.approval_ids
        else "build_revision",
    }
