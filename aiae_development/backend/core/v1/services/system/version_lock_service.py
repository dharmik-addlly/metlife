"""Serialize evidence reads and mutations for one exact system version.

The lock service acquires the exact system-version row used by a generation or mutation.
This serializes competing changes and prevents evidence from moving underneath an active
operation.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import System, SystemVersion
from utils.v1.enum import SystemStatus
from utils.v1.errors import NotFoundError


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
            .with_for_update()
        )
        if (
            version is None
            or await session.scalar(select(System.status).where(System.id == system_id))
            == SystemStatus.DELETED
        ):
            raise NotFoundError("System version not found.")
        return version
