"""Verify saved-generation recovery and review by a different authorized person."""

from uuid import uuid4

from core.v1.services.prototype import PrototypeGenerationService
from model.database.v1 import AccessAssignment, User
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
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_prototype"},
        )
        self.assertIn("workflow_failed", [name for name, _ in parse_sse(response.text)])
        history = await self.client.get(f"/systems/{self.system.id}/prototypes")
        self.assertEqual([row["artifact_id"] for row in history.json()], [artifact_id])
        self.assertEqual(self.provider.requests, [])

    async def test_different_authorized_reviewer_can_complete_pending_gate(self):
        _, artifact_id = await self.start_prototype()
        first = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertNotIn("workflow_failed", [name for name, _ in parse_sse(first.text)])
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
        second = await self._stream(
            {
                "action": "decide_prototype",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(second.status_code, 200, second.text)
        self.assertIn(
            "workflow_completed", [name for name, _ in parse_sse(second.text)]
        )
