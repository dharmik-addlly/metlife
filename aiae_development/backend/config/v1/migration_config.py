"""Pure helpers used by the synchronous Alembic migration environment."""

from sqlalchemy.engine import URL


def to_sync_database_url(url: URL) -> str:
    """Convert the runtime async PostgreSQL URL for Alembic."""
    if url.drivername != "postgresql+asyncpg":
        raise ValueError(f"Unsupported database driver: {url.drivername}")
    return url.set(drivername="postgresql+psycopg").render_as_string(
        hide_password=False
    )
