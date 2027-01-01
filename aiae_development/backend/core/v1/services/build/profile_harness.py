"""Run provisioned toolchain commands in a writable, disposable container volume.

This trusted Python controller does not prescribe the application's language. It
executes configured tools directly, then emits bounded native JUnit test evidence.
"""

from __future__ import annotations

import ast
import base64
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, suppress
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from time import perf_counter, sleep, time
from typing import TYPE_CHECKING
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

if TYPE_CHECKING:
    from collections.abc import Callable, Generator, Iterator
    from email.message import Message
    from typing import IO

    from playwright.sync_api import Browser, BrowserContext, BrowserType, Page

ACCEPTANCE_CONTROL_PORT = 8001
APP_STARTUP_SECONDS = 20
# Business cycles can span several months. Session expiry stays independent.
MAX_BUSINESS_CLOCK_DAYS = 366
MAX_SESSION_CLOCK_DAYS = 31
ACCEPTANCE_ADMIN_KEYS = (
    "AIAE_ACCEPTANCE_ADMIN_EMAIL",
    "AIAE_ACCEPTANCE_ADMIN_PASSWORD",
)
# Preserve each verifier's original JUnit bytes across the two groups.
SPLIT_REPORTS = {
    "verify": "acceptance.xml",
    "verify_secondary": "acceptance-2.xml",
    "verify_affected": "affected.xml",
    "verify_affected_secondary": "affected-2.xml",
}


def wait_for_application(
    port: int,
    *,
    process: subprocess.Popen | None = None,
    timeout: float = APP_STARTUP_SECONDS,
) -> None:
    """Return as soon as the candidate listens, or report an exit or timeout."""
    deadline = perf_counter() + timeout
    while perf_counter() < deadline:
        if process is not None and (code := process.poll()) is not None:
            raise RuntimeError(
                f"Candidate HTTP server exited during startup (exit {code})."
            )
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError:
            sleep(0.025)
    raise RuntimeError(f"The candidate HTTP server did not start within {timeout:g}s.")


def start_acceptance_application(
    command: list[str], *, secrets: tuple[str, ...]
) -> None:
    """Wait for the detached server and surface its startup error before QA."""
    with TemporaryFile() as log:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            wait_for_application(8000, process=process)
        except RuntimeError:
            if process.poll() is None:
                process.kill()
                process.wait()
            length = log.seek(0, os.SEEK_END)
            log.seek(max(0, length - 8192))
            details = log.read(8192).decode("utf-8", errors="replace")
            for secret in secrets:
                if secret:
                    details = details.replace(secret, "[redacted]")
            details = "\n".join(
                "[parameters: redacted]" if line.startswith("[parameters:") else line
                for line in details.splitlines()
            )
            print("Candidate startup output:\n" + details, flush=True)
            raise


def _inspect_rows(path: Path, table: str, columns: list[str]) -> list[dict]:
    """Read only named columns from an explicitly selected application table."""
    if not table or not columns or table.lower().startswith("sqlite_"):
        raise ValueError("Supply an application table and at least one column.")

    def quote(name: str) -> str:
        """Escape a verified SQLite identifier for use in an inspection query."""
        return '"' + name.replace('"', '""') + '"'

    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=1)
    ) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (table,)
        ).fetchone():
            raise ValueError("The acceptance table does not exist.")
        known = {
            row[0]
            for row in db.execute("SELECT name FROM pragma_table_info(?)", (table,))
        }
        if set(columns) - known:
            raise ValueError(
                "An acceptance column does not exist in the selected table."
            )
        db.row_factory = sqlite3.Row
        fields = ", ".join(quote(name) for name in columns)
        return [
            dict(row)
            for row in db.execute(f"SELECT {fields} FROM {quote(table)} LIMIT 100")
        ]


def _write_clock_offset(path: Path, seconds: int) -> None:
    """Publish the offset atomically while the application scheduler is running."""
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary_path = Path(directory) / "offset"
        temporary_path.write_text(str(seconds))
        temporary_path.replace(path)


def _advance_clock(query: str, offset: int, max_days: int) -> int:
    """Validate an advance before changing either isolated test clock."""
    requested = parse_qs(query, keep_blank_values=True).get("seconds", [])
    if len(requested) != 1:
        raise ValueError("Supply one integer seconds value.")
    seconds = int(requested[0])
    if seconds <= 0 or offset + seconds > max_days * 86400:
        raise ValueError(f"Total clock advance must be within {max_days} days.")
    return offset + seconds


def _history_name(value: object) -> str:
    """Pass a symbolic fixture name only, never a path, record payload or command."""
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}", value):
        raise ValueError("Expected a simple historical fixture name.")
    return value


