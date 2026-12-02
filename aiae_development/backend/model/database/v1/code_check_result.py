"""Command-level build evidence for code runs.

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
        sequence: Monotonic ordering number within the parent run.
        check_profile: Named validation profile used for the check.
        command_text: Exact validation command executed.
        exit_code: Process exit code returned by the command.
        status: Current lifecycle state of the record.
        started_at: Timestamp when processing started.
        completed_at: Timestamp when processing completed.
        details: Bounded output, duration, truncation flag, and checked file paths.
    """

    __tablename__ = "code_check_results"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    check_profile = Column(String(80), nullable=False)
    command_text = Column(Text, nullable=False)
    exit_code = Column(Integer, nullable=True)
    status = Column(String(24), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    details = Column(JSON, nullable=False, default=dict)

    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_code_check_results_sequence"),
        Index("ix_code_check_results_run_status", "run_id", "status"),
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
