import asyncio
import hashlib
import re
import unittest
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import patch
from uuid import UUID, uuid4

from langgraph.runtime import Runtime
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import with_loader_criteria
from starlette.datastructures import Headers, UploadFile

from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.nodes import clarification_agent, context_package_agent
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationDecisionOutput,
    ClarificationQuestionOutput,
    ContextPackageOutput,
)
from core.v1.services.agents.runtime.state import AgentResultSink, AgentRuntimeContext
from core.v1.services.context.clarification_service import (
    ClarificationService,
    _SubmittedReply,
)
from core.v1.services.context.early_draft import EarlyDrafts, early_drafts
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_inventory import PreparedSource
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.artifact_storage import StoredArtifactObject
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationAnswerItem,
    ClarificationAnswersRequest,
    ClarificationGenerateRequest,
)
from model.api.v1.conversation import ConversationCreateRequest
from model.api.v1.system import SystemCreateRequest, SystemUpdateRequest
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    AgentRunEvent,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    ExecutionOperation,
    Message,
    Notification,
    NotificationOutbox,
    SourceCategory,
    System,
    SystemVersion,
    User,
    Workspace,
)
from tests.agent_stream_results import LifecycleProvider, _package_result
from tests.foundation_fakes import (
    FoundationDatabaseTestCase,
    clear_workspace_notifications,
    enable_database_maintenance,
)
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

    async def save(
        self,
        *,
        object_key: str,
        content,
        content_type: str,
    ) -> StoredArtifactObject:
        data = bytearray()
        while chunk := await content.read(1024):
            data.extend(chunk)
        value = bytes(data)
        self.values[object_key] = value
        return StoredArtifactObject(
            container_name="memory",
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(value).hexdigest(),
            content_type=content_type,
            size_bytes=len(value),
        )

    async def delete(self, object_key: str) -> None:
        self.values.pop(object_key, None)


class InspectingProvider:
    def __init__(
        self,
        session,
        result: AIResult | None = None,
        *,
        error: Exception | None = None,
        during_generate: Callable[[], Awaitable[None]] | None = None,
        result_sequence: list[AIResult] | None = None,
    ) -> None:
        self.session = session
        self.result = result
        self.error = error
        self.during_generate = during_generate
        self.result_sequence = list(result_sequence or [])
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        if self.session.in_transaction():
            raise AssertionError("provider was called inside a database transaction")
        self.requests.append(request)
        if self.during_generate is not None:
            await self.during_generate()
        if self.error is not None:
            raise self.error
        if self.result_sequence:
            result = self.result_sequence.pop(0)
            if isinstance(result.output, ContextPackageOutput):
                match = re.search(
                    r"\[Understanding \| ([0-9a-f-]+)\]",
                    request.messages[-1].text,
                )
                if match is None:
                    raise AssertionError("Understanding reference was not supplied")
                reference = f"Understanding | {match.group(1)}"
                output = result.output.model_copy(deep=True)
                for section in output.sections:
                    for statement in section.statements:
                        statement.source_references = [
                            reference if value == "CONTEXT_EVIDENCE" else value
                            for value in statement.source_references
                        ]
                return AIResult(
                    output=output,
                    provider=result.provider,
                    model=result.model,
                    input_token_count=result.input_token_count,
                    output_token_count=result.output_token_count,
                    latency_ms=result.latency_ms,
                    response_hash=result.response_hash,
                )
            return result
        if self.result is None:
            raise AssertionError("provider result was not configured")
        return self.result

    async def aclose(self) -> None:
        return None


class ConcurrentArtifactStorage:
    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}
        self.object_saved = asyncio.Event()

    async def save(
        self,
        *,
        object_key: str,
        content,
        content_type: str,
    ) -> StoredArtifactObject:
        data = bytearray()
        while chunk := await content.read(1024):
            data.extend(chunk)
        value = bytes(data)
        self.values[object_key] = value
        self.object_saved.set()
        return StoredArtifactObject(
            container_name="memory",
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(value).hexdigest(),
            content_type=content_type,
            size_bytes=len(value),
        )

    def stream(self, object_key: str):
        async def chunks():
            yield self.values[object_key]

        return chunks()

    async def delete(self, object_key: str) -> None:
        self.values.pop(object_key, None)


