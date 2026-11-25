"""Run provisioned toolchain commands in a writable, disposable container volume.

This trusted Python controller does not prescribe the application's language. It
executes configured tools directly, then emits bounded native JUnit test evidence.
"""

import base64
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from time import perf_counter, sleep


def main() -> None:
    """Execute only the requested environment or check phase as a non-root user."""
    phase = sys.argv[1]
    if phase == "idle":
        sleep(3600)
        return
    work = Path("/work")
    profile = json.loads(Path("/runtime.json").read_text())
    project = work / "project"
    if phase == "setup":
        shutil.copytree("/project", project)
        for folder in ("reports", "data", "home"):
            (work / folder).mkdir()
    values = {
        "${PROJECT}": str(project),
        "${WORK}": str(work),
        "${VERIFICATION}": "/verification",
        "${DEVELOPER_REPORT}": "/work/reports/" + profile["developer_reports"][0],
        "${ACCEPTANCE_REPORT}": "/work/reports/" + profile["acceptance_reports"][0],
    }
    configured = profile.get("environment", {}).copy()
    for placeholder, value in values.items():
        configured = {
            key: item.replace(placeholder, value) for key, item in configured.items()
        }
    environment = (
        os.environ
        | configured
        | {
            "HOME": "/work/home",
            "AIAE_PROJECT_DIR": str(project),
            "AIAE_VERIFICATION_DIR": "/verification",
            "AIAE_DATA_DIR": "/work/data",
            "AIAE_DEVELOPER_REPORT": values["${DEVELOPER_REPORT}"],
            "AIAE_ACCEPTANCE_REPORT": values["${ACCEPTANCE_REPORT}"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "CI": "true",
        }
    )
    code = 0
    static_failed = False
    for command in profile["commands"]:
        if (command["stage"] in {"setup", "install"}) != (phase == "setup"):
            continue
        if static_failed and command["stage"] not in {"lint", "typecheck"}:
            break
        argv = command["argv"]
        if phase in {"probe", "task"} and command["stage"] == "acceptance":
            selected = profile.get("acceptance_filter_joiner", " or ").join(
                sys.argv[2:]
            )
            argv = [
                *argv,
                *[
                    argument.replace("${TEST_NAMES}", selected)
                    for argument in profile.get("acceptance_filter_args", [])
                ],
            ]
        for placeholder, value in values.items():
            argv = [argument.replace(placeholder, value) for argument in argv]
        directory = (project / command["cwd"]).resolve()
        if not directory.is_relative_to(project.resolve()):
            raise RuntimeError("Command cwd escaped the disposable project.")
        started = perf_counter()
        print("Running " + command["stage"] + ": " + json.dumps(argv), flush=True)
        result = subprocess.run(argv, cwd=directory, env=environment, check=False)
        print(
            "AIAE_STEP_RESULT="
            + json.dumps(
                {
                    "stage": command["stage"],
                    "argv": argv,
                    "cwd": command["cwd"],
                    "exit_code": result.returncode,
                    "latency_ms": int((perf_counter() - started) * 1000),
                }
            ),
            flush=True,
        )
        if result.returncode:
            code = result.returncode
            # A semantic control may introduce an unused import or style warning.
            # Keep its lint failure in evidence, but let the unchanged acceptance
            # assertions execute. Only their mapped failures prove sensitivity.
            static_failed |= command["stage"] == "typecheck" or (
                command["stage"] == "lint" and phase != "probe"
            )
            if command["stage"] not in {"lint", "typecheck"} and not (
                phase == "probe" and command["stage"] == "test"
            ):
                break
    if phase in {"checks", "probe", "task"}:
        for kind in ("developer", "acceptance"):
            for filename in profile[kind + "_reports"]:
                path = work / "reports" / filename
                if not path.is_file():
                    continue
                with path.open("rb") as report:
                    raw = report.read(120_001)
                if len(raw) > 120_000:
                    raise RuntimeError("JUnit report exceeds the evidence limit.")
                print(
                    "AIAE_NATIVE_REPORT="
                    + json.dumps(
                        {
                            "kind": kind,
                            "path": filename,
                            "content": base64.b64encode(raw).decode(),
                        }
                    ),
                    flush=True,
                )
    sys.exit(code)


if __name__ == "__main__":
    main()
