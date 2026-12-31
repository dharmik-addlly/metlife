"""Attach model-driven architecture and synthetic data to durable LangGraph pauses.

Generation and human review share the durable graph and exact-input artifact
contracts. No database sessions or providers are stored in graph checkpoints.
"""

from collections.abc import Awaitable, Callable
from uuid import UUID

from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime

from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.delivery_stages.service import DeliveryStageService
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.lifecycle import ArtifactDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.enum import ApprovalStatus


def generator(
    stage: str,
    *,
    after_build_approval: bool = False,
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
            after_build_approval=after_build_approval,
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
        context = runtime.context
        by_policy = await optional_review(context, state, state[stage + "_artifact_id"])
        payload = (
            {"artifact_id": state[stage + "_artifact_id"], "decision": "approve"}
            if by_policy
            else interrupt(
                {
                    "kind": stage + "_decision",
                    "artifact_id": state[stage + "_artifact_id"],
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
            artifact_kind=SPECS[stage].kind,
            gate_key=stage,
            by_policy=by_policy,
            storage=context.storage,
        )
        context.results.set(stage + "_decision", response)
        return {
            "approval_id": str(response.approval_id),
            "remaining_roles": [r.value for r in response.remaining_roles],
            "phase": "revision_started"
            if request.revise_after_request
            else stage + "_revision"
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
    builder.add_node(
        "post_build_tests_agent", generator("final_tests", after_build_approval=True)
    )
    builder.add_conditional_edges(
        "post_build_tests_agent",
        lambda state: "review" if state.get("approval_ids") else "end",
        {"review": "final_tests_decision_gate", "end": END},
    )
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
                "revise"
                if state["phase"] == "revision_started"
                else "wait"
                if state["phase"].startswith("waiting_for_")
                else "end"
            ),
            {"revise": stage + "_agent", "wait": stage + "_decision_gate", "end": END},
        )
