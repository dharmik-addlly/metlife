"""Execute repository-declared checks under the approved runtime policy.

Record command outcomes separately from model quality assessments.
"""
import asyncio
import os
import signal
from contextlib import suppress
from pathlib import Path

from core.v1.services.code_change.repository_utils import _inside, _read_limited
from core.v1.services.code_change.verification import test_report
from model.api.v1.code_verification import CodeCheckProfile
from utils.v1.errors import ConflictError


async def execute_check(
    profile: CodeCheckProfile, worktree: Path, report: Path
) -> dict:
    """Capture outcomes and terminate child processes on timeout or cancellation."""
    report.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if report.exists():
        raise ConflictError("Test evidence path must be unique for this execution.")
    argv = [token.replace("${REPORT}", str(report)) for token in profile.argv]
    environment = {
        key: value
        for key, value in os.environ.items()
        if key in {"PATH", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT"}
    }
    environment.update(
        CI="true",
        NO_COLOR="1",
        GIT_TERMINAL_PROMPT="0",
        npm_config_offline="true",
        PYTHONDONTWRITEBYTECODE="1",
    )
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            cwd=worktree,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=environment,
            start_new_session=True,
        )
    except OSError as error:
        return {
            "status": "not_run",
            "exit_code": None,
            "stdout": "",
            "stderr": str(error),
            "argv": argv,
            "output_truncated": False,
        }
    assert process.stdout is not None and process.stderr is not None
    tasks = [
        asyncio.create_task(_read_limited(process.stdout, 2_000_000)),
        asyncio.create_task(_read_limited(process.stderr, 2_000_000)),
        asyncio.create_task(process.wait()),
    ]
    stdout, stderr, status, limited = b"", b"", "failed", False
    try:
        stdout, stderr, _ = await asyncio.wait_for(asyncio.gather(*tasks), timeout=120)
        status = "passed" if process.returncode == 0 else "failed"
    except TimeoutError:
        status, stderr = "timeout", b"Project check exceeded 120 seconds."
    except ConflictError as error:
        limited = True
        stderr = str(error).encode()
    finally:
        for task in tasks:
            task.cancel()
        # Clean up descendants even when their parent has already exited.
        with suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
        await asyncio.gather(*tasks, return_exceptions=True)
    details = {
        "argv": argv,
        "status": status,
        "exit_code": process.returncode,
        "stdout": bounded_log(stdout),
        "stderr": bounded_log(stderr),
        "output_truncated": limited or len(stdout) > 6000 or len(stderr) > 6000,
        "kind": profile.kind,
        "profile_argv": profile.argv,
    }
    if profile.kind == "test":
        try:
            if not _inside(report.resolve(), report.parent.resolve()):
                raise ValueError("Test report escaped its evidence directory.")
            details["test_report"] = test_report(report)
        except Exception as error:
            details.update(status="failed", report_error=str(error)[:1000])
    return details


def bounded_log(raw: bytes) -> str:
    """Keep both command startup and final error messages within the evidence budget."""
    selected = (
        raw if len(raw) <= 6000 else raw[:2900] + b"\n[output cropped]\n" + raw[-3000:]
    )
    return selected.decode(errors="replace")
