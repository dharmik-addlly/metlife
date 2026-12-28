"""Attach Data Design generation and its three review gates.

The source inventory feeds Mapping automatically. Mapping, Flow, and ER pause for
their required reviewers before the next step runs.
"""

from collections.abc import Callable
from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime

from core.v1.services.agents.graph.data_sources import (
    after_source_readiness,
    data_source_gate,
    data_source_readiness,
)
from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes import (
    data_flow_agent,
    data_mapping_agent,
    data_model_agent,
    data_sources_agent,
)
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.data_design import DataDesignDecisionService
from model.api.v1.data_design import (
    DataDesignDecisionRequest,
    DataDesignDecisionResponse,
    DataDesignStep,
)
from utils.v1.enum import ApprovalStatus

_NEXT = {
    DataDesignStep.SOURCES: DataDesignStep.MAPPING,
    DataDesignStep.MAPPING: DataDesignStep.FLOW,
    DataDesignStep.FLOW: DataDesignStep.MODEL,
}


async def _decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
    step: DataDesignStep,
) -> dict[str, object]:
    """Pause for and record a decision on one exact Data Design artifact."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(context, state, state["data_design_artifact_id"])
    payload = (
        {
            "artifact_id": state["data_design_artifact_id"],
            "decision": "approve",
            "step": step.value,
        }
        if by_policy
        else interrupt(
            {
                "kind": "data_design_decision",
                "step": step.value,
                "artifact_id": state["data_design_artifact_id"],
            }
        )
    )
    request = DataDesignDecisionRequest.model_validate(payload)
    if request.step is not step:
        raise ValueError("The decision does not match the active Data Design step.")
    response = await DataDesignDecisionService.decide(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        request,
        context.correlation_id,
        by_policy=by_policy,
    )
    context.results.set("data_design_decision", response)
    update = _decision_update(response)
    if (
        request.revise_after_request
        and response.status is ApprovalStatus.CHANGES_REQUESTED
    ):
        update["phase"] = "data_design_revising"
    return update


def _decision_update(response: DataDesignDecisionResponse) -> dict[str, object]:
    """Translate a decision response into the next durable phase."""
    if response.status is ApprovalStatus.CHANGES_REQUESTED:
        phase = f"data_{response.step.value}_revision"
    elif response.remaining_roles:
        phase = f"waiting_for_data_{response.step.value}_approval"
    elif response.step is DataDesignStep.MODEL:
        phase = "architecture_started"
    else:
        phase = f"data_{_NEXT[response.step].value}_started"
    return {
        "approval_id": str(response.approval_id),
        "remaining_roles": [item.value for item in response.remaining_roles],
        "data_design_step": response.step.value,
        "phase": phase,
    }


async def mapping_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Review mappings and feasibility."""
    return await _decision_gate(state, runtime, DataDesignStep.MAPPING)


async def flow_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Review the end to end flow."""
    return await _decision_gate(state, runtime, DataDesignStep.FLOW)


async def model_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Review the final entity relationship model."""
    return await _decision_gate(state, runtime, DataDesignStep.MODEL)


def _route(step: DataDesignStep) -> Callable[[ContextAgentState], str]:
    """Return a route function for a Data Design approval gate."""

    def route(state: ContextAgentState) -> str:
        """Choose whether the current gate waits, advances, or stops."""
        if state["phase"] == f"waiting_for_data_{step.value}_approval":
            return "same"
        if state["phase"] == f"data_{step.value}_revision":
            return "end"
        if state["phase"] == "data_design_revising":
            return "revise"
        if step is DataDesignStep.MODEL:
            return "test_cases"
        return "next"

    return route


def attach_data_design_workflow(builder: StateGraph) -> None:
    """Attach generation nodes, pauses and sequential routes to the shared graph."""
    builder.add_node("data_source_readiness", data_source_readiness)
    builder.add_node("data_source_gate", data_source_gate)
    builder.add_node("data_sources_agent", data_sources_agent)
    builder.add_conditional_edges(
        "data_source_readiness",
        after_source_readiness,
        {
            "data_sources_agent": "data_sources_agent",
            "data_source_gate": "data_source_gate",
        },
    )
    builder.add_edge("data_source_gate", "data_sources_agent")
    builder.add_edge("data_sources_agent", "data_mapping_agent")
    entries = (
        (DataDesignStep.MAPPING, data_mapping_agent, mapping_gate),
        (DataDesignStep.FLOW, data_flow_agent, flow_gate),
        (DataDesignStep.MODEL, data_model_agent, model_gate),
    )
    for step, agent, gate in entries:
        builder.add_node(f"data_{step.value}_agent", agent)
        builder.add_node(f"data_{step.value}_gate", gate)
        if step is DataDesignStep.MODEL:
            builder.add_conditional_edges(
                "data_model_agent",
                lambda state: {
                    "data_mapping_repair": "repair",
                    "data_flow_repair": "flow",
                }.get(state["phase"], "review"),
                {
                    "repair": "data_mapping_agent",
                    "flow": "data_flow_agent",
                    "review": "data_model_gate",
                },
            )
        elif step is DataDesignStep.MAPPING:
            builder.add_conditional_edges(
                "data_mapping_agent",
                lambda state: (
                    "model" if state["phase"] == "data_model_started" else "review"
                ),
                {"model": "data_model_agent", "review": "data_mapping_gate"},
            )
        else:
            builder.add_edge(f"data_{step.value}_agent", f"data_{step.value}_gate")
        next_node = (
            f"data_{_NEXT[step].value}_agent" if step in _NEXT else "architecture_agent"
        )
        builder.add_conditional_edges(
            f"data_{step.value}_gate",
            _route(step),
            {
                "same": f"data_{step.value}_gate",
                "revise": f"data_{step.value}_agent",
                "next": next_node,
                "test_cases": next_node,
                "end": END,
            },
        )


__all__ = [
    "_decision_update",
    "attach_data_design_workflow",
]
