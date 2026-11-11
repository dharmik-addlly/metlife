"""Idempotent external operations and their reconciliation evidence.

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
    text,
)

from model.database.v1.base import GUID, Base, _utcnow


class ExecutionOperation(Base):
    """Track an idempotent external operation and its reconciliation evidence.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        execution_id: Identifier of the related execution.
        integration_id: Identifier of the related integration.
        operation_key: Idempotency key for the external operation.
        operation_type: Kind of external side effect performed.
        tool_key: Tool invoked, when the operation is a tool call.
        tool_status: Original tool-reported outcome, separate from operation state.
        started_at: Time the external tool started work.
        completed_at: Time the external tool finished work.
        request_hash: Hash of the canonical request input.
        response_hash: Hash of the external response, when available.
        expected_revision: External revision expected before mutation.
        external_reference: Provider reference for the affected resource.
        status: Current lifecycle state of the record.
        reconciliation_state: Whether the external effect has been verified.
        attempt_count: Number of processing attempts made.
        last_verified_at: Timestamp of the most recent verification.
        evidence_artifact_id: Identifier of the related evidence artifact.
        created_at: Timestamp when the record was created.
        updated_at: Timestamp when the record was last updated.
    """

    __tablename__ = "execution_operations"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    execution_id = Column(GUID(), ForeignKey("executions.id"), nullable=False)
    integration_id = Column(GUID(), ForeignKey("integrations.id"), nullable=True)
    operation_key = Column(String(160), nullable=False)
    operation_type = Column(String(100), nullable=False)
    tool_key = Column(String(80), nullable=True)
    tool_status = Column(String(24), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    request_hash = Column(CHAR(64), nullable=False)
    response_hash = Column(CHAR(64), nullable=True)
    expected_revision = Column(String(160), nullable=True)
    external_reference = Column(Text, nullable=True)
    status = Column(String(24), nullable=False)
    reconciliation_state = Column(String(24), nullable=False, default="pending")
    attempt_count = Column(Integer, nullable=False, default=0)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    evidence_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        ForeignKeyConstraint(
            ["execution_id", "system_id"],
            ["executions.id", "executions.system_id"],
            name="fk_execution_operations_execution_system",
        ),
        ForeignKeyConstraint(
            ["integration_id", "system_id"],
            ["integrations.id", "integrations.system_id"],
            name="fk_execution_operations_integration_system",
        ),
        ForeignKeyConstraint(
            ["evidence_artifact_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_execution_operations_evidence_artifact_system",
        ),
        UniqueConstraint(
            "execution_id", "operation_key", name="uq_execution_operations_key"
        ),
        CheckConstraint(
            "attempt_count >= 0", name="ck_execution_operations_attempt_count"
        ),
        CheckConstraint(
            "length(request_hash) = 64 AND "
            "(response_hash IS NULL OR length(response_hash) = 64)",
            name="ck_execution_operations_hashes",
        ),
        CheckConstraint(
            "status IN "
            "('reserved','running','uncertain','succeeded','failed','cancelled')",
            name="ck_execution_operations_status",
        ),
        CheckConstraint(
            "reconciliation_state IN ('pending','verified','conflict','not_required')",
            name="ck_execution_operations_reconciliation",
        ),
        CheckConstraint(
            "updated_at >= created_at", name="ck_execution_operations_time"
        ),
        CheckConstraint(
            "completed_at IS NULL OR "
            "(started_at IS NOT NULL AND completed_at >= started_at)",
            name="ck_execution_operations_tool_time",
        ),
        Index("ix_execution_operations_status_updated", "status", "updated_at"),
        Index("ix_execution_operations_external_reference", "external_reference"),
        Index(
            "ix_execution_operations_reconcile",
            "updated_at",
            postgresql_where=text(
                "status = 'uncertain' OR reconciliation_state = 'pending'"
            ),
        ),
    )
