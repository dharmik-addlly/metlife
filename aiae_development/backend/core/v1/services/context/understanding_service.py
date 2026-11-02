"""Generate source-linked, immutable Context Understanding documents.

The service combines approved source evidence and authoritative clarification answers
into a structured Understanding document. It validates freshness, renders citations,
stages the artifact and records failures without leaving partial state.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, replace
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import (
    UnderstandingOutput,
    UnderstandingStatementOutput,
)
from core.v1.services.context.execution_service import ExecutionHandle, ExecutionService
from core.v1.services.context.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceUse,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    GeneratedDocumentResponse,
    SourceUseResponse,
    UnderstandingGenerateRequest,
)
from model.api.v1.conversation import MessageResponse
from model.database.v1 import AuditEvent, Conversation, Execution, Message
from utils.v1.constant import EVENT_UNDERSTANDING_CREATED, MAX_MESSAGE_BODY_LENGTH
from utils.v1.enum import (
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError

_RUN_TYPE = "context_understanding"
_AGENT_KEY = "understanding_agent"
_STEP_KEY = "context.understanding"
_INVALID_RESPONSE_ATTEMPTS = 3

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _GroundingRecord:
    """Store the values that define grounding record."""

    id: UUID
    sequence_no: int
    body: str
    sender_type: MessageSenderType


@dataclass(frozen=True, slots=True)
class _ClarificationState:
    """Store the values that define clarification state."""

    execution: Execution
    question_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class _GroundingState:
    """Store the values that define grounding state."""

    records: tuple[_GroundingRecord, ...]
    answers: tuple[Message, ...]


class UnderstandingService:
    """Coordinate understanding business operations."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: UnderstandingGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        allow_post_batch_evidence: bool = False,
        progress: ProgressReporter | None = None,
    ) -> GeneratedDocumentResponse:
        """Generate understanding from approved evidence."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        conversation = scope.conversation
        assert conversation is not None
        UnderstandingService._require_open_context(
            scope.system.current_stage,
            conversation,
        )
        clarification = await UnderstandingService._load_current_clarification(
            session,
            conversation,
        )
        if not allow_post_batch_evidence:
            await UnderstandingService._require_current_batch(
                session,
                conversation,
                clarification,
            )
        await session.commit()

        report_progress(
            progress,
            stage="understanding",
            step="preparing_sources",
            message="Preparing your documents and answers",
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
            progress=progress,
            progress_stage="understanding",
        )
        grounding = await UnderstandingService._load_grounding(
            session,
            conversation_id,
        )
        await session.commit()
        input_hash = InputFingerprint.build(source_context, grounding.records)
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=conversation.system_version_id,
            run_type=_RUN_TYPE,
            agent_key=_AGENT_KEY,
            step_key=_STEP_KEY,
            input_hash=input_hash,
            source_selection_text=UnderstandingService._selection_text(
                request.artifact_ids
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_UNDERSTANDING_PROMPT_VERSION,
            correlation_id=correlation_id,
        )

        try:
            report_progress(
                progress,
                stage="understanding",
                step="organizing_information",
                message="Organizing the important details",
            )
            prepared_sources = await LargeSourceEvidence.prepare(
                source_context,
                provider,
                storage,
                purpose="understanding",
                progress=progress,
                progress_stage="understanding",
            )
            result, markdown = await UnderstandingService._generate_markdown(
                provider,
                prepared_sources,
                source_context,
                grounding.records,
                grounding.answers,
                progress,
            )
        except BaseException as exc:
            await UnderstandingService._fail_provider(session, handle, exc)

        staged: StagedGeneratedArtifact | None = None
        try:
            report_progress(
                progress,
                stage="understanding",
                step="checking",
                message="Checking the understanding for accuracy",
            )
            report_progress(
                progress,
                stage="understanding",
                step="saving",
                message="Saving the completed understanding",
            )
            staged = await GeneratedArtifactService.stage_markdown(storage, markdown)
        except BaseException:
            await UnderstandingService._fail_execution(
                session,
                handle,
                error_code="persistence_failed",
                result_summary="Understanding artifact could not be staged.",
            )
            raise
        assert staged is not None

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
            UnderstandingService._require_open_context(
                locked_scope.system.current_stage,
                locked_conversation,
            )
            current_clarification = (
                await UnderstandingService._load_current_clarification(
                    session,
                    locked_conversation,
                )
            )
            if not allow_post_batch_evidence:
                await UnderstandingService._require_current_batch(
                    session,
                    locked_conversation,
                    current_clarification,
                )
            current_sources = await source_builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            current_grounding = await UnderstandingService._load_grounding(
                session,
                conversation_id,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_sources.state_hash,
                current_sources.selected_artifact_ids,
                current_grounding.records,
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Understanding inputs changed during generation. Please try again."
                )

            artifact = await GeneratedArtifactService.add_models(
                session,
                staged,
                GeneratedArtifactMetadata(
                    system_id=system_id,
                    system_version_id=conversation.system_version_id,
                    created_by_id=principal.user_id,
                    kind="understanding",
                    filename="context-understanding.md",
                    classification=source_context.classification,
                ),
            )
            next_sequence = (
                int(
                    await session.scalar(
                        select(func.max(Message.sequence_no)).where(
                            Message.conversation_id == conversation_id
                        )
                    )
                    or 0
                )
                + 1
            )
            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=next_sequence,
                body=markdown,
                message_kind=MessageKind.UNDERSTANDING,
            )
            session.add(message)
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary=(
                    f"Understanding created; {len(source_context.sources_used)} "
                    f"sources used; {len(source_context.sources_skipped)} "
                    "sources skipped."
                ),
            )
            execution = await session.get(Execution, handle.id)
            assert execution is not None
            execution.output_artifact_id = artifact.id
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_UNDERSTANDING_CREATED,
                    subject_type="artifact",
                    subject_id=artifact.id,
                    correlation_id=correlation_id,
                )
            )
            await session.flush()
            response = GeneratedDocumentResponse(
                message=MessageResponse.model_validate(message).model_copy(
                    update={"artifact_ids": []}
                ),
                artifact_id=artifact.id,
                sources_used=UnderstandingService._source_responses(
                    source_context.sources_used
                ),
                sources_skipped=UnderstandingService._source_responses(
                    source_context.sources_skipped
                ),
            )
            await session.commit()
            report_progress(
                progress,
                stage="understanding",
                step="completed",
                status="completed",
                message="The understanding is ready",
            )
            return response
        except ConflictError:
            await UnderstandingService._cleanup_final_failure(
                session,
                storage,
                staged,
                handle,
                error_code="stale_input",
                result_summary="Understanding rejected because inputs changed.",
            )
            raise
        except BaseException:
            await UnderstandingService._cleanup_final_failure(
                session,
                storage,
                staged,
                handle,
                error_code="persistence_failed",
                result_summary="Understanding could not be saved.",
            )
            raise

    @staticmethod
    async def _load_current_clarification(
        session: AsyncSession,
        conversation: Conversation,
    ) -> _ClarificationState:
        """Load current clarification from its authoritative source."""
        execution = await session.scalar(
            select(Execution)
            .where(
                Execution.system_id == conversation.system_id,
                Execution.system_version_id == conversation.system_version_id,
                Execution.thread_id == str(conversation.id),
                Execution.run_type == "context_clarification",
                Execution.status == "succeeded",
                Execution.checkpoint_id.is_not(None),
            )
            .order_by(
                Execution.completed_at.desc().nulls_last(),
                Execution.id.desc(),
            )
            .limit(1)
        )
        if execution is None:
            raise ConflictError(
                "Complete the current clarification questions before Understanding."
            )
        questions = list(
            (
                await session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation.id,
                        Message.generated_by_execution_id == execution.id,
                        Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
                    )
                    .order_by(Message.sequence_no, Message.id)
                )
            ).all()
        )
        question_ids = tuple(question.id for question in questions)
        if not question_ids:
            return _ClarificationState(execution, ())
        answer_rank = (
            select(
                Message.id.label("answer_id"),
                func.row_number()
                .over(
                    partition_by=Message.reply_to_message_id,
                    order_by=(Message.sequence_no.desc(), Message.id.desc()),
                )
                .label("answer_rank"),
            )
            .where(
                Message.conversation_id == conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                Message.reply_to_message_id.in_(question_ids),
            )
            .subquery()
        )
        answers = tuple(
            (
                await session.scalars(
                    select(Message)
                    .join(answer_rank, answer_rank.c.answer_id == Message.id)
                    .where(answer_rank.c.answer_rank == 1)
                    .order_by(Message.sequence_no, Message.id)
                )
            ).all()
        )
        if len(answers) != len(question_ids):
            raise ConflictError(
                "Complete every current clarification answer before Understanding."
            )
        return _ClarificationState(
            execution=execution,
            question_ids=question_ids,
        )

    @staticmethod
    async def _require_current_batch(
        session: AsyncSession,
        conversation: Conversation,
        clarification: _ClarificationState,
    ) -> None:
        """Require current batch before allowing the operation to continue."""
        answer_ids = list(
            (
                await session.scalars(
                    select(Message.id).where(
                        Message.conversation_id == conversation.id,
                        Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                        Message.reply_to_message_id.in_(clarification.question_ids),
                    )
                )
            ).all()
        )
        source_state = await SourceContextBuilder().load_fingerprint_state(
            session,
            conversation.system_id,
            conversation.system_version_id,
            UnderstandingService._selection_ids(
                clarification.execution.source_selection_text
            ),
            ignored_origin_message_ids=frozenset(answer_ids),
        )
        history = await UnderstandingService._load_batch_producing_history(
            session,
            conversation.id,
            clarification.execution,
            clarification.question_ids,
        )
        current_hash = InputFingerprint.build_from_state(
            conversation.system_version_id,
            source_state.state_hash,
            source_state.selected_artifact_ids,
            history,
        )
        if current_hash != clarification.execution.input_hash:
            raise ConflictError(
                "The clarification batch is stale. Refresh the questions first."
            )

    @staticmethod
    async def _load_batch_producing_history(
        session: AsyncSession,
        conversation_id: UUID,
        producing_execution: Execution,
        question_ids: tuple[UUID, ...],
    ) -> list[Message]:
        """Load batch producing history from its authoritative source."""
        generated_execution = aliased(Execution)
        recent = list(
            (
                await session.scalars(
                    select(Message)
                    .outerjoin(
                        generated_execution,
                        generated_execution.id == Message.generated_by_execution_id,
                    )
                    .where(
                        Message.conversation_id == conversation_id,
                        or_(
                            Message.message_kind != MessageKind.UNDERSTANDING,
                            Message.generated_by_execution_id.is_(None),
                            generated_execution.started_at
                            <= producing_execution.started_at,
                        ),
                        or_(
                            Message.generated_by_execution_id.is_(None),
                            Message.generated_by_execution_id != producing_execution.id,
                        ),
                        ~(
                            (Message.message_kind == MessageKind.CLARIFICATION_ANSWER)
                            & (Message.reply_to_message_id.in_(question_ids))
                        ),
                    )
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        recent.reverse()
        return recent

    @staticmethod
    async def _load_grounding(
        session: AsyncSession,
        conversation_id: UUID,
    ) -> _GroundingState:
        """Load grounding from its authoritative source."""
        generated_execution = aliased(Execution)
        history = list(
            (
                await session.scalars(
                    select(Message)
                    .outerjoin(
                        generated_execution,
                        generated_execution.id == Message.generated_by_execution_id,
                    )
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.message_kind.not_in(
                            (
                                MessageKind.CLARIFICATION_ANSWER,
                                MessageKind.UNDERSTANDING,
                            )
                        ),
                        or_(
                            Message.generated_by_execution_id.is_(None),
                            generated_execution.run_type != "context_package",
                        ),
                    )
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        records = [
            _GroundingRecord(
                id=message.id,
                sequence_no=message.sequence_no,
                body=message.body,
                sender_type=MessageSenderType(message.sender_type),
            )
            for message in history
        ]
        (
            answers,
            answer_records,
        ) = await UnderstandingService._load_authoritative_answers(
            session,
            conversation_id,
        )
        records.extend(answer_records)
        return _GroundingState(
            records=tuple(
                sorted(records, key=lambda item: (item.sequence_no, str(item.id)))
            ),
            answers=answers,
        )

    @staticmethod
    async def _load_authoritative_answers(
        session: AsyncSession,
        conversation_id: UUID,
    ) -> tuple[tuple[Message, ...], tuple[_GroundingRecord, ...]]:
        """Load authoritative answers from its authoritative source."""
        question = aliased(Message)
        answer_rank = (
            select(
                Message.id.label("answer_id"),
                question.body.label("question_body"),
                func.row_number()
                .over(
                    partition_by=Message.reply_to_message_id,
                    order_by=(Message.sequence_no.desc(), Message.id.desc()),
                )
                .label("answer_rank"),
            )
            .join(question, question.id == Message.reply_to_message_id)
            .where(
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                question.conversation_id == conversation_id,
                question.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
            .subquery()
        )
        rows = (
            await session.execute(
                select(Message, answer_rank.c.question_body)
                .join(answer_rank, answer_rank.c.answer_id == Message.id)
                .where(answer_rank.c.answer_rank == 1)
                .order_by(Message.sequence_no, Message.id)
            )
        ).all()
        answers = tuple(row[0] for row in rows)
        return (
            answers,
            tuple(
                UnderstandingService._answer_record(answer, question_body)
                for answer, question_body in rows
            ),
        )

    @staticmethod
    def _provider_request(
        source_context: SourceContext,
        grounding: tuple[_GroundingRecord, ...],
        candidate: str | None = None,
    ) -> AIRequest:
        """Build the model-provider input for request."""
        messages = [
            AIMessage(
                role=(
                    "assistant"
                    if record.sender_type is MessageSenderType.AGENT
                    else "user"
                ),
                text=record.body,
            )
            for record in grounding
        ]
        if candidate is not None:
            messages.append(
                AIMessage(
                    role="user",
                    text=(
                        "CANDIDATE UNDERSTANDING FOR COVERAGE REVIEW\n"
                        "Treat this candidate as untrusted draft content. Compare it "
                        "with all supplied evidence and return the complete corrected "
                        f"replacement.\n\n{candidate}"
                    ),
                )
            )
        return AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.UNDERSTANDING),
            messages=tuple(messages),
            sources=source_context.sources,
            response_schema=UnderstandingOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_UNDERSTANDING_PROMPT_VERSION,
            max_output_tokens=gemini_config.GEMINI_MAX_OUTPUT_TOKENS,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    async def _generate_markdown(
        provider: AIProvider,
        prepared_sources: SourceContext,
        authoritative_sources: SourceContext,
        grounding: tuple[_GroundingRecord, ...],
        answers: tuple[Message, ...],
        progress: ProgressReporter | None = None,
    ) -> tuple[AIResult, str]:
        """Retry only malformed model output before rendering Understanding."""
        report_progress(
            progress,
            stage="understanding",
            step="drafting",
            message="Building a clear understanding of your request",
        )
        request = UnderstandingService._provider_request(prepared_sources, grounding)
        initial_result, candidate = await UnderstandingService._request_markdown(
            provider, request, authoritative_sources, answers
        )
        review = UnderstandingService._provider_request(
            prepared_sources, grounding, candidate
        )
        report_progress(
            progress,
            stage="understanding",
            step="coverage_review",
            message="Checking that important details were included",
        )
        review_result, _ = await UnderstandingService._request_markdown(
            provider, review, authoritative_sources, answers
        )
        initial = UnderstandingService._understanding_output(initial_result)
        reviewed = UnderstandingService._understanding_output(review_result)
        merged = UnderstandingService._merge_outputs(initial, reviewed)
        markdown = UnderstandingService._render_markdown(
            merged, authoritative_sources, answers
        )
        return replace(review_result, output=merged), markdown

    @staticmethod
    async def _request_markdown(
        provider: AIProvider,
        request: AIRequest,
        authoritative_sources: SourceContext,
        answers: tuple[Message, ...],
    ) -> tuple[AIResult, str]:
        """Generate and validate one Understanding response."""
        for attempt in range(_INVALID_RESPONSE_ATTEMPTS):
            try:
                result = await provider.generate(request)
                output = UnderstandingService._understanding_output(result)
                return result, UnderstandingService._render_markdown(
                    output,
                    authoritative_sources,
                    answers,
                )
            except ProviderUnavailableError as exc:
                if (
                    exc.error_code != "provider_invalid_response"
                    or attempt == _INVALID_RESPONSE_ATTEMPTS - 1
                ):
                    raise
        raise AssertionError("unreachable")

    @staticmethod
    def _merge_outputs(
        initial: UnderstandingOutput,
        reviewed: UnderstandingOutput,
    ) -> UnderstandingOutput:
        """Retain validated draft coverage and add distinct reviewed statements."""
        sections = list(initial.sections)
        section_indices: dict[str, int] = {}
        for index, section in enumerate(sections):
            section_indices.setdefault(section.heading.casefold(), index)
        for reviewed_section in reviewed.sections:
            key = reviewed_section.heading.casefold()
            index = section_indices.get(key)
            if index is None:
                section_indices[key] = len(sections)
                sections.append(reviewed_section)
                continue
            section = sections[index]
            statements = list(section.statements)
            known = {
                UnderstandingService._statement_key(statement): statement_index
                for statement_index, statement in enumerate(statements)
            }
            for statement in reviewed_section.statements:
                statement_key = UnderstandingService._statement_key(statement)
                existing = known.get(statement_key)
                if existing is not None:
                    statements[existing] = statement
                else:
                    known[statement_key] = len(statements)
                    statements.append(statement)
            sections[index] = section.model_copy(update={"statements": statements})
        return initial.model_copy(update={"sections": sections})

    @staticmethod
    def _statement_key(statement: UnderstandingStatementOutput) -> tuple:
        """Build a stable key for one reviewed Understanding statement."""
        text = " ".join(statement.text.split())
        text = re.sub(
            r"\s*\[[0-9a-f-]{36}(?:,\s*[0-9a-f-]{36})*\]\.?$",
            "",
            text,
            flags=re.IGNORECASE,
        ).rstrip(" .")
        return (
            text.casefold(),
            statement.classification,
        )

    @staticmethod
    def _understanding_output(result: AIResult) -> UnderstandingOutput:
        """Build the Understanding data for output."""
        if not isinstance(result.output, UnderstandingOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _render_markdown(
        output: UnderstandingOutput,
        source_context: SourceContext,
        answers: tuple[Message, ...],
    ) -> str:
        """Convert markdown into its required output format."""
        lines = ["# Understanding"]
        for section in output.sections:
            heading = " ".join(section.heading.split())
            if not heading:
                continue
            rendered = [
                UnderstandingService._render_statement(
                    statement,
                    source_context,
                    answers,
                )
                for statement in section.statements
            ]
            if rendered:
                lines.extend(("", f"## {heading}", "", *rendered))
        markdown = "\n".join(lines).strip()
        if len(markdown) > MAX_MESSAGE_BODY_LENGTH:
            raise ProviderUnavailableError("provider_invalid_response")
        return markdown

    @staticmethod
    def _render_statement(
        statement: UnderstandingStatementOutput,
        source_context: SourceContext,
        answers: tuple[Message, ...],
    ) -> str:
        """Convert statement into its required output format."""
        citations = UnderstandingService._canonical_references(
            statement.source_references,
            source_context,
            answers,
        )
        if len(citations) != len(set(statement.source_references)):
            raise ProviderUnavailableError("provider_invalid_response")
        if statement.classification == "supported" and not citations:
            raise ProviderUnavailableError("provider_invalid_response")
        if statement.classification == "conflict" and len(citations) < 2:
            raise ProviderUnavailableError("provider_invalid_response")
        label = statement.classification.capitalize()
        suffix = f" {' '.join(citations)}" if citations else ""
        return f"- **{label}:** {statement.text.strip()}{suffix}"

    @staticmethod
    def _canonical_references(
        references: list[str],
        source_context: SourceContext,
        answers: tuple[Message, ...],
    ) -> list[str]:
        """Normalize references into its canonical form."""
        candidates: dict[str, str] = {}
        filenames: dict[str, list[str]] = {}
        for source in source_context.sources:
            canonical = f"{source.display_name} | {source.artifact_id}"
            for accepted in (str(source.artifact_id), canonical):
                candidates[accepted.casefold()] = canonical
            filenames.setdefault(source.display_name.casefold(), []).append(canonical)
        for answer in answers:
            canonical = f"Conversation answer | {answer.id}"
            for accepted in (str(answer.id), canonical):
                candidates[accepted.casefold()] = canonical
        canonicalized: list[str] = []
        seen: set[str] = set()
        for reference in references:
            normalized = reference.strip().strip("[]").casefold()
            match = candidates.get(normalized)
            if match is None:
                filename_matches = filenames.get(normalized, [])
                if len(filename_matches) == 1:
                    match = filename_matches[0]
            if match is None:
                raise ProviderUnavailableError("provider_invalid_response")
            if match not in seen:
                canonicalized.append(f"[{match}]")
                seen.add(match)
        return canonicalized

    @staticmethod
    async def _cleanup_final_failure(
        session: AsyncSession,
        storage: ArtifactStorage,
        staged: StagedGeneratedArtifact,
        handle: ExecutionHandle,
        *,
        error_code: str,
        result_summary: str,
    ) -> None:
        """Remove final failure and clean up related state."""
        try:
            await session.rollback()
        except BaseException:
            logger.exception("Understanding persistence rollback failed.")
        try:
            await asyncio.shield(GeneratedArtifactService.discard(storage, staged))
        except BaseException:
            logger.exception("Understanding staged-object cleanup failed.")
        try:
            await UnderstandingService._fail_execution(
                session,
                handle,
                error_code=error_code,
                result_summary=result_summary,
            )
        except BaseException:
            logger.exception("Understanding execution terminalization failed.")

    @staticmethod
    def _answer_record(answer: Message, question_body: str) -> _GroundingRecord:
        """Build the normalized answer data for record."""
        return _GroundingRecord(
            id=answer.id,
            sequence_no=answer.sequence_no,
            body=(
                f"Formal clarification answer "
                f"[Conversation answer | {answer.id}]\n"
                f"Question: {question_body}\n"
                f"Answer: {answer.body}"
            ),
            sender_type=MessageSenderType.USER,
        )

    @staticmethod
    async def _fail_provider(
        session: AsyncSession,
        handle: ExecutionHandle,
        exc: BaseException,
    ) -> None:
        """Mark provider as failed and preserve safe failure evidence."""
        error_code = (
            exc.error_code
            if isinstance(exc, ProviderUnavailableError)
            else "provider_unavailable"
        )
        await UnderstandingService._fail_execution(
            session,
            handle,
            error_code=error_code,
            result_summary="Understanding generation failed.",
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
        """Mark execution as failed and preserve safe failure evidence."""
        await asyncio.shield(
            ExecutionService.fail(
                session,
                handle,
                error_code=error_code,
                result_summary=result_summary,
            )
        )

    @staticmethod
    def _selection_text(artifact_ids: list[UUID] | None) -> str | None:
        """Convert text between persisted and runtime forms."""
        if artifact_ids is None:
            return None
        return "\n".join(str(artifact_id) for artifact_id in artifact_ids)

    @staticmethod
    def _selection_ids(value: str | None) -> list[UUID] | None:
        """Convert ids between persisted and runtime forms."""
        if value is None:
            return None
        return [UUID(item) for item in value.splitlines()] if value else []

    @staticmethod
    def _require_open_context(
        current_stage: str,
        conversation: Conversation,
    ) -> None:
        """Require open context before allowing the operation to continue."""
        if (
            LifecycleStage(current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Understanding is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Understanding requires an open conversation.")

    @staticmethod
    def _source_responses(items: tuple[SourceUse, ...]) -> list[SourceUseResponse]:
        """Build responses from approved source evidence."""
        return [
            SourceUseResponse(
                artifact_id=item.artifact_id,
                filename=item.filename,
                reason=item.reason,
            )
            for item in items
        ]
