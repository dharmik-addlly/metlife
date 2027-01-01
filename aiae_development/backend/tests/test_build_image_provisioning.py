"""Exercise first-use image provisioning and immutable reuse without AI calls."""

import asyncio
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import run_container
from core.v1.services.build.image_provisioning import image_identity
from utils.v1.errors import ConflictError

MODULE = "core.v1.services.build.image_provisioning"
IMAGE_ID = "sha256:" + "a" * 64
IMAGE = "aiae-toolchains:build"


class ImageProvisioningTests(unittest.IsolatedAsyncioTestCase):
    async def test_installed_image_is_reused_without_build(self):
        with patch(MODULE + ".run_container", new_callable=AsyncMock) as command:
            command.return_value = (0, False, IMAGE_ID)
            self.assertEqual(await image_identity(BuildConfig(), IMAGE), IMAGE_ID)
            self.assertEqual(command.await_count, 1)

    async def test_missing_image_is_built_from_configured_recipe_then_pinned(self):
        with TemporaryDirectory() as tmp:
            dockerfile = Path(tmp) / "Dockerfile"
            dockerfile.write_text("FROM scratch\n")
            settings = BuildConfig(
                AIAE_BUILD_ROOT=Path(tmp),
                AIAE_BUILD_IMAGE_DOCKERFILES={"example:build": dockerfile},
            )
            with patch(MODULE + ".run_container", new_callable=AsyncMock) as command:
                command.side_effect = [
                    (1, False, "missing"),
                    (0, False, "daemon"),
                    (1, False, "missing"),
                    (0, False, "built"),
                    (0, False, IMAGE_ID),
                ]
                self.assertEqual(
                    await image_identity(settings, "example:build"), IMAGE_ID
                )
                build = command.await_args_list[3].args[0]
                self.assertEqual(
                    build,
                    [
                        "docker",
                        "build",
                        "--tag",
                        "example:build",
                        "--file",
                        str(dockerfile.resolve()),
                        str(Path(tmp).resolve()),
                    ],
                )

    async def test_disabled_unknown_or_missing_recipe_never_builds(self):
        for settings in (
            BuildConfig(AIAE_BUILD_AUTO_BUILD_IMAGES=False),
            BuildConfig(AIAE_BUILD_IMAGE_DOCKERFILES={}),
            BuildConfig(AIAE_BUILD_IMAGE_DOCKERFILES={IMAGE: "/missing/recipe"}),
        ):
            with patch(MODULE + ".run_container", new_callable=AsyncMock) as command:
                command.return_value = (1, False, "missing")
                with self.assertRaises(ConflictError):
                    await image_identity(settings, IMAGE)
                self.assertEqual(command.await_count, 1)

    async def test_daemon_failure_does_not_start_build(self):
        with patch(MODULE + ".run_container", new_callable=AsyncMock) as command:
            command.return_value = (1, False, "unavailable")
            with self.assertRaisesRegex(ConflictError, "Start Docker"):
                await image_identity(BuildConfig(), IMAGE)
            self.assertEqual(command.await_count, 2)

    async def test_failed_or_timed_out_build_never_returns_identity(self):
        for result in (
            (1, False, "step 1\nERROR: token=supersecret123 build failed"),
            (137, True, "timeout"),
        ):
            with TemporaryDirectory() as tmp:
                settings = BuildConfig(AIAE_BUILD_ROOT=Path(tmp))
                with patch(
                    MODULE + ".run_container", new_callable=AsyncMock
                ) as command:
                    command.side_effect = [
                        (1, False, "missing"),
                        (0, False, "daemon"),
                        (1, False, "missing"),
                        result,
                    ]
                    with self.assertRaises(ConflictError) as caught:
                        await image_identity(settings, IMAGE)
                    self.assertEqual(command.await_count, 4)
                    if result[0] == 1:
                        self.assertIn("build failed", str(caught.exception))
                        self.assertNotIn("supersecret123", str(caught.exception))
                        self.assertIn("[redacted]", str(caught.exception))

    async def test_waiting_worker_reuses_image_built_by_another_worker(self):
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(AIAE_BUILD_ROOT=Path(tmp))
            with patch(MODULE + ".run_container", new_callable=AsyncMock) as command:
                command.side_effect = [
                    (1, False, "missing"),
                    (0, False, "daemon"),
                    (0, False, IMAGE_ID),
                ]
                self.assertEqual(await image_identity(settings, IMAGE), IMAGE_ID)
                self.assertEqual(command.await_count, 3)


@unittest.skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Docker provisioning integration is opt-in",
)
class RealImageProvisioningTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_first_use_builds_once_and_reuses_real_image(self):
        image = "aiae-provision-test:" + uuid4().hex
        builds = []

        async def tracked(command, *args, **kwargs):
            if command[:2] == ["docker", "build"]:
                builds.append(command)
            return await run_container(command, *args, **kwargs)

        try:
            with TemporaryDirectory() as tmp:
                recipe = Path(tmp) / "Dockerfile"
                recipe.write_text(
                    "FROM scratch\nLABEL aiae.test=provisioning\n"
                )
                settings = BuildConfig(
                    AIAE_BUILD_ROOT=Path(tmp),
                    AIAE_BUILD_IMAGE_DOCKERFILES={image: recipe},
                )
                with patch(MODULE + ".run_container", side_effect=tracked):
                    first, second = await asyncio.gather(
                        image_identity(settings, image), image_identity(settings, image)
                    )
                    self.assertEqual(first, second)
                    self.assertTrue(first.startswith("sha256:"))
                    self.assertEqual(len(builds), 1)
                    self.assertEqual(await image_identity(settings, image), first)
                    self.assertEqual(len(builds), 1)
        finally:
            await run_container(["docker", "image", "rm", image], "", 10, cleanup=False)
