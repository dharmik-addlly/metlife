"""Automated, security, regression, and UAT runs."""

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, String

from model.database.v1.base import GUID, Base, _utcnow


class TestRun(Base):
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
        Index(
            "ix_test_runs_version_status",
            "system_version_id",
            "status",
        ),
        Index("ix_test_runs_execution_id", "execution_id"),
    )
