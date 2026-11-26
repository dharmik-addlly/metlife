"""Service boundaries must import independently of the API's startup order."""

import subprocess
import sys
import unittest
from pathlib import Path


class BuildImportTests(unittest.TestCase):
    def test_github_and_build_public_interfaces_in_either_order(self):
        imports = (
            "from core.v1.services.github.pat import stored_token",
            "from core.v1.services.build import BuildGenerationService, BuildReader",
        )
        for statements in (imports, imports[::-1]):
            with self.subTest(first=statements[0]):
                result = subprocess.run(
                    [sys.executable, "-c", "; ".join(statements)],
                    cwd=Path(__file__).resolve().parents[1],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
