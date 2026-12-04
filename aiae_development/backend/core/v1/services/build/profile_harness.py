"""Run provisioned toolchain commands in a writable, disposable container volume.

This trusted Python controller does not prescribe the application's language. It
executes configured tools directly, then emits bounded native JUnit test evidence.
"""

import ast
import base64
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from urllib.parse import urlsplit


def visual_review(project: Path, environment: dict[str, str], runtime: str) -> None:
    """Capture matching entry viewports in the offline browser runtime."""
    if runtime == "react-fastapi":
        command = [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.fastapi_application:create_application",
            "--factory",
            "--host",
            "127.0.0.1",
            "--port",
            "8000",
        ]
    elif runtime == "python-browser":
        command = [sys.executable, "app.py"]
    else:
        raise ValueError("This runtime has no provisioned browser entrypoint.")
    url = "http://127.0.0.1:8000"
    prototype = Path("/project/prototype.html").as_uri()
    with TemporaryDirectory(dir="/work", prefix="visual-") as data:
        server = subprocess.Popen(
            command,
            cwd=project,
            env=environment | {"AIAE_DATA_DIR": data},
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(30):
                if server.poll() is not None:
                    raise RuntimeError("Application stopped before visual review.")
                try:
                    with socket.create_connection(("127.0.0.1", 8000), timeout=0.1):
                        break
                except OSError:
                    sleep(0.1)
            else:
                raise RuntimeError("Application was unavailable for visual review.")
            capture_visual(url, prototype)
        finally:
            server.kill()
            server.wait()


def capture_visual(url: str, prototype: str) -> None:
    """Capture the approved prototype and live application at matching widths."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        pairs = []
        for width, height in ((1200, 800), (390, 844)):
            viewport = {"width": width, "height": height}
            pair = dict(viewport)
            for subject, address in (
                ("prototype", prototype),
                ("application", url),
            ):
                page = browser.new_page(viewport=viewport)
                response = page.goto(address, timeout=3500)
                if response is None or not response.ok:
                    raise RuntimeError("A visual review entry view could not load.")
                if page.evaluate("document.contentType") != "text/html":
                    raise RuntimeError("Visual review requires HTML entry views.")
                if subject == "application":
                    if not page.url.startswith(url + "/"):
                        raise RuntimeError("The app left its local review boundary.")
                    pair["application_path"] = urlsplit(page.url).path
                image = page.screenshot(
                    type="jpeg", quality=48, animations="disabled", timeout=4000
                )
                if len(image) > 65_000:
                    raise RuntimeError("Visual review image exceeds its limit.")
                pair[subject] = base64.b64encode(image).decode("ascii")
                page.context.close()
            pairs.append(pair)
        browser.close()
    print(json.dumps(pairs), flush=True)


def main() -> None:
    """Execute only the requested environment or check phase as a non-root user."""
    phase = sys.argv[1]
    if phase == "idle":
        sleep(3600)
        return
    if phase == "verify_imports":
        check_verifier_imports(Path("/verification"))
        return
    if phase == "visual_verify":
        with TemporaryDirectory(dir="/tmp") as home:
            os.environ["HOME"] = home
            capture_visual("http://127.0.0.1:8000", Path("/prototype.html").as_uri())
        return
    work = Path("/work")
    profile = json.loads(Path("/runtime.json").read_text())
    project = work / "project"
    isolated = bool(profile.get("acceptance_server"))
    if phase == "verify":
        run_verifier(profile, sys.argv[2:])
        return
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
    environment.pop("AIAE_ISOLATED_ACCEPTANCE", None)
    if phase == "visual":
        visual_review(project, environment, profile["id"])
        return
    if phase == "serve":
        data_directory = work / "acceptance-data"
        data_directory.mkdir(exist_ok=True)
        environment["AIAE_DATA_DIR"] = str(data_directory)
        environment["AIAE_ISOLATED_ACCEPTANCE"] = "1"
        argv = profile["acceptance_server"]
        os.chdir(project)
        os.execvpe(argv[0], argv, environment)
    code = 0
    static_failed = False
    for command in profile["commands"]:
        if (command["stage"] in {"setup", "install"}) != (phase == "setup"):
            continue
        if isolated and command["stage"] == "acceptance":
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
    else:
        if isolated and phase == "probe":
            code = 0
    if phase in {"checks", "probe", "task"}:
        emit_reports(work / "reports", "developer", profile["developer_reports"])
        if not isolated:
            emit_reports(work / "reports", "acceptance", profile["acceptance_reports"])
    sys.exit(code)


def emit_reports(directory: Path, kind: str, filenames: list[str]) -> None:
    """Emit bounded native report bytes from one phase's output directory."""
    for filename in filenames:
        path = directory / filename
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


def check_verifier_imports(root: Path) -> None:
    """Resolve unconditional imports in the pinned image without running tests."""
    files = sorted(root.rglob("*.py"))
    local_modules = {path.stem for path in files}
    local_modules.update(
        part for path in files for part in path.relative_to(root).parts[:-1]
    )
    available = {}
    missing = {}
    for path in files:
        imports = set()
        for node in ast.parse(path.read_bytes(), filename=str(path)).body:
            if isinstance(node, ast.Import):
                imports.update(alias.name.partition(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                imports.add(node.module.partition(".")[0])
        for module in sorted(imports - local_modules):
            if module not in available:
                available[module] = (
                    module in sys.modules
                    or importlib.util.find_spec(module) is not None
                )
            if not available[module]:
                missing.setdefault(path.relative_to(root).as_posix(), []).append(module)
    if missing:
        print("AIAE_VERIFIER_MISSING_IMPORTS=" + json.dumps(missing), flush=True)
        sys.exit(3)


def run_verifier(profile: dict, selected: list[str]) -> None:
    """Use immutable tools and QA files in a container with only loopback access."""
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", 8000), timeout=0.1):
                break
        except OSError:
            sleep(0.1)
    else:
        raise RuntimeError("The candidate HTTP server did not start.")
    root = Path("/tmp/qa")
    reports = root / "reports"
    reports.mkdir(parents=True)
    environment = os.environ | {
        "HOME": str(root),
        "AIAE_ACCEPTANCE_URL": "http://127.0.0.1:8000",
        "AIAE_VERIFICATION_DIR": "/verification",
        "AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR": "/developer-reports",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "CI": "true",
    }
    if jwt_secret := profile.get("environment", {}).get("JWT_SECRET"):
        environment["AIAE_ACCEPTANCE_JWT_SECRET"] = jwt_secret
    for setting in (
        "RESET_TOKEN_TTL_SECONDS",
        "VERIFICATION_TOKEN_TTL_SECONDS",
        "SESSION_TTL_SECONDS",
    ):
        if lifetime := profile.get("environment", {}).get(setting):
            environment[f"AIAE_ACCEPTANCE_{setting}"] = lifetime
    code = 0
    acceptance_report = str(reports / profile["acceptance_reports"][0])
    for command in profile["commands"]:
        if command["stage"] != "acceptance":
            continue
        args = command["argv"][3:]
        if selected:
            names = profile.get("acceptance_filter_joiner", " or ").join(selected)
            args.extend(
                argument.replace("${TEST_NAMES}", names)
                for argument in profile.get("acceptance_filter_args", [])
            )
        argv = [
            arg.replace("${VERIFICATION}", "/verification")
            .replace("${ACCEPTANCE_REPORT}", acceptance_report)
            .replace("${WORK}", str(root))
            for arg in args
        ]
        with subprocess.Popen(
            [sys.executable, "-I", "-m", "pytest", *argv],
            cwd="/verification",
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        ) as process:
            assert process.stdout is not None
            while line := process.stdout.readline(8192):
                # Only file collection emits evidence records.
                sys.stdout.buffer.write(b"QA: " + line)
                sys.stdout.buffer.flush()
            code = process.wait() or code
    print(flush=True)
    emit_reports(reports, "acceptance", profile["acceptance_reports"])
    sys.exit(code)


if __name__ == "__main__":
    main()
