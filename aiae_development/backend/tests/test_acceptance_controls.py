"""Exercise real QA restart, SQLite inspection and write-failure fixtures."""

import json
import multiprocessing
import os
import socket
import sqlite3
import sys
import unittest
from contextlib import closing, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from core.v1.services.build import profile_harness
from core.v1.services.build.profile_harness import serve_controlled_application


def free_ports():
    with socket.socket() as app, socket.socket() as control:
        app.bind(("127.0.0.1", 0))
        control.bind(("127.0.0.1", 0))
        return app.getsockname()[1], control.getsockname()[1]


class AcceptanceControlTests(unittest.TestCase):
    def test_frontend_install_requires_both_pins_and_the_exact_offline_command(self):
        command = [
            "npm",
            "ci",
            "--offline",
            "--ignore-scripts",
            "--cache=/opt/npm-cache",
            "--no-audit",
            "--no-fund",
        ]
        with TemporaryDirectory() as directory:
            image = Path(directory)
            frontend = image / "frontend"
            frontend.mkdir()
            modules = image / "node_modules"
            modules.mkdir()
            for name in ("package.json", "package-lock.json"):
                (image / name).write_text(name)
                (frontend / name).write_text(name)
            install = profile_harness._frontend_install
            self.assertEqual(install(command, frontend, image), command)
            (modules / ".package-lock.json").write_text("seed")
            self.assertEqual(
                install(command, frontend, image),
                ["cp", "-R", "--preserve=timestamps", str(modules), "node_modules"],
            )
            self.assertEqual(install(command[:-1], frontend, image), command[:-1])
            for name in ("package.json", "package-lock.json"):
                (frontend / name).write_text("other")
                self.assertEqual(install(command, frontend, image), command)
                (frontend / name).write_text(name)
            for name in ("node_modules", ".npmrc", "npm-shrinkwrap.json"):
                (frontend / name).touch()
                self.assertEqual(install(command, frontend, image), command)
                (frontend / name).unlink()

    def test_venv_template_requires_exact_base_pins_and_normal_setup(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            pins = project / "backend/requirements.txt"
            pins.parent.mkdir(parents=True)
            base = b"demo==1\n"
            pins.write_bytes(base)
            command = ["python3", "-m", "venv", "/work/venv"]
            setup = profile_harness._venv_setup
            self.assertEqual(setup(command, project, root), command)
            seed = root / "base-venv"
            (seed / "bin").mkdir(parents=True)
            (seed / "bin/python").touch()
            (root / "base-pins.txt").write_bytes(base)
            for extra in (b"", b"extra==2\n"):
                pins.write_bytes(base + extra)
                self.assertEqual(
                    setup(command, project, root),
                    ["cp", "-R", "--preserve=timestamps", str(seed), "/work/venv"],
                )
            other = command + ["--clear"]
            self.assertEqual(setup(other, project, root), other)
            pins.write_bytes(b"demo==11\n")
            self.assertEqual(setup(command, project, root), command)

    def test_history_requires_exactly_one_name_and_an_isolated_runner(self):
        control = "http://127.0.0.1:8001"
        marker = Mock(args=("prior_activity",), kwargs={})
        self.assertIsNone(profile_harness._reset_url(None, []))
        self.assertEqual(profile_harness._reset_url(control, []), control + "/reset")
        self.assertEqual(
            profile_harness._reset_url(control, [marker]),
            control + "/reset?history=prior_activity",
        )
        for url, marks in (
            (None, [marker]),
            (control, [marker, marker]),
            (control, [Mock(args=(), kwargs={"name": "prior_activity"})]),
            (control, [Mock(args=("x", "y"), kwargs={})]),
            (control, [Mock(args=("../x",), kwargs={})]),
        ):
            with self.assertRaises(ValueError):
                profile_harness._reset_url(url, marks)

    def test_only_a_single_parameterless_marker_can_select_between_polls(self):
        control = "http://127.0.0.1:8001"
        marker = Mock(args=(), kwargs={})
        self.assertEqual(
            profile_harness._reset_url(control, [], [marker]),
            control + "/reset?between_polls=1",
        )
        for url, history, markers in (
            (None, [], [marker]),
            (control, [marker], [marker]),
            (control, [], [marker, marker]),
            (control, [], [Mock(args=(10,), kwargs={})]),
            (control, [], [Mock(args=(), kwargs={"interval": 3600})]),
        ):
            with self.assertRaises(ValueError):
                profile_harness._reset_url(url, history, markers)

    def test_verifier_only_loads_the_complete_pinned_workbook_pair(self):
        with TemporaryDirectory() as directory, patch.object(sys, "path", []):
            root = Path(directory)
            (root / "unrelated.whl").touch()
            xlsx = root / "openpyxl-3.1.5-py2.py3-none-any.whl"
            xml = root / "et_xmlfile-2.0.0-py3-none-any.whl"
            xlsx.touch()
            profile_harness._enable_workbook_verification(root)
            self.assertEqual(sys.path, [])
            xml.touch()
            for _ in range(2):
                profile_harness._enable_workbook_verification(root)
            self.assertEqual(sys.path, [str(xlsx), str(xml)])

    def test_startup_failure_keeps_the_actionable_error(self):
        command = [
            sys.executable,
            "-c",
            "import sys; print('[parameters: stored-hash]', file=sys.stderr)\n"
            "raise RuntimeError('UNIQUE constraint failed: users.email qa-secret')",
        ]
        with (
            patch.object(
                socket, "create_connection", side_effect=ConnectionRefusedError
            ),
            patch("builtins.print") as report,
            self.assertRaisesRegex(RuntimeError, "exited during startup"),
        ):
            profile_harness.start_acceptance_application(
                command, secrets=("qa-secret",)
            )
        log = report.call_args.args[0]
        self.assertIn("UNIQUE constraint failed: users.email", log)
        self.assertNotIn("qa-secret", log)
        self.assertNotIn("stored-hash", log)

    def test_slow_start_returns_as_soon_as_the_listener_is_ready(self):
        with (
            patch.object(profile_harness, "perf_counter", side_effect=[0, 0, 12]),
            patch.object(profile_harness, "sleep") as sleep,
            patch.object(
                socket,
                "create_connection",
                side_effect=[ConnectionRefusedError(), MagicMock()],
            ) as connect,
        ):
            profile_harness.wait_for_application(8000)
        self.assertEqual(connect.call_count, 2)
        sleep.assert_called_once()

    def test_startup_errors_distinguish_a_dead_process_from_a_deadline(self):
        process = Mock()
        process.poll.return_value = 3
        with self.assertRaisesRegex(RuntimeError, r"exit 3"):
            profile_harness.wait_for_application(8000, process=process)
        with (
            patch.object(profile_harness, "perf_counter", side_effect=[0, 20]),
            self.assertRaisesRegex(RuntimeError, "within 20s"),
        ):
            profile_harness.wait_for_application(8000)

    def test_restart_preserves_store_and_lock_causes_real_failure(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            database = data / "leads.db"
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("CREATE TABLE leads (email TEXT, internal_note TEXT)")
                db.execute(
                    "INSERT INTO leads VALUES ('akira@example.com', 'not requested')"
                )
                db.execute("CREATE TABLE unrelated (value TEXT)")
            app_port, control_port = free_ports()
            script = root / "app.py"
            script.write_text(
                "from http.server import HTTPServer, BaseHTTPRequestHandler\n"
                "import os\n"
                "from pathlib import Path\n"
                "Path('pid').write_text(str(os.getpid()))\n"
                "Path('history').write_text(os.getenv('AIAE_ACCEPTANCE_HISTORY', ''))\n"
                "Path('poll').write_text("
                "os.getenv('SCHEDULER_POLL_INTERVAL_SECONDS', ''))\n"
                "Path('clock').write_text(os.environ['AIAE_ACCEPTANCE_CLOCK_FILE'])\n"
                "Path('session').write_text(os.environ['AIAE_ACCEPTANCE_SESSION_CLOCK_FILE'])\n"
                f"server = HTTPServer(('127.0.0.1', {app_port}), "
                "BaseHTTPRequestHandler)\n"
                "server.serve_forever()\n"
            )
            process = multiprocessing.Process(
                target=serve_controlled_application,
                args=(
                    [sys.executable, str(script)],
                    root,
                    {
                        **os.environ,
                        "AIAE_ISOLATED_ACCEPTANCE": "1",
                        "AIAE_ACCEPTANCE_HISTORY": "stale",
                    },
                    data,
                ),
                kwargs={"app_port": app_port, "control_port": control_port},
            )
            process.start()
            opener = build_opener(ProxyHandler({}))

            def request(path, method="GET"):
                with opener.open(
                    Request(f"http://127.0.0.1:{control_port}{path}", method=method),
                    timeout=5,
                ) as response:
                    return json.load(response)

            try:
                inspection = "/storage?file=leads.db&table=leads&column=email"
                # The harness binds the control port before starting the app.
                profile_harness.wait_for_application(app_port)
                snapshot = request(inspection)
                self.assertEqual(snapshot, {"rows": [{"email": "akira@example.com"}]})
                original_pid = (root / "pid").read_text()
                history = root / "history"
                self.assertEqual(history.read_text(), "")
                for invalid in (
                    "/reset?history=",
                    "/reset?history=a&history=b",
                    "/reset?history=../app",
                    "/reset?history=" + "a" * 49,
                    "/restart?history=prior",
                    "/restart?between_polls=1",
                    "/reset?between_polls=1&history=prior",
                ):
                    with (
                        self.subTest(invalid=invalid),
                        self.assertRaises(HTTPError) as rejected,
                    ):
                        request(invalid, "POST")
                    self.assertEqual(rejected.exception.code, 400)
                    rejected.exception.close()
                self.assertEqual((root / "pid").read_text(), original_pid)
                self.assertEqual(request(inspection), snapshot)
                clock = Path((root / "clock").read_text())
                self.assertEqual(clock.read_text(), "0")
                self.assertEqual(
                    request("/clock/advance?seconds=5400", "POST"),
                    {"offset_seconds": 5400},
                )
                self.assertEqual(clock.read_text(), "5400")
                session_clock = Path((root / "session").read_text())
                self.assertFalse(session_clock.exists())
                advance = "/session-clock/advance?seconds="
                with self.assertRaises(HTTPError) as not_frozen:
                    request(advance + "1", "POST")
                not_frozen.exception.close()
                start = request("/session-clock/freeze", "POST")["unix_seconds"]
                self.assertEqual(int(session_clock.read_text()), start)
                request(advance + "1799", "POST")
                request(advance + "1", "POST")
                self.assertEqual(int(session_clock.read_text()), start + 1800)
                self.assertEqual(clock.read_text(), "5400")
                for invalid in ("-1", "0", "99999999", "1&seconds=2", "week"):
                    with (
                        self.subTest(invalid=invalid),
                        self.assertRaises(HTTPError) as rejected,
                    ):
                        request(f"/clock/advance?seconds={invalid}", "POST")
                    self.assertEqual(rejected.exception.code, 400)
                    rejected.exception.close()
                self.assertEqual(clock.read_text(), "5400")
                for invalid in (
                    "/storage?file=leads.db",
                    inspection.replace("email", "missing"),
                    inspection.replace("leads.db", "../app.py"),
                ):
                    with (
                        self.subTest(invalid=invalid),
                        self.assertRaises(HTTPError) as rejected,
                    ):
                        request(invalid)
                    self.assertEqual(rejected.exception.code, 400)
                    rejected.exception.close()
                self.assertEqual((root / "pid").read_text(), original_pid)
                self.assertEqual(
                    request("/restart", "POST"), {"generation": 2, "ready": True}
                )
                self.assertNotEqual(original_pid, (root / "pid").read_text())
                self.assertEqual(int(session_clock.read_text()), start + 1800)
                self.assertEqual(request(inspection), snapshot)
                self.assertEqual(clock.read_text(), "5400")
                request("/storage/lock?file=leads.db", "POST")
                try:
                    with (
                        closing(sqlite3.connect(database, timeout=0.05)) as db,
                        self.assertRaisesRegex(sqlite3.OperationalError, "locked"),
                    ):
                        db.execute(
                            "INSERT INTO leads (email) VALUES ('blocked@example.com')"
                        )
                finally:
                    request("/storage/unlock", "POST")
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute(
                        "INSERT INTO leads (email) VALUES ('recovered@example.com')"
                    )
                self.assertEqual(len(request(inspection)["rows"]), 2)
                # Check long dormancy cycles without moving the session clock.
                half_year = 180 * 86400
                self.assertEqual(
                    request(f"/clock/advance?seconds={half_year}", "POST"),
                    {"offset_seconds": 5400 + half_year},
                )
                for url in (
                    advance + str(half_year),
                    f"/clock/advance?seconds={186 * 86400}",
                ):
                    with self.assertRaises(HTTPError) as rejected:
                        request(url, "POST")
                    self.assertEqual(rejected.exception.code, 400)
                    rejected.exception.close()
                self.assertEqual(int(session_clock.read_text()), start + 1800)
                self.assertEqual(int(clock.read_text()), 5400 + half_year)
                reset = request("/reset", "POST")
                self.assertTrue(reset["ready"])
                self.assertEqual(reset["generation"], 3)
                self.assertFalse(database.exists())
                self.assertFalse(session_clock.exists())
                self.assertEqual(clock.read_text(), "0")
                request("/reset?history=prior_activity", "POST")
                self.assertEqual(history.read_text(), "prior_activity")
                state = data / "state"
                state.write_text("processed")
                request("/restart", "POST")
                self.assertEqual(history.read_text(), "")
                self.assertEqual(state.read_text(), "processed")
                request("/reset?history=prior_activity", "POST")
                self.assertFalse(state.exists())
                request("/reset", "POST")
                self.assertEqual(history.read_text(), "")
                request("/reset?between_polls=1", "POST")
                self.assertEqual((root / "poll").read_text(), "3600")
                request("/reset", "POST")
                self.assertEqual((root / "poll").read_text(), "")
            finally:
                # The fixture owns its child, including on test failure.
                if (root / "pid").exists():
                    with suppress(ProcessLookupError):
                        os.kill(int((root / "pid").read_text()), 15)
                process.terminate()
                process.join(timeout=5)
