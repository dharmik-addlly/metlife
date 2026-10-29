"""Alembic environment for the AIAE PostgreSQL application schema."""

import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.v1.database_config import db_config
from config.v1.migration_config import to_sync_database_url
from model.database.v1 import Base
from model.database.v1.base import GUID

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option(
    "sqlalchemy.url",
    to_sync_database_url(db_config.get_database_url()),
)

target_metadata = Base.metadata
EXTERNAL_TABLES = {
    "checkpoint_blobs",
    "checkpoint_migrations",
    "checkpoint_writes",
    "checkpoints",
}


def include_object(obj, name: str | None, type_: str, reflected: bool, _compare_to):
    """Exclude LangGraph-owned checkpoint tables from AIAE schema comparison."""
    table_name = name if type_ == "table" else getattr(obj, "table", obj).name
    return not (reflected and table_name in EXTERNAL_TABLES)


def render_item(type_: str, item, autogen_context):
    """Render the application GUID as a native PostgreSQL UUID."""
    if type_ == "type" and isinstance(item, GUID):
        autogen_context.imports.add("from sqlalchemy.dialects import postgresql")
        return "postgresql.UUID(as_uuid=True)"
    return False


def migration_options() -> dict:
    """Return shared online and offline comparison options."""
    return {
        "target_metadata": target_metadata,
        "compare_type": True,
        "compare_server_default": True,
        "include_object": include_object,
        "render_item": render_item,
    }


def run_migrations_offline() -> None:
    """Generate migration SQL without opening a database connection."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **migration_options(),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations through a short-lived synchronous connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, **migration_options())
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
