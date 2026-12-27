"""Exercise runner-issued developer evidence and its independent case review."""

import base64
import inspect
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.profile_harness import assert_passed_developer_result
from core.v1.services.build.profile_runner import _write_developer_results
from core.v1.services.build.prompt_context import native_acceptance_instruction
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.verification_integrity import developer_report_sites
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import verification


def check_optional_report():
    directory = os.environ.get("AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR")
    if directory:
        path = os.path.join(directory, "results.json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as source:
                rows = json.load(source)
            assert any(
                row.get("report") == "backend.xml" and row.get("passed") is True
                for row in rows
            )


class DelegatedReportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.weak = inspect.getsource(check_optional_report)
        self.profile = build_test_profile().model_copy(
            update={
                "acceptance_server": ["python", "app.py"],
                "developer_reports": ["backend.xml"],
            }
        )

    def test_fixture_is_advertised_only_for_the_isolated_pytest_runner(self):
        self.assertIn(
            "assert_developer_result", native_acceptance_instruction(self.profile)
        )
        self.assertNotIn(
            "assert_developer_result",
            native_acceptance_instruction(build_test_profile()),
        )
        suite = verification(
            "def test_home(assert_developer_result):\n"
            '    assert_developer_result("backend.xml", "test_expected_effect")\n'
        )
        self.assertIn(
            "assert_developer_result",
            developer_report_sites(suite, {"TC-001"})["TC-001"][0],
        )

    def test_real_report_channel_missing_unrelated_failed_and_matching(self):
        def record(name, failed=False):
            body = "<failure/>" if failed else ""
            xml = f'<testsuite><testcase name="{name}">{body}</testcase></testsuite>'
            return "AIAE_NATIVE_REPORT=" + json.dumps(
                {
                    "kind": "developer",
                    "path": "backend.xml",
                    "content": base64.b64encode(xml.encode()).decode(),
                }
            )

        with (
            TemporaryDirectory() as temp,
            patch.dict(os.environ, {"AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR": temp}),
        ):
            check_optional_report()
            with self.assertRaises(FileNotFoundError):
                assert_passed_developer_result("backend.xml", "test_expected_result")
            _write_developer_results(
                Path(temp), record("test_unrelated_login"), ["backend.xml"]
            )
            check_optional_report()
            with self.assertRaises(AssertionError):
                assert_passed_developer_result("backend.xml", "test_expected_result")
            _write_developer_results(
                Path(temp), record("test_expected_result", failed=True), ["backend.xml"]
            )
            with self.assertRaises(AssertionError):
                assert_passed_developer_result("backend.xml", "test_expected_result")
            _write_developer_results(
                Path(temp), record("test_expected_result"), ["backend.xml"]
            )
            assert_passed_developer_result("backend.xml", "test_expected_result")

    def test_qualified_pytest_results_bind_exact_module_class_and_name(self):
        report = "backend.xml"
        xml = (
            '<testsuite><testcase classname="backend.tests.test_logging" '
            'name="test_saved_receipt"/>'
            '<testcase classname="backend.tests.test_logging.TestLogging" '
            'name="test_with_params[example::fixture]"/>'
            '<testcase classname="backend.tests.test_other" '
            'name="test_saved_receipt"><failure/></testcase></testsuite>'
        )
        output = "AIAE_NATIVE_REPORT=" + json.dumps(
            {
                "kind": "developer",
                "path": report,
                "content": base64.b64encode(xml.encode()).decode(),
            }
        )
        with (
            TemporaryDirectory() as temp,
            patch.dict(os.environ, {"AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR": temp}),
        ):
            _write_developer_results(Path(temp), output, [report])
            for qualified in (
                "backend/tests/test_logging.py::test_saved_receipt",
                "backend.tests.test_logging::test_saved_receipt",
                "backend/tests/test_logging.py::TestLogging::test_with_params[example::fixture]",
            ):
                with self.subTest(qualified=qualified):
                    assert_passed_developer_result(report, qualified)
            for invalid in (
                "test_saved_receipt",
                "backend/tests/test_other.py::test_saved_receipt",
                "backend/tests/test_missing.py::test_saved_receipt",
                "test_logging.py::test_saved_receipt",
                "backend/tests/test_logging.py::WrongClass::test_with_params[example::fixture]",
                "backend/tests/test_logging.py::TestLogging::test_with_params[wrong]",
            ):
                with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                    assert_passed_developer_result(report, invalid)

    def test_named_result_is_ambiguous_when_two_classes_report_the_same_name(self):
        with (
            TemporaryDirectory() as temp,
            patch.dict(os.environ, {"AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR": temp}),
        ):
            entry = {"report": "backend.xml", "name": "test_matches", "passed": True}
            Path(temp, "results.json").write_text(json.dumps([entry, entry]))
            with self.assertRaises(AssertionError):
                assert_passed_developer_result("backend.xml", "test_matches")

    async def test_existing_semantic_review_receives_only_the_mixed_case(self):
        suite = verification(
            self.weak + "\ndef test_home():\n"
            "    if response.status_code == 200:\n"
            "        assert response.json()['completed']\n"
            "    else:\n"
            "        assert response.status_code == 503\n"
            "    check_optional_report()\n"
        )
        suite.files[0].path = "part-001/test_http.py"
        negative = suite.files[0].model_copy(
            update={
                "path": "part-002/test_negative.py",
                "content": (
                    "def test_negative():\n    assert response.status_code == 403\n"
                ),
            }
        )
        suite.files.append(negative)
        suite.cases.append(
            suite.cases[0].model_copy(
                update={"test_id": "TC-002", "test_name": "test_negative"}
            )
        )
        request = initial_request(
            build_evidence(
                cases={
                    "TC-001": "REQ-001: Positive result.",
                    "TC-002": "REQ-001: Reject access.",
                }
            )
        )
        with patch(
            "core.v1.services.agents.runtime.quality_review.review_artifact",
            new_callable=AsyncMock,
        ) as reviewer:
            await check_verification(
                AsyncMock(),
                request,
                suite,
                {"TC-001", "TC-002"},
                {"REQ-001"},
                self.profile,
                partitions_reviewed=True,
                review_case_ids={"TC-001"},
            )
        reviewer.assert_awaited_once()
        args, kwargs = reviewer.await_args
        self.assertEqual({f.path for f in args[2].files}, {"part-001/test_http.py"})
        self.assertEqual(kwargs["required_coverage_ids"], {"TC-001"})
        location = "check_optional_report at line 1"
        self.assertNotIn(location, kwargs["focus"])
        self.assertIn(location, args[1].messages[-1].text)
        self.assertEqual(args[1].messages[-1].role, "user")
        self.assertIn("results.json is missing", kwargs["focus"])
        self.assertIn('"report": "backend.xml"', kwargs["focus"])
        self.assertIn('"name": "unrelated_test"', kwargs["focus"])
        self.assertFalse(developer_report_sites(suite, {"TC-002"}))
