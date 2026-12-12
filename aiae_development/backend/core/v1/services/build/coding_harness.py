"""Run provisioned developer commands in a warm, disposable coding workspace.

This trusted controller receives no acceptance implementation or host credentials.
Files supplied by the host are authoritative; command-side source edits are rejected.
"""

import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from contextlib import ExitStack, suppress
from fnmatch import fnmatchcase
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, time_ns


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
    old = json.loads(manifest.read_text()) if manifest.exists() else []
    current = [f["path"] for f in payload["files"]]
    for path in set(old) - set(current):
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
        if not path.exists() or path.read_text() != file["content"]:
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
        ("command", index, profile["commands"][index]) for index in payload["commands"]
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
        actions.append(("diagnostic", offset, command))
    if any(command["stage"] == "test" for _, _, command in actions):
        # Setup may seed the application. Preserve those records across retries
        # while discarding test writes, including writes from a failed suite.
        seed_data = work / "data"
        if seed_data.is_symlink():
            raise RuntimeError("Developer data directory cannot be a symlink")
        test_data = resources.enter_context(TemporaryDirectory(dir=work))
        shutil.copytree(seed_data, test_data, dirs_exist_ok=True, symlinks=True)
        environment["AIAE_DATA_DIR"] = test_data
    for kind, index, command in actions:
        if command["stage"] == "acceptance":
            raise RuntimeError("Acceptance commands belong to independent verification")
        if quality_failure and command["stage"] not in {"lint", "typecheck"}:
            break
        argv = command["argv"]
        for placeholder, value in values.items():
            argv = [arg.replace(placeholder, value) for arg in argv]
        cwd = (project / command["cwd"]).resolve()
        if not cwd.is_relative_to(project.resolve()):
            raise RuntimeError("Command cwd escaped the candidate")
        start = perf_counter()
        command_started_ns = time_ns()
        # New commands have their own process group. The host removes the whole
        # disposable container on timeout, output overflow, cancellation or failure.
        with subprocess.Popen(
            argv, cwd=cwd, env=environment, start_new_session=True
        ) as process:
            try:
                code = process.wait()
            finally:
                # Do not let an old preview/test server survive into the next edit.
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
        print(
            ("AIAE_CODING_COMMAND=" if kind == "command" else "AIAE_CODING_DIAGNOSTIC=")
            + json.dumps(
                {
                    "index" if kind == "command" else "offset": index,
                    "stage": command["stage"],
                    "exit_code": code,
                    "latency_ms": int((perf_counter() - start) * 1000),
                }
            ),
            flush=True,
        )
        if code:
            if command["stage"] in {"lint", "typecheck"}:
                # Collect independent quality failures in one coding turn, keeping
                # build/test behind the quality gate and every failure observable.
                quality_failure = quality_failure or code
                continue
            if command["stage"] == "test":
                for diagnostic in test_failure_diagnostics(profile, command_started_ns):
                    print(
                        "AIAE_CODING_TEST_FAILURE=" + json.dumps(diagnostic), flush=True
                    )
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
