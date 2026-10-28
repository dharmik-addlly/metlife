"""Requirements revisions preserve lineage and reject stale decisions."""

from uuid import UUID

from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    requirements_result,
    test_cases_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import RoleKey


class RequirementsRevisionTests(RequirementsLifecycleCase):
    async def test_revision_uses_prior_baseline_and_replaces_decision_target(
        self,
    ) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        self.provider = LifecycleProvider(
            [
                requirements_result(context_id),
                requirements_result(context_id),
                test_cases_result(),
            ]
        )
        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_requirements"},
        )
        event = self._event_data(started, "requirements_completed")
        conversation_id = UUID(str(event["conversation_id"]))
        first_id = UUID(str(event["requirement_baseline_artifact_id"]))

        changes = await self.decide(
            conversation_id,
            "decide_requirements",
            first_id,
            decision="request_changes",
            comment="Clarify the consent expiry rule.",
        )
        self.assertEqual(changes.status_code, 200, changes.text)
        self.assertEqual(
            parse_sse(changes.text)[-1][0],
            "requirements_revision_requested",
        )
        revised = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "revise_requirements",
                "conversation_id": str(conversation_id),
            },
        )
        self.assertEqual(revised.status_code, 200, revised.text)
        second_id = UUID(
            str(
                self._event_data(revised, "requirements_completed")[
                    "requirement_baseline_artifact_id"
                ]
            )
        )
        self.assertNotEqual(first_id, second_id)
        await self.assert_gate(
            second_id,
            [context_id, first_id],
            "requirements",
        )

        stale = await self.decide(
            conversation_id,
            "decide_requirements",
            first_id,
        )
        self.assertEqual(stale.status_code, 409, stale.text)
        for _ in range(2):
            approved = await self.decide(
                conversation_id,
                "decide_requirements",
                second_id,
            )
            self.assertEqual(approved.status_code, 200, approved.text)
        self.assertIn("test_cases_completed", approved.text)