def serve_controlled_application(
    command: list[str],
    project: Path,
    environment: dict[str, str],
    data_directory: Path,
    *,
    app_port: int = 8000,
    control_port: int = ACCEPTANCE_CONTROL_PORT,
) -> None:
    """Expose process, storage and clock fixtures only in disposable acceptance QA."""
    data_directory = data_directory.resolve()
    clock_path = data_directory / ".business-clock-offset"
    session_path = data_directory / ".session-clock"
    environment = {
        **environment,
        "AIAE_ACCEPTANCE_CLOCK_FILE": str(clock_path),
        "AIAE_ACCEPTANCE_SESSION_CLOCK_FILE": str(session_path),
    }
    clock_offset = 0
    session_start = None
    session_offset = 0
    server_process = None
    storage_lock = None
    generation = 0

    environment.pop("AIAE_ACCEPTANCE_HISTORY", None)

    def start(history: str | None = None, *, between_polls: bool = False) -> None:
        """Launch the test application and wait for its port to accept connections."""
        nonlocal server_process, generation
        startup = (
            environment
            if history is None
            else {**environment, "AIAE_ACCEPTANCE_HISTORY": history}
        )
        if between_polls:
            # A manual action can race an automatic poll after a clock advance.
            # Use the documented interval for this process only.
            startup = {**startup, "SCHEDULER_POLL_INTERVAL_SECONDS": "3600"}
        server_process = subprocess.Popen(
            command, cwd=project, env=startup, start_new_session=True
        )
        wait_for_application(app_port, process=server_process)
        generation += 1

    def stop() -> None:
        """Terminate the test process group and force exit only if shutdown stalls."""
        if server_process is not None and server_process.poll() is None:
            try:
                os.killpg(server_process.pid, signal.SIGTERM)
            except ProcessLookupError:
                return
            try:
                server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(server_process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    return
                server_process.wait()

    class Control(BaseHTTPRequestHandler):
        """Handle process, storage and business clock controls in the test runner."""

        def log_message(self, format: str, *args: object) -> None:
            """Keep control requests out of the application test logs."""

        def do_GET(self) -> None:
            """Handle read requests through the shared control dispatcher."""
            self.respond()

        def do_POST(self) -> None:
            """Handle restart and storage actions through the control dispatcher."""
            self.respond()

        def respond(self) -> None:
            """Run the requested fixture action and return its JSON result or error."""
            nonlocal clock_offset, session_start, session_offset, storage_lock
            try:
                url = urlsplit(self.path)
                if self.command == "POST" and url.path in {"/restart", "/reset"}:
                    history = None
                    between_polls = url.query == "between_polls=1"
                    if url.query:
                        if (
                            url.path != "/reset"
                            or environment.get("AIAE_ISOLATED_ACCEPTANCE") != "1"
                            or not (between_polls or url.query.startswith("history="))
                        ):
                            raise ValueError("A fixture requires an isolated reset.")
                        if not between_polls:
                            history = _history_name(url.query.removeprefix("history="))
                    if storage_lock is not None:
                        raise ValueError("Release the storage lock before restart.")
                    clean_initial_reset = (
                        url.path == "/reset"
                        and generation == 1
                        and not url.query
                        and clock_offset == 0
                        and session_start is None
                        and session_offset == 0
                        and server_process is not None
                        and server_process.poll() is None
                        and [p.name for p in data_directory.iterdir()]
                        == [clock_path.name]
                        and clock_path.read_text(encoding="utf-8").strip() == "0"
                    )
                    if not clean_initial_reset:
                        stop()
                        if url.path == "/reset":
                            shutil.rmtree(data_directory)
                            data_directory.mkdir()
                            _write_clock_offset(clock_path, 0)
                            clock_offset = 0
                            session_start = None
                            session_offset = 0
                        start(history, between_polls=between_polls)
                    result = {"generation": generation, "ready": True}
                elif self.command == "POST" and url.path == "/clock/advance":
                    next_offset = _advance_clock(
                        url.query, clock_offset, MAX_BUSINESS_CLOCK_DAYS
                    )
                    _write_clock_offset(clock_path, next_offset)
                    clock_offset = next_offset
                    result = {"offset_seconds": clock_offset}
                elif self.command == "POST" and url.path == "/session-clock/freeze":
                    if session_start is None:
                        epoch = int(time())
                        _write_clock_offset(session_path, epoch)
                        session_start = epoch
                    result = {"unix_seconds": session_start + session_offset}
                elif self.command == "POST" and url.path == "/session-clock/advance":
                    if session_start is None:
                        raise ValueError("Freeze the session clock before advancing.")
                    next_offset = _advance_clock(
                        url.query, session_offset, MAX_SESSION_CLOCK_DAYS
                    )
                    _write_clock_offset(session_path, session_start + next_offset)
                    session_offset = next_offset
                    result = {"unix_seconds": session_start + session_offset}
                elif self.command == "POST" and url.path == "/storage/unlock":
                    if storage_lock is not None:
                        storage_lock.rollback()
                        storage_lock.close()
                        storage_lock = None
                    result = {"locked": False}
                elif url.path in {"/storage", "/storage/lock"}:
                    params = parse_qs(url.query)
                    filename = params.get("file", [""])[0]
                    path = (data_directory / filename).resolve()
                    if (
                        not filename
                        or Path(filename).is_absolute()
                        or not path.is_relative_to(data_directory)
                    ):
                        raise ValueError(
                            "A relative acceptance database file is required."
                        )
                    if not path.is_file():
                        raise ValueError(
                            "The configured database has not been created."
                        )
                    if self.command == "POST" and url.path == "/storage/lock":
                        if storage_lock is not None:
                            raise ValueError("Storage is already locked.")
                        connection = sqlite3.connect(
                            path.as_uri() + "?mode=rw", uri=True, timeout=1
                        )
                        try:
                            connection.execute("BEGIN EXCLUSIVE")
                        except sqlite3.Error:
                            connection.close()
                            raise
                        storage_lock = connection
                        result = {"locked": True}
                    elif self.command == "GET" and url.path == "/storage":
                        result = {
                            "rows": _inspect_rows(
                                path,
                                params.get("table", [""])[0],
                                params.get("column", []),
                            )
                        }
                    else:
                        raise ValueError("Unsupported control operation.")
                else:
                    raise ValueError("Unsupported control operation.")
                payload = json.dumps(result).encode()
                self.send_response(200)
            except (
                ValueError,
                RuntimeError,
                OSError,
                sqlite3.Error,
                TypeError,
            ) as error:
                payload = json.dumps({"error": str(error)}).encode()
                self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    # One request at a time: a storage lock spans requests, never threads.
    control = HTTPServer(("127.0.0.1", control_port), Control)
    try:
        _write_clock_offset(clock_path, clock_offset)
        start()
        control.serve_forever()
    finally:
        control.server_close()
        if storage_lock is not None:
            storage_lock.close()
        stop()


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
            wait_for_application(8000, process=server)
            capture_visual(url, prototype)
        finally:
            server.kill()
            server.wait()


def launch_review_browser(chromium: BrowserType) -> Browser:
    """Retry a native Chromium startup crash once, before loading either page."""
    args = ["--no-sandbox", "--disable-dev-shm-usage"]
    try:
        return chromium.launch(args=args)
    except Exception as error:
        if "signal=SIGSEGV" not in str(error):
            raise
    return chromium.launch(args=args)


def capture_visual(url: str, prototype: str) -> None:
    """Capture the approved prototype and live application at matching widths."""
    from playwright.sync_api import sync_playwright

    cache_file = Path("/prototype-visuals.json")
    cached_proto: dict[str, str] = {}
    if cache_file.is_file():
        with suppress(OSError, ValueError):
            raw = json.loads(cache_file.read_text())
            if isinstance(raw, dict):
                cached_proto = raw
    with sync_playwright() as playwright:
        browser = launch_review_browser(playwright.chromium)
        pairs = []
        for width, height in ((1200, 800), (390, 844)):
            viewport = {"width": width, "height": height}
            pair = dict(viewport)
            size_key = f"{width}x{height}"
            if isinstance(cached_proto.get(size_key), str):
                pair["prototype"] = cached_proto[size_key]
                subjects: tuple[tuple[str, str], ...] = (("application", url),)
            else:
                subjects = (("prototype", prototype), ("application", url))
            for subject, address in subjects:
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
                image = capture_review_image(page, f"{subject} at {width}×{height}")
                pair[subject] = base64.b64encode(image).decode("ascii")
                page.context.close()
            pairs.append(pair)
        browser.close()
    print(json.dumps(pairs), flush=True)


def capture_review_image(page: Page, label: str) -> bytes:
    """Keep the viewport and try more compression within one capture budget."""
    deadline = perf_counter() + 4
    for quality in (48, 36, 24, 12, 4):
        remaining_ms = int((deadline - perf_counter()) * 1000)
        if remaining_ms <= 0:
            break
        image = page.screenshot(
            type="jpeg", quality=quality, animations="disabled", timeout=remaining_ms
        )
        if len(image) <= 65_000:
            return image
    raise RuntimeError(f"Visual review image for {label} exceeds 65,000 bytes.")


def assert_passed_developer_result(report: str, name: str) -> None:
    """Require one unambiguous passing JUnit entry from the runner-owned report."""
    path = Path(os.environ["AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR"]) / "results.json"
    rows = json.loads(path.read_bytes())
    selector, params_start, params = name.partition("[")
    qualifier, separator, test_name = selector.rpartition("::")
    module, *classes = qualifier.split("::")
    if module.endswith(".py"):
        module = module.removesuffix(".py").replace("/", ".")
    classname = ".".join((module, *classes))
    qualified = bool(separator and test_name) and all(
        part.isidentifier() for part in classname.split(".")
    )
    matches = [
        row
        for row in rows
        if row["report"] == report
        and (
            row["name"] == name
            or qualified
            and row.get("classname") == classname
            and row["name"] == test_name + params_start + params
        )
    ]
    if not name or not report or len(matches) != 1 or matches[0]["passed"] is not True:
        raise AssertionError(
            f"Expected one passing developer test {name!r} in {report!r}."
        )


def acceptance_argv(
    profile: dict,
    argv: list[str],
    selected: list[str],
    *,
    isolated: bool,
    negative_control: bool = False,
    priority_cases: tuple[str, ...] = (),
) -> list[str]:
    """Keep custom selectors and bind the built-in pytest filter to exact names."""
    if isolated:
        # Override any profile default, including saved profiles with --maxfail=1.
        # Probes need every selected result. Normal runs preserve the first failure.
        argv = [*argv, "--maxfail=0" if negative_control else "--maxfail=1"]
    filters = profile.get("acceptance_filter_args", [])
    joiner = profile.get("acceptance_filter_joiner", " or ")
    priority = (
        ["--aiae-priority-cases", json.dumps(priority_cases)]
        if isolated and priority_cases and not negative_control
        else []
    )
    if (
        selected
        and argv[1:3] == ["-m", "pytest"]
        and (filters == ["-k", "${TEST_NAMES}"] and joiner == " or ")
    ):
        # pytest -k also selects longer names and parent keywords.
        return [
            *([sys.executable, "-I"] if isolated else [argv[0]]),
            "/profile_harness.py",
            "pytest" if isolated else "task_pytest",
            *priority,
            "--aiae-exact-cases",
            json.dumps(selected),
            *argv[3:],
        ]
    if isolated:
        argv = [
            sys.executable,
            "-I",
            "/profile_harness.py",
            "pytest",
            *priority,
            *argv[3:],
        ]
    if selected:
        names = joiner.join(selected)
        return [*argv, *(arg.replace("${TEST_NAMES}", names) for arg in filters)]
    return argv


class SetupRedirectHandler(HTTPRedirectHandler):
    """Keep the response status attributable to the requested setup operation."""

    def redirect_request(
        self,
        _req: Request,
        _fp: IO[bytes],
        _code: int,
        _msg: str,
        _headers: Message,
        _newurl: str,
    ) -> None:
        """Keep redirects visible as setup responses instead of following them."""


def require_http_setup(
    request: Request,
    expected_status: int,
    *,
    step: str,
    expected_fields: dict | None = None,
) -> dict | None:
    """Execute a prerequisite on the isolated application and verify its outcome."""
    # A generated display label can contain fixture data. Redact it before
    # logging, while still running every URL, status and response assertion.
    if not isinstance(step, str) or not re.fullmatch(r"[A-Za-z0-9 _-]{1,64}", step):
        step = "prerequisite"
    label = f"Acceptance setup [{step}]"
    if not 200 <= expected_status <= 299:
        raise AssertionError(f"{label}: expected a successful setup status.")
    application = urlsplit(os.environ.get("AIAE_ACCEPTANCE_URL", ""))
    target = urlsplit(request.full_url)
    if application.scheme not in {"http", "https"} or (
        target.scheme,
        target.netloc,
    ) != (application.scheme, application.netloc):
        raise AssertionError(f"{label}: request must use the isolated application URL.")
    try:
        opener = build_opener(ProxyHandler({}), SetupRedirectHandler())
        with opener.open(request, timeout=10) as response:
            if response.status != expected_status:
                raise AssertionError(
                    f"{label}: expected HTTP {expected_status}, "
                    f"observed HTTP {response.status}."
                )
            if expected_fields is None:
                return None
            payload = json.load(response)
    except HTTPError as error:
        error.close()
        raise AssertionError(
            f"{label}: expected HTTP {expected_status}, observed HTTP {error.code}."
        ) from None
    except URLError, TimeoutError:
        raise AssertionError(f"{label}: request did not complete.") from None
    except ValueError:
        raise AssertionError(f"{label}: expected a JSON response object.") from None
    if not isinstance(payload, dict):
        raise AssertionError(f"{label}: expected a JSON response object.")
    missing = [
        field
        for field, value in expected_fields.items()
        if field not in payload or payload[field] != value
    ]
    if missing:
        fields = ", ".join(
            field if re.fullmatch(r"[A-Za-z0-9_.-]{1,48}", field) else "<field>"
            for field in missing
        )
        raise AssertionError(
            f"{label}: response did not establish required fields: {fields}."
        )
    return payload


def _parallel_developer_tests(profile: dict) -> bool:
    """Only the provisioned pytest and Vitest suites have separate reports."""
    return (
        profile["id"] == "react-fastapi"
        and profile.get("parallel_static_checks", False)
        and profile.get("build_cpus", 1) >= 2
        and profile["developer_reports"] == ["backend.xml", "frontend.xml"]
    )


def _check_groups(
    commands: list[dict],
    parallel: bool,
    *,
    parallel_installs: bool = False,
    parallel_tests: bool = False,
) -> Iterator[list[dict]]:
    """Keep install before static/test phases and maximize safe stage parallelism."""
    segment: list[dict] = []

    def flush(items: list[dict]) -> Iterator[list[dict]]:
        """Keep static checks, builds and tests in order with safe stage parallelism."""
        static = [c for c in items if c["stage"] in {"lint", "typecheck"}]
        tests = [c for c in items if c["stage"] == "test"]
        others = [c for c in items if c["stage"] not in {"lint", "typecheck", "test"}]
        if parallel and len(static) > 1:
            yield static
        else:
            for item in static:
                yield [item]
        for item in others:
            yield [item]
        if parallel_tests and tests:
            remaining = list(tests)
            while remaining:
                batch: list[dict] = []
                deferred: list[dict] = []
                cwds: set[str] = set()
                for item in remaining:
                    if item["cwd"] not in cwds:
                        batch.append(item)
                        cwds.add(item["cwd"])
                    else:
                        deferred.append(item)
                yield batch
                remaining = deferred
        else:
            for item in tests:
                yield [item]

    installs: list[dict] = []
    for command in commands:
        # Finish all developer test lanes before acceptance consumes their
        # reports. A failing probe still needs the developer evidence.
        if command["stage"] in {"build", "acceptance"}:
            if installs:
                if parallel_installs:
                    remaining = list(installs)
                    while remaining:
                        batch: list[dict] = []
                        deferred: list[dict] = []
                        cwds: set[str] = set()
                        for item in remaining:
                            if item["cwd"] not in cwds:
                                batch.append(item)
                                cwds.add(item["cwd"])
                            else:
                                deferred.append(item)
                        yield batch
                        remaining = deferred
                else:
                    for item in installs:
                        yield [item]
                installs = []
            if segment:
                yield from flush(segment)
                segment = []
            yield [command]
            continue
        if command["stage"] == "install":
            if segment:
                yield from flush(segment)
                segment = []
            installs.append(command)
            continue
        if installs:
            if parallel_installs:
                remaining = list(installs)
                while remaining:
                    batch: list[dict] = []
                    deferred: list[dict] = []
                    cwds: set[str] = set()
                    for item in remaining:
                        if item["cwd"] not in cwds:
                            batch.append(item)
                            cwds.add(item["cwd"])
                        else:
                            deferred.append(item)
                    yield batch
                    remaining = deferred
            else:
                for item in installs:
                    yield [item]
            installs = []
        segment.append(command)
    if installs:
        if parallel_installs:
            remaining = list(installs)
            while remaining:
                batch = []
                deferred = []
                cwds = set()
                for item in remaining:
                    if item["cwd"] not in cwds:
                        batch.append(item)
                        cwds.add(item["cwd"])
                    else:
                        deferred.append(item)
                yield batch
                remaining = deferred
        else:
            for item in installs:
                yield [item]
    if segment:
        yield from flush(segment)


def _run_group(group: list[dict], execute: Callable[[dict], int]) -> list[int]:
    """Serialize checks within a directory and report outcomes in plan order."""
    lanes: dict[str, list[int]] = {}
    for index, command in enumerate(group):
        lanes.setdefault(command["cwd"], []).append(index)
    if len(lanes) == 1:
        return [execute(command) for command in group]
    results = [0] * len(group)

    def run_lane(indices: list[int]) -> None:
        """Execute the assigned commands in order within one parallel lane."""
        for index in indices:
            results[index] = execute(group[index])

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_lane, lanes.values()))
    return results


