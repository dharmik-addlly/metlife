"""End-to-end Requirements lifecycle through the single agent stream."""

from uuid import UUID

from sqlalchemy import func, select

from model.database.v1 import (
    Conversation,
    EvidenceLink,
    WorkItem,
    WorkItemDependency,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    requirements_result,
    test_cases_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.enum import (
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)


class RequirementsLifecycleTests(RequirementsLifecycleCase):
    async def test_two_governed_gates_advance_to_data_design(self) -> None:
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER, RoleKey.QA_LEAD)
        await self.session.commit()
        self.provider = LifecycleProvider(
            [requirements_result(context_id), test_cases_result()]
        )

        started = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_requirements"},
        )
        self.assertEqual(started.status_code, 200, started.text)
        requirement_event = self._event_data(started, "requirements_completed")
        conversation_id = UUID(str(requirement_event["conversation_id"]))
        requirement_id = UUID(
            str(requirement_event["requirement_baseline_artifact_id"])
        )
        self.assertEqual(
            parse_sse(started.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        await self.assert_gate(requirement_id, [context_id], "requirements")

        first = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(
            parse_sse(first.text)[-1][0],
            "waiting_for_requirements_approval",
        )
        second = await self.decide(
            conversation_id, "decide_requirements", requirement_id
        )
        self.assertEqual(second.status_code, 200, second.text)
        case_event = self._event_data(second, "test_cases_completed")
        test_artifact_id = UUID(str(case_event["test_case_baseline_artifact_id"]))
        await self.assert_gate(test_artifact_id, [requirement_id], "test_cases")

        first_case = await self.decide(
            conversation_id, "decide_test_cases", test_artifact_id
        )
        self.assertEqual(first_case.status_code, 200, first_case.text)
        second_case = await self.decide(
            conversation_id, "decide_test_cases", test_artifact_id
        )
        self.assertEqual(second_case.status_code, 200, second_case.text)
        self.assertEqual(parse_sse(second_case.text)[-1][0], "workflow_completed")

        await self.session.refresh(self.system)
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(self.system.current_stage, LifecycleStage.DATA_DESIGN)
        self.assertEqual(conversation.status, ConversationStatus.RESOLVED)
        self.assertEqual(
            await self.session.scalar(
                select(func.count(WorkItem.id)).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            ),
            8,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count(EvidenceLink.id)).where(
                    EvidenceLink.system_id == self.system.id
                )
            ),
            8,
        )
        self.assertEqual(
            await self.session.scalar(
                select(func.count())
                .select_from(WorkItemDependency)
                .where(
                    WorkItemDependency.system_version_id
                    == self.system.working_version_id
                )
            ),
            7,
        )
        statuses = set(
            await self.session.scalars(
                select(WorkItem.status).where(
                    WorkItem.system_version_id == self.system.working_version_id
                )
            )
        )
        self.assertEqual(statuses, {"approved"})
