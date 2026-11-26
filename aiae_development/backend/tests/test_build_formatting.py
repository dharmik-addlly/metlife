"""Normalization cache avoids repeatedly starting an unchanged formatter."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.formatting import format_project
from core.v1.services.build.runtime_seeds import RuntimeSeeds
from tests.native_build_fixture import native_profile, native_project


class FormattingCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_formatted_output_is_reused_and_image_changes_invalidate_it(self):
        profile = native_profile("python")
        profile.formatter_entrypoint = "/opt/format.py"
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
            await format_project(second, profile, "sha256:two", Path(directory))
            self.assertEqual(launch.await_count, 2)
