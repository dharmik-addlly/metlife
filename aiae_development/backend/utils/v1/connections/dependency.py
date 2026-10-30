"""Provide database sessions to FastAPI routes.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession

from utils.v1.connections.manager import database


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Give a request one session and close it when the request finishes.

    The service must commit successful changes. If the request fails, the
    database manager rolls back the work before closing the session.
    """
    async with database.session() as session:
        yield session
