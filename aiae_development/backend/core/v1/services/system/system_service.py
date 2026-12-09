"""Transactional system creation and least-privilege system reads.

The service creates systems, assigns initial owners, starts Context work and returns
role-filtered system views. Updates validate ownership, lifecycle transitions and
workspace membership before committing audit events.
"""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.engine import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Subquery

from core.v1.services.system.version_lock_service import SystemVersionLockService
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import (
    SystemCreateRequest,
    SystemDetailResponse,
    SystemMemberResponse,
    SystemOwnerInput,
    SystemSummaryResponse,
    SystemUpdateRequest,
)
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AuditEvent,
    System,
    SystemVersion,
    User,
)
from utils.v1.constant import (
    EVENT_SYSTEM_CREATED,
    EVENT_SYSTEM_MEMBER_ADDED,
    EVENT_SYSTEM_UPDATED,
    EVENT_SYSTEM_VERSION_CREATED,
)
from utils.v1.enum import (
    AssignmentStatus,
    LifecycleStage,
    ReviewGate,
    RoleKey,
    SystemStatus,
    SystemVersionStatus,
    UserStatus,
)
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.review_gates import NAMED_REVIEW_GATE_ROLES

_SYSTEM_ROLES = {
    RoleKey.BUSINESS_OWNER,
    RoleKey.DATA_OWNER,
    RoleKey.TECHNICAL_OWNER,
    RoleKey.QA_LEAD,
    RoleKey.REVIEWER,
    RoleKey.OPERATIONS_OWNER,
}
_REVIEW_ROLES = (
    RoleKey.DATA_OWNER,
    RoleKey.TECHNICAL_OWNER,
    RoleKey.QA_LEAD,
    RoleKey.REVIEWER,
)
_STATUS_TRANSITIONS = {
    SystemStatus.ACTIVE: {
        SystemStatus.ACTIVE,
        SystemStatus.PAUSED,
        SystemStatus.ARCHIVED,
    },
    SystemStatus.PAUSED: {
        SystemStatus.PAUSED,
        SystemStatus.ACTIVE,
        SystemStatus.ARCHIVED,
    },
    SystemStatus.ARCHIVED: {SystemStatus.ARCHIVED},
}
_STAGE_ORDER = list(LifecycleStage)


