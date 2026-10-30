"""Validated repository paths and bounded Git commands.

These helpers reject paths outside the allowed repository and execute Git commands with
bounded output. Command failures are translated into stable domain errors for callers.
"""

import asyncio
import os
from pathlib import Path, PurePosixPath

from utils.v1.errors import BadRequestError, ConflictError


def _inside(path: Path, root: Path) -> bool:
    """Check that module remains inside the repository root."""
    return path == root or root in path.parents


def checked_relative_path(value: str) -> str:
    """Validate and return the repository path for relative path."""
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "." in path.parts
        or value.startswith("-")
        or "\\" in value
        or "\x00" in value
        or any(ord(character) < 32 for character in value)
        or any(part in {".git", ".env"} for part in path.parts)
    ):
        raise BadRequestError("Invalid repository path.")
    return path.as_posix()


async def git(
    *args: str, cwd: Path, timeout: int = 30, output_limit: int = 1_000_000
) -> str:
    """Run the controlled Git operation for module."""
    process = await asyncio.create_subprocess_exec(
        "git",
        *args,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError as error:
        process.kill()
        await process.communicate()
        raise ConflictError("Git command timed out.") from error
    if len(stdout) > output_limit or len(stderr) > 4096:
        raise ConflictError("Git output exceeded the configured limit.")
    if process.returncode:
        raise ConflictError(
            f"Git command failed: {stderr.decode(errors='replace')[:500]}"
        )
    return stdout.decode(errors="replace").strip()
