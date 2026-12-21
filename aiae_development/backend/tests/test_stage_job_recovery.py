"""Verify durable recovery through a real lifecycle graph with a scripted provider."""

from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import event, select
from sqlalchemy.orm import with_loader_criteria

from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.jobs.service import AgentRunService
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.quality_review import InvalidReviewResponseError
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
    ContextPackageOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.lifecycle import load_lifecycle_summary
from core.v1.services.system import SystemService
from core.v1.services.workspace import AccessService
from model.api.v1.context import (
    ClarificationAnswerItem,
    DecideContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.system import SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import AccessAssignment, AgentRun, AgentRunEvent, Message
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
    MessageKind,
    QuestionAnswerMode,
    ReviewGate,
    RoleKey,
)
from utils.v1.errors import ProviderUnavailableError


def isolated_stage_worker(fixture):
    """Use the real queue on the rollback fixture's one project and connection."""
    # Use the real queue and lease queries, limited to this fixture project.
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
                ClarificationBatchOutput(questions=[window, optional]),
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
        await answer(
            batch,
            [
                ClarificationAnswerItem(
                    question_id=questions[window.question], custom_answer="45 days"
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
        self.assertIn("observable acceptance outcome", clarification[0])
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

    async def test_provider_outage_retries_again_immediately(self):
        run = await self.submit()
        with patch.object(
            self.provider,
            "generate",
            side_effect=ProviderUnavailableError("provider_rate_limit"),
        ):
            await self.execute(run)
            self.assertEqual(run.status, "queued")
            await self.execute(run)
        self.assertEqual(run.status, "queued")
        self.assertEqual(run.attempt_count, 2)
        self.assertIsNone(run.lease_expires_at)
        await self.execute(run)
        self.assertEqual(run.status, "waiting_human")
        self.assertEqual(run.attempt_count, 3)
        self.assertEqual(self.progress_events.count("waiting_for_approval"), 1)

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
