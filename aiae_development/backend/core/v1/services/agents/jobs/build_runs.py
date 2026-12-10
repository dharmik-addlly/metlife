"""Select the latest build command for a project version.

Decision handling, recovery, and technical alerts share this ordering so that
newer build requests supersede previous work consistently.
"""

from uuid import UUID

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import InstrumentedAttribute

from model.database.v1 import AgentRun


def build_runs(
    system_id: UUID | InstrumentedAttribute[UUID],
    version_id: UUID | InstrumentedAttribute[UUID | None],
) -> Select[tuple[AgentRun]]:
    """Select generation commands belonging to one project version."""
    return select(AgentRun).where(
        AgentRun.system_id == system_id,
        AgentRun.system_version_id == version_id,
        or_(
            AgentRun.action.in_(("start_build", "revise_build")),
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
