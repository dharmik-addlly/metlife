"""Collect bounded Docker output and remove containers on every exit path.

Both legacy and configured toolchains use the same timeout and cancellation handling.
No generated command ever executes in the backend's host process environment.
"""

import asyncio
import re
from collections.abc import Awaitable, Callable
from contextlib import suppress
from contextvars import ContextVar
from functools import wraps
from typing import BinaryIO

check_slots: ContextVar[asyncio.Semaphore | None] = ContextVar(
    "check_slots", default=None
)
image_inspections: ContextVar[dict[str, asyncio.Task[str | None]] | None] = ContextVar(
    "image_inspections", default=None
)


def bounded_check[**P, T](
    check: Callable[P, Awaitable[T]],
) -> Callable[P, Awaitable[T]]:
    """Share sandbox capacity across all workflow lanes in one worker."""

    @wraps(check)
    async def run(*args: P.args, **kwargs: P.kwargs) -> T:
        """Hold one permit through cleanup, including exceptional exits."""
        slots = check_slots.get()
        if slots is None:
            return await check(*args, **kwargs)
        async with slots:
            return await check(*args, **kwargs)

    return run


async def _disk_io[T](fn: Callable[..., T], *args: object) -> T:
    """Drain writes on cancellation before the task directory can be removed."""
    task = asyncio.create_task(asyncio.to_thread(fn, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


async def remove_container(name: str, *, context: str | None = None) -> None:
    """Remove a whole disposable container after success, failure or cancellation."""
    process = await asyncio.create_subprocess_exec(
        "docker",
        *(["--context", context] if context else []),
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


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(authorization|bearer|token|password|passwd|secret|api[_-]?key|"
    r"client[_-]?secret|private[_-]?key)\b(\s*[:=]\s*|\s+)(['\"]?)([^\s'\",;]+)\3"
)
_KNOWN_TOKEN = re.compile(
    r"\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,}|"
    r"AIza[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9_-]{16,})\b"
)


def sanitized_output_tail(output: str, *, limit: int = 600) -> str:
    """Return a bounded, secret-redacted tail of container output for diagnostics."""
    cleaned = _ANSI_ESCAPE.sub("", output or "")
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    if not lines:
        return ""
    tail = "\n".join(lines[-12:])
    tail = _KNOWN_TOKEN.sub("[redacted]", tail)
    tail = _SECRET_ASSIGNMENT.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}[redacted]{m.group(3)}", tail
    )
    if len(tail) > limit:
        tail = "…" + tail[-(limit - 1) :]
    return tail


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
        scoped = command[:2] == ["docker", "--context"]
        args = command[3:] if scoped else command[1:]
        # Attached Docker runs using --rm clean themselves on normal completion.
        removed = (
            command[0] == "docker"
            and process.returncode == 0
            and not timed_out
            and not overflow
            and (args[:2] == ["run", "--rm"] or args[:3] == ["run", "-i", "--rm"])
        )
        if cleanup and not removed:
            if scoped:
                await asyncio.shield(remove_container(name, context=command[2]))
            else:
                await asyncio.shield(remove_container(name))
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.wait()
    log = output.decode("utf-8", errors="replace")
    if overflow:
        log += "\nExecution output exceeded the evidence limit.\n"
    return process.returncode if not overflow else 1, timed_out, log
