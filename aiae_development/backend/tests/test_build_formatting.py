"""Normalization cache avoids repeatedly starting an unchanged formatter."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.formatting import FormattedSource, format_project
from core.v1.services.build.runtime_seeds import RuntimeSeeds
from tests.native_build_fixture import native_profile, native_project
from utils.v1.errors import ProviderUnavailableError


class FormattingCacheTests(unittest.IsolatedAsyncioTestCase):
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
