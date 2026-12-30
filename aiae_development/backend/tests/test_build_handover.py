"""Ensure UAT is never fabricated from model assertions or developer test success."""

import csv
import json
import unittest
from dataclasses import replace
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock

from openpyxl import load_workbook

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.acceptance_reporting import regression_cases_passed
from core.v1.services.build.business_uat import UATCaseScope, UATScope
from core.v1.services.build.handover import (
    acceptance_results,
    case_csv,
    dataset_workbook,
    uat_csv,
)
from core.v1.services.build.handover_preview import spreadsheet_preview
from core.v1.services.build.model_generation import BuildProvider, generate_checked
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import DeferredAcceptanceCase
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, verification
from utils.v1.errors import ConflictError


class HandoverTests(unittest.TestCase):
    def test_deferred_optional_case_stays_visible_as_not_run(self):
        baseline = (
            "TC-001: REQ-001: Check the endpoint.\n"
            "## TC-002 · Check held action\n- **Requirements:** REQ-001\n"
            "- **Mandatory:** No\n- **Preconditions:**\n"
            "- Blocked until: Governance approves the policy.\n- **Steps:**\n1. Act.\n"
        )
        bundle = SimpleNamespace(
            verification=verification(),
            task_results=[],
            checks=[
                SimpleNamespace(
                    test_reports={
                        "acceptance/test.xml": (
                            '<testsuite><testcase name="test_home"/></testsuite>'
                        )
                    }
                )
            ],
            deferred_cases=[
                DeferredAcceptanceCase(
                    test_id="TC-002",
                    requirement_ids=["REQ-001"],
                    reason="Governance approves the policy.",
                )
            ],
        )
        _, deferred = list(
            csv.DictReader(StringIO(case_csv(bundle, baseline, scope=None)))
        )
        self.assertEqual(deferred["Test ID"], "TC-002")
        self.assertEqual(deferred["Automated result"], "not_run")
        self.assertEqual(deferred["Notes"], "Governance approves the policy.")
        self.assertEqual(acceptance_results(bundle)[1]["automated_result"], "not_run")
        self.assertTrue(
            regression_cases_passed(bundle, acceptance_results(bundle), merged=False)
        )
        with self.assertRaisesRegex(ConflictError, "approved test holds"):
            case_csv(
                bundle,
                baseline.replace("**Mandatory:** No", "**Mandatory:** Yes"),
                scope=None,
            )

    def test_dataset_workbook_exports_literal_values(self):
        content = json.dumps(
            {
                "title": "Approved synthetic data",
                "tables": [
                    {
                        "entity_id": "leads",
                        "columns": ["id", "label"],
                        "rows": [[1, "=1+1"]],
                        "record_count_rationale": "One example.",
                    }
                ],
                "scenario_coverage": [],
                "limitations": [],
            }
        )
        output = dataset_workbook(content)
        self.assertIsNotNone(output)
        workbook = load_workbook(BytesIO(output))
        self.assertEqual(workbook["leads"]["A2"].value, 1)
        self.assertEqual(workbook["leads"]["B2"].value, "=1+1")
        self.assertEqual(workbook["leads"]["B2"].data_type, "s")
        named = dataset_workbook(content, {"leads": "Lead records"})
        [sheet] = spreadsheet_preview("dataset/test-data.xlsx", named)
        self.assertEqual(sheet["name"], "Lead records")
        self.assertEqual(sheet["columns"], ["id", "label"])
        self.assertEqual(sheet["rows"], [[1, "=1+1"]])
        self.assertIsNone(dataset_workbook("Older dataset brief"))

    def test_dataset_workbook_reports_a_deferred_case_without_seed_instructions(self):
        content = json.dumps(
            {
                "title": "Operational QA",
                "tables": [],
                "scenario_coverage": [
                    {
                        "test_id": "TC-001",
                        "rows": [],
                        "disposition": "blocked",
                        "reason": "Collect monthly deployment telemetry.",
                    }
                ],
                "limitations": [],
            }
        )
        workbook = load_workbook(BytesIO(dataset_workbook(content)))
        self.assertEqual(workbook["Test setup"]["B2"].value, "Deferred")
        self.assertEqual(
            workbook["Test setup"]["D2"].value, "Collect monthly deployment telemetry."
        )

    def test_csv_preview_preserves_commas_and_newlines_inside_cells(self):
        [sheet] = spreadsheet_preview(
            "uat-sheet.csv",
            b'ID,Notes\r\nTC-001,"Step one, then step two\r\nExpected result"\r\n',
        )
        self.assertEqual(sheet["columns"], ["ID", "Notes"])
        self.assertEqual(
            sheet["rows"], [["TC-001", "Step one, then step two\r\nExpected result"]]
        )

    def test_platform_case_requires_matching_executed_delivery_evidence(self):
        from core.v1.services.build.schemas import PlatformVerificationCase
        from core.v1.services.build.validation import files_hash

        suite = verification()
        suite.platform_cases = [
            PlatformVerificationCase(
                test_id="TC-002",
                requirement_ids=["REQ-001"],
                capability="git.development_only",
                rationale="Real repository writes",
            )
        ]
        bundle = SimpleNamespace(
            verification=suite,
            project=project(),
            checks=[SimpleNamespace(test_reports={})],
            deferred_cases=[],
        )
        self.assertEqual(acceptance_results(bundle)[1]["automated_result"], "not_run")
        delivery = {
            "status": "merged",
            "case_results": {
                "TC-002": {
                    "status": "passed",
                    "capability": "git.development_only",
                    "source_sha256": "wrong",
                }
            },
        }
        self.assertEqual(
            acceptance_results(bundle, delivery)[1]["automated_result"], "not_run"
        )
        delivery["case_results"]["TC-002"]["source_sha256"] = files_hash(
            bundle.project.files
        )
        self.assertEqual(
            acceptance_results(bundle, delivery)[1]["automated_result"], "passed"
        )
        bundle.checks[-1].test_reports = {
            "acceptance/test.xml": '<testsuite><testcase name="test_home"/></testsuite>'
        }
        rows = acceptance_results(bundle, delivery)
        self.assertTrue(regression_cases_passed(bundle, rows[::-1], merged=True))
        self.assertFalse(regression_cases_passed(bundle, rows[:1], merged=True))
        self.assertFalse(regression_cases_passed(bundle, [*rows, rows[0]], merged=True))
        self.assertFalse(
            regression_cases_passed(bundle, acceptance_results(bundle), merged=True)
        )
        suite.platform_cases[0].capability = "delivery.handover"
        self.assertTrue(
            regression_cases_passed(bundle, acceptance_results(bundle), merged=True)
        )

    def test_native_failure_and_missing_case_do_not_become_uat_passes(self):
        suite = verification()
        name = suite.cases[0].test_name
        check = SimpleNamespace(
            test_reports={
                "acceptance/report.xml": (
                    f'<testsuite><testcase name="{name}">'
                    "<failure/></testcase></testsuite>"
                )
            }
        )
        bundle = SimpleNamespace(
            verification=suite, checks=[check], task_results=[], deferred_cases=[]
        )
        self.assertEqual(acceptance_results(bundle)[0]["automated_result"], "failed")
        check.test_reports = {
            "acceptance/report.xml": f'<testsuite><testcase name="{name}">'
            '<skipped message="Runtime capability unavailable"/></testcase></testsuite>'
        }
        skipped = acceptance_results(bundle)[0]
        self.assertEqual(skipped["automated_result"], "skipped")
        self.assertEqual(
            skipped["diagnostics"][0]["message"], "Runtime capability unavailable"
        )
        check.test_reports = {
            "developer/report.xml": f'<testsuite><testcase name="{name}"/></testsuite>'
        }
        self.assertEqual(acceptance_results(bundle)[0]["automated_result"], "not_run")
        check.test_reports = {
            "acceptance/report.xml": f'<testsuite><testcase name="{name}"/></testsuite>'
        }
        baseline = (
            "## TC-001 · =unsafe spreadsheet title\n\n- **Steps:**\n"
            "1. Execute actual operation\n- **Expected result:** Expected state\n"
        )
        scope = UATScope(
            cases=[
                UATCaseScope(
                    test_id="TC-001",
                    audience="business",
                    workflow="User workflow",
                    reason="A user-visible outcome",
                )
            ]
        )
        row = list(csv.DictReader(StringIO(uat_csv(bundle, baseline, scope=scope))))[0]
        self.assertNotIn("Automated result", row)
        self.assertEqual(row["Business UAT"], "not_run")
        self.assertTrue(row["Scenario"].startswith("'="))
        technical = list(
            csv.DictReader(StringIO(case_csv(bundle, baseline, scope=None)))
        )[0]
        self.assertEqual(technical["Automated result"], "passed")


class FeedbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_repair_measures_fewer_findings_and_retains_failed_invocation_trace(
        self,
    ):
        request = replace(
            initial_request(build_evidence()), response_schema=type(project())
        )
        outputs = [project(), project()]
        outputs[1].title = "Repaired project"
        upstream = SimpleNamespace(
            generate=AsyncMock(side_effect=[_agent_result(p, "qa") for p in outputs])
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Required check",
                    candidate_location="app.py",
                    status="missing",
                    explanation="Not implemented",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key=None,
                    location="app.py",
                    issue="Missing check",
                    evidence="Required outcome",
                    correction="Implement the required check",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        checked = 0

        def validate(value):
            nonlocal checked
            checked += 1
            if checked == 1:
                raise QualityReviewError(review)

        with TemporaryDirectory() as tmp:
            provider = BuildProvider(upstream, [], Path(tmp) / "trace.json")
            await generate_checked(provider, request, validate)
            saved = json.loads((Path(tmp) / "trace.json").read_text())
        self.assertEqual(len(saved["calls"]), 2)
        self.assertEqual(
            [row["blocking_findings"] for row in saved["feedback"]], [1, 0]
        )
        self.assertTrue(saved["feedback"][1]["improved_from_previous"])
