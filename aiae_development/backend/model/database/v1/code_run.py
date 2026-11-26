"""Durable, version-bound code change runs and their ordered evidence events.

This module defines persistent database records and relationships for one regional
AIAE deployment.
"""

import uuid

from sqlalchemy import (
    CHAR,
    JSON,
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
)

from model.database.v1.base import GUID, Base, _utcnow


class CodeRun(Base):
    """Track a governed code-change workflow bound to a version and repository.

    Attributes:
        id: Unique identifier for this record.
        system_id: Identifier of the related system.
        system_version_id: Identifier of the related system version.
        context_package_id: Identifier of the related context package.
        created_by_id: User who created the record.
        execution_id: Identifier of the related execution.
        repository_integration_id: Identifier of the related repository integration.
        operation: Operation requested from the tool or repository.
        repo_path: Configured path to the source repository.
        base_sha: Repository commit on which the run is based.
        context_fingerprint: Hash of governed context inputs for the code run.
        worktree_path: Local isolated worktree path.
        worktree_id: Stable identifier of the allocated workspace, including legacy IDs.
        worktree_created_at: Time the isolated workspace was allocated.
        branch_name: Temporary workspace branch.
        candidate_sha: Latest commit produced in this workspace.
        cleanup_state: Whether the workspace is retained, pending cleanup, or cleaned.
        cleaned_at: Time workspace cleanup completed.
        state: Current state of the code-change workflow.
        intent: Requested code-change objective.
        plan: Approved implementation plan.
        plan_hash: Hash of the exact implementation plan.
        plan_version: Revision number of the implementation plan.
        allowed_paths: Repository paths authorized for modification.
        check_commands: Approved local validation commands.
        event_sequence: Last allocated event sequence number.
        retry_budget: Remaining repair attempts allowed.
        state_version: Optimistic lifecycle revision of the record.
        idempotency_key: Caller key used to prevent duplicate submissions.
        created_at: Timestamp when the record was created.
        updated_at: Timestamp when the record was last updated.
    """

    __tablename__ = "code_runs"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    system_id = Column(GUID(), ForeignKey("systems.id"), nullable=False)
    system_version_id = Column(GUID(), ForeignKey("system_versions.id"), nullable=False)
    context_package_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=False)
    created_by_id = Column(GUID(), ForeignKey("users.id"), nullable=False)
    execution_id = Column(GUID(), ForeignKey("executions.id"), nullable=True)
    repository_integration_id = Column(
        GUID(), ForeignKey("integrations.id"), nullable=True
    )
    operation = Column(String(40), nullable=False, default="code_change")
    repo_path = Column(Text, nullable=False)
    base_sha = Column(String(40), nullable=False)
    context_fingerprint = Column(CHAR(64), nullable=True)
    worktree_path = Column(Text, nullable=True)
    worktree_id = Column(GUID(), nullable=True)
    worktree_created_at = Column(DateTime(timezone=True), nullable=True)
    branch_name = Column(String(240), nullable=True)
    candidate_sha = Column(String(64), nullable=True)
    cleanup_state = Column(String(24), nullable=True)
    cleaned_at = Column(DateTime(timezone=True), nullable=True)
    state = Column(String(32), nullable=False)
    intent = Column(Text, nullable=False)
    plan = Column(JSON, nullable=False)
    plan_hash = Column(String(64), nullable=False)
    plan_version = Column(Integer, nullable=False, default=1)
    allowed_paths = Column(JSON, nullable=False)
    check_commands = Column(JSON, nullable=False)
    event_sequence = Column(Integer, nullable=False, default=0)
    retry_budget = Column(Integer, nullable=False, default=2)
    state_version = Column(Integer, nullable=False, default=0)
    idempotency_key = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    __table_args__ = (
        UniqueConstraint("id", "system_id", name="uq_code_runs_id_system"),
        ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_code_runs_version_system",
        ),
        ForeignKeyConstraint(
            ["context_package_id", "system_id"],
            ["artifacts.id", "artifacts.system_id"],
            name="fk_code_runs_context_artifact_system",
        ),
        ForeignKeyConstraint(
            ["execution_id", "system_id"],
            ["executions.id", "executions.system_id"],
            name="fk_code_runs_execution_system",
        ),
        ForeignKeyConstraint(
            ["repository_integration_id", "system_id"],
            ["integrations.id", "integrations.system_id"],
            name="fk_code_runs_repository_integration_system",
        ),
        Index("ix_code_runs_system_version", "system_id", "system_version_id"),
        Index("ix_code_runs_execution_id", "execution_id"),
        Index("ix_code_runs_cleanup_state", "cleanup_state"),
        UniqueConstraint("worktree_id", name="uq_code_runs_worktree_id"),
        Index("ix_code_runs_system_state_updated", "system_id", "state", "updated_at"),
        UniqueConstraint(
            "system_id", "idempotency_key", name="uq_code_runs_system_idempotency"
        ),
        CheckConstraint("plan_version >= 1", name="ck_code_runs_plan_version"),
        CheckConstraint("retry_budget >= 0", name="ck_code_runs_retry_budget"),
        CheckConstraint("state_version >= 0", name="ck_code_runs_state_version"),
        CheckConstraint("event_sequence >= 0", name="ck_code_runs_event_sequence"),
        CheckConstraint(
            "cleanup_state IN "
            "('retained','cleanup_pending','cleaned','cleanup_failed')",
            name="ck_code_runs_cleanup_state",
        ),
        CheckConstraint(
            "cleanup_state <> 'cleaned' OR cleaned_at IS NOT NULL",
            name="ck_code_runs_cleaned_at",
        ),
        CheckConstraint(
            "(worktree_path IS NULL AND worktree_id IS NULL "
            "AND worktree_created_at IS NULL AND cleanup_state IS NULL "
            "AND branch_name IS NULL AND candidate_sha IS NULL AND cleaned_at IS NULL) "
            "OR (worktree_path IS NOT NULL AND worktree_id IS NOT NULL "
            "AND worktree_created_at IS NOT NULL AND cleanup_state IS NOT NULL)",
            name="ck_code_runs_worktree_complete",
        ),
        CheckConstraint("length(base_sha) IN (40, 64)", name="ck_code_runs_base_sha"),
        CheckConstraint("length(plan_hash) = 64", name="ck_code_runs_plan_hash"),
        CheckConstraint(
            "context_fingerprint IS NULL OR length(context_fingerprint) = 64",
            name="ck_code_runs_context_fingerprint",
        ),
        CheckConstraint(
            "state IN ('created','context_ready','planning','awaiting_plan_approval',"
            "'workspace_ready','coding','edits_ready','integrating','local_build',"
            "'repair_ready','repairing','review_ready','reviewing','needs_context',"
            "'awaiting_review_approval','awaiting_pr_ci','ready_for_pr_ci',"
            "'ready_for_sit','blocked','paused','stuck','failed','cancelled','completed')",
            name="ck_code_runs_state",
        ),
    )


