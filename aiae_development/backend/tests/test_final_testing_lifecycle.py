"""Exercise executed final evidence, explicit QA review and artifact preview."""

from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.build import handover
from core.v1.services.build.business_uat import UATCaseScope, UATScope
from core.v1.services.build.final_testing import FinalTestingService
from model.database.v1 import Execution
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.errors import ConflictError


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

    async def test_recovery_does_not_rerun_but_a_new_command_does(self):
        _, final_id = await self.completed_build()
        execution = await self.session.scalar(
            select(Execution).where(Execution.output_artifact_id == UUID(final_id))
        )
        runner = AsyncMock(
            return_value=self.output.checks[-1].model_copy(
                update={
                    "test_reports": {
                        "acceptance/report.xml": (
                            '<testsuite><testcase name="test_home"/></testsuite>'
                        )
                    },
                }
            )
        )
        with patch(
            "core.v1.services.build.final_testing.DockerBuildRunner.check", runner
        ):

            async def run(correlation_id):
                return await FinalTestingService.generate(
                    self.session,
                    self.principal,
                    self.system.id,
                    UUID(execution.thread_id),
                    self.storage,
                    correlation_id,
                )

            recovered = await run(execution.correlation_id)
            self.assertEqual(str(recovered.artifact_id), final_id)
            runner.assert_not_awaited()
            rerun = await run(uuid4())
            self.assertNotEqual(rerun.artifact_id, recovered.artifact_id)
            runner.assert_awaited_once()

    async def test_legacy_uat_is_explicit_and_previews_reuse_one_qualified_package(
        self,
    ):
        build_id, final_id = await self.completed_build()
        accepted = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertNotIn("workflow_failed", accepted.text, accepted.text)
        build = f"/systems/{self.system.id}/builds/{build_id}"
        scope = UATScope(
            cases=[
                UATCaseScope(
                    test_id="TC-001",
                    audience="technical",
                    workflow=None,
                    reason="Technical fixture.",
                )
            ]
        )
        with (
            patch.object(
                handover, "read_business_uat_scope", side_effect=[None, scope]
            ),
            patch.object(
                handover, "business_uat_scope", AsyncMock(return_value=scope)
            ) as prepare,
            patch.object(
                handover, "_assemble_package", wraps=handover._assemble_package
            ) as assemble,
        ):
            cold = await self.client.get(build + "/handover-preview")
            self.assertEqual(cold.json(), {"preparation_required": True})
            prepare.assert_not_awaited()
            self.assertEqual(
                (await self.client.post(build + "/handover/prepare-uat")).status_code,
                204,
            )
            prepare.assert_awaited_once()
            index = await self.client.get(build + "/handover-preview")
            self.assertEqual(index.status_code, 200, index.text)
            self.assertEqual(
                (
                    await self.client.get(
                        build + "/handover-preview", params={"path": "uat-sheet.csv"}
                    )
                ).status_code,
                200,
            )
            self.assertEqual(
                (await self.client.get(build + "/handover.zip")).status_code, 200
            )
            self.assertEqual(
                assemble.await_count, 2
            )  # One unprepared response, one completed ZIP.
            with patch(
                "core.v1.services.build.final_evidence.approved_final_report",
                AsyncMock(side_effect=ConflictError("Approval is no longer current.")),
            ):
                self.assertEqual(
                    (await self.client.get(build + "/handover-preview")).status_code,
                    409,
                )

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
