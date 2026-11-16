"""Exercise queued prototype work, human-wait status and durable event replay."""

from contextlib import asynccontextmanager
from uuid import uuid4

from core.v1.api.agents.agent_run_api import router as agent_run_router
from core.v1.services.agents.jobs import AgentRunService, AgentRunWorker
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.store import AgentRunStore
from model.api.v1.planning import StartPlanningAction
from model.api.v1.prototype import StartPrototypeAction
from tests.planning_fixture import PlanningLifecycleCase
from tests.prototype_fixture import PrototypeLifecycleCase
from utils.v1.connections import database


class QueuedReviewChecks:
    action_type = StartPrototypeAction
    action = "start_prototype"
    completed_event = "prototype_completed"
    waiting_event = "waiting_for_prototype_approval"

    async def test_worker_stops_at_review_and_replays_screen_progress(self):
        self.app.include_router(agent_run_router, prefix="/systems")
        payload = self.action_type(
            action=self.action, conversation_id=self.conversation.id
        )
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            payload,
            uuid4(),
            "prototype-start-once",
        )
        repeated = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            payload,
            uuid4(),
            "prototype-start-once",
        )
        self.assertEqual(submitted.id, repeated.id)
        self.assertTrue(repeated.reused)
        claimed = await AgentRunQueue.claim(self.session, "prototype-worker", 120)
        captured = []
        session = self.session

        @asynccontextmanager
        async def provider_context():
            yield self.provider

        class FixtureWorker(AgentRunWorker):
            async def _record_event(self, _run_id, event_type, payload):
                captured.append((event_type, payload))

            async def _complete(self, _run_id, *, waiting):
                for name, payload in captured:
                    await AgentRunStore.append(session, claimed, name, payload)
                await AgentRunStore.finish(
                    session, claimed, "waiting_human" if waiting else "completed"
                )

        worker = FixtureWorker(
            database,
            self.graph,
            provider_context,
            self.storage,
            worker_id="prototype-worker",
            lease_seconds=120,
            poll_seconds=1,
        )
        await worker.execute_claimed(
            self.session, claimed, self.principal, self.provider
        )
        self.assertEqual(claimed.status, "waiting_human")
        names = [name for name, _ in captured]
        self.assertIn("workflow_progress", names)
        self.assertIn(self.completed_event, names)
        self.assertIn(self.waiting_event, names)
        route = f"/systems/{self.system.id}/agent-runs/{claimed.id}/events"
        events = (await self.client.get(route)).json()
        self.assertEqual(
            [event["sequence"] for event in events], list(range(1, len(events) + 1))
        )
        cursor = events[-2]["sequence"]
        replay = (await self.client.get(route + f"?after={cursor}")).json()
        self.assertEqual(
            [event["sequence"] for event in replay], [events[-1]["sequence"]]
        )


class DurablePrototypeTests(QueuedReviewChecks, PrototypeLifecycleCase):
    pass


class DurablePlanningTests(QueuedReviewChecks, PlanningLifecycleCase):
    action_type = StartPlanningAction
    action = "start_planning"
    completed_event = "planning_completed"
    waiting_event = "waiting_for_planning_approval"
