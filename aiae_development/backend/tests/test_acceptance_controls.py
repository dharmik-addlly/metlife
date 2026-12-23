"""Exercise real QA restart, SQLite inspection and write-failure fixtures."""

import json
import multiprocessing
import os
import socket
import sqlite3
import sys
import time
import unittest
from contextlib import closing, suppress
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from core.v1.services.build import profile_harness
from core.v1.services.build.profile_harness import serve_controlled_application


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class AcceptanceControlTests(unittest.TestCase):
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
            app_port, control_port = free_port(), free_port()
            script = root / "app.py"
            script.write_text(
                "from http.server import HTTPServer, BaseHTTPRequestHandler\n"
                "import os\n"
                "from pathlib import Path\n"
                "Path('pid').write_text(str(os.getpid()))\n"
                "Path('clock').write_text(os.environ['AIAE_ACCEPTANCE_CLOCK_FILE'])\n"
                "Path('session').write_text(os.environ['AIAE_ACCEPTANCE_SESSION_CLOCK_FILE'])\n"
                f"server = HTTPServer(('127.0.0.1', {app_port}), "
                "BaseHTTPRequestHandler)\n"
                "server.serve_forever()\n"
            )
            process = multiprocessing.Process(
                target=serve_controlled_application,
                args=([sys.executable, str(script)], root, dict(os.environ), data),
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
                for attempt in range(50):
                    try:
                        snapshot = request(inspection)
                        break
                    except URLError:
                        if attempt == 49:
                            raise
                        time.sleep(0.05)
                self.assertEqual(snapshot, {"rows": [{"email": "akira@example.com"}]})
                original_pid = (root / "pid").read_text()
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
                reset = request("/reset", "POST")
                self.assertTrue(reset["ready"])
                self.assertEqual(reset["generation"], 3)
                self.assertFalse(database.exists())
                self.assertFalse(session_clock.exists())
                self.assertEqual(clock.read_text(), "0")
            finally:
                # The fixture owns its child, including on test failure.
                if (root / "pid").exists():
                    with suppress(ProcessLookupError):
                        os.kill(int((root / "pid").read_text()), 15)
                process.terminate()
                process.join(timeout=5)
