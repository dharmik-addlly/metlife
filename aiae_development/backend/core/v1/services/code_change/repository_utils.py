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
    """Run a bounded Git command and return its decoded output."""
    return (
        (await git_bytes(*args, cwd=cwd, timeout=timeout, output_limit=output_limit))
        .decode(errors="replace")
        .strip()
    )


async def _read_limited(stream: asyncio.StreamReader, limit: int) -> bytes:
    """Stop reading as soon as a subprocess exceeds its byte budget."""
    chunks = []
    size = 0
    while chunk := await stream.read(min(65_536, limit + 1 - size)):
        size += len(chunk)
        if size > limit:
            raise ConflictError("Command output exceeded the configured limit.")
        chunks.append(chunk)
    return b"".join(chunks)


async def git_bytes(
    *args: str,
    cwd: Path,
    timeout: float = 30,
    output_limit: int = 1_000_000,
    success_codes: tuple[int, ...] = (0,),
    input_data: bytes | None = None,
    environment: dict[str, str] | None = None,
) -> bytes:
    """Execute native Git without a shell, bounding time and both output streams."""
    try:
        process = await asyncio.create_subprocess_exec(
            "git",
            "--literal-pathspecs",
            *args,
            cwd=cwd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.PIPE if input_data is not None else None,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", **(environment or {})},
        )
    except FileNotFoundError as error:
        raise ConflictError(
            "Native Git is required in the AIAE worker image; "
            "a Python Git package is unnecessary."
        ) from error
    assert process.stdout is not None and process.stderr is not None
    tasks = [
        asyncio.create_task(_read_limited(process.stdout, output_limit)),
        asyncio.create_task(_read_limited(process.stderr, 4096)),
        asyncio.create_task(process.wait()),
    ]

    async def send_input() -> None:
        """Write bounded Git input without exposing it through command arguments."""
        if process.stdin is not None:
            process.stdin.write(input_data)
            await process.stdin.drain()
            process.stdin.close()

    if input_data is not None:
        tasks.append(asyncio.create_task(send_input()))
    try:
        results = await asyncio.wait_for(asyncio.gather(*tasks), timeout)
        stdout, stderr = results[:2]
    except TimeoutError as error:
        raise ConflictError("Git command timed out.") from error
    finally:
        for task in tasks:
            task.cancel()
        if process.returncode is None:
            process.kill()
        await process.wait()
        await asyncio.gather(*tasks, return_exceptions=True)
    if process.returncode not in success_codes:
        raise ConflictError(
            f"Git command failed: {stderr.decode(errors='replace')[:500]}"
        )
    return stdout
