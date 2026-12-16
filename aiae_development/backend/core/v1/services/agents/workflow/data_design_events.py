"""Format Data Design graph updates as stable public event names.

Keeping the stage specific mapping here leaves the shared workflow formatter focused on
normalization while preserving simple nontechnical event names for frontend clients.
"""

from collections.abc import Mapping

_AGENTS = {
    "data_sources_agent",
    "data_mapping_agent",
    "data_flow_agent",
    "data_model_agent",
}
_GATES = {
    "data_mapping_gate",
    "data_flow_gate",
    "data_model_gate",
}


def data_design_update_events(
    node: str, value: Mapping[str, object]
) -> list[str] | None:
    """Return Data Design events or None when the node belongs elsewhere."""
    if node in _AGENTS:
        return (
            [f"{node.removesuffix('_agent')}_completed"]
            if value.get("data_design_artifact_id")
            else []
        )
    if node not in _GATES:
        return None
    if not isinstance(value.get("approval_id"), str):
        return []
    names = ["data_design_approval_recorded"]
    phase = value.get("phase")
    if isinstance(phase, str) and phase.endswith("_revision"):
        names.append("data_design_revision_requested")
    elif phase == "completed":
        names.append("workflow_completed")
    return names


def data_design_interrupt(value: Mapping[str, object]) -> str | None:
    """Return the public waiting event for a Data Design interrupt."""
    if value.get("kind") == "data_sources_required":
        return "waiting_for_data_sources"
    if value.get("kind") != "data_design_decision":
        return None
    step = value.get("step")
    return f"waiting_for_data_{step}_approval" if isinstance(step, str) else None


__all__ = ["data_design_interrupt", "data_design_update_events"]
