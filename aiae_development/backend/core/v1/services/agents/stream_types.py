"""Shared agent-stream event and invocation structures."""

from collections.abc import AsyncIterator, Mapping
from dataclasses import dataclass
from uuid import UUID

from core.v1.services.agents.state import AgentRuntimeContext, ContextAgentState


@dataclass(frozen=True, slots=True)
class AgentStreamEvent:
    name: str
    data: Mapping[str, object]


@dataclass(slots=True)
class PreparedAgentStream:
    conversation_id: UUID | None
    events: AsyncIterator[AgentStreamEvent]
    updates: AsyncIterator[dict[str, object]] | None
    run_id: UUID | None = None

    async def aclose(self) -> None:
        close_events = getattr(self.events, "aclose", None)
        if close_events is not None:
            await close_events()
        close_updates = getattr(self.updates, "aclose", None)
        if close_updates is not None:
            await close_updates()


@dataclass(frozen=True, slots=True)
class _AgentInvocation:
    state: ContextAgentState
    runtime: AgentRuntimeContext
