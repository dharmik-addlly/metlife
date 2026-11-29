"""Check that the database structure matches this backend version.

Startup compares the migrations recorded in PostgreSQL with the latest
migrations in this codebase. If they do not match, the application does not
start. Database migrations are run separately before application startup.
"""

from functools import lru_cache
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

_BACKEND_ROOT = Path(__file__).resolve().parents[3]


@lru_cache(maxsize=1)
def required_schema_heads() -> frozenset[str]:
    """Return and cache the latest migrations in this codebase."""

    config = Config(str(_BACKEND_ROOT / "alembic.ini"))
    return frozenset(ScriptDirectory.from_config(config).get_heads())


async def verify_schema_compatibility(connection: AsyncConnection) -> None:
    """Stop startup when the database migrations are not up to date."""

    result = await connection.execute(text("SELECT version_num FROM alembic_version"))
    applied = frozenset(result.scalars().all())
    required = required_schema_heads()
    if applied != required:
        raise RuntimeError(
            "Database schema is incompatible with this backend: "
            f"applied={sorted(applied)}, required={sorted(required)}. "
            "Run the controlled Alembic migration step before startup."
        )


async def verify_rls_runtime(connection: AsyncConnection) -> None:
    """Reject bypass roles and databases outside their single-workspace boundary."""
    role = (
        await connection.execute(
            text(
                "SELECT rolsuper, rolbypassrls FROM pg_roles "
                "WHERE rolname = current_user"
            )
        )
    ).one_or_none()
    if role is None or role.rolsuper or role.rolbypassrls:
        raise RuntimeError("Application database role bypasses row-level security.")
    owned_without_force = await connection.scalar(
        text(
            "SELECT count(*) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' "
            "AND c.relrowsecurity AND NOT c.relforcerowsecurity "
            "AND c.relowner = (SELECT oid FROM pg_roles WHERE rolname = current_user)"
        )
    )
    if owned_without_force:
        raise RuntimeError(
            "Application database role owns tables without forced row-level security."
        )
    workspace_counts = (
        await connection.execute(
            text(
                "SELECT count(*) AS total, count(*) FILTER (WHERE workspace_key = "
                "current_setting('aiae.workspace_key', true) AND status = 'active') "
                "AS configured FROM workspaces"
            )
        )
    ).one()
    if workspace_counts.total != 1 or workspace_counts.configured != 1:
        raise RuntimeError(
            "Production database must contain exactly its configured active workspace."
        )
