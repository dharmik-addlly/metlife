"""Compare private previews with the approved evidence consumed at the next gate."""

from sqlalchemy import select

from core.v1.services.lifecycle.deliverable import PENDING_TEST_DECISIONS
from core.v1.services.lifecycle.evidence_queries import (
    deliverable_inputs,
    deliverable_stage,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from model.database.v1 import AccessAssignment, Approval, Conversation
from tests.prototype_fixture import PrototypeLifecycleCase
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import RoleKey
from utils.v1.errors import ConflictError


class ReviewCandidateInputTests(RequirementsLifecycleCase):
    add_input = PrototypeLifecycleCase.add_input

    async def test_only_the_reviewed_candidate_can_supply_a_pending_input(self):
        existing = set(
            await self.session.scalars(
                select(AccessAssignment.role_key).where(
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.user_id == self.principal.user_id,
                )
            )
        )
        roles = (
            RoleKey.BUSINESS_OWNER,
            RoleKey.TECHNICAL_OWNER,
            RoleKey.DATA_OWNER,
            RoleKey.QA_LEAD,
        )
        self.grant_roles(*(role for role in roles if role not in existing))
        await self.session.flush()
        for kind in (
            "requirement_baseline",
            *deliverable_inputs("architecture_design"),
        ):
            await self.add_input(kind)
        args = (
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            self.storage,
        )

        for candidate_kind, successor in (
            ("architecture_design", "test_case_baseline"),
            ("test_case_baseline", "html_prototype"),
        ):
            with self.subTest(candidate_kind=candidate_kind):
                self.system.current_stage = self.conversation.stage_key = (
                    deliverable_stage(candidate_kind)
                )
                artifact = await self.add_input(candidate_kind, pending=True)
                gates = list(
                    await self.session.scalars(
                        select(Approval).where(Approval.subject_id == artifact.id)
                    )
                )
                await self.session.commit()
                preview_args = dict(
                    candidate_kind=candidate_kind, candidate_id=artifact.id
                )
                preview = await ArtifactEvidenceService.review_candidate_inputs(
                    *args, **preview_args
                )
                self.assertIsNotNone(preview)
                self.assertEqual(preview.additional[-1].artifact_id, artifact.id)
                inputs = dict(
                    artifact_kind="requirement_baseline",
                    output_kind=successor,
                    supplemental_kinds=deliverable_inputs(successor),
                )
                with self.assertRaises(ConflictError):
                    await ArtifactEvidenceService.load(
                        *args, allow_closed_review=True, **inputs
                    )
                if candidate_kind == "test_case_baseline":
                    previous_scope = gates[0].scope_text
                    gates[0].scope_text = PENDING_TEST_DECISIONS
                    await self.session.commit()
                    self.assertIsNone(
                        await ArtifactEvidenceService.review_candidate_inputs(
                            *args, **preview_args
                        )
                    )
                    gates[0].scope_text = previous_scope
                for gate in gates:
                    gate.authority_assignment_id = await self.session.scalar(
                        select(AccessAssignment.id).where(
                            AccessAssignment.system_id == self.system.id,
                            AccessAssignment.role_key == gate.required_role_key,
                            AccessAssignment.user_id == self.principal.user_id,
                        )
                    )
                    gate.status = "approved"
                    gate.approver_id = self.principal.user_id
                    gate.decided_at = gate.requested_at
                self.system.current_stage = deliverable_stage(successor)
                next_conversation = Conversation(
                    system_id=self.system.id,
                    system_version_id=self.system.working_version_id,
                    created_by_id=self.principal.user_id,
                    stage_key=self.system.current_stage,
                    view_key="review",
                    status="open",
                )
                self.session.add(next_conversation)
                await self.session.commit()
                self.assertIsNone(
                    await ArtifactEvidenceService.review_candidate_inputs(
                        *args, **preview_args
                    )
                )
                self.conversation = next_conversation
                args = (
                    self.session,
                    self.principal,
                    self.system.id,
                    next_conversation.id,
                    self.storage,
                )
                self.assertEqual(
                    preview, await ArtifactEvidenceService.load(*args, **inputs)
                )
