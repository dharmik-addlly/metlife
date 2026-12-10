"""Read operations for the fixed regional workspace.

The service returns the regional workspace visible to the current principal. Responses
expose API models rather than database entities.
"""

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import latest_build_run
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.workspace import BuildAlert, WorkspaceResponse
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    System,
    Workspace,
)
from utils.v1.enum import RoleKey
from utils.v1.errors import NotFoundError


class WorkspaceService:
    """Coordinate workspace business operations."""

    @staticmethod
    async def get_current(
        session: AsyncSession,
        principal: CurrentPrincipal,
    ) -> WorkspaceResponse:
        """Return current."""
        workspace = await session.get(Workspace, principal.workspace_id)
        if workspace is None:
            raise NotFoundError("The configured workspace was not found.")
        return WorkspaceResponse(
            id=workspace.id,
            workspace_key=workspace.workspace_key,
            region_code=workspace.region_code,
            environment=workspace.environment,
            status=workspace.status,
            current_user_role=principal.workspace_role,
        )

    @staticmethod
    async def build_alerts(
        session: AsyncSession, principal: CurrentPrincipal
    ) -> list[BuildAlert]:
        """List current build failures visible to engineering owners."""
        latest = (
            latest_build_run(System.id, System.working_version_id)
            .with_only_columns(AgentRun.id)
            .correlate(System)
            .scalar_subquery()
        )
        failed_checks = (
            select(AgentRunEvent.id)
            .where(
                AgentRunEvent.run_id == AgentRun.id,
                AgentRunEvent.event_type == "build_checks_failed",
            )
            .exists()
        )
        query = (
            select(
                System.id,
                func.coalesce(System.display_name, System.system_key),
                AgentRun.id,
            )
            .select_from(System)
            .join(AgentRun, AgentRun.id == latest)
            .where(
                System.workspace_id == principal.workspace_id,
                System.status == "active",
                System.current_stage == "build",
                or_(
                    (AgentRun.status == "failed")
                    & ~func.coalesce(AgentRun.current_message, "").startswith(
                        "Build needs a decision"
                    ),
                    (AgentRun.status.in_(("completed", "waiting_human")))
                    & failed_checks,
                ),
            )
        )
        if not principal.is_workspace_admin:
            query = query.where(
                select(AccessAssignment.id)
                .where(
                    AccessAssignment.system_id == System.id,
                    AccessAssignment.user_id == principal.user_id,
                    AccessAssignment.role_key == RoleKey.TECHNICAL_OWNER,
                    AccessAssignment.status == "active",
                )
                .exists()
            )
        return [
            BuildAlert(system_id=system_id, project=name, run_id=run_id)
            for system_id, name, run_id in await session.execute(
                query.order_by(AgentRun.updated_at.desc())
            )
        ]
