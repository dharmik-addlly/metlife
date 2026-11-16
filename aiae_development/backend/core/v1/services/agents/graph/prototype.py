"""Attach HTML prototype generation and exact-version human review to LangGraph.

The workflow supports revision after actionable feedback and advances to Build only
when every required role has approved the current prototype and its unchanged inputs.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.nodes.prototype import prototype_agent
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.requirements import RequirementsDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


async def prototype_decision_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Record one authorized role decision for the current prototype artifact."""
    payload = interrupt(
        {"kind": "prototype_decision", "artifact_id": state["prototype_artifact_id"]}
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
        artifact_kind="html_prototype",
        gate_key="prototype",
    )
    context.results.set("prototype_decision", response)
    phase = (
        "prototype_revision"
        if response.status is ApprovalStatus.CHANGES_REQUESTED
        else "waiting_for_prototype_approval"
        if response.remaining_roles
        else "completed"
    )
    return {
        "approval_id": str(response.approval_id),
        "remaining_roles": [role.value for role in response.remaining_roles],
        "phase": phase,
    }


def attach_prototype_workflow(builder: StateGraph) -> None:
    """Register generation and repeatable role-specific approval interrupts."""
    builder.add_node("prototype_agent", prototype_agent)
    builder.add_node("prototype_decision_gate", prototype_decision_gate)
    builder.add_edge("prototype_agent", "prototype_decision_gate")
    builder.add_conditional_edges(
        "prototype_decision_gate",
        lambda state: (
            "wait" if state["phase"] == "waiting_for_prototype_approval" else "end"
        ),
        {"wait": "prototype_decision_gate", "end": END},
    )
