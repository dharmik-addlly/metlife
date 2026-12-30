"""Exercise durable build recovery, owner decisions, and engineering visibility."""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import DEFAULT, AsyncMock, patch
from uuid import uuid4

from sqlalchemy import select

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.jobs.build_runs import (
    build_runs,
    is_build_execution,
    recorded_build_revision,
)
from core.v1.services.agents.jobs.queue import AgentRunQueue
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.state import lifecycle_thread_id
from core.v1.services.agents.workflow.conversation_lock import ConversationExecutionLock
from core.v1.services.build.schemas import BuildDiagnosis
from core.v1.services.telemetry.metrics import workflow_metrics
from core.v1.services.workspace.workspace_service import WorkspaceService
from model.api.v1.build import DecideBuildAction, ReviseBuildAction, StartBuildAction
from model.api.v1.context import RetryCurrentStepAction
from model.database.v1 import AgentRun, AgentRunEvent, AuditEvent, Message
from tests.build_lifecycle_fixture import BuildLifecycleCase
from utils.v1.constant import EVENT_REQUIREMENTS_DECISION_RECORDED
from utils.v1.errors import (
    ArtifactInputsChanged,
    BuildChecksFailedError,
    BuildDecisionRequired,
    ConflictError,
    ProviderUnavailableError,
    SavedBuildRepairError,
)


