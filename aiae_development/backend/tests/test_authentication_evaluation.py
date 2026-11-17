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
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project


class EvaluationCaptureTests(unittest.IsolatedAsyncioTestCase):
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
