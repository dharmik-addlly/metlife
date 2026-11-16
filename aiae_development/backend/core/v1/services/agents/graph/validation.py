"""Validate graph scope, phases, and checkpoint thread selection.

These helpers ensure a request belongs to the expected workspace, system, version and
conversation. They also prevent actions from running in an invalid lifecycle phase or
checkpoint thread.
"""

from collections.abc import Mapping
from uuid import UUID

from core.v1.services.agents.runtime.state import (
    AgentRuntimeContext,
    ContextAgentState,
    chat_thread_id,
    lifecycle_thread_id,
)
from utils.v1.errors import ConflictError

_SCOPE_FIELDS = (
    "actor_id",
    "workspace_id",
    "system_id",
    "system_version_id",
    "conversation_id",
)


def require_initial_scope(
    state: ContextAgentState,
    runtime_context: AgentRuntimeContext,
) -> None:
    """Ensure request state belongs to the authenticated actor and workspace."""

    if state.get("actor_id") != str(runtime_context.principal.user_id) or state.get(
        "workspace_id"
    ) != str(runtime_context.principal.workspace_id):
        raise ConflictError("Agent request does not match the authenticated scope.")


def require_checkpoint_scope(
    checkpoint: Mapping[str, object],
    expected_state: ContextAgentState,
    runtime_context: AgentRuntimeContext,
    *,
    allow_actor_change: bool = False,
) -> None:
    """Reject a checkpoint that belongs to another workflow scope."""

    if not checkpoint or any(
        checkpoint.get(field) != expected_state.get(field)
        for field in _SCOPE_FIELDS
        if not (allow_actor_change and field == "actor_id")
    ):
        raise ConflictError("Agent checkpoint scope does not match this request.")
    require_initial_scope(expected_state, runtime_context)


def require_phase(
    checkpoint: Mapping[str, object],
    expected_phase: str,
) -> None:
    """Ensure a resume action matches the workflow's current phase."""

    if checkpoint.get("phase") != expected_phase:
        readable_phase = expected_phase.replace("_", " ")
        raise ConflictError(f"The workflow is not {readable_phase}.")


def graph_config(state: ContextAgentState) -> dict[str, object]:
    """Select an isolated checkpoint thread for the requested operation."""

    conversation_id = UUID(state["conversation_id"])
    operation = state["operation"]
    if operation == "chat":
        thread_id = chat_thread_id(conversation_id)
    elif operation in {"understanding", "context_package"}:
        thread_id = f"context-recovery:{operation}:{conversation_id}"
    else:
        thread_id = lifecycle_thread_id(conversation_id)
    return {"configurable": {"thread_id": thread_id}}
