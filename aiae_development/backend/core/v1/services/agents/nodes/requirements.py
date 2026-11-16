"""Specialized lead-agent nodes for the Requirements stage.

The requirement node creates the POC requirement baseline, and the test-case node
creates its linked test definition. Both delegate persistence and evidence validation to
Requirements services.
"""

from uuid import UUID

from langgraph.runtime import Runtime

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.requirements import RequirementsGenerationService


async def requirements_agent(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
) -> dict[str, object]:
    """Build the governed requirements for agent."""
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    response = await RequirementsGenerationService.generate_requirements(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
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
    context = runtime.context
    if context is None:
        raise RuntimeError("Agent runtime context is required.")
    response = await RequirementsGenerationService.generate_test_cases(
        context.session,
        context.principal,
        UUID(state["system_id"]),
        UUID(state["conversation_id"]),
        context.provider,
        context.storage,
        context.correlation_id,
        progress=runtime.stream_writer,
    )
    context.results.set("test_cases", response)
    return {
        "test_case_baseline_artifact_id": str(response.artifact_id),
        "approval_ids": [str(value) for value in response.approval_ids],
        "phase": "waiting_for_test_case_approval",
    }
