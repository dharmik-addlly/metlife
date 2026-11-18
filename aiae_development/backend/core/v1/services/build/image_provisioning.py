"""Build missing images from operator-owned recipes, then pin execution identity.

First-use provisioning is bounded and serialized across workers sharing a build root.
Generated application source cannot choose or replace host-side provisioning recipes.
"""

import asyncio
import fcntl
import hashlib
from pathlib import Path

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import run_container
from utils.v1.errors import ConflictError


async def _inspect(image: str) -> str | None:
    """Return the immutable installed identity without downloading an image."""
    code, timed_out, output = await run_container(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        "",
        10,
        cleanup=False,
    )
    identity = output.strip()
    if timed_out:
        raise ConflictError("Docker image inspection timed out.")
    return identity if code == 0 and identity.startswith("sha256:") else None


async def _build(settings: BuildConfig, image: str, dockerfile: Path) -> str:
    """Serialize first-use provisioning across workers sharing the build root."""
    lock_root = settings.AIAE_BUILD_ROOT / ".image-locks"
    lock_root.mkdir(parents=True, exist_ok=True)
    lock_path = lock_root / (hashlib.sha256(image.encode()).hexdigest() + ".lock")
    async with asyncio.timeout(settings.AIAE_BUILD_IMAGE_BUILD_TIMEOUT_SECONDS):
        with lock_path.open("a") as lock:
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    await asyncio.sleep(0.1)
            # Another worker may have built it while we waited for the lock.
            if identity := await _inspect(image):
                return identity
            code, timed_out, _ = await run_container(
                [
                    "docker",
                    "build",
                    "--tag",
                    image,
                    "--file",
                    str(dockerfile),
                    str(dockerfile.parent),
                ],
                "",
                settings.AIAE_BUILD_IMAGE_BUILD_TIMEOUT_SECONDS,
                cleanup=False,
            )
            if timed_out:
                raise TimeoutError
            if code != 0:
                raise ConflictError(
                    f"Automatic image build failed for {image} (exit {code}). "
                    "Check the configured Dockerfile, dependencies and Docker access."
                )
            if identity := await _inspect(image):
                return identity
            raise ConflictError("Docker completed the build but the image is missing.")


async def image_identity(settings: BuildConfig, image: str | None = None) -> str:
    """Reuse installed images; build missing ones only from configured recipes."""
    image = image or settings.AIAE_BUILD_IMAGE
    try:
        if identity := await _inspect(image):
            return identity
        if not settings.AIAE_BUILD_AUTO_BUILD_IMAGES:
            raise ConflictError(
                "Install the build image or enable automatic image builds."
            )
        dockerfile = settings.AIAE_BUILD_IMAGE_DOCKERFILES.get(image)
        if dockerfile is None:
            raise ConflictError(
                f"Missing image {image}: configure an operator-owned Dockerfile "
                "in AIAE_BUILD_IMAGE_DOCKERFILES or install the image."
            )
        dockerfile = dockerfile.resolve()
        if not dockerfile.is_file():
            raise ConflictError(f"The configured Dockerfile for {image} is missing.")
        code, timed_out, _ = await run_container(
            ["docker", "info", "--format", "{{.ID}}"], "", 10, cleanup=False
        )
        if code != 0 or timed_out:
            raise ConflictError("Start Docker before building the application.")
        return await _build(settings, image, dockerfile)
    except TimeoutError as error:
        raise ConflictError(
            "Automatic image build timed out; no checks were run."
        ) from error
    except OSError as error:
        raise ConflictError(
            "The isolated build runner or image recipe is unavailable."
        ) from error
