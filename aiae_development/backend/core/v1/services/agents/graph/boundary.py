"""Validate native control data and expose a stable snapshot to the review layer.

A logical retry can retain its original admission identity while the physical
head changes. The latter still fences every write from a competing worker.
"""

from dataclasses import dataclass

from pydantic import TypeAdapter

from core.v1.services.agents.graph.validation import graph_config
from core.v1.services.agents.runtime.state import ContextAgentState
from core.v1.services.agents.runtime.transitions import Transition
from utils.v1.errors import ConflictError

_STATE = TypeAdapter(ContextAgentState)


def validate(values: dict) -> dict:
    """Allow only declared, checkpoint-safe state fields."""
    if values.keys() - ContextAgentState.__annotations__.keys():
        raise ValueError("Unexpected field in checkpoint")
    return _STATE.validate_python(values, strict=True)


@dataclass(frozen=True)
class Task:
    """Describe the next step for the existing retry checks."""

    id: str
    name: str
    error: str | None


@dataclass(frozen=True)
class Snapshot:
    """Expose a native boundary to the shared review and recovery facade."""

    values: dict
    tasks: tuple[Task, ...]
    interrupts: tuple[dict, ...]
    metadata: dict
    config: dict


def snapshot(head: Transition | None) -> Snapshot:
    """Project checkpoint state without exposing provider objects."""
    if not head:
        return Snapshot({}, (), (), {}, {})
    if graph_config(head.values)["configurable"]["thread_id"] != head.thread:
        raise ConflictError("The workflow scope has changed.")
    checkpoint = head.admission or head
    return Snapshot(
        validate(head.values),
        (Task(checkpoint.id, head.node, checkpoint.error),) if head.node else (),
        (head.gate,) if head.gate else (),
        {
            "aiae_workflow_correlation_id": checkpoint.command,
            "aiae_head_command": head.command,
            "aiae_draft_origin": head.origin,
            "aiae_transition_kind": head.kind,
        },
        {
            "configurable": {
                "thread_id": head.thread,
                "checkpoint_id": checkpoint.id,
                "fence": head.id,
            }
        },
    )
