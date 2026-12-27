"""Native Git commands stop on timeout, cancellation and excessive output."""

import asyncio
import sys
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from core.v1.services.code_change.repository_utils import git_bytes
from utils.v1.errors import ConflictError


class GitProcessTests(IsolatedAsyncioTestCase):
    async def run_script(self, script, **options):
        original = asyncio.create_subprocess_exec
        self.processes = []

        async def start(*args, **kwargs):
            self.assertEqual(args[0], "git")
            self.assertIn("--literal-pathspecs", args)
            process = await original(sys.executable, "-c", script, **kwargs)
            self.processes.append(process)
            return process

        with patch("asyncio.create_subprocess_exec", side_effect=start):
            return await git_bytes("status", cwd=Path.cwd(), **options)

    async def test_no_matches_is_accepted_only_when_requested(self):
        self.assertEqual(
            await self.run_script("raise SystemExit(1)", success_codes=(0, 1)), b""
        )
        with self.assertRaisesRegex(ConflictError, "Git command failed"):
            await self.run_script("raise SystemExit(1)")
        with self.assertRaisesRegex(ConflictError, "Git command failed"):
            await self.run_script("raise SystemExit(2)", success_codes=(0, 1))

    async def test_stdout_and_stderr_are_bounded_while_reading(self):
        for stream, options in (("stdout", {"output_limit": 32}), ("stderr", {})):
            with (
                self.subTest(stream=stream),
                self.assertRaisesRegex(ConflictError, "output exceeded"),
            ):
                await self.run_script(
                    f"import sys,time; sys.{stream}.write('x'*100000); "
                    f"sys.{stream}.flush(); time.sleep(10)",
                    **options,
                )
            self.assertIsNotNone(self.processes[-1].returncode)

    async def test_timeout_terminates_child_and_missing_git_is_actionable(self):
        with self.assertRaisesRegex(ConflictError, "timed out"):
            await self.run_script("import time; time.sleep(10)", timeout=0.1)
        self.assertIsNotNone(self.processes[-1].returncode)
        with (
            patch("asyncio.create_subprocess_exec", side_effect=FileNotFoundError),
            self.assertRaisesRegex(ConflictError, "Native Git is required"),
        ):
            await git_bytes("status", cwd=Path.cwd())

    async def test_cancelled_task_terminates_child(self):
        original = asyncio.create_subprocess_exec
        ready = asyncio.Event()
        processes = []

        async def start(*_args, **kwargs):
            process = await original(
                sys.executable, "-c", "import time; time.sleep(10)", **kwargs
            )
            processes.append(process)
            ready.set()
            return process

        with patch("asyncio.create_subprocess_exec", side_effect=start):
            task = asyncio.create_task(git_bytes("status", cwd=Path.cwd()))
            await ready.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertIsNotNone(processes[-1].returncode)
