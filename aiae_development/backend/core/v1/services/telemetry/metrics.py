"""Read safe measured stage/step timing and review history for visible projects.

Recorded execution observations are combined with durable events and human
decisions. Unmeasured accuracy stays null and review coverage remains a
separately labeled quantity.
"""

import json
from collections import defaultdict
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import BigInteger, Text, case, cast, func, literal, select, union_all
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement, Select
from sqlalchemy.sql.selectable import CTE

from config.v1.metiq_config import gemini_config
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_stage,
    required_roles,
)
from core.v1.services.telemetry.build_reliability import build_reliability
from core.v1.services.telemetry.observations import canonical_stage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AgentRun, AgentRunEvent, Approval, Artifact, Execution

DEFAULT_HISTORY_LIMIT = 100
MAX_HISTORY_LIMIT = 500

_REQUEST_TOTALS = (
    "generation_http_attempts",
    "cache_http_attempts",
    "generation_http_body_bytes",
    "cache_http_body_bytes",
    "generation_unknown_body_sizes",
    "provider_ms",
    "validation_ms",
    "provider_assembly_us",
    "preflight_us",
    "request_bytes",
    "provider_prompt_bytes",
    "build_prepare_ms",
)


def model_activity(spans: list[tuple[int, int]]) -> dict[str, int | None]:
    """Count wall time once at each concurrency level across stage aliases."""
    if not spans:
        return dict(
            model_busy_ms=None, model_parallel_ms=None, model_peak_concurrency=None
        )
    # Half-open intervals keep adjacent calls from counting as concurrent.
    changes = defaultdict(int)
    for left, right in spans:
        if right > left:
            changes[left] += 1
            changes[right] -= 1
    previous = busy = parallel = active = peak = 0
    for timestamp, change in sorted(changes.items()):
        if active:
            busy += timestamp - previous
        if active > 1:
            parallel += timestamp - previous
        active += change
        peak = max(peak, active)
        previous = timestamp
    return dict(
        model_busy_ms=busy, model_parallel_ms=parallel, model_peak_concurrency=peak
    )


