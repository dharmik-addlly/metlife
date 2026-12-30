"""Git completion alone cannot fabricate pack integrity or business UAT results."""

import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from core.v1.services.build.acceptance_reporting import automated_coverage
from core.v1.services.build.business_uat import UATCaseScope, UATScope
from core.v1.services.build.handover import (
    _cached_workbook,
    acceptance_results,
    uat_csv,
)
from core.v1.services.build.handover_validation import qualify_handover_entries
from core.v1.services.build.package_manifest import PackageManifest
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import BuildBundle, PlatformVerificationCase
from core.v1.services.build.validation import files_hash
from tests.test_build import project, verification
from tests.test_build_resilience import check
from utils.v1.errors import ConflictError


class HandoverArchiveCacheTests(unittest.IsolatedAsyncioTestCase):
    def test_export_cache_recovers_corruption_and_separates_schema_changes(self):
        with (
            TemporaryDirectory() as temp,
            patch(
                "core.v1.services.build.handover.dataset_workbook",
                side_effect=[b"one", b"recovered", b"renamed"],
            ) as generate,
        ):
            root = Path(temp)
            self.assertEqual(_cached_workbook(root, "dataset", {}), b"one")
            self.assertEqual(_cached_workbook(root, "dataset", {}), b"one")
            [saved] = (root / "exports").iterdir()
            saved.write_bytes(saved.read_bytes()[:-1] + b"x")
            self.assertEqual(_cached_workbook(root, "dataset", {}), b"recovered")
            self.assertEqual(
                _cached_workbook(root, "dataset", {"id": "label"}), b"renamed"
            )
            self.assertEqual(generate.call_count, 3)

    async def test_verified_download_reuses_entries_and_rebuilds_a_changed_zip(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "approved.json"
            item = ("project/start", b"checked", True)
            first = PackageManifest.publish(path, [item], {})
            archive = await first.archive(None)
            saved = archive.read_bytes()
            manifest = PackageManifest.load(path, {})
            with patch.object(manifest, "read", side_effect=AssertionError("rebuilt")):
                self.assertEqual(await manifest.archive(None), archive)
            archive.write_bytes(b"bad zip".ljust(len(saved)))
            self.assertEqual((await manifest.archive(None)).read_bytes(), saved)
            with ZipFile(archive) as recovered:
                self.assertEqual(recovered.read(item[0]), item[1])
                self.assertEqual(
                    recovered.getinfo(item[0]).external_attr >> 16, 0o100755
                )
            other = path.with_name("unrelated.json")
            other.write_bytes(path.read_bytes())
            self.assertIsNone(PackageManifest.load(other, {}))


class HandoverValidationTests(unittest.TestCase):
    def setUp(self):
        source, suite = project(), verification()
        suite.platform_cases = [
            PlatformVerificationCase(
                test_id="TC-002",
                requirement_ids=["REQ-001"],
                capability="delivery.handover",
                rationale="Controller-owned final handover outcome",
            )
        ]
        result = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "test_reports": {
                    "acceptance/report.xml": (
                        '<testsuite><testcase name="test_home"/></testsuite>'
                    )
                },
            }
        )
        self.bundle = BuildBundle(
            prompt_version="fixture",
            inputs=[],
            status="checks_passed",
            project=source,
            verification=suite,
            checks=[result],
            model_calls=0,
            latency_ms=0,
            workspace_key="a" * 32,
        )
        self.scope = UATScope(
            cases=[
                UATCaseScope(
                    test_id="TC-001",
                    audience="business",
                    workflow="Product action",
                    reason="User-visible outcome",
                ),
                UATCaseScope(
                    test_id="TC-002",
                    audience="technical",
                    workflow=None,
                    reason="Platform handover evidence",
                ),
            ]
        )
        self.baseline = (
            "## TC-001 · Product action\n\n- **Requirements:** REQ-001\n"
            "- **Steps:**\n1. Use screen\n"
            "- **Expected result:** Expected outcome\n\n"
            "## TC-002 · Handover\n\n- **Requirements:** REQ-001\n"
            "- **Steps:**\n1. Export pack\n"
            "- **Expected result:** Verified pack\n"
        )
        self.delivery = dict(
            status="merged",
            source_sha256=files_hash(source.files),
            tests_gate_passed=True,
            source_policy_passed=True,
            other_refs_unchanged=True,
            case_results={},
        )

    def archive(self, *, tampered=False, uat_pass=False):
        files = [
            (
                "project/" + f.path,
                f.content + ("tampered" if tampered else ""),
                f.executable,
            )
            for f in self.bundle.project.files
        ]
        with ZipFile(BytesIO(BuildReader.qa_zip(self.bundle))) as qa:
            files += [
                (
                    "qa/" + entry.filename,
                    qa.read(entry).decode(),
                    bool(entry.external_attr >> 16 & 0o111),
                )
                for entry in qa.infolist()
            ]
        uat = uat_csv(self.bundle, self.baseline, scope=self.scope)
        if uat_pass:
            uat = uat.replace("not_run", "passed")
        files += [
            ("uat-sheet.csv", uat, False),
            (
                "handover-summary.json",
                json.dumps({"source_sha256": self.delivery["source_sha256"]}),
                False,
            ),
        ]
        return BuildReader._zip(
            qualify_handover_entries(
                self.bundle, self.baseline, self.scope, self.delivery, files
            )
        )

    def test_only_verified_actual_archive_qualifies_handover(self):
        self.assertEqual(
            acceptance_results(self.bundle, self.delivery)[-1]["automated_result"],
            "not_run",
        )
        data = self.archive()
        with ZipFile(BytesIO(data)) as archive:
            summary = json.loads(archive.read("handover-summary.json"))
            self.assertEqual(summary["acceptance_pass_percentage"], 100)
            self.assertTrue(summary["automated_coverage"]["complete"])
            self.assertEqual(summary["handover_evidence"]["business_uat"], "not_run")
            self.assertEqual(summary["handover_evidence"]["verified_case_links"], 2)
            self.assertNotIn("TC-002", archive.read("uat-sheet.csv").decode())
        self.assertEqual(self.delivery["case_results"], {})

    def test_unverified_platform_check_is_a_gap_until_actual_delivery(self):
        cases = acceptance_results(self.bundle, self.delivery)
        coverage = automated_coverage(self.bundle, cases)
        self.assertFalse(coverage["complete"])
        self.assertEqual(coverage["unverified_requirement_ids"], ["REQ-001"])
        self.assertEqual(coverage["unverified_test_ids"], ["TC-002"])
        self.assertEqual(automated_coverage(self.bundle, cases[:1]), coverage)
        tampered = dict(
            cases[-1], automated_result="passed", requirement_ids=["REQ-002"]
        )
        self.assertEqual(
            automated_coverage(self.bundle, [cases[0], tampered]), coverage
        )
        cases[-1]["automated_result"] = "passed"
        self.bundle.project.tasks[0].requirement_ids.append("REQ-002")
        self.assertEqual(
            automated_coverage(self.bundle, cases)["unverified_requirement_ids"],
            ["REQ-002"],
        )

    def test_archive_integrity_without_delivery_specific_cases(self):
        self.bundle.verification.platform_cases.clear()
        self.scope.cases = self.scope.cases[:1]
        self.baseline = self.baseline.split("## TC-002")[0]
        self.delivery["status"] = "unconfigured"
        self.archive()
        with self.assertRaisesRegex(ConflictError, "tested bundle"):
            self.archive(tampered=True)
        self.bundle.checks[-1].verification_sha256 = "0" * 64
        with self.assertRaisesRegex(ConflictError, "tested source"):
            self.archive()

    def test_handover_rejects_a_changed_requirement_link(self):
        suite = self.bundle.verification
        suite.cases[0].requirement_ids = ["REQ-002"]
        with self.assertRaisesRegex(ConflictError, "case links differ"):
            self.archive()

    def test_source_mutation_and_fabricated_business_results_are_rejected(self):
        for options in ({"tampered": True}, {"uat_pass": True}):
            with self.subTest(options=options), self.assertRaises(ConflictError):
                self.archive(**options)
