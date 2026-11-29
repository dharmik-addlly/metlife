"""Keep raw model dumps optional without losing timing and response identity."""

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.v1.services.build.runtime_selection import initial_request
from scripts.authentication_evaluation import Evaluation
from scripts.evaluation_report import write_evaluation_report
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project


class EvaluationCaptureTests(unittest.IsolatedAsyncioTestCase):
    def test_report_distinguishes_measured_latency_from_review_accuracy(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            calls = [
                {
                    "stage": "build",
                    "schema": "CodingTurn",
                    "status": "returned",
                    "latency_ms": n,
                    "seconds": n / 1000,
                }
                for n in (100, 200, 300, 400)
            ]
            calls.append(
                {
                    "stage": "build",
                    "schema": "CodingTurn",
                    "status": "failed",
                    "latency_ms": 99999,
                }
            )
            write_evaluation_report(root, {"calls": calls, "stages": {}})
            html = (root / "evaluation-report.html").read_text()
            self.assertIn("<td>4</td><td>250.0</td><td>400</td>", html)
            self.assertIn("Candidate refinements", html)
            self.assertIn("Final regression has not completed", html)
            self.assertNotIn("Human changes", html)
            self.assertNotIn('href="source.zip"', html)
            (root / "native-acceptance-history.json").write_text(
                json.dumps(
                    [
                        {
                            "native_cases_reported": 95,
                            "results": {"passed": 4, "failure": 91},
                            "source_sha256": "<source>",
                        }
                    ]
                )
            )
            write_evaluation_report(root, {"calls": calls, "stages": {}})
            html = (root / "evaluation-report.html").read_text()
            self.assertIn("Latest measured native run", html)
            self.assertIn("&lt;source&gt;", html)

    async def test_resumed_stage_keeps_repair_counts_separate_from_progress(self):
        with TemporaryDirectory() as directory:
            provider = SimpleNamespace(aclose=AsyncMock())
            with patch(
                "scripts.authentication_evaluation.GeminiAIProvider",
                return_value=provider,
            ):
                evaluation = Evaluation(Path(directory))

                async def operation():
                    evaluation.progress({"step": "drafting"})
                    evaluation.progress({"step": "refining"})
                    evaluation.progress({"step": "refining"})

                await evaluation.stage("context", operation)
                self.assertEqual(evaluation.stages["context"]["request_changes"], 2)
                await evaluation.aclose()
                resumed = Evaluation(Path(directory), resume=True)

                async def retry():
                    resumed.progress({"step": "refining"})

                await resumed.stage("context", retry)
                await resumed.aclose()
            saved = json.loads((Path(directory) / "generation-report.json").read_text())
            current = saved["stages"]["context"]
            self.assertEqual(current["request_changes"], 1)
            self.assertEqual(current["runs"][0]["request_changes"], 2)

    async def test_metrics_remain_when_full_response_capture_is_disabled(self):
        result = _agent_result(project(), "capture")
        for capture in (False, True):
            with self.subTest(capture=capture), TemporaryDirectory() as directory:
                provider = SimpleNamespace(
                    generate=AsyncMock(return_value=result), aclose=AsyncMock()
                )
                with patch(
                    "scripts.authentication_evaluation.GeminiAIProvider",
                    return_value=provider,
                ):
                    evaluation = Evaluation(Path(directory), capture_responses=capture)
                    await evaluation.generate(
                        replace(
                            initial_request(build_evidence()),
                            response_schema=type(result.output),
                        )
                    )
                    await evaluation.aclose()
                root = Path(directory)
                report = json.loads((root / "generation-report.json").read_text())
                row = report["calls"][0]
                expected = result.output.model_dump_json(indent=2).encode()
                self.assertEqual(
                    row["response_sha256"], hashlib.sha256(expected).hexdigest()
                )
                self.assertEqual(row["response_bytes"], len(expected))
                self.assertEqual(row["status"], "returned")
                self.assertIn("seconds", row)
                self.assertEqual((root / "calls").exists(), capture)
                if capture:
                    self.assertEqual((root / row["file"]).read_bytes(), expected)
                else:
                    self.assertNotIn("file", row)
