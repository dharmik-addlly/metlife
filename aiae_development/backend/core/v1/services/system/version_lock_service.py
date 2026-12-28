"""Serialize evidence reads and mutations for one exact system version.

The lock service acquires the exact system-version row used by a generation or mutation.
This serializes competing changes and prevents evidence from moving underneath an active
operation.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import Conversation, System, SystemVersion
from utils.v1.enum import SystemStatus
from utils.v1.errors import ConflictError, NotFoundError


class SystemVersionLockService:
    """Coordinate system version lock business operations."""

    @staticmethod
    async def lock_exact(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
    ) -> SystemVersion:
        """Lock exact for a consistent transaction."""
        version = await session.scalar(
            select(SystemVersion)
            .where(
                SystemVersion.id == version_id,
                SystemVersion.system_id == system_id,
            )
            # PostgreSQL FOR NO KEY UPDATE serializes writers but permits
            # foreign keys to reference this version during project updates.
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        if (
            version is None
            or await session.scalar(select(System.status).where(System.id == system_id))
            == SystemStatus.DELETED
        ):
            raise NotFoundError("System version not found.")
        return version

    @staticmethod
    async def lock_artifact_scope(
        session: AsyncSession,
        *,
        workspace_id: UUID,
        system_id: UUID,
        version_id: UUID,
        conversation_id: UUID,
    ) -> tuple[System, Conversation]:
        """Lock version, project and conversation in the same order for every save."""
        await SystemVersionLockService.lock_exact(session, system_id, version_id)
        system = await session.scalar(
            select(System)
            .where(System.id == system_id, System.workspace_id == workspace_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if system is None or system.status == SystemStatus.DELETED:
            raise ConflictError("The project is no longer available.")
        conversation = await session.scalar(
            select(Conversation)
            .where(
                Conversation.id == conversation_id,
                Conversation.system_id == system_id,
                Conversation.system_version_id == version_id,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if conversation is None:
            raise ConflictError("The conversation is no longer current.")
        return system, conversation
