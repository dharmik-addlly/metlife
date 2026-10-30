"""Resolve the configured development identity and its visible systems.

The service maps the configured development identity to its regional workspace
assignment and visible systems. The FastAPI dependency returns a CurrentPrincipal or a
clear authentication error.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.foundation_config import FoundationConfig, foundation_config
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import AccessAssignment, System, User, Workspace
from utils.v1.connections import get_db
from utils.v1.constant import DEFAULT_ENVIRONMENT
from utils.v1.enum import (
    AssignmentStatus,
    AuthMode,
    RoleKey,
    UserStatus,
    WorkspaceStatus,
)
from utils.v1.errors import AuthenticationError


class AuthService:
    """Coordinate auth business operations."""

    def __init__(self, config: FoundationConfig) -> None:
        """Initialize the auth service with its required dependencies."""
        self._config = config

    async def resolve_current_principal(
        self,
        session: AsyncSession,
    ) -> CurrentPrincipal:
        """Resolve current principal to the exact value required by the caller."""
        self._validate_auth_mode()
        statement = (
            select(
                User.id,
                User.tenant_id,
                User.object_id,
                User.email,
                Workspace.id.label("workspace_id"),
                AccessAssignment.role_key,
            )
            .join(
                AccessAssignment,
                AccessAssignment.user_id == User.id,
            )
            .join(
                Workspace,
                Workspace.id == AccessAssignment.workspace_id,
            )
            .where(
                User.tenant_id == self._config.DEV_IDENTITY_TENANT_ID,
                User.object_id == self._config.DEV_IDENTITY_OBJECT_ID,
                User.email == str(self._config.DEV_IDENTITY_EMAIL),
                User.status == UserStatus.ACTIVE,
                Workspace.workspace_key == self._config.AIAE_WORKSPACE_KEY,
                Workspace.environment == self._config.AIAE_WORKSPACE_ENVIRONMENT,
                Workspace.status == WorkspaceStatus.ACTIVE,
                AccessAssignment.system_id.is_(None),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
        rows = (await session.execute(statement)).all()
        if len(rows) != 1:
            raise AuthenticationError(
                "The development identity is not configured with one active "
                "workspace role."
            )

        row = rows[0]
        role = RoleKey(row.role_key)
        principal = CurrentPrincipal(
            user_id=row.id,
            tenant_id=row.tenant_id,
            object_id=row.object_id,
            email=row.email,
            workspace_id=row.workspace_id,
            workspace_role=role,
            is_workspace_admin=role is RoleKey.WORKSPACE_ADMIN,
        )
        return principal

    async def count_accessible_systems(
        self,
        session: AsyncSession,
        principal: CurrentPrincipal,
    ) -> int:
        """Count and return accessible systems."""
        if principal.is_workspace_admin:
            statement = select(func.count(System.id)).where(
                System.workspace_id == principal.workspace_id
            )
        else:
            statement = (
                select(func.count(distinct(System.id)))
                .join(
                    AccessAssignment,
                    AccessAssignment.system_id == System.id,
                )
                .where(
                    System.workspace_id == principal.workspace_id,
                    AccessAssignment.user_id == principal.user_id,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                )
            )
        return int(await session.scalar(statement) or 0)

    def _validate_auth_mode(self) -> None:
        """Validate auth mode and raise a clear error when it is invalid."""
        if (
            self._config.AUTH_MODE is not AuthMode.DEVELOPMENT
            or self._config.APP_ENVIRONMENT != DEFAULT_ENVIRONMENT
        ):
            raise AuthenticationError(
                "Development identity is unavailable in this environment."
            )


async def get_current_principal(
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CurrentPrincipal:
    """Return current principal."""
    return await AuthService(foundation_config).resolve_current_principal(session)
