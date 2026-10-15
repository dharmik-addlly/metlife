"""Grounded, advisory-only responses for an open Context conversation."""

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.ai.contracts import AIMessage, AIProvider, AIRequest, AIResult
from core.v1.ai.prompts import build_context_chat_instruction
from core.v1.ai.schemas import GroundedChatOutput
from core.v1.services.context.execution_service import ExecutionService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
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
_AGENT_KEY = "context_chat_agent"
_STEP_KEY = "context.chat"
_MISSING_EVIDENCE_MESSAGE = (
    "This information is unavailable in the current Context evidence."
)


class ContextChatService:
    @staticmethod
    async def respond(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        request: ContextResponseGenerateRequest,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
    ) -> MessageResponse:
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
        messages = await ContextChatService._load_history(session, conversation_id)
        human_turn = ContextChatService._latest_unanswered_human_comment(messages)
        source_builder = SourceContextBuilder()
        source_context = await source_builder.build(
            session,
            principal,
            system_id,
            conversation.system_version_id,
            storage,
            request.artifact_ids,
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
            source_selection_text=ContextChatService._selection_text(
                request.artifact_ids
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            correlation_id=correlation_id,
        )
        try:
            result = await provider.generate(
                ContextChatService._provider_request(source_context, messages)
            )
            output = ContextChatService._chat_output(result)
            response_body = ContextChatService._response_body(
                output,
                source_context,
                messages,
            )
            if len(response_body) > MAX_MESSAGE_BODY_LENGTH:
                raise ProviderUnavailableError("provider_invalid_response")
        except ProviderUnavailableError as exc:
            await ExecutionService.fail(
                session,
                handle,
                error_code=exc.error_code,
                result_summary="Context chat response failed.",
            )
            raise
        except Exception:
            await ExecutionService.fail(
                session,
                handle,
                error_code="provider_unavailable",
                result_summary="Context chat response failed.",
            )
            raise ProviderUnavailableError("provider_unavailable") from None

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
            current_messages = await ContextChatService._load_history(
                session,
                conversation_id,
            )
            current_hash = InputFingerprint.build_from_state(
                conversation.system_version_id,
                current_source_state.state_hash,
                current_source_state.selected_artifact_ids,
                current_messages,
            )
            if current_hash != input_hash:
                raise ConflictError(
                    "Context chat inputs changed during generation. Please try again."
                )
            current_human_turn = ContextChatService._latest_unanswered_human_comment(
                current_messages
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
            await ExecutionService.fail(
                session,
                handle,
                error_code="stale_input",
                result_summary=(
                    "Context chat response rejected because inputs changed."
                ),
            )
            raise
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _load_history(
        session: AsyncSession,
        conversation_id: UUID,
    ) -> list[Message]:
        recent = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.sequence_no.desc(), Message.id.desc())
                    .limit(gemini_config.GEMINI_HISTORY_MESSAGE_LIMIT)
                )
            ).all()
        )
        recent.reverse()
        return recent

    @staticmethod
    def _latest_unanswered_human_comment(messages: list[Message]) -> Message:
        if not messages:
            raise ConflictError("AIAE needs a new human comment before responding.")
        latest = messages[-1]
        if (
            MessageSenderType(latest.sender_type) is not MessageSenderType.USER
            or MessageKind(latest.message_kind) is not MessageKind.COMMENT
        ):
            raise ConflictError("AIAE needs a new human comment before responding.")
        return latest

    @staticmethod
    def _provider_request(
        source_context: SourceContext,
        messages: list[Message],
    ) -> AIRequest:
        return AIRequest(
            system_instruction=build_context_chat_instruction(),
            messages=tuple(
                AIMessage(
                    role=(
                        "assistant"
                        if MessageSenderType(message.sender_type)
                        is MessageSenderType.AGENT
                        else "user"
                    ),
                    text=message.body,
                )
                for message in messages
            ),
            sources=source_context.sources,
            response_schema=GroundedChatOutput,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=gemini_config.GEMINI_CONTEXT_CHAT_PROMPT_VERSION,
            max_output_tokens=gemini_config.GEMINI_MAX_OUTPUT_TOKENS,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

    @staticmethod
    def _chat_output(result: AIResult) -> GroundedChatOutput:
        if not isinstance(result.output, GroundedChatOutput):
            raise ProviderUnavailableError("provider_invalid_response")
        if len(result.output.answer) > MAX_MESSAGE_BODY_LENGTH:
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output

    @staticmethod
    def _response_body(
        output: GroundedChatOutput,
        source_context: SourceContext,
        messages: list[Message],
    ) -> str:
        has_formal_evidence = any(
            MessageKind(message.message_kind)
            in {MessageKind.CLARIFICATION_ANSWER, MessageKind.UNDERSTANDING}
            for message in messages[:-1]
        )
        if not source_context.sources and not has_formal_evidence:
            return _MISSING_EVIDENCE_MESSAGE

        body = output.answer.strip()
        citations = ContextChatService._canonical_citations(
            output.source_references,
            source_context,
        )
        if source_context.sources and not citations:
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
                    matched.append(f"[{canonical}]")
                    seen.add(source.artifact_id)
                    break
        return matched

    @staticmethod
    def _selection_text(artifact_ids: list[UUID] | None) -> str | None:
        if artifact_ids is None:
            return None
        return "\n".join(str(artifact_id) for artifact_id in artifact_ids)

    @staticmethod
    def _require_open_context(
        current_stage: str,
        conversation: Conversation,
    ) -> None:
        if (
            LifecycleStage(current_stage) is not LifecycleStage.CONTEXT
            or LifecycleStage(conversation.stage_key) is not LifecycleStage.CONTEXT
        ):
            raise ConflictError("Side chat is available only in Context.")
        if ConversationStatus(conversation.status) is not ConversationStatus.OPEN:
            raise ConflictError("Side chat requires an open conversation.")
