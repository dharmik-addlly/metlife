"""Expose real developer assertion failures without accepting stale report evidence.

The diagnostics reader never parses or expands untrusted XML and never interprets
these strings as a successful test result or as independent acceptance evidence.
"""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns

from core.v1.services.build.coding_harness import test_failure_diagnostics


class CodingDiagnosticsTests(unittest.TestCase):
    def test_fresh_failure_and_self_closing_error_are_visible(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            started = time_ns()
            (root / "test.xml").write_text(
                '<testsuite><testcase><failure message="Expected control">'
                'Actual assertion details</failure><error message="Import failed"/>'
                "</testcase></testsuite>"
            )
            result = test_failure_diagnostics(
                {"developer_reports": ["test.xml"]}, started, root
            )
            self.assertEqual(len(result[0]["failures"]), 2)
            self.assertIn("Actual assertion details", result[0]["failures"][0])

    def test_stale_reports_and_external_symlinks_are_ignored(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "reports"
            root.mkdir()
            stale = root / "stale.xml"
            stale.write_text("<failure>Stale failure</failure>")
            os.utime(stale, ns=(1, 1))
            external = root.parent / "external.xml"
            external.write_text("<failure>Outside report directory</failure>")
            (root / "linked.xml").symlink_to(external)
            self.assertEqual(
                test_failure_diagnostics(
                    {"developer_reports": ["stale.xml", "linked.xml"]}, time_ns(), root
                ),
                [],
            )

    def test_xml_entities_are_not_expanded_and_report_bodies_are_bounded(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            started = time_ns()
            (root / "test.xml").write_text(
                '<!DOCTYPE test [<!ENTITY secret SYSTEM "file:///not-readable">]>'
                "<failure>&secret;</failure>"
            )
            result = test_failure_diagnostics(
                {"developer_reports": ["test.xml"]}, started, root
            )
            self.assertIn("&secret;", result[0]["failures"][0])
            (root / "test.xml").write_bytes(b"x" * 120001)
            result = test_failure_diagnostics(
                {"developer_reports": ["test.xml"]}, started, root
            )
            self.assertIn("limit", result[0]["detail"])
