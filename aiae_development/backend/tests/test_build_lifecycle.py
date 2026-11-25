"""Exercise Build review, stale inputs, failure stops and authorized source export."""

from io import BytesIO
from uuid import UUID, uuid4
from zipfile import ZipFile

from sqlalchemy import select

from model.database.v1 import Approval, Message
from tests.agent_stream_fakes import parse_sse
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.enum import LifecycleStage


class BuildLifecycleTests(BuildLifecycleCase):
    async def test_invalid_revision_does_not_save_feedback(self):
        response = await self._stream(
            {"action": "revise_build", "comment": "Rejected revision feedback"}
        )
        self.assertNotEqual(response.status_code, 200)
        self.assertIsNone(
            await self.session.scalar(
                select(Message).where(Message.body == "Rejected revision feedback")
            )
        )

    async def test_passed_build_requires_both_roles_then_advances_to_test(self):
        response, artifact_id = await self.start_build()
        self.assertIn(
            "waiting_for_build_approval", [e for e, _ in parse_sse(response.text)]
        )
        await self.assert_gate(
            UUID(artifact_id), [a.id for a in self.input_artifacts], "build"
        )
        saved = await self.client.get(f"/systems/{self.system.id}/builds/{artifact_id}")
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["status"], "checks_passed")
        exported = await self.client.get(
            f"/systems/{self.system.id}/builds/{artifact_id}/source.zip"
        )
        with ZipFile(BytesIO(exported.content)) as archive:
            self.assertIn("project/app.py", archive.namelist())
            self.assertNotIn("build-evidence.json", archive.namelist())
        qa = await self.client.get(
            f"/systems/{self.system.id}/builds/{artifact_id}/qa.zip"
        )
        self.assertEqual(qa.status_code, 200, qa.text)
        self.assertEqual(qa.headers["cache-control"], "no-store")
        with ZipFile(BytesIO(qa.content)) as archive:
            self.assertIn("verification/test_http.py", archive.namelist())
        for _ in range(2):
            decision = await self._stream(
                dict(action="decide_build", artifact_id=artifact_id, decision="approve")
            )
            self.assertEqual(decision.status_code, 200, decision.text)
            self.assertNotIn(
                "workflow_failed", [e for e, _ in parse_sse(decision.text)]
            )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.TEST)

    async def test_changed_plan_prevents_review_and_preserves_pending_decisions(self):
        _, artifact_id = await self.start_build()
        await self.add_build_input("implementation_plan", "changed planning source")
        await self.session.commit()
        response = await self._stream(
            dict(action="decide_build", artifact_id=artifact_id, decision="approve")
        )
        self.assertIn("workflow_failed", [e for e, _ in parse_sse(response.text)])
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertTrue(all(a.status == "pending" for a in approvals))
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)

    async def test_failed_build_has_no_approval_and_can_be_revised(self):
        self.output.status = "checks_failed"
        self.output.checks[0].exit_code = 1
        response, artifact_id = await self.start_build()
        self.assertIn("build_checks_failed", [e for e, _ in parse_sse(response.text)])
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertEqual(approvals, [])
        self.output.status = "checks_passed"
        self.output.checks[0].exit_code = 0
        revised = await self._stream(
            {
                "action": "revise_build",
                "comment": "Measured API rejection needs correction",
            }
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        self.assertIn(
            "waiting_for_build_approval", [e for e, _ in parse_sse(revised.text)]
        )
        evidence = self.draft.call_args.args[1]
        self.assertTrue(
            any(
                "Measured API rejection needs correction" in row.text
                for row in evidence.review_messages
            )
        )
        denied = await self.client.get(
            f"/systems/{uuid4()}/builds/{artifact_id}/source.zip"
        )
        self.assertEqual(denied.status_code, 404)
        denied_qa = await self.client.get(
            f"/systems/{uuid4()}/builds/{artifact_id}/qa.zip"
        )
        self.assertEqual(denied_qa.status_code, 404)
