"""Convert internal progress milestones into safe public workflow events.

This module accepts only the documented user-facing progress fields and adds workflow
scope identifiers before the SSE layer serializes the event for frontend consumers.
"""

from collections.abc import Mapping
from uuid import UUID

from core.v1.services.agents.workflow.types import AgentStreamEvent

_SAFE_PROGRESS_KEYS = {
    "observation",
    "stage",
    "step",
    "status",
    "message",
    "current_document",
    "documents_completed",
    "documents_total",
    "chunks_completed",
    "chunks_total",
    "task_id",
    "revision_task_ids",
    "background",
    "severity",
    "duration_ms",
    "attempt",
}


def progress_event(
    update: Mapping[str, object],
    system_id: UUID,
    conversation_id: UUID,
) -> AgentStreamEvent | None:
    """Return one sanitized event when an update contains a progress milestone."""
    progress = update.get("__progress__")
    if not isinstance(progress, Mapping):
        return None
    if progress.get("kind") == "chat_delta":
        text = progress.get("text")
        if isinstance(text, str) and text:
            return AgentStreamEvent(
                name="chat_delta",
                data={"conversation_id": str(conversation_id), "text": text},
            )
        return None
    if progress.get("kind") not in {"workflow_progress", "workflow_observation"}:
        return None
    data: dict[str, object] = {
        "system_id": str(system_id),
        "conversation_id": str(conversation_id),
    }
    data.update({key: progress[key] for key in _SAFE_PROGRESS_KEYS if key in progress})
    if progress.get("step") == "draft_ready" and "draft_checkpoint" in progress:
        # Internal handle for durable replay. Direct streams discard it.
        data["draft_checkpoint"] = progress["draft_checkpoint"]
    return AgentStreamEvent(
        name="workflow_observation"
        if progress.get("kind") == "workflow_observation"
        else "workflow_progress",
        data=data,
    )
