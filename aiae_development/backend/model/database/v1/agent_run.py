"""Durable asynchronous runs for Context and Requirements agent commands.

Run rows hold queue ownership and current status while append-only event rows provide
replayable progress without placing document content in the database or graph state.
"""

import uuid

from sqlalchemy import (
    CHAR,
    JSON,
    CheckConstraint,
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


class AgentRun(Base):
    """Store one durable command submitted to an agent workflow worker."""

    __tablename__ = "agent_runs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    system_version_id = Column(GUID(), ForeignKey("system_versions.id"), nullable=False)
    conversation_id = Column(GUID(), ForeignKey("conversations.id"), nullable=True)
    created_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    action = Column(String(48), nullable=False)
    request_payload = Column(JSON, nullable=False)
    request_hash = Column(CHAR(64), nullable=False)
    idempotency_key = Column(CHAR(64), nullable=True)
    status = Column(String(24), nullable=False)
    current_stage = Column(String(48), nullable=True)
    current_step = Column(String(64), nullable=True)
    current_message = Column(Text, nullable=True)
    event_sequence = Column(Integer, nullable=False, default=0)
    attempt_count = Column(Integer, nullable=False, default=0)
    lease_owner = Column(String(128), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    correlation_id = Column(GUID(), nullable=False)
    error_code = Column(String(80), nullable=True)
    cancel_requested_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_agent_runs_id_system"),
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_agent_runs_version_system",
        ),
        UniqueConstraint(
            "system_id",
            "created_by_id",
            "idempotency_key",
            name="uq_agent_runs_system_actor_idempotency",
        ),
        Index("ix_agent_runs_system_created", "system_id", "created_at"),
        Index("ix_agent_runs_claim", "status", "lease_expires_at", "created_at"),
        CheckConstraint("length(request_hash) = 64", name="ck_agent_runs_request_hash"),
        CheckConstraint(
            "idempotency_key IS NULL OR length(idempotency_key) = 64",
            name="ck_agent_runs_idempotency_key",
        ),
        CheckConstraint(
            "status IN ('queued','running','waiting_human','completed','failed',"
            "'cancelled')",
            name="ck_agent_runs_status",
        ),
        CheckConstraint("event_sequence >= 0", name="ck_agent_runs_event_sequence"),
        CheckConstraint("attempt_count >= 0", name="ck_agent_runs_attempt_count"),
        CheckConstraint(
            "completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
            name="ck_agent_runs_time",
        ),
    )


class AgentRunEvent(Base):
    """Store one immutable, ordered event emitted by a durable agent run."""

    __tablename__ = "agent_run_events"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("agent_runs.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    event_type = Column(String(64), nullable=False)
    payload = Column(JSON, nullable=False)
    correlation_id = Column(GUID(), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_agent_run_events_sequence"),
        Index("ix_agent_run_events_run_created", "run_id", "created_at"),
        CheckConstraint("sequence >= 1", name="ck_agent_run_events_sequence"),
    )
