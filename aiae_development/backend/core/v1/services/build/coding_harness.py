"""Run provisioned developer commands in a warm, disposable coding workspace.

This trusted controller receives no acceptance implementation or host credentials.
Files supplied by the host are authoritative; command-side source edits are rejected.
"""

import hashlib
import json
import os
import re
import runpy
import shutil
import signal
import subprocess
import sys
from contextlib import ExitStack, suppress
from fnmatch import fnmatchcase
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter, time_ns
from typing import BinaryIO

if __package__:
    from .profile_harness import (
        _check_groups,
        _frontend_install,
        _parallel_developer_tests,
        _run_group,
        _venv_setup,
    )
else:
    # The isolated interpreter mounts the trusted controller outside the project.
    controller = runpy.run_path("/profile_harness.py")
    _check_groups = controller["_check_groups"]
    _run_group = controller["_run_group"]
    _venv_setup = controller["_venv_setup"]
    _frontend_install = controller["_frontend_install"]
    _parallel_developer_tests = controller["_parallel_developer_tests"]


def test_failure_diagnostics(
    profile: dict, started_ns: int, root: Path = Path("/work/reports")
) -> list[dict]:
    """Read fresh bounded developer failure text without expanding untrusted XML."""
    if root.is_symlink():
        return []
    results = []
    for name in profile.get("developer_reports", []):
        path = root / name
        if (
            path.is_symlink()
            or not path.resolve().is_relative_to(root.resolve())
            or not path.is_file()
            or path.stat().st_mtime_ns < started_ns
        ):
            continue
        with path.open("rb") as stream:
            raw = stream.read(120001)
        if len(raw) > 120000:
            results.append(
                {"report": name, "detail": "Developer report exceeds diagnostic limit."}
            )
            continue
        failures = re.findall(
            r"<(?:failure|error)\b[^>]*(?:/>|>[\s\S]*?</(?:failure|error)>)",
            raw.decode("utf-8", errors="replace"),
        )
        if failures:
            results.append(
                {"report": name, "failures": [item[:3000] for item in failures[:4]]}
            )
    return results


def main() -> None:
    """Synchronize source and run only operator-approved command indices."""
    with ExitStack() as resources:
        run_batch(resources)


