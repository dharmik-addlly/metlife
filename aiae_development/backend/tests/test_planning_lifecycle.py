"""Exercise task persistence, approvals, revision and plan-grounded prototyping."""

from uuid import UUID

from sqlalchemy import select

from model.database.v1 import Approval, WorkItem, WorkItemDependency
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.planning_fixture import PlanningLifecycleCase
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import LifecycleStage


class PlanningLifecycleTests(PlanningLifecycleCase):
    async def approve_plan(self, artifact_id):
        for _ in range(2):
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
        early = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_prototype"},
        )
        self.assertEqual(early.status_code, 400, early.text)
        self.assertEqual(len(self.provider.requests), 2)
        await self.session.refresh(self.conversation)
        await self.session.refresh(self.system)
        await self.approve_plan(artifact_id)
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.SOLUTION_DESIGN)
        self.provider = LifecycleProvider(
            [
                _agent_result(prototype_plan(), "s"),
                _agent_result(application_output(), "h"),
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_prototype"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        prototype = self._event_data(response, "prototype_completed")
        self.assertTrue(
            any(
                source.category == "implementation_plan"
                for request in self.provider.requests
                for source in request.sources
            )
        )
        for _ in range(2):
            decided = await self.client.post(
                f"/systems/{self.system.id}/agent-stream",
                json={
                    "action": "decide_prototype",
                    "conversation_id": prototype["conversation_id"],
                    "artifact_id": prototype["prototype_artifact_id"],
                    "decision": "approve",
                },
            )
            self.assertNotIn(
                "workflow_failed", [n for n, _ in parse_sse(decided.text)], decided.text
            )
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.BUILD)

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
        self.set_planning_outputs("Revised permission implementation")
        revised = await self._stream({"action": "revise_planning"})
        new_id = self._event_data(revised, "planning_completed")[
            "implementation_plan_artifact_id"
        ]
        self.assertNotEqual(artifact_id, new_id)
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

    async def test_approved_plan_must_match_current_inputs_before_prototype(self):
        _, artifact_id = await self.start_planning()
        await self.approve_plan(artifact_id)
        await self.add_input("entity_relationship_design")
        await self.session.commit()
        self.provider = LifecycleProvider([])
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={"action": "start_prototype"},
        )
        self.assertIn("workflow_failed", [n for n, _ in parse_sse(response.text)])
        self.assertEqual(self.provider.requests, [])
