"""Generate complete clarification batches and save their answers atomically.

The service generates source-grounded questions, records the question batch and accepts
a complete answer submission. It validates artifact ownership, skipped answers and
exact-version history before committing changes.
"""

import asyncio
import hashlib
import re
from collections import Counter, defaultdict
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.decision_evidence import (
    answered_question_keys,
    question_key,
    substantive_answer,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationQuestionOutput,
)
from core.v1.services.agents.runtime.structured_response import validation_summary
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.large_source_evidence import (
    LargeSourceEvidence,
    PreparedDocuments,
)
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceUse,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.decision_context import load_decision_messages
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
    check_save_failure,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    ClarificationAnswerBatchResponse,
    ClarificationAnswerItem,
    ClarificationAnswersRequest,
    ClarificationBatchResponse,
    ClarificationGenerateRequest,
    ClarificationQuestionResponse,
    SourceUseResponse,
)
from model.api.v1.conversation import MessageResponse
from model.database.v1 import (
    Artifact,
    AuditEvent,
    Conversation,
    Execution,
    Message,
)
from utils.v1.constant import (
    EVENT_CLARIFICATION_ANSWERS_SUBMITTED,
    EVENT_CLARIFICATION_BATCH_CREATED,
)
from utils.v1.enum import (
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
)
from utils.v1.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    ProviderUnavailableError,
)

_RUN_TYPE = "context_clarification"
_AGENT_KEY = "clarification_agent"
_STEP_KEY = "context.clarification"
_CITATION_ID = re.compile(
    r"^\[[^\n]+\|\s*([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\s*\]$", re.I
)


def _compact_initial_batch(
    context: SourceContext, messages: tuple[AIMessage, ...]
) -> bool:
    """Limit lighter reasoning to text evidence that fits one preparation chunk."""
    if context.sources_skipped or len(context.sources) > 2:
        return False
    size = sum(len(message.text.encode()) for message in messages)
    for source in context.sources:
        if not isinstance(source.content, str):
            return False
        size += len(source.content.encode())
    return 0 < size <= gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES


def _history_without_decisions(
    messages: list[Message], decisions: tuple[AIMessage, ...]
) -> list[Message]:
    """Omit exact Q&A pairs already present in the ID-linked decision list."""
    recorded = {entry for decision in decisions for entry in decision.decision_records}
    if not recorded:
        return messages
    questions = {
        m.id: m.body.strip()
        for m in messages
        if m.message_kind == MessageKind.CLARIFICATION_QUESTION
    }
    replies = [
        m for m in messages if m.message_kind == MessageKind.CLARIFICATION_ANSWER
    ]
    counts = Counter(m.reply_to_message_id for m in replies)
    omit = set()
    for reply in replies:
        question_id = reply.reply_to_message_id
        # Keep incomplete, corrected and ambiguous exchanges in their original order.
        if question_id not in questions or counts[question_id] != 1:
            continue
        if (str(reply.id), questions[question_id], reply.body.strip()) in recorded:
            omit.update((question_id, reply.id))
    return [m for m in messages if m.id not in omit]


def _answer_options(
    question: ClarificationQuestionOutput,
) -> tuple[QuestionAnswerMode, str]:
    """Only publish distinct choices that round-trip through newline storage."""
    choices = question.suggested_answers
    if (
        question.answer_mode == QuestionAnswerMode.FREE_TEXT
        or len(choices) < 2
        or len({option.casefold() for option in choices}) != len(choices)
        or any(
            not option
            or option.splitlines() != [option]
            or not substantive_answer(option)
            for option in choices
        )
        or len("\n".join(choices)) > 2000
    ):
        return QuestionAnswerMode.FREE_TEXT, ""
    return question.answer_mode, "\n".join(choices)


def _recommendation(
    question: ClarificationQuestionOutput, mode: QuestionAnswerMode, options: str
) -> str | None:
    """Offer only a usable answer under the published question's answer mode."""
    answer = question.recommended_answer
    if not answer or not substantive_answer(answer) or len(answer.splitlines()) != 1:
        return None
    if mode != question.answer_mode or question_key(answer) == "other":
        return None
    if mode == QuestionAnswerMode.FREE_TEXT:
        return answer
    if mode == QuestionAnswerMode.SINGLE_CHOICE and answer in options.splitlines():
        return answer
    return None


