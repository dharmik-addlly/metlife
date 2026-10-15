"""Serialize evidence reads and mutations for one exact system version."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from model.database.v1 import SystemVersion
from utils.v1.errors import NotFoundError


class SystemVersionLockService:
    @staticmethod
    async def lock_exact(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
    ) -> SystemVersion:
        version = await session.scalar(
            select(SystemVersion)
            .where(
                SystemVersion.id == version_id,
                SystemVersion.system_id == system_id,
            )
            .with_for_update()
        )
        if version is None:
            raise NotFoundError("System version not found.")
        return version
