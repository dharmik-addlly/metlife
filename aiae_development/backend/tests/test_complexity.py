"""Prevent further growth of the largest service functions using Ruff's C901."""

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
# Lower the corresponding limit when splitting one of these functions.
LIMITS = {
    "agents/runtime/quality_review.py:review_artifact": 93,
    "build/drafting.py:_draft_build": 136,
    "build/task_generation.py:draft_task_series": 51,
    "context/context_chat_service.py:respond": 67,
    "data_design/generation.py:_draft": 77,
    "prototype/draft_cache.py:reviewed_draft": 100,
}


class ComplexityTests(unittest.TestCase):
    def test_production_functions_stay_within_complexity_limits(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--select",
                "C901",
                "--config",
                "lint.mccabe.max-complexity=50",
                "--output-format=json",
                "core",
                "model",
                "config",
                "utils",
                "scripts",
                "fastapi_application.py",
            ],
            cwd=BACKEND,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        for issue in json.loads(result.stdout):
            path = Path(issue["filename"]).relative_to(BACKEND).as_posix()
            path = path.removeprefix("core/v1/services/")
            match = re.search(r"`([^`]+)` is too complex \((\d+) >", issue["message"])
            self.assertIsNotNone(match, issue)
            key = f"{path}:{match[1]}"
            with self.subTest(function=key):
                self.assertLessEqual(
                    int(match[2]), LIMITS.get(key, 50), issue["message"]
                )
