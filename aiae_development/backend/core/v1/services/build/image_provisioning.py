"""Build missing images from operator-owned recipes, then pin execution identity.

First-use provisioning is bounded and serialized across workers sharing a build root.
Generated application source cannot choose or replace host-side provisioning recipes.
"""

import asyncio
import fcntl
import hashlib
import logging
from pathlib import Path
from time import monotonic

from config.v1.build_config import BuildConfig
from core.v1.services.build.container_process import (
    image_inspections,
    run_container,
    sanitized_output_tail,
)
from utils.v1.errors import ConflictError

logger = logging.getLogger(__name__)

_INSPECT_CACHE: dict[str, tuple[str, float]] = {}
_INSPECT_CACHE_TTL_SECONDS = 60.0


async def _inspect(image: str, *, force: bool = False) -> str | None:
    """Return the installed identity, caching only immutable digest references."""
    cacheable = "@sha256:" in image
    if cacheable and not force:
        cached = _INSPECT_CACHE.get(image)
        if cached is not None and monotonic() < cached[1]:
            return cached[0]
    code, timed_out, output = await run_container(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image],
        "",
        10,
        cleanup=False,
    )
    identity = output.strip()
    if timed_out:
        raise ConflictError("Docker image inspection timed out.")
    if code == 0 and identity.startswith("sha256:"):
        if cacheable:
            if len(_INSPECT_CACHE) >= 128:
                _INSPECT_CACHE.pop(next(iter(_INSPECT_CACHE)))
            _INSPECT_CACHE[image] = (identity, monotonic() + _INSPECT_CACHE_TTL_SECONDS)
        return identity
    _INSPECT_CACHE.pop(image, None)
    return None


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
            if identity := await _inspect(image, force=True):
                return identity
            code, timed_out, output = await run_container(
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
            tail = sanitized_output_tail(output, limit=500)
            if timed_out:
                logger.warning(
                    "Automatic image build timed out for %s (%ss)%s",
                    image,
                    settings.AIAE_BUILD_IMAGE_BUILD_TIMEOUT_SECONDS,
                    f": {tail}" if tail else "",
                )
                raise TimeoutError
            if code != 0:
                logger.warning(
                    "Automatic image build failed for %s (exit %s)%s",
                    image,
                    code,
                    f": {tail}" if tail else "",
                )
                detail = f" Details: {tail}" if tail else ""
                raise ConflictError(
                    f"Automatic image build failed for {image} (exit {code}). "
                    "Check the configured Dockerfile, dependencies and Docker access."
                    f"{detail}"
                )
            if identity := await _inspect(image, force=True):
                return identity
            raise ConflictError("Docker completed the build but the image is missing.")


async def _installed(image: str) -> str | None:
    """Share overlapping lookups only. Always recheck mutable tags on later calls."""
    pending = image_inspections.get()
    if pending is None:
        return await _inspect(image)
    task = pending.get(image)
    if task is None or task.done():
        task = asyncio.create_task(_inspect(image))
        pending[image] = task

        def release(done: asyncio.Task[str | None]) -> None:
            """Release the reference even if all waiting callers cancelled."""
            if pending.get(image) is done:
                pending.pop(image)
            if not done.cancelled():
                done.exception()

        task.add_done_callback(release)
    return await asyncio.shield(task)


async def image_identity(settings: BuildConfig, image: str) -> str:
    """Reuse installed images; build missing ones only from configured recipes."""
    try:
        if identity := await _installed(image):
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
        code, timed_out, info_output = await run_container(
            ["docker", "info", "--format", "{{.ID}}"], "", 10, cleanup=False
        )
        if code != 0 or timed_out:
            tail = sanitized_output_tail(info_output, limit=300)
            logger.warning(
                "Docker availability check failed (exit %s, timeout=%s)%s",
                code,
                timed_out,
                f": {tail}" if tail else "",
            )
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
