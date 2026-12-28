"""Run operator-approved repository checks inside a disposable Docker container.

The source worktree is mounted read-only; an in-container copy receives any writes.
If Docker or the configured local image is unavailable, checks fail closed.
"""

import base64
import json
import os
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.build.container_process import run_container
from core.v1.services.build.image_provisioning import _inspect
from core.v1.services.code_change.repository_utils import _inside
from core.v1.services.code_change.sandbox_pool import (
    choose_context,
    installed,
    remote_check,
)
from core.v1.services.code_change.verification import test_report
from model.api.v1.code_verification import CodeCheckProfile
from utils.v1.errors import ConflictError


async def execute_check(
    profile: CodeCheckProfile, worktree: Path, report: Path
) -> dict:
    """Return executed results; unavailable isolation never falls back to the host."""
    settings = CodeChangeConfig()
    image = settings.AIAE_CODE_CHECK_IMAGE
    context = choose_context(getattr(settings, "AIAE_CODE_DOCKER_CONTEXTS", []))
    if not image:
        raise ConflictError(
            "Provision AIAE_CODE_CHECK_IMAGE before running code checks."
        )
    try:
        image_id = await installed(context, image) if context else await _inspect(image)
    except OSError as error:
        raise ConflictError(
            "Docker is unavailable for isolated code checks."
        ) from error
    if image_id is None:
        raise ConflictError("The provisioned code-check image is unavailable.")
    user_id, group_id = os.getuid(), os.getgid()
    if user_id == 0:
        raise ConflictError("Run isolated code checks as an unprivileged worker user.")
    report.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if report.exists():
        raise ConflictError("Test evidence path must be unique for this execution.")
    name = "aiae-code-check-" + uuid4().hex
    command = [
        "docker",
        "run",
        "--rm",
        "--init",
        "--name",
        name,
        "--pull=never",
        "--network=none",
        "--read-only",
        "--memory=2g",
        "--cpus=1",
        "--pids-limit=128",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        f"--user={user_id}:{group_id}",
        f"--tmpfs=/work:rw,exec,nosuid,nodev,uid={user_id},gid={group_id},size=1073741824",
        f"--tmpfs=/tmp:rw,nosuid,nodev,uid={user_id},gid={group_id},size=268435456",
        "--mount",
        f"type=bind,source={worktree.resolve()},target=/project,readonly",
        "--mount",
        f"type=bind,source={Path(__file__).with_name('check_sandbox.py').resolve()},target=/check_sandbox.py,readonly",
        image_id,
        "python3",
        "-I",
        "/check_sandbox.py",
        base64.b64encode(json.dumps(profile.argv).encode()).decode(),
    ]
    try:
        if context:
            docker_code, timed_out, output = await remote_check(
                context, worktree, command, name
            )
        else:
            docker_code, timed_out, output = await run_container(command, name, 120)
    except OSError as error:
        docker_code, timed_out, output = 1, False, str(error)
    result = None
    if not timed_out and docker_code == 0:
        for line in output.splitlines():
            if line.startswith("AIAE_SANDBOX_RESULT="):
                with suppress(ValueError):
                    result = json.loads(line.partition("=")[2])
    if not isinstance(result, dict):
        return {
            "status": "timeout" if timed_out else "not_run",
            "exit_code": None,
            "stdout": "",
            "stderr": output[-6000:],
            "argv": profile.argv,
            "output_truncated": len(output) > 6000,
            "sandbox_image_id": image_id,
        }
    stdout, stdout_limited = result["stdout"]
    stderr, stderr_limited = result["stderr"]
    exit_code = result["exit_code"]
    details = {
        "status": "passed"
        if exit_code == 0
        else "not_run"
        if exit_code is None
        else "failed",
        "exit_code": exit_code,
        "stdout": stdout,
        "stderr": stderr,
        "argv": [
            part.replace("${REPORT}", "/work/report.xml") for part in profile.argv
        ],
        "output_truncated": stdout_limited or stderr_limited,
        "kind": profile.kind,
        "profile_argv": profile.argv,
        "docker_context": context,
        "sandbox_image_id": image_id,
    }
    if profile.kind == "test":
        try:
            encoded = result.get("report")
            if encoded is not None:
                report.write_bytes(base64.b64decode(encoded, validate=True))
            if not _inside(report.resolve(), report.parent.resolve()):
                raise ValueError("Test report escaped its evidence directory.")
            details["test_report"] = test_report(report)
        except Exception as error:
            details.update(status="failed", report_error=str(error)[:1000])
    return details