def _enable_workbook_verification(wheels: Path) -> None:
    """Expose only the pinned, pure-Python spreadsheet tools in the QA image."""
    # The verifier runs under python -I outside the application's venv.
    # Import checks and pytest must see the same immutable tooling.
    packages = (
        wheels / "openpyxl-3.1.5-py2.py3-none-any.whl",
        wheels / "et_xmlfile-2.0.0-py3-none-any.whl",
    )
    if all(package.is_file() for package in packages):
        sys.path.extend(str(p) for p in packages if str(p) not in sys.path)


def _reset_url(
    control: str | None, markers: list, between_polls: list | None = None
) -> str | None:
    """Resolve the isolated startup selector before touching the test store."""
    if between_polls:
        if (
            not control
            or markers
            or len(between_polls) != 1
            or between_polls[0].args
            or between_polls[0].kwargs
        ):
            raise ValueError("Expected a single isolated aiae_between_polls marker.")
        return control + "/reset?between_polls=1"
    if not markers:
        return control + "/reset" if control else None
    if (
        not control
        or len(markers) != 1
        or len(markers[0].args) != 1
        or markers[0].kwargs
    ):
        raise ValueError("Expected one isolated aiae_history(name) marker.")
    return control + "/reset?history=" + _history_name(markers[0].args[0])


