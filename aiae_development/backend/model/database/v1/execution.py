"""Auditable root, agent, and workflow-step executions.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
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
    event,
)
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Mapper

from model.database.v1.base import GUID, Base, _utcnow


class Execution(Base):
    """Record one auditable model or workflow execution and its evidence.

    Attributes:
        id: Unique identifier for this record.
        parent_execution_id: Identifier of the related parent execution.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        run_type: Type of model or workflow execution.
        agent_key: Agent responsible for the execution.
        step_key: Workflow step represented by the execution.
        status: Current lifecycle state of the record.
        input_artifact_id: Identifier of the related input artifact.
        output_artifact_id: Identifier of the related output artifact.
        result_summary: Safe human-readable outcome summary.
        input_hash: Hash of the exact approved input content.
        source_selection_text: Serialized exact source-artifact selection.
        output_hash: Hash of the provider or workflow output.
        thread_id: Conversation or workflow thread identifier.
        checkpoint_id: Durable resume checkpoint identifier.
        provider_key: External provider used for the execution.
        model_name: Provider model used for generation.
        prompt_version: Version of the prompt contract used.
        input_token_count: Provider-reported input token usage.
        output_token_count: Provider-reported output token usage.
        latency_ms: Observed provider latency in milliseconds.
        error_code: Safe terminal error code, when the operation failed.
        state_version: Optimistic lifecycle revision of the record.
        retry_count: Number of retries already consumed.
        last_verified_step: Most recent workflow step verified as durable.
        last_verified_at: Timestamp of the most recent verification.
        correlation_id: Identifier joining records from one request or workflow.
        started_at: Timestamp when processing started.
        completed_at: Timestamp when processing completed.
    """

    __tablename__ = "executions"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    parent_execution_id = Column(
        GUID(),
        ForeignKey(
            "executions.id",
            name="fk_executions_parent_execution_id_executions",
        ),
        nullable=True,
    )
    system_id = Column(
        GUID(),
        ForeignKey("systems.id", name="fk_executions_system_id_systems"),
        nullable=False,
    )
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_executions_system_version_id_system_versions",
        ),
        nullable=False,
    )
    run_type = Column(String(40), nullable=False)
    agent_key = Column(String(80), nullable=True)
    step_key = Column(String(100), nullable=True)
    status = Column(String(24), nullable=False)
    input_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_executions_input_artifact_id_artifacts",
        ),
        nullable=True,
    )
    output_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_executions_output_artifact_id_artifacts",
        ),
        nullable=True,
    )
    result_summary = Column(Text, nullable=True)
    input_hash = Column(CHAR(64), nullable=True)
    source_selection_text = Column(Text, nullable=True)
    output_hash = Column(CHAR(64), nullable=True)
    thread_id = Column(String(128), nullable=True)
    checkpoint_id = Column(String(128), nullable=True)
    provider_key = Column(String(60), nullable=True)
    model_name = Column(String(120), nullable=True)
    prompt_version = Column(String(80), nullable=True)
    input_token_count = Column(Integer, nullable=True)
    output_token_count = Column(Integer, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    error_code = Column(String(80), nullable=True)
    state_version = Column(Integer, nullable=False, default=0)
    retry_count = Column(Integer, nullable=False, default=0)
    last_verified_step = Column(String(100), nullable=True)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    correlation_id = Column(GUID(), nullable=False, default=uuid.uuid4)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_executions_id_system"),
        UniqueConstraint("id", "system_version_id", name="uq_executions_id_version"),
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_executions_version_system",
        ),
        ForeignKeyConstraint(
            ["input_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_executions_input_artifact_system",
        ),
        ForeignKeyConstraint(
            ["output_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_executions_output_artifact_system",
        ),
        Index("ix_executions_correlation_id", "correlation_id"),
        Index("ix_executions_thread_checkpoint", "thread_id", "checkpoint_id"),
        Index(
            "ix_executions_version_status",
            "system_version_id",
            "status",
        ),
        Index("ix_executions_parent_execution_id", "parent_execution_id"),
        Index("ix_executions_status_started", "status", "started_at"),
        CheckConstraint(
            "status IN "
            "('queued','running','waiting_human','waiting_access','blocked','paused',"
            "'succeeded','completed','failed','cancelled')",
            name="ck_executions_status",
        ),
        CheckConstraint("state_version >= 0", name="ck_executions_state_version"),
        CheckConstraint("retry_count >= 0", name="ck_executions_retry_count"),
        CheckConstraint(
            "input_token_count IS NULL OR input_token_count >= 0",
            name="ck_executions_input_tokens",
        ),
        CheckConstraint(
            "output_token_count IS NULL OR output_token_count >= 0",
            name="ck_executions_output_tokens",
        ),
        CheckConstraint(
            "latency_ms IS NULL OR latency_ms >= 0", name="ck_executions_latency"
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at",
            name="ck_executions_time",
        ),
    )


@event.listens_for(Execution, "before_insert")
def _set_execution_start_time(
    _mapper: Mapper[Execution],
    _connection: Connection,
    execution: Execution,
) -> None:
    """Set insert-time starts before a supplied completion timestamp."""
    if execution.started_at is None:
        execution.started_at = execution.completed_at or _utcnow()
