"""Regression checks for bounded retries of later failures in a frozen case."""

import unittest
from types import SimpleNamespace

from core.v1.services.build.schemas import (
    BuildCheck,
    ProjectFile,
    VerificationCase,
    VerificationSuite,
)
from core.v1.services.build.task_generation import _can_retry_source_failure
from core.v1.services.build.validation import files_hash

SOURCE = """def test_gate(client):
    with client:
        assert client.get('/gate').ok
        refs = client.get('/referrals').json()['items']
        assert not refs

def test_detail(page):
    try:
        assert page.visible('timeline')
        assert page.visible('request')
    finally:
        page.close()
"""


def _case(name, line):
    return (
        f'<testcase classname="test_actions" name="{name}">'
        f'<failure message="comparison">test_actions.py:{line}: in {name}\n'
        "  AssertionError</failure></testcase>"
    )


def _bundle(previous=(3, 9), current=(4, 10)):
    names = ("test_gate", "test_detail")
    suite = VerificationSuite(
        contract="Frozen isolated tests",
        files=[ProjectFile(path="test_actions.py", content=SOURCE)],
        cases=[
            VerificationCase(test_id=key, requirement_ids=["REQ-001"], test_name=name)
            for key, name in zip(("TC-001", "TC-002"), names, strict=True)
        ],
    )
    checks = []
    for idx, lines in enumerate((previous, current)):
        reports = {
            f"acceptance/lane-{lane ^ idx}.xml": (
                "<testsuite>" + _case(name, lines[lane]) + "</testsuite>"
            )
            for lane, name in enumerate(names)
        }
        checks.append(
            BuildCheck(
                project_sha256=f"version-{idx}",
                verification_sha256=files_hash(suite.files),
                runtime_id="react-fastapi",
                runtime_sha256="runtime",
                executor_sha256="executor",
                image_id="image",
                acceptance_boundary="isolated_http",
                attempt=idx,
                exit_code=1,
                timed_out=False,
                tests_run=2,
                failures=2,
                errors=0,
                skipped=0,
                log="",
                latency_ms=1,
                failed_test_names=list(names),
                executed_test_ids=["TC-001", "TC-002"],
                test_reports=reports,
            )
        )
    return SimpleNamespace(
        checks=checks,
        verification=suite,
        verification_revisions=[],
        diagnoses=[SimpleNamespace(category="application")],
    )


class AssertionProgressTests(unittest.TestCase):
    def test_later_statements_after_both_assertions_survive_lane_changes(self):
        self.assertTrue(_can_retry_source_failure(_bundle()))
        self.assertTrue(_can_retry_source_failure(_bundle(current=(5, 10))))

    def test_line_noise_stalls_and_regressions_are_not_progress(self):
        for lines in ((3, 9), (4, 9), (3, 10), (2, 10), (4, 12), (4, 500)):
            with self.subTest(lines=lines):
                self.assertFalse(_can_retry_source_failure(_bundle(current=lines)))
        self.assertFalse(
            _can_retry_source_failure(_bundle(previous=(4, 9), current=(5, 10)))
        )

    def test_no_progress_from_missing_duplicate_or_malformed_failure_frames(self):
        for value in (
            "<testsuite/>",
            "not xml",
            _case("test_gate", 4),
            _case("test_detail", 10).replace("test_actions.py", "helpers.py"),
            _case("test_detail", 10).replace("in test_detail", "in helper"),
        ):
            with self.subTest(value=value):
                bundle = _bundle()
                bundle.checks[-1].test_reports["acceptance/lane-0.xml"] = value
                self.assertFalse(_can_retry_source_failure(bundle))

    def test_reworded_failure_and_mismatched_case_scope_do_not_grant_retries(self):
        bundle = _bundle(current=(3, 9))
        for key, xml in bundle.checks[-1].test_reports.items():
            bundle.checks[-1].test_reports[key] = xml.replace("comparison", "new value")
        self.assertFalse(_can_retry_source_failure(bundle))
        bundle = _bundle()
        for check in bundle.checks:
            check.executed_test_ids = ["TC-001", "TC-003"]
        self.assertFalse(_can_retry_source_failure(bundle))

    def test_different_branches_cannot_show_forward_progress(self):
        bundle = _bundle()
        bundle.verification.files[0].content = SOURCE.replace(
            "with client:", "if client:"
        )
        for check in bundle.checks:
            check.verification_sha256 = files_hash(bundle.verification.files)
        self.assertFalse(_can_retry_source_failure(bundle))

    def test_no_retry_on_changed_inputs_incomplete_checks_or_other_diagnosis(self):
        for field, value in (
            ("project_sha256", "version-0"),
            ("image_id", "new"),
            ("runtime_sha256", "new"),
            ("executor_sha256", "new"),
            ("failed_test_names", ["test_gate", "new_failure"]),
            ("executed_test_ids", ["TC-001"]),
            ("errors", 1),
            ("skipped", 1),
            ("tests_run", 1),
            ("failures", 3),
            ("timed_out", True),
            ("purpose", "negative_control"),
        ):
            with self.subTest(field=field):
                bundle = _bundle()
                setattr(bundle.checks[-1], field, value)
                self.assertFalse(_can_retry_source_failure(bundle))
        bundle = _bundle()
        bundle.diagnoses[-1].category = "verification"
        self.assertFalse(_can_retry_source_failure(bundle))
        bundle = _bundle()
        bundle.verification.files[0].content += "# changed\n"
        self.assertFalse(_can_retry_source_failure(bundle))
