"""Transaction-local PostgreSQL workspace isolation for pooled sessions."""

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session as SyncSession

_WORKSPACE_SETTING = "aiae.workspace_id"


@event.listens_for(SyncSession, "after_begin")
def _apply_workspace_scope(session, _transaction, connection) -> None:
    """Reapply tenant scope whenever a session starts another transaction."""
    workspace_id = session.info.get("workspace_id")
    if workspace_id and connection.dialect.name == "postgresql":
        connection.execute(
            text("SELECT set_config(:setting, :workspace_id, true)"),
            {"setting": _WORKSPACE_SETTING, "workspace_id": workspace_id},
        )


async def set_workspace_scope(session: AsyncSession, workspace_id: object) -> None:
    """Bind the current and later transactions to one workspace."""
    value = str(workspace_id)
    session.info["workspace_id"] = value
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT set_config(:setting, :workspace_id, true)"),
            {"setting": _WORKSPACE_SETTING, "workspace_id": value},
        )
