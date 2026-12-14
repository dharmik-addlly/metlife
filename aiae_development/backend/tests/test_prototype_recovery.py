"""Verify saved-generation recovery and review by a different authorized person."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select

from core.v1.services.prototype import PrototypeGenerationService
from model.database.v1 import AccessAssignment, Approval, User
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider
from tests.prototype_fixture import PrototypeLifecycleCase
from utils.v1.enum import RoleKey


class PrototypeRecoveryTests(PrototypeLifecycleCase):
    async def test_checkpoint_retry_reuses_saved_artifact_without_model_calls(self):
        _, artifact_id = await self.start_prototype()
        provider = LifecycleProvider([])
        recovered = await PrototypeGenerationService.generate(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            provider,
            self.storage,
            uuid4(),
        )
        self.assertEqual(str(recovered.artifact_id), artifact_id)
        self.assertEqual(provider.requests, [])
        history = await self.client.get(f"/systems/{self.system.id}/prototypes")
        self.assertEqual(len(history.json()), 1)

    async def test_new_conversation_cannot_replace_a_pending_prototype(self):
        _, artifact_id = await self.start_prototype()
        system_url = f"/systems/{self.system.id}"
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            f"{system_url}/agent-stream",
            json={"action": "start_prototype"},
        )
        self.assertIn("workflow_failed", [name for name, _ in parse_sse(response.text)])
        history = await self.client.get(f"{system_url}/prototypes")
        self.assertEqual([row["artifact_id"] for row in history.json()], [artifact_id])
        self.assertEqual(self.provider.requests, [])

    async def test_one_technical_owner_can_complete_pending_gate(self):
        _, artifact_id = await self.start_prototype()
        reviewer = User(
            id=uuid4(),
            tenant_id="test-reviewer",
            object_id=str(uuid4()),
            email="reviewer@example.test",
            status="active",
        )
        self.session.add(reviewer)
        await self.session.flush()
        self.session.add(
            AccessAssignment(
                user_id=reviewer.id,
                system_id=self.system.id,
                role_key=RoleKey.TECHNICAL_OWNER,
                status="active",
                is_primary=True,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        self.principal = self.principal.model_copy(
            update={
                "user_id": reviewer.id,
                "email": reviewer.email,
                "is_workspace_admin": False,
                "workspace_role": RoleKey.REVIEWER,
            }
        )
        decision = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(decision.status_code, 200, decision.text)
        self.assertIn(
            "workflow_completed", [name for name, _ in parse_sse(decision.text)]
        )
        history = (
            await self.client.get(f"/systems/{self.system.id}/prototypes")
        ).json()
        self.assertEqual(
            history[0]["approvals"],
            [
                {
                    "role": "technical_owner",
                    "status": "approved",
                    "comment": None,
                    "assigned_user_id": None,
                    "assigned_user_ids": [],
                    "approver_id": str(reviewer.id),
                }
            ],
        )

    async def test_existing_sign_off_completes_a_partially_approved_gate(self):
        _, artifact_id = await self.start_prototype()
        approvals = (
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        ).all()
        prior = next(
            item
            for item in approvals
            if item.required_role_key == RoleKey.BUSINESS_OWNER
        )
        alternative = next(item for item in approvals if item is not prior)
        assignments = (
            await self.session.scalars(
                select(AccessAssignment).where(
                    AccessAssignment.system_id == self.system.id,
                    AccessAssignment.user_id == self.principal.user_id,
                )
            )
        ).all()
        authority = next(
            item for item in assignments if item.role_key == RoleKey.BUSINESS_OWNER
        )
        technical = next(
            item for item in assignments if item.role_key == RoleKey.TECHNICAL_OWNER
        )
        technical.status = "revoked"
        prior.status = "approved"
        prior.approver_id = self.principal.user_id
        prior.authority_assignment_id = authority.id
        prior.decided_at = datetime.now(UTC)
        prior.comment = "Original sign-off"
        await self.session.commit()

        decision = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertIn(
            "workflow_completed", [name for name, _ in parse_sse(decision.text)]
        )
        await self.session.refresh(prior)
        await self.session.refresh(alternative)
        self.assertEqual(prior.comment, "Original sign-off")
        self.assertEqual(alternative.superseded_by_id, prior.id)
        self.assertIsNone(alternative.approver_id)
