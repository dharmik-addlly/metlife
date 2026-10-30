"""Command-level build evidence linked to governed test runs and requirements.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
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
    """Store one code check result record in the regional database."""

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
    """Store one code check requirement record in the regional database."""

    __tablename__ = "code_check_requirements"

    check_result_id = Column(
        GUID(), ForeignKey("code_check_results.id"), primary_key=True
    )
    work_item_id = Column(GUID(), ForeignKey("work_items.id"), primary_key=True)
