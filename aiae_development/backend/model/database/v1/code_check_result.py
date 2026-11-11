"""Command-level build evidence linked to governed test runs and requirements.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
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


class CodeCheckResult(Base):
    """Capture one ordered validation command and its code-run result.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        test_run_id: Identifier of the related test run.
        sequence: Monotonic ordering number within the parent run.
        check_profile: Named validation profile used for the check.
        command_text: Exact validation command executed.
        tool_version: Version of the validation tool.
        exit_code: Process exit code returned by the command.
        status: Current lifecycle state of the record.
        log_artifact_id: Identifier of the related log artifact.
        started_at: Timestamp when processing started.
        completed_at: Timestamp when processing completed.
        details: Bounded output, duration, truncation flag, and checked file paths.
    """

    __tablename__ = "code_check_results"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    test_run_id = Column(GUID(), ForeignKey("test_runs.id"), nullable=True)
    sequence = Column(Integer, nullable=False)
    check_profile = Column(String(80), nullable=False)
    command_text = Column(Text, nullable=False)
    tool_version = Column(String(120), nullable=True)
    exit_code = Column(Integer, nullable=True)
    status = Column(String(24), nullable=False)
    log_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    details = Column(JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_code_check_results_sequence"),
        Index("ix_code_check_results_run_status", "run_id", "status"),
        Index("ix_code_check_results_test_run_id", "test_run_id"),
        CheckConstraint("sequence >= 1", name="ck_code_check_results_sequence"),
        CheckConstraint(
            "status IN ('running','passed','failed','timeout','not_run','cancelled')",
            name="ck_code_check_results_status",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at",
            name="ck_code_check_results_time",
        ),
    )


class CodeCheckRequirement(Base):
    """Link a code-check result to a requirement it verifies.

    Attributes:
        check_result_id: Identifier of the related check result.
        work_item_id: Identifier of the related work item.
    """

    __tablename__ = "code_check_requirements"

    check_result_id = Column(
        GUID(), ForeignKey("code_check_results.id"), primary_key=True
    )
    work_item_id = Column(GUID(), ForeignKey("work_items.id"), primary_key=True)
