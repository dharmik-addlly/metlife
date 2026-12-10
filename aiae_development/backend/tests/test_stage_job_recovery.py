"""Verify durable recovery through a real lifecycle graph with a scripted provider."""

from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import event, select
from sqlalchemy.orm import with_loader_criteria

from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.quality_review import InvalidReviewResponseError
from model.api.v1.context import StartContextAction
from model.database.v1 import AgentRun, AgentRunEvent
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from utils.v1.errors import ProviderUnavailableError


class StageJobRecoveryTests(AgentLifecycleCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()

        # Use the real queue and lease queries, limited to this fixture project.
        system_id = self.system.id

        @event.listens_for(self.session.sync_session, "do_orm_execute")
        def isolate_queue_reads(execution):
            if execution.is_select:
                execution.statement = execution.statement.options(
                    with_loader_criteria(
                        AgentRun,
                        lambda run: run.system_id == system_id,
                        include_aliases=True,
                    )
                )

        @asynccontextmanager
        async def fixture_session():
            yield self.session

        self.worker = AgentRunWorker(
            SimpleNamespace(session=fixture_session),
            self.graph,
            lambda: nullcontext(self.provider),
            self.storage,
            worker_id="stage-test",
            lease_seconds=120,
            poll_seconds=1,
        )

        # This rollback-only fixture shares one connection. The live worker uses
        # separate transactions for progress events and graph writes.
        self.progress_events = []

        async def collect_progress(_run_id, event_type, _data):
            self.progress_events.append(event_type)

        self.worker._record_event = collect_progress

    async def submit(self):
        result = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(
                action="start_context", conversation_id=self.conversation.id
            ),
            uuid4(),
        )
        return await self.session.get(AgentRun, result.id)

    async def elapse_backoff(self, run):
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()

    async def execute(self, run):
        await self.worker.run_once()
        await self.session.refresh(run)

    async def test_transient_generation_resumes_only_failed_checkpoint(self):
        run = await self.submit()
        run.current_stage = "context"
        await self.session.commit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_timeout"),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        self.assertEqual(run.current_step, "stage_retry_scheduled")
        self.assertEqual(run.current_stage, "context")
        self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
        self.assertGreater(run.lease_expires_at, datetime.now(UTC))
        self.assertIsNone(await AgentRunQueue.claim(self.session, "early", 120))
        await self.elapse_backoff(run)
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 2)
        events = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run.id)
            )
        )
        self.assertEqual(events.count("stage_retry_scheduled"), 1)
        self.assertEqual(self.progress_events.count("waiting_for_answers"), 1)

    async def test_unusable_verdict_stops_after_one_durable_recovery(self):
        run = await self.submit()
        with patch.object(
            self.provider, "generate", side_effect=InvalidReviewResponseError()
        ):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            await self.elapse_backoff(run)
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.attempt_count, 2)

    async def test_invalid_business_output_does_not_restart_generation(self):
        run = await self.submit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_invalid_response"),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.attempt_count, 1)

    async def test_checkpoint_change_during_delay_prevents_generating_again(self):
        run = await self.submit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_timeout"),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        run.request_payload = {
            **run.request_payload,
            "_recovery_checkpoint_id": str(uuid4()),
        }
        await self.elapse_backoff(run)
        with patch.object(self.provider, "generate") as generate:
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        generate.assert_not_called()
