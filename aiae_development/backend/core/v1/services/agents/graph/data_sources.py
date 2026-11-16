"""Control the Data Design source-readiness boundary.

The nodes inspect current evidence, advance ready runs, and checkpoint the lifecycle
when the user must upload a source document."""

from uuid import UUID

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.context.source_context_builder import SourceContextBuilder
from utils.v1.errors import ConflictError


def _runtime(runtime: Runtime[AgentRuntimeContext]) -> AgentRuntimeContext:
    """Return the request runtime required to inspect current source evidence."""
    if runtime.context is None:
        raise RuntimeError("Agent runtime context is required.")
    return runtime.context


async def _sources_available(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> bool:
    """Return whether the active version has an uploaded source document."""
    context = _runtime(runtime)
    source_state = await SourceContextBuilder().load_fingerprint_state(
        context.session,
        UUID(state["system_id"]),
        UUID(state["system_version_id"]),
    )
    return bool(source_state.selected_artifact_ids)


async def data_source_readiness(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Advance when sources exist or prepare an upload checkpoint."""
    return {
        "phase": (
            "data_sources_started"
            if await _sources_available(state, runtime)
            else "waiting_for_data_sources"
        )
    }


async def data_source_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Pause for source upload, then verify evidence exists before generation."""
    interrupt({"kind": "data_sources_required"})
    if not await _sources_available(state, runtime):
        raise ConflictError("Upload at least one source document before Data Design.")
    return {"phase": "data_sources_started"}


def after_source_readiness(state: ContextAgentState) -> str:
    """Route ready evidence to generation and missing evidence to its input gate."""
    return (
        "data_sources_agent"
        if state["phase"] == "data_sources_started"
        else "data_source_gate"
    )


__all__ = ["after_source_readiness", "data_source_gate", "data_source_readiness"]
