"""Read safe measured stage/step timing and review history for visible projects.

Recorded execution observations are combined with durable events and human
decisions. Unmeasured accuracy stays null and review coverage remains a
separately labeled quantity.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.requirements.evidence_queries import (
    deliverable_stage,
    required_roles,
)
from core.v1.services.telemetry.observations import canonical_stage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Approval, Artifact, Execution


async def workflow_metrics(
    system_id: UUID,
    principal: CurrentPrincipal,
    session: AsyncSession,
) -> dict:
    """Report observations without inferring unmeasured business accuracy."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    rows = list(
        await session.scalars(
            select(Execution)
            .where(
                Execution.system_id == system_id,
                Execution.system_version_id == scope.system.working_version_id,
            )
            .order_by(Execution.started_at)
        )
    )
    by_id = {}
    for row in rows:
        if row.run_type == "workflow_observation" and row.result_summary:
            item = json.loads(row.result_summary)
            by_id[item["id"]] = item
    # Durable events survive worker loss even if the request journal could not flush.
    events = await session.scalars(
        select(AgentRunEvent)
        .join(AgentRun, AgentRun.id == AgentRunEvent.run_id)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == scope.system.working_version_id,
            AgentRunEvent.event_type == "workflow_observation",
        )
        .order_by(AgentRunEvent.created_at)
    )
    for event in events:
        item = event.payload.get("observation")
        if item and (
            item["id"] not in by_id or by_id[item["id"]]["status"] == "running"
        ):
            by_id[item["id"]] = item
    observations = sorted(by_id.values(), key=lambda item: item["started_at"])
    stages = defaultdict(
        lambda: {
            "model_requests": 0,
            "failed_requests": 0,
            "model_latency_ms": 0,
            "step_latency_ms": 0,
            "request_changes": 0,
            "artifact_revisions": 0,
            "review_items": 0,
            "covered_items": 0,
            "material_findings": 0,
            "accuracy": None,
            "accuracy_basis": "not_measured",
        }
    )
    for item in observations:
        item["stage"] = canonical_stage(item["stage"])
        stage = stages[item["stage"]]
        if item["kind"] == "model_request":
            stage["model_requests"] += 1
            stage["failed_requests"] += item["status"] == "failed"
            stage["model_latency_ms"] += item.get("latency_ms", 0)
            stage["review_items"] += item.get("review_items", 0)
            stage["covered_items"] += item.get("covered_items", 0)
            stage["material_findings"] += item.get("material_findings", 0)
        else:
            stage["step_latency_ms"] += item.get("latency_ms", 0)
    artifact_kinds = await session.scalars(
        select(Artifact.kind).where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == scope.system.working_version_id,
        )
    )
    kinds = defaultdict(int)
    for kind in artifact_kinds:
        kinds[kind] += 1
    for kind, count in kinds.items():
        try:
            required_roles(kind)
            stage = deliverable_stage(kind).value
        except ValueError:
            continue
        stages[stage]["artifact_revisions"] += max(0, count - 1)
    decisions = list(
        await session.execute(
            select(Approval, Artifact.kind)
            .join(Artifact, Artifact.id == Approval.subject_id)
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == scope.system.working_version_id,
            )
        )
    )
    reviews = []
    for decision, kind in decisions:
        try:
            required_roles(kind)
            stage = deliverable_stage(kind).value
        except ValueError:
            continue
        if decision.status == "changes_requested":
            stages[stage]["request_changes"] += 1
        reviews.append(
            {
                "artifact_id": str(decision.subject_id),
                "stage": stage,
                "role": decision.required_role_key,
                "status": decision.status,
                "decided_at": decision.decided_at.isoformat()
                if decision.decided_at
                else None,
            }
        )
    for execution in rows:
        if (
            execution.run_type == "final_test_report"
            and execution.status == "succeeded"
            and execution.result_summary
        ):
            try:
                measured = json.loads(execution.result_summary)
            except ValueError, TypeError:
                continue
            if isinstance(measured, dict):
                stages["test"]["executed_test_evidence"] = measured
    for stage in stages.values():
        stage["review_coverage_rate"] = (
            stage["covered_items"] / stage["review_items"]
            if stage["review_items"]
            else None
        )
    executions = [
        {
            "execution_id": str(row.id),
            "run_type": row.run_type,
            "agent": row.agent_key,
            "step": row.step_key,
            "status": row.status,
            "latency_ms": row.latency_ms,
            "artifact_id": str(row.output_artifact_id)
            if row.output_artifact_id
            else None,
            "model": row.model_name,
            "retry_count": row.retry_count,
            "started_at": row.started_at.isoformat(),
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        }
        for row in rows
        if row.run_type != "workflow_observation"
    ]
    jobs = await session.scalars(
        select(AgentRun)
        .where(
            AgentRun.system_id == system_id,
            AgentRun.system_version_id == scope.system.working_version_id,
        )
        .order_by(AgentRun.created_at)
    )
    runs = [
        {
            "run_id": str(run.id),
            "action": run.action,
            "status": run.status,
            "attempts": run.attempt_count,
            "error_code": run.error_code,
            "stage": canonical_stage(run.current_stage) if run.current_stage else None,
            "started_at": run.started_at.isoformat() if run.started_at else None,
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "latency_ms": int(
                (
                    (run.completed_at or datetime.now(UTC)) - run.started_at
                ).total_seconds()
                * 1000
            )
            if run.started_at
            else None,
        }
        for run in jobs
    ]
    return {
        "system_id": str(system_id),
        "system_version_id": str(scope.system.working_version_id),
        "stages": dict(stages),
        "observations": observations,
        "reviews": reviews,
        "executions": executions,
        "runs": runs,
        "quality_note": (
            "Review coverage measures model-reviewed evidence coverage. "
            "Accuracy needs an independent labeled baseline. "
            "Summed call latency may overlap during parallel work."
        ),
    }