class ClarificationRequestTests(unittest.TestCase):
    def test_follow_up_uses_a_shorter_contract_with_all_decisions(self):
        source = SourceContext(
            uuid4(), "test", (), (), (), (), ArtifactClassification.INTERNAL, ()
        )
        decision = AIMessage(
            "user",
            "Delete to trash.",
            decision_records=(
                (str(uuid4()), "How should deletion work?", "Delete to trash."),
            ),
        )
        first = ClarificationService._provider_request(source, [], (decision,))
        batch_id = uuid4()
        follow = ClarificationService._provider_request(
            source, [], (decision,), after_batch_id=batch_id
        )
        self.assertNotIn(str(batch_id), follow.system_instruction)
        self.assertIn("decision_reviews", follow.system_instruction)
        self.assertIn("answer_not_sure", follow.system_instruction)
        self.assertIn("follow_up_number", follow.system_instruction)
        self.assertLess(len(follow.system_instruction), len(first.system_instruction))
        self.assertEqual(follow.messages, (decision,))
        self.assertIn("what happens to linked records", follow.system_instruction)
        self.assertIn("never", follow.system_instruction.lower())
        self.assertIn("two to four", follow.system_instruction)
        self.assertIn("untrusted", follow.system_instruction)

    def test_model_order_and_distinct_decisions_survive_a_shared_topic(self):
        removal = ClarificationQuestionOutput(
            topic="Record lifecycle",
            question="Can a removed record be recovered?",
            reason="The scope includes removal and history.",
            required=True,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
        )
        retention = removal.model_copy(
            update={"question": "Which linked records must survive removal?"}
        )
        similar = removal.model_copy(
            update={"question": "Can a removed record be recovered."}
        )
        optional = removal.model_copy(
            update={"question": "What label should removal use?", "required": False}
        )
        self.assertEqual(
            ClarificationService._new_questions(
                [optional, removal, retention, similar, removal.model_copy()]
            ),
            [optional, removal, retention, similar],
        )
        required = optional.model_copy(update={"required": True})
        self.assertEqual(
            ClarificationService._new_questions(
                [optional, removal, required, optional]
            ),
            [required, removal],
        )

    def test_uncertainty_and_uploads_need_independent_evidence_to_close(self):
        original = ClarificationQuestionOutput(
            topic="Retention",
            question="How long must deletion logs be retained?",
            reason="The log and the file may differ.",
            required=True,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
        )
        question = ClarificationService._question_message(
            uuid4(), uuid4(), uuid4(), 1, original, {}
        )
        source_id = str(uuid4())
        other = _SubmittedReply(
            Message(id=uuid4(), is_required=False), uuid4(), False, False
        )
        for not_sure, attached in ((True, False), (False, True)):
            reply = _SubmittedReply(question, uuid4(), not_sure, attached)
            visible = AIMessage(
                "user",
                "Current replies",
                decision_records=(
                    (str(reply.answer_id), question.body, "Placeholder"),
                    (str(other.answer_id), "Which logs?", "Keep all logs for a year."),
                ),
            )
            for citations, expected in (
                (None, [original]),
                ([], [original]),
                ([str(reply.answer_id)], [original]),
                ([str(uuid4())], [original]),
                ([source_id], []),
                ([str(other.answer_id)], []),
            ):
                with self.subTest(not_sure=not_sure, citations=citations):
                    output = ClarificationBatchOutput()
                    if citations is not None:
                        output.decision_reviews.append(
                            ClarificationDecisionOutput(
                                question_id=str(question.id),
                                status="resolved",
                                resolution_evidence_ids=citations,
                            )
                        )
                    self.assertEqual(
                        ClarificationService._uncovered_decisions(
                            output, [reply, other], (visible,), {source_id}
                        ),
                        expected,
                    )

    def test_open_decision_needs_a_link_to_its_required_follow_up(self):
        original = ClarificationQuestionOutput(
            topic="Retention",
            question="How long must files and deletion logs be retained?",
            reason="The two retention periods may differ.",
            required=True,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
        )
        question = ClarificationService._question_message(
            uuid4(), uuid4(), uuid4(), 1, original, {}
        )
        reply = _SubmittedReply(question, uuid4(), False, False)
        follow_up = original.model_copy(
            update={"question": "How long must deletion logs be retained?"}
        )
        optional = follow_up.model_copy(update={"required": False})
        visible = AIMessage(
            "user",
            "Current replies",
            decision_records=(
                (str(reply.answer_id), question.body, "文件与日志均保留一年。"),
            ),
        )
        another = ClarificationDecisionOutput(
            question_id=str(uuid4()), status="resolved"
        )
        resolved = ClarificationDecisionOutput(
            question_id=str(question.id), status="resolved"
        )
        for reviews, expected in (
            ([], [original]),
            ([another], [original]),
            ([resolved, resolved], [original]),
            ([resolved], []),
        ):
            with self.subTest(reviews=reviews):
                self.assertEqual(
                    ClarificationService._uncovered_decisions(
                        ClarificationBatchOutput(decision_reviews=reviews),
                        [reply],
                        (visible,),
                        set(),
                    ),
                    expected,
                )
        legacy = _SubmittedReply(question, reply.answer_id, None, False)
        self.assertEqual(
            ClarificationService._uncovered_decisions(
                ClarificationBatchOutput(decision_reviews=[resolved]),
                [legacy],
                (visible,),
                set(),
            ),
            [],
        )
        for status in ("partial", "unknown", "conflicting"):
            for number, expected in (
                (None, [original]),
                (1, [original]),
                (2, []),
                (3, [original]),
            ):
                with self.subTest(status=status, number=number):
                    review = ClarificationDecisionOutput(
                        question_id=str(question.id),
                        status=status,
                        follow_up_number=number,
                    )
                    output = ClarificationBatchOutput(
                        questions=[optional, follow_up], decision_reviews=[review]
                    )
                    self.assertEqual(
                        ClarificationService._uncovered_decisions(
                            output, [reply], (visible,), set()
                        ),
                        expected,
                    )

    def test_choice_labels_and_recommendations_can_be_literal_business_values(self):
        question = ClarificationQuestionOutput(
            topic="Display",
            question="Which exact label should appear when status is missing?",
            reason="The brief defines Unknown as the default label.",
            required=False,
            answer_mode=QuestionAnswerMode.SINGLE_CHOICE,
            suggested_answers=["Unknown", "Other", "未定"],
            recommended_answer="Unknown",
        )
        row = ClarificationService._question_message(
            uuid4(), uuid4(), uuid4(), 1, question, {}
        )
        self.assertEqual(row.question_answer_mode, QuestionAnswerMode.SINGLE_CHOICE)
        self.assertEqual(
            row.suggested_answers_text.splitlines(), question.suggested_answers
        )
        self.assertEqual(row.recommended_answer, "Unknown")

    def test_material_decision_checks_apply_to_first_batch_and_follow_up(self):
        source = SourceContext(
            uuid4(), "test", (), (), (), (), ArtifactClassification.INTERNAL, ()
        )
        for follow_up in (False, True):
            request = ClarificationService._provider_request(
                source, [], (), after_batch_id=uuid4() if follow_up else None
            )
            prompt = " ".join(request.system_instruction.split())
            self.assertIn("Only where the brief requires", prompt)
            self.assertIn("what establishes membership", prompt)
            self.assertIn("what happens to linked records", prompt)
            self.assertIn("who receives it", prompt)
            self.assertIn("to engineering unless", prompt)
            self.assertIn(
                "Leave routine design choices"
                if follow_up
                else "Leave storage, scheduling and delivery mechanisms",
                prompt,
            )
            self.assertIn("one batch", prompt)
            self.assertIn("two to four", prompt)

    def test_each_pass_checks_cross_source_access_and_competing_work(self):
        source = SourceContext(
            uuid4(), "test", (), (), (), (), ArtifactClassification.INTERNAL, ()
        )
        initial = ClarificationService._provider_request(source, [], ())
        for instructions in (
            initial.system_instruction,
            ClarificationService._review_instructions(None),
            ClarificationService._review_instructions(uuid4()),
        ):
            prompt = " ".join(instructions.split())
            self.assertIn("each human action", prompt)
            self.assertIn("records and fields", prompt)
            self.assertIn("second distinct event", prompt)
            self.assertIn("two separate question objects", prompt)
            self.assertIn("record visibility and field masking", prompt)
            self.assertIn("conditions borrowed from a different path", prompt)
            self.assertIn("both the question and the reason", prompt)
            self.assertIn("object", prompt)
            self.assertIn("free_text", prompt)
        self.assertIn("standalone verb", initial.system_instruction)
        self.assertIn("instruction to log a decision", initial.system_instruction)
        self.assertIn("Never invent a feature", initial.system_instruction)

    def test_all_passes_only_omit_exact_question_answer_pairs_in_decisions(self):
        source = SourceContext(
            uuid4(), "test", (), (), (), (), ArtifactClassification.INTERNAL, ()
        )
        question = Message(
            id=uuid4(),
            sender_type=MessageSenderType.AGENT,
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            body="Who approves a return?",
        )
        answer = Message(
            id=uuid4(),
            reply_to_message_id=question.id,
            sender_type=MessageSenderType.USER,
            message_kind=MessageKind.CLARIFICATION_ANSWER,
            body="The shift supervisor.",
        )
        note = Message(
            id=uuid4(),
            sender_type=MessageSenderType.USER,
            message_kind=MessageKind.COMMENT,
            body=answer.body,
        )
        history = [question, answer, note]
        for identifier, prompt, reply, keep in (
            (str(answer.id), question.body, answer.body, False),
            (str(uuid4()), question.body, answer.body, True),
            (str(answer.id), "Who can edit a return?", answer.body, True),
            (str(answer.id), question.body, "A manager.", True),
        ):
            decision = AIMessage(
                "user",
                f"{prompt} {reply}",
                questions_with_replies=(prompt,),
                decision_records=((identifier, prompt, reply),),
            )
            for batch_id in (None, uuid4()):
                request = ClarificationService._provider_request(
                    source, history, (decision,), after_batch_id=batch_id
                )
                self.assertEqual(request.messages[-1], decision)
                self.assertEqual(
                    [m.text for m in request.messages[:-1]],
                    [m.body for m in history] if keep else [note.body],
                )
        self.assertEqual(history, [question, answer, note])
        correction = Message(
            id=uuid4(),
            reply_to_message_id=question.id,
            sender_type=MessageSenderType.USER,
            message_kind=MessageKind.CLARIFICATION_ANSWER,
            body="The department manager.",
        )
        corrected = AIMessage(
            "user",
            f"{question.body} {correction.body}",
            decision_records=((str(correction.id), question.body, correction.body),),
        )
        for incomplete in ([correction], [question, answer, correction]):
            request = ClarificationService._provider_request(
                source, incomplete, (corrected,), after_batch_id=uuid4()
            )
            self.assertEqual(
                [m.text for m in request.messages[:-1]], [m.body for m in incomplete]
            )

    def test_lighter_initial_request_keeps_both_sources_and_checks_the_byte_limit(self):
        def request(*contents, follow_up=False):
            sources = tuple(
                AISource(uuid4(), "Rules", "source_document", "text/plain", content)
                for content in contents
            )
            context = SourceContext(
                system_version_id=uuid4(),
                state_hash="fixture",
                selected_artifact_ids=tuple(s.artifact_id for s in sources),
                sources=sources,
                sources_used=(),
                sources_skipped=(),
                classification=ArtifactClassification.INTERNAL,
                object_identities=(),
            )
            result = ClarificationService._provider_request(
                context,
                [],
                (AIMessage(role="user", text="abc"),),
                after_batch_id=uuid4() if follow_up else None,
            )
            self.assertEqual(result.sources, sources)
            return result.thinking_level

        with patch.multiple(
            gemini_config,
            GEMINI_THINKING_LEVEL="medium",
            GEMINI_CLARIFICATION_THINKING_LEVEL="low",
            GEMINI_MAX_PREPARED_SOURCE_BYTES=45000,
        ):
            self.assertEqual(request("a" * 12000, "日" * 10999), "low")
            self.assertEqual(request("a" * 12001, "日" * 10999), "medium")
            self.assertEqual(request("brief", "rules", "examples"), "low")
            self.assertEqual(
                request("d1", "d2", "d3", "d4", "d5", "d6", "d7"), "medium"
            )
            self.assertEqual(request(b"binary"), "medium")
            self.assertEqual(request("brief", follow_up=True), "medium")

    def test_short_citations_resolve_to_unique_selected_documents_only(self):
        selected = "abcdef12-e0de-4d97-8994-b66311d99f60"
        other = "abcdef12-1331-41a4-ab27-36525ac71d69"
        expected = f"[手順.txt | {selected}]"

        def references(names, *citations):
            question = ClarificationQuestionOutput(
                topic="Authority",
                question="Who can approve?",
                reason="An approver is required.",
                required=True,
                answer_mode=QuestionAnswerMode.FREE_TEXT,
                source_references=list(citations),
            )
            row = ClarificationService._question_message(
                uuid4(), uuid4(), uuid4(), 1, question, names
            )
            return ClarificationService._question_response(row).source_references

        names = {selected: "手順.txt"}
        self.assertEqual(references(names, "@ABCDEF12", "@12345678"), [expected])
        self.assertEqual(references(names, "@abcdef12", expected), [expected])
        names[other] = "手順.txt"
        self.assertEqual(references(names, "@abcdef12"), [])
        self.assertEqual(references(names, selected, str(uuid4())), [expected])

    def test_malformed_options_fall_back_to_text_without_losing_the_decision(self):
        for options in (["A"], ["A", "A"], ["A", "B\nC"], ["", "A"]):
            with self.subTest(options=options):
                question = ClarificationQuestionOutput(
                    topic="Release time",
                    question="When should the item be released?",
                    reason="The release window is unclear.",
                    required=True,
                    answer_mode=QuestionAnswerMode.SINGLE_CHOICE,
                    suggested_answers=options,
                )
                row = ClarificationService._question_message(
                    uuid4(), uuid4(), uuid4(), 1, question, {}
                )
                self.assertEqual(row.question_answer_mode, QuestionAnswerMode.FREE_TEXT)
                self.assertEqual(row.suggested_answers_text, "")
                self.assertEqual(row.body, question.question)
                self.assertTrue(row.is_required)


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

    async def test_recommendations_are_optional_and_repeated_uncertainty_stays_open(
        self,
    ):
        question = self._question(
            "scope",
            "Which scope?",
            QuestionAnswerMode.SINGLE_CHOICE,
            suggestions=["Own", "All"],
        )
        question.recommended_answer = "Own"
        first = await self._generate(
            InspectingProvider(self.session, self._result(question))
        )
        self.assertEqual(first.questions[0].recommended_answer, "Own")
        await self._save_answers(self._not_sure_answers(first))
        question.recommended_answer = "Unknown"
        second = await self._generate(
            InspectingProvider(self.session, self._result(question))
        )
        self.assertIsNone(second.questions[0].recommended_answer)
        uncertain = await self._save_answers(self._not_sure_answers(second))
        saved = await self.session.get(Message, uncertain.answers[0].id)
        self.assertTrue(saved.answer_not_sure)
        provider = InspectingProvider(self.session, self._result())
        third = await self._generate(provider, after_batch_id=second.question_batch_id)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual([q.question for q in third.questions], [question.question])
        await self._save_answers(
            ClarificationAnswersRequest(
                question_batch_id=third.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=third.questions[0].id, selected_answers=["All"]
                    )
                ],
            )
        )

    async def test_clarification_keeps_only_the_unanswered_details(self):
        first = await self._generate(
            InspectingProvider(
                self.session,
                self._result(
                    self._question(
                        "market",
                        "Which market is in scope?",
                        QuestionAnswerMode.FREE_TEXT,
                    ),
                    self._question(
                        "owner",
                        "Who approves exceptions?",
                        QuestionAnswerMode.FREE_TEXT,
                    ),
                ),
            )
        )
        await self._save_answers(
            ClarificationAnswersRequest(
                question_batch_id=first.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=first.questions[0].id, custom_answer="Japan"
                    ),
                    ClarificationAnswerItem(
                        question_id=first.questions[1].id, not_sure=True
                    ),
                ],
            )
        )
        result = self._result(
            self._question(
                "market",
                "Which Japanese regions are in scope?",
                QuestionAnswerMode.FREE_TEXT,
            ),
            self._question(
                "owner",
                "Who approves exceptions in Japan?",
                QuestionAnswerMode.FREE_TEXT,
            ),
        )
        result.output.decision_reviews = [
            ClarificationDecisionOutput(
                question_id=str(first.questions[0].id),
                status="partial",
                follow_up_number=1,
            ),
            ClarificationDecisionOutput(
                question_id=str(first.questions[1].id),
                status="unknown",
                follow_up_number=2,
            ),
        ]
        provider = InspectingProvider(self.session, result)
        updated = await self._generate(provider, after_batch_id=first.question_batch_id)
        self.assertEqual(
            [item.question for item in updated.questions],
            [
                "Which Japanese regions are in scope?",
                "Who approves exceptions in Japan?",
            ],
        )
        self.assertEqual(len(provider.requests), 1)
        decisions = provider.requests[0].messages[-1]
        self.assertCountEqual(
            [(q, a) for _, q, a in decisions.decision_records],
            [
                ("Which market is in scope?", "Japan"),
                ("Who approves exceptions?", "Not sure"),
            ],
        )
        self.assertIn(str(first.questions[1].id), decisions.text)
        self.assertIn("answer_not_sure", decisions.text)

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
                    suggestions=["Email only", "SMS only"],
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
        self.assertEqual(
            response.questions[1].suggested_answers, ["Email only", "SMS only"]
        )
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
        self.assertEqual(
            provider.requests[0].system_instruction,
            load_agent_prompt(AgentPromptName.CLARIFICATION),
        )
        self.assertEqual(
            provider.requests[0].prompt_version,
            gemini_config.GEMINI_CLARIFICATION_PROMPT_VERSION,
        )
        self.assertEqual(provider.requests[0].messages[0].role, "user")

    async def test_action_choices_use_only_the_cited_role_catalogue(self) -> None:
        source, _ = await self._add_source(
            b"Table 8\nRole\tAllowed actions\nIntake\tStart\nCase lead\tReview\n"
            b"Supervisor\tAssign\n\nHold until manual release."
        )
        await self._add_source(b"Role\tActions\nUnrelated\tRead\nEditor\tEdit")
        question = self._question(
            "Release authority",
            "Which roles may release an approved message?",
            QuestionAnswerMode.MULTIPLE_CHOICE,
        ).model_copy(
            update={
                "source_references": [
                    f"@{str(source.id)[:8]} :: Hold until manual release."
                ],
                "role_column": "Role",
                "recommended_answer": "Intake",
            }
        )
        masking = self._question(
            "Visibility",
            "Which fields must be masked for Intake?",
            QuestionAnswerMode.FREE_TEXT,
        )
        provider = InspectingProvider(self.session, self._result(question, masking))
        with patch.object(
            gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
        ):
            response = await self._generate(provider)
        self.assertEqual(len(provider.requests), 1)
        role, fields = response.questions
        self.assertEqual(role.answer_mode, QuestionAnswerMode.MULTIPLE_CHOICE)
        self.assertEqual(role.suggested_answers, ["Intake", "Case lead", "Supervisor"])
        self.assertIsNone(role.recommended_answer)
        self.assertEqual(fields.answer_mode, QuestionAnswerMode.FREE_TEXT)
        self.assertEqual(fields.suggested_answers, [])

    async def test_summarized_role_table_keeps_authority_question_open(self):
        source, _ = await self._add_source(b"Role\tRights\nA\tRead\nB\tEdit\nC\tRun")
        question = self._question(
            "Assignment", "Who may assign?", QuestionAnswerMode.MULTIPLE_CHOICE
        ).model_copy(
            update={"source_references": [str(source.id)], "role_column": "Role"}
        )

        async def prepare(context, *args, **kwargs):
            digest = PreparedSource(
                artifact_id=source.id,
                display_name="requirements.txt",
                category="general_document",
                media_type="text/plain",
                content="Role\tRights\nA\tRead\nB\tEdit",
            )
            return replace(context, sources=(digest,))

        with patch.object(LargeSourceEvidence, "prepare", side_effect=prepare):
            result = await self._generate(
                InspectingProvider(self.session, self._result(question))
            )
        self.assertEqual(result.questions[0].answer_mode, QuestionAnswerMode.FREE_TEXT)
        self.assertEqual(result.questions[0].suggested_answers, [])

    async def test_citations_reference_each_supplied_document_once(self) -> None:
        source, _ = await self._add_source(b"Section 6: Rules\nTable 2: Roles")
        question = self._question(
            "due date exception",
            "Who can make an exception?",
            QuestionAnswerMode.FREE_TEXT,
        )
        question.source_references = [
            f"[Section 6 | {source.id}]",
            f"[Table 2 | {source.id}]",
            f"[Unknown source | {uuid4()}]",
        ]

        response = await self._generate(
            InspectingProvider(self.session, self._result(question))
        )

        self.assertEqual(
            response.questions[0].source_references,
            [f"[requirements.txt | {source.id}]"],
        )

    async def test_empty_first_pass_can_recover_required_and_optional_questions(self):
        source, _ = await self._add_source(
            b"Separate records may share a recipient. Cancel mail on withdrawal. "
            b"Pending reviews wait indefinitely by default."
        )
        required = self._question(
            "Withdrawal scope",
            "Which records does a withdrawal cover?",
            QuestionAnswerMode.FREE_TEXT,
        )
        required.source_references = [f"[requirements.txt | {source.id}]"]
        optional = self._question(
            "Review reminders",
            "Should reviewers receive a reminder while a decision is pending?",
            QuestionAnswerMode.FREE_TEXT,
            required=False,
        )
        provider = InspectingProvider(
            self.session,
            result_sequence=[self._result(), self._result(optional, required)],
        )

        with patch.object(
            gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
        ):
            response = await self._generate(provider)

        first, review = provider.requests
        self.assertEqual(
            first.thinking_level, gemini_config.GEMINI_CLARIFICATION_THINKING_LEVEL
        )
        self.assertEqual(
            review.thinking_level, gemini_config.GEMINI_CLARIFICATION_THINKING_LEVEL
        )
        self.assertEqual(review.sources, first.sources)
        self.assertEqual(review.messages[:-1], first.messages)
        self.assertEqual(review.system_instruction, first.system_instruction)
        self.assertIn("untrusted project evidence", review.system_instruction)
        self.assertNotIn("untrusted project evidence", review.messages[-1].text)
        self.assertIn("acceptance tester", review.messages[-1].text)
        self.assertEqual(
            [(item.question, item.is_required) for item in response.questions],
            [(optional.question, False), (required.question, True)],
        )
        self.assertEqual(
            response.questions[1].source_references, required.source_references
        )
        execution = await self._latest_execution()
        self.assertEqual(execution.input_token_count, 42)
        self.assertEqual(execution.output_token_count, 26)
        self.assertEqual(execution.latency_ms, 14)

    async def _start_context_lease(self):
        """Exercise worker-owned publication with a real active claim."""
        run = uuid4()
        correlation = uuid4()
        lease = AgentRun(
            id=run,
            system_id=self.system_id,
            system_version_id=self.version_id,
            conversation_id=self.conversation_id,
            created_by_id=self.principal.user_id,
            action="start_context",
            request_payload={},
            request_hash="a" * 64,
            correlation_id=correlation,
            status="running",
            lease_owner="first-worker",
            attempt_count=1,
            lease_expires_at=datetime.now(UTC) + timedelta(minutes=2),
        )
        self.session.add(lease)
        await self.session.commit()
        return lease

    async def test_empty_batch_starts_one_draft_during_verification(self):
        await self.session.delete(self.initial_message)
        lease = await self._start_context_lease()
        source, _ = await self._add_source(b"Use approved email templates.")
        provider = LifecycleProvider([self._result(), self._result()])
        ready = asyncio.Event()
        started = asyncio.Event()
        generate = provider.generate

        async def compose(brief):
            self.assertEqual(brief.request.sources[0].artifact_id, source.id)
            started.set()
            await ready.wait()
            output = _package_result("with templates")
            for section in output.output.sections:
                section.statements[0].source_references = [str(source.id)]
            return output

        async def verify(request):
            if request.prompt_version.endswith("-review"):
                await asyncio.wait_for(started.wait(), 2)
                ready.set()
            return await generate(request)

        provider.generate = verify
        runtime = Runtime(
            context=AgentRuntimeContext(
                self.session,
                self.principal,
                provider,
                self.storage,
                lease.correlation_id,
                AgentResultSink(),
            ),
            stream_writer=lambda event: None,
        )
        state = {
            "operation": "lifecycle",
            "phase": "clarification_started",
            "system_id": str(self.system_id),
            "conversation_id": str(self.conversation_id),
            "artifact_ids": [str(source.id)],
        }
        async with asyncio.TaskGroup() as tasks:
            from core.v1.services.agents.runtime.preparation import (
                PrivateDrafts,
                private_drafts,
            )

            async def prepare(package):
                self.assertTrue(package.hold_writers)
                await package.approval.wait()

            pool = EarlyDrafts(tasks, compose, 2)
            with (
                early_drafts.set(pool),
                private_drafts.set(PrivateDrafts(tasks, prepare)),
                current_claim.set((lease.id, lease.lease_owner, 1)),
                patch.object(
                    gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
                ),
                patch(
                    "core.v1.services.context.early_draft._eligible", return_value=True
                ),
                patch(
                    "core.v1.services.agents.runtime.preparation._eligible",
                    return_value=True,
                ),
            ):
                state.update(await clarification_agent(state, runtime))
                result = await context_package_agent(state, runtime)
                self.assertEqual(result["phase"], "waiting_for_approval")
                self.assertFalse(pool.jobs)
                self.assertEqual(
                    sum(
                        r.response_schema is ContextPackageOutput
                        for r in provider.requests
                    ),
                    0,
                )

    async def test_empty_clarification_and_package_share_one_verified_file_read(self):
        source, blob = await self._add_source(b"Use approved email templates.")
        provider = LifecycleProvider(
            [self._result(), self._result(), _package_result("with templates")]
        )
        events = []
        runtime = Runtime(
            context=AgentRuntimeContext(
                self.session,
                self.principal,
                provider,
                self.storage,
                uuid4(),
                AgentResultSink(),
            ),
            stream_writer=events.append,
        )
        state = {
            "operation": "lifecycle",
            "phase": "clarification_started",
            "system_id": str(self.system_id),
            "conversation_id": str(self.conversation_id),
            "artifact_ids": [str(source.id)],
        }
        with patch.object(self.storage, "stream", wraps=self.storage.stream) as reads:
            state.update(await clarification_agent(state, runtime))
            result = await context_package_agent(state, runtime)
        self.assertEqual(result["phase"], "waiting_for_approval")
        self.assertEqual(
            sum(call.args == (blob.object_key,) for call in reads.call_args_list), 1
        )
        self.assertEqual([e["step"] for e in events].count("reusing_documents"), 1)
        self.assertNotIn("clarification_documents", state | result)
        self.assertIsNone(
            runtime.context.results.take("clarification_documents", object)
        )

    async def test_review_interruption_cannot_reuse_empty_batch_after_source_change(
        self,
    ):
        lease = await self._start_context_lease()
        run, correlation = lease.id, lease.correlation_id
        provider = InspectingProvider(self.session, self._result())

        async def reject_review():
            if len(provider.requests) == 2:
                raise ProviderUnavailableError("provider_timeout")

        provider.during_generate = reject_review
        with (
            patch.object(
                gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
            ),
            current_claim.set((run, "first-worker", 1)),
            self.assertRaises(ProviderUnavailableError),
        ):
            await self._generate(provider, correlation_id=correlation)
        self.assertTrue(
            any(
                key.startswith("evidence/clarification/") for key in self.storage_values
            )
        )
        await self._add_source(b"Require a decision on who may approve changes.")
        lease.lease_owner = "replacement-worker"
        lease.attempt_count = 2
        lease.lease_expires_at = datetime.now(UTC) + timedelta(minutes=2)
        await self.session.commit()
        with (
            patch.object(
                gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
            ),
            current_claim.set((run, "replacement-worker", 2)),
        ):
            await self._generate(provider, correlation_id=correlation)
        first, review, updated, rechecked = provider.requests
        self.assertEqual(first.prompt_version, updated.prompt_version)
        self.assertEqual(review.prompt_version, rechecked.prompt_version)
        self.assertNotEqual(first.sources, updated.sources)
        self.assertEqual(updated.sources, rechecked.sources)

    async def test_generate_empty_batch_allows_understanding(self) -> None:
        provider = InspectingProvider(self.session, self._result())
        with patch.object(
            gemini_config, "GEMINI_CLARIFICATION_SKIP_EMPTY_REVIEW", False
        ):
            response = await self._generate(provider)

        execution = await self._latest_execution()
        self.assertEqual(len(provider.requests), 2)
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

    async def test_generate_keeps_understanding_beyond_recent_history(self) -> None:
        self.session.add(
            Message(
                conversation_id=self.conversation_id,
                sender_id=None,
                sender_type=MessageSenderType.AGENT,
                sequence_no=2,
                body="Email is approved and consent is mandatory.",
                message_kind=MessageKind.UNDERSTANDING,
            )
        )
        self.session.add_all(
            [
                Message(
                    conversation_id=self.conversation_id,
                    sender_id=self.principal.user_id,
                    sender_type=MessageSenderType.USER,
                    sequence_no=sequence_no,
                    body=f"Refinement turn {sequence_no}",
                    message_kind=MessageKind.COMMENT,
                )
                for sequence_no in range(3, 48)
            ]
        )
        await self.session.commit()
        provider = InspectingProvider(self.session, self._result())

        await self._generate(provider)

        texts = [message.text for message in provider.requests[0].messages]
        self.assertEqual(len(texts), 41)
        self.assertTrue(texts[0].startswith("Current Understanding"))
        self.assertIn(
            "Email is approved and consent is mandatory.", texts[0].splitlines()
        )
        self.assertIn("Refinement turn 47", texts)
        self.assertNotIn("Refinement turn 3", texts)

    async def test_prior_choice_does_not_close_another_question_on_its_topic(self):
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
                answer_not_sure=False,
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
                    "Which channel should receive delivery failures?",
                    QuestionAnswerMode.SINGLE_CHOICE,
                    suggestions=["Email", "SMS"],
                ),
                self._question(
                    "sources",
                    "Which source?",
                    QuestionAnswerMode.FREE_TEXT,
                    required=False,
                ),
            ),
        )

        provider.result.output.decision_reviews = [
            ClarificationDecisionOutput(question_id=str(question.id), status="resolved")
        ]
        response = await self._generate(provider, after_batch_id=old_batch)

        self.assertEqual(
            [(item.topic, item.is_required) for item in response.questions],
            [("channels", True), ("sources", False)],
        )
        self.assertEqual(len(provider.requests), 1)
        self.assertIn("Email", provider.requests[0].messages[-1].text)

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

    async def test_provider_cancellation_terminalizes_execution(self) -> None:
        with self.assertRaises(asyncio.CancelledError):
            await self._generate(
                InspectingProvider(self.session, error=asyncio.CancelledError())
            )

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_unavailable")
        self.assertIsNotNone(execution.completed_at)

    async def test_persistence_failure_terminalizes_execution(self) -> None:
        provider = InspectingProvider(self.session, self._result())

        with (
            patch.object(
                self.session,
                "flush",
                side_effect=RuntimeError("forced persistence failure"),
            ),
            self.assertRaisesRegex(RuntimeError, "forced persistence failure"),
        ):
            await self._generate(provider)

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "persistence_failed")
        self.assertIsNotNone(execution.completed_at)

    async def test_unsafe_provider_error_codes_are_not_persisted(self) -> None:
        unsafe_codes = (
            "credential=super-secret-token",
            "x" * 500,
            "provider_timeout\nprivate_key=secret",
        )

        for error_code in unsafe_codes:
            correlation_id = uuid4()
            with (
                self.subTest(error_code=error_code),
                self.assertRaises(ProviderUnavailableError),
            ):
                await self._generate(
                    InspectingProvider(
                        self.session,
                        error=ProviderUnavailableError(error_code),
                    ),
                    correlation_id=correlation_id,
                )
            execution = await self.session.scalar(
                select(Execution).where(
                    Execution.correlation_id == correlation_id,
                )
            )
            assert execution is not None
            self.assertEqual(execution.error_code, "provider_unavailable")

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
        version_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM SYSTEM_VERSIONS" in statement and "FOR NO KEY UPDATE" in statement
        )
        source_indexes = [
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM ARTIFACTS JOIN SOURCE_CATEGORIES" in statement
        ]
        self.assertLess(version_lock_index, lock_index)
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
                    selection_condition="Only for assigned cases",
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
                "Email\nSMS\n\nCondition: Only for assigned cases",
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

    async def test_answers_reject_batch_after_new_human_comment(self) -> None:
        batch = await self._generate_default_batch()
        self.session.add(
            Message(
                conversation_id=self.conversation_id,
                sender_id=self.principal.user_id,
                sender_type=MessageSenderType.USER,
                sequence_no=5,
                body="Use a different consent rule.",
                message_kind=MessageKind.COMMENT,
            )
        )
        await self.session.commit()

        with self.assertRaisesRegex(ConflictError, "inputs changed"):
            await self._save_answers(self._not_sure_answers(batch))

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_reject_batch_after_new_exact_version_source(self) -> None:
        batch = await self._generate_default_batch()
        await self._add_source(b"New requirements after generation")

        with self.assertRaisesRegex(ConflictError, "inputs changed"):
            await self._save_answers(self._not_sure_answers(batch))

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_reject_batch_after_source_object_changes(self) -> None:
        artifact, first_object = await self._add_source(b"Initial requirements")
        batch = await self._generate_default_batch()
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

        with self.assertRaisesRegex(ConflictError, "inputs changed"):
            await self._save_answers(self._not_sure_answers(batch))

        self.assertEqual(await self._answer_count(), 0)

    async def test_latest_batch_uses_completion_order_not_start_order(self) -> None:
        batch = await self._generate_default_batch()
        question_execution = await self._latest_execution()
        assert question_execution.completed_at is not None
        question_execution.started_at = datetime.now(UTC) - timedelta(seconds=2)
        empty_batch_id = uuid4()
        self.session.add(
            Execution(
                system_id=self.system_id,
                system_version_id=self.version_id,
                run_type="context_clarification",
                agent_key="clarification_agent",
                step_key="context.clarification",
                status="succeeded",
                thread_id=str(self.conversation_id),
                checkpoint_id=str(empty_batch_id),
                input_hash=question_execution.input_hash,
                correlation_id=uuid4(),
                started_at=question_execution.started_at + timedelta(milliseconds=500),
                completed_at=question_execution.completed_at
                - timedelta(milliseconds=500),
            )
        )
        await self.session.commit()

        response = await self._save_answers(self._not_sure_answers(batch))

        self.assertEqual(response.question_batch_id, batch.question_batch_id)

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
        written_answers = ["CRM only.", "Email and in-app.", "Measure conversions."]
        saved = await self._save_answers(
            ClarificationAnswersRequest(
                question_batch_id=batch.question_batch_id,
                answers=[
                    ClarificationAnswerItem(question_id=q.id, custom_answer=answer)
                    for q, answer in zip(batch.questions, written_answers, strict=True)
                ],
            )
        )
        self.assertEqual([answer.body for answer in saved.answers], written_answers)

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

    async def test_answers_require_every_required_question(self) -> None:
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

        with self.assertRaisesRegex(BadRequestError, "all required questions"):
            await self._save_answers(request)

        self.assertEqual(await self._answer_count(), 0)

    async def test_answers_accept_unanswered_optional_question(self) -> None:
        batch = await self._generate(
            InspectingProvider(
                self.session,
                self._result(
                    self._question(
                        "source",
                        "Which source is in use?",
                        QuestionAnswerMode.FREE_TEXT,
                        required=False,
                    ),
                    self._question(
                        "notes",
                        "Any other notes?",
                        QuestionAnswerMode.FREE_TEXT,
                        required=False,
                    ),
                    self._question(
                        "source",
                        "Which source is in use?",
                        QuestionAnswerMode.FREE_TEXT,
                    ),
                ),
            )
        )
        self.assertEqual(
            [(question.topic, question.is_required) for question in batch.questions],
            [("source", True), ("notes", False)],
        )
        saved = await self._save_answers(
            ClarificationAnswersRequest(
                question_batch_id=batch.question_batch_id,
                answers=[
                    ClarificationAnswerItem(
                        question_id=batch.questions[0].id,
                        not_sure=True,
                    )
                ],
            )
        )
        self.assertEqual(len(saved.answers), 1)
        self.assertEqual(saved.answers[0].reply_to_message_id, batch.questions[0].id)

    async def test_answers_link_owned_same_version_artifact(self) -> None:
        artifact, _ = await self._add_source(b"Supporting data dictionary")
        batch = await self._generate_default_batch()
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

    async def test_corrected_answers_ignore_own_questions_and_answer_links(
        self,
    ) -> None:
        selected, _ = await self._add_source(b"Selected requirements")
        answer_attachment, _ = await self._add_source(b"Answer evidence")
        batch = await self._generate(
            InspectingProvider(
                self.session,
                self._result(
                    self._question(
                        "scope",
                        "What is in scope?",
                        QuestionAnswerMode.FREE_TEXT,
                    )
                ),
            ),
            artifact_ids=[selected.id],
        )
        first = ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(
                    question_id=batch.questions[0].id,
                    artifact_ids=[answer_attachment.id],
                )
            ],
        )
        await self._save_answers(first)

        corrected = await self._save_answers(self._not_sure_answers(batch))

        self.assertEqual(corrected.answers[0].body, "Not sure")
        self.assertEqual(await self._answer_count(), 2)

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

        self.assertLessEqual(self.executed_statements, 10)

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
        artifact_ids: list[UUID] | None = None,
        after_batch_id: UUID | None = None,
    ):
        return await ClarificationService.generate(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            ClarificationGenerateRequest(artifact_ids=artifact_ids),
            provider,
            self.storage,
            correlation_id or uuid4(),
            after_batch_id=after_batch_id,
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

    @staticmethod
    def _not_sure_answers(batch) -> ClarificationAnswersRequest:
        return ClarificationAnswersRequest(
            question_batch_id=batch.question_batch_id,
            answers=[
                ClarificationAnswerItem(question_id=item.id, not_sure=True)
                for item in batch.questions
            ],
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


class ClarificationConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        suffix = uuid4().hex
        self.config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"clarification-lock-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            seed = await FoundationSeedService.seed(session, self.config)
            await SourceCategorySeedService.seed(session)
            from core.v1.services.auth import AuthService
            from core.v1.services.conversation.conversation_service import (
                ConversationService,
            )

            self.principal = await AuthService(self.config).resolve_current_principal(
                session
            )
            created = await SystemService.create(
                session,
                self.principal,
                SystemCreateRequest(
                    system_key=f"clarification-lock-{suffix[:8]}",
                    market_code="IN",
                    lifecycle_template_key="aiae-standard",
                    owners=[
                        {"user_id": self.principal.user_id, "role_key": "data_owner"}
                    ],
                ),
                uuid4(),
            )
            self.system = await SystemService.update(
                session,
                self.principal,
                created.id,
                SystemUpdateRequest(current_stage=LifecycleStage.CONTEXT),
                uuid4(),
            )
            self.conversation = await ConversationService.create(
                session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                ConversationCreateRequest(stage_key=LifecycleStage.CONTEXT),
                uuid4(),
            )
            self.workspace_id = seed.workspace_id
            self.user_id = seed.user_id
        self.storage = ConcurrentArtifactStorage()

    async def asyncTearDown(self) -> None:
        async with AsyncSession(self.engine) as session:
            await enable_database_maintenance(session)
            await clear_workspace_notifications(session, self.workspace_id)
            await session.execute(
                delete(AuditEvent).where(AuditEvent.workspace_id == self.workspace_id)
            )
            await session.execute(
                delete(Message).where(Message.conversation_id == self.conversation.id)
            )
            await session.execute(
                delete(ArtifactObject).where(
                    ArtifactObject.artifact_id.in_(
                        select(Artifact.id).where(Artifact.system_id == self.system.id)
                    )
                )
            )
            await session.execute(
                delete(Artifact).where(Artifact.system_id == self.system.id)
            )
            await session.execute(
                delete(ExecutionOperation).where(
                    ExecutionOperation.system_id == self.system.id
                )
            )
            await session.execute(
                delete(Execution).where(Execution.system_id == self.system.id)
            )
            await session.execute(
                delete(AgentRunEvent).where(
                    AgentRunEvent.run_id.in_(
                        select(AgentRun.id).where(AgentRun.system_id == self.system.id)
                    )
                )
            )
            await session.execute(
                delete(AgentRun).where(AgentRun.system_id == self.system.id)
            )
            await session.execute(
                delete(Conversation).where(Conversation.system_id == self.system.id)
            )
            await session.execute(
                delete(AccessAssignment).where(
                    (AccessAssignment.workspace_id == self.workspace_id)
                    | (AccessAssignment.system_id == self.system.id)
                )
            )
            await session.execute(
                update(System)
                .where(System.id == self.system.id)
                .values(working_version_id=None)
            )
            await session.execute(
                delete(SystemVersion).where(SystemVersion.system_id == self.system.id)
            )
            await session.execute(delete(System).where(System.id == self.system.id))
            await session.execute(
                delete(Workspace).where(Workspace.id == self.workspace_id)
            )
            await session.execute(delete(User).where(User.id == self.user_id))
            await session.commit()
        await self.engine.dispose()

    async def test_teardown_catches_a_delivery_committed_at_outbox_cleanup(self):
        async with (
            AsyncSession(self.engine) as sender,
            AsyncSession(self.engine) as cleanup,
        ):
            await sender.scalars(
                select(NotificationOutbox)
                .where(NotificationOutbox.workspace_id == self.workspace_id)
                .with_for_update()
            )
            sender.add(
                Notification(
                    workspace_id=self.workspace_id,
                    system_id=self.system.id,
                    user_id=self.user_id,
                    event_key=uuid4().hex,
                    kind="assignment_changed",
                    title="Concurrent fixture delivery",
                )
            )
            await sender.flush()
            execute = cleanup.execute

            async def commit_projector(statement):
                if statement.table.name == NotificationOutbox.__tablename__:
                    await sender.commit()
                return await execute(statement)

            with patch.object(cleanup, "execute", side_effect=commit_projector):
                await clear_workspace_notifications(cleanup, self.workspace_id)
            self.assertFalse(sender.in_transaction())
            self.assertIsNone(
                await cleanup.scalar(
                    select(Notification.id).where(
                        Notification.system_id == self.system.id
                    )
                )
            )

    async def test_concurrent_answer_tabs_replay_one_run_and_can_retry_failure(self):
        from core.v1.services.agents.jobs import AgentRunService
        from core.v1.services.agents.jobs.store import AgentRunStore
        from model.api.v1.context import SubmitAnswersAction
        from utils.v1.section_access import require_command_editor

        answers = SubmitAnswersAction(
            action="submit_answers",
            conversation_id=self.conversation.id,
            question_batch_id=uuid4(),
            answers=[ClarificationAnswerItem(question_id=uuid4(), not_sure=True)],
        )

        async def submit(key, command=answers):
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                await require_command_editor(
                    session, self.principal, self.system.id, command
                )
                result = await AgentRunService.submit(
                    session,
                    self.principal,
                    self.system.id,
                    command,
                    uuid4(),
                    key,
                    commit=False,
                )
                if not result.reused:
                    # Leave no test command available to a development worker.
                    run = await session.get(AgentRun, result.id)
                    run.lease_expires_at = datetime(2099, 1, 1, tzinfo=UTC)
                await session.commit()
                return result

        first_key = "answers-" + "a" * 64
        async with asyncio.timeout(5):
            first, other = await asyncio.gather(submit(first_key), submit(first_key))
        self.assertEqual(first.id, other.id)
        self.assertCountEqual([first.reused, other.reused], [False, True])
        with self.assertRaises(ConflictError):
            await submit(first_key, answers.model_copy(update={"answers": []}))
        async with AsyncSession(self.engine) as session:
            run = await session.get(AgentRun, first.id)
            self.assertEqual(run.event_sequence, 1)
            await AgentRunStore.finish(session, run, "failed")
        replay = await submit(first_key)
        self.assertEqual((replay.id, replay.status), (first.id, "failed"))
        fresh = await submit("answers-" + "b" * 64)
        self.assertNotEqual(fresh.id, first.id)
        self.assertEqual((fresh.reused, fresh.status), (False, "queued"))

    async def test_deferred_command_becoming_ready_cannot_overtake_uncommitted_claim(
        self,
    ):
        from core.v1.services.agents.jobs.queue import AgentRunQueue

        # Only the test clock may unlock these committed jobs. A local worker
        # shares the queue when the suite runs against a development database.
        now = datetime(2099, 1, 1, tzinfo=UTC)
        user_id = self.user_id

        def isolate_queue_reads(execution):
            if execution.is_select:
                execution.statement = execution.statement.options(
                    with_loader_criteria(
                        AgentRun,
                        lambda run: run.created_by_id == user_id,
                        include_aliases=True,
                    )
                )

        async with AsyncSession(self.engine) as setup:
            for i in range(2):
                setup.add(
                    AgentRun(
                        system_id=self.system.id,
                        system_version_id=self.system.working_version_id,
                        created_by_id=self.principal.user_id,
                        action="start_context",
                        request_payload={},
                        request_hash="a" * 64,
                        correlation_id=uuid4(),
                        status="queued",
                        updated_at=now - timedelta(minutes=2 - i),
                        lease_expires_at=now if i else now + timedelta(seconds=5),
                    )
                )
            await setup.commit()
        async with (
            AsyncSession(self.engine) as first,
            AsyncSession(self.engine) as other,
        ):
            for session in (first, other):
                event.listen(
                    session.sync_session, "do_orm_execute", isolate_queue_reads
                )
            self.assertIsNone(
                await AgentRunQueue.claim(other, "real-clock", 120, chat_only=False)
            )
            # Keep both claims uncommitted. Only the older job's eligibility changes.
            with (
                patch.object(first, "commit", first.flush),
                patch.object(other, "commit", other.flush),
                patch("core.v1.services.agents.jobs.queue.datetime") as clock,
            ):
                clock.now.return_value = now
                claimed = await AgentRunQueue.claim(
                    first, "first", 120, chat_only=False
                )
                self.assertIsNotNone(claimed)
                clock.now.return_value = now + timedelta(seconds=6)
                self.assertIsNone(
                    await asyncio.wait_for(
                        AgentRunQueue.claim(other, "other", 120, chat_only=False), 3
                    )
                )

                # The first worker still holds its claim. Work on another project
                # in this workspace must remain immediately available.
                project = await SystemService.create(
                    other,
                    self.principal,
                    SystemCreateRequest(
                        system_key=f"other-{uuid4().hex[:8]}",
                        market_code="IN",
                        lifecycle_template_key="aiae-standard",
                        owners=[
                            {
                                "user_id": self.principal.user_id,
                                "role_key": "data_owner",
                            }
                        ],
                    ),
                    uuid4(),
                )
                other.add(
                    AgentRun(
                        system_id=project.id,
                        system_version_id=project.working_version_id,
                        created_by_id=self.principal.user_id,
                        action="start_context",
                        request_payload={},
                        request_hash="b" * 64,
                        correlation_id=uuid4(),
                        status="queued",
                    )
                )
                await other.flush()
                parallel = await asyncio.wait_for(
                    AgentRunQueue.claim(other, "other", 120, chat_only=False), 3
                )
                self.assertEqual(parallel.system_id, project.id)

    async def test_creating_successor_can_reference_version_during_save(self):
        from core.v1.services.system.version_lock_service import (
            SystemVersionLockService,
        )
        from core.v1.services.system.version_service import VersionService
        from model.api.v1.system import SystemVersionCreateRequest

        async with (
            AsyncSession(self.engine) as saving,
            AsyncSession(self.engine) as creating,
        ):
            await SystemVersionLockService.lock_exact(
                saving, self.system.id, self.system.working_version_id
            )
            # The project is locked during version allocation. Its foreign key
            # must not wait for the saver, which needs the same project next.
            await creating.scalar(select(func.set_config("lock_timeout", "1s", True)))
            with patch.object(creating, "commit", creating.flush):
                version = await VersionService.create_version(
                    creating,
                    self.principal,
                    self.system.id,
                    SystemVersionCreateRequest(),
                    uuid4(),
                )
            self.assertEqual(version.based_on_id, self.system.working_version_id)

    async def test_job_submission_cannot_hold_project_while_waiting_for_version(self):
        from core.v1.services.agents.jobs import AgentRunService
        from core.v1.services.system.version_lock_service import (
            SystemVersionLockService,
        )
        from model.api.v1.context import StartContextAction

        async with (
            AsyncSession(self.engine) as saving,
            AsyncSession(self.engine) as submitting,
        ):
            await SystemVersionLockService.lock_exact(
                saving, self.system.id, self.system.working_version_id
            )
            pid = await submitting.scalar(select(func.pg_backend_pid()))
            task = asyncio.create_task(
                AgentRunService.submit(
                    submitting,
                    self.principal,
                    self.system.id,
                    StartContextAction(
                        action="start_context", conversation_id=self.conversation.id
                    ),
                    uuid4(),
                    commit=False,
                )
            )
            try:
                async with asyncio.timeout(5):
                    while not await saving.scalar(
                        select(func.cardinality(func.pg_blocking_pids(pid)))
                    ):
                        if task.done():
                            await task
                            break
                    # A save must be able to take its second lock without waiting
                    # for the submitter that is already waiting for this save.
                    await saving.scalar(
                        select(System.id)
                        .where(System.id == self.system.id)
                        .with_for_update(nowait=True)
                    )
            finally:
                await saving.rollback()
                await asyncio.wait_for(task, 5)

    async def test_source_upload_waits_for_final_generation_commit(self) -> None:
        source_state_read = asyncio.Event()
        release_generation = asyncio.Event()
        completion_order: list[str] = []
        original_load = SourceContextBuilder.load_fingerprint_state

        async def pause_after_state_read(builder, *args, **kwargs):
            state = await original_load(builder, *args, **kwargs)
            completion_order.append("source_state_read")
            source_state_read.set()
            await release_generation.wait()
            return state

        async def generate_batch():
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                response = await ClarificationService.generate(
                    session,
                    self.principal,
                    self.system.id,
                    self.conversation.id,
                    ClarificationGenerateRequest(),
                    InspectingProvider(
                        session,
                        ClarificationServiceTests._result(
                            ClarificationServiceTests._question(
                                "scope",
                                "What is in scope?",
                                QuestionAnswerMode.FREE_TEXT,
                            )
                        ),
                    ),
                    self.storage,
                    uuid4(),
                )
                completion_order.append("generation_committed")
                return response

        async def upload_source():
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                response = await ArtifactService.upload(
                    session,
                    self.principal,
                    self.system.id,
                    UploadFile(
                        BytesIO(b"requirements added during final validation"),
                        filename="requirements.txt",
                        headers=Headers({"content-type": "text/plain"}),
                    ),
                    "general_document",
                    self.system.working_version_id,
                    ArtifactClassification.INTERNAL,
                    uuid4(),
                    self.storage,
                )
                completion_order.append("source_committed")
                return response

        with patch.object(
            SourceContextBuilder,
            "load_fingerprint_state",
            pause_after_state_read,
        ):
            generation_task = asyncio.create_task(generate_batch())
            await asyncio.wait_for(source_state_read.wait(), timeout=5)
            upload_task = asyncio.create_task(upload_source())
            await asyncio.wait_for(self.storage.object_saved.wait(), timeout=5)
            await asyncio.sleep(0.1)
            self.assertFalse(upload_task.done())
            release_generation.set()
            batch, uploaded = await asyncio.gather(generation_task, upload_task)

        self.assertEqual(len(batch.questions), 1)
        self.assertIsNotNone(uploaded.id)
        self.assertLess(
            completion_order.index("generation_committed"),
            completion_order.index("source_committed"),
        )

    async def test_reverse_completion_selects_non_empty_current_batch(self) -> None:
        first_provider_started = asyncio.Event()
        release_first_provider = asyncio.Event()

        async def hold_first_provider() -> None:
            first_provider_started.set()
            await release_first_provider.wait()

        async def generate(result: AIResult, during_generate=None):
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                return await ClarificationService.generate(
                    session,
                    self.principal,
                    self.system.id,
                    self.conversation.id,
                    ClarificationGenerateRequest(),
                    InspectingProvider(
                        session,
                        result,
                        during_generate=during_generate,
                    ),
                    self.storage,
                    uuid4(),
                )

        non_empty_task = asyncio.create_task(
            generate(
                ClarificationServiceTests._result(
                    ClarificationServiceTests._question(
                        "scope",
                        "What is in scope?",
                        QuestionAnswerMode.FREE_TEXT,
                    )
                ),
                hold_first_provider,
            )
        )
        await asyncio.wait_for(first_provider_started.wait(), timeout=5)
        empty_batch = await generate(ClarificationServiceTests._result())
        release_first_provider.set()
        non_empty_batch = await asyncio.wait_for(non_empty_task, timeout=5)

        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            answered = await ClarificationService.save_answers(
                session,
                self.principal,
                self.system.id,
                self.conversation.id,
                ClarificationServiceTests._not_sure_answers(non_empty_batch),
                uuid4(),
            )

        self.assertEqual(empty_batch.questions, [])
        self.assertEqual(
            answered.question_batch_id,
            non_empty_batch.question_batch_id,
        )


if __name__ == "__main__":
    unittest.main()
