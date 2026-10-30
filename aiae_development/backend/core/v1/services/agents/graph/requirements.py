"""Attach Requirements lead agents and human gates to the generic graph.

This module adds requirement generation, requirement approval, test-case generation and
test-case approval to the main graph. It records only durable identifiers in graph state
and leaves document generation to domain services.
"""

from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.nodes import requirements_agent, test_cases_agent
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.requirements import RequirementsDecisionService
from model.api.v1.requirements import (
    RequirementsDecisionRequest,
    RequirementsDecisionResponse,
)
from utils.v1.enum import ApprovalStatus


def _runtime(runtime: Runtime[AgentRuntimeContext]) -> AgentRuntimeContext:
    """Return the required runtime context for module."""
    if runtime.context is None:
        raise RuntimeError("Agent runtime context is required.")
    return runtime.context


async def requirements_decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed requirements for decision gate."""
    payload = interrupt(
        {
            "kind": "requirements_decision",
            "artifact_id": state["requirement_baseline_artifact_id"],
        }
    )
    request = RequirementsDecisionRequest.model_validate(payload)
    context = _runtime(runtime)
    response = await RequirementsDecisionService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
        artifact_kind="requirement_baseline",
        gate_key="requirements",
    )
    context.results.set("requirements_decision", response)
    return _decision_update(
        response,
        "requirements_revision",
        "test_cases_started",
        "waiting_for_requirements_approval",
    )


async def test_case_decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed test cases for case decision gate."""
    payload = interrupt(
        {
            "kind": "test_cases_decision",
            "artifact_id": state["test_case_baseline_artifact_id"],
        }
    )
    request = RequirementsDecisionRequest.model_validate(payload)
    context = _runtime(runtime)
    response = await RequirementsDecisionService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
        artifact_kind="test_case_baseline",
        gate_key="test_cases",
    )
    context.results.set("test_case_decision", response)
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
    if state["phase"] == "waiting_for_requirements_approval":
        return "requirements_decision_gate"
    if state["phase"] == "test_cases_started":
        return "test_cases_agent"
    return "end"


def _after_test_case_decision(state: ContextAgentState) -> str:
    """Choose the next workflow route after test case decision."""
    if state["phase"] == "waiting_for_test_case_approval":
        return "test_case_decision_gate"
    return "end"


def attach_requirements_workflow(builder: StateGraph) -> None:
    """Attach requirements workflow to the agent graph."""
    builder.add_node("requirements_agent", requirements_agent)
    builder.add_node("requirements_decision_gate", requirements_decision_gate)
    builder.add_node("test_cases_agent", test_cases_agent)
    builder.add_node("test_case_decision_gate", test_case_decision_gate)
    builder.add_edge("requirements_agent", "requirements_decision_gate")
    builder.add_conditional_edges(
        "requirements_decision_gate",
        _after_requirements_decision,
        {
            "requirements_decision_gate": "requirements_decision_gate",
            "test_cases_agent": "test_cases_agent",
            "end": END,
        },
    )
    builder.add_edge("test_cases_agent", "test_case_decision_gate")
    builder.add_conditional_edges(
        "test_case_decision_gate",
        _after_test_case_decision,
        {"test_case_decision_gate": "test_case_decision_gate", "end": END},
    )
