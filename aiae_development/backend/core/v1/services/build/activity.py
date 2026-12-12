"""Read approved Build tasks and the durable activity viewers can replay.

Project approved task records and saved execution events into the timeline shown to
Build reviewers.
"""

import re
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Execution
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
    version_id = scope.version.id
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
            "logs": [],
        }
        for task in bundle.plan.tasks
    }
    runs = list(
        reversed(
            list(
                await session.scalars(
                    select(AgentRun)
                    .where(
                        AgentRun.system_id == system_id,
                        AgentRun.system_version_id == version_id,
                        or_(
                            AgentRun.action.in_(("start_build", "revise_build")),
                            and_(
                                AgentRun.action == "retry_current_step",
                                AgentRun.current_stage == "build",
                            ),
                        ),
                        AgentRun.created_at >= plan.uploaded_at,
                    )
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
                ("workflow_progress", "workflow_failed", "agent_run_cancelled", "build_decision_required")
            ),
        )
        .order_by(AgentRunEvent.created_at, AgentRunEvent.sequence)
    )
    runs_by_id = {run.id: run for run in runs}
    current_tasks: dict[UUID, str] = {}
    latest_run = runs[-1] if runs else None
    project_logs: list[dict] = []
    for event in activity:
        run = runs_by_id[event.run_id]
        payload = event.payload
        message = payload.get("message")
        if not isinstance(message, str) or not message:
            continue
        if payload.get("error_code") == "provider_invalid_response":
            message = public_review_message(message)
            if message != QUALITY_REVIEW_PAUSE and not message.startswith(
                "The AI quality review could not be validated."
            ):
                message = "Build stopped because the AI output could not be validated."
        step = payload.get("step")
        task_id = payload.get("task_id")
        if (
            step in {"task_implementation", "task_delivery", "task_completed"}
            or event.event_type == "workflow_failed"
        ):
            if not task_id and (matched := re.match(r"^(TASK-\d+)\b", message)):
                task_id = matched[1]
            if (
                step in {"task_implementation", "task_delivery"}
                and task_id in task_rows
            ):
                current_tasks[run.id] = task_id
        task = task_rows.get(task_id or current_tasks.get(run.id))
        log = {"sequence": event.sequence, "at": event.created_at, "message": message}
        if task is None:
            if run is latest_run:
                project_logs.append(log)
            continue
        if step == "task_completed":
            task["status"] = "completed"
            current_tasks.pop(run.id, None)
        elif event.event_type == "build_decision_required" and run.status == "waiting_human":
            task["status"] = "waiting_for_answer"
        elif step == "task_needs_repair" and run.status in _ACTIVE:
            task["status"] = "awaiting_repair"
        elif step == "task_needs_repair" or event.event_type == "workflow_failed":
            task["status"] = "needs_attention"
        elif task["status"] != "completed" or step == "task_implementation":
            task["status"] = "in_progress" if run.status in _ACTIVE else "stopped"
        task["logs"].append(log)

    executions = await session.scalars(
        select(Execution)
        .where(
            Execution.system_id == system_id,
            Execution.system_version_id == version_id,
            Execution.run_type == "task_build_candidate",
            Execution.step_key.in_(task_rows),
            Execution.started_at >= plan.uploaded_at,
        )
        .order_by(Execution.started_at, Execution.id)
    )
    for execution in executions:
        task = task_rows[execution.step_key]
        if execution.output_artifact_id:
            task["artifact_id"] = execution.output_artifact_id
    return {"tasks": list(task_rows.values()), "logs": project_logs}
