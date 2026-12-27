"""Attach approved-plan Build and exact-version human review to the lifecycle.

Generation runs without Git. Real checks must pass before Technical Owner and QA
review; failed runs stop for revision, and approved candidates advance to the
Test stage.
"""

from uuid import UUID

import httpx
from langgraph.graph import END, StateGraph
from langgraph.runtime import Runtime
from sqlalchemy import select

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from core.v1.integrations.github.client import GitHubClient
from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.review_policy import optional_review
from core.v1.services.agents.nodes.build import build_agent
from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.github.delivery import deliver_build
from core.v1.services.lifecycle import ArtifactDecisionService
from model.api.v1.requirements import RequirementsDecisionRequest
from model.database.v1 import GitHubConnection
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import DomainError


async def build_decision_gate(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Record each authorized review on the exact candidate and its inputs."""
    context = require_agent_context(runtime.context)
    by_policy = await optional_review(context, state, state["build_artifact_id"])
    payload = (
        {"artifact_id": state["build_artifact_id"], "decision": "approve"}
        if by_policy
        else interrupt(
            {"kind": "build_decision", "artifact_id": state["build_artifact_id"]}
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
        artifact_kind="build_candidate",
        gate_key="build",
        by_policy=by_policy,
    )
    context.results.set("build_decision", response)
    phase = (
        "revision_started"
        if request.revise_after_request
        else "build_revision"
        if response.status is ApprovalStatus.CHANGES_REQUESTED
        else "waiting_for_build_approval"
        if response.remaining_roles
        else "completed"
    )
    return {
        "approval_id": str(response.approval_id),
        "phase": phase,
        "remaining_roles": [r.value for r in response.remaining_roles],
    }


def attach_build_workflow(builder: StateGraph) -> None:
    """Stop failed checks; pause passed candidates for all required reviewers."""
    builder.add_node("build_agent", build_agent)
    builder.add_node("build_decision_gate", build_decision_gate)
    builder.add_node("build_delivery", build_delivery)
    for name in ("build_agent", "build_decision_gate"):
        builder.add_conditional_edges(
            name,
            lambda state: (
                "revise"
                if state["phase"] == "revision_started"
                else "review"
                if state["phase"] == "waiting_for_build_approval"
                else "delivery"
                if state["phase"] == "completed"
                else "end"
            ),
            {
                "revise": "build_agent",
                "review": "build_decision_gate",
                "delivery": "build_delivery",
                "end": END,
            },
        )
    builder.add_conditional_edges(
        "build_delivery",
        lambda state: (
            "test"
            if state.get("github_delivery_status") == "merged"
            or (
                state.get("github_delivery_status") in {"disabled", "not_connected"}
                and not BuildConfig().requires_delivery(UUID(state["system_id"]))
            )
            else "end"
        ),
        {"test": "post_build_tests_agent", "end": END},
    )


async def build_delivery(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Optionally deliver the approved exact build; preserve a resumable status."""
    context = runtime.context
    settings = GitHubConfig()
    if not settings.GITHUB_AUTO_DELIVERY:
        return {"github_delivery_status": "disabled"}
    sid = UUID(state["system_id"])
    if sid in BuildConfig().AIAE_BUILD_LOCAL_SYSTEM_IDS:
        return {"github_delivery_status": "disabled"}
    connected = await context.session.scalar(
        select(GitHubConnection).where(
            GitHubConnection.system_id == sid,
            GitHubConnection.status == "connected",
        )
    )
    if connected is None:
        return {"github_delivery_status": "not_connected"}
    try:
        async with httpx.AsyncClient(
            timeout=settings.GITHUB_HTTP_TIMEOUT_SECONDS
        ) as http:
            data = await deliver_build(
                context.session,
                context.principal,
                sid,
                UUID(state["build_artifact_id"]),
                context.storage,
                GitHubClient(settings, http),
                context.correlation_id,
                automated_delivery=True,
            )
        context.results.set("build_delivery", data)
        return {"github_delivery_status": data["status"]}
    except DomainError:
        await context.session.rollback()
        return {"github_delivery_status": "blocked"}