def _run_pytest(phase: str) -> None:
    """Register the isolated runner and select the requested acceptance cases."""
    import pytest

    class IsolatedApplication:
        """Provide the optional application reset fixture to the test runner."""

        @pytest.hookimpl(wrapper=True)
        def pytest_make_collect_report(
            self, collector: pytest.Collector
        ) -> Generator[None, pytest.CollectReport, pytest.CollectReport]:
            """Resolve a sibling conftest only while collecting its test file."""
            # In importlib mode pytest registers each partition's helpers
            # under a qualified name. Never add QA directories to sys.path.
            if not isinstance(collector, pytest.Module):
                return (yield)
            helper = collector.path.with_name("conftest.py")
            local = collector.config.pluginmanager.get_plugin(str(helper))
            if local is None or getattr(local, "__file__", None) != str(helper):
                return (yield)
            previous = sys.modules.get("conftest")
            sys.modules["conftest"] = local
            try:
                return (yield)
            finally:
                if previous is None:
                    sys.modules.pop("conftest", None)
                else:
                    sys.modules["conftest"] = previous

        @pytest.fixture
        def assert_developer_result(self) -> Callable[[str, str], None]:
            """Supply a source-bound assertion for a named developer result."""
            return assert_passed_developer_result

        @pytest.fixture(scope="session")
        def _aiae_chromium(self) -> Iterator[Browser]:
            """Launch only for browser cases, once in this isolated verifier."""
            from playwright.sync_api import sync_playwright

            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(
                    headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"]
                )
                try:
                    yield browser
                finally:
                    browser.close()

        @pytest.fixture
        def aiae_browser_context(
            self, _aiae_chromium: Browser, isolated_application: None
        ) -> Iterator[BrowserContext]:
            """Use fresh storage, cookies and pages after each application reset."""
            context = _aiae_chromium.new_context()
            try:
                yield context
            finally:
                context.close()

        @pytest.fixture
        def assert_http_setup(self) -> Callable[..., dict | None]:
            """Keep failed prerequisites distinct from later case assertions."""

            def verify(
                request: Request,
                expected_status: int,
                *,
                step: str,
                expected_fields: dict | None = None,
            ) -> dict | None:
                """Report an unmet HTTP prerequisite as a focused test failure."""
                try:
                    return require_http_setup(
                        request,
                        expected_status,
                        step=step,
                        expected_fields=expected_fields,
                    )
                except AssertionError as error:
                    pytest.fail(str(error), pytrace=False)

            return verify

        def pytest_configure(self, config: pytest.Config) -> None:
            """Declare the optional startup fixture to strict pytest collectors."""
            config.addinivalue_line(
                "markers",
                "aiae_history(name): load approved pre-existing business records",
            )
            config.addinivalue_line(
                "markers",
                "aiae_between_polls: isolate a manual action between scheduler ticks",
            )

        @pytest.fixture(autouse=True)
        def isolated_application(self, request: pytest.FixtureRequest) -> None:
            # Baseline cases are independent, including repeated example data.
            """Reset the app before each case when control is configured."""
            url = _reset_url(
                os.environ.get("AIAE_ACCEPTANCE_CONTROL_URL"),
                list(request.node.iter_markers("aiae_history")),
                list(request.node.iter_markers("aiae_between_polls")),
            )
            if url:
                reset = Request(url, data=b"", method="POST")
                with build_opener(ProxyHandler({})).open(
                    reset, timeout=APP_STARTUP_SECONDS + 10
                ) as response:
                    result = json.load(response)
                if not result.get("ready"):
                    raise RuntimeError("Acceptance application reset failed.")

    args = sys.argv[2:]
    plugins = [IsolatedApplication()] if phase == "pytest" else []
    if phase == "task_pytest":
        # The in-process profile invokes python -m pytest from the project cwd.
        sys.path[0] = os.getcwd()
    priority = {}
    if args[:1] == ["--aiae-priority-cases"]:
        priority = {name: index for index, name in enumerate(json.loads(args[1]))}
        args = args[2:]
    wanted = None
    if args[:1] == ["--aiae-exact-cases"]:
        wanted = set(json.loads(args[1]))
        args = args[2:]
    if wanted is not None or priority:

        class ExactCases:
            """Select approved case names and run known failures first."""

            @pytest.hookimpl(wrapper=True, tryfirst=True)
            def pytest_runtest_protocol(
                self, item: pytest.Item, nextitem: pytest.Item | None
            ) -> Generator[None, bool | None, bool | None]:
                """Finish an affected group before stopping on its first failure."""
                if item.name not in priority:
                    return (yield)
                options = item.config.option
                limit = options.maxfail
                options.maxfail = 0
                try:
                    outcome = yield
                finally:
                    options.maxfail = limit
                if (
                    (nextitem is None or nextitem.name not in priority)
                    and limit
                    and item.session.testsfailed >= limit
                ):
                    item.session.shouldfail = "Affected checks failed."
                return outcome

            def pytest_collection_modifyitems(
                self, config: pytest.Config, items: list[pytest.Item]
            ) -> None:
                """Keep the full selection and reorder only priority cases."""
                if wanted is not None:
                    omitted = [item for item in items if item.name not in wanted]
                    config.hook.pytest_deselected(items=omitted)
                    items[:] = [item for item in items if item.name in wanted]
                if priority:
                    items.sort(key=lambda item: priority.get(item.name, len(priority)))

        plugins.append(ExactCases())
    sys.exit(pytest.main(args, plugins=plugins))


