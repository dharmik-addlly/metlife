"""Grounded, advisory-only responses for an open Context conversation.

The service builds grounding from exact-version artifacts, formal answers and generated
Context documents. It records advisory responses with canonical citations while leaving
formal artifacts and approvals unchanged.
"""

import asyncio
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import func, select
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
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.prompt_budget import require_message_budget
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_references import markdown_reference
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ContextResponseGenerateRequest
from model.api.v1.conversation import MessageResponse
from model.database.v1 import AuditEvent, Conversation, Message
from utils.v1.constant import (
    EVENT_CONVERSATION_MESSAGE_CREATED,
    MAX_MESSAGE_BODY_LENGTH,
)
from utils.v1.enum import (
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError

_RUN_TYPE = "context_chat"
_AGENT_KEY = "clarification_agent"
_STEP_KEY = "context.chat"
_MISSING_EVIDENCE_MESSAGE = (
    "This information is unavailable in the current Context evidence."
)


@dataclass(frozen=True, slots=True)
class _GroundingRecord:
    """Store one ordered conversation record used to ground chat."""

    id: UUID
    sequence_no: int
    body: str
    sender_type: MessageSenderType


@dataclass(frozen=True, slots=True)
class _ChatGrounding:
    """Group conversation history and authoritative Context records."""

    latest_message: Message | None
    history: tuple[_GroundingRecord, ...]
    formal_answers: tuple[_GroundingRecord, ...]
    current_understanding: _GroundingRecord | None

    @property
    def records(self) -> tuple[_GroundingRecord, ...]:
        """Return all grounding records in conversation order."""
        combined = [*self.history, *self.formal_answers]
        if self.current_understanding is not None:
            combined.append(self.current_understanding)
        return tuple(
            sorted(
                combined,
                key=lambda item: (item.sequence_no, str(item.id)),
            )
        )

    @property
    def has_formal_records(self) -> bool:
        """Return whether formal answers or an Understanding are available."""
        return bool(self.formal_answers or self.current_understanding)


class ContextChatService:
    """Generate advisory chat responses grounded in current Context evidence."""

    @staticmethod
    async def respond(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request_message_id: UUID,
        request: ContextResponseGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
    ) -> MessageResponse:
        """Generate and save a response to the latest unanswered human comment."""
        scope = await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            conversation_id=conversation_id,
        )
        conversation = scope.conversation
        assert conversation is not None
        ContextChatService._require_open_context(
            scope.system.current_stage,
            conversation,
        )
        grounding = await ContextChatService._load_grounding(session, conversation_id)
        human_turn = ContextChatService._latest_unanswered_human_comment(
            grounding.latest_message
        )
        if human_turn.id != request_message_id:
            raise ConflictError(
                "Context chat inputs changed before generation. Please try again."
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
            progress_stage="context_chat",
        )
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
            prompt_version=gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            prepared_sources = await LargeSourceEvidence.prepare(
                source_context,
                provider,
                storage,
                purpose="context_chat",
                focus=human_turn.body,
                progress=progress,
                progress_stage="context_chat",
                session=session,
            )
            result = await provider.generate(
                ContextChatService._provider_request(prepared_sources, grounding)
            )
            output = ContextChatService._chat_output(result)
            response_body = ContextChatService._response_body(
                output,
                prepared_sources,
                grounding,
            )
            if len(response_body) > MAX_MESSAGE_BODY_LENGTH:
                raise ProviderUnavailableError("provider_invalid_response")
        except BaseException as exc:
            error_code = (
                exc.error_code
                if isinstance(exc, ProviderUnavailableError)
                else "provider_unavailable"
            )
            await ContextChatService._fail_execution(
                session,
                handle,
                error_code=error_code,
                result_summary="Context chat response failed.",
            )
            if isinstance(exc, asyncio.CancelledError):
                raise
            if isinstance(exc, ProviderUnavailableError):
                raise
            if isinstance(exc, Exception):
                raise ProviderUnavailableError("provider_unavailable") from None
            raise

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
            ContextChatService._require_open_context(
                locked_scope.system.current_stage,
                locked_conversation,
            )
            current_source_state = await source_builder.load_fingerprint_state(
                session,
                system_id,
                conversation.system_version_id,
                request.artifact_ids,
            )
            current_grounding = await ContextChatService._load_grounding(
                session,
                conversation_id,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_source_state.state_hash,
                current_source_state.selected_artifact_ids,
                current_grounding.records,
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Context chat inputs changed during generation. Please try again."
                )
            current_human_turn = ContextChatService._latest_unanswered_human_comment(
                current_grounding.latest_message
            )
            if current_human_turn.id != human_turn.id:
                raise ConflictError(
                    "Context chat inputs changed during generation. Please try again."
                )

            message = Message(
                id=uuid4(),
                conversation_id=conversation_id,
                sender_id=None,
                reply_to_message_id=human_turn.id,
                generated_by_execution_id=handle.id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=human_turn.sequence_no + 1,
                body=response_body,
                message_kind=MessageKind.AGENT_RESPONSE,
            )
            session.add(message)
            await ExecutionService.complete(
                session,
                handle,
                result,
                checkpoint_id=message.id,
                result_summary=(
                    f"Context chat response created; "
                    f"{len(source_context.sources_used)} sources used; "
                    f"{len(source_context.sources_skipped)} sources skipped."
                ),
            )
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=EVENT_CONVERSATION_MESSAGE_CREATED,
                    subject_type="message",
                    subject_id=message.id,
                    correlation_id=correlation_id,
                )
            )
            await session.flush()
            response = MessageResponse.model_validate(message).model_copy(
                update={"artifact_ids": []}
            )
            await session.commit()
            return response
        except ConflictError:
            await ContextChatService._fail_execution(
                session,
                handle,
                error_code="stale_input",
                result_summary=(
                    "Context chat response rejected because inputs changed."
                ),
            )
            raise
        except BaseException:
            await ContextChatService._fail_execution(
                session,
                handle,
                error_code="persistence_failed",
                result_summary="Context chat response could not be saved.",
            )
            raise

    @staticmethod
    async def _load_grounding(
        session: AsyncSession,
        conversation_id: UUID,
    ) -> _ChatGrounding:
        """Load recent chat, latest formal answers, and current Understanding."""
        latest_message = await session.scalar(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.sequence_no.desc(), Message.id.desc())
            .limit(1)
        )
        history_messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.message_kind.not_in(
                            (
                                MessageKind.CLARIFICATION_ANSWER,
                                MessageKind.UNDERSTANDING,
                            )
                        ),
                    )
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        history_messages.reverse()

        ranked_answers = (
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
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                Message.reply_to_message_id.is_not(None),
            )
            .subquery()
        )
        question = aliased(Message)
        answer_rows = (
            await session.execute(
                select(Message, question.body)
                .join(ranked_answers, ranked_answers.c.answer_id == Message.id)
                .join(question, question.id == Message.reply_to_message_id)
                .where(
                    ranked_answers.c.answer_rank == 1,
                    question.conversation_id == conversation_id,
                    question.message_kind == MessageKind.CLARIFICATION_QUESTION,
                )
                .order_by(Message.sequence_no, Message.id)
            )
        ).all()
        understanding = await session.scalar(
            select(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.message_kind == MessageKind.UNDERSTANDING,
            )
            .order_by(Message.sequence_no.desc(), Message.id.desc())
            .limit(1)
        )
        return _ChatGrounding(
            latest_message=latest_message,
            history=tuple(
                ContextChatService._history_record(message)
                for message in history_messages
            ),
            formal_answers=tuple(
                ContextChatService._formal_answer_record(answer, question_body)
                for answer, question_body in answer_rows
            ),
            current_understanding=(
                ContextChatService._understanding_record(understanding)
                if understanding is not None
                else None
            ),
        )

    @staticmethod
    def _latest_unanswered_human_comment(message: Message | None) -> Message:
        """Require the latest message to be an unanswered human comment."""
        if message is None:
            raise ConflictError("AIAE needs a new human comment before responding.")
        if (
            MessageSenderType(message.sender_type) is not MessageSenderType.USER
            or MessageKind(message.message_kind) is not MessageKind.COMMENT
        ):
            raise ConflictError("AIAE needs a new human comment before responding.")
        return message

    @staticmethod
    def _provider_request(
        source_context: SourceContext,
        grounding: _ChatGrounding,
    ) -> AIRequest:
        """Build a bounded provider request from sources and grounding records."""
        messages = tuple(
            AIMessage(
                role=(
                    "assistant"
                    if MessageSenderType(message.sender_type) is MessageSenderType.AGENT
                    else "user"
                ),
                text=message.body,
            )
            for message in grounding.records
        )
        require_message_budget(messages, gemini_config.GEMINI_MAX_GROUNDING_BYTES)
        return AIRequest(
            system_instruction=load_agent_prompt(AgentPromptName.CONTEXT_CHAT),
            messages=messages,
            sources=source_context.sources,
            response_schema=GroundedChatOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            max_output_tokens=gemini_config.GEMINI_MAX_OUTPUT_TOKENS,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    def _chat_output(result: AIResult) -> GroundedChatOutput:
        """Return valid structured chat output within the message size limit."""
        if not isinstance(result.output, GroundedChatOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        if len(result.output.answer) > MAX_MESSAGE_BODY_LENGTH:
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _response_body(
        output: GroundedChatOutput,
        source_context: SourceContext,
        grounding: _ChatGrounding,
    ) -> str:
        """Render a grounded answer or the standard missing-evidence response."""
        if output.evidence_basis == "none":
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "formal_records" and not (
            grounding.has_formal_records
        ):
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "documents" and not source_context.sources:
            return _MISSING_EVIDENCE_MESSAGE
        if output.evidence_basis == "mixed" and not (
            source_context.sources and grounding.has_formal_records
        ):
            return _MISSING_EVIDENCE_MESSAGE

        body = output.answer.strip()
        citations = ContextChatService._canonical_citations(
            output.source_references,
            source_context,
        )
        if output.evidence_basis in {"documents", "mixed"} and not citations:
            return _MISSING_EVIDENCE_MESSAGE
        missing_citations = [citation for citation in citations if citation not in body]
        if missing_citations:
            body = f"{body}\n\nSources: {' '.join(missing_citations)}"
        return body

    @staticmethod
    def _canonical_citations(
        references: list[str],
        source_context: SourceContext,
    ) -> list[str]:
        """Match provider references to selected sources and format citations."""
        matched: list[str] = []
        seen: set[UUID] = set()
        for reference in references:
            normalized = reference.strip().strip("[]").casefold()
            for source in source_context.sources:
                canonical = f"{source.display_name} | {source.artifact_id}"
                accepted = {
                    source.display_name.casefold(),
                    str(source.artifact_id).casefold(),
                    canonical.casefold(),
                }
                if normalized in accepted and source.artifact_id not in seen:
                    matched.append(markdown_reference(canonical))
                    seen.add(source.artifact_id)
                    break
        return matched

    @staticmethod
    def _history_record(message: Message) -> _GroundingRecord:
        """Convert a conversation message into a grounding record."""
        return _GroundingRecord(
            id=message.id,
            sequence_no=message.sequence_no,
            body=message.body,
            sender_type=MessageSenderType(message.sender_type),
        )

    @staticmethod
    def _formal_answer_record(
        answer: Message,
        question_body: str,
    ) -> _GroundingRecord:
        """Combine a clarification question and answer into one grounding record."""
        return _GroundingRecord(
            id=answer.id,
            sequence_no=answer.sequence_no,
            body=(
                "Formal clarification answer\n"
                f"Question: {question_body}\n"
                f"Answer: {answer.body}"
            ),
            sender_type=MessageSenderType.USER,
        )

    @staticmethod
    def _understanding_record(message: Message) -> _GroundingRecord:
        """Label the latest Understanding as an assistant grounding record."""
        return _GroundingRecord(
            id=message.id,
            sequence_no=message.sequence_no,
            body=f"Current Understanding\n{message.body}",
            sender_type=MessageSenderType.AGENT,
        )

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
            raise ConflictError("Side chat is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Side chat requires an open conversation.")
