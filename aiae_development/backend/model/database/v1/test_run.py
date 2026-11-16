"""Automated, security, regression, and UAT runs.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class TestRun(Base):
    """Track a validation run for an exact candidate, version, and environment.

    Attributes:
        id: Unique identifier for this record.
        system_version_id: Identifier of the related system version.
        execution_id: Identifier of the related execution.
        candidate_id: Identifier of the related candidate.
        run_kind: Kind of validation performed.
        environment_key: Environment in which validation ran.
        dataset_artifact_id: Identifier of the related dataset artifact.
        evidence_artifact_id: Identifier of the related evidence artifact.
        status: Current lifecycle state of the record.
        started_at: Timestamp when processing started.
        completed_at: Timestamp when processing completed.
    """

    __tablename__ = "test_runs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_version_id = Column(
        GUID(),
        ForeignKey(
            "system_versions.id",
            name="fk_test_runs_system_version_id_system_versions",
        ),
        nullable=False,
    )
    execution_id = Column(
        GUID(),
        ForeignKey("executions.id", name="fk_test_runs_execution_id_executions"),
        nullable=False,
    )
    candidate_id = Column(GUID(), ForeignKey("delivery_candidates.id"), nullable=True)
    run_kind = Column(String(24), nullable=False)
    environment_key = Column(String(40), nullable=False)
    dataset_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_test_runs_dataset_artifact_id_artifacts",
        ),
        nullable=True,
    )
    evidence_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_test_runs_evidence_artifact_id_artifacts",
        ),
        nullable=True,
    )
    status = Column(String(24), nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("id", "system_version_id", name="uq_test_runs_id_version"),
        ForeignKeyConstraint(
            ["candidate_id", "system_version_id"],
            ["delivery_candidates.id", "delivery_candidates.system_version_id"],
            name="fk_test_runs_candidate_version",
        ),
        ForeignKeyConstraint(
            ["execution_id", "system_version_id"],
            ["executions.id", "executions.system_version_id"],
            name="fk_test_runs_execution_version",
        ),
        Index(
            "ix_test_runs_version_status",
            "system_version_id",
            "status",
        ),
        Index("ix_test_runs_execution_id", "execution_id"),
        Index("ix_test_runs_candidate_status", "candidate_id", "status"),
        CheckConstraint(
            "status IN ('queued','running','passed','failed','blocked','accepted')",
            name="ck_test_runs_status",
        ),
        CheckConstraint(
            "completed_at IS NULL OR completed_at >= started_at",
            name="ck_test_runs_time",
        ),
    )
