"""Generate implementation tasks through the Planning domain service.

The graph node retains only durable identifiers. Provider clients, generated plans,
database sessions and storage adapters remain outside the checkpoint state.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.planning import PlanningGenerationService


async def planning_agent(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Generate one exact-baseline planning and pause for named reviewers."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    response = await PlanningGenerationService.generate(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
    )
    context.results.set("planning", response)
    return {
        "implementation_plan_artifact_id": str(response.artifact_id),
        "approval_ids": [str(item) for item in response.approval_ids],
        "phase": "waiting_for_planning_approval",
    }
