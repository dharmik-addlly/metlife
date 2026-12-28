"""Resolve source-bound clarification and conversation evidence for Context.

Use the saved inputs to validate the current clarification batch, build the
Context Package, and verify archived evidence without regenerating it.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from config.v1.metiq_config import gemini_config
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.input_fingerprint import (
    FingerprintMessage,
    InputFingerprint,
)
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.lifecycle.execution_service import ExecutionService
from model.database.v1 import Approval, Artifact, Conversation, Execution, Message
from utils.v1.enum import ApprovalStatus, MessageKind, MessageSenderType
from utils.v1.errors import ConflictError


@dataclass(frozen=True, slots=True)
class GroundingRecord:
    """Store one ordered conversation record used as model grounding."""

    id: UUID
    sequence_no: int
    body: str
    sender_type: MessageSenderType
    answered_question: str | None = None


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


@dataclass(frozen=True, slots=True)
class UnderstandingState:
    """Pair the latest Understanding message with its successful execution."""

    message: Message
    execution: Execution
    artifact: Artifact


class ContextEvidence:
    """Load current evidence without generating an artifact."""

    @staticmethod
    async def load_current_clarification(
        session: AsyncSession,
        conversation: Conversation,
        *,
        required: bool = True,
    ) -> _ClarificationState | None:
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
            if not required:
                return None
            raise ConflictError(
                "Complete the current clarification questions before drafting Context."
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
            if not required:
                return None
            raise ConflictError(
                "Complete the required clarification answers before drafting Context."
            )
        return _ClarificationState(
            execution=execution,
            question_ids=question_ids,
        )

    @staticmethod
    async def require_current_batch(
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
        history = await ContextEvidence._load_batch_producing_history(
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
    async def revision_note(
        session: AsyncSession, conversation: Conversation, artifact_id: UUID
    ) -> UUID:
        """Bind retries and immediate revisions to the same recorded review decision."""
        note_id = await session.scalar(
            select(Message.id)
            .join(Approval, Approval.comment == Message.body)
            .where(
                Approval.system_id == conversation.system_id,
                Approval.system_version_id == conversation.system_version_id,
                Approval.gate_key == "context",
                Approval.subject_type == "context_package",
                Approval.subject_id == artifact_id,
                Approval.status == ApprovalStatus.CHANGES_REQUESTED,
                Message.conversation_id == conversation.id,
                Message.sender_id == Approval.approver_id,
                Message.sender_type == MessageSenderType.USER,
                Message.message_kind == MessageKind.COMMENT,
            )
            .order_by(Approval.decided_at.desc(), Message.sequence_no.desc())
            .limit(1)
        )
        if note_id is None:
            raise ConflictError(
                "The request for changes to this Context is unavailable."
            )
        return note_id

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
        ) = await ContextEvidence._load_authoritative_answers(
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
                ContextEvidence._answer_record(answer, question_body)
                for answer, question_body in rows
            ),
        )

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
            answered_question=question_body,
        )

    @staticmethod
    async def load_archived_understanding(
        session: AsyncSession,
        conversation: Conversation,
        *,
        before: datetime | None = None,
    ) -> UnderstandingState:
        """Load the latest immutable Understanding and its successful execution."""
        row = (
            await session.execute(
                select(Message, Execution, Artifact)
                .join(Execution, Execution.id == Message.generated_by_execution_id)
                .join(Artifact, Artifact.id == Execution.output_artifact_id)
                .where(
                    Message.conversation_id == conversation.id,
                    Message.created_at <= before if before is not None else True,
                    Message.message_kind == MessageKind.UNDERSTANDING,
                    Execution.system_id == conversation.system_id,
                    Execution.system_version_id == conversation.system_version_id,
                    Execution.thread_id == str(conversation.id),
                    Execution.run_type == "context_understanding",
                    Execution.status == "succeeded",
                    Artifact.system_id == conversation.system_id,
                    Artifact.introduced_in_version_id == conversation.system_version_id,
                    Artifact.kind == "understanding",
                )
                .order_by(Message.sequence_no.desc(), Message.id.desc())
                .limit(1)
            )
        ).one_or_none()
        if row is None:
            raise ConflictError("Archived Understanding evidence is missing.")
        state = UnderstandingState(*row)
        if state.execution.checkpoint_id != str(state.message.id):
            raise ConflictError("The current Understanding evidence is incomplete.")
        return state

    @staticmethod
    async def require_archived_understanding_fingerprint(
        session: AsyncSession,
        conversation: Conversation,
        understanding: UnderstandingState,
        grounding: Iterable[FingerprintMessage],
    ) -> None:
        """Reject an Understanding whose evidence no longer matches its execution."""
        sources = await SourceContextBuilder().load_fingerprint_state(
            session,
            conversation.system_id,
            conversation.system_version_id,
            ExecutionService.decode_source_selection(
                understanding.execution.source_selection_text
            ),
        )
        current_hash = InputFingerprint.build_from_state(
            conversation.system_version_id,
            sources.state_hash,
            sources.selected_artifact_ids,
            grounding,
        )
        if current_hash != understanding.execution.input_hash:
            raise ConflictError(
                "Archived Understanding no longer matches its saved evidence."
            )
