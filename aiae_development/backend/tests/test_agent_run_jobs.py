"""Durable asynchronous agent submission, claiming, execution, and replay tests."""

import asyncio
from collections.abc import Mapping
from contextlib import asynccontextmanager, nullcontext, suppress
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy import event, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers

from config.v1.agent_run_config import agent_run_config
from core.v1.api.agents.agent_run_api import router as agent_run_router
from core.v1.services.agents.graph.streaming import AgentGraphStreaming
from core.v1.services.agents.jobs import AgentRunService, AgentRunWorker
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.agents.jobs.worker_state import (
    AgentRunCancellationRequested,
    AgentRunLeaseLost,
)
from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.agents.workflow import AgentWorkflowService
from core.v1.services.lifecycle import load_lifecycle_summary
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.services.system import SystemService
from model.api.v1.context import ChatAction, StartContextAction
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import AgentRun, AgentRunEvent
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_results import LifecycleProvider, _agent_result, _package_result
from utils.v1.connections import database
from utils.v1.constant import (
    PROJECT_CONVERSATION_VIEW_KEY,
    SEPARATE_CONVERSATION_VIEW_KEY,
)
from utils.v1.enum import ArtifactClassification, LifecycleStage
from utils.v1.errors import AuthorizationError, ConflictError
from utils.v1.section_access import require_command_editor


