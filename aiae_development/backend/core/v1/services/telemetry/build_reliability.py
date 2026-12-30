"""Measure worker recovery from recorded build commands for one project version.

Each command contributes once, regardless of how many events the worker writes.
These counts describe worker attempts, which may include internal code repairs.
"""

from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import ColumnElement

from core.v1.services.agents.jobs.build_runs import build_runs
from model.database.v1 import AgentRunEvent


async def build_reliability(
    session: AsyncSession, system_id: UUID, version_id: UUID
) -> dict[str, int | float | None]:
    """Count measured outcomes independently of workflow history pagination."""
    runs = build_runs(system_id, version_id).subquery()
    event = AgentRunEvent.event_type
    failed = "build_checks_failed"
    passed = "waiting_for_build_approval"
    retried = "build_retry_scheduled"
    decision = "build_decision_required"
    resumed = "build_resumed"
    # A waived gate can finish without waiting, but still creates approval IDs.
    completed = "build_completed"
    approved_candidate = (event == completed) & (
        AgentRunEvent.payload["approval_ids"][0].as_string().is_not(None)
    )
    events = (
        select(
            AgentRunEvent.run_id,
            func.bool_or((event == passed) | approved_candidate).label("passed"),
            func.min(AgentRunEvent.created_at)
            .filter((event == passed) | approved_candidate)
            .label("verified_at"),
            func.bool_or(event == failed).label("failed"),
            func.bool_or(event == retried).label("retried"),
            func.bool_or(event.in_((decision, resumed))).label("decision"),
        )
        .join(runs, runs.c.id == AgentRunEvent.run_id)
        .where(event.in_((failed, passed, retried, decision, resumed, completed)))
        .group_by(AgentRunEvent.run_id)
        .subquery()
    )
    outcome = case(
        (runs.c.status == "cancelled", "cancelled"),
        (runs.c.status.in_(("running", "queued")), "in_progress"),
        (
            (runs.c.error_code == decision)
            | func.coalesce(runs.c.current_message, "").startswith(
                "Build needs a decision"
            ),
            "waiting_for_decision",
        ),
        ((runs.c.status == "failed") | events.c.failed, "engineering_intervention"),
        (events.c.passed, "passed"),
        else_="unclassified",
    )

    def count(condition: ColumnElement[bool]) -> ColumnElement[int]:
        """Count commands matching one measured outcome or recovery condition."""
        return func.count().filter(condition)

    measured = outcome.in_(("passed", "engineering_intervention"))
    automatic_retry = events.c.retried & ~events.c.decision
    result = dict(
        (
            await session.execute(
                select(
                    func.count().label("commands"),
                    func.min(runs.c.created_at).label("first_submission"),
                    func.min(events.c.verified_at)
                    .filter(outcome == "passed")
                    .label("first_verified"),
                    *(
                        count(outcome == label).label(label)
                        for label in (
                            "passed",
                            "engineering_intervention",
                            "waiting_for_decision",
                            "in_progress",
                            "cancelled",
                            "unclassified",
                        )
                    ),
                    count(measured).label("measured_commands"),
                    count((outcome == "passed") & (runs.c.attempt_count == 1)).label(
                        "first_worker_attempt_passes"
                    ),
                    count(measured & automatic_retry).label(
                        "measured_automatic_retries"
                    ),
                    count((outcome == "passed") & automatic_retry).label(
                        "automatic_recoveries"
                    ),
                ).select_from(runs.outerjoin(events, events.c.run_id == runs.c.id))
            )
        )
        .mappings()
        .one()
    )
    # Wall time includes queueing, backoff, decisions, and earlier failed commands.
    # A later revision cannot move the first verified candidate's finish line.
    submitted = result.pop("first_submission")
    verified = result.pop("first_verified")
    result["time_to_first_verified_build_ms"] = (
        round((verified - submitted).total_seconds() * 1000)
        if submitted is not None and verified is not None and verified >= submitted
        else None
    )
    for rate, numerator, denominator in (
        (
            "first_worker_attempt_pass_rate",
            "first_worker_attempt_passes",
            "measured_commands",
        ),
        (
            "automatic_recovery_rate",
            "automatic_recoveries",
            "measured_automatic_retries",
        ),
        (
            "engineering_intervention_rate",
            "engineering_intervention",
            "measured_commands",
        ),
    ):
        result[rate] = (
            result[numerator] / result[denominator] if result[denominator] else None
        )
    return result
