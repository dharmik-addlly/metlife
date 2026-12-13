"""Read approved Build tasks and the durable activity viewers can replay.

Project approved task records and saved execution events into the timeline shown to
Build reviewers.
"""

import re
from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import build_runs
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Execution, GitHubDelivery
from utils.v1.errors import QUALITY_REVIEW_PAUSE, NotFoundError, public_review_message

_ACTIVE = {"queued", "running"}


async def read_build_task_activity(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    storage: ArtifactStorage,
) -> dict:
    """Project live evidence without waiting for a final candidate."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    if scope.version is None:
        raise NotFoundError("Project version not found.")
    return await _version_task_activity(session, system_id, scope.version.id, storage)


async def _version_task_activity(
    session: AsyncSession, system_id: UUID, version_id: UUID, storage: ArtifactStorage
) -> dict:
    """Project task activity and delivery receipts for the authorized version."""
    plan, obj = await approved_input(
        session, system_id, version_id, "implementation_plan"
    )
    bundle = PlanningBundle.model_validate_json(
        await ArtifactEvidenceService.read_verified(storage, obj)
    )
    task_rows = {
        task.task_id: {
            "task_id": task.task_id,
            "title": task.title,
            "description": task.description,
            "depends_on": task.depends_on,
            "requirement_ids": task.requirement_ids,
            "status": "not_started",
            "artifact_id": None,
            "last_merged_artifact_id": None,
            "logs": [],
        }
        for task in bundle.plan.tasks
    }
    runs = list(
        reversed(
            list(
                await session.scalars(
                    build_runs(system_id, version_id)
                    .where(AgentRun.created_at >= plan.uploaded_at)
                    .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
                    .limit(20)
                )
            )
        )
    )
    activity = await session.scalars(
        select(AgentRunEvent)
        .where(
            AgentRunEvent.run_id.in_([run.id for run in runs]),
            AgentRunEvent.event_type.in_(
                (
                    "workflow_progress",
                    "workflow_failed",
                    "agent_run_cancelled",
                    "build_retry_scheduled",
                    "build_decision_required",
                )
            ),
        )
        .order_by(AgentRunEvent.run_id, AgentRunEvent.sequence)
    )
    project_logs = project_task_events(task_rows, runs, activity)

    merged = (
        select(GitHubDelivery.id)
        .where(
            GitHubDelivery.system_id == system_id,
            GitHubDelivery.artifact_id == Execution.output_artifact_id,
            GitHubDelivery.receipt["status"].as_string() == "merged",
        )
        .exists()
    )
    executions = await session.execute(
        select(Execution.step_key, Execution.output_artifact_id, merged)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.run_type == "task_build_candidate",
            Execution.step_key.in_(task_rows),
            Execution.output_artifact_id.is_not(None),
            Execution.started_at >= plan.uploaded_at,
        )
        .order_by(Execution.started_at, Execution.id)
    )
    for task_id, artifact_id, was_merged in executions:
        task = task_rows[task_id]
        task["artifact_id"] = artifact_id
        if was_merged:
            task["last_merged_artifact_id"] = artifact_id
    for task in task_rows.values():
        if (
            task["status"] == "not_started"
            and task["artifact_id"]
            and task["artifact_id"] == task["last_merged_artifact_id"]
        ):
            task["status"] = "completed"
    return {"tasks": list(task_rows.values()), "logs": project_logs}


def _validation_message(message: str, *, terminal: bool) -> str:
    """Explain a validation event without exposing model output."""
    if not terminal:
        return "The generated output did not pass validation in this attempt."
    message = public_review_message(message)
    if message == QUALITY_REVIEW_PAUSE or message.startswith(
        "The AI quality review could not be validated."
    ):
        return message
    return "Build stopped because the AI output could not be validated."


def project_task_events(
    task_rows: dict[str, dict], runs: list[AgentRun], activity: Iterable[AgentRunEvent]
) -> list[dict]:
    """Apply sequenced activity to approved tasks and retain run-level history."""
    # Old and new runs can have overlapping timestamps. Apply their states in run order.
    by_run: dict[UUID, list[AgentRunEvent]] = {run.id: [] for run in runs}
    for event in activity:
        by_run[event.run_id].append(event)

    latest_run = runs[-1] if runs else None
    project_logs: list[dict] = []
    for run in runs:
        events = by_run[run.id]
        last_retry = max(
            (
                event.sequence
                for event in events
                if event.event_type == "build_retry_scheduled"
            ),
            default=0,
        )
        open_tasks: set[str] = set()
        for event in events:
            payload = event.payload
            message = payload.get("message")
            if not isinstance(message, str) or not message:
                continue
            kind, step = event.event_type, payload.get("step")
            earlier = (
                run is not latest_run
                or event.sequence < last_retry
                or (kind == "workflow_failed" and run.status != "failed")
            )
            if kind == "workflow_progress" and step == "task_revision_scope":
                selected = payload.get("revision_task_ids")
                if isinstance(selected, list):
                    for key in selected:
                        if isinstance(key, str) and key in task_rows:
                            task_rows[key]["status"] = "pending"
            task_id = payload.get("task_id")
            task_start = step in {"task_implementation", "task_delivery"}
            task_step = task_start or step in {"task_completed", "task_needs_repair"}
            if (
                (task_step or kind == "workflow_failed")
                and not task_id
                and (matched := re.match(r"^(TASK-\d+)\b", message))
            ):
                task_id = matched[1]
            if task_start and task_id in task_rows:
                open_tasks.add(task_id)
            if step == "task_revision_scope":
                task_id = None
            elif kind == "build_retry_scheduled":
                # The next claim identifies which tasks it will resume.
                open_tasks.clear()
            elif task_id is None and len(open_tasks) == 1:
                task_id = next(iter(open_tasks))
            task = task_rows.get(task_id)
            if (
                payload.get("error_code") == "provider_invalid_response"
                and kind != "build_retry_scheduled"
            ):
                message = _validation_message(
                    message, terminal=kind == "workflow_failed" and not earlier
                )
            log = {
                "sequence": event.sequence,
                "at": event.created_at,
                "message": message,
                "run_id": run.id,
                "earlier_attempt": earlier,
            }
            if task is None:
                if (
                    run is latest_run
                    or step == "task_revision_scope"
                    or kind
                    in {
                        "workflow_failed",
                        "agent_run_cancelled",
                        "build_retry_scheduled",
                        "build_decision_required",
                    }
                ):
                    project_logs.append(log)
                continue
            if step == "task_completed":
                task["status"] = "completed"
                open_tasks.discard(task_id)
            elif earlier:
                if task["status"] != "completed" or task_start:
                    task["status"] = "pending"
            elif kind == "build_decision_required" and run.status == "waiting_human":
                task["status"] = "waiting_for_answer"
            elif step == "task_needs_repair" and run.status in _ACTIVE:
                task["status"] = "awaiting_repair"
            elif step == "task_needs_repair" or kind == "workflow_failed":
                task["status"] = "needs_attention"
            elif task["status"] != "completed" or task_start:
                task["status"] = "in_progress" if run.status in _ACTIVE else "stopped"
            task["logs"].append(log)

    return project_logs
