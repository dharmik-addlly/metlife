"""Shared visibility checks for exact-version conversations.

This service loads the system, exact version and conversation under one visibility rule.
Other services reuse the verified scope instead of repeating authorization queries.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import (
    AccessAssignment,
    Conversation,
    System,
    SystemVersion,
)
from utils.v1.enum import AssignmentStatus, RoleKey, SystemStatus
from utils.v1.errors import NotFoundError
from utils.v1.permissions import can_view_system
from utils.v1.project_access import project_open_condition


@dataclass(frozen=True, slots=True)
class ConversationScope:
    """Define the data and behavior for conversation scope."""

    system: System
    version: SystemVersion | None
    conversation: Conversation | None
    system_roles: frozenset[RoleKey]


class ConversationScopeService:
    """Coordinate conversation scope business operations."""

    @staticmethod
    async def load_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID | None = None,
        conversation_id: UUID | None = None,
        *,
        for_update: bool = False,
    ) -> ConversationScope:
        """Load visible from its authoritative source."""
        roles = (
            select(
                AccessAssignment.system_id,
                func.array_agg(AccessAssignment.role_key).label("roles"),
            )
            .where(
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.system_id.is_not(None),
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
            .group_by(AccessAssignment.system_id)
            .subquery()
        )
        if conversation_id is not None:
            statement = (
                select(System, SystemVersion, Conversation, roles.c.roles)
                .join(
                    Conversation,
                    and_(
                        Conversation.id == conversation_id,
                        Conversation.system_id == System.id,
                    ),
                )
                .join(
                    SystemVersion,
                    and_(
                        SystemVersion.id == Conversation.system_version_id,
                        SystemVersion.system_id == System.id,
                    ),
                )
                .outerjoin(roles, roles.c.system_id == System.id)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                    project_open_condition(principal),
                )
            )
            if version_id is not None:
                statement = statement.where(SystemVersion.id == version_id)
            if for_update:
                statement = statement.with_for_update(of=Conversation)
            row = (await session.execute(statement)).one_or_none()
            if row is None:
                raise NotFoundError("Conversation not found.")
            system, version, conversation, role_values = row
        elif version_id is not None:
            statement = (
                select(System, SystemVersion, roles.c.roles)
                .join(
                    SystemVersion,
                    and_(
                        SystemVersion.id == version_id,
                        SystemVersion.system_id == System.id,
                    ),
                )
                .outerjoin(roles, roles.c.system_id == System.id)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                    project_open_condition(principal),
                )
            )
            if for_update:
                statement = statement.with_for_update(of=System)
            row = (await session.execute(statement)).one_or_none()
            if row is None:
                raise NotFoundError("Conversation not found.")
            system, version, role_values = row
            conversation = None
        else:
            statement = (
                select(System, SystemVersion, roles.c.roles)
                .join(
                    SystemVersion,
                    and_(
                        SystemVersion.id == System.working_version_id,
                        SystemVersion.system_id == System.id,
                    ),
                )
                .outerjoin(roles, roles.c.system_id == System.id)
                .where(
                    System.id == system_id,
                    System.workspace_id == principal.workspace_id,
                    project_open_condition(principal),
                )
            )
            if for_update:
                statement = statement.with_for_update(of=System)
            row = (await session.execute(statement)).one_or_none()
            if row is None:
                raise NotFoundError("Conversation not found.")
            system, version, role_values = row
            conversation = None

        system_roles = frozenset(RoleKey(value) for value in role_values or [])
        if system.status == SystemStatus.DELETED or not can_view_system(
            workspace_role=principal.workspace_role,
            system_roles=set(system_roles),
        ):
            raise NotFoundError("Conversation not found.")
        return ConversationScope(
            system=system,
            version=version,
            conversation=conversation,
            system_roles=system_roles,
        )
