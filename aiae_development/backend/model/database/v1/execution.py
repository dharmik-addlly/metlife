"""Auditable root, agent, and workflow-step executions."""

import uuid

from sqlalchemy import CHAR, Column, DateTime, ForeignKey, Index, Integer, String, Text

from model.database.v1.base import GUID, Base, _utcnow


class Execution(Base):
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
    correlation_id = Column(GUID(), nullable=False, default=uuid.uuid4)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_executions_correlation_id", "correlation_id"),
        Index("ix_executions_thread_checkpoint", "thread_id", "checkpoint_id"),
        Index(
            "ix_executions_version_status",
            "system_version_id",
            "status",
        ),
        Index("ix_executions_parent_execution_id", "parent_execution_id"),
    )