async def workflow_metrics(
    system_id: UUID,
    principal: CurrentPrincipal,
    session: AsyncSession,
    *,
    limit: int = DEFAULT_HISTORY_LIMIT,
    offset: int = 0,
) -> dict:
    """Report observations without inferring unmeasured business accuracy."""
    scope = await ConversationScopeService.load_visible(session, principal, system_id)
    version_id = scope.system.working_version_id
    execution_scope = (
        Execution.system_id == system_id,
        Execution.system_version_id == version_id,
    )
    observations = _resolved_observations(system_id, version_id)
    payload = observations.c.payload
    observation_scope = observations.c.priority == 1
    stages = defaultdict(
        lambda: {
            "model_requests": 0,
            "background_requests": 0,
            "foreground_requests": 0,
            "cancelled_requests": 0,
            "prepared_results_reused": 0,
            "model_dispatches_avoided": 0,
            "test_executions_avoided": 0,
            "model_elapsed_ms": None,
            "failed_requests": 0,
            "model_latency_ms": 0,
            **model_activity([]),
            "model_recovery_requests": 0,
            "model_repeated_inputs": 0,
            "model_queue_ms": 0,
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

    def total(name: str) -> ColumnElement[int]:
        """Sum an optional numeric observation field across a full stage."""
        return func.sum(func.coalesce(cast(payload[name].astext, BigInteger), 0))

    raw_stage = payload["stage"].astext
    kind = payload["kind"].astext
    missing_usage = payload["input_tokens"].astext.is_(None) | payload[
        "output_tokens"
    ].astext.is_(None)
    measured = {name: total(name) for name in _REQUEST_TOTALS}
    measured.update(
        logical_requests=func.count(
            func.distinct(payload["logical_request_id"].astext)
        ),
        unlinked_attempts=func.count().filter(
            payload["logical_request_id"].astext.is_(None)
        ),
        unmeasured_dispatches=func.count().filter(
            payload["generation_http_attempts"].astext.is_(None)
            & payload["dispatched"].astext.is_distinct_from("false")
        ),
        missing_usage_attempts=func.count().filter(missing_usage),
        missing_cache_reports=func.count().filter(
            payload["cached_input_tokens"].astext.is_(None)
        ),
        cache_hits=func.count().filter(
            cast(payload["cached_input_tokens"].astext, BigInteger) > 0
        ),
        discarded_speculative_calls=func.count().filter(
            payload["speculation"].astext == "discarded"
        ),
        rejected_outputs=func.count().filter(
            payload["output_validation"].astext == "rejected"
        ),
        above_trial_range=func.count().filter(
            payload["above_trial_range"].astext == "true"
        ),
        measured_requests=func.count(payload["request_bytes"].astext),
    )
    model_totals = await session.execute(
        select(
            raw_stage,
            kind,
            func.count(),
            func.sum(case((payload["status"].astext == "failed", 1), else_=0)),
            total("latency_ms"),
            total("review_items"),
            total("covered_items"),
            total("material_findings"),
            total("queue_ms"),
            func.count().filter(payload["recovery"].astext == "true"),
            func.count().filter(payload["repeated_input"].astext == "true"),
            func.count().filter(
                func.coalesce(
                    payload["background"].astext == "true",
                    payload["node"].astext.startswith("prepare_", autoescape=True),
                    raw_stage == "prepare_context",
                )
            ),
            func.count().filter(payload["error_code"].astext == "request_cancelled"),
            func.jsonb_agg(
                func.jsonb_build_array(
                    payload["started_at"],
                    payload["completed_at"],
                    payload["model"],
                    payload["step"],
                    case(
                        (
                            payload["validation"]["category"].astext == "schema",
                            func.coalesce(
                                cast(payload["latency_ms"].astext, BigInteger), 0
                            ),
                        ),
                    ),
                )
            ).filter(
                (kind == "model_request")
                & payload["status"].astext.in_(("completed", "failed"))
            ),
            *measured.values(),
        )
        .where(observation_scope)
        .group_by(raw_stage, kind)
    )
    intervals = defaultdict(list)
    validation = defaultdict(
        lambda: dict(requests=0, schema_failures=0, schema_failure_latency_ms=0)
    )
    for (
        raw,
        kind,
        count,
        failed,
        latency,
        items,
        covered,
        findings,
        queued,
        recoveries,
        repeats,
        background,
        cancelled,
        spans,
        *measurements,
    ) in model_totals:
        stage = stages[canonical_stage(raw)]
        if kind == "model_request":
            for metric, amount in zip(measured, measurements, strict=True):
                stage[metric] = stage.get(metric, 0) + int(amount)
            stage["model_requests"] += count
            stage["background_requests"] += background
            stage["foreground_requests"] += count - background
            stage["cancelled_requests"] += cancelled
            stage["model_queue_ms"] += int(queued)
            stage["model_recovery_requests"] += recoveries
            stage["model_repeated_inputs"] += repeats
            for left, right, model, step, failure_ms in spans or ():
                counts = validation[canonical_stage(raw), model, step]
                counts["requests"] += 1
                if failure_ms is not None:
                    counts["schema_failures"] += 1
                    counts["schema_failure_latency_ms"] += failure_ms
                if left and right:
                    intervals[canonical_stage(raw)].append(
                        (
                            round(datetime.fromisoformat(left).timestamp() * 1000),
                            round(datetime.fromisoformat(right).timestamp() * 1000),
                        )
                    )
            stage["failed_requests"] += failed
            stage["model_latency_ms"] += int(latency)
            stage["review_items"] += int(items)
            stage["covered_items"] += int(covered)
            stage["material_findings"] += int(findings)
        elif kind == "model_dispatch_reused":
            stage["model_dispatches_avoided"] += count
        elif kind == "test_execution_reused":
            stage["test_executions_avoided"] += count
        elif kind == "reuse":
            stage["prepared_results_reused"] += count
        else:
            stage["step_latency_ms"] += int(latency)

    for name, spans in intervals.items():
        stages[name].update(model_activity(spans))
        stages[name]["model_elapsed_ms"] = max(end for _, end in spans) - min(
            start for start, _ in spans
        )

    artifact_counts = await session.execute(
        select(Artifact.kind, func.count())
        .where(
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
        )
        .group_by(Artifact.kind)
    )
    kinds = {}
    for kind, count in artifact_counts:
        try:
            required_roles(kind)
            kinds[kind] = deliverable_stage(kind).value
        except ValueError:
            continue
        stages[kinds[kind]]["artifact_revisions"] += max(0, count - 1)

    decision_query = (
        select(Approval, Artifact.kind)
        .join(Artifact, Artifact.id == Approval.subject_id)
        .where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
        )
    )
    for kind in await session.scalars(
        decision_query.with_only_columns(Artifact.kind).distinct()
    ):
        if kind in kinds:
            continue
        try:
            required_roles(kind)
            kinds[kind] = deliverable_stage(kind).value
        except ValueError:
            continue
    decision_query = decision_query.where(Artifact.kind.in_(kinds))
    decision_counts = await session.execute(
        decision_query.with_only_columns(Artifact.kind, func.count())
        .where(Approval.status == "changes_requested")
        .group_by(Artifact.kind)
    )
    for kind, count in decision_counts:
        stages[kinds[kind]]["request_changes"] += count

    final_reports = await session.stream_scalars(
        select(Execution.result_summary)
        .where(
            *execution_scope,
            Execution.run_type == "final_test_report",
            Execution.status == "succeeded",
            Execution.result_summary.is_not(None),
        )
        .order_by(Execution.started_at.desc(), Execution.id.desc())
    )
    try:
        async for report in final_reports:
            try:
                measured = json.loads(report)
            except ValueError, TypeError:
                continue
            if isinstance(measured, dict):
                stages["test"]["executed_test_evidence"] = measured
                break
    finally:
        await final_reports.close()

    def page[RowT: tuple[object, ...]](statement: Select[RowT]) -> Select[RowT]:
        """Read one extra history row to determine whether another page exists."""
        return statement.offset(offset).limit(limit + 1)

    items = list(
        await session.scalars(
            page(
                select(payload)
                .where(observation_scope)
                .order_by(payload["started_at"].astext, payload["id"].astext)
            )
        )
    )
    for item in items:
        if item["kind"] == "model_request":
            item.setdefault(
                "background",
                item.get("node", item["stage"]).startswith("prepare_"),
            )
        item["stage"] = canonical_stage(item["stage"])
    decisions = (
        await session.execute(
            page(decision_query.order_by(Approval.requested_at, Approval.id))
        )
    ).all()
    reviews = [
        {
            "artifact_id": str(decision.subject_id),
            "stage": kinds[kind],
            "role": decision.required_role_key,
            "status": decision.status,
            "decided_at": decision.decided_at.isoformat()
            if decision.decided_at
            else None,
        }
        for decision, kind in decisions
    ]
    rows = list(
        await session.scalars(
            page(
                select(Execution)
                .where(*execution_scope, Execution.run_type != "workflow_observation")
                .order_by(Execution.started_at, Execution.id)
            )
        )
    )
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
    ]
    conversation = dict(
        partition_by=AgentRun.conversation_id,
        order_by=(AgentRun.created_at, AgentRun.id),
    )
    jobs = await session.execute(
        page(
            select(
                AgentRun,
                func.lag(AgentRun.status).over(**conversation),
                func.lag(AgentRun.completed_at).over(**conversation),
            )
            .where(
                AgentRun.system_id == system_id,
                AgentRun.system_version_id == version_id,
            )
            .order_by(AgentRun.created_at, AgentRun.id)
        )
    )
    runs = [
        {
            "run_id": str(run.id),
            "action": run.action,
            "status": run.status,
            "attempts": run.attempt_count,
            "human_wait_ms": round((run.created_at - prior_end).total_seconds() * 1000)
            if run.conversation_id
            and prior_status == "waiting_human"
            and prior_end
            and prior_end <= run.created_at
            else None,
            "claim_wait_ms": max(
                0, round((run.started_at - run.created_at).total_seconds() * 1000)
            )
            if run.started_at
            else None,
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
        for run, prior_status, prior_end in jobs
    ]
    return {
        "system_id": str(system_id),
        "system_version_id": str(scope.system.working_version_id),
        "stages": dict(stages),
        "validation_by_model": [
            dict(
                stage=stage,
                model=model,
                step=step,
                **counts,
                schema_failure_rate=counts["schema_failures"] / counts["requests"],
            )
            for (stage, model, step), counts in sorted(
                validation.items(),
                key=lambda item: -item[1]["schema_failure_latency_ms"],
            )
        ],
        "build_reliability": await build_reliability(session, system_id, version_id),
        "observations": items[:limit],
        "reviews": reviews[:limit],
        "executions": executions[:limit],
        "runs": runs[:limit],
        "pagination": {
            "limit": limit,
            "offset": offset,
            "next_offset": offset + limit
            if any(
                len(history) > limit for history in (items, reviews, executions, runs)
            )
            else None,
        },
        "quality_note": (
            "Review coverage measures model-reviewed evidence coverage. "
            "Accuracy needs an independent labeled baseline. "
            "Summed call latency may overlap during parallel work. "
            "Model elapsed time spans the first start to the last finish, "
            "including gaps. Human wait is the interval from a waiting run's "
            "completion to the next submission in the same conversation."
        ),
    }


def _token_cost(model: str, usage: dict) -> float | None:
    """Estimate token charges only with complete counts and configured rates."""
    rates = gemini_config.AIAE_TOKEN_RATES_USD_PER_MILLION.get(model)
    if rates is None or any(
        usage[f"{name}_reports"] != usage["requests"]
        for name in ("input_tokens", "cached_input_tokens", "output_tokens")
    ):
        return None
    cached = usage["cached_input_tokens"]
    if not 0 <= cached <= usage["input_tokens"]:
        return None
    return (
        (usage["input_tokens"] - cached) * rates.input
        + cached * rates.cached_input
        + usage["output_tokens"] * rates.output
    ) / 1_000_000


async def project_token_usage(
    system_id: UUID, principal: CurrentPrincipal, session: AsyncSession
) -> dict:
    """Sum measured model requests once across all versions of one visible project."""
    await ConversationScopeService.load_visible(session, principal, system_id)
    observations = _resolved_observations(system_id)
    payload = observations.c.payload
    raw_stage = payload["stage"].astext
    stage = case((raw_stage == "prepare_context", "context"), else_=raw_stage)
    phase = case(
        (stage.in_(("context", "requirements")), "Requirements"),
        (stage.in_(("data_design", "solution_design")), "Design"),
        (
            stage.in_(("test_cases", "interactive_prototype", "synthetic_data")),
            "Validation",
        ),
        (stage.in_(("planning", "build")), "Build"),
        (stage == "test", "Handover"),
        (stage == "context_chat", "Conversation"),
        else_="Other activity",
    )
    activity = case(
        (payload["recovery"].astext == "true", "repair"),
        (
            payload["step"].astext.in_(
                (
                    "ReviewCoveragePatch",
                    "ProjectRepair",
                    "DataModelRevision",
                    "DataFlowRevision",
                    "StoryTitle",
                    "BuildDiagnosis",
                    "DiagnosedRepair",
                )
            ),
            "repair",
        ),
        (
            payload["step"].astext.in_(
                (
                    "ArtifactQualityReview",
                    "IndexedReview",
                    "StoryCounterexamples",
                    "PermissionReview",
                    "BuildReview",
                    "VerificationControlReview",
                    "CorrectiveReview",
                    "ArchitectureReview",
                )
            ),
            "review",
        ),
        else_="generation",
    )
    model = func.coalesce(payload["model"].astext, "unknown")
    measures = []
    for field in (
        "input_tokens",
        "cached_input_tokens",
        "output_tokens",
        "reasoning_tokens",
        "provider_total_tokens",
        "latency_ms",
    ):
        value = cast(payload[field].astext, BigInteger)
        measures.extend(
            (
                cast(func.sum(value), BigInteger).label(field),
                func.count(value).label(f"{field}_reports"),
            )
        )
    incoming = cast(payload["input_tokens"].astext, BigInteger)
    cached = cast(payload["cached_input_tokens"].astext, BigInteger)
    known = case((cached.between(0, incoming), incoming - cached))
    measures.extend(
        (
            cast(func.sum(known), BigInteger).label("uncached_input_tokens"),
            func.count(known).label("uncached_input_tokens_reports"),
        )
    )
    query = (
        select(
            phase.label("phase"),
            stage.label("stage"),
            activity.label("activity"),
            model.label("model"),
            func.count().label("requests"),
            *measures,
        )
        .where(
            observations.c.priority == 1,
            payload["kind"].astext == "model_request",
            payload["status"].astext.in_(("completed", "failed")),
        )
        .group_by(func.rollup(phase, stage, activity, model))
        .order_by(phase, stage)
    )
    phases = {}
    breakdown = []
    totals = {}
    for row in (await session.execute(query)).mappings():
        usage = dict(row)
        phase_name, stage_name = usage.pop("phase"), usage.pop("stage")
        purpose, deployed = usage.pop("activity"), usage.pop("model")
        if purpose is not None:
            if deployed is not None:
                breakdown.append(
                    {
                        "stage": stage_name,
                        "activity": purpose,
                        "model": deployed,
                        "estimated_token_cost_usd": _token_cost(deployed, usage),
                        **usage,
                    }
                )
            continue
        if phase_name is None:
            totals = usage
            continue
        group = phases.setdefault(phase_name, {"steps": {}})
        if stage_name is None:
            group.update(usage)
        else:
            group["steps"][stage_name] = usage
    return {
        "totals": totals,
        "stages": phases,
        "by_activity": breakdown,
        "measurement_note": (
            "Summed model latency may overlap. Repair includes retries. "
            "Estimated token costs exclude storage and infrastructure. "
            "Missing rates or incomplete token counts yield null."
        ),
    }


def _resolved_observations(system_id: UUID, version_id: UUID | None = None) -> CTE:
    """Prefer persisted completed evidence, then the first terminal durable event."""
    journal = select(
        cast(Execution.result_summary, JSONB).label("payload"),
        Execution.started_at.label("recorded_at"),
        cast(Execution.id, Text).label("record_id"),
        literal(True).label("persisted"),
    ).where(
        Execution.system_id == system_id,
        Execution.run_type == "workflow_observation",
        Execution.result_summary.is_not(None),
    )
    events = (
        select(
            cast(AgentRunEvent.payload["observation"], JSONB),
            AgentRunEvent.created_at,
            cast(AgentRunEvent.id, Text),
            literal(False),
        )
        .join(AgentRun, AgentRun.id == AgentRunEvent.run_id)
        .where(
            AgentRun.system_id == system_id,
            AgentRunEvent.event_type == "workflow_observation",
            AgentRunEvent.payload["observation"]["id"].as_string().is_not(None),
        )
    )
    if version_id is not None:
        journal = journal.where(Execution.system_version_id == version_id)
        events = events.where(AgentRun.system_version_id == version_id)
    inputs = union_all(journal, events).subquery()
    payload = inputs.c.payload
    terminal = payload["status"].astext != "running"
    priority = case(
        (terminal & inputs.c.persisted, 0),
        (terminal, 1),
        (inputs.c.persisted, 3),
        else_=2,
    )
    return select(
        payload,
        func.row_number()
        .over(
            partition_by=payload["id"].astext,
            order_by=(
                priority,
                case((terminal, inputs.c.recorded_at)).asc(),
                inputs.c.recorded_at.desc(),
                inputs.c.record_id,
            ),
        )
        .label("priority"),
    ).cte("resolved_workflow_observations")