def _venv_setup(
    argv: list[str], project: Path, image: Path = Path("/opt/aiae-fullstack")
) -> list[str]:
    """Copy the image's isolated base packages only for matching runtime pins."""
    if argv != ["python3", "-m", "venv", "/work/venv"]:
        return argv
    seed = image / "base-venv"
    pins = image / "base-pins.txt"
    manifest = project / "backend/requirements.txt"
    if (
        not (seed / "bin/python").is_file()
        or not pins.is_file()
        or not manifest.is_file()
    ):
        return argv
    try:
        base = pins.read_bytes()
    except OSError:
        return argv
    if not base.endswith(b"\n") or not manifest.read_bytes().startswith(base):
        return argv
    # Preserve venv symlinks. The standard offline pip install still processes
    # every project pin and optional dependency in this disposable copy.
    # The server disables bytecode writes. Keep source mtimes so each new
    # process can use the seed's timestamp-validated bytecode.
    return ["cp", "-R", "--preserve=timestamps", str(seed), "/work/venv"]


def _frontend_install(
    argv: list[str], frontend: Path, image: Path = Path("/opt/aiae-fullstack")
) -> list[str]:
    """Reuse the image's offline install only for an identical managed frontend."""
    if argv != [
        "npm",
        "ci",
        "--offline",
        "--ignore-scripts",
        "--cache=/opt/npm-cache",
        "--no-audit",
        "--no-fund",
    ]:
        return argv
    seed = image / "node_modules"
    if not (seed / ".package-lock.json").is_file() or any(
        (frontend / name).exists()
        for name in ("node_modules", ".npmrc", "npm-shrinkwrap.json")
    ):
        return argv
    try:
        for name in ("package.json", "package-lock.json"):
            if (frontend / name).read_bytes() != (image / name).read_bytes():
                return argv
    except OSError:
        return argv
    # Never share a writable Vite cache or generated files between attempts.
    return ["cp", "-R", "--preserve=timestamps", str(seed), "node_modules"]


