"""Continue to Field Mapping when the project already has source evidence.

Use the recorded document selection for durable runs. Keep the existing selection
gate resumable for older conversations and for projects that lack usable documents.
"""

from uuid import UUID

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from core.v1.services.agents.runtime.state import AgentRuntimeContext, ContextAgentState
from core.v1.services.context.source_context_builder import SourceContextBuilder
from model.api.v1.data_design import StartDataDesignAction
from utils.v1.errors import ConflictError


def _runtime(runtime: Runtime[AgentRuntimeContext]) -> AgentRuntimeContext:
    """Return the request runtime required to inspect current source evidence."""
    if runtime.context is None:
        raise RuntimeError("Agent runtime context is required.")
    return runtime.context


async def _sources_available(
    state: ContextAgentState,
    runtime: Runtime[AgentRuntimeContext],
    selected: list[UUID] | None,
) -> bool:
    """Return whether the active version has an uploaded source document."""
    context = _runtime(runtime)
    source_state = await SourceContextBuilder().load_fingerprint_state(
        context.session,
        UUID(state["system_id"]),
        UUID(state["system_version_id"]),
        selected,
        include_message_sources=False,
    )
    return bool(source_state.selected_artifact_ids)


async def data_source_readiness(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Use the saved selection or all current sources when none was specified."""
    context = _runtime(runtime)
    proceed = (
        context.agent_run_id is not None
        or state["operation"] == "data_sources"
        or state.get("data_design_source_ids")
    )
    selection = state.get("data_design_source_ids")
    return {
        "phase": (
            "data_sources_started"
            if proceed
            and await _sources_available(
                state,
                runtime,
                [UUID(item) for item in selection] if selection is not None else None,
            )
            else "waiting_for_data_sources"
        )
    }


async def data_source_gate(
    state: ContextAgentState, runtime: Runtime[AgentRuntimeContext]
) -> dict[str, object]:
    """Wait for source selection, then verify evidence exists before generation."""
    selection = interrupt({"kind": "data_sources_required"})
    request = StartDataDesignAction.model_validate(
        {"action": "start_data_design", **selection}
    )
    if not await _sources_available(state, runtime, request.source_artifact_ids):
        raise ConflictError("Upload at least one source document before Data Design.")
    return {
        "phase": "data_sources_started",
        "data_design_source_ids": (
            [str(item) for item in request.source_artifact_ids]
            if request.source_artifact_ids is not None
            else None
        ),
    }


def after_source_readiness(state: ContextAgentState) -> str:
    """Route ready evidence to generation and missing evidence to its input gate."""
    return (
        "data_sources_agent"
        if state["phase"] == "data_sources_started"
        else "data_source_gate"
    )


__all__ = ["after_source_readiness", "data_source_gate", "data_source_readiness"]
