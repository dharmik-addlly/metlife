"""Verify durable recovery through a real lifecycle graph with a scripted provider."""

import asyncio
import hashlib
import unittest
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import event, select, update
from sqlalchemy.orm import with_loader_criteria

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.graph.streaming import _failed_generation
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.budget import Ledger, ProjectBudget
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    merge_group_reviews,
)
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationDecisionOutput,
    ClarificationQuestionOutput,
    ContextPackageOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.lifecycle import load_lifecycle_summary
from core.v1.services.system import SystemService
from core.v1.services.workspace import AccessService
from model.api.v1.context import (
    ClarificationAnswerItem,
    ClarificationAnswersRequest,
    DecideContextPackageAction,
    RetryCurrentStepAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.system import SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    Artifact,
    Conversation,
    Execution,
    LifecycleBudget,
    Message,
)
from tests.agent_lifecycle_fixture import AgentLifecycleCase
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    _package_result,
    requirements_result,
)
from utils.v1.enum import (
    AssignmentStatus,
    ContextDecision,
    LifecycleStage,
    MessageKind,
    QuestionAnswerMode,
    ReviewGate,
    RoleKey,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError


def isolated_stage_worker(fixture):
    """Use the real queue on the rollback fixture's one project and connection."""
    # Match DatabaseManager so reads cannot hide missing flushes in worker paths.
    fixture.session.autoflush = False
    system_id = fixture.system.id

    @event.listens_for(fixture.session.sync_session, "do_orm_execute")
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
        yield fixture.session

    worker = AgentRunWorker(
        SimpleNamespace(session=fixture_session),
        fixture.graph,
        lambda: nullcontext(fixture.provider),
        fixture.storage,
        worker_id="stage-test",
        lease_seconds=120,
        poll_seconds=1,
    )

    # This rollback-only fixture shares one connection. The live worker uses
    # separate transactions for progress events and graph writes.
    progress_events = []

    async def collect_progress(_run_id, event_type, _data):
        progress_events.append(event_type)

    worker._record_event = collect_progress

    return worker, progress_events


def rejected_review(candidate="a" * 64):
    error = QualityReviewError(
        ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Source",
                    candidate_location="Scope",
                    status="missing",
                    explanation="A condition was omitted.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="Scope",
                    issue="A condition was omitted.",
                    evidence="Private source excerpt",
                    correction="Restore the omitted condition.",
                    severity="material",
                    confidence="high",
                )
            ],
        )
    )
    error.rejected_candidate_hash = candidate
    return error


class ReviewCheckpointTests(unittest.TestCase):
    def test_review_needs_an_identified_candidate_and_blocking_correction(self):
        self.assertFalse(rejected_review(None).can_repair_checkpoint)
        for field, value in (
            ("severity", "minor"),
            ("confidence", "low"),
            ("issue", " "),
            ("location", " "),
            ("correction", " "),
        ):
            with self.subTest(field=field):
                failure = rejected_review()
                setattr(failure.review.findings[0], field, value)
                self.assertFalse(failure.can_repair_checkpoint)

    def test_combined_review_binds_full_draft_and_preserves_stops(self):
        draft = _package_result("Complete package").output
        digest = hashlib.sha256(draft.model_dump_json().encode()).hexdigest()
        for stopped in (False, True):
            first = rejected_review()
            first.retry_stopped = stopped
            with self.assertRaises(QualityReviewError) as caught:
                merge_group_reviews(
                    [first, rejected_review()], draft, 0, include_first_coverage=True
                )
            self.assertEqual(caught.exception.rejected_candidate_hash, digest)
            self.assertEqual(caught.exception.can_repair_checkpoint, not stopped)

    def test_only_matching_generation_failures_allow_checkpoint_repair(self):
        owner, task_id = str(uuid4()), str(uuid4())
        task = SimpleNamespace(name="data_mapping_agent", id=task_id, error="failure")
        snapshot = SimpleNamespace(
            tasks=[task],
            interrupts=(),
            metadata={"aiae_workflow_correlation_id": owner},
        )
        self.assertEqual(
            _failed_generation(snapshot, review_repair=True),
            (owner, task.name, task_id),
        )
        for node in (
            "data_mapping_gate",
            "data_flow_agent",
            "prototype_agent",
            "build_agent",
            "build_delivery",
        ):
            with self.subTest(node=node), patch.object(task, "name", node):
                self.assertIsNone(_failed_generation(snapshot, review_repair=True))
        snapshot.metadata["aiae_transition_kind"] = "cancelled"
        self.assertIsNone(_failed_generation(snapshot, review_repair=True))


