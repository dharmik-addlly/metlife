"""Database connection tools for the AIAE backend.

This package creates and closes the PostgreSQL connection pool. It gives each
request its own database session and stops new sessions during shutdown. It
waits for active sessions to finish before closing the pool.

At startup, it checks that the application is connected to the expected
database and that the required Alembic migrations are present. Services commit
successful changes. Failed work is rolled back and its session is closed.

Each regional deployment connects only to its own regional database. Use
``database`` during application startup and shutdown and ``get_db`` in FastAPI
routes.
"""

from utils.v1.connections.dependency import get_db
from utils.v1.connections.manager import DatabaseManager, database
from utils.v1.connections.state import DatabaseState, PoolStatus

__all__ = [
    "DatabaseManager",
    "DatabaseState",
    "PoolStatus",
    "database",
    "get_db",
]
