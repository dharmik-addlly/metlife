"""Collect bounded Docker output and remove containers on every exit path.

Both legacy and configured toolchains use the same timeout and cancellation handling.
No generated command ever executes in the backend's host process environment.
"""

import asyncio
from contextlib import suppress
from typing import BinaryIO


async def remove_container(name: str) -> None:
    """Remove a whole disposable container after success, failure or cancellation."""
    process = await asyncio.create_subprocess_exec(
        "docker",
        "rm",
        "-f",
        name,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        await asyncio.wait_for(process.wait(), timeout=10)
    except TimeoutError:
        process.kill()
        await process.wait()


async def run_container(
    command: list[str],
    name: str,
    timeout: float,
    *,
    cleanup: bool = True,
    stdin: BinaryIO | None = None,
) -> tuple[int, bool, str]:
    """Return actual exit code, timeout and output under one bounded policy."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=stdin,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        start_new_session=True,
    )
    output = bytearray()
    timed_out = False
    overflow = False
    try:
        async with asyncio.timeout(timeout):
            assert process.stdout is not None
            while chunk := await process.stdout.read(8192):
                output.extend(chunk)
                if len(output) > 400_000:
                    output = output[:400_000]
                    overflow = True
                    break
            else:
                await process.wait()
    except TimeoutError:
        timed_out = True
    finally:
        if cleanup:
            await asyncio.shield(remove_container(name))
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()
    log = output.decode("utf-8", errors="replace")
    if overflow:
        log += "\nExecution output exceeded the evidence limit.\n"
    return process.returncode if not overflow else 1, timed_out, log
