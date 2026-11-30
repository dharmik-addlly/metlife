"""A QA correction creates new review work while preserving old approved history."""

from uuid import uuid4

from sqlalchemy import select

from core.v1.services.prototype.reopening import reopen_prototype
from model.database.v1 import Approval, Message
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.enum import LifecycleStage
from utils.v1.errors import ConflictError


class PrototypeQAReopenTests(BuildLifecycleCase):
    async def test_reopening_keeps_approvals_and_records_exact_feedback(self):
        artifact = next(
            row for row in self.input_artifacts if row.kind == "html_prototype"
        )
        old = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == artifact.id)
            )
        )
        statuses = {row.id: row.status for row in old}
        result = await reopen_prototype(
            self.session,
            self.principal,
            self.system.id,
            artifact.id,
            "Browser evidence: the valid-email sign-up journey is rejected.",
            uuid4(),
        )
        await self.session.refresh(self.system)
        self.assertEqual(
            self.system.current_stage, LifecycleStage.INTERACTIVE_PROTOTYPE
        )
        self.assertTrue(result["fresh_approvals_required"])
        for row in old:
            await self.session.refresh(row)
        self.assertEqual(statuses, {row.id: row.status for row in old})
        messages = list(
            await self.session.scalars(
                select(Message).where(
                    Message.conversation_id == result["conversation_id"]
                )
            )
        )
        self.assertEqual(len(messages), 1)
        self.assertIn("Browser evidence", messages[0].body)
        from uuid import UUID

        from core.v1.services.requirements.evidence_queries import deliverable_inputs
        from core.v1.services.requirements.evidence_service import (
            RequirementsEvidenceService,
        )
        from core.v1.services.requirements.recovery import saved_deliverable

        evidence = await RequirementsEvidenceService.load(
            self.session,
            self.principal,
            self.system.id,
            UUID(result["conversation_id"]),
            self.storage,
            artifact_kind="requirement_baseline",
            output_kind="html_prototype",
            supplemental_kinds=deliverable_inputs("html_prototype"),
        )
        self.assertIsNone(
            await saved_deliverable(
                self.session,
                self.system.id,
                UUID(result["conversation_id"]),
                evidence,
                gate_key="prototype",
            )
        )

    async def test_correction_cannot_reopen_a_post_build_candidate(self):
        artifact = next(
            row for row in self.input_artifacts if row.kind == "html_prototype"
        )
        self.system.current_stage = LifecycleStage.TEST
        await self.session.commit()
        with self.assertRaises(ConflictError):
            await reopen_prototype(
                self.session,
                self.principal,
                self.system.id,
                artifact.id,
                "This requires a new governed version after delivery.",
                uuid4(),
            )