class CodeRunEvent(Base):
    """Record one immutable, ordered lifecycle event for a code run.

    Attributes:
        id: Unique identifier for this record.
        run_id: Run to which this record belongs.
        sequence: Monotonic ordering number within the parent run.
        event_type: Stable type of the emitted event.
        payload: Structured event data safe for durable replay.
        payload_artifact_id: Identifier of the related payload artifact.
        causation_event_id: Identifier of the related causation event.
        actor_id: Identifier of the related actor.
        correlation_id: Identifier joining records from one request or workflow.
        created_at: Timestamp when the record was created.
    """

    __tablename__ = "code_run_events"

    id = Column(GUID(), primary_key=True, default=uuid.uuid4)
    run_id = Column(GUID(), ForeignKey("code_runs.id"), nullable=False)
    sequence = Column(Integer, nullable=False)
    event_type = Column(String(48), nullable=False)
    payload = Column(JSON, nullable=False)
    payload_artifact_id = Column(GUID(), ForeignKey("artifacts.id"), nullable=True)
    causation_event_id = Column(GUID(), ForeignKey("code_run_events.id"), nullable=True)
    actor_id = Column(GUID(), ForeignKey("users.id"), nullable=True)
    correlation_id = Column(GUID(), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="uq_code_run_events_sequence"),
        Index("ix_code_run_events_run_created", "run_id", "created_at"),
        Index("ix_code_run_events_correlation_id", "correlation_id"),
        CheckConstraint("sequence >= 1", name="ck_code_run_events_sequence"),
        CheckConstraint(
            "causation_event_id IS NULL OR causation_event_id <> id",
            name="ck_code_run_events_not_self_caused",
        ),
    )
