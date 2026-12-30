"""Exercise queued prototype work, human-wait status and durable event replay."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from unittest.mock import AsyncMock, patch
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
from utils.v1.errors import AuthorizationError, ConflictError


class QueuedReviewChecks:
    automatic_handoff = False
    action_type = StartPrototypeAction
    action = "start_prototype"
    completed_event = "prototype_completed"
    waiting_event = "waiting_for_prototype_approval"

    async def test_worker_stops_at_review_and_replays_screen_progress(self):
        self.app.include_router(agent_run_router, prefix="/systems")
        payload = self.action_type(
            action=self.action, conversation_id=self.conversation.id
        )
        handoff_id = (
            next(
                (
                    item.id
                    for item in self.input_artifacts
                    if item.kind == "synthetic_dataset"
                ),
                None,
            )
            if self.automatic_handoff
            else None
        )
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            payload,
            uuid4(),
            "prototype-start-once",
            approved_handoff_id=handoff_id,
        )
        repeated = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            payload,
            uuid4(),
            "prototype-start-once",
            approved_handoff_id=handoff_id,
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
        guard = AsyncMock(
            side_effect=AuthorizationError(
                "Previous reviewer cannot edit the next section"
            )
        )
        with (
            patch("core.v1.services.agents.jobs.worker.require_command_editor", guard)
            if self.automatic_handoff
            else nullcontext()
        ):
            await worker.execute_claimed(
                self.session, claimed, self.principal, self.provider
            )
        if self.automatic_handoff:
            guard.assert_not_awaited()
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


class AutomaticPlanningHandoffTests(DurablePlanningTests):
    automatic_handoff = True

    async def test_plan_can_be_approved_while_build_verification_is_preparing(self):
        from config.v1.agent_run_config import agent_run_config
        from config.v1.metiq_config import gemini_config
        from core.v1.services.agents.runtime.contract_work import (
            ContractWorkers,
            contract_workers,
        )
        from core.v1.services.agents.runtime.preparation import (
            ModelSlots,
            SpareCapacity,
        )
        from tests.test_stage_job_recovery import isolated_stage_worker

        self.app.include_router(agent_run_router, prefix="/systems")
        worker, _ = isolated_stage_worker(self)
        source = next(a for a in self.input_artifacts if a.kind == "synthetic_dataset")
        planning = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartPlanningAction(action="start_planning"),
            uuid4(),
            approved_handoff_id=source.id,
        )
        release = asyncio.Event()
        verification_finished = asyncio.Event()

        async def hold_verification(*args, **kwargs):
            try:
                await release.wait()
            finally:
                verification_finished.set()
            return True

        runs = f"/systems/{self.system.id}/agent-runs"
        async with asyncio.TaskGroup() as group:
            sponsor = ContractWorkers(
                group,
                SpareCapacity(ModelSlots(3), 3),
                worker._database,
                worker._provider_factory,
            )
            with (
                contract_workers.set(sponsor),
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
                patch.multiple(
                    agent_run_config,
                    AIAE_PREPARE_BUILD_CONTRACT=True,
                    AIAE_AGENT_TOKEN_LIMIT=None,
                    AIAE_BUILD_TASK_MODEL_CALLS=None,
                    AIAE_BUILD_TASK_MODEL_SECONDS=None,
                ),
                patch(
                    "core.v1.services.build.prepare_build_contract",
                    side_effect=hold_verification,
                ) as verify,
            ):
                try:
                    self.assertTrue(await asyncio.wait_for(worker.run_once(), 10))
                    state = (await self.client.get(f"{runs}/{planning.id}")).json()
                    self.assertEqual(state["status"], "waiting_human", state)
                    verify.assert_awaited_once()
                    self.assertFalse(verification_finished.is_set())
                    plans = await self.client.get(
                        f"/systems/{self.system.id}/implementation-plans"
                    )
                    approval = await self.client.post(
                        runs,
                        json={
                            "action": "decide_planning",
                            "conversation_id": state["conversation_id"],
                            "artifact_id": plans.json()[0]["artifact_id"],
                            "decision": "approve",
                        },
                    )
                    self.assertEqual(approval.status_code, 202, approval.text)
                    self.assertTrue(await asyncio.wait_for(worker.run_once(), 10))
                    state = (
                        await self.client.get(f"{runs}/{approval.json()['id']}")
                    ).json()
                    self.assertEqual(state["status"], "completed", state)
                    await self.session.refresh(self.system)
                    self.assertEqual(self.system.current_stage, "build")
                    self.assertFalse(verification_finished.is_set())
                finally:
                    release.set()
        self.assertTrue(verification_finished.is_set())

    async def test_handoff_cannot_authorize_another_command_or_version(self):
        from types import SimpleNamespace

        from core.v1.services.lifecycle.artifact_decision_service import (
            require_approved_handoff,
        )

        source = next(
            item for item in self.input_artifacts if item.kind == "synthetic_dataset"
        )
        run = SimpleNamespace(
            system_id=self.system.id, system_version_id=self.system.working_version_id
        )
        await require_approved_handoff(
            self.session, run, str(source.id), "start_planning"
        )
        for action in ("decide_planning", "start_build", "start_prototype"):
            with self.assertRaises(ConflictError):
                await require_approved_handoff(
                    self.session, run, str(source.id), action
                )
        run.system_version_id = uuid4()
        with self.assertRaises(ConflictError):
            await require_approved_handoff(
                self.session, run, str(source.id), "start_planning"
            )
        run.system_version_id = self.system.working_version_id
        from datetime import UTC, datetime

        from sqlalchemy import select

        from model.database.v1 import Approval

        approvals = await self.session.scalars(
            select(Approval).where(Approval.subject_id == source.id)
        )
        for approval in approvals:
            approval.invalidated_at = datetime.now(UTC)
        await self.session.flush()
        with self.assertRaises(ConflictError):
            await require_approved_handoff(
                self.session, run, str(source.id), "start_planning"
            )
