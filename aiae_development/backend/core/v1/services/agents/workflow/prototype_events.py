"""Translate prototype graph updates into stable public progress and review events.

This formatter mirrors other stage-specific formatters while keeping generated HTML
out of streamed state. Clients receive only durable artifact and review identifiers.
"""

from collections.abc import Mapping


def prototype_update_events(node: str, value: Mapping[str, object]) -> list[str] | None:
    """Return completion or decision events for the HTML prototype stage."""
    if node == "prototype_agent":
        return ["prototype_completed"]
    if node != "prototype_decision_gate" or "phase" not in value:
        return None
    names = ["prototype_approval_recorded"]
    if value.get("phase") in {"prototype_revision", "revision_started"}:
        names.append("prototype_revision_requested")
    elif value.get("phase") == "completed":
        names.append("workflow_completed")
    return names
