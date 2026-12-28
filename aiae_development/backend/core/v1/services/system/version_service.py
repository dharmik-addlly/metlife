"""Governed system-version lineage and working-version activation.

The service lists version lineage, creates a successor version and activates an approved
working version. Each operation validates system visibility and records its audit event.
"""

from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.system.system_service import SystemService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import (
    SystemVersionCreateRequest,
    SystemVersionResponse,
)
from model.database.v1 import (
    AccessAssignment,
    AuditEvent,
    System,
    SystemVersion,
)
from utils.v1.constant import (
    EVENT_SYSTEM_VERSION_ACTIVATED,
    EVENT_SYSTEM_VERSION_CREATED,
)
from utils.v1.enum import AssignmentStatus, SystemStatus, SystemVersionStatus
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError

_ACTIVATABLE_STATUSES = {
    SystemVersionStatus.DRAFT,
    SystemVersionStatus.REVIEW,
    SystemVersionStatus.APPROVED,
}


class VersionService:
    """Coordinate version business operations."""

    @staticmethod
    async def list_versions(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> list[SystemVersionResponse]:
        """Return the visible versions collection."""
        visible = await SystemService._visible_system_row(
            session,
            principal,
            system_id,
        )
        if visible is None:
            raise NotFoundError("System not found.")
        system = visible[0]
        versions = list(
            (
                await session.scalars(
                    select(SystemVersion)
                    .where(SystemVersion.system_id == system_id)
                    .order_by(SystemVersion.version_no.desc())
                )
            ).all()
        )
        return [
            VersionService._to_response(version, system.working_version_id)
            for version in versions
        ]

    @staticmethod
    async def create_version(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        request: SystemVersionCreateRequest,
        correlation_id: UUID,
    ) -> SystemVersionResponse:
        """Create version and return the resulting value."""
        try:
            system = await VersionService._lock_visible_system(
                session,
                principal,
                system_id,
            )
            await SystemService._require_system_manager(
                session,
                principal,
                system_id,
            )
            base_id = request.based_on_id or system.working_version_id
            base = await session.scalar(
                select(SystemVersion).where(SystemVersion.id == base_id)
            )
            if base is None or base.system_id != system.id:
                raise BadRequestError("The base version must belong to this system.")
            max_version = await session.scalar(
                select(func.max(SystemVersion.version_no)).where(
                    SystemVersion.system_id == system.id
                )
            )
            version = SystemVersion(
                system_id=system.id,
                version_no=int(max_version or 0) + 1,
                based_on_id=base.id,
                status=SystemVersionStatus.DRAFT,
                created_by_id=principal.user_id,
            )
            session.add(version)
            await session.flush()
            VersionService._add_audit(
                session,
                principal,
                system.id,
                version.id,
                EVENT_SYSTEM_VERSION_CREATED,
                correlation_id,
            )
            response = VersionService._to_response(
                version,
                system.working_version_id,
            )
            await session.commit()
            return response
        except IntegrityError as error:
            await session.rollback()
            raise ConflictError(
                "The next system version could not be allocated."
            ) from error
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def activate_working_version(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID,
        correlation_id: UUID,
    ) -> SystemVersionResponse:
        """Activate working version after its required checks pass."""
        try:
            system = await VersionService._lock_visible_system(
                session,
                principal,
                system_id,
            )
            await SystemService._require_system_manager(
                session,
                principal,
                system_id,
            )
            version = await session.scalar(
                select(SystemVersion).where(
                    SystemVersion.id == version_id,
                    SystemVersion.system_id == system.id,
                )
            )
            if version is None:
                raise NotFoundError("System version not found.")
            if SystemVersionStatus(version.status) not in _ACTIVATABLE_STATUSES:
                raise BadRequestError(
                    "Only draft, review, or approved versions can be activated."
                )
            system.working_version_id = version.id
            VersionService._add_audit(
                session,
                principal,
                system.id,
                version.id,
                EVENT_SYSTEM_VERSION_ACTIVATED,
                correlation_id,
            )
            response = VersionService._to_response(version, version.id)
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _lock_visible_system(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> System:
        """Lock visible system for a consistent transaction."""
        statement = (
            select(System)
            .where(
                System.id == system_id,
                System.status != SystemStatus.DELETED,
                System.workspace_id == principal.workspace_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if not principal.is_workspace_admin:
            statement = statement.where(
                exists(
                    select(AccessAssignment.id).where(
                        AccessAssignment.system_id == System.id,
                        AccessAssignment.user_id == principal.user_id,
                        AccessAssignment.status == AssignmentStatus.ACTIVE,
                    )
                )
            )
        system = await session.scalar(statement)
        if system is None:
            raise NotFoundError("System not found.")
        return system

    @staticmethod
    def _to_response(
        version: SystemVersion,
        working_version_id: UUID,
    ) -> SystemVersionResponse:
        """Convert response into the representation required by the caller."""
        return SystemVersionResponse(
            id=version.id,
            system_id=version.system_id,
            version_no=version.version_no,
            based_on_id=version.based_on_id,
            status=version.status,
            created_by_id=version.created_by_id,
            created_at=version.created_at,
            is_working_version=version.id == working_version_id,
        )

    @staticmethod
    def _add_audit(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID,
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
                subject_type="system_version",
                subject_id=version_id,
                correlation_id=correlation_id,
            )
        )
