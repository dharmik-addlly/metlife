"""Production startup reads checkpoint state without running schema changes."""

import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.graph.manager import (
    AgentGraphManager,
    verify_checkpoint_schema,
)


class CheckpointSchemaTests(unittest.IsolatedAsyncioTestCase):
    async def test_requires_current_checkpoint_version(self):
        fetchone = AsyncMock(return_value={"version": 2})
        saver = SimpleNamespace(
            conn=SimpleNamespace(
                execute=AsyncMock(return_value=SimpleNamespace(fetchone=fetchone))
            ),
            MIGRATIONS=["create", "upgrade", "latest"],
        )
        await verify_checkpoint_schema(saver)
        fetchone.return_value = {"version": 1}
        with self.assertRaisesRegex(RuntimeError, "Checkpoint schema"):
            await verify_checkpoint_schema(saver)

    async def test_production_startup_does_not_run_checkpoint_setup(self):
        saver = SimpleNamespace(setup=AsyncMock())

        @asynccontextmanager
        async def checkpoint_context(_dsn):
            yield saver

        manager = AgentGraphManager()
        with (
            patch(
                "core.v1.services.agents.graph.manager.foundation_config",
                SimpleNamespace(APP_ENVIRONMENT="production"),
            ),
            patch(
                "core.v1.services.agents.graph.manager."
                "AsyncPostgresSaver.from_conn_string",
                checkpoint_context,
            ),
            patch(
                "core.v1.services.agents.graph.manager.verify_checkpoint_schema",
                new_callable=AsyncMock,
            ) as verify,
            patch(
                "core.v1.services.agents.graph.manager.build_graph",
                return_value=object(),
            ),
        ):
            await manager.connect()
            verify.assert_awaited_once_with(saver)
            saver.setup.assert_not_awaited()
            await manager.disconnect()