class SystemService:
    """Coordinate system business operations."""

    @staticmethod
    async def start_context(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        correlation_id: UUID,
    ) -> None:
        """Advance Intake to Context as part of the start-context transaction."""
        system = await session.scalar(
            select(System)
            .where(
                System.id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
            )
            .with_for_update()
        )
        if system is None:
            raise NotFoundError("System not found.")
        current_stage = LifecycleStage(system.current_stage)
        if current_stage is LifecycleStage.CONTEXT:
            return
        if current_stage is not LifecycleStage.INTAKE:
            raise BadRequestError("Context can start only from Intake.")
        await SystemService._require_system_manager(session, principal, system_id)
        system.current_stage = LifecycleStage.CONTEXT
        SystemService._add_audit(
            session,
            principal,
            system_id,
            "system",
            system_id,
            EVENT_SYSTEM_UPDATED,
            correlation_id,
        )

    @staticmethod
    async def create(
        session: AsyncSession,
        principal: CurrentPrincipal,
        request: SystemCreateRequest,
        correlation_id: UUID,
    ) -> SystemDetailResponse:
        """Create and persist system."""
        if not principal.is_workspace_admin:
            raise AuthorizationError("Workspace administrator access is required.")
        SystemService._validate_owner_roles(request)
        owner_inputs = SystemService._owner_inputs(request)
        reviewers = request.review_gate_approvers or {}
        if request.review_gate_approvers is not None:
            required = {
                gate for gate in ReviewGate if request.review_gates.get(gate, True)
            }
            if reviewers.keys() != required:
                raise BadRequestError("Choose one reviewer for each required stage.")

        memberships = {(owner.user_id, owner.role_key) for owner in owner_inputs}
        memberships.add((principal.user_id, RoleKey.TECHNICAL_OWNER))
        for gate, user_ids in reviewers.items():
            for user_id in user_ids:
                if any(
                    (user_id, role) in memberships
                    for role in NAMED_REVIEW_GATE_ROLES[gate]
                ):
                    continue
                owner_inputs.append(
                    SystemOwnerInput(user_id=user_id, role_key=RoleKey.REVIEWER)
                )
                memberships.add((user_id, RoleKey.REVIEWER))
        try:
            users = await SystemService._load_active_workspace_users(
                session,
                principal.workspace_id,
                {principal.user_id, *(owner.user_id for owner in owner_inputs)},
            )
            expected_user_ids = {
                principal.user_id,
                *(owner.user_id for owner in owner_inputs),
            }
            if set(users) != expected_user_ids:
                raise BadRequestError(
                    "Every system owner must be an active workspace member."
                )

            system = System(
                workspace_id=principal.workspace_id,
                created_by_id=principal.user_id,
                system_key=request.system_key,
                display_name=request.display_name,
                description=request.description,
                market_code=request.market_code.upper(),
                status=SystemStatus.ACTIVE,
                current_stage=LifecycleStage.INTAKE,
                lifecycle_template_key=request.lifecycle_template_key,
                review_gate_overrides=request.review_gates,
                review_gate_approvers={
                    gate: [str(user_id) for user_id in user_ids]
                    for gate, user_ids in reviewers.items()
                },
            )
            session.add(system)
            await session.flush()

            version = await SystemService._create_initial_version(
                session,
                system,
                principal.user_id,
            )
            system.working_version_id = version.id

            creator_key = (principal.user_id, RoleKey.TECHNICAL_OWNER)
            supplied_keys = {(owner.user_id, owner.role_key) for owner in owner_inputs}
            if creator_key not in supplied_keys:
                owner_inputs.append(
                    SystemOwnerInput(
                        user_id=principal.user_id,
                        role_key=RoleKey.TECHNICAL_OWNER,
                        is_primary=True,
                    )
                )

            assignments = [
                AccessAssignment(
                    user_id=owner.user_id,
                    workspace_id=None,
                    system_id=system.id,
                    role_key=owner.role_key,
                    is_primary=owner.is_primary,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=principal.user_id,
                )
                for owner in owner_inputs
            ]
            session.add_all(assignments)
            await session.flush()

            SystemService._add_audit(
                session,
                principal,
                system.id,
                "system",
                system.id,
                EVENT_SYSTEM_CREATED,
                correlation_id,
            )
            SystemService._add_audit(
                session,
                principal,
                system.id,
                "system_version",
                version.id,
                EVENT_SYSTEM_VERSION_CREATED,
                correlation_id,
            )
            for assignment in assignments:
                SystemService._add_audit(
                    session,
                    principal,
                    system.id,
                    "access_assignment",
                    assignment.id,
                    EVENT_SYSTEM_MEMBER_ADDED,
                    correlation_id,
                )
            response = SystemService._detail_response(
                system,
                version.version_no,
                assignments,
                users,
                principal.user_id,
            )
            await session.commit()
            return response
        except IntegrityError as error:
            await session.rollback()
            constraint = getattr(error.orig.__cause__, "constraint_name", None)
            if constraint in {
                "uq_systems_workspace_live_key",
                "uq_systems_workspace_key",
            }:
                raise ConflictError(
                    "A project with this name already exists in the workspace."
                ) from error
            raise ConflictError(
                "The project setup conflicts with existing records."
            ) from error
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def list_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        *,
        limit: int,
        offset: int,
    ) -> Page[SystemSummaryResponse]:
        """Return the visible visible collection."""
        roles = SystemService._roles_subquery(principal.user_id)
        data_statement = (
            select(System, SystemVersion.version_no, roles.c.roles)
            .join(SystemVersion, SystemVersion.id == System.working_version_id)
            .outerjoin(roles, roles.c.system_id == System.id)
            .where(
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
            )
            .order_by(System.system_key)
            .limit(limit)
            .offset(offset)
        )
        count_statement = select(func.count(System.id)).where(
            System.workspace_id == principal.workspace_id,
            System.status != SystemStatus.DELETED,
        )
        if not principal.is_workspace_admin:
            data_statement = data_statement.where(roles.c.system_id.is_not(None))
            count_statement = count_statement.join(
                roles,
                roles.c.system_id == System.id,
            )

        total = int(await session.scalar(count_statement) or 0)
        rows = (await session.execute(data_statement)).all()
        return Page(
            items=[
                SystemService._summary_response(system, version_no, role_values)
                for system, version_no, role_values in rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def delete(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        correlation_id: UUID,
    ) -> None:
        """Release the project name and hide the project while keeping audit records."""
        row = await SystemService._visible_system_row(session, principal, system_id)
        if row is None:
            raise NotFoundError("Project not found.")
        system = row[0]
        await SystemService._require_system_manager(session, principal, system_id)
        version_id = system.working_version_id
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        await session.refresh(system, with_for_update=True)
        if system.status == SystemStatus.DELETED:
            return
        if system.working_version_id != version_id:
            raise ConflictError(
                "The project version changed. Reopen Settings and try again."
            )
        await SystemService._require_system_manager(session, principal, system_id)
        running = await session.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.system_id == system_id,
                AgentRun.status.in_(("queued", "running")),
            )
            .limit(1)
        )
        if running is not None:
            raise ConflictError(
                "Wait for the active project work to finish before deleting it."
            )
        system.status = SystemStatus.DELETED
        SystemService._add_audit(
            session,
            principal,
            system_id,
            "system",
            system_id,
            "system.deleted",
            correlation_id,
        )
        await session.commit()

    @staticmethod
    async def get_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> SystemDetailResponse:
        """Return visible."""
        row = await SystemService._visible_system_row(
            session,
            principal,
            system_id,
        )
        if row is None:
            raise NotFoundError("System not found.")
        system, version_no, role_values = row
        assignments, users = await SystemService._load_system_members(
            session,
            system.id,
        )
        return SystemService._detail_response(
            system,
            version_no,
            assignments,
            users,
            principal.user_id,
            role_values,
        )

    @staticmethod
    async def update(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        request: SystemUpdateRequest,
        correlation_id: UUID,
    ) -> SystemDetailResponse:
        """Update system and record the change."""
        try:
            row = await SystemService._visible_system_row(
                session,
                principal,
                system_id,
            )
            if row is None:
                raise NotFoundError("System not found.")
            system, version_no, role_values = row
            await session.refresh(system, with_for_update=True)
            if system.status == SystemStatus.DELETED:
                raise NotFoundError("System not found.")
            await SystemService._require_system_manager(
                session,
                principal,
                system.id,
            )
            SystemService._validate_transitions(system, request)
            if request.status is not None:
                system.status = request.status
            if request.current_stage is not None:
                system.current_stage = request.current_stage
            if request.review_gates is not None:
                system.review_gate_overrides = {
                    **(system.review_gate_overrides or {}),
                    **request.review_gates,
                }
            if "display_name" in request.model_fields_set:
                system.display_name = request.display_name
            if "description" in request.model_fields_set:
                system.description = request.description
            if (
                request.require_human_reviews is not None
                and system.require_human_reviews != request.require_human_reviews
            ):
                system.require_human_reviews = request.require_human_reviews
                SystemService._add_audit(
                    session,
                    principal,
                    system.id,
                    "system",
                    system.id,
                    "system.reviews_required"
                    if request.require_human_reviews
                    else "system.reviews_optional",
                    correlation_id,
                )
            if request.review_gate_approvers is not None:
                await SystemService._save_reviewers(
                    session, system, request.review_gate_approvers
                )
            if (
                request.review_gates is not None
                or request.require_human_reviews is not None
            ):
                system.review_gate_approvers = {
                    gate: user_id
                    for gate, user_id in (system.review_gate_approvers or {}).items()
                    if system.requires_human_review(gate)
                }
            SystemService._add_audit(
                session,
                principal,
                system.id,
                "system",
                system.id,
                EVENT_SYSTEM_UPDATED,
                correlation_id,
            )
            assignments, users = await SystemService._load_system_members(
                session,
                system.id,
            )
            response = SystemService._detail_response(
                system,
                version_no,
                assignments,
                users,
                principal.user_id,
                role_values,
            )
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _save_reviewers(
        session: AsyncSession,
        system: System,
        changes: dict[ReviewGate, list[UUID] | None],
    ) -> None:
        """Save only active project reviewers with an eligible stage role."""
        selected = {
            user_id for user_ids in changes.values() for user_id in user_ids or ()
        }
        users = (
            await SystemService._load_active_workspace_users(
                session, system.workspace_id, selected
            )
            if selected
            else {}
        )
        assignments, _ = await SystemService._load_system_members(session, system.id)
        roles = {(item.user_id, item.role_key) for item in assignments}
        reviewers = dict(system.review_gate_approvers or {})
        for gate, user_ids in changes.items():
            if not system.requires_human_review(gate):
                if user_ids is not None:
                    raise BadRequestError(
                        "Only required stages can have named reviewers."
                    )
                reviewers.pop(gate, None)
                continue
            if not user_ids or any(
                user_id not in users
                or not any(
                    (user_id, role) in roles for role in NAMED_REVIEW_GATE_ROLES[gate]
                )
                for user_id in user_ids
            ):
                raise BadRequestError(
                    "Choose active project members eligible to review "
                    f"{gate.value.replace('_', ' ')}."
                )
            reviewers[gate] = [str(user_id) for user_id in user_ids]
        system.review_gate_approvers = reviewers

    @staticmethod
    async def _create_initial_version(
        session: AsyncSession,
        system: System,
        creator_id: UUID,
    ) -> SystemVersion:
        """Create initial version and return the resulting value."""
        version = SystemVersion(
            system_id=system.id,
            version_no=1,
            based_on_id=None,
            status=SystemVersionStatus.DRAFT,
            created_by_id=creator_id,
        )
        session.add(version)
        await session.flush()
        return version

    @staticmethod
    def _roles_subquery(user_id: UUID) -> Subquery:
        """Build the role query for subquery."""
        return (
            select(
                AccessAssignment.system_id,
                func.array_agg(AccessAssignment.role_key).label("roles"),
            )
            .where(
                AccessAssignment.user_id == user_id,
                AccessAssignment.system_id.is_not(None),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
            .group_by(AccessAssignment.system_id)
            .subquery()
        )

    @staticmethod
    async def _visible_system_row(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> Row[tuple[System, int, list[str] | None]] | None:
        """Load and return the visible system row."""
        roles = SystemService._roles_subquery(principal.user_id)
        statement = (
            select(System, SystemVersion.version_no, roles.c.roles)
            .join(SystemVersion, SystemVersion.id == System.working_version_id)
            .outerjoin(roles, roles.c.system_id == System.id)
            .where(
                System.id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
            )
        )
        if not principal.is_workspace_admin:
            statement = statement.where(roles.c.system_id.is_not(None))
        return (await session.execute(statement)).one_or_none()

    @staticmethod
    async def _load_active_workspace_users(
        session: AsyncSession,
        workspace_id: UUID,
        user_ids: set[UUID],
    ) -> dict[UUID, User]:
        """Load active workspace users from its authoritative source."""
        users = (
            await session.scalars(
                select(User)
                .join(
                    AccessAssignment,
                    AccessAssignment.user_id == User.id,
                )
                .where(
                    User.id.in_(user_ids),
                    User.status == UserStatus.ACTIVE,
                    AccessAssignment.workspace_id == workspace_id,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
                .distinct()
            )
        ).all()
        return {user.id: user for user in users}

    @staticmethod
    async def _load_system_members(
        session: AsyncSession,
        system_id: UUID,
    ) -> tuple[list[AccessAssignment], dict[UUID, User]]:
        """Load system members from its authoritative source."""
        rows = (
            await session.execute(
                select(AccessAssignment, User)
                .join(User, User.id == AccessAssignment.user_id)
                .where(
                    AccessAssignment.system_id == system_id,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
                .order_by(User.email, AccessAssignment.role_key)
            )
        ).all()
        return [row[0] for row in rows], {row[1].id: row[1] for row in rows}

    @staticmethod
    async def _require_system_manager(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> None:
        """Require system manager before allowing the operation to continue."""
        if principal.is_workspace_admin:
            return
        assignment_id = await session.scalar(
            select(AccessAssignment.id).where(
                AccessAssignment.system_id == system_id,
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.role_key.in_(
                    [RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER]
                ),
                AccessAssignment.is_primary.is_(True),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if assignment_id is None:
            raise AuthorizationError(
                "A primary business or technical owner is required."
            )

    @staticmethod
    def _owner_inputs(request: SystemCreateRequest) -> list[SystemOwnerInput]:
        """Expand the single-approver shortcut into the existing review roles."""
        owners = list(request.owners)
        if request.single_approver_id is None:
            return owners
        if any(
            owner.role_key in _REVIEW_ROLES
            and owner.user_id != request.single_approver_id
            for owner in owners
        ):
            raise BadRequestError(
                "Choose either one approver for all or individual role assignments."
            )
        return [owner for owner in owners if owner.role_key not in _REVIEW_ROLES] + [
            SystemOwnerInput(
                user_id=request.single_approver_id,
                role_key=role,
                is_primary=True,
            )
            for role in _REVIEW_ROLES
        ]

    @staticmethod
    def _validate_owner_roles(request: SystemCreateRequest) -> None:
        """Validate owner roles and raise a clear error when it is invalid."""
        invalid = [
            owner.role_key
            for owner in request.owners
            if owner.role_key not in _SYSTEM_ROLES
        ]
        if invalid:
            raise BadRequestError("Workspace roles cannot be assigned to a system.")

    @staticmethod
    def _validate_transitions(
        system: System,
        request: SystemUpdateRequest,
    ) -> None:
        """Validate transitions and raise a clear error when it is invalid."""
        current_status = SystemStatus(system.status)
        if (
            request.status is not None
            and request.status not in _STATUS_TRANSITIONS[current_status]
        ):
            raise BadRequestError(
                "The requested system status transition is not allowed."
            )
        if request.current_stage is None:
            return
        current_stage = LifecycleStage(system.current_stage)
        current_index = _STAGE_ORDER.index(current_stage)
        requested_index = _STAGE_ORDER.index(request.current_stage)
        if requested_index not in {current_index, current_index + 1}:
            raise BadRequestError(
                "The system can remain at its current stage or move to the next stage."
            )

    @staticmethod
    def _summary_response(
        system: System,
        version_no: int,
        role_values: list[str] | None,
    ) -> SystemSummaryResponse:
        """Build the summary response for response."""
        return SystemSummaryResponse(
            id=system.id,
            system_key=system.system_key,
            display_name=system.display_name,
            description=system.description,
            market_code=system.market_code,
            status=system.status,
            current_stage=system.current_stage,
            lifecycle_template_key=system.lifecycle_template_key,
            require_human_reviews=system.require_human_reviews,
            review_gates={
                gate: system.requires_human_review(gate) for gate in ReviewGate
            },
            working_version_id=system.working_version_id,
            working_version_no=version_no,
            current_user_roles=sorted(
                (RoleKey(role) for role in role_values or []),
                key=str,
            ),
        )

    @staticmethod
    def _detail_response(
        system: System,
        version_no: int,
        assignments: list[AccessAssignment],
        users: dict[UUID, User],
        current_user_id: UUID,
        role_values: list[str] | None = None,
    ) -> SystemDetailResponse:
        """Build the detailed response for response."""
        roles = role_values
        if roles is None:
            roles = [
                assignment.role_key
                for assignment in assignments
                if assignment.user_id == current_user_id
            ]
        summary = SystemService._summary_response(system, version_no, roles)
        return SystemDetailResponse(
            **summary.model_dump(),
            review_gate_approvers={
                gate: reviewers
                for gate in ReviewGate
                if (reviewers := system.assigned_review_users(gate))
            },
            review_gate_roles=NAMED_REVIEW_GATE_ROLES,
            owners=[
                SystemMemberResponse(
                    assignment_id=assignment.id,
                    user_id=assignment.user_id,
                    email=users[assignment.user_id].email,
                    role_key=assignment.role_key,
                    is_primary=assignment.is_primary,
                    status=assignment.status,
                    assigned_at=assignment.assigned_at,
                )
                for assignment in assignments
            ],
        )

    @staticmethod
    def _add_audit(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        subject_type: str,
        subject_id: UUID,
        event_type: str,
        correlation_id: UUID,
    ) -> None:
        """Record audit in the authoritative store."""
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type=event_type,
                subject_type=subject_type,
                subject_id=subject_id,
                correlation_id=correlation_id,
            )
        )
