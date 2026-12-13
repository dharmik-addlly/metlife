"""Personal in-app deliveries and a transactional workflow notification outbox."""

import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class Notification(Base):
    """One saved event delivery with its recipient's read and action state."""

    __tablename__ = "notifications"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=True)
    user_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    actor_id = Column(GUID(), ForeignKey("users.id"), nullable=True)
    event_key = Column(String(64), nullable=False)
    kind = Column(String(32), nullable=False)
    title = Column(String(240), nullable=False)
    details = Column(
        JSON(), nullable=False, default=dict, server_default=text("'{}'::json")
    )
    section = Column(String(80), nullable=True)
    subject_id = Column(GUID(), nullable=True)
    section_revision = Column(Integer(), nullable=True)
    href = Column(String(500), nullable=True)
    requires_action = Column(Boolean(), nullable=False, default=False)
    state = Column(String(20), nullable=False, default="active")
    occurred_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    read_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "user_id",
            "event_key",
            name="uq_notifications_recipient_event",
        ),
        Index(
            "ix_notifications_recipient_time",
            "workspace_id",
            "user_id",
            "occurred_at",
            "id",
        ),
        CheckConstraint(
            "state IN ('active', 'resolved', 'superseded')",
            name="ck_notifications_state",
        ),
        CheckConstraint(
            "kind IN ('approval_required','changes_requested',"
            "'human_input_required','workflow_attention','assignment_changed')",
            name="ck_notifications_kind",
        ),
    )


class NotificationOutbox(Base):
    """A transactional event awaiting projection into recipient notifications."""

    __tablename__ = "notification_outbox"
    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    workspace_id = Column(GUID(), ForeignKey("workspaces.id"), nullable=False)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=True)
    event_type = Column(String(40), nullable=False)
    subject_id = Column(GUID(), nullable=False)
    payload = Column(JSON(), nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        Index("ix_notification_outbox_pending", "processed_at", "created_at"),
    )
