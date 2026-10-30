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
