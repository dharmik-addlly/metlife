import hashlib
import unittest
from collections.abc import Awaitable, Callable
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from config.v1.database import get_db
from core.v1.ai.contracts import AIProvider, AIRequest, AIResult
from core.v1.ai.dependencies import get_ai_provider
from core.v1.ai.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
)
from core.v1.api.context.clarification_api import router as clarification_router
from core.v1.services.auth import get_current_principal
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationAnswerItem,
    ClarificationAnswersRequest,
    ClarificationGenerateRequest,
)
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    SourceCategory,
    System,
    SystemVersion,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.constant import (
    EVENT_CLARIFICATION_ANSWERS_SUBMITTED,
    EVENT_CLARIFICATION_BATCH_CREATED,
)
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    SystemVersionStatus,
)
from utils.v1.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    ProviderUnavailableError,
)


class MemoryStorage:
    def __init__(self, values: dict[str, bytes], session) -> None:
        self.values = values
        self.session = session

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("source bytes were read inside a database transaction")

        async def chunks():
            yield self.values[object_key]

        return chunks()


class InspectingProvider:
    def __init__(
        self,
        session,
        result: AIResult | None = None,
        *,
        error: Exception | None = None,
        during_generate: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.session = session
        self.result = result
        self.error = error
        self.during_generate = during_generate
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        if self.session.in_transaction():
            raise AssertionError("provider was called inside a database transaction")
        self.requests.append(request)
        if self.during_generate is not None:
            await self.during_generate()
        if self.error is not None:
            raise self.error
        if self.result is None:
            raise AssertionError("provider result was not configured")
        return self.result

    async def aclose(self) -> None:
        return None


class ClarificationServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal: CurrentPrincipal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"clarification-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, created.id)
        assert self.system is not None
        self.system.current_stage = LifecycleStage.CONTEXT
        self.conversation = Conversation(
            system_id=self.system.id,
            system_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(self.conversation)
        await self.session.flush()
        self.initial_message = Message(
            conversation_id=self.conversation.id,
            sender_id=self.principal.user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=1,
            body="Build an India lead-nurturing journey.",
            message_kind=MessageKind.COMMENT,
        )
        self.session.add(self.initial_message)
        await self.session.commit()
        self.system_id = self.system.id
        self.version_id = self.conversation.system_version_id
        self.conversation_id = self.conversation.id
        self.storage_values: dict[str, bytes] = {}
        self.storage = MemoryStorage(self.storage_values, self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_generate_persists_one_ordered_question_batch(self) -> None:
        provider = InspectingProvider(
            self.session,
            self._result(
                self._question(
                    "sources",
                    "Where do leads come from?",
                    QuestionAnswerMode.MULTIPLE_CHOICE,
                    suggestions=[
                        "Web form",
                        "CRM",
                        "Campaign file",
                        "Branch",
                        "Call centre",
                        "Partner",
                        "Other",
                    ],
                ),
                self._question(
                    "channels",
                    "Which channels may contact a lead?",
                    QuestionAnswerMode.SINGLE_CHOICE,
                    required=False,
                ),
            ),
        )
        correlation_id = uuid4()

        response = await self._generate(provider, correlation_id=correlation_id)

        messages = list(
            (
                await self.session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == self.conversation_id,
                        Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                    )
                    .order_by(Message.sequence_no)
                )
            ).all()
        )
        execution = await self._latest_execution()
        audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.event_type == EVENT_CLARIFICATION_BATCH_CREATED,
                AuditEvent.subject_id == response.question_batch_id,
            )
        )
        self.assertEqual(len(response.questions), 2)
        self.assertEqual([item.sequence_no for item in messages], [2, 3])
        self.assertEqual(
            {item.question_batch_id for item in messages},
            {response.question_batch_id},
        )
        self.assertEqual(response.questions[0].suggested_answers[-1], "Other")
        self.assertEqual(messages[0].suggested_answers_text.count("\n"), 6)
        self.assertEqual(messages[1].question_answer_mode, "single_choice")
        self.assertEqual(messages[0].generated_by_execution_id, execution.id)
        self.assertEqual(execution.status, "succeeded")
        self.assertEqual(execution.checkpoint_id, str(response.question_batch_id))
        self.assertEqual(execution.provider_key, "fake-provider")
        self.assertEqual(execution.model_name, "gemini-test")
        self.assertEqual(execution.input_token_count, 21)
        self.assertEqual(execution.output_token_count, 13)
        self.assertNotIn("Where do leads", execution.result_summary or "")
        self.assertNotIn("Build an India", execution.result_summary or "")
        self.assertIsNotNone(audit)
        assert audit is not None
        self.assertEqual(audit.correlation_id, correlation_id)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(provider.requests[0].response_schema, ClarificationBatchOutput)
        self.assertEqual(provider.requests[0].messages[0].role, "user")

    async def test_generate_empty_batch_allows_understanding(self) -> None:
        response = await self._generate(
            InspectingProvider(self.session, self._result()),
        )

        execution = await self._latest_execution()
        question_count = await self.session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == self.conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        self.assertEqual(response.questions, [])
        self.assertEqual(question_count, 0)
        self.assertEqual(execution.status, "succeeded")
        self.assertEqual(execution.checkpoint_id, str(response.question_batch_id))
        self.assertEqual(
            execution.result_summary,
            "Clarification batch created: 0 questions; 0 sources used; "
            "0 sources skipped.",
        )

    async def test_generate_omits_topics_that_already_have_answers(self) -> None:
        old_batch = uuid4()
        question = await self._add_question(
            batch_id=old_batch,
            topic="channels",
            sequence_no=2,
            mode=QuestionAnswerMode.SINGLE_CHOICE,
        )
        self.session.add(
            Message(
                conversation_id=self.conversation_id,
                sender_id=self.principal.user_id,
                reply_to_message_id=question.id,
                sender_type=MessageSenderType.USER,
                sequence_no=3,
                body="Email",
                message_kind=MessageKind.CLARIFICATION_ANSWER,
                question_batch_id=old_batch,
            )
        )
        await self.session.commit()
        provider = InspectingProvider(
            self.session,
            self._result(
                self._question(
                    "channels",
                    "Which channel?",
                    QuestionAnswerMode.SINGLE_CHOICE,
                ),
                self._question(
                    "sources",
                    "Which source?",
                    QuestionAnswerMode.FREE_TEXT,
                ),
            ),
        )

        response = await self._generate(provider)

        self.assertEqual([item.topic for item in response.questions], ["sources"])

    async def test_provider_failure_records_failed_execution_and_safe_503(self) -> None:
        provider = InspectingProvider(
            self.session,
            error=ProviderUnavailableError("provider_timeout"),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await self._generate(provider)

        execution = await self._latest_execution()
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_timeout")
        self.assertEqual(execution.result_summary, "Clarification generation failed.")
        self.assertNotIn("Build an India", execution.result_summary)

    async def test_unexpected_provider_failure_is_safely_mapped(self) -> None:
        provider = InspectingProvider(
            self.session,
            error=RuntimeError("SDK detail must not escape"),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await self._generate(provider)

        execution = await self._latest_execution()
        self.assertEqual(raised.exception.error_code, "provider_unavailable")
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_unavailable")
        self.assertNotIn("SDK detail", execution.result_summary or "")

    async def test_generation_rejects_stale_inputs(self) -> None:
        async def append_message() -> None:
            self.session.add(
                Message(
                    conversation_id=self.conversation_id,
                    sender_id=self.principal.user_id,
                    sender_type=MessageSenderType.USER,
                    sequence_no=2,
                    body="Use WhatsApp only after consent.",
                    message_kind=MessageKind.COMMENT,
                )
            )
            await self.session.commit()

        provider = InspectingProvider(
            self.session,
            self._result(
                self._question(
                    "channels",
                    "Which channels?",
                    QuestionAnswerMode.MULTIPLE_CHOICE,
                )
            ),
            during_generate=append_message,
        )

        with self.assertRaisesRegex(ConflictError, "inputs changed"):
            await self._generate(provider)

        await self._assert_stale_generation_failed()

    async def test_generation_rejects_new_artifact_object(self) -> None:
        artifact, first_object = await self._add_source(b"Initial requirements")

        async def add_new_object() -> None:
            replacement = b"Changed requirements"
            object_id = uuid4()
            object_key = f"memory/{object_id}/requirements.txt"
            self.storage_values[object_key] = replacement
            self.session.add(
                ArtifactObject(
                    id=object_id,
                    artifact_id=artifact.id,
                    container_name="memory",
                    object_key=object_key,
                    blob_version_id=str(object_id),
                    checksum_sha256=hashlib.sha256(replacement).hexdigest(),
                    content_type="text/plain",
                    size_bytes=len(replacement),
                    storage_status=ArtifactStorageStatus.AVAILABLE,
                    created_at=first_object.created_at + timedelta(seconds=1),
                )
            )
            await self.session.commit()

        provider = InspectingProvider(
            self.session,
            self._result(
                self._question(
                    "scope",
                    "What is in scope?",
                    QuestionAnswerMode.FREE_TEXT,
                )
            ),
            during_generate=add_new_object,
        )

        with self.assertRaisesRegex(ConflictError, "inputs changed"):
            await self._generate(provider)

        await self._assert_stale_generation_failed()

    async def test_generation_rechecks_source_state_after_conversation_lock(
        self,
    ) -> None:
        await self._add_source(b"Stable requirements")
        self.reset_statement_count()

        await self._generate(InspectingProvider(self.session, self._result()))

        lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FOR UPDATE OF CONVERSATIONS" in statement
        )
        source_indexes = [
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM ARTIFACTS JOIN SOURCE_CATEGORIES" in statement
        ]
        self.assertTrue(any(index > lock_index for index in source_indexes))

    async def test_answers_save_atomically(self) -> None:
        batch = await self._generate_default_batch()
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    selected_answers=["CRM"],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[1].id,
                    selected_answers=["Email", "SMS"],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[2].id,
                    custom_answer="Track consultation bookings.",
                ),
            ],
        )

        first = await self._save_answers(request)

        self.assertEqual(
            [item.body for item in first.answers],
            [
                "CRM",
                "Email\nSMS",
                "Track consultation bookings.",
            ],
        )
        self.assertEqual(
            [item.reply_to_message_id for item in first.answers],
            [item.id for item in batch.questions],
        )
        self.assertTrue(
            all(
                item.message_kind is MessageKind.CLARIFICATION_ANSWER
                for item in first.answers
            )
        )
        replacement = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    custom_answer="Campaign file",
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[1].id,
                    not_sure=True,
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[2].id,
                    custom_answer="Track qualified consultations.",
                ),
            ],
        )
        second = await self._save_answers(replacement)
        answer_count = await self.session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == self.conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
            )
        )
        audit_count = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.event_type == EVENT_CLARIFICATION_ANSWERS_SUBMITTED,
                AuditEvent.subject_id == batch.question_batch_id,
            )
        )
        self.assertEqual(answer_count, 6)
        self.assertEqual(second.answers[1].body, "Not sure")
        self.assertEqual(audit_count, 2)

    async def test_answers_reject_stale_batch(self) -> None:
        first = await self._generate_default_batch()
        await self._generate(
            InspectingProvider(
                self.session,
                self._result(
                    self._question(
                        "new-topic",
                        "What changed?",
                        QuestionAnswerMode.FREE_TEXT,
                    )
                ),
            )
        )
        request = ClarificationAnswersRequest(
            question_batch_id=first.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=item.id,
                    not_sure=True,
                )
                for item in first.questions
            ],
        )

        with self.assertRaisesRegex(ConflictError, "current question batch"):
            await self._save_answers(request)

    async def test_answers_validate_question_mode(self) -> None:
        batch = await self._generate_default_batch()
        invalid_requests = (
            ClarificationAnswersRequest(
                question_batch_id=batch.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=batch.questions[0].id,
                        selected_answers=["CRM", "Web form"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[1].id,
                        selected_answers=["Email"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[2].id,
                        custom_answer="Measure conversions.",
                    ),
                ],
            ),
            ClarificationAnswersRequest(
                question_batch_id=batch.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=batch.questions[0].id,
                        selected_answers=["Unknown label"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[1].id,
                        selected_answers=["Email"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[2].id,
                        custom_answer="Measure conversions.",
                    ),
                ],
            ),
            ClarificationAnswersRequest(
                question_batch_id=batch.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=batch.questions[0].id,
                        selected_answers=["CRM"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[1].id,
                        selected_answers=["Email"],
                    ),
                    ClarificationAnswerItem(
                        question_id=batch.questions[2].id,
                        selected_answers=["Not free text"],
                    ),
                ],
            ),
        )
        for request in invalid_requests:
            with self.subTest(request=request), self.assertRaises(BadRequestError):
                await self._save_answers(request)

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_reject_duplicates_and_roll_back_entire_batch(self) -> None:
        batch = await self._generate_default_batch()
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    selected_answers=["CRM"],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    selected_answers=["Web form"],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[2].id,
                    custom_answer="Measure appointments.",
                ),
            ],
        )

        with self.assertRaises(BadRequestError):
            await self._save_answers(request)

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_require_every_current_question(self) -> None:
        batch = await self._generate_default_batch()
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    selected_answers=["CRM"],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[1].id,
                    not_sure=True,
                ),
            ],
        )

        with self.assertRaisesRegex(BadRequestError, "every current question"):
            await self._save_answers(request)

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_link_owned_same_version_artifact(self) -> None:
        batch = await self._generate_default_batch()
        artifact, _ = await self._add_source(b"Supporting data dictionary")
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    artifact_ids=[artifact.id],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[1].id,
                    not_sure=True,
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[2].id,
                    custom_answer="Measure appointments.",
                ),
            ],
        )

        response = await self._save_answers(request)

        await self.session.refresh(artifact)
        self.assertEqual(artifact.origin_message_id, response.answers[0].id)
        self.assertEqual(response.answers[0].artifact_ids, [artifact.id])

    async def test_answers_hide_cross_version_artifact(self) -> None:
        batch = await self._generate_default_batch()
        other_version = SystemVersion(
            system_id=self.system_id,
            version_no=2,
            based_on_id=self.version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.flush()
        artifact, _ = await self._add_source(
            b"Other version evidence",
            version_id=other_version.id,
        )
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    artifact_ids=[artifact.id],
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[1].id,
                    not_sure=True,
                ),
                ClarificationAnswerItem(
                    question_id=batch.questions[2].id,
                    custom_answer="Measure appointments.",
                ),
            ],
        )

        with self.assertRaisesRegex(NotFoundError, "artifact not found"):
            await self._save_answers(request)

        self.assertEqual(await self._answer_count(), 0)

    async def test_answer_queries_are_bounded_for_batch_size(self) -> None:
        questions = tuple(
            self._question(
                f"topic-{index}",
                f"Question {index}?",
                QuestionAnswerMode.FREE_TEXT,
            )
            for index in range(20)
        )
        batch = await self._generate(
            InspectingProvider(self.session, self._result(*questions))
        )
        request = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=item.id,
                    custom_answer=f"Answer {index}",
                )
                for index, item in enumerate(batch.questions)
            ],
        )
        self.reset_statement_count()

        await self._save_answers(request)

        self.assertLessEqual(self.executed_statements, 8)

    async def test_routes_use_standard_response_envelopes(self) -> None:
        provider = InspectingProvider(
            self.session,
            self._result(
                self._question(
                    "scope",
                    "What is in scope?",
                    QuestionAnswerMode.FREE_TEXT,
                )
            ),
        )
        app = FastAPI()
        app.include_router(clarification_router, prefix="/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_ai_provider] = lambda: provider
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            generated = await client.post(
                f"/systems/{self.system_id}/conversations/"
                f"{self.conversation_id}/clarifications",
                json={},
            )
            question = generated.json()["data"]["questions"][0]
            answered = await client.put(
                f"/systems/{self.system_id}/conversations/"
                f"{self.conversation_id}/clarifications/answers",
                json={
                    "question_batch_id": generated.json()["data"]["question_batch_id"],
                    "answers": [
                        {
                            "question_id": question["id"],
                            "custom_answer": "India lead nurturing.",
                        }
                    ],
                },
            )

        self.assertEqual(generated.status_code, 201)
        self.assertEqual(
            set(generated.json()),
            {"success", "message", "data", "status_code"},
        )
        self.assertEqual(generated.json()["status_code"], 201)
        self.assertEqual(answered.status_code, 200)
        self.assertEqual(answered.json()["status_code"], 200)
        self.assertEqual(
            answered.json()["data"]["answers"][0]["reply_to_message_id"],
            question["id"],
        )

    async def _generate_default_batch(self):
        return await self._generate(
            InspectingProvider(
                self.session,
                self._result(
                    self._question(
                        "sources",
                        "Which lead source is primary?",
                        QuestionAnswerMode.SINGLE_CHOICE,
                        suggestions=["CRM", "Web form"],
                    ),
                    self._question(
                        "channels",
                        "Which channels are approved?",
                        QuestionAnswerMode.MULTIPLE_CHOICE,
                        suggestions=["Email", "SMS", "WhatsApp"],
                    ),
                    self._question(
                        "measures",
                        "How will success be measured?",
                        QuestionAnswerMode.FREE_TEXT,
                    ),
                ),
            )
        )

    async def _generate(
        self,
        provider: AIProvider,
        *,
        correlation_id: UUID | None = None,
    ):
        return await ClarificationService.generate(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            ClarificationGenerateRequest(),
            provider,
            self.storage,
            correlation_id or uuid4(),
        )

    async def _save_answers(self, request: ClarificationAnswersRequest):
        return await ClarificationService.save_answers(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            request,
            uuid4(),
        )

    async def _latest_execution(self) -> Execution:
        execution = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.thread_id == str(self.conversation_id),
                Execution.run_type == "context_clarification",
            )
            .order_by(Execution.started_at.desc(), Execution.id.desc())
        )
        assert execution is not None
        return execution

    async def _answer_count(self) -> int:
        return int(
            await self.session.scalar(
                select(func.count(Message.id)).where(
                    Message.conversation_id == self.conversation_id,
                    Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                )
            )
            or 0
        )

    async def _assert_stale_generation_failed(self) -> None:
        execution = await self._latest_execution()
        question_count = await self.session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == self.conversation_id,
                Message.generated_by_execution_id == execution.id,
            )
        )
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "stale_input")
        self.assertEqual(question_count, 0)

    async def _add_question(
        self,
        *,
        batch_id: UUID,
        topic: str,
        sequence_no: int,
        mode: QuestionAnswerMode,
    ) -> Message:
        execution = Execution(
            system_id=self.system_id,
            system_version_id=self.version_id,
            run_type="context_clarification",
            agent_key="clarification_agent",
            step_key="context.clarification",
            status="succeeded",
            thread_id=str(self.conversation_id),
            checkpoint_id=str(batch_id),
            input_hash="0" * 64,
            correlation_id=uuid4(),
        )
        self.session.add(execution)
        await self.session.flush()
        question = Message(
            conversation_id=self.conversation_id,
            sender_id=None,
            generated_by_execution_id=execution.id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=sequence_no,
            body=f"Question about {topic}?",
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            question_batch_id=batch_id,
            question_topic=topic,
            question_reason="Required for scope.",
            question_answer_mode=mode,
            question_source_references_text="",
            suggested_answers_text="Email\nSMS",
            is_required=True,
        )
        self.session.add(question)
        await self.session.flush()
        return question

    async def _add_source(
        self,
        content: bytes,
        *,
        version_id: UUID | None = None,
    ) -> tuple[Artifact, ArtifactObject]:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert category is not None
        artifact = Artifact(
            system_id=self.system_id,
            introduced_in_version_id=version_id or self.version_id,
            source_category_id=category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename="requirements.txt",
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add(artifact)
        await self.session.flush()
        object_id = uuid4()
        object_key = f"memory/{object_id}/requirements.txt"
        self.storage_values[object_key] = content
        artifact_object = ArtifactObject(
            id=object_id,
            artifact_id=artifact.id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=str(object_id),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            content_type="text/plain",
            size_bytes=len(content),
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        self.session.add(artifact_object)
        await self.session.commit()
        return artifact, artifact_object

    @staticmethod
    def _question(
        topic: str,
        question: str,
        mode: QuestionAnswerMode,
        *,
        suggestions: list[str] | None = None,
        required: bool = True,
    ) -> ClarificationQuestionOutput:
        return ClarificationQuestionOutput(
            topic=topic,
            question=question,
            reason="Needed to define the first version.",
            required=required,
            source_references=["requirements.txt"],
            answer_mode=mode,
            suggested_answers=suggestions or [],
        )

    @staticmethod
    def _result(*questions: ClarificationQuestionOutput) -> AIResult:
        return AIResult(
            output=ClarificationBatchOutput(questions=list(questions)),
            provider="fake-provider",
            model="gemini-test",
            input_token_count=21,
            output_token_count=13,
            latency_ms=7,
            response_hash="a" * 64,
        )


if __name__ == "__main__":
    unittest.main()
