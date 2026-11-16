"""Expected-versus-actual results for approved test scenarios.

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
    Text,
)

from model.database.v1.base import GUID, Base


class TestResult(Base):
    """Record the expected and actual outcome for one approved scenario.

    Attributes:
        id: Unique identifier for this record.
        test_run_id: Identifier of the related test run.
        system_version_id: Identifier of the related system version.
        scenario_work_item_id: Identifier of the related scenario work item.
        status: Current lifecycle state of the record.
        expected_summary: Expected scenario outcome.
        actual_summary: Observed scenario outcome.
        evidence_artifact_id: Identifier of the related evidence artifact.
        executed_at: Timestamp when the scenario was executed.
    """

    __tablename__ = "test_results"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    test_run_id = Column(
        GUID(),
        ForeignKey("test_runs.id", name="fk_test_results_test_run_id_test_runs"),
        nullable=False,
    )
    system_version_id = Column(GUID(), ForeignKey("system_versions.id"), nullable=False)
    scenario_work_item_id = Column(
        GUID(),
        ForeignKey(
            "work_items.id",
            name="fk_test_results_scenario_work_item_id_work_items",
        ),
        nullable=False,
    )
    status = Column(String(24), nullable=False)
    expected_summary = Column(Text, nullable=False)
    actual_summary = Column(Text, nullable=True)
    evidence_artifact_id = Column(
        GUID(),
        ForeignKey(
            "artifacts.id",
            name="fk_test_results_evidence_artifact_id_artifacts",
        ),
        nullable=True,
    )
    executed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(
            ["test_run_id", "system_version_id"],
            ["test_runs.id", "test_runs.system_version_id"],
            name="fk_test_results_run_version",
        ),
        ForeignKeyConstraint(
            ["scenario_work_item_id", "system_version_id"],
            ["work_items.id", "work_items.system_version_id"],
            name="fk_test_results_scenario_version",
        ),
        Index("ix_test_results_run_status", "test_run_id", "status"),
        Index("ix_test_results_scenario_id", "scenario_work_item_id"),
        CheckConstraint(
            "status IN ('passed','failed','blocked','not_run')",
            name="ck_test_results_status",
        ),
    )
