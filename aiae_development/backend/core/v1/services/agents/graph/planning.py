"""Attach implementation planning and exact-version human review to LangGraph.

The workflow supports revision after actionable feedback and advances to Build only
when every required role has approved the current planning and its unchanged inputs.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime

from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes.planning import planning_agent
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.lifecycle import ArtifactDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


async def planning_decision_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Record one authorized role decision for the current planning artifact."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(
        context, state, state["implementation_plan_artifact_id"]
    )
    payload = (
        {"artifact_id": state["implementation_plan_artifact_id"], "decision": "approve"}
        if by_policy
        else interrupt(
            {
                "kind": "planning_decision",
                "artifact_id": state["implementation_plan_artifact_id"],
            }
        )
    )
    request = RequirementsDecisionRequest.model_validate(payload)
    response = await ArtifactDecisionService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
        artifact_kind="implementation_plan",
        gate_key="implementation_planning",
        by_policy=by_policy,
        storage=context.storage,
    )
    context.results.set("planning_decision", response)
    phase = (
        "revision_started"
        if request.revise_after_request
        else "planning_revision"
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
            "revise"
            if state["phase"] == "revision_started"
            else "wait"
            if state["phase"] == "waiting_for_planning_approval"
            else "end"
        ),
        {"revise": "planning_agent", "wait": "planning_decision_gate", "end": END},
    )
