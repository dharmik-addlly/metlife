"""Post-delivery QA opens fresh review work without altering approved history.

Exercise the real HTTP route, current-stage guard and input-fingerprint recovery
so an already approved candidate cannot satisfy a newly reported correction.
"""

from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.requirements.evidence_queries import deliverable_inputs
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.services.requirements.recovery import saved_deliverable
from model.database.v1 import Approval
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.enum import LifecycleStage


class BuildQAReopenTests(BuildLifecycleCase):
    async def approved(self):
        _, artifact_id = await self.start_build()
        for _ in range(2):
            response = await self._stream(
                dict(action="decide_build", artifact_id=artifact_id, decision="approve")
            )
            self.assertNotIn("workflow_failed", response.text)
        return UUID(artifact_id)

    async def test_reopen_requires_new_artifact_and_preserves_approved_history(self):
        artifact_id = await self.approved()
        before = {
            a.id: a.status
            for a in await self.session.scalars(
                select(Approval).where(Approval.subject_id == artifact_id)
            )
        }
        feedback = "Browser evidence: Unicode length differs across boundaries."
        response = await self.client.post(
            f"/systems/{self.system.id}/builds/{artifact_id}/reopen",
            json={"comment": feedback},
        )
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertTrue(data["fresh_approvals_required"])
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)
        after = {
            a.id: a.status
            for a in await self.session.scalars(
                select(Approval).where(Approval.subject_id == artifact_id)
            )
        }
        self.assertEqual(before, after)
        cid = UUID(data["conversation_id"])
        evidence = await RequirementsEvidenceService.load(
            self.session,
            self.principal,
            self.system.id,
            cid,
            self.storage,
            artifact_kind="requirement_baseline",
            output_kind="build_candidate",
            supplemental_kinds=deliverable_inputs("build_candidate"),
        )
        self.assertTrue(any(feedback in m.text for m in evidence.review_messages))
        self.assertIsNone(
            await saved_deliverable(
                self.session, self.system.id, cid, evidence, gate_key="build"
            )
        )
        stale = await self.client.get(
            f"/systems/{self.system.id}/builds/{artifact_id}/handover.zip"
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        repeated = await self.client.post(
            f"/systems/{self.system.id}/builds/{artifact_id}/reopen",
            json={"comment": feedback},
        )
        self.assertEqual(repeated.status_code, 409, repeated.text)

    async def test_reopen_rejects_an_unrelated_artifact_without_stage_change(self):
        await self.approved()
        response = await self.client.post(
            f"/systems/{self.system.id}/builds/{uuid4()}/reopen",
            json={"comment": "Evidence must bind the current approved artifact."},
        )
        self.assertEqual(response.status_code, 409, response.text)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.TEST)
