from collections.abc import AsyncGenerator
from uuid import UUID, uuid4

from sqlalchemy import delete, event, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from model.database.v1 import Notification, NotificationOutbox


async def enable_database_maintenance(session: AsyncSession) -> None:
    """Enable owner-only trigger bypass for committed integration-test cleanup."""
    await session.execute(
        text("SELECT set_config('aiae.maintenance_mode', 'on', true)")
    )


async def clear_workspace_notifications(
    session: AsyncSession, workspace_id: UUID
) -> None:
    """Remove notification events and deliveries for one committed fixture."""
    # Projectors lock outbox rows until they commit their deliveries. Wait for
    # those locks first so the next DELETE sees every newly committed delivery.
    await session.execute(
        delete(NotificationOutbox).where(
            NotificationOutbox.workspace_id == workspace_id
        )
    )
    await session.execute(
        delete(Notification).where(Notification.workspace_id == workspace_id)
    )


class FoundationDatabaseTestCase:
    async def open_foundation_database(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        self.connection = await self.engine.connect()
        self.transaction = await self.connection.begin()
        self.session = AsyncSession(
            bind=self.connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        self.executed_statements = 0
        self.executed_sql: list[str] = []
        event.listen(
            self.connection.sync_connection,
            "before_cursor_execute",
            self._record_statement,
        )
        suffix = uuid4().hex
        self.foundation_config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"test-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )

    async def close_foundation_database(self) -> None:
        event.remove(
            self.connection.sync_connection,
            "before_cursor_execute",
            self._record_statement,
        )
        await self.session.close()
        await self.transaction.rollback()
        await self.connection.close()
        await self.engine.dispose()

    async def database_override(self) -> AsyncGenerator[AsyncSession]:
        yield self.session

    def reset_statement_count(self) -> None:
        self.executed_statements = 0
        self.executed_sql = []

    def _record_statement(self, *_args: object) -> None:
        statement = str(_args[2]).lstrip().upper()
        if statement.startswith(("SELECT", "WITH")) and "SET_CONFIG" not in statement:
            self.executed_statements += 1
            self.executed_sql.append(statement)
