"""Exercise executed final evidence, explicit QA review and artifact preview."""

import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4
from zipfile import ZipFile

from sqlalchemy import event, select, update
from sqlalchemy.orm import with_loader_criteria

from core.v1.services.agents.jobs import AgentRunWorker
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.build import handover
from core.v1.services.build.business_uat import UATCaseScope, UATScope
from core.v1.services.build.final_testing import FinalTestingService
from core.v1.services.build.generation import BuildGenerationService
from core.v1.services.lifecycle import ArtifactDecisionService
from core.v1.services.lifecycle.artifact_decision_service import _queue_next_stage
from core.v1.services.system import SystemService
from core.v1.services.workspace import AccessService
from model.api.v1.delivery_stage import DecideFinalTestsAction
from model.api.v1.system import SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    Approval,
    ArtifactObject,
    AuditEvent,
    Execution,
)
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.connections import database
from utils.v1.constant import EVENT_REQUIREMENTS_DECISION_RECORDED
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ReviewGate,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, ConflictError


class FinalTestingLifecycleTests(BuildLifecycleCase):
    async def _queued_final_approval(self):
        build_id, final_id = await self.completed_build()
        system_id = self.system.id

        @event.listens_for(self.session.sync_session, "do_orm_execute")
        def isolate_queue_reads(execution):
            if execution.is_select:
                execution.statement = execution.statement.options(
                    with_loader_criteria(
                        AgentRun,
                        lambda run: run.system_id == system_id,
                        include_aliases=True,
                    )
                )

        @asynccontextmanager
        async def fixture_session():
            yield self.session

        run = await AgentRunService.submit(
            self.session,
            self.principal,
            system_id,
            DecideFinalTestsAction(
                action="decide_final_tests",
                artifact_id=UUID(final_id),
                conversation_id=self.conversation.id,
                decision="approve",
            ),
            uuid4(),
        )
        worker = AgentRunWorker(
            SimpleNamespace(session=fixture_session),
            self.graph,
            None,
            self.storage,
            worker_id="final-approval-test",
            lease_seconds=120,
            poll_seconds=1,
        )
        return worker, run.id, build_id

    async def test_one_click_approval_recovers_from_worker_value_error(self):
        worker, run_id, build_id = await self._queued_final_approval()

        async def fail_before_approval(*args, **kwargs):
            raise ValueError

        with (
            self.assertLogs(
                "core.v1.services.agents.jobs.worker_state", level="WARNING"
            ) as logs,
            patch.object(ArtifactDecisionService, "decide", fail_before_approval),
        ):
            await worker.run_once()
        self.assertIn("fail_before_approval", "\n".join(logs.output))
        stored = await self.session.get(AgentRun, run_id, populate_existing=True)
        self.assertEqual(stored.status, "queued")
        self.assertEqual(stored.current_step, "stage_retry_scheduled")
        self.assertIsNone(stored.lease_expires_at)

        with patch.object(
            ArtifactDecisionService, "decide", wraps=ArtifactDecisionService.decide
        ) as retried:
            await worker.run_once()
        retried.assert_awaited_once()
        await self.session.refresh(stored)
        self.assertEqual(stored.status, "completed")
        self.assertEqual(stored.attempt_count, 2)
        events = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run_id)
            )
        )
        self.assertIn("final_tests_approval_recorded", events)
        self.assertNotIn("workflow_failed", events)
        audit = list(
            await self.session.scalars(
                select(AuditEvent.id).where(
                    AuditEvent.correlation_id == stored.correlation_id,
                    AuditEvent.event_type == EVENT_REQUIREMENTS_DECISION_RECORDED,
                )
            )
        )
        self.assertEqual(len(audit), 1)
        response = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview"
        )
        self.assertEqual(response.status_code, 200)

    async def test_permanent_worker_error_does_not_loop_or_approve(self):
        worker, run_id, build_id = await self._queued_final_approval()
        with (
            self.assertLogs("core.v1.services.agents.jobs.worker_state"),
            patch.object(ArtifactDecisionService, "decide", side_effect=ValueError),
        ):
            await worker.run_once()
            stored = await self.session.get(AgentRun, run_id, populate_existing=True)
            self.assertEqual(stored.status, "queued")
            self.assertIsNone(stored.lease_expires_at)
            await worker.run_once()
        await self.session.refresh(stored)
        self.assertEqual(stored.status, "failed")
        self.assertEqual(stored.attempt_count, 2)
        # The worker rollback expires the shared fixture session's System.
        response = await self.client.get(
            f"/systems/{stored.system_id}/builds/{build_id}/handover-preview"
        )
        self.assertEqual(response.status_code, 409)

    async def test_named_reviewer_can_approve_build_and_testing_without_owner_role(
        self,
    ):
        suffix = uuid4().hex
        admin = self.principal
        person = await AccessService.add_workspace_member(
            self.session,
            admin,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="named-build-reviewer",
                object_id=suffix,
                email=f"{suffix}@example.com",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        self.session.add(
            AccessAssignment(
                system_id=self.system.id,
                user_id=person.user_id,
                role_key=RoleKey.REVIEWER,
                status=AssignmentStatus.ACTIVE,
                is_primary=False,
                assigned_by_id=admin.user_id,
            )
        )
        await self.session.commit()
        await SystemService.update(
            self.session,
            admin,
            self.system.id,
            SystemUpdateRequest(
                review_gate_approvers={
                    gate: person.user_id
                    for gate in (ReviewGate.BUILD, ReviewGate.FINAL_TESTS)
                }
            ),
            uuid4(),
        )
        self.principal = admin.model_copy(
            update={
                "user_id": person.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        with self.assertRaises(AuthorizationError):
            await BuildGenerationService.require_builder(
                self.session, self.principal, self.system.id
            )
        plan = next(
            item for item in self.input_artifacts if item.kind == "implementation_plan"
        )
        forged = await self._stream(
            {"action": "start_build", "_approved_plan_id": str(plan.id)}
        )
        self.assertEqual(forged.status_code, 422)
        with patch(
            "core.v1.services.lifecycle.artifact_decision_service.BuildConfig",
            return_value=self.settings,
        ):
            await _queue_next_stage(
                self.session,
                self.principal,
                self.system.id,
                plan.id,
                plan.kind,
                uuid4(),
            )
        run = await self.session.scalar(
            select(AgentRun).where(
                AgentRun.system_id == self.system.id, AgentRun.action == "start_build"
            )
        )
        self.assertEqual(run.request_payload["_approved_plan_id"], str(plan.id))
        worker = AgentRunWorker(
            database,
            self.graph,
            lambda: None,
            self.storage,
            worker_id="test-reviewer",
            lease_seconds=120,
            poll_seconds=1,
        )
        with (
            patch.object(worker, "_record_event", new_callable=AsyncMock) as emit,
            patch.object(worker, "_complete", new_callable=AsyncMock),
        ):
            await worker.execute_claimed(
                self.session, run, self.principal, self.provider
            )
        events = {call.args[1]: call.args[2] for call in emit.await_args_list}
        self.assertNotIn("workflow_failed", events, events)
        build_id = events["build_completed"]["build_artifact_id"]
        response = await self._stream(
            {
                "action": "decide_build",
                "artifact_id": build_id,
                "decision": "approve",
                "conversation_id": str(run.conversation_id),
            }
        )
        self.assertNotIn("workflow_failed", response.text, response.text)
        final_id = self._event_data(response, "final_tests_completed")[
            "final_tests_artifact_id"
        ]
        accepted = await self._stream(
            {
                "action": "decide_final_tests",
                "artifact_id": final_id,
                "decision": "approve",
                "conversation_id": str(run.conversation_id),
            }
        )
        self.assertNotIn("workflow_failed", accepted.text, accepted.text)
        rows = list(
            await self.session.scalars(
                select(Approval).where(
                    Approval.subject_id.in_([UUID(build_id), UUID(final_id)]),
                    Approval.status == ApprovalStatus.APPROVED,
                )
            )
        )
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row.approver_id == person.user_id for row in rows))
        preview = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview"
        )
        self.assertEqual(preview.status_code, 200, preview.text)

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

    async def test_recovery_refuses_invalidated_review_without_reexecuting(self):
        _, final_id = await self.completed_build()
        execution = await self.session.scalar(
            select(Execution).where(Execution.output_artifact_id == UUID(final_id))
        )
        approvals = await self.session.scalars(
            select(Approval).where(Approval.subject_id == UUID(final_id))
        )
        for approval in approvals:
            approval.invalidated_at = datetime.now(UTC)
        await self.session.flush()
        with patch(
            "core.v1.services.build.final_testing.DockerBuildRunner.check"
        ) as run:
            with self.assertRaisesRegex(ConflictError, "no longer current"):
                await FinalTestingService.generate(
                    self.session,
                    self.principal,
                    self.system.id,
                    UUID(execution.thread_id),
                    self.storage,
                    execution.correlation_id,
                )
            run.assert_not_awaited()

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
            runner.return_value = runner.return_value.model_copy(
                update={"image_id": "sha256:another-image"}
            )
            with self.assertRaisesRegex(ConflictError, "approved build runtime"):
                await run(uuid4())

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
            with patch.object(
                handover.PackageManifest,
                "archive",
                side_effect=AssertionError("preview requested ZIP"),
            ):
                index = await self.client.get(build + "/handover-preview")
                self.assertEqual(index.status_code, 200, index.text)
                self.assertEqual(
                    (
                        await self.client.get(
                            build + "/handover-preview",
                            params={"path": "uat-sheet.csv"},
                        )
                    ).status_code,
                    200,
                )
            self.assertEqual(
                (await self.client.get(build + "/handover.zip")).status_code, 200
            )
            self.assertEqual(
                assemble.await_count, 2
            )  # One unprepared response, one qualified inventory.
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
        self.assertEqual(
            {path for path in paths if path.startswith("prototype/")},
            {"prototype/index.html"},
        )
        self.assertNotIn("documents/html_prototype.json", paths)
        readme = await self.client.get(
            f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
            params={"path": "README.md"},
        )
        self.assertIn("prototype/index.html", readme.json()["content"])
        self.assertNotIn("prototype/tour.html", readme.json()["content"])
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
        with patch.object(
            self.storage,
            "stream",
            side_effect=AssertionError("warm preview reread an input"),
        ):
            summary = await self.client.get(
                f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
                params={"path": "handover-summary.json"},
            )
            development = await self.client.get(
                f"/systems/{self.system.id}/builds/{build_id}/handover-preview",
                params={"path": "qa/build-evidence.json"},
            )
        self.assertEqual(
            json.loads(summary.json()["content"])["acceptance_cases"],
            report.json()["cases"],
        )
        dev = json.loads(development.json()["content"])
        self.assertEqual(
            dev["checks"][-1]["test_reports"], self.output.checks[-1].test_reports
        )
        self.assertNotEqual(
            dev["checks"][-1]["test_reports"], report.json()["check"]["test_reports"]
        )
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

    async def test_quarantined_input_stops_recovery_and_qa_even_with_loaded_metadata(
        self,
    ):
        _, final_id = await self.completed_build()
        execution = await self.session.scalar(
            select(Execution).where(Execution.output_artifact_id == UUID(final_id))
        )
        plan = next(
            item for item in self.output.inputs if item.kind == "implementation_plan"
        )
        stale = await self.session.get(ArtifactObject, plan.object_id)
        await self.session.execute(
            update(ArtifactObject)
            .where(ArtifactObject.id == plan.object_id)
            .values(storage_status=ArtifactStorageStatus.QUARANTINED)
            .execution_options(synchronize_session=False)
        )
        self.assertEqual(stale.storage_status, ArtifactStorageStatus.AVAILABLE)
        with patch(
            "core.v1.services.build.final_testing.DockerBuildRunner.check"
        ) as run:
            with self.assertRaisesRegex(
                ConflictError, "implementation plan is unavailable"
            ):
                await FinalTestingService.generate(
                    self.session,
                    self.principal,
                    self.system.id,
                    UUID(execution.thread_id),
                    self.storage,
                    execution.correlation_id,
                )
            run.assert_not_awaited()
        rejected = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertTrue(
            rejected.status_code == 409 or "workflow_failed" in rejected.text
        )

    async def test_qa_rejects_legacy_unexpected_test_or_missing_build_input(self):
        _, final_id = await self.completed_build()
        from core.v1.services.build.final_evidence import read_verified_regression
        from core.v1.services.lifecycle.evidence_queries import (
            approved_snapshot,
            deliverable_inputs,
        )
        from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService

        rows, _ = await approved_snapshot(
            self.session,
            self.system.id,
            self.system.working_version_id,
            ("requirement_baseline", *deliverable_inputs("final_test_report")),
        )
        objects = {kind: obj for kind, (_, obj) in rows.items()}
        final = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == UUID(final_id))
        )
        source, report = await ArtifactEvidenceService.read_texts(
            self.storage, [objects["build_candidate"], final]
        )
        raw = json.loads(report)
        raw.pop("unexpected_tests", None)
        raw["check"]["test_reports"]["acceptance/extra.xml"] = (
            '<testsuite><testcase name="extra"><skipped/></testcase></testsuite>'
        )
        incomplete = json.loads(source)
        incomplete["inputs"].pop()
        skipped = json.loads(report)
        skipped["check"]["test_reports"] = {
            "acceptance/actual.xml": (
                '<testsuite><testcase name="test_home">'
                "<skipped/></testcase></testsuite>"
            )
        }
        for candidate, saved, reason in (
            (source, json.dumps(raw), "complete frozen regression"),
            (source, json.dumps(skipped), "complete frozen regression"),
            (json.dumps(incomplete), report, "incomplete input manifest"),
        ):
            with (
                patch.object(
                    ArtifactEvidenceService,
                    "read_texts",
                    return_value=[candidate, saved],
                ),
                self.assertRaisesRegex(ConflictError, reason),
            ):
                await read_verified_regression(self.storage, objects, final)

    async def test_cached_files_recover_once_and_revoked_qa_stops_recovery(self):
        build_id, final_id = await self.completed_build()
        accepted = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertNotIn("workflow_failed", accepted.text)
        url = f"/systems/{self.system.id}/builds/{build_id}"
        preview = url + "/handover-preview"
        params = {"path": "README.md"}
        with (
            TemporaryDirectory() as temp,
            patch.object(handover, "_package_root", return_value=Path(temp)),
            patch.object(
                handover, "_assemble_package", wraps=handover._assemble_package
            ) as assemble,
        ):
            original = await self.client.get(preview, params=params)
            self.assertEqual(original.status_code, 200, original.text)
            [manifest] = Path(temp).glob("*.json")
            entry = json.loads(manifest.read_text())["entries"]["README.md"]
            blob = Path(temp) / "entries" / entry["sha256"]
            blob.write_bytes(b"x" * entry["bytes"])
            repaired = await self.client.get(preview, params=params)
            self.assertEqual(repaired.json(), original.json())
            self.assertEqual(assemble.await_count, 2)
            blob.unlink()
            download = await self.client.get(url + "/handover.zip")
            self.assertEqual(download.status_code, 200)
            with ZipFile(BytesIO(download.content)) as archive:
                self.assertEqual(
                    archive.read("README.md").decode(), original.json()["content"]
                )
            self.assertEqual(assemble.await_count, 3)
            self.assertFalse(list(Path(temp).glob("*.tmp")))
            approval = await self.session.scalar(
                select(Approval).where(Approval.subject_id == UUID(final_id))
            )
            approval.invalidated_at = datetime.now(UTC)
            await self.session.flush()
            blob.unlink()
            self.assertEqual(
                (await self.client.get(preview, params=params)).status_code, 409
            )
            self.assertEqual(
                (await self.client.get(url + "/handover.zip")).status_code, 409
            )
            self.assertEqual(assemble.await_count, 3)

    async def test_failed_final_run_remains_readable_and_has_no_approval(self):
        failed = self.output.checks[-1].model_copy(
            update={
                "exit_code": 1,
                "failures": 1,
                "test_reports": {
                    "acceptance/report.xml": '<testsuite><testcase name="'
                    + self.output.verification.cases[0].test_name
                    + '"><failure/></testcase><testcase name="unapproved_skip">'
                    "<skipped/></testcase></testsuite>"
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
        self.assertEqual(saved.json()["unexpected_tests"], ["unapproved_skip"])
        versions = await self.client.get(f"/systems/{self.system.id}/final-tests")
        self.assertEqual(versions.json()[0]["approvals"], [])
        rejected = await self._stream(
            dict(action="decide_final_tests", artifact_id=final_id, decision="approve")
        )
        self.assertEqual(rejected.status_code, 409)
