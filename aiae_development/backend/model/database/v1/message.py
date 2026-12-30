"""Ordered user, agent, and system conversation messages.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class Message(Base):
    """Store one ordered conversation message with provenance and answer metadata.

    Attributes:
        id: Unique identifier for this record.
        conversation_id: Identifier of the related conversation.
        sender_id: Identifier of the related sender.
        reply_to_message_id: Earlier message to which this message replies.
        generated_by_execution_id: Execution that generated this message.
        sender_type: Whether the sender is a user, agent, or system.
        sequence_no: Monotonic message position within the conversation.
        body: Persisted message text.
        message_kind: Semantic type of the message.
        question_batch_id: Identifier grouping clarification questions together.
        question_topic: Normalized topic addressed by a clarification question.
        question_reason: Why the clarification question is necessary.
        question_answer_mode: Allowed mechanism for answering the question.
        question_source_references_text: Newline-delimited evidence references for
            the question.
        suggested_answers_text: Newline-delimited suggested answer choices.
        recommended_answer: Optional proposed choice, separate from a saved reply.
        is_required: Whether the clarification question must be answered.
        answer_not_sure: Explicit uncertainty selection, null for legacy rows.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "messages"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    conversation_id = Column(
        GUID(),
        ForeignKey(
            "conversations.id",
            name="fk_messages_conversation_id_conversations",
        ),
        nullable=False,
    )
    sender_id = Column(
        GUID(),
        ForeignKey("users.id", name="fk_messages_sender_id_users"),
        nullable=True,
    )
    reply_to_message_id = Column(
        GUID(),
        ForeignKey(
            "messages.id",
            name="fk_messages_reply_to_message_id_messages",
        ),
        nullable=True,
    )
    generated_by_execution_id = Column(
        GUID(),
        ForeignKey(
            "executions.id",
            name="fk_messages_generated_by_execution_id_executions",
            use_alter=True,
        ),
        nullable=True,
    )
    sender_type = Column(String(20), nullable=False)
    sequence_no = Column(Integer, nullable=False)
    body = Column(Text, nullable=False)
    review_answer_body = Column(Text, nullable=True)
    message_kind = Column(String(24), nullable=False)
    question_batch_id = Column(GUID(), nullable=True)
    question_topic = Column(String(100), nullable=True)
    question_reason = Column(Text, nullable=True)
    question_answer_mode = Column(String(24), nullable=True)
    question_source_references_text = Column(Text, nullable=True)
    suggested_answers_text = Column(Text, nullable=True)
    recommended_answer = Column(Text, nullable=True)
    is_required = Column(Boolean, nullable=True)
    answer_not_sure = Column(Boolean, nullable=True)
    requirement_change = Column(JSON, nullable=True)
    revision_scope = Column(JSON, nullable=True)
    stage_change = Column(JSON, nullable=True)
    change_run_id = Column(
        GUID(), ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("id", "conversation_id", name="uq_messages_id_conversation"),
        ForeignKeyConstraint(
            ["reply_to_message_id", "conversation_id"],
            ["messages.id", "messages.conversation_id"],
            name="fk_messages_reply_conversation",
        ),
        UniqueConstraint(
            "conversation_id",
            "sequence_no",
            name="uq_messages_conversation_sequence",
        ),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
        Index("ix_messages_reply_to_message_id", "reply_to_message_id"),
        Index(
            "ix_messages_generated_by_execution_id",
            "generated_by_execution_id",
        ),
        Index(
            "ix_messages_conversation_question_batch",
            "conversation_id",
            "question_batch_id",
        ),
    )
