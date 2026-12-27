"""Manage the compiled graph and its PostgreSQL checkpoint lifecycle.

The manager creates the PostgreSQL checkpointer, compiles the graph and closes
checkpoint resources during shutdown. It provides one lifecycle-controlled graph
instance to the API dependency layer.
"""

import asyncio
import sys
from contextlib import AbstractAsyncContextManager
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import text

from config.v1.agent_run_config import agent_run_config
from config.v1.database_config import db_config
from config.v1.foundation_config import foundation_config
from core.v1.services.agents.graph.checkpoints import (
    PostgresStore,
    ThreadRouter,
    WorkflowGraph,
)
from core.v1.services.agents.graph.definition import build_graph
from core.v1.services.agents.graph.execution import AgentGraphExecution
from core.v1.services.agents.graph.native import native_graph
from core.v1.services.agents.runtime.controller import Store
from utils.v1.connections import database
from utils.v1.constant import DEFAULT_ENVIRONMENT


async def verify_checkpoint_schema(checkpointer: AsyncPostgresSaver) -> None:
    """Require deployment-managed checkpoint migrations in production."""
    cursor = await checkpointer.conn.execute(
        "SELECT max(v) AS version FROM checkpoint_migrations"
    )
    row = await cursor.fetchone()
    if row is None or row["version"] != len(checkpointer.MIGRATIONS) - 1:
        raise RuntimeError("Checkpoint schema is not current; run setup first.")


class AgentGraphManager(AgentGraphExecution):
    """Own the compiled graph and its durable checkpoint connection."""

    def __init__(
        self,
        *,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
        native_store: Store | None = None,
    ) -> None:
        """Initialize the agent graph manager with its required dependencies."""
        self._native_store = native_store
        self._supplied_checkpointer = checkpointer
        self._checkpoint_context: (
            AbstractAsyncContextManager[AsyncPostgresSaver] | None
        ) = None
        self._graph: WorkflowGraph | None = None
        self._lifecycle_lock = asyncio.Lock()

    @property
    def is_connected(self) -> bool:
        """Return is connected."""
        return self._graph is not None

    async def connect(self) -> None:
        """Open the durable saver and compile the graph exactly once."""

        async with self._lifecycle_lock:
            if self._graph is not None:
                return
            if self._native_store is not None:
                self._graph = native_graph(self._native_store)
                return
            if self._supplied_checkpointer is not None:
                self._graph = build_graph(self._supplied_checkpointer)
                return

            if agent_run_config.AIAE_AGENT_NATIVE_ONLY:
                if agent_run_config.AIAE_AGENT_ENGINE != "native":
                    raise RuntimeError("Native-only mode requires the native engine.")
                async with database.session() as session:
                    if await session.scalar(
                        text("SELECT to_regclass('checkpoints') IS NOT NULL")
                    ) and await session.scalar(
                        text("SELECT EXISTS (SELECT 1 FROM checkpoints)")
                    ):
                        raise RuntimeError(
                            "Legacy checkpoints still require mixed routing."
                        )
                self._graph = native_graph(PostgresStore())
                return

            checkpoint_context = AsyncPostgresSaver.from_conn_string(
                db_config.get_psycopg_connection_string()
            )
            checkpointer = await checkpoint_context.__aenter__()
            try:
                if foundation_config.APP_ENVIRONMENT == DEFAULT_ENVIRONMENT:
                    await checkpointer.setup()
                else:
                    await verify_checkpoint_schema(checkpointer)
                graph = ThreadRouter(build_graph(checkpointer), PostgresStore())
            except BaseException:
                await checkpoint_context.__aexit__(*sys.exc_info())
                raise
            self._checkpoint_context = checkpoint_context
            self._graph = graph

    async def disconnect(self) -> None:
        """Close the owned saver; supplied test savers remain reusable."""

        async with self._lifecycle_lock:
            checkpoint_context = self._checkpoint_context
            self._checkpoint_context = None
            self._graph = None
            if checkpoint_context is not None:
                await checkpoint_context.__aexit__(None, None, None)
