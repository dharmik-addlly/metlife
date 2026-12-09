"""Translate planning graph updates into stable public progress and review events.

This formatter mirrors other stage-specific formatters while keeping generated HTML
out of streamed state. Clients receive only durable artifact and review identifiers.
"""

from collections.abc import Mapping


def planning_update_events(node: str, value: Mapping[str, object]) -> list[str] | None:
    """Return completion or decision events for the implementation planning stage."""
    if node == "planning_agent":
        return ["planning_completed"]
    if node != "planning_decision_gate":
        return None
    names = ["planning_approval_recorded"]
    if value.get("phase") in {"planning_revision", "revision_started"}:
        names.append("planning_revision_requested")
    elif value.get("phase") == "completed":
        names.append("workflow_completed")
    return names