def _mypy_cache_setup(
    argv: list[str],
    cache_dir: Path = Path("/work/mypy-cache"),
    image: Path = Path("/opt/aiae-fullstack"),
) -> bool:
    """Seed mypy's disposable cache from the immutable image when absent."""
    if not any(arg == "--cache-dir=/work/mypy-cache" for arg in argv):
        return False
    seed = image / "mypy-cache"
    if not seed.is_dir() or cache_dir.exists():
        return False
    try:
        shutil.copytree(seed, cache_dir)
    except OSError:
        return False
    return True


def main() -> None:
    """Execute only the requested environment or check phase as a non-root user."""
    phase = sys.argv[1]
    if phase in {"verify_imports", "pytest"}:
        _enable_workbook_verification(Path("/opt/wheels"))
    if phase in {"pytest", "task_pytest"}:
        return _run_pytest(phase)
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
    if phase == "start_acceptance":
        configured = profile.get("environment", {})
        start_acceptance_application(
            [sys.executable, "-I", __file__, "serve"],
            secrets=tuple(
                configured.get(key, "")
                for key in ("JWT_SECRET", *ACCEPTANCE_ADMIN_KEYS)
            ),
        )
        return
    project = work / "project"
    isolated = bool(profile.get("acceptance_server"))
    if phase in SPLIT_REPORTS or phase == "verify_probe":
        if phase not in {"verify", "verify_probe"}:
            profile["acceptance_reports"] = [SPLIT_REPORTS[phase]]
        args = sys.argv[2:]
        options = {}
        if args[:1] == ["--aiae-priority-cases"]:
            options["priority_cases"] = tuple(json.loads(args[1]))
            args = args[2:]
        run_verifier(profile, args, negative_control=phase == "verify_probe", **options)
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
    environment.pop("AIAE_ACCEPTANCE_HISTORY", None)
    environment.pop("AIAE_ACCEPTANCE_CLOCK_FILE", None)
    environment.pop("AIAE_ACCEPTANCE_SESSION_CLOCK_FILE", None)
    for key in ACCEPTANCE_ADMIN_KEYS:
        environment.pop(key, None)
    if phase == "visual":
        visual_review(project, environment, profile["id"])
        return
    if phase == "serve":
        data_directory = work / "acceptance-data"
        data_directory.mkdir(exist_ok=True)
        environment["AIAE_DATA_DIR"] = str(data_directory)
        environment["AIAE_ISOLATED_ACCEPTANCE"] = "1"
        argv = profile["acceptance_server"]
        if profile["id"] == "react-fastapi":
            environment.update({key: configured[key] for key in ACCEPTANCE_ADMIN_KEYS})
            serve_controlled_application(argv, project, environment, data_directory)
            return
        os.chdir(project)
        os.execvpe(argv[0], argv, environment)

    def execute(command: dict) -> int:
        """Run one harness command with its configured arguments."""
        argv = command["argv"]
        if (
            phase == "setup"
            and profile["id"] == "react-fastapi"
            and command["stage"] == "setup"
        ):
            argv = _venv_setup(argv, project)
        if phase in {"probe", "task"} and command["stage"] == "acceptance":
            argv = acceptance_argv(profile, argv, sys.argv[2:], isolated=False)
        for placeholder, value in values.items():
            argv = [argument.replace(placeholder, value) for argument in argv]
        directory = (project / command["cwd"]).resolve()
        if not directory.is_relative_to(project.resolve()):
            raise RuntimeError("Command cwd escaped the disposable project.")
        if (
            phase == "setup"
            and profile["id"] == "react-fastapi"
            and command["stage"] == "install"
            and command["cwd"] == "frontend"
        ):
            argv = _frontend_install(argv, directory)
        if command["stage"] == "typecheck":
            _mypy_cache_setup(argv)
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
        return result.returncode

    selected = [
        item
        for item in profile["commands"]
        if (item["stage"] in {"setup", "install"}) == (phase == "setup")
        and not (isolated and item["stage"] == "acceptance")
        and (phase != "acceptance_build" or item["stage"] == "build")
    ]
    code = 0
    static_failed = False
    for group in _check_groups(
        selected,
        profile.get("parallel_static_checks", False),
        parallel_installs=profile.get("parallel_installs", False),
        # The provisioned pytest and Vitest commands have independent work
        # directories and JUnit reports. Keep the build gate ahead of both.
        parallel_tests=_parallel_developer_tests(profile),
    ):
        if static_failed and group[0]["stage"] not in {"lint", "typecheck"}:
            break
        results = _run_group(group, execute)
        for command, exit_code in zip(group, results, strict=True):
            if not exit_code:
                continue
            code = exit_code
            stage = command["stage"]
            # A fault detection probe needs an actual mapped assertion failure.
            static_failed |= stage == "typecheck" or (
                stage == "lint" and phase != "probe"
            )
        if (
            any(results)
            and group[0]["stage"] not in {"lint", "typecheck"}
            and not (phase == "probe" and group[0]["stage"] == "test")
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


def run_verifier(
    profile: dict,
    selected: list[str],
    *,
    negative_control: bool = False,
    priority_cases: tuple[str, ...] = (),
) -> None:
    """Use immutable tools and QA files in a container with only loopback access."""
    # The detached controller also prepares the candidate workspace before launch.
    wait_for_application(8000, timeout=APP_STARTUP_SECONDS + 10)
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
    if profile["id"] == "react-fastapi":
        environment["AIAE_ACCEPTANCE_CONTROL_URL"] = (
            f"http://127.0.0.1:{ACCEPTANCE_CONTROL_PORT}"
        )
        configured = profile["environment"]
        environment.update({key: configured[key] for key in ACCEPTANCE_ADMIN_KEYS})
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
        argv = [
            arg.replace("${VERIFICATION}", "/verification")
            .replace("${ACCEPTANCE_REPORT}", acceptance_report)
            .replace("${WORK}", str(root))
            for arg in acceptance_argv(
                profile,
                command["argv"],
                selected,
                isolated=True,
                negative_control=negative_control,
                priority_cases=priority_cases,
            )
        ]
        with subprocess.Popen(
            argv,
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
