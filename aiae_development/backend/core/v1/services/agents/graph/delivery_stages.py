"""Attach model-driven architecture and synthetic data to durable LangGraph pauses.

Generation and human review share the durable graph and exact-input artifact
contracts. No database sessions or providers are stored in graph checkpoints.
"""

from collections.abc import Awaitable, Callable
from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.delivery_stages.service import DeliveryStageService
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.requirements import RequirementsDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


def generator(
    stage: str,
) -> Callable[
    [ContextAgentState, Runtime[AgentRuntimeContext]], Awaitable[dict[str, object]]
]:
    """Build a node sharing the existing request-scoped dependencies."""

    async def generate(
        state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
    ) -> dict[str, object]:
        """Generate and expose an immutable artifact with its pending reviews."""
        context = runtime.context
        response = await DeliveryStageService.generate(
            context.session,
            context.principal,
            UUID(state["system_id"]),
            UUID(state["conversation_id"]),
            context.provider,
            context.storage,
            context.correlation_id,
            stage,
            progress=runtime.stream_writer,
        )
        context.results.set(stage, response)
        return {
            stage + "_artifact_id": str(response.artifact_id),
            "approval_ids": [str(i) for i in response.approval_ids],
            "phase": "waiting_for_" + stage + "_approval"
            if response.approval_ids
            else stage + "_failed",
        }

    return generate


def decision_gate(
    stage: str,
) -> Callable[
    [ContextAgentState, Runtime[AgentRuntimeContext]], Awaitable[dict[str, object]]
]:
    """Pause for every required role and bind decisions to exact artifact
    identities.
    """

    async def decide(
        state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
    ) -> dict[str, object]:
        """Resume only for an authorized exact-version human decision."""
        payload = interrupt(
            {"kind": stage + "_decision", "artifact_id": state[stage + "_artifact_id"]}
        )
        context = runtime.context
        response = await RequirementsDecisionService.decide(
            context.session,
            context.principal,
            UUID(state["system_id"]),
            UUID(state["conversation_id"]),
            RequirementsDecisionRequest.model_validate(payload),
            context.correlation_id,
            artifact_kind=SPECS[stage].kind,
            gate_key=stage,
        )
        context.results.set(stage + "_decision", response)
        return {
            "approval_id": str(response.approval_id),
            "remaining_roles": [r.value for r in response.remaining_roles],
            "phase": stage + "_revision"
            if response.status is ApprovalStatus.CHANGES_REQUESTED
            else "waiting_for_" + stage + "_approval"
            if response.remaining_roles
            else "completed",
        }

    return decide


def attach_delivery_stages(builder: StateGraph) -> None:
    """Architectural approval precedes Test Cases; dataset approval precedes
    Planning.
    """
    for stage in SPECS:
        builder.add_node(stage + "_agent", generator(stage))
        builder.add_node(stage + "_decision_gate", decision_gate(stage))
        builder.add_conditional_edges(
            stage + "_agent",
            lambda state: "review" if state.get("approval_ids") else "end",
            {"review": stage + "_decision_gate", "end": END},
        )
        builder.add_conditional_edges(
            stage + "_decision_gate",
            lambda state: (
                "wait" if state["phase"].startswith("waiting_for_") else "end"
            ),
            {"wait": stage + "_decision_gate", "end": END},
        )
