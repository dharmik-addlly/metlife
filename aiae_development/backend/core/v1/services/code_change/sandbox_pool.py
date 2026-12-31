"""Dispatch checks through operator-provisioned Docker contexts without host mounts.

Remote jobs receive bounded regular files and never depend on the API host filesystem.
"""

import itertools
import re
import tarfile
import tempfile
from pathlib import Path
from time import monotonic
from typing import BinaryIO

from core.v1.services.build.container_process import _disk_io, run_container
from core.v1.services.code_change.repository_search import context_path
from utils.v1.errors import ConflictError

_SEQUENCE = itertools.count()
_IMAGE_CACHE: dict[tuple[str, str], tuple[str, float]] = {}
_IMAGE_CACHE_TTL_SECONDS = 60.0


def choose_context(contexts: list[str]) -> str | None:
    """Rotate checks across a bounded list with no user-controlled daemon flags."""
    if not contexts:
        return None
    if any(
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", name) for name in contexts
    ):
        raise ConflictError("Invalid Docker context registration.")
    return contexts[next(_SEQUENCE) % len(contexts)]


async def installed(context: str, image: str) -> str | None:
    """Resolve the provisioned image; cache only immutable digest references."""
    cacheable = "@sha256:" in image
    cache_key = (context, image)
    if cacheable:
        cached = _IMAGE_CACHE.get(cache_key)
        if cached is not None and monotonic() < cached[1]:
            return cached[0]
    code, timeout, text = await run_container(
        [
            "docker",
            "--context",
            context,
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            image,
        ],
        "",
        10,
        cleanup=False,
    )
    identity = text.strip()
    if code or timeout or not re.fullmatch(r"sha256:[a-f0-9]{64}", identity):
        _IMAGE_CACHE.pop(cache_key, None)
        return None
    if cacheable:
        if len(_IMAGE_CACHE) >= 128:
            _IMAGE_CACHE.pop(next(iter(_IMAGE_CACHE)))
        _IMAGE_CACHE[cache_key] = (identity, monotonic() + _IMAGE_CACHE_TTL_SECONDS)
    return identity


def _snapshot(root: Path, stream: BinaryIO) -> None:
    """Pack only regular, eligible files and reject incomplete or unsafe snapshots."""
    total = 0
    count = 0
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for path in root.rglob("*"):
            rel = path.relative_to(root)
            if ".git" in rel.parts:
                continue
            if path.is_symlink() or path.resolve() != root.resolve() / rel:
                raise ConflictError("Remote execution cannot include symbolic links.")
            if path.is_dir():
                continue
            if not path.is_file():
                raise ConflictError("Unexpected file in remote snapshot.")
            count += 1
            total += path.stat().st_size
            if count > 50000 or total > 256 * 1024 * 1024:
                raise ConflictError("Remote source exceeds transport limits.")
            name = context_path(rel.as_posix())
            with path.open("rb") as data:
                header = tarfile.TarInfo(name)
                header.size = path.stat().st_size
                header.mode = path.stat().st_mode & 0o777
                archive.addfile(header, data)
    stream.seek(0)


async def remote_check(
    context: str, root: Path, command: list[str], name: str
) -> tuple[int, bool, str]:
    """Stream one isolated snapshot without requiring a shared network filesystem."""
    runner = Path(__file__).with_name("check_sandbox.py").read_text()
    prefix = command[2 : command.index("--mount")]
    python_index = command.index("python3")
    invocation = [
        "docker",
        "--context",
        context,
        "run",
        "-i",
        *prefix,
        command[python_index - 1],
        "python3",
        "-I",
        "-c",
        runner,
        command[-1],
        "--snapshot",
    ]
    with tempfile.TemporaryFile() as stream:
        await _disk_io(_snapshot, root, stream)
        return await run_container(invocation, name, 120, stdin=stream)
