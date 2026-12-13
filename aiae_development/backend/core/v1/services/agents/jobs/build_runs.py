"""Select the latest build command for a project version.

Decision handling, recovery, and technical alerts share this ordering so that
newer build requests supersede previous work consistently.
"""

from uuid import UUID

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from model.database.v1 import AgentRun, Approval, AuditEvent
from utils.v1.constant import EVENT_REQUIREMENTS_DECISION_RECORDED
from utils.v1.enum import ApprovalStatus, ContextDecision, ReviewGate

_BUILD_ACTIONS = ("start_build", "revise_build")


def is_build_execution(run: AgentRun) -> bool:
    """Identify a Build generation command from its validated, durable request."""
    return (
        run.action in _BUILD_ACTIONS
        or (run.action == "retry_current_step" and run.current_stage == "build")
        or (
            run.action == "decide_build"
            and run.request_payload.get("decision") == ContextDecision.REQUEST_CHANGES
            and run.request_payload.get("revise_after_request") is True
        )
    )


async def recorded_build_revision(session: AsyncSession, run: AgentRun) -> UUID | None:
    """Find the actor's audited change decision for this command and version."""
    if run.action != "decide_build" or not is_build_execution(run):
        return None
    return await session.scalar(
        select(Approval.id)
        .join(AuditEvent, AuditEvent.subject_id == Approval.id)
        .where(
            Approval.system_id == run.system_id,
            Approval.system_version_id == run.system_version_id,
            Approval.gate_key == ReviewGate.BUILD,
            Approval.subject_type == "build_candidate",
            Approval.subject_id == UUID(run.request_payload["artifact_id"]),
            Approval.status == ApprovalStatus.CHANGES_REQUESTED,
            Approval.approver_id == run.created_by_id,
            AuditEvent.system_id == run.system_id,
            AuditEvent.user_id == run.created_by_id,
            AuditEvent.subject_type == "approval",
            AuditEvent.event_type == EVENT_REQUIREMENTS_DECISION_RECORDED,
            AuditEvent.correlation_id == run.correlation_id,
        )
    )


def build_runs(
    system_id: UUID | InstrumentedAttribute[UUID],
    version_id: UUID | InstrumentedAttribute[UUID | None],
) -> Select[tuple[AgentRun]]:
    """Select generation commands belonging to one project version."""
    return select(AgentRun).where(
        AgentRun.system_id == system_id,
        AgentRun.system_version_id == version_id,
        or_(
            AgentRun.action.in_(_BUILD_ACTIONS),
            and_(
                AgentRun.action == "decide_build",
                AgentRun.request_payload["decision"].as_string()
                == ContextDecision.REQUEST_CHANGES,
                AgentRun.request_payload["revise_after_request"].as_boolean().is_(True),
            ),
            (AgentRun.action == "retry_current_step")
            & (AgentRun.current_stage == "build"),
        ),
    )


def latest_build_run(
    system_id: UUID | InstrumentedAttribute[UUID],
    version_id: UUID | InstrumentedAttribute[UUID | None],
) -> Select[tuple[AgentRun]]:
    """Build a scoped query suitable for locking or correlating against projects."""
    return (
        build_runs(system_id, version_id)
        .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
        .limit(1)
    )
