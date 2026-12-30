"""Specialized lead-agent nodes for the Requirements stage.

The requirement node creates the POC requirement baseline, and the test-case node
creates its linked test definition. Both delegate persistence and evidence validation to
Requirements services.
"""

from uuid import UUID

from langgraph.runtime import Runtime
from sqlalchemy import select

from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    require_agent_context,
)
from core.v1.services.requirements import RequirementsGenerationService
from core.v1.services.requirements.approved_revision import generate_requirement_change
from core.v1.services.requirements.working_draft import publish_working_draft
from model.database.v1 import Conversation
from utils.v1.constant import (
    REQUIREMENT_CHANGE_VIEW_PREFIX,
    REQUIREMENT_DRAFT_VIEW_PREFIX,
)


async def requirements_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed requirements for agent."""
    context = require_agent_context(runtime.context)
    conversation_id = UUID(state["conversation_id"])
    view_key = await context.session.scalar(
        select(Conversation.view_key).where(Conversation.id == conversation_id)
    )
    args = (
        context.session,
        context.principal,
        UUID(state["system_id"]),
        conversation_id,
    )
    if (
        view_key
        and view_key.startswith(REQUIREMENT_DRAFT_VIEW_PREFIX)
        and state["operation"] != "requirements_revision"
    ):
        response = await publish_working_draft(
            *args,
            UUID(view_key.removeprefix(REQUIREMENT_DRAFT_VIEW_PREFIX)),
            context.storage,
            context.correlation_id,
        )
    elif view_key and view_key.startswith(REQUIREMENT_CHANGE_VIEW_PREFIX):
        response = await generate_requirement_change(
            *args,
            UUID(view_key.removeprefix(REQUIREMENT_CHANGE_VIEW_PREFIX)),
            context.provider,
            context.storage,
            context.correlation_id,
            progress=runtime.stream_writer,
        )
        if response is None:
            return {"phase": "completed"}
    else:
        response = await RequirementsGenerationService.generate_requirements(
            *args,
            context.provider,
            context.storage,
            context.correlation_id,
            progress=runtime.stream_writer,
            review_origin=(
                context.data_review_origin[1]
                if context.data_review_origin
                and context.data_review_origin[0] == "requirements_agent"
                else None
            ),
        )
    context.results.set("requirements", response)
    return {
        "requirement_baseline_artifact_id": str(response.artifact_id),
        "approval_ids": [str(value) for value in response.approval_ids],
        "phase": "waiting_for_requirements_approval",
    }


async def test_cases_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed test cases for cases agent."""
    context = require_agent_context(runtime.context)
    response = await RequirementsGenerationService.generate_test_cases(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
        review_origin=(
            context.data_review_origin[1]
            if context.data_review_origin
            and context.data_review_origin[0] == "test_cases_agent"
            else None
        ),
    )
    context.results.set("test_cases", response)
    return {
        "test_case_baseline_artifact_id": str(response.artifact_id),
        "approval_ids": [str(value) for value in response.approval_ids],
        "phase": "waiting_for_test_case_approval",
    }
