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
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from core.v1.services.build.profile_harness import serve_controlled_application


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class AcceptanceControlTests(unittest.TestCase):
    def test_restart_preserves_store_and_lock_causes_real_failure(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            data = root / "data"
            data.mkdir()
            database = data / "leads.db"
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("CREATE TABLE leads (email TEXT)")
                db.execute("INSERT INTO leads VALUES ('akira@example.com')")
            app_port, control_port = free_port(), free_port()
            script = root / "app.py"
            script.write_text(
                "from http.server import HTTPServer, BaseHTTPRequestHandler\n"
                "import os\n"
                "from pathlib import Path\n"
                "Path('pid').write_text(str(os.getpid()))\n"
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
                for attempt in range(50):
                    try:
                        snapshot = request("/storage?file=leads.db")
                        break
                    except URLError:
                        if attempt == 49:
                            raise
                        time.sleep(0.05)
                self.assertEqual(
                    snapshot["tables"]["leads"], [{"email": "akira@example.com"}]
                )
                original_pid = (root / "pid").read_text()
                self.assertEqual(
                    request("/restart", "POST"), {"generation": 2, "ready": True}
                )
                self.assertNotEqual(original_pid, (root / "pid").read_text())
                self.assertEqual(request("/storage?file=leads.db"), snapshot)
                with self.assertRaises(HTTPError) as rejected:
                    request("/storage?file=../app.py")
                rejected.exception.close()
                request("/storage/lock?file=leads.db", "POST")
                try:
                    with (
                        closing(sqlite3.connect(database, timeout=0.05)) as db,
                        self.assertRaisesRegex(sqlite3.OperationalError, "locked"),
                    ):
                        db.execute("INSERT INTO leads VALUES ('blocked@example.com')")
                finally:
                    request("/storage/unlock", "POST")
                with closing(sqlite3.connect(database)) as db, db:
                    db.execute("INSERT INTO leads VALUES ('recovered@example.com')")
                self.assertEqual(
                    len(request("/storage?file=leads.db")["tables"]["leads"]), 2
                )
                reset = request("/reset", "POST")
                self.assertTrue(reset["ready"])
                self.assertEqual(reset["generation"], 3)
                self.assertFalse(database.exists())
            finally:
                # The fixture owns its child, including on test failure.
                if (root / "pid").exists():
                    with suppress(ProcessLookupError):
                        os.kill(int((root / "pid").read_text()), 15)
                process.terminate()
                process.join(timeout=5)
