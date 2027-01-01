"""Read approved Build tasks and the durable activity viewers can replay.

Project approved task records and saved execution events into the timeline shown to
Build reviewers.
"""

import re
from collections.abc import Iterable
from contextlib import suppress
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from core.v1.services.agents.jobs.build_runs import build_runs
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Execution, GitHubDelivery
from utils.v1.errors import NotFoundError, public_build_pause

_ACTIVE = {"queued", "running"}
_TASK_REQUESTS = {
    "VerificationContract": (
        "Preparing the acceptance test plan",
        "Revising the acceptance test plan",
        "Acceptance test plan prepared",
    ),
    "VerificationSuite": (
        "Writing acceptance tests",
        "Revising acceptance tests",
        "Acceptance test draft prepared",
    ),
    "ArtifactQualityReview": (
        "Reviewing the task draft",
        "Reviewing the revised task draft",
        "Task draft review finished",
    ),
    "CodingTurn": (
        "Preparing the next code change",
        "Retrying the code change",
        "Code change proposed",
    ),
}


def _request_message(payload: dict, *, verifying: bool) -> str | None:
    """Translate known task requests into public activity."""
    step = payload.get("step")
    if not isinstance(step, str) or step not in _TASK_REQUESTS:
        return None
    start, retry, finished = _TASK_REQUESTS[step]
    if step == "ArtifactQualityReview" and verifying:
        start = "Reviewing acceptance tests"
        retry = "Reviewing revised acceptance tests"
        finished = "Acceptance test review finished"
    status = payload.get("status")
    if status == "running":
        return retry if payload["observation"].get("recovery") is True else start
    if status == "failed":
        return f"{start} was interrupted"
    if status == "completed":
        return finished
    return None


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
            "implementation_completed": False,
            "revision_selected": None,
            "logs": [],
        }
        for task in bundle.plan.tasks
    }
    runs = list(
        reversed(
            list(
                await session.scalars(
                    build_runs(system_id, version_id, include_unstaged=True)
                    .options(load_only(AgentRun.id, AgentRun.status))
                    .where(AgentRun.created_at >= plan.uploaded_at)
                    .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
                    .limit(20)
                )
            )
        )
    )
    activity = await session.scalars(
        select(AgentRunEvent)
        .options(
            load_only(
                AgentRunEvent.run_id,
                AgentRunEvent.sequence,
                AgentRunEvent.event_type,
                AgentRunEvent.created_at,
                AgentRunEvent.payload,
            )
        )
        .where(
            AgentRunEvent.run_id.in_([run.id for run in runs]),
            or_(
                AgentRunEvent.event_type.in_(
                    (
                        "workflow_progress",
                        "workflow_failed",
                        "agent_run_cancelled",
                        "build_retry_scheduled",
                        "build_decision_required",
                        "agent_run_recovered",
                    )
                ),
                (AgentRunEvent.event_type == "workflow_observation")
                & AgentRunEvent.payload["step"].as_string().in_(_TASK_REQUESTS),
            ),
        )
        .order_by(AgentRunEvent.run_id, AgentRunEvent.sequence)
    )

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
        .order_by(
            func.coalesce(Execution.completed_at, Execution.started_at),
            Execution.started_at,
            Execution.id,
        )
    )
    # Plan order is stable across retries. A revision of an early task may
    # contain the newest cumulative project even when later tasks are complete.
    snapshot_order = {}
    for position, (task_id, artifact_id, was_merged) in enumerate(executions):
        snapshot_order[artifact_id] = position
        task = task_rows[task_id]
        task["artifact_id"] = artifact_id
        if was_merged:
            task["last_merged_artifact_id"] = artifact_id
            task["implementation_completed"] = True
    project_logs = project_task_events(task_rows, runs, activity)
    for task in task_rows.values():
        if (
            task["status"] == "not_started"
            and not task["revision_selected"]
            and task["artifact_id"]
            and task["artifact_id"] == task["last_merged_artifact_id"]
        ):
            task["status"] = "completed"
    result = {"tasks": list(task_rows.values()), "logs": project_logs}
    if snapshot_order:
        snapshots = (
            task["last_merged_artifact_id"]
            if task["revision_selected"] is False and task["last_merged_artifact_id"]
            else task["artifact_id"]
            for task in task_rows.values()
            if task["artifact_id"]
        )
        result["latest_snapshot_id"] = max(snapshots, key=snapshot_order.__getitem__)
    return result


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
                if event.event_type in {"build_retry_scheduled", "agent_run_recovered"}
            ),
            default=0,
        )
        scopes = {
            event.sequence: {
                item for item in ids if isinstance(item, str) and item in task_rows
            }
            for event in events
            if event.event_type == "workflow_progress"
            and event.payload.get("step") == "task_revision_scope"
            and isinstance(ids := event.payload.get("revision_task_ids"), list)
        }
        latest_scope = max((seq for seq, ids in scopes.items() if ids), default=0)
        open_tasks: set[str] = set()
        verification_tasks: set[str] = set()
        for event in events:
            payload = event.payload
            kind, step = event.event_type, payload.get("step")
            message = payload.get("message")
            if (
                step == "completed"
                and message == "Build checks passed; ready for human review"
            ):
                # Older workers also wrote this message before automatic delivery.
                message = "Build checks passed"
            task_id = payload.get("task_id")
            if kind == "workflow_observation":
                observation = payload.get("observation")
                if not isinstance(observation, dict):
                    continue
                task_id = observation.get("build_task")
                if not isinstance(task_id, str) or task_id not in task_rows:
                    continue
                if step in ("VerificationContract", "VerificationSuite"):
                    verification_tasks.add(task_id)
                elif step == "CodingTurn":
                    verification_tasks.discard(task_id)
                message = _request_message(
                    payload, verifying=task_id in verification_tasks
                )
            elif kind == "agent_run_recovered":
                message = "Build resumed after a worker interruption"
            if not isinstance(message, str) or not message:
                continue
            earlier = (
                run is not latest_run
                or event.sequence < max(last_retry, latest_scope)
                or (kind == "workflow_failed" and run.status != "failed")
            )
            if event.sequence == latest_scope and run is latest_run:
                # A reclaimed command can select a different subset on the same run.
                open_tasks.clear()
                verification_tasks.clear()
                for key, row in task_rows.items():
                    row["revision_selected"] = key in scopes[latest_scope]
                    row["status"] = (
                        "pending"
                        if row["revision_selected"]
                        else "completed"
                        if row.get("implementation_completed")
                        or row["status"] == "completed"
                        else "not_started"
                    )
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
            elif kind in {"build_retry_scheduled", "agent_run_recovered"}:
                # The next claim identifies which tasks it will resume.
                if kind == "agent_run_recovered" and len(open_tasks) == 1:
                    task_id = next(iter(open_tasks))
                open_tasks.clear()
                verification_tasks.clear()
            elif task_id is None and len(open_tasks) == 1:
                task_id = next(iter(open_tasks))
            task = task_rows.get(task_id)
            outside_scope = bool(
                task is not None
                and run is latest_run
                and latest_scope
                and event.sequence > latest_scope
                and task_id not in scopes[latest_scope]
            )
            earlier = earlier or outside_scope
            artifact_id = None
            if (
                kind == "workflow_failed"
                and payload.get("error_code") == "build_checks_failed"
            ):
                stored = payload.get("artifact_id")
                if stored is None and (
                    match := re.search(
                        r"\bInspect /build-tasks/([\da-fA-F-]{36})\b", message
                    )
                ):
                    stored = match[1]
                if isinstance(stored, str):
                    with suppress(ValueError):
                        artifact_id = str(UUID(stored))
            if kind == "workflow_failed":
                message = (
                    public_build_pause(payload.get("error_code"), earlier=earlier)
                    or message
                )
            log = {
                "sequence": event.sequence,
                "at": event.created_at,
                "message": message,
                "run_id": run.id,
                "earlier_attempt": earlier,
                **({"step": step} if step else {}),
                **(
                    {"severity": payload["severity"]}
                    if isinstance(payload.get("severity"), str)
                    else {}
                ),
                **({"artifact_id": artifact_id} if artifact_id else {}),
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
            if kind in {"workflow_observation", "agent_run_recovered"}:
                # Parallel test requests can emit the same update in a burst.
                previous = task["logs"][-1] if task["logs"] else None
                if (
                    previous
                    and previous["run_id"] == run.id
                    and previous["earlier_attempt"] == earlier
                    and previous["message"] == message
                ):
                    task["logs"][-1] = log
                else:
                    task["logs"].append(log)
                continue
            if outside_scope:
                task["logs"].append(log)
                open_tasks.discard(task_id)
                continue
            if step == "task_completed":
                task["implementation_completed"] = True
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
            # The durable stream retains every count. Keep the timeline compact
            # without losing tool results, retry boundaries or task ownership.
            logs = task["logs"]
            if (
                step == "coding_output"
                and logs
                and logs[-1].get("step") == step
                and logs[-1]["run_id"] == run.id
                and logs[-1]["earlier_attempt"] == earlier
            ):
                logs[-1] = log
            else:
                logs.append(log)

    return project_logs