class StageJobRecoveryTests(AgentLifecycleCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()

        self.worker, self.progress_events = isolated_stage_worker(self)

    async def submit(self):
        self.provider = LifecycleProvider(
            [
                _agent_result(ClarificationBatchOutput(), "c"),
                _agent_result(ClarificationBatchOutput(), "d"),
                _package_result("before review"),
            ]
        )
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

    async def execute(self, run):
        await self.worker.run_once()
        await self.session.refresh(run)

    async def test_stage_timer_spans_automatic_retries_and_changes_on_handoff(self):
        run = await self.submit()
        run.started_at = datetime.now(UTC) - timedelta(minutes=15)
        run.created_at = run.started_at - timedelta(seconds=1)
        run.status = "running"

        def execution(kind, minute, status):
            row = Execution(
                system_id=run.system_id,
                system_version_id=run.system_version_id,
                correlation_id=run.correlation_id,
                run_type=kind,
                status=status,
                started_at=run.started_at + timedelta(minutes=minute),
            )
            self.session.add(row)
            return row

        async def check_stage(kind, started):
            await self.session.flush()
            summary = await load_lifecycle_summary(
                self.session, run.system_id, run.system_version_id, run.current_stage
            )
            current = next(item for item in summary["runs"] if item["id"] == run.id)
            self.assertEqual(current["stage_run_type"], kind)
            self.assertEqual(current["stage_started_at"], started)

        run.current_stage = "interactive_prototype"
        # A handoff can reuse the previous command's correlation ID.
        execution("html_prototype", -5, "succeeded")
        execution("test_case_baseline", 0, "succeeded")
        first = execution("html_prototype", 2, "failed")
        retry = execution("html_prototype", 8, "running")
        execution("workflow_observation", 9, "succeeded")
        await check_stage("html_prototype", first.started_at)
        retry.status, run.status = "failed", "queued"
        retry.state_version += 1
        await check_stage("html_prototype", first.started_at)
        run.status = "running"
        execution("html_prototype", 10, "succeeded")
        run.current_stage = "synthetic_data"
        next_stage = execution("synthetic_dataset", 12, "running")
        await check_stage("synthetic_dataset", next_stage.started_at)

    async def test_first_context_start_from_intake_with_worker_autoflush_disabled(self):
        self.system.current_stage = LifecycleStage.INTAKE
        await self.session.commit()
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            StartContextAction(action="start_context", view_key="context"),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 1))
        await self.session.refresh(self.system)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)
        thread = await self.session.get(Conversation, run.conversation_id)
        self.assertEqual(thread.stage_key, LifecycleStage.CONTEXT)
        self.assertEqual(thread.system_version_id, run.system_version_id)
        self.assertEqual(thread.view_key, "context")
        self.assertEqual(len(self.provider.requests), 1)

    def test_single_preference_routing_uses_mechanism_instead_of_wording(self):
        for fields, optional, expected in (
            ({"custom_answer": "Low by default"}, True, False),
            ({"selected_answers": ["Low"]}, True, False),
            ({"custom_answer": "Low by default"}, False, True),
            ({"not_sure": True}, True, True),
            ({"custom_answer": "TBD"}, True, False),
            ({"custom_answer": "未定"}, True, False),
            ({"artifact_ids": [uuid4()]}, True, True),
        ):
            with self.subTest(fields=fields, optional=optional):
                request = ClarificationAnswersRequest(
                    question_batch_id=uuid4(),
                    answers=[ClarificationAnswerItem(question_id=uuid4(), **fields)],
                )
                self.assertEqual(
                    ClarificationService.needs_follow_up(
                        request, single_optional_question=optional
                    ),
                    expected,
                )

    async def test_optional_preference_reaches_draft_without_second_batch(self):
        first = await self.submit()
        question = ClarificationQuestionOutput(
            topic="Task priority",
            question="Which priority should a new task use?",
            reason="Otherwise priority is unset.",
            required=False,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
        )
        self.provider.results = [
            _agent_result(ClarificationBatchOutput(questions=[question]), "a"),
            _package_result("priority"),
        ]
        await self.execute(first)
        saved = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            SubmitAnswersAction(
                action="submit_answers",
                conversation_id=self.conversation.id,
                question_batch_id=saved.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=saved.id, custom_answer="Default to Low"
                    )
                ],
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertEqual(self.progress_events.count("waiting_for_answers"), 1)
        self.assertEqual(self.progress_events.count("context_package_started"), 1)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)
        self.assertEqual(
            [r.response_schema for r in self.provider.requests],
            [ClarificationBatchOutput, ContextPackageOutput],
        )
        self.assertIn("Default to Low", str(self.provider.requests[-1].messages))

    async def test_clarification_rechecks_answers_until_required_gaps_close(self):
        first = await self.submit()

        def question(topic, text, *, required=True):
            return ClarificationQuestionOutput(
                topic=topic,
                question=text,
                reason="Needed to define branch behavior.",
                required=required,
                answer_mode=QuestionAnswerMode.FREE_TEXT,
            )

        window = question("booking window", "How many days ahead can staff book?")
        window.answer_mode = QuestionAnswerMode.SINGLE_CHOICE
        window.suggested_answers = ["30 days", "45 days"]
        approver = question("exceptions", "Who can approve booking exceptions?")
        regional = question(
            "exceptions", "Can regional supervisors approve exceptions?"
        )
        optional = question(
            "labels", "What should the register be called?", required=False
        )
        self.provider.results = [
            _agent_result(
                ClarificationBatchOutput(questions=[window, approver, optional]),
                "a",
            ),
            _agent_result(
                ClarificationBatchOutput(questions=[approver]),
                "b",
            ),
            _agent_result(ClarificationBatchOutput(questions=[regional]), "c"),
            _agent_result(ClarificationBatchOutput(), "d"),
            _package_result("ready for review"),
        ]

        async def latest_questions():
            messages = list(
                await self.session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == self.conversation.id,
                        Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                    )
                    .order_by(Message.sequence_no.desc())
                )
            )
            batch_id = messages[0].question_batch_id
            return batch_id, {
                row.body: row.id
                for row in messages
                if row.question_batch_id == batch_id
            }

        async def answer(batch_id, answers, *, fail_review_once=False, replaces=None):
            submitted = await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                SubmitAnswersAction(
                    action="submit_answers",
                    conversation_id=self.conversation.id,
                    question_batch_id=batch_id,
                    answers=answers,
                    replaces_package_id=replaces,
                ),
                uuid4(),
            )
            run = await self.session.get(AgentRun, submitted.id)
            if fail_review_once:
                with patch.object(
                    self.provider,
                    "generate",
                    side_effect=ProviderUnavailableError("provider_timeout"),
                ):
                    await self.execute(run)
                self.assertEqual(run.status, "queued", run.error_code)
            await self.execute(run)
            self.assertEqual(run.status, "waiting_human", run.error_code)

        await self.execute(first)
        self.assertEqual(first.status, "waiting_human", first.error_code)
        batch, questions = await latest_questions()
        self.provider.results[0].output.decision_reviews = [
            ClarificationDecisionOutput(
                question_id=str(questions[approver.question]),
                status="unknown",
                follow_up_number=1,
            ),
        ]
        await answer(
            batch,
            [
                ClarificationAnswerItem(
                    question_id=questions[window.question], selected_answers=["45 days"]
                ),
                ClarificationAnswerItem(
                    question_id=questions[approver.question], not_sure=True
                ),
            ],
            fail_review_once=True,
        )
        follow_up, questions = await latest_questions()
        self.assertNotEqual(follow_up, batch)
        self.assertEqual(set(questions), {approver.question})
        self.assertNotIn("context_package_completed", self.progress_events)

        self.provider.results[0].output.decision_reviews = [
            ClarificationDecisionOutput(
                question_id=str(questions[approver.question]),
                status="partial",
                follow_up_number=1,
            ),
        ]
        await answer(
            follow_up,
            [
                ClarificationAnswerItem(
                    question_id=questions[approver.question],
                    custom_answer="Supervisors",
                ),
            ],
        )
        narrower, questions = await latest_questions()
        self.assertEqual(set(questions), {regional.question})
        self.assertNotIn("context_package_completed", self.progress_events)

        self.provider.results[0].output.decision_reviews = [
            ClarificationDecisionOutput(
                question_id=str(questions[regional.question]), status="resolved"
            ),
        ]
        await answer(
            narrower,
            [
                ClarificationAnswerItem(
                    question_id=questions[regional.question],
                    custom_answer="No, only branch supervisors",
                ),
            ],
        )
        self.assertEqual(self.progress_events.count("waiting_for_answers"), 3)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)
        schemas = [request.response_schema for request in self.provider.requests]
        self.assertEqual(schemas.count(ClarificationBatchOutput), 4)
        self.assertEqual(schemas.count(ContextPackageOutput), 1)
        clarification = [
            request.system_instruction
            for request in self.provider.requests
            if request.response_schema is ClarificationBatchOutput
        ]
        self.assertIn("same observable behavior", clarification[0])
        self.assertIn("privately try to write an acceptance test", clarification[0])
        self.assertIn("The owner explicitly selected listed answers", clarification[1])
        for recheck in clarification[1:]:
            self.assertIn("including downstream requirements and tests", recheck)
            self.assertIn("Leave routine design choices to engineering", recheck)
        saved_answers = list(
            await self.session.scalars(
                select(Message).where(
                    Message.conversation_id == self.conversation.id,
                    Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                )
            )
        )
        self.assertEqual(len(saved_answers), 4)

        summary = await load_lifecycle_summary(
            self.session,
            self.system.id,
            self.system.working_version_id,
            self.system.current_stage,
        )
        package_id = summary["artifacts"]["context_package"]["artifact_id"]
        self.provider.results.append(_package_result("updated answer"))
        await answer(
            narrower,
            [
                ClarificationAnswerItem(
                    question_id=questions[regional.question],
                    custom_answer="No, only the branch supervisor on duty",
                )
            ],
            replaces=package_id,
        )
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 2)

    async def test_enabled_allowance_charges_actual_lifecycle_calls(self):
        run = await self.submit()
        version = run.system_version_id
        budget = ProjectBudget(
            self.system.id, version, False, self.worker._database.session
        )
        with (
            # The fixture's requests list omits its automatic quality reviews.
            patch.object(
                self.provider, "generate", wraps=self.provider.generate
            ) as send,
            patch.object(
                agent_run_config, "AIAE_SMALL_BUDGET_VERSION_IDS", frozenset({version})
            ),
            patch(
                "core.v1.services.agents.workflow.service.ProjectBudget",
                return_value=budget,
            ),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        row = await self.session.get(LifecycleBudget, version)
        charges = Ledger.model_validate(row.body).charges
        self.assertTrue(charges)
        self.assertEqual(len(charges), send.await_count)
        self.assertTrue(all(charge.settled for charge in charges.values()))

    async def test_spent_version_reports_its_receipts_without_requeue(self):
        run = await self.submit()
        version = run.system_version_id
        budget = ProjectBudget(
            self.system.id, version, False, self.worker._database.session
        )
        ledger = Ledger(started=0.0, authorized_extension=False)
        ledger.verified["TASK-001"] = str(uuid4())
        self.session.add(
            LifecycleBudget(system_version_id=version, body=ledger.model_dump())
        )
        await self.session.commit()
        with (
            patch.object(
                agent_run_config, "AIAE_SMALL_BUDGET_VERSION_IDS", frozenset({version})
            ),
            patch(
                "core.v1.services.agents.workflow.service.ProjectBudget",
                return_value=budget,
            ),
        ):
            await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 1))
        self.assertFalse(self.provider.requests)
        report = await self.session.scalar(
            select(AgentRunEvent.payload).where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "workflow_failed",
            )
        )
        self.assertEqual(report["error_code"], "lifecycle_budget_exhausted")
        self.assertEqual(report["outcome"], "blocked")
        self.assertFalse(report["fully_verified"])
        self.assertEqual(report["checked_task_receipts"], ledger.verified)

    async def test_cancelled_context_review_reuses_draft_after_fenced_write(self):
        run = await self.submit()
        graph = self.graph._require_graph()
        store = graph.controller.store
        save = store.save
        generate = self.provider.generate

        async def cancel_during_review(request):
            if request.response_schema.__name__ == "ArtifactQualityReview":
                await AgentRunService.cancel(
                    self.session, self.principal, self.system.id, run.id
                )
                raise ProviderUnavailableError("provider_timeout")
            return await generate(request)

        async def fence_cancelled(head, previous):
            if head.node == "context_package_agent" and head.kind == "failed":
                raise ConflictError("This run no longer owns the generation step.")
            await save(head, previous)

        with (
            patch.object(self.provider, "generate", side_effect=cancel_during_review),
            patch.object(store, "save", side_effect=fence_cancelled),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "cancelled")
        head = await store.read(f"context:{self.conversation.id}")
        self.assertEqual(head.node, "context_package_agent")
        self.assertIsNone(head.error)

        async def submit_retry():
            return await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=self.conversation.id
                ),
                uuid4(),
            )

        retry = await submit_retry()
        self.assertEqual((await submit_retry()).id, retry.id)
        resumed = await self.session.get(AgentRun, retry.id)
        with patch.object(self.provider, "generate", wraps=generate) as calls:
            await self.execute(resumed)
        self.assertEqual(resumed.status, "waiting_human")
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)
        self.assertEqual(self.progress_events.count("context_package_completed"), 1)
        self.assertEqual(
            [c.args[0].response_schema.__name__ for c in calls.await_args_list],
            ["ArtifactQualityReview"],
        )

    async def test_manual_retry_reuses_original_command_during_provider_backoff(self):
        run = await self.submit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_rate_limit"),
        ):
            await self.execute(run)
        self.assertEqual((run.action, run.status), ("start_context", "queued"))
        self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
        deadline = run.lease_expires_at
        self.assertIsNotNone(deadline)
        for key in (None, "another-tab"):
            retry = await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                RetryCurrentStepAction(
                    action="retry_current_step", conversation_id=self.conversation.id
                ),
                uuid4(),
                idempotency_key=key,
            )
            self.assertEqual((retry.id, retry.reused), (run.id, True))
        self.assertEqual(run.lease_expires_at, deadline)
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 2))
        self.assertFalse(await self.worker.run_once())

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
        self.assertIsNone(run.lease_expires_at)
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 2)
        events = list(
            await self.session.scalars(
                select(AgentRunEvent.event_type).where(AgentRunEvent.run_id == run.id)
            )
        )
        self.assertEqual(events.count("stage_retry_scheduled"), 1)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)

    @patch.object(gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False)
    async def test_actionable_review_retries_the_bound_node_before_approval(self):
        run = await self.submit()
        service = "core.v1.services.context.context_package_service"
        with (
            patch.object(agent_run_config, "AIAE_CONTEXT_ATTEMPTS", 1),
            patch(f"{service}._audit_package", side_effect=rejected_review()),
        ):
            await self.execute(run)
        self.assertEqual(
            (run.status, run.current_step), ("queued", "stage_retry_scheduled")
        )
        command, node, task = run.request_payload["_recovery_origin"]
        self.assertEqual(command, str(run.correlation_id))
        self.assertEqual(node, "context_package_agent")
        self.assertTrue(task)
        self.assertNotIn("waiting_for_approval", self.progress_events)
        event = await self.session.scalar(
            select(AgentRunEvent).where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "stage_retry_scheduled",
            )
        )
        self.assertEqual(event.payload["failure_category"], "evidence_review")
        self.assertNotIn("Private source excerpt", str(event.payload))
        self.assertNotIn("Restore the omitted condition", str(run.request_payload))
        await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 2))
        self.assertEqual(
            sum(
                r.response_schema is ContextPackageOutput
                for r in self.provider.requests
            ),
            1,
        )
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)

    async def test_review_recovery_stops_even_when_the_candidate_changes(self):
        run = await self.submit()
        with patch.object(
            ContextPackageService,
            "generate",
            side_effect=[rejected_review(), rejected_review("b" * 64)],
        ):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 2))
        self.assertNotIn("waiting_for_approval", self.progress_events)
        self.assertFalse(await self.worker.run_once())

    async def test_review_recovery_rejects_changed_task_id(self):
        run = await self.submit()
        with patch.object(
            ContextPackageService, "generate", side_effect=rejected_review()
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        command, node, _ = run.request_payload["_recovery_origin"]
        run.request_payload = {
            **run.request_payload,
            "_recovery_origin": [command, node, str(uuid4())],
        }
        await self.session.commit()
        with patch.object(ContextPackageService, "generate") as generate:
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        generate.assert_not_called()

    async def test_reclaimed_worker_cannot_publish_its_late_context(self):
        from model.database.v1 import Artifact

        run = await self.submit()
        system_id, run_id = self.system.id, run.id
        generate = self.provider.generate

        async def transfer_lease(request):
            result = await generate(request)
            if request.response_schema is ContextPackageOutput:
                await self.session.execute(
                    update(AgentRun)
                    .where(AgentRun.id == run_id)
                    .values(lease_owner="replacement", attempt_count=2)
                    .execution_options(synchronize_session=False)
                )
                await self.session.commit()
            return result

        with patch.object(self.provider, "generate", side_effect=transfer_lease):
            await self.execute(run)
        self.assertEqual(run.lease_owner, "replacement")
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(
                    Artifact.system_id == system_id, Artifact.kind == "context_package"
                )
            )
        )

    async def test_worker_recovery_retains_the_stage_model_retry_budget(self):
        run = await self.submit()
        starts = []

        async def collect_start(_run_id, name, data):
            if name == "workflow_observation" and data.get("status") == "running":
                starts.append(data)

        self.worker._record_event = collect_start
        with (
            patch.object(agent_run_config, "AIAE_STAGE_RECOVERY_LIMIT", 1),
            patch.object(
                self.provider,
                "generate",
                side_effect=ProviderUnavailableError("provider_timeout"),
            ) as model,
        ):
            for _ in range(2):
                await self.execute(run)
                self.assertEqual(run.status, "queued")
                self.assertEqual(len(starts), 1)
                # Replay the start event that the live worker commits separately.
                await AgentRunStore.append(
                    self.session, run, "workflow_observation", starts.pop()
                )
                await self.session.commit()
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        self.assertEqual(run.error_code, "stage_recovery_budget_exhausted")
        self.assertEqual(model.await_count, 2)

    async def test_repeated_identical_schema_failure_stops_with_safe_location(self):
        run = await self.submit()
        error = StructuredResponseError(
            ClarificationBatchOutput,
            "schema",
            "Invalid response",
            [{"path": ["questions", 0, "text"], "issue": "missing"}],
            raw="private project detail",
        )
        with patch.object(self.provider, "generate", side_effect=error):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("failed", 2))
        self.assertIn("questions.0.text", run.current_message)
        self.assertNotIn("private project detail", run.current_message)
        self.assertFalse(await self.worker.run_once())

    async def test_unusable_verdict_preserves_checkpoint_and_stops_after_budget(self):
        run = await self.submit()
        with patch.object(
            self.provider, "generate", side_effect=InvalidReviewResponseError()
        ):
            for attempt in range(1, 4):
                await self.execute(run)
                self.assertEqual(run.status, "queued")
                self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
                self.assertEqual(run.attempt_count, attempt)
                self.assertIsNone(run.lease_expires_at)
            await self.execute(run)
            self.assertEqual(run.status, "failed")
            self.assertEqual(run.attempt_count, 4)
            self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
        self.assertFalse(await self.worker.run_once())
        self.assertNotIn("waiting_for_approval", self.progress_events)

    @patch.object(gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False)
    async def test_clarification_review_retry_keeps_the_completed_first_pass(self):
        run = await self.submit()
        generate = self.provider.generate
        attempts = []

        async def interrupt_first_review(request):
            if request.response_schema is ClarificationBatchOutput:
                attempts.append(request.prompt_version)
                if len(attempts) == 2:
                    raise ProviderUnavailableError("provider_rate_limit")
            return await generate(request)

        with patch.object(
            self.provider, "generate", side_effect=interrupt_first_review
        ):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await self.session.commit()
            await self.execute(run)
        self.assertEqual(
            attempts, [attempts[0], attempts[0] + "-review", attempts[0] + "-review"]
        )
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)

    async def test_provider_outage_releases_worker_until_backoff_expires(self):
        run = await self.submit()
        starts = []

        async def collect(run_id, name, data):
            self.progress_events.append(name)
            if name == "workflow_observation" and data.get("status") == "running":
                starts.append(data)

        self.worker._record_event = collect
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_rate_limit"),
        ):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            self.assertGreater(run.lease_expires_at, datetime.now(UTC))
            self.assertFalse(await self.worker.run_once())
            await self.session.refresh(run)
            # The test uses one rollback-only connection. Persist the start
            # observation the real worker would save on a second connection.
            await AgentRunStore.append(
                self.session, run, "workflow_observation", starts.pop()
            )
            run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await self.session.commit()
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        self.assertEqual(run.attempt_count, 2)
        self.assertGreater(run.lease_expires_at, datetime.now(UTC))
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 3)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)
        from core.v1.services.telemetry.metrics import project_token_usage

        usage = await project_token_usage(self.system.id, self.principal, self.session)
        self.assertGreater(usage["totals"]["requests"], 0)
        self.assertEqual(
            sum(item["requests"] for item in usage["by_activity"]),
            usage["totals"]["requests"],
        )
        self.assertIn("repair", {item["activity"] for item in usage["by_activity"]})

    async def test_reclaimed_context_approval_resumes_interrupted_requirements(self):
        context = await self.submit()
        await self.execute(context)
        self.assertEqual(context.status, "waiting_human")
        package_id = await self.session.scalar(
            select(Artifact.id).where(
                Artifact.system_id == self.system.id, Artifact.kind == "context_package"
            )
        )
        self.assertIsNotNone(package_id)
        submitted = await AgentRunService.submit(
            self.session,
            self.principal,
            self.system.id,
            DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=self.conversation.id,
                package_artifact_id=package_id,
                decision=ContextDecision.APPROVE,
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        entered = asyncio.Event()

        async def interrupted_generation(request):
            entered.set()
            await asyncio.Future()

        with patch.object(
            self.provider, "generate", side_effect=interrupted_generation
        ):
            claim = asyncio.create_task(self.worker.run_once())
            try:
                await asyncio.wait_for(entered.wait(), timeout=5)
            finally:
                claim.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await claim

        await self.session.refresh(run)
        self.assertEqual(run.status, "running")
        run.lease_expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await self.session.commit()
        self.provider.results = [requirements_result(package_id)]
        await self.execute(run)
        self.assertEqual((run.status, run.attempt_count), ("waiting_human", 2))
        self.assertEqual(self.progress_events.count("context_approval_recorded"), 1)
        self.assertIn("requirements_completed", self.progress_events)

    async def test_different_reviewer_does_not_disable_generation_recovery(self):
        suffix = uuid4().hex
        person = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id="stage-recovery-reviewer",
                object_id=suffix,
                email=f"{suffix}@example.com",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        started = await self._stream({"action": "start_context"})
        self.assertEqual(started.status_code, 200, started.text)
        batch_id = self._event_data(started, "clarification_completed")[
            "question_batch_id"
        ]
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        self.assertIsNotNone(question)
        responded = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": batch_id,
                "answers": [
                    {"question_id": str(question.id), "custom_answer": "Lead tracking."}
                ],
            }
        )
        package_id = UUID(
            self._event_data(responded, "context_package_completed")[
                "context_package_artifact_id"
            ]
        )
        reviewer = self.principal.model_copy(
            update={
                "user_id": person.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )
        await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(
                review_gate_approvers={ReviewGate.CONTEXT: person.user_id}
            ),
            uuid4(),
        )
        submitted = await AgentRunService.submit(
            self.session,
            reviewer,
            self.system.id,
            DecideContextPackageAction(
                action="decide_context_package",
                conversation_id=self.conversation.id,
                package_artifact_id=package_id,
                decision=ContextDecision.APPROVE,
            ),
            uuid4(),
        )
        run = await self.session.get(AgentRun, submitted.id)
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_timeout"),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued", run.error_code)
        self.provider.results = [requirements_result(package_id)]
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human", run.error_code)
        self.assertEqual(self.progress_events.count("context_approval_recorded"), 1)

    async def test_malformed_first_reply_retries_the_original_generation_node(self):
        await self._assert_response_recovery('{"sections": "invalid"}', "STOP")

    async def test_truncated_first_reply_retries_the_original_generation_node(self):
        await self._assert_response_recovery('{"sections": [', "MAX_TOKENS")

    async def _assert_response_recovery(self, text: str, finish_reason: str):
        run = await self.submit()
        response = SimpleNamespace(
            text=text,
            parsed=None,
            candidates=[SimpleNamespace(finish_reason=finish_reason)],
        )
        with self.assertRaises(StructuredResponseError) as failure:
            GeminiAIProvider._validate_output(response, ContextPackageOutput)
        with patch.object(
            self.provider,
            "generate",
            side_effect=failure.exception,
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        self.assertTrue(run.request_payload["_recovery_checkpoint_id"])
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 2)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)

    async def test_revoked_original_section_authority_prevents_automatic_recovery(self):
        run = await self.submit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_timeout"),
        ):
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        assignment = await self.session.scalar(
            select(AccessAssignment).where(
                AccessAssignment.system_id == self.system.id,
                AccessAssignment.user_id == self.principal.user_id,
                AccessAssignment.role_key == RoleKey.DATA_OWNER,
            )
        )
        assignment.status = AssignmentStatus.REVOKED
        await self.session.commit()
        with patch.object(self.provider, "generate") as generate:
            await self.execute(run)
        self.assertEqual((run.status, run.error_code), ("failed", "section_read_only"))
        generate.assert_not_called()

    async def test_checkpoint_change_before_retry_prevents_generating_again(self):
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
        await self.session.commit()
        with patch.object(self.provider, "generate") as generate:
            await self.execute(run)
        self.assertEqual(run.status, "failed")
        generate.assert_not_called()
