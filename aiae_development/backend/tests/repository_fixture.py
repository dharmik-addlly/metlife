"""Temporary real Git repositories for source-context and edit-boundary checks."""

import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.v1.services.code_change.repository import LocalRepository


class RepositoryFixture(unittest.IsolatedAsyncioTestCase):
    include_unsafe_examples = True

    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.write("src/service.ts", "export const needle = 1;\n")
        self.write("tests/service.test.ts", "assert.equal(needle, 1);\n")
        self.write("package.json", '{"scripts":{"test":"vitest"}}\n')
        self.write("AGENTS.md", "Follow existing interfaces.\n")
        if self.include_unsafe_examples:
            self.write(".env", "PRIVATE_CONTEXT=needle\n")
            self.write(".npmrc", "PRIVATE_TOKEN=needle\n")
            (self.repo / "link.ts").symlink_to("src/service.ts")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.sha = self.git("rev-parse", "HEAD").decode().strip()
        self.repository = LocalRepository(self.repo, self.root / "worktrees")

    def git(self, *args):
        return subprocess.run(
            ["git", *args],
            cwd=self.repo,
            check=True,
            capture_output=True,
        ).stdout

    def write(self, path, content):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    def bind_worktree(self, run, path):
        from uuid import uuid4

        run.worktree_path = str(path)
        run.worktree_id = uuid4()
        run.worktree_created_at = datetime.now(UTC)
        run.cleanup_state = "retained"

    def provider(self, **selection):
        first = {
            "status": "blocked" if selection.get("gaps") else "inspect",
            "paths": ["package.json", "AGENTS.md"],
            "queries": ["needle"],
            "gaps": [],
            **selection,
        }
        outputs = [first, {"status": "ready", "paths": [], "queries": [], "gaps": []}]
        responses = [
            SimpleNamespace(
                output=output,
                model="test-model",
                latency_ms=0,
                input_token_count=0,
                output_token_count=0,
            )
            for output in outputs
        ]
        iterator = iter(responses)
        return SimpleNamespace(
            generate=AsyncMock(
                side_effect=lambda _request: next(iterator, responses[-1])
            )
        )
