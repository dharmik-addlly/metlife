"""Attach Requirements and final test assurance to the generic graph.

Requirements approval advances into Data Design. After the approved ER model, detailed
test generation and its final approval complete the governed lifecycle.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime

from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes import requirements_agent, test_cases_agent
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.lifecycle import ArtifactDecisionService
from model.api.v1.requirements import (
    RequirementsDecisionRequest,
    RequirementsDecisionResponse,
)
from utils.v1.enum import ApprovalStatus


async def requirements_decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed requirements for decision gate."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(
        context, state, state["requirement_baseline_artifact_id"]
    )
    payload = (
        {
            "artifact_id": state["requirement_baseline_artifact_id"],
            "decision": "approve",
        }
        if by_policy
        else interrupt(
            {
                "kind": "requirements_decision",
                "artifact_id": state["requirement_baseline_artifact_id"],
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
        artifact_kind="requirement_baseline",
        gate_key="requirements",
        by_policy=by_policy,
    )
    context.results.set("requirements_decision", response)
    selection = state.get("artifact_ids") if context.agent_run_id is not None else None
    if response.data_design_source_ids:
        selection = [str(item) for item in response.data_design_source_ids]
    return {
        **_decision_update(
            response,
            "requirements_revision",
            "data_sources_check",
            "waiting_for_requirements_approval",
        ),
        "requirement_baseline_artifact_id": str(request.artifact_id),
        **(
            {"phase": "revision_started", "operation": "requirements_revision"}
            if request.revise_after_request
            else {}
        ),
        "data_design_source_ids": selection,
    }


async def test_case_decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed test cases for case decision gate."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(
        context, state, state["test_case_baseline_artifact_id"]
    )
    payload = (
        {"artifact_id": state["test_case_baseline_artifact_id"], "decision": "approve"}
        if by_policy
        else interrupt(
            {
                "kind": "test_cases_decision",
                "artifact_id": state["test_case_baseline_artifact_id"],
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
        artifact_kind="test_case_baseline",
        gate_key="test_cases",
        by_policy=by_policy,
    )
    context.results.set("test_case_decision", response)
    if request.revise_after_request:
        return {"phase": "revision_started", "approval_id": str(response.approval_id)}
    return _decision_update(
        response,
        "test_cases_revision",
        "completed",
        "waiting_for_test_case_approval",
    )


def _decision_update(
    response: RequirementsDecisionResponse,
    revision_phase: str,
    approved_phase: str,
    waiting_phase: str,
) -> dict[str, object]:
    """Build the workflow state update for the update decision."""
    if response.status is ApprovalStatus.CHANGES_REQUESTED:
        phase = revision_phase
    elif response.remaining_roles:
        phase = waiting_phase
    else:
        phase = approved_phase
    return {
        "approval_id": str(response.approval_id),
        "remaining_roles": [role.value for role in response.remaining_roles],
        "phase": phase,
    }


def _after_requirements_decision(state: ContextAgentState) -> str:
    """Choose the next workflow route after requirements decision."""
    if state["phase"] == "revision_started":
        return "requirements_agent"
    if state["phase"] == "waiting_for_requirements_approval":
        return "requirements_decision_gate"
    if state["phase"] == "data_sources_check":
        return "data_source_readiness"
    return "end"


def _after_test_case_decision(state: ContextAgentState) -> str:
    """Choose the next workflow route after test case decision."""
    if state["phase"] == "revision_started":
        return "test_cases_agent"
    if state["phase"] == "waiting_for_test_case_approval":
        return "test_case_decision_gate"
    return "end"


def attach_requirements_workflow(builder: StateGraph) -> None:
    """Attach requirements workflow to the agent graph."""
    builder.add_node("requirements_agent", requirements_agent)
    builder.add_node("requirements_decision_gate", requirements_decision_gate)
    builder.add_node("test_cases_agent", test_cases_agent)
    builder.add_node("test_case_decision_gate", test_case_decision_gate)
    builder.add_conditional_edges(
        "requirements_agent",
        lambda state: state["phase"],
        {
            "waiting_for_requirements_approval": "requirements_decision_gate",
            "completed": END,
        },
    )
    builder.add_conditional_edges(
        "requirements_decision_gate",
        _after_requirements_decision,
        {
            "requirements_agent": "requirements_agent",
            "requirements_decision_gate": "requirements_decision_gate",
            "data_source_readiness": "data_source_readiness",
            "end": END,
        },
    )
    builder.add_edge("test_cases_agent", "test_case_decision_gate")
    builder.add_conditional_edges(
        "test_case_decision_gate",
        _after_test_case_decision,
        {
            "test_cases_agent": "test_cases_agent",
            "test_case_decision_gate": "test_case_decision_gate",
            "end": END,
        },
    )
