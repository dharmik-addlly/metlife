"""Require complete checked evidence before routing pytest failures locally."""

import unittest
from unittest.mock import AsyncMock

from core.v1.services.build.diagnosis import diagnose_failure
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildDiagnosis, ProjectFile
from core.v1.services.build.validation import files_hash
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, verification
from tests.test_build_resilience import check


class DeveloperAssertions(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source = project()
        self.path = "backend/tests/test_access.py"
        self.source.files.append(
            ProjectFile(
                path=self.path,
                content=(
                    "def test_deny():\n    assert denied == 403\n"
                    "def test_list():\n    assert listed == 200\n"
                ),
            )
        )
        self.report = (
            '<testsuite><testcase classname="backend.tests.test_access" '
            'name="test_deny"><failure>\n&gt; assert denied == 403\n'
            f"E assert 405 == 403\n{self.path}:2: AssertionError"
            '</failure></testcase><testcase classname="backend.tests.test_access" '
            'name="test_list"><failure>\n&gt; assert listed == 200\n'
            f"E assert 404 == 200\n{self.path}:4: AssertionError"
            "</failure></testcase></testsuite>"
        )
        self.result = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(self.source.files),
                "tests_run": 2,
                "failures": 2,
                "test_reports": {"developer/backend.xml": self.report},
            }
        )
        self.request = initial_request(build_evidence())
        self.provider = AsyncMock()
        self.provider.generate.return_value = _agent_result(
            BuildDiagnosis(
                category="application",
                explanation="Requires investigation",
                affected_paths=["app.py"],
                evidence="Developer test output",
            ),
            "diagnosis",
        )

    async def assess(self, **changes):
        self.provider.generate.reset_mock()
        return await diagnose_failure(
            self.provider,
            self.request,
            self.source,
            self.result.model_copy(update=changes),
            verification(),
        )

    async def test_whole_batch_is_reported_before_acceptance_runs(self):
        blocked = (
            "Native evidence rejected: Missing native acceptance report: "
            "acceptance.xml; Native reports did not execute every frozen "
            "acceptance case."
        )
        for update in ({}, {"errors": 1, "log": blocked}):
            local = await self.assess(**update)
            self.provider.generate.assert_not_awaited()
            self.assertEqual(local.category, "application")
            self.assertEqual(local.affected_paths, [self.path])
            for text in ("test_deny", "test_list", "405 == 403", "404 == 200"):
                self.assertIn(text, local.evidence)
            self.assertFalse(self.result.passed)

    async def test_ambiguous_or_partial_results_keep_independent_diagnosis(self):
        for change in (
            {"errors": 1, "log": "Native evidence rejected: Malformed XML."},
            {"failures": 1},
            {"skipped": 1},
            {"project_sha256": "a" * 64},
            {"executed_test_ids": ["TC-001"]},
            {"test_reports": {"acceptance/tests.xml": self.report}},
            {"purpose": "negative_control"},
        ):
            with self.subTest(change=change):
                await self.assess(**change)
                self.provider.generate.assert_awaited_once()

    async def test_no_subset_or_truncated_group_proves_ownership(self):
        for old, new in (
            ("test_list", "test_other"),
            ("test_list", "test_deny"),
            (":4:", ":2:"),
            ("listed == 200", "listed == 201"),
            ("404 == 200", "x" * 3000),
            ("&gt; assert listed", "assert listed"),
            ("<failure>", "<error>"),
        ):
            with self.subTest(old=old):
                report = self.report.replace(old, new)
                if new == "<error>":
                    report = report.replace("</failure>", "</error>")
                await self.assess(test_reports={"developer/backend.xml": report})
                self.provider.generate.assert_awaited_once()
