"""Workspace membership administration and authorization.

The service lists, grants, updates and revokes workspace or system membership. It
validates administrator authority, protects the final active administrator and records
every access change for audit.
"""

from uuid import UUID, uuid4

from sqlalchemy import exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import SystemMemberCreateRequest, SystemMemberResponse
from model.api.v1.workspace import (
    WorkspaceMemberCreateRequest,
    WorkspaceMemberResponse,
    WorkspaceMemberUpdateRequest,
)
from model.database.v1 import AccessAssignment, AuditEvent, System, User
from utils.v1.constant import (
    EVENT_SYSTEM_MEMBER_ADDED,
    EVENT_SYSTEM_MEMBER_REACTIVATED,
    EVENT_WORKSPACE_MEMBER_ADDED,
    EVENT_WORKSPACE_MEMBER_REACTIVATED,
    EVENT_WORKSPACE_MEMBER_REVOKED,
    EVENT_WORKSPACE_MEMBER_UPDATED,
)
from utils.v1.enum import AssignmentStatus, RoleKey, SystemStatus, UserStatus
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.permissions import can_manage_workspace_members
from utils.v1.project_access import project_open_condition


class AccessService:
    """Coordinate access business operations."""

    @staticmethod
    async def list_workspace_members(
        session: AsyncSession,
        principal: CurrentPrincipal,
        *,
        limit: int,
        offset: int,
    ) -> Page[WorkspaceMemberResponse]:
        """Return the visible workspace members collection."""
        count_statement = select(func.count(AccessAssignment.id)).where(
            AccessAssignment.workspace_id == principal.workspace_id
        )
        list_statement = (
            select(AccessAssignment, User)
            .join(User, User.id == AccessAssignment.user_id)
            .where(AccessAssignment.workspace_id == principal.workspace_id)
            .order_by(User.email, AccessAssignment.id)
            .limit(limit)
            .offset(offset)
        )
        total = int(await session.scalar(count_statement) or 0)
        rows = (await session.execute(list_statement)).all()
        return Page(
            items=[AccessService._to_response(*row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def list_system_members(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> list[SystemMemberResponse]:
        """Return the visible system members collection."""
        viewer_assignment = aliased(AccessAssignment)
        statement = (
            select(AccessAssignment, User)
            .select_from(System)
            .outerjoin(
                AccessAssignment,
                AccessAssignment.system_id == System.id,
            )
            .outerjoin(User, User.id == AccessAssignment.user_id)
            .where(
                System.id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
                project_open_condition(principal),
            )
            .order_by(User.email, AccessAssignment.role_key)
        )
        if not principal.is_workspace_admin:
            statement = statement.where(
                exists(
                    select(viewer_assignment.id).where(
                        viewer_assignment.system_id == System.id,
                        viewer_assignment.user_id == principal.user_id,
                        viewer_assignment.status == AssignmentStatus.ACTIVE,
                    )
                )
            )
        rows = (await session.execute(statement)).all()
        if not rows:
            raise NotFoundError("System not found.")
        return [
            AccessService._to_system_response(assignment, user)
            for assignment, user in rows
            if assignment is not None and user is not None
        ]

    @staticmethod
    async def add_system_member(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        request: SystemMemberCreateRequest,
        correlation_id: UUID,
    ) -> SystemMemberResponse:
        """Record system member in the authoritative store."""
        if request.role_key is RoleKey.WORKSPACE_ADMIN:
            raise BadRequestError(
                "A workspace administrator role cannot be assigned to a system."
            )
        from core.v1.services.system.system_service import SystemService

        try:
            visible = await SystemService._visible_system_row(
                session,
                principal,
                system_id,
            )
            if visible is None:
                raise NotFoundError("System not found.")
            await SystemService._require_system_manager(
                session,
                principal,
                system_id,
            )
            user = await session.scalar(
                select(User)
                .join(
                    AccessAssignment,
                    AccessAssignment.user_id == User.id,
                )
                .where(
                    User.id == request.user_id,
                    User.status == UserStatus.ACTIVE,
                    AccessAssignment.workspace_id == principal.workspace_id,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
            )
            if user is None:
                raise BadRequestError(
                    "The system member must have active workspace access."
                )
            assignment = await session.scalar(
                select(AccessAssignment).where(
                    AccessAssignment.user_id == request.user_id,
                    AccessAssignment.system_id == system_id,
                    AccessAssignment.role_key == request.role_key,
                )
            )
            if assignment is None:
                assignment = AccessAssignment(
                    user_id=request.user_id,
                    workspace_id=None,
                    system_id=system_id,
                    role_key=request.role_key,
                    is_primary=request.is_primary,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=principal.user_id,
                )
                session.add(assignment)
                event_type = EVENT_SYSTEM_MEMBER_ADDED
            elif assignment.status == AssignmentStatus.REVOKED:
                assignment.status = AssignmentStatus.ACTIVE
                assignment.is_primary = request.is_primary
                assignment.assigned_by_id = principal.user_id
                event_type = EVENT_SYSTEM_MEMBER_REACTIVATED
            else:
                raise ConflictError("This user already has the requested system role.")
            await session.flush()
            AccessService._add_system_audit_event(
                session,
                principal,
                system_id,
                assignment.id,
                event_type,
                correlation_id,
            )
            response = AccessService._to_system_response(assignment, user)
            await session.commit()
            return response
        except IntegrityError as error:
            await session.rollback()
            raise ConflictError(
                "The system membership conflicts with an existing role."
            ) from error
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def add_workspace_member(
        session: AsyncSession,
        principal: CurrentPrincipal,
        request: WorkspaceMemberCreateRequest,
        correlation_id: UUID,
    ) -> WorkspaceMemberResponse:
        """Record workspace member in the authoritative store."""
        AccessService._require_admin(principal)
        from core.v1.services.auth.password_service import hash_password

        try:
            if request.tenant_id is None:
                existing = list(
                    (
                        await session.scalars(
                            select(User)
                            .join(AccessAssignment, AccessAssignment.user_id == User.id)
                            .where(
                                AccessAssignment.workspace_id == principal.workspace_id,
                                User.email == str(request.email),
                            )
                            .distinct()
                        )
                    ).all()
                )
                if len(existing) > 1:
                    raise ConflictError(
                        "This email matches multiple workspace accounts."
                    )
                request = request.model_copy(
                    update={
                        "tenant_id": existing[0].tenant_id
                        if existing
                        else principal.tenant_id,
                    }
                )
            user = await AccessService._resolve_identity(session, request)
            assignment = await AccessService._existing_workspace_assignment(
                session,
                user.id,
                principal.workspace_id,
            )
            if assignment is None:
                assignment = AccessAssignment(
                    user_id=user.id,
                    workspace_id=principal.workspace_id,
                    system_id=None,
                    role_key=request.role_key,
                    is_primary=request.is_primary,
                    status=AssignmentStatus.ACTIVE,
                    assigned_by_id=principal.user_id,
                )
                session.add(assignment)
                event_type = EVENT_WORKSPACE_MEMBER_ADDED
            elif assignment.status == AssignmentStatus.REVOKED:
                assignment.role_key = request.role_key
                assignment.is_primary = request.is_primary
                assignment.status = AssignmentStatus.ACTIVE
                assignment.assigned_by_id = principal.user_id
                event_type = EVENT_WORKSPACE_MEMBER_REACTIVATED
            else:
                raise ConflictError("This identity is already a workspace member.")

            if user.password_hash and await session.scalar(
                select(
                    exists().where(
                        AccessAssignment.user_id == user.id,
                        AccessAssignment.workspace_id != principal.workspace_id,
                        AccessAssignment.status == AssignmentStatus.ACTIVE,
                    )
                )
            ):
                raise ConflictError(
                    "This account's password is managed in another workspace."
                )
            user.password_hash = await hash_password(
                request.password.get_secret_value()
            )
            user.password_version = (user.password_version or 0) + 1
            user.status = UserStatus.ACTIVE
            await session.flush()
            AccessService._add_audit_event(
                session,
                principal,
                assignment.id,
                event_type,
                correlation_id,
            )
            await session.commit()
            return AccessService._to_response(assignment, user)
        except IntegrityError as error:
            await session.rollback()
            raise ConflictError(
                "The workspace member conflicts with an existing identity or role."
            ) from error
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def update_workspace_member(
        session: AsyncSession,
        principal: CurrentPrincipal,
        assignment_id: UUID,
        request: WorkspaceMemberUpdateRequest,
        correlation_id: UUID,
    ) -> WorkspaceMemberResponse:
        """Update workspace member using the validated input."""
        AccessService._require_admin(principal)
        try:
            assignment, user = await AccessService._get_member(
                session,
                principal.workspace_id,
                assignment_id,
            )
            next_role = request.role_key or RoleKey(assignment.role_key)
            next_status = request.status or AssignmentStatus(assignment.status)
            await AccessService._protect_last_self_admin(
                session,
                principal,
                assignment,
                next_role,
                next_status,
            )
            if request.role_key is not None:
                assignment.role_key = request.role_key
            if request.is_primary is not None:
                assignment.is_primary = request.is_primary
            if request.status is not None:
                assignment.status = request.status
            assignment.assigned_by_id = principal.user_id
            AccessService._add_audit_event(
                session,
                principal,
                assignment.id,
                EVENT_WORKSPACE_MEMBER_UPDATED,
                correlation_id,
            )
            await session.commit()
            return AccessService._to_response(assignment, user)
        except IntegrityError as error:
            await session.rollback()
            raise ConflictError(
                "The requested role conflicts with an existing membership."
            ) from error
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def revoke_workspace_member(
        session: AsyncSession,
        principal: CurrentPrincipal,
        assignment_id: UUID,
        correlation_id: UUID,
    ) -> WorkspaceMemberResponse:
        """Remove workspace member and clean up related state."""
        AccessService._require_admin(principal)
        try:
            assignment, user = await AccessService._get_member(
                session,
                principal.workspace_id,
                assignment_id,
            )
            await AccessService._protect_last_self_admin(
                session,
                principal,
                assignment,
                RoleKey(assignment.role_key),
                AssignmentStatus.REVOKED,
            )
            assignment.status = AssignmentStatus.REVOKED
            assignment.assigned_by_id = principal.user_id
            AccessService._add_audit_event(
                session,
                principal,
                assignment.id,
                EVENT_WORKSPACE_MEMBER_REVOKED,
                correlation_id,
            )
            await session.commit()
            return AccessService._to_response(assignment, user)
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _resolve_identity(
        session: AsyncSession,
        request: WorkspaceMemberCreateRequest,
    ) -> User:
        """Resolve identity to the exact value required by the caller."""
        statement = select(User).where(
            User.tenant_id == request.tenant_id,
            or_(
                User.object_id == request.object_id,
                User.email == str(request.email),
            ),
        )
        users = list((await session.scalars(statement)).all())
        if len(users) > 1:
            raise ConflictError("The supplied identity matches multiple users.")
        if users:
            user = users[0]
            if (
                request.object_id is not None and user.object_id != request.object_id
            ) or str(user.email).lower() != str(request.email).lower():
                raise ConflictError(
                    "The supplied identity does not match the saved email "
                    "and object ID."
                )
            return user

        user = User(
            tenant_id=request.tenant_id,
            object_id=request.object_id or uuid4().hex,
            email=str(request.email),
            status=UserStatus.ACTIVE,
        )
        session.add(user)
        await session.flush()
        return user

    @staticmethod
    async def _existing_workspace_assignment(
        session: AsyncSession,
        user_id: UUID,
        workspace_id: UUID,
    ) -> AccessAssignment | None:
        """Load and return the existing workspace assignment."""
        assignments = list(
            (
                await session.scalars(
                    select(AccessAssignment).where(
                        AccessAssignment.user_id == user_id,
                        AccessAssignment.workspace_id == workspace_id,
                    )
                )
            ).all()
        )
        if len(assignments) > 1:
            raise ConflictError("This workspace membership is ambiguous.")
        return assignments[0] if assignments else None

    @staticmethod
    async def _get_member(
        session: AsyncSession,
        workspace_id: UUID,
        assignment_id: UUID,
    ) -> tuple[AccessAssignment, User]:
        """Return member."""
        row = (
            await session.execute(
                select(AccessAssignment, User)
                .join(User, User.id == AccessAssignment.user_id)
                .where(
                    AccessAssignment.id == assignment_id,
                    AccessAssignment.workspace_id == workspace_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise NotFoundError("The workspace member was not found.")
        return row[0], row[1]

    @staticmethod
    async def _protect_last_self_admin(
        session: AsyncSession,
        principal: CurrentPrincipal,
        assignment: AccessAssignment,
        next_role: RoleKey,
        next_status: AssignmentStatus,
    ) -> None:
        """Protect the final administrator assignment for last self admin."""
        removes_admin = (
            assignment.user_id == principal.user_id
            and assignment.role_key == RoleKey.WORKSPACE_ADMIN
            and assignment.status == AssignmentStatus.ACTIVE
            and (
                next_role is not RoleKey.WORKSPACE_ADMIN
                or next_status is not AssignmentStatus.ACTIVE
            )
        )
        if not removes_admin:
            return
        active_admins = await session.scalar(
            select(func.count(AccessAssignment.id)).where(
                AccessAssignment.workspace_id == principal.workspace_id,
                AccessAssignment.role_key == RoleKey.WORKSPACE_ADMIN,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        if int(active_admins or 0) <= 1:
            raise ConflictError(
                "The only active workspace administrator cannot revoke "
                "their own access."
            )

    @staticmethod
    def _require_admin(principal: CurrentPrincipal) -> None:
        """Require admin before allowing the operation to continue."""
        if not can_manage_workspace_members(principal.workspace_role):
            raise AuthorizationError("Workspace administrator access is required.")

    @staticmethod
    def _add_audit_event(
        session: AsyncSession,
        principal: CurrentPrincipal,
        assignment_id: UUID,
        event_type: str,
        correlation_id: UUID,
    ) -> None:
        """Record audit event in the authoritative store."""
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=None,
                user_id=principal.user_id,
                event_type=event_type,
                subject_type="access_assignment",
                subject_id=assignment_id,
                correlation_id=correlation_id,
            )
        )

    @staticmethod
    def _add_system_audit_event(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        assignment_id: UUID,
        event_type: str,
        correlation_id: UUID,
    ) -> None:
        """Record system audit event in the authoritative store."""
        session.add(
            AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system_id,
                user_id=principal.user_id,
                event_type=event_type,
                subject_type="access_assignment",
                subject_id=assignment_id,
                correlation_id=correlation_id,
            )
        )

    @staticmethod
    def _to_response(
        assignment: AccessAssignment,
        user: User,
    ) -> WorkspaceMemberResponse:
        """Convert response into the representation required by the caller."""
        return WorkspaceMemberResponse(
            assignment_id=assignment.id,
            user_id=user.id,
            tenant_id=user.tenant_id,
            object_id=user.object_id,
            email=user.email,
            role_key=assignment.role_key,
            is_primary=assignment.is_primary,
            status=assignment.status,
            assigned_at=assignment.assigned_at,
        )

    @staticmethod
    def _to_system_response(
        assignment: AccessAssignment,
        user: User,
    ) -> SystemMemberResponse:
        """Convert system response into the representation required by the caller."""
        return SystemMemberResponse(
            assignment_id=assignment.id,
            user_id=user.id,
            email=user.email,
            role_key=assignment.role_key,
            is_primary=assignment.is_primary,
            status=assignment.status,
            assigned_at=assignment.assigned_at,
        )
