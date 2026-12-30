"""Exercise task persistence, approvals, revision and plan-grounded prototyping."""

import os
from unittest.mock import patch as patch_config
from uuid import UUID

from sqlalchemy import select

from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.planning.schemas import (
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisites,
)
from model.database.v1 import AgentRun, Approval, Message, WorkItem, WorkItemDependency
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.planning_fixture import PlanningLifecycleCase
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import LifecycleStage


class PlanningLifecycleTests(PlanningLifecycleCase):
    async def approve_plan(self, artifact_id):
        response = await self._stream(
            {
                "action": "decide_planning",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertNotIn(
            "workflow_failed",
            [n for n, _ in parse_sse(response.text)],
            response.text,
        )
        return response

    async def test_data_planning_prototype_build_with_many_tasks_per_requirement(self):
        _, artifact_id = await self.start_planning()
        path = f"/systems/{self.system.id}/implementation-plans"
        rows = (await self.client.get(path)).json()
        self.assertEqual(rows[0]["artifact_id"], artifact_id)
        bundle = (await self.client.get(f"{path}/{artifact_id}")).json()
        self.assertEqual(
            bundle["plan"]["coverage"][0]["task_ids"], ["TASK-001", "TASK-002"]
        )
        self.assertEqual(len(bundle["obligations"]), 2)
        tasks = list(
            await self.session.scalars(
                select(WorkItem).where(
                    WorkItem.system_version_id == self.system.working_version_id,
                    WorkItem.item_type == "implementation_task",
                )
            )
        )
        self.assertEqual(len(tasks), 2)
        edges = list(
            await self.session.scalars(
                select(WorkItemDependency).where(
                    WorkItemDependency.work_item_id.in_([t.id for t in tasks])
                )
            )
        )
        self.assertEqual(
            len(edges), 3
        )  # Two requirement links and one task prerequisite.
        await self.approve_plan(artifact_id)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)

    async def test_plan_task_lookup_answers_without_starting_a_revision(self):
        _, artifact_id = await self.start_planning()
        self.provider = LifecycleProvider([])
        for question, expected in (
            ("where is task2?", "Enforce backend permission checks"),
            ("where is task 3 i cnt see in implementation plan", "TASK-003 is absent"),
        ):
            response = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={
                    "action": "chat",
                    "view_key": PROJECT_CONVERSATION_VIEW_KEY,
                    "stage_key": "planning",
                    "section_kind": "implementation_plan",
                    "review_artifact_id": artifact_id,
                    "message": question,
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            event = self._event_data(response, "chat_completed")
            reply = await self.session.get(Message, UUID(event["chat_message_id"]))
            self.assertIn(expected, reply.body)
            self.assertIn("Version 1", reply.body)
            self.assertIsNone(reply.change_run_id)
            self.assertIsNone(reply.stage_change)
        self.assertFalse(self.provider.requests)

    async def test_plan_revision_preserves_history_and_rejects_old_decisions(self):
        _, artifact_id = await self.start_planning()
        changes = await self._stream(
            {
                "action": "decide_planning",
                "artifact_id": artifact_id,
                "decision": "request_changes",
                "comment": "Clarify UI task intent.",
            }
        )
        self.assertIn(
            "planning_revision_requested", [n for n, _ in parse_sse(changes.text)]
        )
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    TaskPlanRevision(
                        tasks=[],
                        remove_task_ids=[],
                        summary="Show contact permission before outreach.",
                    ),
                    "p",
                )
            ]
        )
        revised = await self._stream({"action": "revise_planning"})
        new_id = self._event_data(revised, "planning_completed")[
            "implementation_plan_artifact_id"
        ]
        self.assertNotEqual(artifact_id, new_id)
        schemas = [r.response_schema for r in self.provider.requests]
        self.assertEqual(schemas.count(TaskPlanRevision), 1)
        self.assertNotIn(TaskPlan, schemas)
        self.assertNotIn(TestPrerequisites, schemas)
        rows = (
            await self.client.get(f"/systems/{self.system.id}/implementation-plans")
        ).json()
        self.assertEqual([r["revision"] for r in rows], [2, 1])
        self.assertTrue(
            any(
                "Clarify UI task" in m.text
                for r in self.provider.requests
                for m in r.messages
            )
        )
        stale = await self._stream(
            {
                "action": "decide_planning",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertEqual(stale.status_code, 409)

    async def test_unowned_executable_case_prevents_approval_and_build_queue(self):
        from unittest.mock import patch

        from core.v1.services.planning.schemas import (
            TestPrerequisite,
        )

        audit = TestPrerequisites(
            cases=[
                TestPrerequisite(
                    test_id="TC-001",
                    test_quote="Unknown consent blocks contact.",
                    required_task_ids=[],
                    status="unmapped",
                    reason="No approved owner.",
                )
            ]
        )
        with patch(
            "core.v1.services.planning.drafting.audit_test_dependencies",
            return_value=audit,
        ):
            _, artifact_id = await self.start_planning()
        rejected = await self._stream(
            {
                "action": "decide_planning",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertIn("workflow_failed", [n for n, _ in parse_sse(rejected.text)])
        self.assertIn("TC-001", rejected.text)
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertTrue(approvals)
        self.assertTrue(all(a.status == "pending" for a in approvals))

    async def test_changed_data_blocks_plan_approval(self):
        _, artifact_id = await self.start_planning()
        await self.add_input("entity_relationship_design")
        await self.session.commit()
        stale = await self._stream(
            {
                "action": "decide_planning",
                "artifact_id": artifact_id,
                "decision": "approve",
            }
        )
        self.assertIn("workflow_failed", [n for n, _ in parse_sse(stale.text)])
        approvals = list(
            await self.session.scalars(
                select(Approval).where(Approval.subject_id == UUID(artifact_id))
            )
        )
        self.assertTrue(all(a.status == "pending" for a in approvals))

    async def test_editing_approved_task_reopens_plan_and_keeps_its_links(self):
        _, artifact_id = await self.start_planning()
        # The rollback project has no GitHub connection. Exercise its local queue
        # even when the development environment requires delivery by default.
        with patch_config.dict(
            os.environ,
            {
                "AIAE_BUILD_ENABLED": "true",
                "AIAE_BUILD_LOCAL_SYSTEM_IDS": f'["{self.system.id}"]',
            },
        ):
            await self.approve_plan(artifact_id)
        # Approval queues Build. Reopening the plan is allowed after that run stops.
        build = await self.session.scalar(
            select(AgentRun).where(
                AgentRun.system_id == self.system.id,
                AgentRun.status == "queued",
                AgentRun.action == "start_build",
            )
        )
        self.assertIsNotNone(build)
        await AgentRunService.cancel(
            self.session, self.principal, self.system.id, build.id
        )
        path = f"/systems/{self.system.id}/implementation-plans"
        before = (await self.client.get(f"{path}/{artifact_id}")).json()
        patch = {
            "title": "Review contact permissions",
            "description": "Check consent before offering any contact action.",
        }
        response = await self.client.put(
            f"{path}/{artifact_id}/tasks/TASK-001", json=patch
        )
        self.assertEqual(response.status_code, 201, response.text)
        revised_id = response.json()["artifact_id"]
        after = (await self.client.get(f"{path}/{revised_id}")).json()
        self.assertEqual(
            after["plan"]["tasks"][0], {**before["plan"]["tasks"][0], **patch}
        )
        self.assertEqual(after["plan"]["tasks"][1:], before["plan"]["tasks"][1:])
        self.assertEqual(after["inputs"], before["inputs"])
        self.assertEqual(
            (await self.client.get(f"{path}/{artifact_id}")).json(), before
        )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.PLANNING)
        await self.approve_plan(revised_id)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)

    async def test_approved_plan_must_match_current_inputs_before_build(self):
        _, artifact_id = await self.start_planning()
        await self.approve_plan(artifact_id)
        await self.add_input("entity_relationship_design")
        await self.session.commit()
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_build"},
        )
        self.assertIn("workflow_failed", [n for n, _ in parse_sse(response.text)])
        self.assertEqual(self.provider.requests, [])
