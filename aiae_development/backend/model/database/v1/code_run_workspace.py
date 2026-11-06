"""Isolated repository workspace allocated to a governed code run.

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
    String,
    Text,
    UniqueConstraint,
)

from model.database.v1.base import GUID, Base, _utcnow


class CodeRunWorkspace(Base):
    """Track the isolated repository worktree and cleanup state for a code run.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        integration_id: Identifier of the related integration.
        repository_ref: Stable reference to the source repository.
        worktree_path: Local isolated worktree path.
        branch_name: Temporary branch used by the code run.
        base_sha: Repository commit on which the run is based.
        candidate_sha: Repository commit produced by the code run.
        cleanup_state: Current worktree cleanup state.
        created_at: Timestamp when the record was created.
        cleaned_at: Timestamp when workspace cleanup completed.
    """

    __tablename__ = "code_run_workspaces"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    integration_id = Column(GUID(), ForeignKey("integrations.id"), nullable=True)
    repository_ref = Column(Text, nullable=False)
    worktree_path = Column(Text, nullable=False)
    branch_name = Column(String(240), nullable=True)
    base_sha = Column(String(40), nullable=False)
    candidate_sha = Column(String(40), nullable=True)
    cleanup_state = Column(String(24), nullable=False, default="retained")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    cleaned_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("run_id", name="uq_code_run_workspaces_run_id"),
        Index("ix_code_run_workspaces_cleanup_state", "cleanup_state"),
        CheckConstraint(
            "cleanup_state IN "
            "('retained','cleanup_pending','cleaned','cleanup_failed')",
            name="ck_code_run_workspaces_cleanup_state",
        ),
        CheckConstraint(
            "cleanup_state <> 'cleaned' OR cleaned_at IS NOT NULL",
            name="ck_code_run_workspaces_cleaned_at",
        ),
    )