class ClarificationService:
    """Generate clarification questions and save their governed answers."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ClarificationGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
        after_batch_id: UUID | None = None,
        on_complete_text: Callable[[PreparedDocuments], None] | None = None,
        focused_questions: list[ClarificationQuestionOutput] | None = None,
    ) -> ClarificationBatchResponse:
        """Generate and persist a fresh question batch from Context evidence."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        conversation = scope.conversation
        assert conversation is not None
        ClarificationService._require_open_context(
            scope.system.current_stage,
            conversation,
        )
        report_progress(
            progress,
            stage="clarification",
            step="preparing_sources",
            message="Preparing your documents",
        )
        source_builder = SourceContextBuilder()
        source_context = await source_builder.build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            request.artifact_ids,
            large_corpus=True,
            defer_content=True,
            progress=progress,
            progress_stage="clarification",
        )
        messages = await ClarificationService.load_condensed_history(
            session, conversation_id
        )
        decisions = (
            await load_decision_messages(
                session, system_id, conversation.system_version_id
            )
            if focused_questions is None
            else ()
        )
        input_hash = InputFingerprint.build(source_context, messages)
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            run_type=_RUN_TYPE,
            agent_key=_AGENT_KEY,
            step_key=_STEP_KEY,
            input_hash=input_hash,
            source_selection_text=ExecutionService.encode_source_selection(
                request.artifact_ids
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CLARIFICATION_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            if focused_questions is None:
                report_progress(
                    progress,
                    stage="clarification",
                    step="organizing_information",
                    message="Organizing the information",
                )
                prepared_sources = await LargeSourceEvidence.prepare(
                    source_context,
                    provider,
                    storage,
                    purpose="clarification",
                    progress=progress,
                    progress_stage="clarification",
                    session=session,
                    on_complete_text=on_complete_text,
                )
                model_request = ClarificationService._provider_request(
                    prepared_sources,
                    messages,
                    decisions,
                    follow_up=after_batch_id is not None,
                )
                claim = current_claim.get() if after_batch_id is None else None

                def empty_batch_key() -> str:
                    """Bind the interrupted first pass to this run and its evidence."""
                    assert claim is not None
                    digest = request_digest(
                        model_request,
                        provider,
                        run=str(claim[0]),
                        actor=str(principal.user_id),
                        conversation=str(conversation_id),
                        inputs=input_hash,
                    )
                    return f"evidence/clarification/{digest}.json"

                saved = None
                if claim and claim[2] > 1:
                    saved = await read_draft(storage, empty_batch_key(), model_request)
                if (
                    saved is None
                    or ClarificationService._clarification_output(saved).questions
                ):
                    report_progress(
                        progress,
                        stage="clarification",
                        step="drafting",
                        message="Finding questions that need your input",
                    )
                    result = await provider.generate(model_request)
                else:
                    result = saved
                output = ClarificationService._clarification_output(result)
                report_progress(
                    progress,
                    stage="clarification",
                    step="checking",
                    message="Checking the questions for accuracy",
                )
                if after_batch_id is None and not output.questions:
                    try:
                        result = await ClarificationService._review_empty_batch(
                            provider, model_request, result
                        )
                        output = ClarificationService._clarification_output(result)
                    except ProviderUnavailableError:
                        if claim and result is not saved:
                            with suppress(OSError, BadRequestError):
                                await save_draft(storage, empty_batch_key(), output)
                        raise
            else:
                output = ClarificationBatchOutput(questions=focused_questions)
                result = AIResult(
                    output,
                    "aiae-validation",
                    "permission-scope",
                    0,
                    0,
                    0,
                    hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
                )
                report_progress(
                    progress,
                    stage="clarification",
                    step="checking",
                    message="Checking the permission question",
                )
        except BaseException as exc:
            await ClarificationService._fail_provider(session, handle, exc)

        committing = False
        try:
            await SystemVersionLockService.lock_exact(
                session,
                system_id,
                conversation.system_version_id,
            )
            locked_scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
                for_update=True,
            )
            locked_conversation = locked_scope.conversation
            assert locked_conversation is not None
            ClarificationService._require_open_context(
                locked_scope.system.current_stage,
                locked_conversation,
            )
            current_source_state = await source_builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            current_messages = await ClarificationService.load_condensed_history(
                session,
                conversation_id,
            )
            if (
                current_source_state.state_hash != source_context.state_hash
                or InputFingerprint.build(source_context, current_messages)
                != input_hash
            ):
                raise ConflictError(
                    "Clarification inputs changed during generation. Please try again."
                )
            latest_decisions = await load_decision_messages(
                session, system_id, conversation.system_version_id
            )
            answered_keys = answered_question_keys(latest_decisions)
            candidates = output.questions
            if after_batch_id is not None:
                candidates = [question for question in candidates if question.required]
                candidates.extend(
                    await ClarificationService._unresolved_answers(
                        session, conversation_id, after_batch_id
                    )
                )
            questions = (
                ClarificationService._new_questions(
                    candidates,
                    answered_keys,
                    ClarificationService._answered_choice_topics(current_messages),
                )
                if focused_questions is None
                else candidates
            )
            batch_id = uuid4()
            next_sequence = (
                current_messages[-1].sequence_no + 1 if current_messages else 1
            )
            source_names = (
                {
                    str(source.artifact_id): " ".join(source.display_name.splitlines())
                    for source in prepared_sources.sources
                }
                if focused_questions is None
                else {
                    str(source.artifact_id): " ".join(source.filename.splitlines())
                    for source in source_context.sources_used
                }
            )
            persisted = [
                ClarificationService._question_message(
                    conversation_id,
                    handle.id,
                    batch_id,
                    next_sequence + index,
                    question,
                    source_names,
                )
                for index, question in enumerate(questions)
            ]
            report_progress(
                progress,
                stage="clarification",
                step="saving",
                message="Saving the questions",
            )
            session.add_all(persisted)
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=batch_id,
                result_summary=(
                    f"Clarification batch created: {len(persisted)} questions; "
                    f"{len(source_context.sources_used)} sources used; "
                    f"{len(source_context.sources_skipped)} sources skipped."
                ),
            )
            session.add(
                ClarificationService._audit(
                    principal,
                    system_id,
                    batch_id,
                    EVENT_CLARIFICATION_BATCH_CREATED,
                    correlation_id,
                )
            )
            await session.flush()
            response = ClarificationBatchResponse(
                question_batch_id=batch_id,
                questions=[
                    ClarificationService._question_response(item) for item in persisted
                ],
                sources_used=ClarificationService._source_responses(
                    source_context.sources_used
                ),
                sources_skipped=ClarificationService._source_responses(
                    source_context.sources_skipped
                ),
            )
            committing = True
            await ExecutionService.commit_result(session, handle, batch_id)
            report_progress(
                progress,
                stage="clarification",
                step="completed",
                status="completed",
                message="Your questions are ready"
                if persisted
                else "No clarification questions needed",
            )
            return response
        except ConflictError:
            await ExecutionService.fail(
                session,
                handle,
                error_code="stale_input",
                result_summary=(
                    "Clarification generation rejected because inputs changed."
                ),
            )
            raise
        except BaseException as exc:
            await ClarificationService._fail_execution(
                session,
                handle,
                error_code="persistence_failed",
                result_summary="Clarification questions could not be saved.",
            )
            check_save_failure(exc, committing=committing)
            raise

    @staticmethod
    def needs_follow_up(
        request: ClarificationAnswersRequest, *, single_optional_question: bool
    ) -> bool:
        """Recheck required decisions, uncertain replies and newly supplied evidence.

        A lone preference already has a documented fallback. Its answer still goes
        through independent Context review against the original evidence.
        """
        if not single_optional_question or len(request.answers) != 1:
            return True
        answer = request.answers[0]
        return bool(answer.artifact_ids) or not substantive_answer(
            ClarificationService._answer_body(answer)
        )

    @staticmethod
    async def save_answers(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ClarificationAnswersRequest,
        correlation_id: UUID,
    ) -> ClarificationAnswerBatchResponse:
        """Validate and atomically save the submitted answers."""
        try:
            visible_scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
            )
            visible_conversation = visible_scope.conversation
            assert visible_conversation is not None
            await SystemVersionLockService.lock_exact(
                session,
                system_id,
                visible_conversation.system_version_id,
            )
            scope = await ConversationScopeService.load_visible(
                session,
                principal,
                system_id,
                conversation_id=conversation_id,
                for_update=True,
            )
            conversation = scope.conversation
            assert conversation is not None
            ClarificationService._require_open_context(
                scope.system.current_stage,
                conversation,
            )
            replacing = request.replaces_package_id is not None
            if replacing:
                from core.v1.services.context.context_package_service import (
                    ContextPackageService,
                )

                review = await ContextPackageService.check_pending_review(
                    session, conversation, request.replaces_package_id
                )
                if review is None or review.requested_by_id != principal.user_id:
                    raise ConflictError(
                        "Only the Context draft author can edit these answers."
                    )
            execution = await ClarificationService._latest_batch_execution(
                session,
                conversation,
                with_questions=replacing,
            )
            if execution is None or execution.checkpoint_id != str(
                request.question_batch_id
            ):
                raise ConflictError("Answers must target the current question batch.")
            questions = list(
                (
                    await session.scalars(
                        select(Message)
                        .where(
                            Message.conversation_id == conversation_id,
                            Message.question_batch_id == request.question_batch_id,
                            Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                            Message.generated_by_execution_id == execution.id,
                        )
                        .order_by(Message.sequence_no, Message.id)
                    )
                ).all()
            )
            (
                latest_sequence,
                answer_message_ids,
            ) = await ClarificationService._answer_write_state(
                session,
                conversation_id,
                execution.id,
            )
            current_messages = await ClarificationService._load_producing_history(
                session,
                conversation_id,
                execution.id,
                before_sequence=questions[0].sequence_no
                if replacing and questions
                else None,
            )
            source_state = await SourceContextBuilder().load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                ExecutionService.decode_source_selection(
                    execution.source_selection_text
                ),
                ignored_origin_message_ids=frozenset(answer_message_ids),
            )
            current_input_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                source_state.state_hash,
                source_state.selected_artifact_ids,
                current_messages,
            )
            if current_input_hash != execution.input_hash:
                raise ConflictError(
                    "Clarification inputs changed after generation. Please refresh."
                )
            previous: dict[UUID, str] = {}
            if replacing:
                if not request.answers:
                    raise BadRequestError("Provide at least one updated answer.")
                rows = await session.execute(
                    select(Message.reply_to_message_id, Message.body)
                    .where(Message.id.in_(answer_message_ids))
                    .order_by(Message.sequence_no, Message.id)
                )
                previous = {question_id: body for question_id, body in rows}
            answers_by_question = ClarificationService._validate_answer_set(
                questions,
                request.answers,
                already_answered=frozenset(previous),
            )
            if not replacing:
                ClarificationService._check_answer_progress(
                    questions, answers_by_question, current_messages
                )
            artifacts = await ClarificationService._load_answer_artifacts(
                session,
                system_id,
                conversation.system_version_id,
                request.answers,
            )
            persisted: list[Message] = []
            artifact_ids_by_message: defaultdict[UUID, list[UUID]] = defaultdict(list)
            artifact_owner = {
                artifact_id: answer.question_id
                for answer in request.answers
                for artifact_id in answer.artifact_ids
            }
            for question in questions:
                answer = answers_by_question.get(question.id)
                if answer is None:
                    continue
                body = ClarificationService._answer_body(answer)
                if not answer.artifact_ids and previous.get(question.id) == body:
                    continue
                message = Message(
                    id=uuid4(),
                    conversation_id=conversation_id,
                    sender_id=principal.user_id,
                    reply_to_message_id=question.id,
                    generated_by_execution_id=None,
                    sender_type=MessageSenderType.USER,
                    sequence_no=latest_sequence + len(persisted) + 1,
                    body=body,
                    message_kind=MessageKind.CLARIFICATION_ANSWER,
                    question_batch_id=request.question_batch_id,
                )
                persisted.append(message)
                artifact_ids_by_message[message.id].extend(answer.artifact_ids)
            message_by_question = {
                message.reply_to_message_id: message for message in persisted
            }
            session.add_all(persisted)
            await session.flush()
            for artifact in artifacts:
                artifact.origin_message_id = message_by_question[
                    artifact_owner[artifact.id]
                ].id
            session.add(
                ClarificationService._audit(
                    principal,
                    system_id,
                    request.question_batch_id,
                    EVENT_CLARIFICATION_ANSWERS_SUBMITTED,
                    correlation_id,
                )
            )
            await session.flush()
            response = ClarificationAnswerBatchResponse(
                question_batch_id=request.question_batch_id,
                answers=[
                    ClarificationService._message_response(
                        item,
                        artifact_ids_by_message[item.id],
                    )
                    for item in persisted
                ],
            )
            await session.commit()
            return response
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _load_producing_history(
        session: AsyncSession,
        conversation_id: UUID,
        execution_id: UUID,
        *,
        before_sequence: int | None = None,
    ) -> list[Message]:
        """Rebuild the history that existed before a batch was generated."""
        produced_question_ids = select(Message.id).where(
            Message.conversation_id == conversation_id,
            Message.generated_by_execution_id == execution_id,
            Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
        )
        return await ClarificationService.load_condensed_history(
            session,
            conversation_id,
            Message.sequence_no < before_sequence
            if before_sequence is not None
            else True,
            or_(
                Message.generated_by_execution_id.is_(None),
                Message.generated_by_execution_id != execution_id,
            ),
            ~and_(
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                Message.reply_to_message_id.in_(produced_question_ids),
            ),
        )

    @staticmethod
    async def load_condensed_history(
        session: AsyncSession,
        conversation_id: UUID,
        *conditions: ColumnElement[bool],
    ) -> list[Message]:
        """Return recent conversation turns plus the latest Understanding summary."""
        base_conditions = (Message.conversation_id == conversation_id, *conditions)
        recent = list(
            (
                await session.scalars(
                    select(Message)
                    .where(
                        *base_conditions,
                        Message.message_kind != MessageKind.UNDERSTANDING,
                    )
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        understanding = await session.scalar(
            select(Message)
            .where(
                *base_conditions,
                Message.message_kind == MessageKind.UNDERSTANDING,
            )
            .order_by(Message.sequence_no.desc(), Message.id.desc())
            .limit(1)
        )
        if understanding is not None:
            recent.append(understanding)
        return sorted(recent, key=lambda item: (item.sequence_no, str(item.id)))

    @staticmethod
    async def _answer_write_state(
        session: AsyncSession,
        conversation_id: UUID,
        execution_id: UUID,
    ) -> tuple[int, list[UUID]]:
        """Read the current message sequence and this batch's answer IDs together."""
        produced_question_ids = select(Message.id).where(
            Message.conversation_id == conversation_id,
            Message.generated_by_execution_id == execution_id,
            Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
        )
        latest_sequence = (
            select(func.max(Message.sequence_no))
            .where(Message.conversation_id == conversation_id)
            .scalar_subquery()
        )
        answers = (
            select(func.array_agg(Message.id))
            .where(
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                Message.reply_to_message_id.in_(produced_question_ids),
            )
            .scalar_subquery()
        )
        sequence, answer_ids = (
            await session.execute(select(latest_sequence, answers))
        ).one()
        return int(sequence or 0), list(answer_ids or [])

    @staticmethod
    def _provider_request(
        source_context: SourceContext,
        messages: list[Message],
        decisions: tuple[AIMessage, ...],
        *,
        follow_up: bool = False,
    ) -> AIRequest:
        """Build a bounded provider request from conversation history and sources."""
        if follow_up:
            messages = _history_without_decisions(messages, decisions)
        request_messages = tuple(
            AIMessage(
                role=(
                    "assistant"
                    if message.sender_type == MessageSenderType.AGENT
                    else "user"
                ),
                text=(
                    render_prompt(
                        "context/clarification_service_messages",
                        "text_when",
                        body=f"{message.body}",
                    )
                    if message.message_kind == MessageKind.UNDERSTANDING
                    else message.body
                ),
            )
            for message in messages
        )
        request_messages += decisions
        require_message_budget(
            request_messages,
            gemini_config.GEMINI_MAX_GROUNDING_BYTES,
        )
        instructions = load_agent_prompt(AgentPromptName.CLARIFICATION)
        level = gemini_config.GEMINI_THINKING_LEVEL
        if follow_up:
            instructions = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
            instructions += "\n\n" + render_prompt(
                "context/clarification_service_messages", "check_submitted_answers"
            )
        elif _compact_initial_batch(source_context, request_messages):
            level = gemini_config.GEMINI_CLARIFICATION_THINKING_LEVEL
        return AIRequest(
            system_instruction=instructions,
            messages=request_messages,
            sources=source_context.sources,
            response_schema=ClarificationBatchOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CLARIFICATION_PROMPT_VERSION,
            thinking_level=level,
        )

    @staticmethod
    async def _review_empty_batch(
        provider: AIProvider, request: AIRequest, initial: AIResult
    ) -> AIResult:
        """Check the same evidence once before advancing without owner input."""
        instructions = render_prompt(
            "context/clarification_service_messages", "review_empty_batch"
        )
        review = await provider.generate(
            replace(
                request,
                system_instruction=f"{request.system_instruction}\n\n{instructions}",
                prompt_version=f"{request.prompt_version}-review",
                thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
            )
        )
        # Keep the final response hash and account for both calls in one execution.
        return replace(
            review,
            input_token_count=(initial.input_token_count or 0)
            + (review.input_token_count or 0),
            output_token_count=(initial.output_token_count or 0)
            + (review.output_token_count or 0),
            cached_input_token_count=(initial.cached_input_token_count or 0)
            + (review.cached_input_token_count or 0),
            latency_ms=initial.latency_ms + review.latency_ms,
        )

    @staticmethod
    def _clarification_output(result: AIResult) -> ClarificationBatchOutput:
        """Return structured provider output or reject an invalid response."""
        if not isinstance(result.output, ClarificationBatchOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _answered_choice_topics(messages: list[Message]) -> set[tuple[str, str]]:
        """Keep settled choices closed when the reply selected listed options."""
        replies = {
            item.reply_to_message_id: item.body
            for item in messages
            if item.message_kind == MessageKind.CLARIFICATION_ANSWER
        }
        closed = set()
        for item in messages:
            if (
                item.message_kind != MessageKind.CLARIFICATION_QUESTION
                or item.question_answer_mode
                not in {
                    QuestionAnswerMode.SINGLE_CHOICE,
                    QuestionAnswerMode.MULTIPLE_CHOICE,
                }
                or not item.question_topic
            ):
                continue
            selected = set(ClarificationService._lines(replies.get(item.id)))
            options = set(ClarificationService._lines(item.suggested_answers_text))
            if (
                selected
                and selected <= options
                and all(
                    substantive_answer(answer) and question_key(answer) != "other"
                    for answer in selected
                )
            ):
                closed.add((item.question_topic.casefold(), item.question_answer_mode))
        return closed

    @staticmethod
    def _new_questions(
        questions: list[ClarificationQuestionOutput],
        answered_questions: set[str],
        answered_choices: set[tuple[str, str]],
    ) -> list[ClarificationQuestionOutput]:
        """Suppress repeated questions while keeping distinct follow-ups on a topic."""
        included: list[ClarificationQuestionOutput] = []
        seen_questions = set(answered_questions)
        seen_topics = set()
        # A duplicate optional suggestion must not suppress a required decision.
        for question in sorted(questions, key=lambda item: not item.required):
            topic = question.topic.casefold()
            key = question_key(question.question)
            if (
                key in seen_questions
                # Two required decisions can share a subject, e.g. recovery
                # of the original record and retention of its history.
                or (topic in seen_topics and not question.required)
                or (topic, question.answer_mode) in answered_choices
            ):
                continue
            seen_questions.add(key)
            seen_topics.add(topic)
            included.append(question)
        return included

    @staticmethod
    def _question_message(
        conversation_id: UUID,
        execution_id: UUID,
        batch_id: UUID,
        sequence_no: int,
        question: ClarificationQuestionOutput,
        source_names: dict[str, str],
    ) -> Message:
        """Convert one generated question into a message ready for persistence."""
        mode, options = _answer_options(question)
        references = []
        for reference in question.source_references:
            for line in reference.splitlines():
                line = line.strip()
                citation = _CITATION_ID.fullmatch(line)
                if citation:
                    source_id = citation.group(1).lower()
                    if source_id in source_names:
                        references.append(f"[{source_names[source_id]} | {source_id}]")
                elif line:
                    references.append(line)
        return Message(
            id=uuid4(),
            conversation_id=conversation_id,
            sender_id=None,
            reply_to_message_id=None,
            generated_by_execution_id=execution_id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=sequence_no,
            body=question.question,
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            question_batch_id=batch_id,
            question_topic=question.topic,
            question_reason=question.reason,
            question_answer_mode=mode,
            question_source_references_text="\n".join(dict.fromkeys(references)),
            suggested_answers_text=options,
            recommended_answer=_recommendation(question, mode, options),
            is_required=question.required,
        )

    @staticmethod
    def _question_response(message: Message) -> ClarificationQuestionResponse:
        """Convert a stored question message into its API response."""
        return ClarificationQuestionResponse(
            id=message.id,
            question=message.body,
            topic=message.question_topic or "",
            reason=message.question_reason or "",
            answer_mode=QuestionAnswerMode(message.question_answer_mode),
            source_references=ClarificationService._lines(
                message.question_source_references_text
            ),
            suggested_answers=ClarificationService._lines(
                message.suggested_answers_text
            ),
            recommended_answer=message.recommended_answer,
            is_required=bool(message.is_required),
        )

    @staticmethod
    async def _latest_batch_execution(
        session: AsyncSession,
        conversation: Conversation,
        *,
        with_questions: bool = False,
    ) -> Execution | None:
        """Return the newest successful question batch for this conversation."""
        return await session.scalar(
            select(Execution)
            .where(
                Execution.system_id == conversation.system_id,
                Execution.system_version_id == conversation.system_version_id,
                Execution.thread_id == str(conversation.id),
                Execution.run_type == _RUN_TYPE,
                Execution.status == "succeeded",
                Execution.checkpoint_id.is_not(None),
                select(Message.id)
                .where(
                    Message.generated_by_execution_id == Execution.id,
                    Message.conversation_id == conversation.id,
                    Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
                .exists()
                if with_questions
                else True,
            )
            .order_by(
                Execution.completed_at.desc().nulls_last(),
                Execution.id.desc(),
            )
            .limit(1)
        )

    @staticmethod
    async def _unresolved_answers(
        session: AsyncSession, conversation_id: UUID, batch_id: UUID
    ) -> list[ClarificationQuestionOutput]:
        """Keep required questions open when the reply provides no usable answer."""
        reply = aliased(Message)
        rows = await session.execute(
            select(
                Message,
                reply.body,
                select(Artifact.id)
                .where(Artifact.origin_message_id == reply.id)
                .exists(),
            )
            .join(reply, reply.reply_to_message_id == Message.id)
            .where(
                Message.conversation_id == conversation_id,
                Message.question_batch_id == batch_id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                Message.is_required.is_not(False),
                reply.conversation_id == conversation_id,
                reply.message_kind == MessageKind.CLARIFICATION_ANSWER,
            )
            .order_by(Message.sequence_no, reply.sequence_no.desc())
        )
        seen = set()
        unresolved = []
        for message, body, has_attachment in rows:
            if message.id in seen:
                continue
            seen.add(message.id)
            if not has_attachment and not substantive_answer(body):
                question = ClarificationService._question_response(message)
                unresolved.append(
                    ClarificationQuestionOutput(
                        topic=question.topic,
                        question=question.question,
                        reason=question.reason,
                        required=True,
                        source_references=question.source_references,
                        answer_mode=question.answer_mode,
                        suggested_answers=question.suggested_answers,
                        recommended_answer=question.recommended_answer,
                    )
                )
        return unresolved

    @staticmethod
    def _check_answer_progress(
        questions: list[Message],
        answers: dict[UUID, ClarificationAnswerItem],
        history: list[Message],
    ) -> None:
        """Keep a repeated unanswered decision editable without another model call."""
        replies = {
            m.reply_to_message_id: m.body
            for m in history
            if m.message_kind == MessageKind.CLARIFICATION_ANSWER
        }
        unresolved = {
            question_key(m.body)
            for m in history
            if m.message_kind == MessageKind.CLARIFICATION_QUESTION
            and m.id in replies
            and not substantive_answer(replies[m.id])
        }
        for question in questions:
            answer = answers.get(question.id)
            if (
                question.is_required is not False
                and answer
                and not answer.artifact_ids
                and not substantive_answer(ClarificationService._answer_body(answer))
                and question_key(question.body) in unresolved
            ):
                raise BadRequestError(
                    "Please answer this unresolved question or attach evidence. "
                    f"{question.body}"
                )

    @staticmethod
    def _validate_answer_set(
        questions: list[Message],
        answers: list[ClarificationAnswerItem],
        *,
        already_answered: frozenset[UUID] = frozenset(),
    ) -> dict[UUID, ClarificationAnswerItem]:
        """Require each mandatory answer and validate any optional responses."""
        question_ids = {question.id for question in questions}
        required_ids = {
            question.id for question in questions if question.is_required is not False
        }
        supplied_ids = [answer.question_id for answer in answers]
        if any(count > 1 for count in Counter(supplied_ids).values()):
            raise BadRequestError("Each question may be answered once per submission.")
        if not required_ids.issubset(set(supplied_ids) | already_answered) or not set(
            supplied_ids
        ).issubset(question_ids):
            raise BadRequestError("Answer all required questions in the current batch.")
        artifact_ids = [
            artifact_id for answer in answers for artifact_id in answer.artifact_ids
        ]
        if len(artifact_ids) != len(set(artifact_ids)):
            raise BadRequestError("Each answer artifact may be linked once.")
        by_id = {answer.question_id: answer for answer in answers}
        for question in questions:
            if question.id in by_id:
                ClarificationService._validate_answer(question, by_id[question.id])
        return by_id

    @staticmethod
    def _validate_answer(
        question: Message,
        answer: ClarificationAnswerItem,
    ) -> None:
        """Check that one answer follows its question's allowed answer mode."""
        mode = QuestionAnswerMode(question.question_answer_mode)
        if len(answer.selected_answers) != len(set(answer.selected_answers)):
            raise BadRequestError("Selected answers may not be repeated.")
        if answer.selected_answers:
            if mode is QuestionAnswerMode.FREE_TEXT:
                raise BadRequestError("This question requires a written answer.")
            if (
                mode is QuestionAnswerMode.SINGLE_CHOICE
                and len(answer.selected_answers) != 1
            ):
                raise BadRequestError("Select one answer for this question.")
            suggestions = set(
                ClarificationService._lines(question.suggested_answers_text)
            )
            if not set(answer.selected_answers).issubset(suggestions):
                raise BadRequestError("Select a listed answer or provide your own.")

    @staticmethod
    async def _load_answer_artifacts(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        answers: list[ClarificationAnswerItem],
    ) -> list[Artifact]:
        """Lock and return valid, unlinked source documents attached to answers."""
        artifact_ids = [
            artifact_id for answer in answers for artifact_id in answer.artifact_ids
        ]
        if not artifact_ids:
            return []
        artifacts = list(
            (
                await session.scalars(
                    select(Artifact)
                    .where(
                        Artifact.id.in_(artifact_ids),
                        Artifact.system_id == system_id,
                        Artifact.introduced_in_version_id == version_id,
                        Artifact.kind == "source_document",
                    )
                    .with_for_update()
                )
            ).all()
        )
        if len(artifacts) != len(artifact_ids):
            raise NotFoundError("Answer artifact not found.")
        if any(artifact.origin_message_id is not None for artifact in artifacts):
            raise ConflictError(
                "An answer artifact is already linked to another message."
            )
        return artifacts

    @staticmethod
    def _answer_body(answer: ClarificationAnswerItem) -> str:
        """Convert the selected answer mechanism into stored message text."""
        if answer.not_sure:
            return "Not sure"
        if answer.selected_answers:
            return "\n".join(answer.selected_answers)
        if answer.custom_answer is not None:
            return answer.custom_answer
        return "Answer provided in attached document."

    @staticmethod
    async def _fail_provider(
        session: AsyncSession,
        handle: ExecutionHandle,
        exc: BaseException,
    ) -> None:
        """Record provider failure and re-raise it through the safe public contract."""
        if isinstance(exc, ProviderUnavailableError):
            exc.validation_input_hash = handle.input_hash
        error_code = (
            exc.error_code
            if isinstance(exc, ProviderUnavailableError)
            else "provider_unavailable"
        )
        await ClarificationService._fail_execution(
            session,
            handle,
            error_code=error_code,
            result_summary=validation_summary(exc)
            or "Clarification generation failed.",
        )
        if isinstance(exc, asyncio.CancelledError):
            raise exc
        if isinstance(exc, ProviderUnavailableError):
            raise exc
        if isinstance(exc, Exception):
            raise ProviderUnavailableError("provider_unavailable") from None
        raise exc

    @staticmethod
    async def _fail_execution(
        session: AsyncSession,
        handle: ExecutionHandle,
        *,
        error_code: str,
        result_summary: str,
    ) -> None:
        """Shield failure persistence so cancellation cannot leave execution running."""
        await asyncio.shield(
            ExecutionService.fail(
                session,
                handle,
                error_code=error_code,
                result_summary=result_summary,
            )
        )

    @staticmethod
    def _require_open_context(
        current_stage: str,
        conversation: Conversation,
    ) -> None:
        """Reject clarification outside an open Context-stage conversation."""
        if (
            LifecycleStage(current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Clarification is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Clarification requires an open conversation.")

    @staticmethod
    def _audit(
        principal: CurrentPrincipal,
        system_id: UUID,
        subject_id: UUID,
        event_type: str,
        correlation_id: UUID,
    ) -> AuditEvent:
        """Build one clarification audit event."""
        return AuditEvent(
            workspace_id=principal.workspace_id,
            system_id=system_id,
            user_id=principal.user_id,
            event_type=event_type,
            subject_type="clarification_batch",
            subject_id=subject_id,
            correlation_id=correlation_id,
        )

    @staticmethod
    def _source_responses(items: tuple[SourceUse, ...]) -> list[SourceUseResponse]:
        """Convert source-use records into API responses."""
        return [
            SourceUseResponse(
                artifact_id=item.artifact_id,
                filename=item.filename,
                reason=item.reason,
            )
            for item in items
        ]

    @staticmethod
    def _message_response(
        message: Message,
        artifact_ids: list[UUID],
    ) -> MessageResponse:
        """Convert a stored message into a response with its attached artifacts."""
        return MessageResponse.model_validate(message).model_copy(
            update={"artifact_ids": artifact_ids},
        )

    @staticmethod
    def _lines(value: str | None) -> list[str]:
        """Split newline text into a list, returning empty for missing text."""
        return value.splitlines() if value else []
