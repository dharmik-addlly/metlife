"""Worker startup checks the shared repair instructions before taking jobs."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.prompts import loader, render_prompt
from scripts import run_agent_worker


class AgentWorkerStartupTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        loader._load_templates.cache_clear()

    def tearDown(self) -> None:
        loader._load_templates.cache_clear()

    async def test_missing_repair_document_does_not_start_worker(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(loader, "_PROMPT_DIRECTORY", Path(directory)),
            patch.object(
                run_agent_worker.database, "connect", new_callable=AsyncMock
            ) as connect,
            patch.object(
                run_agent_worker.database, "check_connection", new_callable=AsyncMock
            ) as check,
            patch.object(
                run_agent_worker.agent_graph, "connect", new_callable=AsyncMock
            ),
            patch.object(run_agent_worker, "AgentRunWorker") as worker,
        ):
            worker.return_value.run_forever = AsyncMock()
            with self.assertRaisesRegex(
                RuntimeError, r"draft_cache_messages\.md.*FileNotFoundError"
            ):
                await run_agent_worker.run()
            connect.assert_not_called()
            check.assert_not_called()
            worker.assert_not_called()

    async def test_repair_can_use_startup_copy_during_a_file_update(self):
        with (
            patch.object(run_agent_worker, "database"),
            patch.object(run_agent_worker, "agent_graph"),
            patch.object(run_agent_worker, "get_artifact_storage"),
            patch.object(
                run_agent_worker, "_sweep_build_scratch", new_callable=AsyncMock
            ),
            patch.object(run_agent_worker, "AgentRunWorker") as worker,
        ):
            for adapter, methods in (
                (
                    run_agent_worker.database,
                    ("connect", "check_connection", "disconnect"),
                ),
                (run_agent_worker.agent_graph, ("connect", "disconnect")),
            ):
                for method in methods:
                    setattr(adapter, method, AsyncMock())

            async def use_repair_after_file_becomes_unreadable():
                with patch.object(Path, "read_text", side_effect=FileNotFoundError):
                    self.assertIn(
                        "rejected draft",
                        render_prompt(
                            "interactive_prototype/draft_cache_messages",
                            "guidance_when",
                        ),
                    )

            worker.return_value.run_forever = AsyncMock(
                side_effect=use_repair_after_file_becomes_unreadable
            )
            await run_agent_worker.run()
            worker.return_value.run_forever.assert_awaited_once()
