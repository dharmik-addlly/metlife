"""Describe the current database and connection-pool state.

Startup, shutdown, health checks, and tests use these values to understand what
the database manager is doing.
"""

from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncEngine


class DatabaseState(StrEnum):
    """Show whether the database manager can accept new sessions.

    Only ``READY`` accepts sessions. ``FAILED`` means cleanup did not finish and
    can be tried again.
    """

    DISCONNECTED = "disconnected"
    STARTING = "starting"
    READY = "ready"
    STOPPING = "stopping"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PoolStatus:
    """Show connection-pool capacity, usage, and active sessions."""

    initialized: bool
    state: DatabaseState
    active_sessions: int = 0
    size: int = 0
    checked_in: int = 0
    checked_out: int = 0
    overflow: int = 0

    @classmethod
    def capture(
        cls,
        engine: AsyncEngine | None,
        state: DatabaseState,
        active_sessions: int,
    ) -> PoolStatus:
        """Build a status snapshot from the current engine and manager state."""
        if engine is None:
            return cls(False, state, active_sessions)
        pool = engine.pool
        return cls(
            state is DatabaseState.READY,
            state,
            active_sessions,
            pool.size(),
            pool.checkedin(),
            pool.checkedout(),
            pool.overflow(),
        )
