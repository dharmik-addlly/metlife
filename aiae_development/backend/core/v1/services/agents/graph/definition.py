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

from core.v1.services.agents.graph.build import attach_build_workflow
from core.v1.services.agents.graph.data_design import attach_data_design_workflow
from core.v1.services.agents.graph.delivery_stages import attach_delivery_stages
from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.planning import attach_planning_workflow
from core.v1.services.agents.graph.prototype import attach_prototype_workflow
from core.v1.services.agents.graph.requirements import attach_requirements_workflow
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes import (
    clarification_agent,
    context_chat_agent,
    context_package_agent,
)
from core.v1.services.agents.runtime.controller import Routes
from core.v1.services.agents.runtime.preparation import private_drafts
from core.v1.services.agents.runtime.state import (
    AgentOperation,
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_approval_service import ContextApprovalService
from model.api.v1.context import (
    ClarificationAnswersRequest,
    ContextPackageDecisionRequest,
)
from utils.v1.enum import ContextDecision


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
    return await _save_answers(state, require_agent_context(runtime.context), payload)


async def _save_answers(
    state: ContextAgentState,
    context: AgentRuntimeContext,
    payload: object,
) -> dict[str, object]:
    """Persist answers before checking clarity or updating an existing draft."""
    request = ClarificationAnswersRequest.model_validate(payload)
    response = await ClarificationService.save_answers(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
    )
    context.results.set("answers", response)
    choices = {
        answer.question_id for answer in request.answers if answer.exact_selection
    }
    if state.get("permission_scope_follow_up"):
        # The focused batch answers a new question about the interrupted draft.
        # Keep any pending replacement target from the original edit.
        return {"phase": "context_draft_started"}
    return {
        "exact_choice_reply_ids": [
            str(row.id)
            for row in response.answers
            if row.reply_to_message_id in choices
        ]
        if choices
        else [],
        "phase": "clarification_started"
        if context.agent_run_id is not None
        and request.replaces_package_id is None
        and ClarificationService.needs_follow_up(
            request,
            single_optional_question=state.get("single_optional_question", False),
        )
        else "context_draft_started",
        "replaces_context_package_id": (
            str(request.replaces_package_id) if request.replaces_package_id else None
        ),
    }


async def _decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Pause for a Context decision or a correction to the underlying answers."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(
        context, state, state["context_package_artifact_id"]
    )
    payload = (
        {
            "package_artifact_id": state["context_package_artifact_id"],
            "decision": "approve",
        }
        if by_policy
        else interrupt(
            {
                "kind": "data_owner_decision",
                "package_artifact_id": state["context_package_artifact_id"],
            }
        )
    )
    if payload.get("replaces_package_id"):
        update = await _save_answers(state, context, payload)
        _discard_replaced_preview(state)
        return update
    request = ContextPackageDecisionRequest.model_validate(payload)
    response = await ContextApprovalService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
        by_policy=by_policy,
        storage=context.storage,
    )
    context.results.set("decision", response)
    if request.decision is ContextDecision.REQUEST_CHANGES:
        _discard_replaced_preview(state)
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
    if request.revise_after_request:
        update.update(phase="context_draft_started", operation="revision")
    return update


def _discard_replaced_preview(state: ContextAgentState) -> None:
    """Stop the exact superseded draft after the edit has been accepted."""
    if pool := private_drafts.get():
        key = (
            UUID(state["system_id"]),
            UUID(state["system_version_id"]),
            UUID(state["conversation_id"]),
        )
        pool.finish(key, UUID(state["context_package_artifact_id"]))


def _route_operation(state: ContextAgentState) -> AgentOperation:
    """Choose the workflow route for operation."""
    return state["operation"]


def _after_context_decision(state: ContextAgentState) -> str:
    """Choose the next agent only for a decision that starts downstream work."""
    return {
        "requirements_started": "requirements_agent",
        "context_draft_started": "context_package_agent",
    }.get(state["phase"], "end")


def build_graph(
    checkpointer: BaseCheckpointSaver[Any],
) -> CompiledStateGraph:
    """Compile the Context-stage workflow with durable checkpoints."""
    builder = StateGraph(
        ContextAgentState,
        context_schema=AgentRuntimeContext,
    )
    register_routes(builder)
    return builder.compile(checkpointer=checkpointer, name="aiae-context")


def register_routes(builder: StateGraph | Routes) -> None:
    """Keep the stage order, gate policies and repair paths in one place."""
    builder.add_node("clarification_agent", clarification_agent)
    builder.add_node("answer_gate", _answer_gate)
    builder.add_node("context_package_agent", context_package_agent)
    builder.add_node("decision_gate", _decision_gate)
    builder.add_node("context_chat_agent", context_chat_agent)

    builder.add_conditional_edges(
        START,
        _route_operation,
        {
            "context_intake": "context_package_agent",
            "lifecycle": "clarification_agent",
            "context_refresh": "context_package_agent",
            "revision": "context_package_agent",
            "final_tests": "final_tests_agent",
            "chat": "context_chat_agent",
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
            "context_draft_started": "context_package_agent",
        },
    )
    builder.add_conditional_edges(
        "answer_gate",
        lambda state: state["phase"],
        {
            "clarification_started": "clarification_agent",
            "context_draft_started": "context_package_agent",
        },
    )
    builder.add_conditional_edges(
        "context_package_agent",
        lambda state: state["phase"],
        {
            "completed": END,
            "waiting_for_answers": "answer_gate",
            "waiting_for_approval": "decision_gate",
        },
    )
    builder.add_conditional_edges(
        "decision_gate",
        _after_context_decision,
        {
            "requirements_agent": "requirements_agent",
            "context_package_agent": "context_package_agent",
            "end": END,
        },
    )
    builder.add_edge("context_chat_agent", END)
    attach_requirements_workflow(builder)
    attach_data_design_workflow(builder)
    attach_planning_workflow(builder)
    attach_prototype_workflow(builder)
    attach_delivery_stages(builder)
    attach_build_workflow(builder)