def run_batch(resources: ExitStack) -> None:
    """Keep test data local to one command batch in the warm container."""
    payload = json.loads(Path(sys.argv[1]).read_text())
    profile = json.loads(Path("/runtime.json").read_text())
    work, project = Path("/work"), Path("/work/project")
    if project.is_symlink():
        raise RuntimeError("Candidate directory cannot be a symlink")
    project.mkdir(exist_ok=True)
    for folder in ("reports", "home", "data"):
        (work / folder).mkdir(exist_ok=True)
    manifest = work / "source-manifest.json"
    raw_old = json.loads(manifest.read_text()) if manifest.exists() else {}
    old = (
        raw_old
        if isinstance(raw_old, dict)
        else {name: "" for name in raw_old}
    )
    current: dict[str, str] = {}
    for file in payload["files"]:
        digest = hashlib.sha256(file["content"].encode("utf-8")).hexdigest()
        current[file["path"]] = digest
    for path in old.keys() - current.keys():
        target = project / path
        if not target.resolve().is_relative_to(project.resolve()):
            raise RuntimeError("Invalid previous source manifest")
        if target.is_file() or target.is_symlink():
            target.unlink()
    for file in payload["files"]:
        path = project / file["path"]
        # Generated commands may have left symlinks; never follow them on resync.
        for parent in reversed(path.parents):
            if parent in (project, work, Path("/")):
                continue
            if parent.is_symlink():
                raise RuntimeError("Command created a symlink in a source parent")
        if path.is_symlink():
            path.unlink()
        path.parent.mkdir(parents=True, exist_ok=True)
        unchanged = (
            path.exists()
            and old.get(file["path"]) == current[file["path"]]
            and old.get(file["path"]) != ""
        )
        if not unchanged and (not path.exists() or path.read_text() != file["content"]):
            path.write_text(file["content"])
        path.chmod(0o755 if file["executable"] else 0o644)
    manifest.write_text(json.dumps(current))
    values = {
        "${PROJECT}": str(project),
        "${WORK}": str(work),
        "${DEVELOPER_REPORT}": "/work/reports/" + profile["developer_reports"][0],
    }
    configured = profile.get("environment", {}).copy()
    for placeholder, value in values.items():
        configured = {k: v.replace(placeholder, value) for k, v in configured.items()}
    environment = (
        os.environ
        | configured
        | {
            "HOME": "/work/home",
            "AIAE_PROJECT_DIR": str(project),
            "AIAE_DATA_DIR": "/work/data",
            "AIAE_DEVELOPER_REPORT": values["${DEVELOPER_REPORT}"],
            "PYTHONDONTWRITEBYTECODE": "1",
            "CI": "true",
        }
    )
    before = {
        f["path"]: hashlib.sha256(f["content"].encode()).hexdigest()
        for f in payload["files"]
    }
    code = 0
    quality_failure = 0
    actions = [
        {**profile["commands"][index], "index": index} for index in payload["commands"]
    ]
    for offset, command in enumerate(payload.get("diagnostics", [])):
        if (
            not profile.get("allow_project_commands")
            or command["stage"] in {"setup", "install", "acceptance"}
            or not any(
                fnmatchcase(command["argv"][0], pattern)
                for pattern in profile.get("allowed_executables", [])
            )
        ):
            raise RuntimeError(
                "Diagnostic command is outside the provisioned tool policy"
            )
        actions.append({**command, "offset": offset})
    parallel = not payload.get("diagnostics")
    parallel_tests = parallel and _parallel_developer_tests(profile)
    test_data = {}
    if any(command["stage"] == "test" for command in actions):
        # Setup may seed the application. Preserve those records across retries
        # while discarding test writes, including writes from a failed suite.
        seed_data = work / "data"
        if seed_data.is_symlink():
            raise RuntimeError("Developer data directory cannot be a symlink")
        # Each concurrent suite gets its own copy of the setup data.
        lanes = {command["cwd"] for command in actions if command["stage"] == "test"}
        for lane in lanes if parallel_tests else {"."}:
            directory = resources.enter_context(TemporaryDirectory(dir=work))
            shutil.copytree(seed_data, directory, dirs_exist_ok=True, symlinks=True)
            test_data[lane] = directory

    def execute(command: dict, output: BinaryIO | None = None) -> int:
        """Keep each command's diagnostic text with its own receipt."""
        if command["stage"] == "acceptance":
            raise RuntimeError("Acceptance commands belong to independent verification")
        argv = command["argv"]
        for placeholder, value in values.items():
            argv = [arg.replace(placeholder, value) for arg in argv]
        cwd = (project / command["cwd"]).resolve()
        if not cwd.is_relative_to(project.resolve()):
            raise RuntimeError("Command cwd escaped the candidate")
        # Only the initial provisioning batch can copy the image's pinned
        # dependencies. A later explicit setup must preserve the warm venv.
        if profile["id"] == "react-fastapi" and not old:
            if command["stage"] == "setup":
                argv = _venv_setup(argv, project)
            elif command["stage"] == "install" and command["cwd"] == "frontend":
                argv = _frontend_install(argv, cwd)
        command_env = environment
        if command["stage"] == "test":
            lane = command["cwd"] if parallel_tests else "."
            command_env = environment | {"AIAE_DATA_DIR": test_data[lane]}
        start = perf_counter()
        command_started_ns = time_ns()
        # New commands have their own process group. The host removes the whole
        # disposable container on timeout, output overflow, cancellation or failure.
        with subprocess.Popen(
            argv,
            cwd=cwd,
            env=command_env,
            start_new_session=True,
            stdout=output,
            stderr=subprocess.STDOUT if output else None,
        ) as process:
            try:
                code = process.wait()
            finally:
                # Do not let an old preview/test server survive into the next edit.
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
        receipt = (
            "AIAE_CODING_COMMAND=" if "index" in command else "AIAE_CODING_DIAGNOSTIC="
        ) + json.dumps(
            {
                **(
                    {"index": command["index"]}
                    if "index" in command
                    else {"offset": command["offset"]}
                ),
                "stage": command["stage"],
                "exit_code": code,
                "latency_ms": int((perf_counter() - start) * 1000),
            }
        )
        if output is None:
            print(receipt, flush=True)
        else:
            output.write(("\n" + receipt + "\n").encode())
        if code and command["stage"] == "test" and not parallel_tests:
            for diagnostic in test_failure_diagnostics(profile, command_started_ns):
                print("AIAE_CODING_TEST_FAILURE=" + json.dumps(diagnostic), flush=True)
        return code

    # Only provisioned commands may overlap. Ad hoc diagnostics retain their
    # requested order, even when they are labelled as static checks.
    for group in _check_groups(
        actions,
        parallel and profile.get("parallel_static_checks", False),
        parallel_installs=parallel and profile.get("parallel_installs", False),
        parallel_tests=parallel_tests,
    ):
        stage = group[0]["stage"]
        batch_start_ns = time_ns()
        if quality_failure and stage not in {"lint", "typecheck"}:
            break
        if len(group) == 1:
            results = [execute(group[0])]
        else:
            with ExitStack() as buffers:
                outputs = {
                    item["index"]: buffers.enter_context(TemporaryFile(dir=work))
                    for item in group
                }
                results = _run_group(
                    group,
                    lambda item, outputs=outputs: execute(item, outputs[item["index"]]),
                )
                for output in outputs.values():
                    output.seek(0)
                    shutil.copyfileobj(output, sys.stdout.buffer)
                sys.stdout.buffer.flush()
        code = next((result for result in results if result), 0)
        if code and stage == "test" and parallel_tests:
            for diagnostic in test_failure_diagnostics(profile, batch_start_ns):
                print("AIAE_CODING_TEST_FAILURE=" + json.dumps(diagnostic), flush=True)
        if code and stage in {"lint", "typecheck"}:
            quality_failure = quality_failure or code
        elif code:
            break
    changed = []
    for path, digest in before.items():
        file = project / path
        if (
            file.is_symlink()
            or not file.is_file()
            or hashlib.sha256(file.read_bytes()).hexdigest() != digest
        ):
            changed.append(path)
    if changed:
        print(
            "Command-side edits rejected; submit anchored patches: "
            + json.dumps(changed),
            flush=True,
        )
        raise SystemExit(1)
    raise SystemExit(quality_failure or code)


if __name__ == "__main__":
    main()
