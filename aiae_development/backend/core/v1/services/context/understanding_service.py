"""Generate source-linked, immutable Context Understanding documents.

The service combines approved source evidence and authoritative clarification answers
into a structured Understanding document. It validates freshness, renders citations,
stages the artifact and records failures without leaving partial state.
"""

import asyncio
import logging
from dataclasses import dataclass, replace
from datetime import datetime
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
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceUse,
)
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
    StagedGeneratedArtifact,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import (
    GeneratedDocumentResponse,
    SourceUseResponse,
    UnderstandingGenerateRequest,
)
from model.api.v1.conversation import MessageResponse
from model.database.v1 import Approval, AuditEvent, Conversation, Execution, Message
from utils.v1.constant import EVENT_UNDERSTANDING_CREATED
from utils.v1.enum import (
    ApprovalStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError

_RUN_TYPE = "context_understanding"
_AGENT_KEY = "understanding_agent"
_STEP_KEY = "context.understanding"
_INVALID_RESPONSE_ATTEMPTS = 3

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GroundingRecord:
    """Store one ordered conversation record used as model grounding."""

    id: UUID
    sequence_no: int
    body: str
    sender_type: MessageSenderType


@dataclass(frozen=True, slots=True)
class _ClarificationState:
    """Identify the current clarification execution and its questions."""

    execution: Execution
    question_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class GroundingState:
    """Group ordered grounding records with authoritative answer messages."""

    records: tuple[GroundingRecord, ...]
    answers: tuple[Message, ...]


class UnderstandingService:
    """Generate immutable, source-linked Understanding documents."""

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
        """Generate and persist an Understanding from current governed evidence."""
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
            defer_content=True,
            progress=progress,
            progress_stage="understanding",
        )
        grounding = await UnderstandingService.load_grounding(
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
            source_selection_text=ExecutionService.encode_source_selection(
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
                session=session,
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
            staged = await GeneratedArtifactService.stage_markdown(
                storage,
                markdown,
                session=session,
                handle=handle,
            )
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
            current_grounding = await UnderstandingService.load_grounding(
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
                Approval(
                    id=uuid4(),
                    approval_group_id=uuid4(),
                    system_id=system_id,
                    system_version_id=conversation.system_version_id,
                    gate_key="understanding",
                    subject_type="understanding",
                    subject_id=artifact.id,
                    evidence_artifact_id=artifact.id,
                    required_role_key=RoleKey.DATA_OWNER,
                    requested_by_id=principal.user_id,
                    subject_hash=staged.stored_object.checksum_sha256,
                    input_fingerprint=input_hash,
                    status=ApprovalStatus.PENDING,
                )
            )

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
        """Load the latest clarification batch and require all mandatory answers."""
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
        required_ids = {
            question.id for question in questions if question.is_required is not False
        }
        if not required_ids.issubset(answer.reply_to_message_id for answer in answers):
            raise ConflictError(
                "Complete the required clarification answers before Understanding."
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
        """Reject a clarification batch whose producing inputs have changed."""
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
            ExecutionService.decode_source_selection(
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
        """Rebuild the conversation history that produced a clarification batch."""
        return await ClarificationService.load_condensed_history(
            session,
            conversation_id,
            or_(
                Message.message_kind != MessageKind.UNDERSTANDING,
                Message.generated_by_execution_id.is_(None),
                Message.generated_by_execution_id.in_(
                    select(Execution.id).where(
                        Execution.started_at <= producing_execution.started_at
                    )
                ),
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

    @staticmethod
    async def load_grounding(
        session: AsyncSession,
        conversation_id: UUID,
        *,
        before: datetime | None = None,
    ) -> GroundingState:
        """Load authoritative formal answers and governed conversation records."""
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
                        Message.created_at <= before if before is not None else True,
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
            GroundingRecord(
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
            before=before,
        )
        records.extend(answer_records)
        return GroundingState(
            records=tuple(
                sorted(records, key=lambda item: (item.sequence_no, str(item.id)))
            ),
            answers=answers,
        )

    @staticmethod
    async def _load_authoritative_answers(
        session: AsyncSession,
        conversation_id: UUID,
        *,
        before: datetime | None = None,
    ) -> tuple[tuple[Message, ...], tuple[GroundingRecord, ...]]:
        """Load the latest answer to each clarification question."""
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
                Message.created_at <= before if before is not None else True,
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
        grounding: tuple[GroundingRecord, ...],
        candidate: str | None = None,
    ) -> AIRequest:
        """Build a bounded provider request from sources and grounding records."""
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
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        return AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.UNDERSTANDING),
            messages=tuple(messages),
            sources=source_context.sources,
            response_schema=UnderstandingOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_UNDERSTANDING_PROMPT_VERSION,
            max_output_tokens=None,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    async def _generate_markdown(
        provider: AIProvider,
        prepared_sources: SourceContext,
        authoritative_sources: SourceContext,
        grounding: tuple[GroundingRecord, ...],
        answers: tuple[Message, ...],
        progress: ProgressReporter | None = None,
    ) -> tuple[AIResult, str]:
        """Draft, review, and render a valid Understanding document."""
        report_progress(
            progress,
            stage="understanding",
            step="drafting",
            message="Building a clear understanding of your request",
        )
        request = UnderstandingService._provider_request(prepared_sources, grounding)
        _, candidate = await UnderstandingService._request_markdown(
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
        reviewed = UnderstandingService._understanding_output(review_result)
        markdown = UnderstandingService._render_markdown(
            reviewed, authoritative_sources, answers
        )
        return review_result, markdown

    @staticmethod
    async def _request_markdown(
        provider: AIProvider,
        request: AIRequest,
        authoritative_sources: SourceContext,
        answers: tuple[Message, ...],
    ) -> tuple[AIResult, str]:
        """Request one Understanding and retry malformed structured output."""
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
                request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=(
                                "Return schema-valid sections and statements. "
                                "Cite only exact "
                                "supplied source IDs or filename | ID, or "
                                "Conversation answer | ID. "
                                "Supported claims and conflicts need "
                                "evidence references. "
                                "Uncertain definitions are gaps, not conflicts. "
                                "A conflict "
                                "must describe the two incompatible evidenced claims. "
                                "Valid source references: "
                                + "; ".join(
                                    str(source.artifact_id)
                                    for source in authoritative_sources.sources
                                )
                            ),
                        ),
                    ),
                )
        raise AssertionError("unreachable")

    @staticmethod
    def _understanding_output(result: AIResult) -> UnderstandingOutput:
        """Return structured Understanding output or reject the response."""
        if not isinstance(result.output, UnderstandingOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _render_markdown(
        output: UnderstandingOutput,
        source_context: SourceContext,
        answers: tuple[Message, ...],
    ) -> str:
        """Render structured Understanding sections as Markdown."""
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
        return markdown

    @staticmethod
    def _render_statement(
        statement: UnderstandingStatementOutput,
        source_context: SourceContext,
        answers: tuple[Message, ...],
    ) -> str:
        """Render one classified statement with canonical citations."""
        citations = UnderstandingService._canonical_references(
            statement.source_references,
            source_context,
            answers,
        )
        if statement.classification == "supported" and not citations:
            raise ProviderUnavailableError("provider_invalid_response")
        if statement.classification == "conflict" and not citations:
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
        """Normalize and deduplicate document and answer references."""
        candidates: dict[str, str] = {}
        filenames: dict[str, list[str]] = {}
        for source in source_context.sources:
            canonical = f"{source.display_name} | {source.artifact_id}"
            for accepted in (
                str(source.artifact_id),
                canonical,
                f"{source.artifact_id} | {source.display_name}",
            ):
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
            normalized = normalized.removeprefix("artifact_id: ").strip()
            match = candidates.get(normalized)
            if match is None:
                filename_matches = filenames.get(normalized, [])
                if len(filename_matches) == 1:
                    match = filename_matches[0]
            if match is None:
                raise ProviderUnavailableError("provider_invalid_response")
            if match not in seen:
                canonicalized.append(markdown_reference(match))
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
        """Discard staged output and persist a terminal execution failure."""
        try:
            await session.rollback()
        except BaseException:
            logger.exception("Understanding persistence rollback failed.")
        try:
            await asyncio.shield(
                GeneratedArtifactService.discard(session, storage, staged)
            )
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
    def _answer_record(answer: Message, question_body: str) -> GroundingRecord:
        """Combine a clarification question and answer into a grounding record."""
        return GroundingRecord(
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
        """Record provider failure and expose only the safe public error."""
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
        """Persist execution failure even when the request is cancelled."""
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
        """Require an open conversation in the Context stage."""
        if (
            LifecycleStage(current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Understanding is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Understanding requires an open conversation.")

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
