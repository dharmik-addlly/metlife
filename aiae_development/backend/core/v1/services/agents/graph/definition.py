"""Define the governed Context-stage LangGraph and its workflow gates.

This module connects specialized nodes, human approval pauses and routing
decisions into one compiled workflow. It contains graph shape only; request
execution and checkpoint lifecycle are handled elsewhere.
"""

from typing import Any
from uuid import UUID

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.graph.build import attach_build_workflow
from core.v1.services.agents.graph.data_design import attach_data_design_workflow
from core.v1.services.agents.graph.delivery_stages import attach_delivery_stages
from core.v1.services.agents.graph.planning import attach_planning_workflow
from core.v1.services.agents.graph.prototype import attach_prototype_workflow
from core.v1.services.agents.graph.requirements import attach_requirements_workflow
from core.v1.services.agents.nodes import (
    clarification_agent,
    context_chat_agent,
    context_package_agent,
    understanding_agent,
)
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentRuntimeContext,
    ContextAgentState,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_approval_service import ContextApprovalService
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from utils.v1.enum import ContextDecision


def _require_runtime(
    runtime: Runtime[AgentRuntimeContext],
) -> AgentRuntimeContext:
    """Require runtime before allowing the operation to continue."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    return context


async def _answer_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Pause for answers, then persist them through the governed service."""
    payload = interrupt(
        {
            "kind": "clarification_answers",
            "question_batch_id": state["question_batch_id"],
        }
    )
    request = ClarificationAnswersRequest.model_validate(payload)
    context = _require_runtime(runtime)
    response = await ClarificationService.save_answers(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
    )
    context.results.set("answers", response)
    return {
        "answer_message_ids": [str(answer.id) for answer in response.answers],
        "phase": "understanding_started",
    }


async def _decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Pause for the same user's approval or request-for-changes decision."""
    payload = interrupt(
        {
            "kind": "data_owner_decision",
            "package_artifact_id": state["context_package_artifact_id"],
        }
    )
    request = ContextPackageDecisionRequest.model_validate(payload)
    context = _require_runtime(runtime)
    response = await ContextApprovalService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
    )
    context.results.set("decision", response)
    phase = (
        "requirements_started"
        if request.decision is ContextDecision.APPROVE
        else "revision_discussion"
    )
    update: dict[str, object] = {
        "approval_id": str(response.approval_id),
        "decision": request.decision.value,
        "phase": phase,
    }
    if request.comment is not None:
        update["review_comment"] = request.comment
    return update


def _route_operation(state: ContextAgentState) -> AgentOperation:
    """Choose the workflow route for operation."""
    return state["operation"]


async def understanding_decision_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Pause for a source-bound Understanding review before creating the package."""
    from core.v1.services.context.understanding_approval import decide_understanding
    from model.api.v1.requirements import RequirementsDecisionRequest

    payload = interrupt(
        {
            "kind": "understanding_decision",
            "artifact_id": state["understanding_artifact_id"],
        }
    )
    context = _require_runtime(runtime)
    response = await decide_understanding(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        RequirementsDecisionRequest.model_validate(payload),
        context.correlation_id,
    )
    context.results.set("understanding_decision", response)
    return {
        "approval_id": str(response.approval_id),
        "phase": "context_package_started"
        if response.status.value == "approved"
        else "understanding_revision",
    }


def _after_context_package(state: ContextAgentState) -> str:
    """Choose the next workflow route after context package."""
    if state["operation"] == "context_package":
        return "end"
    return "decision_gate"


def _after_context_decision(state: ContextAgentState) -> str:
    """Continue approved context into requirements or stop for revision."""
    return "requirements_agent" if state["phase"] == "requirements_started" else "end"


def build_graph(
    checkpointer: BaseCheckpointSaver[Any],
) -> CompiledStateGraph:
    """Compile the Context-stage workflow with durable checkpoints."""
    builder = StateGraph(
        ContextAgentState,
        context_schema=AgentRuntimeContext,
    )
    builder.add_node("clarification_agent", clarification_agent)
    builder.add_node("answer_gate", _answer_gate)
    builder.add_node("understanding_agent", understanding_agent)
    builder.add_node("context_package_agent", context_package_agent)
    builder.add_node("decision_gate", _decision_gate)
    builder.add_node("context_chat_agent", context_chat_agent)

    builder.add_conditional_edges(
        START,
        _route_operation,
        {
            "lifecycle": "clarification_agent",
            "revision": "understanding_agent",
            "understanding_revision": "understanding_agent",
            "final_tests": "final_tests_agent",
            "chat": "context_chat_agent",
            "understanding": "understanding_agent",
            "context_package": "context_package_agent",
            "requirements": "requirements_agent",
            "requirements_revision": "requirements_agent",
            "test_cases": "test_cases_agent",
            "test_cases_revision": "test_cases_agent",
            "data_sources": "data_source_readiness",
            "data_sources_revision": "data_sources_agent",
            "data_mapping_revision": "data_mapping_agent",
            "data_flow_revision": "data_flow_agent",
            "data_model_revision": "data_model_agent",
            "architecture": "architecture_agent",
            "architecture_revision": "architecture_agent",
            "synthetic_data": "synthetic_data_agent",
            "synthetic_data_revision": "synthetic_data_agent",
            "planning": "planning_agent",
            "planning_revision": "planning_agent",
            "build": "build_agent",
            "build_revision": "build_agent",
            "prototype": "prototype_agent",
            "prototype_revision": "prototype_agent",
        },
    )
    builder.add_conditional_edges(
        "clarification_agent",
        lambda state: state["phase"],
        {
            "waiting_for_answers": "answer_gate",
            "understanding_started": "understanding_agent",
        },
    )
    builder.add_edge("answer_gate", "understanding_agent")
    builder.add_node("understanding_decision_gate", understanding_decision_gate)
    builder.add_edge("understanding_agent", "understanding_decision_gate")
    builder.add_conditional_edges(
        "understanding_decision_gate",
        lambda state: "next" if state["phase"] == "context_package_started" else "end",
        {"next": "context_package_agent", "end": END},
    )
    builder.add_conditional_edges(
        "context_package_agent",
        _after_context_package,
        {"decision_gate": "decision_gate", "end": END},
    )
    builder.add_conditional_edges(
        "decision_gate",
        _after_context_decision,
        {"requirements_agent": "requirements_agent", "end": END},
    )
    builder.add_edge("context_chat_agent", END)
    attach_requirements_workflow(builder)
    attach_data_design_workflow(builder)
    attach_planning_workflow(builder)
    attach_prototype_workflow(builder)
    attach_delivery_stages(builder)
    attach_build_workflow(builder)
    return builder.compile(checkpointer=checkpointer, name="aiae-context")
