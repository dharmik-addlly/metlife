"""Shared agent-stream event and invocation structures.

These dataclasses carry one prepared event stream and its optional underlying update
stream. Their close method releases both iterators when a request completes or the
client disconnects.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import AsyncExitStack
from dataclasses import dataclass
from uuid import UUID

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState

WORKFLOW_STARTED_EVENTS = {
    "start_final_tests": "final_tests_started",
    "start_test_cases": "test_cases_started",
    "start_architecture": "architecture_started",
    "revise_architecture": "architecture_revision_started",
    "start_synthetic_data": "synthetic_data_started",
    "revise_synthetic_data": "synthetic_data_revision_started",
    "start_context": "clarification_started",
    "refresh_context": "context_package_started",
    "submit_answers": "context_package_started",
    "revise_context_package": "revision_started",
    "start_requirements": "requirements_started",
    "revise_requirements": "requirements_revision_started",
    "revise_test_cases": "test_cases_revision_started",
    "start_data_design": "data_sources_started",
    "revise_data_design": "data_design_revision_started",
    "start_build": "build_started",
    "revise_build": "build_revision_started",
    "start_planning": "planning_started",
    "revise_planning": "planning_revision_started",
    "start_prototype": "prototype_started",
    "revise_prototype": "prototype_revision_started",
}


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    """Define the data and behavior for agent stream event."""

    name: str
    data: Mapping[str, object]


@dataclass(slots=True)
class PreparedAgentStream:
    """Define the data and behavior for prepared agent stream."""

    conversation_id: UUID | None
    events: AsyncIterator[AgentStreamEvent]
    updates: AsyncIterator[dict[str, object]] | None
    run_id: UUID | None = None
    on_close: Callable[[], Awaitable[None]] | None = None

    async def aclose(self) -> None:
        """Close prepared agent stream and release its resources."""
        close, self.on_close = self.on_close, None
        async with AsyncExitStack() as cleanup:
            if close is not None:
                cleanup.push_async_callback(close)
            close_updates = getattr(self.updates, "aclose", None)
            if close_updates is not None:
                cleanup.push_async_callback(close_updates)
            close_events = getattr(self.events, "aclose", None)
            if close_events is not None:
                cleanup.push_async_callback(close_events)


@dataclass(frozen=True, slots=True)
class _AgentInvocation:
    """Define the data and behavior for agent invocation."""

    state: ContextAgentState
    runtime: AgentRuntimeContext
