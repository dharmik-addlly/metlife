"""Exercise executed final evidence, explicit QA review and artifact preview."""

from unittest.mock import AsyncMock, patch

from tests.build_lifecycle_fixture import BuildLifecycleCase


class FinalTestingLifecycleTests(BuildLifecycleCase):
    async def completed_build(self):
        _, build_id = await self.start_build()
        response = await self._stream(
            dict(action="decide_build", artifact_id=build_id, decision="approve")
        )
        self.assertNotIn("workflow_failed", response.text, response.text)
        final_id = self._event_data(response, "final_tests_completed")[
            "final_tests_artifact_id"
        ]
        return build_id, final_id

    async def test_final_execution_then_qa_approval_unlocks_full_handover_preview(self):
        build_id, final_id = await self.completed_build()
        report = await self.client.get(
            f"/systems/{self.system.id}/final-tests/{final_id}"
        )
        self.assertEqual(report.status_code, 200, report.text)
        self.assertTrue(report.json()["passed"])
        self.assertEqual(report.json()["passed_cases"], 1)
        self.assertIsNone(report.json()["business_accuracy"])
        blocked = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview"
        )
        self.assertEqual(blocked.status_code, 409, blocked.text)
        # Native final evidence and its decision remain usable during model outages.
        self.provider = None
        accepted = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertNotIn("workflow_failed", accepted.text, accepted.text)
        preview = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview"
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        paths = {i["path"] for i in preview.json()["files"]}
        self.assertTrue(
            {
                "prototype/index.html",
                "qa/final-test-report.json",
                "workflow-metrics.json",
                "uat-sheet.csv",
            }
            <= paths
        )
        entry = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
            params={"path": "prototype/index.html"},
        )
        self.assertIn("html", entry.json()["content"])
        uat_csv = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
            params={"path": "uat-sheet.csv", "download": "true"},
        )
        self.assertEqual(uat_csv.status_code, 200, uat_csv.text)
        self.assertTrue(uat_csv.headers["content-type"].startswith("text/csv"))
        self.assertEqual(
            uat_csv.headers["content-disposition"],
            "attachment; filename*=UTF-8''uat-sheet.csv",
        )
        missing = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
            params={"path": "../../.env"},
        )
        self.assertEqual(missing.status_code, 404)

    async def test_failed_final_run_remains_readable_and_has_no_approval(self):
        failed = self.output.checks[-1].model_copy(
            update={
                "exit_code": 1,
                "failures": 1,
                "test_reports": {
                    "acceptance/report.xml": '<testsuite><testcase name="'
                    + self.output.verification.cases[0].test_name
                    + '"><failure/></testcase></testsuite>'
                },
            }
        )
        with patch(
            "core.v1.services.build.final_testing.DockerBuildRunner.check",
            AsyncMock(return_value=failed),
        ):
            _, final_id = await self.completed_build()
        saved = await self.client.get(
            f"/systems/{self.system.id}/final-tests/{final_id}"
        )
        self.assertFalse(saved.json()["passed"])
        self.assertEqual(saved.json()["failed_cases"], 1)
        versions = await self.client.get(f"/systems/{self.system.id}/final-tests")
        self.assertEqual(versions.json()[0]["approvals"], [])
        rejected = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertEqual(rejected.status_code, 409)
