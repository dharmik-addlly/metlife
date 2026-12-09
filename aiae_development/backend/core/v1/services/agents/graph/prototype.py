"""Attach HTML prototype generation and exact-version human review to LangGraph.

The workflow supports revision after actionable feedback and advances to Synthetic
Test Data only when every required role has approved the current prototype and inputs.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes.prototype import prototype_agent
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.lifecycle import ArtifactDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


async def prototype_decision_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Record one authorized role decision for the current prototype artifact."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    by_policy = await optional_review(context, state, state["prototype_artifact_id"])
    payload = (
        {"artifact_id": state["prototype_artifact_id"], "decision": "approve"}
        if by_policy
        else interrupt(
            {
                "kind": "prototype_decision",
                "artifact_id": state["prototype_artifact_id"],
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
        artifact_kind="html_prototype",
        gate_key="prototype",
        by_policy=by_policy,
    )
    context.results.set("prototype_decision", response)
    phase = (
        "revision_started"
        if request.revise_after_request
        else "prototype_revision"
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
            "revise"
            if state["phase"] == "revision_started"
            else "wait"
            if state["phase"] == "waiting_for_prototype_approval"
            else "end"
        ),
        {"revise": "prototype_agent", "wait": "prototype_decision_gate", "end": END},
    )
