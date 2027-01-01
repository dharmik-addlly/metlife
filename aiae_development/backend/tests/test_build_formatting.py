"""Normalization cache avoids repeatedly starting an unchanged formatter."""

import asyncio
import json
import runpy
import subprocess
import sys
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.formatting import (
    FormatAhead,
    FormattedSource,
    format_project,
)
from core.v1.services.build.runtime_seeds import RuntimeSeeds
from tests.native_build_fixture import native_profile, native_project
from utils.v1.errors import ProviderUnavailableError


class ImportFormattingTests(unittest.TestCase):
    def test_worker_retains_diagnostics_and_invalidates_changed_components(self):
        script = Path(__file__).parents[1] / "dockerfiles/fullstack/format_project.py"
        calls = []

        def invoke(argv, **kwargs):
            calls.append(argv[0])
            text = kwargs["input"]
            if argv[0] == "node":
                text = json.dumps(dict(json.loads(text), lint_errors=["front issue"]))
            return SimpleNamespace(returncode=0, stdout=text)

        def request(py, ts, extra=False):
            files = [
                {"path": "backend/main.py", "content": py},
                {"path": "frontend/src/App.tsx", "content": ts},
            ]
            if extra:
                files.append({"path": "backend/local.py", "content": "pass"})
            return json.dumps({"files": files, "protected_paths": []})

        stream = "\n".join(
            [
                request("x = 1", "a"),
                request("x = 2", "a"),
                request("x = 2", "b"),
                request("x = 2", "b", extra=True),
            ]
        )
        with (
            patch("sys.argv", [str(script), "--worker"]),
            patch("subprocess.run", side_effect=invoke),
            patch("sys.stdin", StringIO(stream)),
            patch("sys.stdout", new_callable=StringIO) as output,
        ):
            runpy.run_path(str(script))
        rows = [json.loads(s) for s in output.getvalue().splitlines()]
        self.assertEqual([row["lint_errors"] for row in rows], [["front issue"]] * 4)
        self.assertEqual(
            calls, ["ruff", "ruff", "node", "ruff", "ruff", "node", *(["ruff"] * 4)]
        )

    def test_formatting_agrees_with_native_ruff_for_local_cli_and_module(self):
        formatter = (
            Path(__file__).parents[1] / "dockerfiles/fullstack/format_project.py"
        )
        ruff = Path(sys.executable).with_name("ruff")
        run = subprocess.run

        def execute(argv, **kwargs):
            if argv[0] == "node":
                data = json.loads(kwargs["input"])
                return SimpleNamespace(
                    returncode=0, stdout=json.dumps(dict(data, lint_errors=[]))
                )
            return run([ruff, *argv[1:]], **kwargs)

        imports = (
            "from fastapi import FastAPI\n"
            "from helpers import run\n"
            "from scripts.set_password import main\n\n"
            "from backend.app import create_app\n"
        )
        test_file = "backend/tests/test_cli.py"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [
                test_file,
                "backend/app.py",
                "scripts/set_password.py",
                "helpers.py",
            ]
            files = [
                {"path": path, "content": imports if path == test_file else ""}
                for path in paths
            ]
            for path in paths:
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).touch()
            with (
                patch("subprocess.run", side_effect=execute),
                patch(
                    "sys.stdin",
                    StringIO(json.dumps({"files": files, "protected_paths": []})),
                ),
                patch("sys.stdout", new_callable=StringIO) as output,
            ):
                runpy.run_path(str(formatter))
            formatted = json.loads(output.getvalue())["files"][0]["content"]
            (root / test_file).write_text(formatted)
            result = run(
                [
                    ruff,
                    "check",
                    "--isolated",
                    "--no-cache",
                    "--select=I",
                    "--ignore-noqa",
                    "--target-version=py314",
                    "backend",
                ],
                cwd=root,
                text=True,
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class FormattingCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_worker_reuses_process_then_restarts_after_interruption(self):
        from core.v1.services.build.formatting import FormatterSession

        worker = FormatterSession()
        replies = asyncio.StreamReader()
        replies.feed_data(b'{"files":[]}\n{"files":[]}\n')
        process = SimpleNamespace(
            stdin=SimpleNamespace(write=lambda _: None, drain=AsyncMock()),
            stdout=replies,
            stderr=asyncio.StreamReader(),
            returncode=None,
            kill=lambda: None,
            wait=AsyncMock(),
        )
        with (
            patch(
                "asyncio.create_subprocess_exec", AsyncMock(return_value=process)
            ) as launch,
            patch(
                "core.v1.services.build.formatting.remove_container", AsyncMock()
            ) as remove,
        ):
            for _ in range(2):
                self.assertEqual(
                    await worker.run(["docker", "run"], b"{}"), b'{"files":[]}\n'
                )
            self.assertEqual(launch.await_count, 1)
            task = asyncio.create_task(worker.run(["docker", "run"], b"{}"))
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual(remove.await_count, 1)
            replies.feed_data(b'{"files":[]}\n')
            await worker.run(["docker", "run"], b"{}")
            self.assertEqual(launch.await_count, 2)
            await worker.close()
            self.assertEqual(remove.await_count, 2)

    async def test_format_ahead_joins_only_identical_source_and_drains_on_stop(self):
        started = asyncio.Event()
        release = asyncio.Event()
        calls = []

        async def normalize(project):
            calls.append(project.files[0].content)
            started.set()
            await release.wait()
            return project

        source = native_project("python")
        ahead = FormatAhead(normalize)
        ahead.prefetch(source)
        await asyncio.wait_for(started.wait(), 1)
        release.set()
        self.assertEqual(await ahead(source), source)
        self.assertEqual(len(calls), 1)
        ahead.prefetch(source)
        source.files[0].content += "\n"
        self.assertEqual(await ahead(source), source)
        self.assertEqual(calls[-1], source.files[0].content)
        started.clear()
        release.clear()
        ahead.prefetch(source)
        await asyncio.wait_for(started.wait(), 1)
        await asyncio.wait_for(ahead.close(), 1)
        self.assertIsNone(ahead.pending)

    async def test_lint_feedback_survives_cached_formatting_until_validation(self):
        profile = native_profile("python")
        profile.formatter_entrypoint = "/opt/format.py"
        source = native_project("python")
        value = FormattedSource(
            files=source.files, lint_errors=["frontend/src/foo.ts:5:1 require-await"]
        )
        process = SimpleNamespace(
            returncode=0,
            communicate=AsyncMock(return_value=(value.model_dump_json().encode(), b"")),
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "asyncio.create_subprocess_exec", AsyncMock(return_value=process)
            ) as launch,
            patch("core.v1.services.build.formatting.remove_container", AsyncMock()),
        ):
            args = (source, profile, "sha256:one", Path(directory))
            with self.assertRaisesRegex(ValueError, "foo.ts:5:1 require-await"):
                await format_project(*args, validate_lint=True)
            self.assertEqual(await format_project(*args), source)
            with self.assertRaisesRegex(ValueError, "foo.ts:5:1 require-await"):
                await format_project(*args, validate_lint=True)
            self.assertEqual(launch.await_count, 1)

    async def test_formatted_output_is_reused_and_image_changes_invalidate_it(self):
        profile = native_profile("python")
        profile.formatter_entrypoint = "/opt/format.py"
        profile.memory_mb = 2048
        source = native_project("python")
        normalized = source.model_copy(deep=True)
        normalized.files[0].content += "\n"
        process = SimpleNamespace(
            returncode=0,
            communicate=AsyncMock(
                return_value=(
                    RuntimeSeeds(files=normalized.files).model_dump_json().encode(),
                    b"",
                )
            ),
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "asyncio.create_subprocess_exec", AsyncMock(return_value=process)
            ) as launch,
            patch("core.v1.services.build.formatting.remove_container", AsyncMock()),
        ):
            first = await format_project(source, profile, "sha256:one", Path(directory))
            second = await format_project(first, profile, "sha256:one", Path(directory))
            self.assertEqual(first, second)
            self.assertEqual(launch.await_count, 1)
            self.assertIn("--memory=2048m", launch.await_args.args)
            await format_project(second, profile, "sha256:two", Path(directory))
            self.assertEqual(launch.await_count, 2)

    async def test_formatter_heap_failure_is_a_worker_capacity_error(self):
        profile = native_profile("python")
        profile.formatter_entrypoint = "/opt/format.py"
        process = SimpleNamespace(
            returncode=1,
            communicate=AsyncMock(return_value=(b"", b"JavaScript heap out of memory")),
        )
        with (
            TemporaryDirectory() as directory,
            patch("asyncio.create_subprocess_exec", AsyncMock(return_value=process)),
            patch("core.v1.services.build.formatting.remove_container", AsyncMock()),
            self.assertRaises(ProviderUnavailableError) as error,
        ):
            await format_project(
                native_project("python"), profile, "sha256:one", Path(directory)
            )
        self.assertEqual(error.exception.error_code, "build_formatter_capacity")
