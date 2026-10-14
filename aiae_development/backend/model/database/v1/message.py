"""Ordered user, agent, and system conversation messages."""

import uuid

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class Message(Base):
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
    sender_type = Column(String(20), nullable=False)
    sequence_no = Column(Integer, nullable=False)
    body = Column(Text, nullable=False)
    message_kind = Column(String(24), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sequence_no",
            name="uq_messages_conversation_sequence",
        ),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )
