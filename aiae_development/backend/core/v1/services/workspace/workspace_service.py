"""Settings for the fixed regional workspace.

The service returns the regional workspace visible to the current principal. Responses
expose API models rather than database entities.
"""

from uuid import UUID

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.jobs.build_runs import latest_build_run
from core.v1.services.lifecycle.review_sections import REVIEW_SECTIONS
from core.v1.services.telemetry.observations import canonical_stage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.workspace import (
    BuildAlert,
    LifecycleScreen,
    RoleScreensUpdate,
    WorkflowAlert,
    WorkspaceResponse,
)
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    AuditEvent,
    System,
    Workspace,
)
from utils.v1.enum import AssignmentStatus, RoleKey
from utils.v1.errors import (
    ENGINEERING_PROVIDER_ERRORS,
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from utils.v1.review_gates import REVIEW_GATE_KINDS
from utils.v1.section_access import STAGE_GATES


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
            role_screens=workspace.role_screens or {},
        )

    @staticmethod
    async def update_role_screens(
        session: AsyncSession,
        principal: CurrentPrincipal,
        role: RoleKey,
        payload: RoleScreensUpdate,
        correlation_id: UUID,
    ) -> None:
        """Serialize concurrent settings edits and audit actual changes."""
        if (
            not principal.is_workspace_admin
            or principal.workspace_role != RoleKey.WORKSPACE_ADMIN
        ):
            raise AuthorizationError("Workspace administrator access is required.")
        if payload.workspace_id != principal.workspace_id:
            raise ConflictError("The workspace changed. Reopen workspace settings.")
        workspace = await session.get(
            Workspace,
            principal.workspace_id,
            with_for_update=True,
            populate_existing=True,
        )
        if workspace is None:
            raise NotFoundError("The configured workspace was not found.")
        admin = await session.scalar(
            select(AccessAssignment.id)
            .where(
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.workspace_id == workspace.id,
                AccessAssignment.system_id.is_(None),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
                AccessAssignment.role_key == RoleKey.WORKSPACE_ADMIN,
            )
            .with_for_update()
        )
        if admin is None:
            raise AuthorizationError("Workspace administrator access is required.")
        selections = dict(workspace.role_screens or {})
        current = set(selections.get(role, LifecycleScreen))
        if current != payload.expected:
            raise ConflictError("This role changed. Reload its screens and try again.")
        if current != payload.screens:
            if payload.screens == set(LifecycleScreen):
                selections.pop(role, None)
            else:
                selections[role] = sorted(payload.screens)
            workspace.role_screens = selections or None
            session.add(
                AuditEvent(
                    workspace_id=workspace.id,
                    user_id=principal.user_id,
                    subject_type="workspace",
                    subject_id=workspace.id,
                    event_type="workspace.role_screens_updated",
                    details={
                        "role": role,
                        "before": sorted(current),
                        "after": sorted(payload.screens),
                    },
                    correlation_id=correlation_id,
                )
            )
        await session.commit()

    @staticmethod
    async def build_alerts(
        session: AsyncSession, principal: CurrentPrincipal
    ) -> list[BuildAlert]:
        """List current build failures visible to engineering owners."""
        return list(
            await WorkspaceService.workflow_alerts(session, principal, build_only=True)
        )

    @staticmethod
    async def workflow_alerts(
        session: AsyncSession, principal: CurrentPrincipal, *, build_only: bool = False
    ) -> list[WorkflowAlert]:
        """List outstanding machine failures for the latest current-version work."""
        latest_build = (
            latest_build_run(
                System.id, System.working_version_id, include_unstaged=True
            )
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
        latest = latest_build
        incident = (
            (System.current_stage == "build")
            & (func.coalesce(AgentRun.error_code, "") != "build_decision_required")
            & or_(
                (AgentRun.status == "failed")
                & ~func.coalesce(AgentRun.current_message, "").startswith(
                    "Build needs a decision"
                ),
                AgentRun.status.in_(("completed", "waiting_human")) & failed_checks,
            )
        )
        if not build_only:
            latest_workflow = (
                select(AgentRun.id)
                .where(
                    AgentRun.system_id == System.id,
                    AgentRun.system_version_id == System.working_version_id,
                    AgentRun.action != "chat",
                )
                .order_by(AgentRun.created_at.desc(), AgentRun.id.desc())
                .limit(1)
                .correlate(System)
                .scalar_subquery()
            )
            latest = case(
                (System.current_stage == "build", latest_build), else_=latest_workflow
            )
            incident = or_(
                incident,
                and_(
                    System.current_stage != "build",
                    AgentRun.status == "failed",
                    AgentRun.error_code.in_(ENGINEERING_PROVIDER_ERRORS),
                ),
            )
        query = (
            select(
                System.id,
                func.coalesce(System.display_name, System.system_key),
                AgentRun.id,
                System.current_stage,
                AgentRun.current_stage,
            )
            .select_from(System)
            .join(AgentRun, AgentRun.id == latest)
            .where(
                System.workspace_id == principal.workspace_id,
                System.status == "active",
                incident,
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
        alerts = []
        for system_id, name, run_id, phase, stage in await session.execute(
            query.order_by(AgentRun.updated_at.desc())
        ):
            current_gate = STAGE_GATES.get(phase)
            if current_gate is None:
                continue
            gate = (
                STAGE_GATES.get(stage, current_gate)
                if phase != "build"
                else current_gate
            )
            if gate != current_gate and canonical_stage(stage) != canonical_stage(
                phase
            ):
                continue
            section, path = REVIEW_SECTIONS[REVIEW_GATE_KINDS[gate]]
            if phase == "build":
                path += "?buildTab=activity"
            alerts.append(
                WorkflowAlert(
                    system_id=system_id,
                    project=name,
                    run_id=run_id,
                    section=section,
                    path=path,
                )
            )
        return alerts
