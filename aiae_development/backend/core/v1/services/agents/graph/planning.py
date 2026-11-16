"""Attach implementation planning and exact-version human review to LangGraph.

The workflow supports revision after actionable feedback and advances to Prototype only
when every required role has approved the current planning and its unchanged inputs.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.nodes.planning import planning_agent
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.requirements import RequirementsDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


async def planning_decision_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Record one authorized role decision for the current planning artifact."""
    payload = interrupt(
        {
            "kind": "planning_decision",
            "artifact_id": state["implementation_plan_artifact_id"],
        }
    )
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    response = await RequirementsDecisionService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        RequirementsDecisionRequest.model_validate(payload),
        context.correlation_id,
        artifact_kind="implementation_plan",
        gate_key="implementation_planning",
    )
    context.results.set("planning_decision", response)
    phase = (
        "planning_revision"
        if response.status is ApprovalStatus.CHANGES_REQUESTED
        else "waiting_for_planning_approval"
        if response.remaining_roles
        else "completed"
    )
    return {
        "approval_id": str(response.approval_id),
        "remaining_roles": [role.value for role in response.remaining_roles],
        "phase": phase,
    }


def attach_planning_workflow(builder: StateGraph) -> None:
    """Register generation and repeatable role-specific approval interrupts."""
    builder.add_node("planning_agent", planning_agent)
    builder.add_node("planning_decision_gate", planning_decision_gate)
    builder.add_edge("planning_agent", "planning_decision_gate")
    builder.add_conditional_edges(
        "planning_decision_gate",
        lambda state: (
            "wait" if state["phase"] == "waiting_for_planning_approval" else "end"
        ),
        {"wait": "planning_decision_gate", "end": END},
    )