class BuildJobRecoveryTests(BuildLifecycleCase):
    open_build_question = "What should the application call the home screen?"

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.app.include_router(lifecycle_router, prefix="/systems")
        self.decisions_url = f"/systems/{self.system.id}/build/decisions"

        @asynccontextmanager
        async def fixture_session():
            yield self.session

        self.worker = AgentRunWorker(
            SimpleNamespace(session=fixture_session),
            self.graph,
            lambda: nullcontext(self.provider),
            self.storage,
            worker_id="build-test",
            lease_seconds=120,
            poll_seconds=1,
        )

    async def test_queued_build_retry_supersedes_the_saved_technical_failure(self):
        from core.v1.services.lifecycle.summary import _recent_runs
        from model.api.v1.context import RetryCurrentStepAction

        self.conversation.view_key = "build"
        prior = await self.submit()
        artifact = uuid4()
        raw = (
            "TASK-002 did not pass its checks or review. "
            f"Inspect /build-tasks/{artifact}"
        )
        prior.status, prior.current_stage, prior.error_code = (
            "failed",
            "build",
            "build_checks_failed",
        )
        await AgentRunStore.append(
            self.session,
            prior,
            "workflow_failed",
            {
                "error_code": prior.error_code,
                "message": raw,
            },
        )
        await self.session.commit()
        summary = await _recent_runs(
            self.session, self.system.id, prior.system_version_id, "build"
        )
        self.assertTrue(summary[0]["technical_pause"])
        self.assertNotIn("/build-tasks/", summary[0]["message"])
        response = await AgentRunService.read(
            self.session, self.principal, self.system.id, prior.id
        )
        self.assertEqual(
            response.current_message, "Build is paused for technical review."
        )
        events = await AgentRunService.events(
            self.session, self.principal, self.system.id, prior.id, after=0
        )
        self.assertNotIn("/build-tasks/", events[-1].payload["message"])
        retry = await self.submit(
            RetryCurrentStepAction(
                action="retry_current_step", conversation_id=self.conversation.id
            )
        )
        self.assertEqual(retry.current_stage, "build")
        retry.current_stage = (
            None  # legacy queued command awaiting its first progress event
        )
        await self.session.commit()
        summary = await _recent_runs(
            self.session, self.system.id, retry.system_version_id, "build"
        )
        self.assertTrue(summary[0]["is_build_execution"])
        self.assertFalse(summary[1]["technical_pause"])
        self.assertIn("in this attempt", summary[1]["message"])
        self.assertEqual(await self.alerts(), [])
        self.conversation.view_key = "requirements"
        await self.session.commit()
        summary = await _recent_runs(
            self.session, self.system.id, retry.system_version_id, "build"
        )
        self.assertFalse(summary[0]["is_build_execution"])
        self.assertTrue(summary[1]["technical_pause"])

    async def submit_build_revision(self):
        _, artifact_id = await self.start_build()
        return await self.submit(
            DecideBuildAction(
                action="decide_build",
                conversation_id=self.conversation.id,
                artifact_id=artifact_id,
                decision="request_changes",
                revise_after_request=True,
                comment="Correct the requested flow.",
            )
        )

    async def test_compound_decision_resumes_only_its_build_after_recording_one_review(
        self,
    ):
        run = await self.submit_build_revision()
        self.assertTrue(is_build_execution(run))
        self.assertEqual(run.current_stage, "build")
        self.draft.side_effect = [
            BuildChecksFailedError("Incomplete", repair_key="r", candidate_key="c"),
            DEFAULT,
        ]
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.current_step), ("queued", "build_retry_scheduled")
        )
        approval_id = await recorded_build_revision(self.session, run)
        self.assertIsNotNone(approval_id)
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.attempt_count), ("waiting_human", 2), run.error_code
        )
        events = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run.id)
            )
        )
        self.assertEqual(events.count("build_approval_recorded"), 1)
        self.assertEqual(events.count("build_revision_requested"), 1)
        self.assertEqual(events.count("build_retry_scheduled"), 1)
        audits = list(
            await self.session.scalars(
                select(AuditEvent.subject_id).where(
                    AuditEvent.correlation_id == run.correlation_id,
                    AuditEvent.event_type == EVENT_REQUIREMENTS_DECISION_RECORDED,
                )
            )
        )
        self.assertEqual(audits, [approval_id])

    async def test_compound_build_recovery_honors_lease_cancellation_and_lost_authority(
        self,
    ):
        run = await self.submit_build_revision()
        self.draft.side_effect = ProviderUnavailableError("provider_timeout")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.assertIsNone(run.lease_expires_at)
        self.assertEqual(await self.alerts(), [])
        run.status = "running"
        run.current_stage = (
            None  # Older compound commands did not initialize the projection.
        )
        run.current_step = "image"
        run.lease_owner = "old-worker"
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        reclaimed = await AgentRunQueue.claim(self.session, "build-test", 120)
        self.assertEqual(
            (reclaimed.id, reclaimed.current_step), (run.id, "build_resumed")
        )

        self.system.review_gate_approvers = {
            **(self.system.review_gate_approvers or {}),
            "build": [str(uuid4())],
        }
        await self.session.commit()
        from utils.v1.errors import AuthorizationError

        with self.assertRaises(AuthorizationError):
            await self.worker.execute_claimed(
                self.session, run, self.principal, self.provider
            )
        with self.assertRaises(AuthorizationError):
            await AgentRunService.cancel(
                self.session, self.principal, self.system.id, run.id
            )
        self.system.review_gate_approvers = {}
        await self.session.commit()
        stopped = await AgentRunService.cancel(
            self.session, self.principal, self.system.id, run.id
        )
        self.assertIsNotNone(stopped.cancel_requested_at)
        self.assertEqual(self.draft.await_count, 2)

    async def interrupted_plain_build_retry(self):
        original = await self.submit()
        self.draft.side_effect = BuildChecksFailedError(
            "Original Build attempt failed."
        )
        await self.worker.run_once()
        await self.session.refresh(original)
        self.assertEqual(original.status, "failed")
        retry = await self.submit(
            RetryCurrentStepAction(
                action="retry_current_step", conversation_id=original.conversation_id
            )
        )
        entered = asyncio.Event()

        async def hold_generation(*args, **kwargs):
            entered.set()
            await asyncio.Future()

        self.draft.side_effect = hold_generation
        claim = asyncio.create_task(self.worker.run_once())
        try:
            await asyncio.wait_for(entered.wait(), 5)
        finally:
            claim.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await claim
        await self.session.refresh(retry)
        config = {
            "configurable": {"thread_id": lifecycle_thread_id(retry.conversation_id)}
        }
        graph = self.graph._require_graph()
        snapshot = await graph.aget_state(config)
        self.assertEqual(
            retry.request_payload["_build_retry_checkpoint_id"],
            snapshot.config["configurable"]["checkpoint_id"],
        )
        self.assertEqual(
            snapshot.metadata["aiae_workflow_correlation_id"],
            str(original.correlation_id),
        )
        start = await self.session.scalar(
            select(AgentRunEvent.id).where(
                AgentRunEvent.run_id == retry.id,
                AgentRunEvent.event_type.in_(
                    ("build_started", "build_revision_started")
                ),
            )
        )
        self.assertIsNone(start)
        retry.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.draft.side_effect = None
        return retry, graph, config

    async def test_reclaimed_plain_retry_honors_the_admitted_failed_checkpoint(self):
        retry, _, _ = await self.interrupted_plain_build_retry()
        await self.worker.run_once()
        await self.session.refresh(retry)
        self.assertEqual((retry.status, retry.attempt_count), ("waiting_human", 2))

    async def test_unbound_legacy_retry_can_resume_its_failed_predecessor(self):
        retry, _, _ = await self.interrupted_plain_build_retry()
        retry.request_payload = {
            key: value
            for key, value in retry.request_payload.items()
            if key != "_build_retry_checkpoint_id"
        }
        await self.session.commit()
        await self.worker.run_once()
        await self.session.refresh(retry)
        self.assertEqual((retry.status, retry.attempt_count), ("waiting_human", 2))

    async def replace_pending_build_checkpoint(self, retry, graph, config, owner):
        await graph.aupdate_state(
            {**config, "metadata": {"aiae_workflow_correlation_id": str(owner)}},
            {"phase": "revision_started"},
            as_node="build_decision_gate",
        )
        pending = await graph.aget_state(config)
        self.assertEqual(pending.metadata["aiae_workflow_correlation_id"], str(owner))
        self.assertEqual(
            [(task.name, task.error) for task in pending.tasks], [("build_agent", None)]
        )
        self.assertNotEqual(
            pending.config["configurable"]["checkpoint_id"],
            retry.request_payload["_build_retry_checkpoint_id"],
        )

    async def test_reclaimed_plain_retry_resumes_its_own_clean_build_node(self):
        retry, graph, config = await self.interrupted_plain_build_retry()
        await self.replace_pending_build_checkpoint(
            retry, graph, config, retry.correlation_id
        )
        await self.worker.run_once()
        await self.session.refresh(retry)
        self.assertEqual((retry.status, retry.attempt_count), ("waiting_human", 2))

    async def test_reclaimed_task_build_receives_its_durable_run_id(self):
        retry, graph, config = await self.interrupted_plain_build_retry()
        await self.replace_pending_build_checkpoint(
            retry, graph, config, retry.correlation_id
        )
        self.settings.AIAE_BUILD_TASK_EXECUTION_ENABLED = True
        with patch(
            "core.v1.services.build.generation.draft_task_series",
            AsyncMock(return_value=self.draft.return_value),
        ) as series:
            await self.worker.run_once()
        await self.session.refresh(retry)
        self.assertEqual(retry.status, "waiting_human")
        self.assertEqual(series.await_args.kwargs["agent_run_id"], retry.id)

    async def test_reclaimed_plain_retry_rejects_another_commands_build_node(self):
        retry, graph, config = await self.interrupted_plain_build_retry()
        await self.replace_pending_build_checkpoint(retry, graph, config, uuid4())
        calls = self.draft.await_count
        await self.worker.run_once()
        await self.session.refresh(retry)
        self.assertEqual(retry.status, "failed")
        self.assertEqual(self.draft.await_count, calls)

    async def test_lease_recovery_uses_the_decision_audit_if_progress_events_were_lost(
        self,
    ):
        run = await self.submit_build_revision()
        self.draft.side_effect = [ProviderUnavailableError("provider_timeout"), DEFAULT]
        record = self.worker._record_event

        async def interrupt_delivery(run_id, name, payload):
            if name not in {"build_approval_recorded", "build_revision_requested"}:
                await record(run_id, name, payload)

        with patch.object(self.worker, "_record_event", side_effect=interrupt_delivery):
            await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        audit_id = await recorded_build_revision(self.session, run)
        self.assertIsNotNone(audit_id)
        run.status = "running"
        run.current_stage = None
        run.lease_owner = "expired-worker"
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.attempt_count), ("waiting_human", 2), run.error_code
        )
        self.assertEqual(await recorded_build_revision(self.session, run), audit_id)
        duplicate = await self.session.scalar(
            select(AgentRunEvent.id).where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "build_approval_recorded",
            )
        )
        self.assertIsNone(duplicate)

    async def test_checkpoint_for_another_review_cannot_resume_generation(self):
        run = await self.submit_build_revision()
        self.draft.side_effect = [
            BuildChecksFailedError("Failed", repair_key="r", candidate_key="c"),
            DEFAULT,
        ]
        await self.worker.run_once()
        with patch(
            "core.v1.services.agents.jobs.worker.recorded_build_revision",
            return_value=uuid4(),
        ):
            await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")
        self.assertEqual(self.draft.await_count, 2)
        self.assertEqual([a.run_id for a in await self.alerts()], [run.id])

    async def test_only_requested_revision_is_a_build_command_and_alert(self):
        _, artifact_id = await self.start_build()
        args = dict(
            action="decide_build",
            conversation_id=self.conversation.id,
            artifact_id=artifact_id,
        )
        for decision, regenerate, expected in [
            ("approve", False, False),
            ("request_changes", False, False),
            ("request_changes", True, True),
        ]:
            run = await self.submit(
                DecideBuildAction(
                    **args,
                    decision=decision,
                    revise_after_request=regenerate,
                    comment="An approved test change.",
                )
            )
            self.assertEqual(is_build_execution(run), expected)
            selected = await self.session.scalar(
                build_runs(run.system_id, run.system_version_id).where(
                    AgentRun.id == run.id
                )
            )
            self.assertEqual(selected is not None, expected)
            run.status = "failed"
            run.error_code = "provider_invalid_response"
            await self.session.commit()
            self.assertEqual(
                [alert.run_id for alert in await self.alerts()],
                [run.id] if expected else [],
            )

    async def test_build_reloads_changed_inputs_once_without_another_user_action(self):
        self.draft.side_effect = [ArtifactInputsChanged("Inputs changed."), DEFAULT]
        response = await self._stream({"action": "start_build"})
        self.assertIn("refresh_inputs", response.text)
        self.assertIn("waiting_for_build_approval", response.text)
        self.assertEqual(self.draft.await_count, 2)

    async def test_buffered_event_after_rollback_preserves_workflow_error(self):
        run = await self.submit()
        run_id = run.id

        async def events():
            self.session.expire_all()
            yield SimpleNamespace(name="workflow_progress", data={"step": "checks"})
            raise ConflictError("The workflow inputs changed.")

        prepared = SimpleNamespace(events=events(), aclose=AsyncMock())
        with (
            patch(
                "core.v1.services.agents.jobs.worker.AgentWorkflowService.prepare_stream",
                new=AsyncMock(return_value=prepared),
            ),
            patch.object(
                self.worker, "_record_event", new_callable=AsyncMock
            ) as record,
            self.assertRaisesRegex(ConflictError, "workflow inputs changed"),
        ):
            await self.worker.execute_claimed(
                self.session, run, self.principal, self.provider
            )
        record.assert_awaited_once_with(run_id, "workflow_progress", {"step": "checks"})
        prepared.aclose.assert_awaited_once()

    async def submit(self, action=None):
        result = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            action
            or StartBuildAction(action="start_build", comment="Use the approved plan."),
            uuid4(),
        )
        return await self.session.get(AgentRun, result.id)

    async def alerts(self, principal=None):
        return await WorkspaceService.build_alerts(
            self.session, principal or self.principal
        )

    async def reliability(self):
        result = await workflow_metrics(
            self.system.id, self.principal, self.session, limit=1, offset=99
        )
        return result["build_reliability"]

    async def test_first_worker_attempt_measurement(self):
        empty = await self.reliability()
        self.assertIsNone(empty["time_to_first_verified_build_ms"])
        self.assertIsNone(empty["first_worker_attempt_pass_rate"])
        await self.submit()
        self.assertEqual((await self.reliability())["in_progress"], 1)
        await self.worker.run_once()
        result = await self.reliability()
        self.assertEqual(result["first_worker_attempt_pass_rate"], 1.0)
        self.assertIsNone(result["automatic_recovery_rate"])

    async def test_transient_retry_resumes_checkpoint_and_keeps_approval(self):
        run = await self.submit()
        self.draft.side_effect = ProviderUnavailableError("provider_timeout")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.assertEqual(run.current_step, "build_retry_scheduled")
        self.assertIsNone(run.lease_expires_at)
        self.assertEqual(await self.alerts(), [])
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 2)
        events = await self.session.scalars(
            select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run.id)
        )
        self.assertIn("waiting_for_build_approval", list(events))
        messages = await self.session.scalars(
            select(Message.id).where(Message.body == "Use the approved plan.")
        )
        self.assertEqual(len(list(messages)), 1)

    async def test_manual_retry_joins_build_backoff_and_cancellation_stays_terminal(
        self,
    ):
        """Retry cannot evade the active Build's delay or its cancellation."""
        run = await self.submit()
        self.draft.side_effect = ProviderUnavailableError("provider_unavailable")
        await self.worker.run_once()
        await self.session.refresh(run)
        eligible_at = run.lease_expires_at
        self.assertEqual((run.status, run.attempt_count), ("queued", 1))
        self.assertGreater(eligible_at, datetime.now(UTC))
        retry = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            RetryCurrentStepAction(
                action="retry_current_step", conversation_id=run.conversation_id
            ),
            uuid4(),
        )
        self.assertTrue(retry.reused)
        self.assertEqual(retry.id, run.id)
        self.assertEqual(run.lease_expires_at, eligible_at)
        system_id, run_id = self.system.id, run.id
        self.assertFalse(await self.worker.run_once())
        self.assertEqual(self.draft.await_count, 1)
        await AgentRunService.cancel(self.session, self.principal, system_id, run_id)
        await self.session.refresh(run)
        self.assertEqual(run.status, "cancelled")
        self.assertFalse(await self.worker.run_once())
        self.assertEqual(self.draft.await_count, 1)

    async def test_manual_retry_joins_compound_build_revision_recovery(self):
        """An audited request-changes command remains the single repair owner."""
        run = await self.submit_build_revision()
        self.draft.side_effect = ProviderUnavailableError("provider_unavailable")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.assertIsNotNone(await recorded_build_revision(self.session, run))
        calls = self.draft.await_count
        retry = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            RetryCurrentStepAction(
                action="retry_current_step", conversation_id=run.conversation_id
            ),
            uuid4(),
        )
        self.assertTrue(retry.reused)
        self.assertEqual(retry.id, run.id)
        self.assertFalse(await self.worker.run_once())
        self.assertEqual(self.draft.await_count, calls)

    async def test_saved_source_correction_resumes_once_without_a_user_retry(self):
        run = await self.submit()
        self.draft.side_effect = SavedBuildRepairError("provider_invalid_response")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(
            (run.status, run.current_step), ("queued", "build_retry_scheduled")
        )
        self.assertEqual(await self.alerts(), [])
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 2))

    async def test_reclaimed_build_waits_for_previous_workers_conversation_lock(self):
        run = await self.submit()
        self.draft.side_effect = ProviderUnavailableError("provider_timeout")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        # Recreate the incident: an earlier worker's lease expires before
        # its PostgreSQL session releases the conversation lock.
        lock = ConversationExecutionLock(run.conversation_id)
        await lock.acquire()
        try:
            run.status = "running"
            run.current_step = "coding_tools"
            run.lease_owner = "previous-worker"
            run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await self.session.commit()
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")
            self.assertGreater(run.lease_expires_at, datetime.now(UTC))
            self.assertFalse(await self.worker.run_once())
            self.assertEqual(self.draft.await_count, 1)
            self.assertEqual(await self.alerts(), [])
        finally:
            await lock.release()

        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(self.draft.await_count, 2)
        messages = await self.session.scalars(
            select(Message.id).where(Message.body == "Use the approved plan.")
        )
        self.assertEqual(len(list(messages)), 1)

    async def test_exhausted_review_does_not_restart_the_same_build(self):
        from core.v1.services.agents.runtime.quality_review import (
            InvalidReviewResponseError,
        )

        run = await self.submit()
        exhausted = InvalidReviewResponseError()
        exhausted.recoverable_response = False
        self.draft.side_effect = exhausted
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 1))
        self.assertFalse(await self.worker.run_once())

    async def test_repeated_provider_failures_pause_after_the_retry_budget(self):
        run = await self.submit()
        categories = (
            "provider_quota",
            "provider_invalid_response",
            "provider_output_truncated",
        )
        for index, category in enumerate(categories):
            self.draft.side_effect = ProviderUnavailableError(category)
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")
            if category == "provider_quota":
                self.assertGreater(run.lease_expires_at, datetime.now(UTC))
                self.assertFalse(await self.worker.run_once())
                run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
                await self.session.commit()
            else:
                self.assertIsNone(run.lease_expires_at)
            self.assertEqual(run.attempt_count, index + 1)
        self.draft.side_effect = ProviderUnavailableError("provider_invalid_response")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 4))
        self.assertFalse(await self.worker.run_once())

    async def test_business_answer_resumes_once_and_reaches_generation(self):
        data = (await self.client.get(self.decisions_url)).json()
        question_id = data["decisions"][0]["id"]
        run = await self.submit()
        self.draft.side_effect = BuildDecisionRequired(
            "Build needs a decision.", data["scope_key"], [question_id]
        )
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(await self.alerts(), [])
        self.assertEqual((await self.reliability())["waiting_for_decision"], 1)
        pending = (await self.client.get(self.decisions_url)).json()
        self.assertEqual(pending["blocking_decision_ids"], [question_id])
        payload = {
            "scope_key": data["scope_key"],
            "decision_id": question_id,
            "answer": "Lead workspace",
        }
        for expected in (True, False):
            response = await self.client.post(self.decisions_url, json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["resumed"], expected)
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertIsNone(run.error_code)
        self.assertEqual(
            self.draft.call_args.args[1].build_decision_answers,
            ((question_id, "Lead workspace"),),
        )

    async def test_failed_checks_alert_until_revision_passes(self):
        failed = await self.submit()
        self.output.status = "checks_failed"
        self.output.checks[0].exit_code = 1
        await self.worker.run_once()
        self.assertEqual([a.run_id for a in await self.alerts()], [failed.id])
        self.assertIsNone((await self.reliability())["time_to_first_verified_build_ms"])
        revision = await self.submit(
            ReviseBuildAction(
                action="revise_build",
                conversation_id=failed.conversation_id,
                comment="Correct the failed check.",
            )
        )
        self.draft.side_effect = ProviderUnavailableError("provider_unavailable")
        await self.worker.run_once()
        await self.session.refresh(revision)
        self.assertEqual(revision.status, "queued")
        self.assertGreater(revision.lease_expires_at, datetime.now(UTC))
        revision.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.output.status = "checks_passed"
        self.output.checks[0].exit_code = 0
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(revision)
        self.assertEqual(revision.status, "waiting_human")
        self.assertEqual(await self.alerts(), [])

        result = await self.reliability()
        self.assertEqual(result["commands"], 2)
        first_pass = await self.session.scalar(
            select(AgentRunEvent.created_at)
            .where(
                AgentRunEvent.run_id == revision.id,
                AgentRunEvent.event_type.in_(
                    ("build_completed", "waiting_for_build_approval")
                ),
            )
            .order_by(AgentRunEvent.created_at)
            .limit(1)
        )
        self.assertEqual(
            result["time_to_first_verified_build_ms"],
            round((first_pass - failed.created_at).total_seconds() * 1000),
        )
        self.assertEqual(result["first_worker_attempt_pass_rate"], 0.0)
        self.assertEqual(result["automatic_recovery_rate"], 1.0)
        self.assertEqual(result["engineering_intervention_rate"], 0.5)

    async def test_whole_project_failure_resumes_from_the_saved_candidate(self):
        run = await self.submit()
        check = self.output.checks[-1]
        self.output.status = "checks_failed"
        check.exit_code = 1
        check.failed_test_names = ["test_result"]
        self.output.diagnoses = [
            BuildDiagnosis(
                category="application",
                explanation="The observed result differs from the required result.",
                evidence="test_result failed",
                affected_paths=[self.output.project.files[0].path],
            )
        ]
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.assertEqual(run.current_step, "build_retry_scheduled")
        self.output.status = "checks_passed"
        check.exit_code = 0
        check.failed_test_names = []
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 2))
        saved = self.draft.await_args.args[1].prior
        self.assertIsNotNone(saved)
        self.assertIn("test_result failed", saved.source.content)

    async def test_exhausted_task_checks_have_a_distinct_failure_code(self):
        run = await self.submit()
        artifact_id = str(uuid4())
        self.draft.side_effect = BuildChecksFailedError(
            "Build is paused for technical review. Your work is saved.",
            task_id="TASK-001",
            artifact_id=artifact_id,
        )

        await self.worker.run_once()
        await self.session.refresh(run)

        self.assertEqual(run.status, "failed")
        self.assertEqual(run.error_code, "build_checks_failed")
        failure = await self.session.scalar(
            select(AgentRunEvent.payload).where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "workflow_failed",
            )
        )
        self.assertEqual(
            (failure["task_id"], failure["artifact_id"]), ("TASK-001", artifact_id)
        )
        self.assertNotIn(artifact_id, failure["message"])

    async def test_saved_task_defects_continue_the_original_command_to_approval(self):
        run = await self.submit()
        self.draft.side_effect = [
            BuildChecksFailedError(
                "Saved code review.", repair_key="review", candidate_key="first"
            ),
            BuildChecksFailedError(
                "Saved native diagnosis.", repair_key="test", candidate_key="second"
            ),
            DEFAULT,
        ]
        for _ in range(2):
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(
                (run.status, run.current_step), ("queued", "build_retry_scheduled")
            )
            self.assertEqual(await self.alerts(), [])
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 3))
        self.assertEqual((await self.reliability())["automatic_recovery_rate"], 1.0)

    async def test_repeated_defects_resume_immediately_then_reach_review(self):
        run = await self.submit()
        self.draft.side_effect = [
            BuildChecksFailedError(
                "First review.", repair_key="same", candidate_key="first"
            ),
            BuildChecksFailedError(
                "Rephrased.", repair_key="same", candidate_key="second"
            ),
            DEFAULT,
        ]
        await self.worker.run_once()
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("queued", 2))
        self.assertIsNone(run.lease_expires_at)
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 3))
        self.assertEqual(await self.alerts(), [])

    async def test_identical_saved_failure_pauses_after_one_automatic_retry(self):
        run = await self.submit()
        self.draft.side_effect = [
            BuildChecksFailedError(
                "First diagnosis.", repair_key="same", candidate_key="same-source"
            ),
            BuildChecksFailedError(
                "Rephrased diagnosis.", repair_key="same", candidate_key="same-source"
            ),
        ]
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.assertIsNone(run.lease_expires_at)
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 2))
        self.assertEqual(run.error_code, "build_checks_failed")
        self.assertFalse(await self.worker.run_once())

    async def test_provider_retry_tracks_the_exact_rejected_checkpoint(self):
        run = await self.submit()
        initial = ProviderUnavailableError("provider_invalid_response")
        initial.rejected_build_checkpoint = ("same-finding", "first-candidate")
        changed = ProviderUnavailableError("provider_invalid_response")
        changed.rejected_build_checkpoint = ("same-finding", "revised-candidate")
        self.draft.side_effect = [initial, changed, changed]

        for _ in range(2):
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")

        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 3))
        self.assertFalse(await self.worker.run_once())

    async def test_only_new_task_completion_restores_build_retry_budget(self):
        run = await self.submit()
        self.draft.side_effect = ProviderUnavailableError("provider_invalid_response")

        async def complete_task(task_id):
            await AgentRunStore.append(
                self.session,
                run,
                "workflow_progress",
                {"step": "task_completed", "task_id": task_id},
            )
            await self.session.commit()

        await complete_task("TASK-001")
        for _ in range(3):
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")
        await complete_task("TASK-002")
        for _ in range(3):
            await self.worker.run_once()
            await self.session.refresh(run)
            self.assertEqual(run.status, "queued")
        await complete_task("TASK-002")
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "failed")

    async def test_answer_arriving_before_worker_records_block_is_used(self):
        snapshot = (await self.client.get(self.decisions_url)).json()
        key = snapshot["decisions"][0]["id"]
        run = await self.submit()
        response = await self.client.post(
            self.decisions_url,
            json={
                "scope_key": snapshot["scope_key"],
                "decision_id": key,
                "answer": "Lead workspace",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.draft.side_effect = BuildDecisionRequired(
            "Earlier snapshot needed an answer.", snapshot["scope_key"], [key]
        )
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        self.draft.side_effect = None
        await self.worker.run_once()
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertIsNone(run.error_code)
