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
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class AgentRun(Base):
    """Track a durable agent command from submission through completion.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        conversation_id: Identifier of the related conversation.
        created_by_id: User who created the record.
        action: Agent workflow action requested by the caller.
        request_payload: Validated command payload stored for worker execution.
        request_hash: Hash of the canonical request input.
        idempotency_key: Caller key used to prevent duplicate submissions.
        status: Current lifecycle state of the record.
        current_stage: Current governed lifecycle stage.
        current_step: Current step within the active workflow stage.
        current_message: Latest safe progress message shown to the caller.
        event_sequence: Last allocated event sequence number.
        attempt_count: Number of processing attempts made.
        lease_owner: Worker currently holding the processing lease.
        lease_expires_at: Time when another worker may reclaim the run.
        correlation_id: Identifier joining records from one request or workflow.
        error_code: Safe terminal error code, when the operation failed.
        cancel_requested_at: Timestamp when cancellation was requested.
        created_at: Timestamp when the record was created.
        updated_at: Timestamp when the record was last updated.
        started_at: Timestamp when processing started.
        completed_at: Timestamp when processing completed.
    """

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
        Index(
            "ix_agent_runs_claim_queue",
            "updated_at",
            "created_at",
            "id",
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index(
            "ix_agent_runs_abandoned_cancel",
            "lease_expires_at",
            "updated_at",
            "created_at",
            "id",
            postgresql_where=text(
                "status = 'running' AND cancel_requested_at IS NOT NULL"
            ),
        ),
        Index(
            "ix_agent_runs_prior_work",
            "system_id",
            "system_version_id",
            "status",
            "lease_expires_at",
            postgresql_where=text(
                "action <> 'chat' AND status IN ('queued', 'running')"
            ),
        ),
        Index(
            "ix_agent_runs_chat_predecessor",
            "system_id",
            "conversation_id",
            "created_at",
            "id",
            postgresql_where=text(
                "action = 'chat' AND status IN ('queued', 'running')"
            ),
        ),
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

    @property
    def data_design_step(self) -> str | None:
        """Return the requested step, even when the run advances to the next one."""
        step = self.request_payload.get("step")
        return step if isinstance(step, str) else None


class AgentRunEvent(Base):
    """Record one sequenced agent-run event for durable progress replay.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        sequence: Monotonic ordering number within the parent run.
        event_type: Stable type of the emitted event.
        payload: Structured event data safe for durable replay.
        correlation_id: Identifier joining records from one request or workflow.
        created_at: Timestamp when the record was created.
    """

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
