"""Define the provider-neutral progress contract used by long agent operations.

Services emit these milestones without depending on LangGraph, SSE, or an API response
format, which keeps generation logic reusable in direct service calls and tests.
"""

from collections.abc import Callable
from typing import Literal, NotRequired, TypedDict

ProgressStatus = Literal[
    "running", "completed", "deferred", "warning", "failed", "cancelled"
]
ProgressSeverity = Literal["info", "success", "warning", "error"]


class WorkflowProgress(TypedDict):
    """One truthful, user-facing milestone emitted while work is in progress."""

    kind: Literal["workflow_progress"]
    stage: str
    step: str
    status: ProgressStatus
    message: str
    current_document: NotRequired[str]
    documents_completed: NotRequired[int]
    documents_total: NotRequired[int]
    chunks_completed: NotRequired[int]
    chunks_total: NotRequired[int]
    task_id: NotRequired[str]
    revision_task_ids: NotRequired[list[str]]
    draft_checkpoint: NotRequired[str]
    background: NotRequired[bool]
    severity: NotRequired[ProgressSeverity]
    duration_ms: NotRequired[int]


ProgressReporter = Callable[[WorkflowProgress], None]


def report_progress(
    reporter: ProgressReporter | None,
    *,
    stage: str,
    step: str,
    message: str,
    status: ProgressStatus = "running",
    current_document: str | None = None,
    documents_completed: int | None = None,
    documents_total: int | None = None,
    chunks_completed: int | None = None,
    chunks_total: int | None = None,
    task_id: str | None = None,
    revision_task_ids: list[str] | None = None,
    draft_checkpoint: str | None = None,
    background: bool | None = None,
    severity: ProgressSeverity | None = None,
    duration_ms: int | None = None,
) -> None:
    """Emit a progress milestone when the caller supplied a stream reporter."""
    if reporter is None:
        return
    progress = WorkflowProgress(
        kind="workflow_progress",
        stage=stage,
        step=step,
        status=status,
        message=message,
    )
    optional = {
        "current_document": current_document,
        "documents_completed": documents_completed,
        "documents_total": documents_total,
        "chunks_completed": chunks_completed,
        "chunks_total": chunks_total,
        "task_id": task_id,
        "revision_task_ids": revision_task_ids,
        "draft_checkpoint": draft_checkpoint,
        "background": background,
        "severity": severity,
        "duration_ms": duration_ms,
    }
    progress.update(
        {key: value for key, value in optional.items() if value is not None}
    )
    reporter(progress)