class DurableAgentRunTests(AgentLifecycleCase):
    """Exercise durable commands against the real Context graph and database."""

    async def asyncSetUp(self) -> None:
        """Add durable run routes to the existing full lifecycle fixture."""
        await super().asyncSetUp()
        self.app.include_router(agent_run_router, prefix="/systems")

    async def test_submit_worker_execution_and_event_replay(self) -> None:
        """Draft Context when clarification finds no questions."""
        await self._submit_worker_execution_and_event_replay()

    async def test_identical_stage_commands_share_only_the_active_conversation(self):
        async def submit(view):
            return await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                StartContextAction(
                    action="start_context",
                    conversation_id=self.conversation.id,
                    view_key=view,
                ),
                uuid4(),
            )

        first = await submit("context")
        duplicate = await submit("context")
        distinct = await submit("other")
        self.assertTrue(duplicate.reused)
        self.assertEqual(duplicate.id, first.id)
        self.assertNotEqual(distinct.id, first.id)
        await AgentRunService.cancel(
            self.session, self.principal, self.system.id, first.id
        )
        self.assertNotEqual((await submit("context")).id, first.id)

    async def test_cancelled_graph_releases_its_postgres_session_for_next_work(self):
        async with AsyncSession(self.engine) as session:
            connection = await session.connection()
            in_flight = asyncio.Event()

            def observe_query(_conn, _cursor, statement, *_args):
                if "pg_sleep" in statement:
                    in_flight.set()

            event.listen(
                connection.sync_connection, "before_cursor_execute", observe_query
            )

            async def astream(*args, **kwargs):
                query = asyncio.create_task(
                    session.execute(text("SELECT pg_sleep(20)"))
                )
                try:
                    await in_flight.wait()
                    yield "custom", {"stage": "prototype", "step": "draft"}
                finally:
                    query.cancel()
                    await asyncio.gather(query, return_exceptions=True)

            updates = AgentGraphStreaming._updates(
                SimpleNamespace(astream=astream),
                None,
                {},
                SimpleNamespace(correlation_id=uuid4()),
            )
            async with asyncio.timeout(5):
                self.assertIn("__progress__", await anext(updates))
                await updates.aclose()
                await session.rollback()
                self.assertEqual(await session.scalar(text("SELECT 1")), 1)

    async def test_plain_chat_keeps_the_worker_payload_compatible(self) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            ChatAction(action="chat", message="Hello"),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        assert run is not None
        self.assertNotIn("review_intent", run.request_payload)

    async def test_project_chat_reuses_one_thread_and_queues_its_turns_in_order(self):
        async def ask(stage, kind):
            return await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                ChatAction(
                    action="chat",
                    view_key=PROJECT_CONVERSATION_VIEW_KEY,
                    stage_key=stage,
                    section_kind=kind,
                    message="Summarize the current artifact.",
                ),
                uuid4(),
            )

        context = await ask(LifecycleStage.CONTEXT, "context_package")
        mapping = await ask(LifecycleStage.DATA_DESIGN, "data_mapping_feasibility")
        self.assertIsNotNone(context.conversation_id)
        self.assertEqual(context.conversation_id, mapping.conversation_id)
        self.assertNotEqual(context.conversation_id, self.conversation.id)
        request = ChatAction(
            action="chat",
            conversation_id=context.conversation_id,
            stage_key=LifecycleStage.DATA_DESIGN,
            section_kind="data_mapping_feasibility",
            message="Summarize the mappings.",
        )
        await require_command_editor(
            self.session, self.principal, self.system.id, request
        )
        with self.assertRaises(AuthorizationError):
            await require_command_editor(
                self.session,
                self.principal,
                self.system.id,
                request.model_copy(update={"section_kind": "build_candidate"}),
            )

        separate = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            request.model_copy(
                update={
                    "conversation_id": None,
                    "view_key": SEPARATE_CONVERSATION_VIEW_KEY,
                }
            ),
            uuid4(),
        )
        self.assertIsNone(separate.conversation_id)
        first = await AgentRunQueue.claim(
            self.session, "first-chat", 60, chat_only=True
        )
        assert first is not None
        self.assertEqual(first.id, context.id)
        await self.session.commit()
        independent = await AgentRunQueue.claim(
            self.session, "separate-chat", 60, chat_only=True
        )
        assert independent is not None
        self.assertEqual(independent.id, separate.id)
        await self.session.commit()
        self.assertIsNone(
            await AgentRunQueue.claim(self.session, "next-chat", 60, chat_only=True)
        )
        await self.session.execute(
            update(AgentRun).where(AgentRun.id == context.id).values(status="completed")
        )
        await self.session.commit()
        second = await AgentRunQueue.claim(
            self.session, "next-chat", 60, chat_only=True
        )
        assert second is not None
        self.assertEqual(second.id, mapping.id)

    @patch.object(agent_run_config, "AIAE_AGENT_WORKFLOW_LANES", 2)
    async def test_chat_runs_while_a_lifecycle_command_is_still_active(self) -> None:
        async def submit(request):
            return await AgentRunService.submit(
                self.session, self.principal, self.system.id, request, uuid4()
            )

        context = await submit(StartContextAction(action="start_context"))
        followup = await submit(StartContextAction(action="start_context"))
        chat = await submit(ChatAction(action="chat", message="Hello"))
        second = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"other-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        other = await AgentRunService.submit(
            self.session,
            self.principal,
            second.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        other_started = asyncio.Event()
        owners = set()
        context_started, chat_started, hold = (asyncio.Event() for _ in range(3))
        connection_lock = asyncio.Lock()

        @asynccontextmanager
        async def fixture_session():
            # The rollback-only connection is shared by claims and outbox polling.
            async with connection_lock:
                yield self.session

        class HeldWorker(AgentRunWorker):
            async def _run_owned(self, run: AgentRun) -> None:
                if run.id in (context.id, other.id):
                    owners.add(run.lease_owner)
                if run.id == other.id:
                    other_started.set()
                if run.id == context.id:
                    context_started.set()
                if run.id == chat.id:
                    await context_started.wait()
                    chat_started.set()
                await hold.wait()

        worker = HeldWorker(
            SimpleNamespace(session=fixture_session),
            self.graph,
            lambda: nullcontext(self.provider),
            self.storage,
            worker_id="two-lane-test",
            lease_seconds=120,
            poll_seconds=0.01,
        )
        poller = asyncio.create_task(worker.run_forever())
        try:
            await asyncio.wait_for(chat_started.wait(), timeout=5)
            await asyncio.wait_for(other_started.wait(), timeout=5)
            self.assertEqual(len(owners), 2)
            async with connection_lock:
                row = await self.session.get(AgentRun, followup.id)
                assert row is not None
                self.assertEqual(row.status, "queued")
        finally:
            poller.cancel()
            with suppress(asyncio.CancelledError):
                await poller

    async def test_metrics_merge_overlapping_model_intervals_across_stage_aliases(self):
        from core.v1.services.telemetry.metrics import workflow_metrics

        result = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        run = await self.session.get(AgentRun, result.id)
        start = datetime.now(UTC)
        for stage, delay in (("context", 0), ("clarification", 50)):
            left = start + timedelta(milliseconds=delay)
            row = dict(
                id=str(uuid4()),
                stage=stage,
                kind="model_request",
                step="review",
                status="completed",
                queue_ms=3,
                recovery=True,
                repeated_input=bool(delay),
                latency_ms=100,
                started_at=left.isoformat(),
                completed_at=(left + timedelta(milliseconds=100)).isoformat(),
            )
            await AgentRunStore.append(
                self.session, run, "workflow_observation", {"observation": row}
            )
        await self.session.flush()
        metrics = await workflow_metrics(self.system.id, self.principal, self.session)
        stage = metrics["stages"]["context"]
        self.assertEqual(
            (
                stage["model_latency_ms"],
                stage["model_busy_ms"],
                stage["model_queue_ms"],
                stage["model_parallel_ms"],
                stage["model_peak_concurrency"],
                stage["model_recovery_requests"],
                stage["model_repeated_inputs"],
            ),
            (200, 150, 6, 50, 2, 2, 1),
        )
        self.assertIsNone(metrics["runs"][0]["claim_wait_ms"])

    async def test_model_observation_preserves_visible_progress(self) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        assert run is not None
        await AgentRunStore.append(
            self.session,
            run,
            "workflow_progress",
            {
                "stage": "clarification",
                "step": "checking",
                "message": "Checking inputs",
            },
        )
        observation = await AgentRunStore.append(
            self.session,
            run,
            "workflow_observation",
            {"stage": "context", "step": "review", "message": "Model request started"},
        )

        self.assertEqual(run.current_stage, "clarification")
        self.assertEqual(run.current_step, "checking")
        self.assertEqual(run.current_message, "Checking inputs")
        self.assertEqual(observation.sequence, run.event_sequence)
        await self.session.flush()
        summary = await load_lifecycle_summary(
            self.session,
            run.system_id,
            run.system_version_id,
            self.system.current_stage,
        )
        self.assertEqual(summary["runs"][0]["current_stage"], "clarification")

    async def test_existing_conversation_keeps_source_preparation_session_clean(
        self,
    ) -> None:
        """Reuse a conversation with autoflush disabled, as in the real worker."""
        self.session.autoflush = False
        await self._submit_worker_execution_and_event_replay(self.conversation.id)

    async def _submit_worker_execution_and_event_replay(
        self, conversation_id=None
    ) -> None:
        self.provider = LifecycleProvider(
            [
                _agent_result(ClarificationBatchOutput(), "c"),
                _agent_result(ClarificationBatchOutput(), "d"),
                _package_result("before review"),
            ]
        )
        await ArtifactService.upload(
            self.session,
            self.principal,
            self.system.id,
            UploadFile(
                BytesIO(b"The India team manages lead nurturing."),
                filename="project-brief.md",
                headers=Headers({"content-type": "text/markdown"}),
            ),
            "general_document",
            self.system.working_version_id,
            ArtifactClassification.INTERNAL,
            uuid4(),
            self.storage,
        )
        request = StartContextAction(
            action="start_context", conversation_id=conversation_id
        )
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            request,
            uuid4(),
            "context-1",
        )
        self.assertEqual(submitted.status, "queued")
        self.assertFalse(submitted.reused)
        repeated = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            request,
            uuid4(),
            "context-1",
        )
        self.assertTrue(repeated.reused)
        self.assertEqual(repeated.id, submitted.id)
        run_id = submitted.id

        claimed = await AgentRunQueue.claim(self.session, "worker-1", 120)
        assert claimed is not None

        @asynccontextmanager
        async def unused_provider():
            """Provide the fixture provider if the worker factory is invoked."""
            yield self.provider

        captured: list[tuple[str, Mapping[str, object]]] = []

        class FixtureWorker(AgentRunWorker):
            async def _record_event(
                self,
                _run_id,
                event_type: str,
                payload: Mapping[str, object],
            ) -> None:
                captured.append((event_type, payload))

            async def _complete(self, _run_id, *, waiting: bool) -> None:
                for event_type, payload in captured:
                    await AgentRunStore.append(
                        self_session, claimed, event_type, payload
                    )
                await self_session.flush()
                with patch(
                    "core.v1.services.agents.jobs.store.get_artifact_storage",
                    return_value=self._storage,
                ):
                    active, _, _ = await AgentRunStore.event_page(
                        self_session, principal, claimed.system_id, claimed.id, 0
                    )
                draft = next(
                    item.payload
                    for item in active
                    if item.payload.get("step") == "draft_ready"
                )
                assert "draft_preview" in draft
                assert "draft_checkpoint" not in draft
                await AgentRunStore.append(
                    self_session,
                    claimed,
                    "agent_run_waiting" if waiting else "agent_run_completed",
                    {
                        "system_id": str(claimed.system_id),
                        "run_id": str(claimed.id),
                        "status": "waiting_human" if waiting else "completed",
                        "message": (
                            "Your input is needed"
                            if waiting
                            else "Your request is complete"
                        ),
                    },
                )
                await AgentRunStore.finish(
                    self_session,
                    claimed,
                    "waiting_human" if waiting else "completed",
                )

        self_session = self.session
        principal = self.principal
        worker = FixtureWorker(
            database,
            self.graph,
            unused_provider,
            self.storage,
            worker_id="worker-1",
            lease_seconds=120,
            poll_seconds=1,
        )
        await worker.execute_claimed(
            self.session,
            claimed,
            self.principal,
            self.provider,
        )

        run = await self.session.get(AgentRun, run_id)
        assert run is not None
        self.assertEqual(run.status, "waiting_human")
        self.assertIsNotNone(run.conversation_id)
        self.assertIsNone(run.lease_owner)
        events = list(
            await self.session.scalars(
                select(AgentRunEvent)
                .where(AgentRunEvent.run_id == run_id)
                .order_by(AgentRunEvent.sequence)
            )
        )
        self.assertEqual(
            [event.sequence for event in events],
            list(range(1, len(events) + 1)),
        )
        self.assertIn("workflow_progress", {event.event_type for event in events})
        self.assertIn("clarification_completed", {event.event_type for event in events})
        self.assertNotIn("waiting_for_answers", {event.event_type for event in events})
        self.assertEqual(events[-2].event_type, "waiting_for_approval")
        self.assertEqual(len(self.provider.requests), 3)
        self.assertEqual(events[-1].event_type, "agent_run_waiting")
        penultimate_sequence = events[-2].sequence
        final_sequence = events[-1].sequence

        replay = await self.client.get(
            f"/systems/{self.system.id}/agent-runs/{run_id}/events",
            params={"after": penultimate_sequence},
        )
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(
            [item["sequence"] for item in replay.json()],
            [final_sequence],
        )
        stream_url = f"/systems/{self.system.id}/agent-runs/{run_id}/events/stream"
        with patch.object(
            AgentRunStore, "load_visible", wraps=AgentRunStore.load_visible
        ) as authorize:
            streamed = await self.client.get(
                stream_url,
                headers={"Last-Event-ID": str(penultimate_sequence)},
            )
        self.assertEqual(streamed.status_code, 200, streamed.text)
        self.assertEqual(streamed.headers["X-AIAE-Event-Sequence"], str(final_sequence))
        self.assertIn(f"id: {final_sequence}", streamed.text)
        self.assertIn("event: agent_run_waiting", streamed.text)
        self.assertEqual(streamed.text.count("event:"), 1)
        self.assertEqual(authorize.await_count, 2)  # Connection and replay page.
        resumed = await self.client.get(
            stream_url, headers={"Last-Event-ID": str(final_sequence)}
        )
        self.assertEqual(resumed.status_code, 200, resumed.text)
        self.assertEqual(resumed.text, "")

    async def test_submit_route_returns_accepted_run_immediately(self) -> None:
        """Expose the durable command boundary without invoking the provider."""
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-runs",
            json={"action": "start_context"},
            headers={"Idempotency-Key": "route-submission"},
        )
        self.assertEqual(response.status_code, 202, response.text)
        self.assertEqual(response.json()["status"], "queued")
        self.assertEqual(len(self.provider.requests), 0)

    async def test_stream_expiry_preserves_work_and_replays_after_cancel(self):
        submitted = await self.client.post(
            f"/systems/{self.system.id}/agent-runs",
            json={"action": "start_context"},
        )
        run_id = submitted.json()["id"]
        url = f"/systems/{self.system.id}/agent-runs/{run_id}"
        with patch("core.v1.api.agents.agent_run_api._STREAM_SECONDS", 0.01):
            streamed = await self.client.get(url + "/events/stream")
        self.assertIn("event: agent_run_queued", streamed.text)
        current = await self.client.get(url)
        self.assertEqual(current.json()["status"], "queued")
        cancelled = await self.client.post(url + "/cancel")
        self.assertEqual(cancelled.json()["status"], "cancelled")
        replay = await self.client.get(
            url + "/events/stream", headers={"Last-Event-ID": "1"}
        )
        self.assertIn("event: agent_run_cancelled", replay.text)
        self.assertNotIn("event: agent_run_queued", replay.text)

    async def test_cancel_queued_run_is_replayable_and_never_claimed(self) -> None:
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-runs",
            json={"action": "start_context"},
        )
        self.assertEqual(response.status_code, 202, response.text)
        run_id = response.json()["id"]
        cancelled = await self.client.post(
            f"/systems/{self.system.id}/agent-runs/{run_id}/cancel"
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertEqual(cancelled.json()["status"], "cancelled")
        repeated = await self.client.post(
            f"/systems/{self.system.id}/agent-runs/{run_id}/cancel"
        )
        self.assertEqual(repeated.status_code, 200, repeated.text)
        events = await self.client.get(
            f"/systems/{self.system.id}/agent-runs/{run_id}/events"
        )
        self.assertEqual(
            [event["event_type"] for event in events.json()],
            ["agent_run_queued", "agent_run_cancelled"],
        )
        self.assertIsNone(await AgentRunQueue.claim(self.session, "worker-1", 120))

    async def test_cancel_completed_run_conflicts(self) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        assert run is not None
        await AgentRunStore.finish(self.session, run, "completed")
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-runs/{submitted.id}/cancel"
        )
        self.assertEqual(response.status_code, 409, response.text)

    async def test_cancel_refreshes_run_after_worker_claims_it(self) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        load_visible = AgentRunStore.load_visible

        async def claim_after_read(session, principal, system_id, run_id):
            run = await load_visible(session, principal, system_id, run_id)
            # Reproduce the committed row changing while the request retains its
            # pre-lock ORM snapshot, using the fixture's rollback-only connection.
            await session.execute(
                update(AgentRun)
                .where(AgentRun.id == run_id)
                .values(status="running", lease_owner="worker-1")
                .execution_options(synchronize_session=False)
            )
            await session.commit()
            return run

        with patch.object(AgentRunStore, "load_visible", side_effect=claim_after_read):
            result = await AgentRunService.cancel(
                self.session, self.principal, self.system.id, submitted.id
            )

        self.assertEqual(result.status, "running")
        self.assertIsNotNone(result.cancel_requested_at)
        self.assertEqual(
            await self.session.scalar(
                select(AgentRun.lease_owner).where(AgentRun.id == submitted.id)
            ),
            "worker-1",
        )
        self.assertEqual(
            [
                event.event_type
                for event in await AgentRunService.events(
                    self.session, self.principal, self.system.id, submitted.id, 0
                )
            ],
            ["agent_run_queued", "agent_run_cancellation_requested"],
        )

    async def test_cancel_running_run_requests_cooperative_stop(self) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        claimed = await AgentRunQueue.claim(self.session, "worker-1", 120)
        assert claimed is not None
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-runs/{submitted.id}/cancel"
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["status"], "running")
        self.assertIsNotNone(response.json()["cancel_requested_at"])
        summary = await load_lifecycle_summary(
            self.session,
            claimed.system_id,
            claimed.system_version_id,
            self.system.current_stage,
        )
        summary_run = next(
            item for item in summary["runs"] if item["id"] == submitted.id
        )
        self.assertEqual(
            summary_run["cancel_requested_at"], claimed.cancel_requested_at
        )
        self.assertEqual(claimed.lease_owner, "worker-1")
        self.assertFalse(
            await AgentRunQueue.renew(self.session, submitted.id, "worker-1", 120)
        )
        self.assertTrue(
            await AgentRunQueue.cancellation_requested(
                self.session, submitted.id, "worker-1"
            )
        )

        class FixtureDatabase:
            @asynccontextmanager
            async def session(_self):
                yield self.session

        worker = AgentRunWorker(
            FixtureDatabase(),
            self.graph,
            lambda: None,
            self.storage,
            worker_id="worker-1",
            lease_seconds=120,
            poll_seconds=1,
        )
        with self.assertRaises(AgentRunCancellationRequested):
            await worker._complete(submitted.id, waiting=False)
        await worker._cancel(submitted.id)
        run = await self.session.get(AgentRun, submitted.id)
        assert run is not None
        await self.session.refresh(run)
        self.assertEqual(run.status, "cancelled")
        self.assertIsNone(run.lease_owner)

    async def test_expired_requested_cancellation_is_finalized_without_rerun(
        self,
    ) -> None:
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        claimed = await AgentRunQueue.claim(self.session, "worker-1", 120)
        assert claimed is not None
        await AgentRunService.cancel(
            self.session, self.principal, self.system.id, submitted.id
        )
        claimed.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()

        self.assertIsNone(await AgentRunQueue.claim(self.session, "worker-2", 120))
        await self.session.refresh(claimed)
        self.assertEqual(claimed.status, "cancelled")
        self.assertEqual(claimed.attempt_count, 1)

    async def test_same_conversation_rejects_concurrent_graph_run(self) -> None:
        """Keep checkpoint state single-writer across separate database connections."""

        async def prepare():
            return await AgentWorkflowService.prepare_stream(
                session=self.session,
                principal=self.principal,
                system_id=self.system.id,
                payload=StartContextAction(
                    action="start_context", conversation_id=self.conversation.id
                ),
                provider=self.provider,
                storage=self.storage,
                graph=self.graph,
                correlation_id=uuid4(),
            )

        first = await prepare()
        try:
            with self.assertRaisesRegex(ConflictError, "already being processed"):
                await prepare()
        finally:
            await first.aclose()
        second = await prepare()
        await second.aclose()

    async def test_deferred_recovery_yields_to_ready_jobs_until_due(
        self,
    ) -> None:
        """An older retry stays deferred until the provider backoff expires."""
        now = datetime.now(UTC)
        runs = [
            AgentRun(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                action="start_context",
                request_payload={},
                request_hash="a" * 64,
                correlation_id=uuid4(),
                status="queued",
                created_at=now - timedelta(minutes=age),
                updated_at=now - timedelta(minutes=age),
            )
            for age in (3, 2)
        ]
        self.session.add_all(runs)
        await self.session.flush()
        retry, other = runs
        retry.lease_expires_at = now + timedelta(hours=1)
        retry.current_step = "stage_retry_scheduled"
        retry.updated_at = now
        await self.session.commit()
        claimed = await AgentRunQueue.claim(self.session, "first", 120)
        self.assertEqual(claimed.id, other.id)
        self.assertIsNone(await AgentRunQueue.claim(self.session, "second", 120))
        await AgentRunStore.finish(self.session, claimed, "completed")
        self.assertIsNone(await AgentRunQueue.claim(self.session, "second", 120))
        retry.lease_expires_at = now - timedelta(seconds=1)
        await self.session.commit()
        claimed = await AgentRunQueue.claim(self.session, "second", 120)
        self.assertEqual(claimed.id, retry.id)
        self.assertIsNone(await AgentRunQueue.claim(self.session, "third", 120))

    async def test_deferred_refresh_does_not_block_recovering_an_expired_run(self):
        now = datetime.now(UTC)
        runs = [
            AgentRun(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                action="refresh_context",
                request_payload={},
                request_hash="a" * 64,
                correlation_id=uuid4(),
                status="queued",
                created_at=now - timedelta(minutes=age),
                updated_at=now - timedelta(minutes=age),
            )
            for age in (3, 2)
        ]
        deferred, abandoned = runs
        abandoned.status = "running"
        abandoned.attempt_count = 1
        abandoned.lease_owner = "old-worker"
        abandoned.lease_expires_at = now - timedelta(minutes=1)
        self.session.add_all(runs)
        await self.session.commit()

        claimed = await AgentRunQueue.claim(self.session, "next-worker", 120)

        self.assertIsNotNone(claimed)
        self.assertEqual(claimed.id, abandoned.id)
        self.assertEqual(claimed.attempt_count, 2)
        self.assertEqual(deferred.status, "queued")

    async def test_claim_uses_locked_values_even_with_a_cached_run(self):
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        cached = await self.session.get(AgentRun, submitted.id)
        await self.session.execute(
            update(AgentRun)
            .where(AgentRun.id == submitted.id)
            .values(
                status="running",
                attempt_count=3,
                lease_owner="old",
                lease_expires_at=datetime.now(UTC) - timedelta(seconds=1),
            )
            .execution_options(synchronize_session=False)
        )
        self.assertEqual(cached.attempt_count, 0)
        claimed = await AgentRunQueue.claim(self.session, "new", 120)
        self.assertEqual(claimed.attempt_count, 4)

    async def test_expired_lease_is_recovered_without_duplicate_run(self) -> None:
        """Reclaim one abandoned run and preserve its ordered event history."""
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        first = await AgentRunQueue.claim(self.session, "worker-1", 120)
        assert first is not None
        first.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.assertFalse(
            await AgentRunQueue.renew(self.session, submitted.id, "worker-1", 120)
        )

        recovered = await AgentRunQueue.claim(self.session, "worker-2", 120)
        assert recovered is not None
        self.assertEqual(recovered.id, submitted.id)
        self.assertEqual(recovered.attempt_count, 2)
        self.assertEqual(recovered.lease_owner, "worker-2")
        count = await self.session.scalar(
            select(func.count(AgentRun.id)).where(AgentRun.id == submitted.id)
        )
        self.assertEqual(count, 1)
        event_types = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type)
                .where(AgentRunEvent.run_id == submitted.id)
                .order_by(AgentRunEvent.sequence)
            )
        )
        self.assertEqual(
            event_types,
            ["agent_run_queued", "agent_run_started", "agent_run_recovered"],
        )

    async def test_graceful_release_allows_recovery_without_releasing_new_attempt(self):
        await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        first = await AgentRunQueue.claim(self.session, "worker", 120)
        assert first is not None
        self.session.expunge(first)
        await AgentRunQueue.release(self.session, first, "worker")
        second = await AgentRunQueue.claim(self.session, "worker", 120)
        assert second is not None
        self.assertEqual(second.id, first.id)
        self.assertEqual(second.attempt_count, first.attempt_count + 1)
        await AgentRunQueue.release(self.session, first, "worker")
        self.assertIsNone(await AgentRunQueue.claim(self.session, "other", 120))

    async def test_native_checkpoint_rejects_stale_attempt_under_same_worker_name(self):
        from core.v1.services.agents.claim import current_claim
        from core.v1.services.agents.graph.checkpoints import PostgresStore
        from core.v1.services.agents.runtime.transitions import Transition

        await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        run = await AgentRunQueue.claim(self.session, "owner", 120)
        claim = (run.id, "owner", run.attempt_count)
        head = Transition(
            thread=str(uuid4()),
            command="test",
            node="gate",
            kind="waiting",
            values={
                "workspace_id": str(self.principal.workspace_id),
                "system_id": str(self.system.id),
            },
        )

        @asynccontextmanager
        async def sessions():
            yield self.session

        store = PostgresStore(sessions)
        with current_claim.set(claim):
            await store.save(head, None)
            run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await self.session.commit()
            self.assertIsNotNone(await AgentRunQueue.claim(self.session, "owner", 120))
            with self.assertRaises(ConflictError):
                await store.save(head.model_copy(update={"id": str(uuid4())}), head.id)
        self.assertEqual(await store.read(head.thread), head)

    async def test_reclaimed_job_cannot_start_with_its_old_worker(self) -> None:
        """A stale claim cannot open a provider after the new owner takes over."""
        result = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
        )
        run = await AgentRunQueue.claim(self.session, "old-worker", 120)
        assert run is not None
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.assertIsNotNone(await AgentRunQueue.claim(self.session, "new-worker", 120))

        class FixtureDatabase:
            @asynccontextmanager
            async def session(_self):
                yield self.session

        factory = Mock()
        worker = AgentRunWorker(
            FixtureDatabase(),
            self.graph,
            factory,
            self.storage,
            worker_id="old-worker",
            lease_seconds=120,
            poll_seconds=1,
        )
        with self.assertRaises(AgentRunLeaseLost):
            await worker._execute_owned(SimpleNamespace(id=result.id))
        factory.assert_not_called()

    async def test_lost_lease_cancels_active_execution(self) -> None:
        """Prevent an old worker from continuing after another worker can recover."""
        execution_started = asyncio.Event()
        execution_cancelled = asyncio.Event()

        class OwnershipWorker(AgentRunWorker):
            async def _execute_owned(self, _run) -> None:
                execution_started.set()
                try:
                    await asyncio.Event().wait()
                except asyncio.CancelledError:
                    execution_cancelled.set()
                    raise

            async def _heartbeat(self, _run_id) -> None:
                await execution_started.wait()
                raise RuntimeError("Agent run ownership was lost during execution.")

        @asynccontextmanager
        async def unused_provider():
            yield self.provider

        worker = OwnershipWorker(
            database,
            self.graph,
            unused_provider,
            self.storage,
            worker_id="worker-1",
            lease_seconds=120,
            poll_seconds=1,
        )

        with self.assertRaisesRegex(RuntimeError, "ownership was lost"):
            await worker._run_owned(SimpleNamespace(id=uuid4()))
        self.assertTrue(execution_cancelled.is_set())

    async def test_idempotency_key_rejects_a_different_command(self) -> None:
        """Reject key reuse when the serialized command changed."""
        await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context"),
            uuid4(),
            "same-key",
        )
        with self.assertRaises(ConflictError):
            await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                StartContextAction(action="start_context", view_key="different"),
                uuid4(),
                "same-key",
            )
