"""Keep retries, evaluator changes and missing measurements distinct."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.japan_evaluation_summary import export


class JapanSummaryTests(unittest.TestCase):
    def test_resumed_stage_includes_failed_time_without_inventing_accuracy(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            report = {
                "elapsed_seconds": 30,
                "stages": {
                    "context": {
                        "status": "completed",
                        "seconds": 20,
                        "runs": [{"status": "failed", "seconds": 10}],
                    }
                },
                "calls": [
                    {
                        "call": 1,
                        "stage": "context",
                        "schema": "Draft",
                        "status": "returned",
                        "seconds": 10,
                    }
                ],
            }
            ledger = {
                "run": "test",
                "user_scope_change_requests": 0,
                "evaluator_change_requests": [
                    {"stage": "context", "id": "CR-1", "finding": "<img src=x>"}
                ],
                "platform_fixes": [],
            }
            (root / "generation-report.json").write_text(json.dumps(report))
            (root / "change-ledger.json").write_text(json.dumps(ledger))
            result = export(root)
            self.assertEqual(result["stages"][0]["seconds"], 30)
            self.assertEqual(result["stages"][0]["stage_attempts"], 2)
            self.assertEqual(result["stages"][0]["evaluator_change_requests"], 1)
            self.assertIsNone(result["stages"][0]["accuracy"])
            self.assertIsNone(result["independent_uat"])
            self.assertIsNone(result["wire_request_count"])
            self.assertTrue((root / "model-calls.csv").is_file())
            html = (root / "run-summary.html").read_text()
            self.assertIn("&lt;img src=x&gt;", html)
            self.assertNotIn("<img src=x>", html)
