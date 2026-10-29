"""Add governed code-run identity, workspace, and file-change evidence.

Revision ID: 20261027_02
Revises: 20261027_01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_02"
down_revision: str | Sequence[str] | None = "20261027_01"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column("code_runs", sa.Column("execution_id", UUID, nullable=True))
    op.add_column(
        "code_runs", sa.Column("repository_integration_id", UUID, nullable=True)
    )
    op.add_column(
        "code_runs",
        sa.Column(
            "operation", sa.String(40), server_default="code_change", nullable=False
        ),
    )
    op.add_column("code_runs", sa.Column("context_fingerprint", sa.CHAR(64)))
    op.add_column(
        "code_runs",
        sa.Column("plan_version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "code_runs",
        sa.Column("retry_budget", sa.Integer(), server_default="2", nullable=False),
    )
    op.add_column(
        "code_runs",
        sa.Column("state_version", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column("code_runs", sa.Column("idempotency_key", sa.String(128)))
    op.create_foreign_key(None, "code_runs", "executions", ["execution_id"], ["id"])
    op.create_foreign_key(
        None,
        "code_runs",
        "integrations",
        ["repository_integration_id"],
        ["id"],
    )
    op.create_index("ix_code_runs_execution_id", "code_runs", ["execution_id"])
    op.create_unique_constraint(
        "uq_code_runs_system_idempotency",
        "code_runs",
        ["system_id", "idempotency_key"],
    )
    op.create_check_constraint(
        "ck_code_runs_plan_version", "code_runs", "plan_version >= 1"
    )
    op.create_check_constraint(
        "ck_code_runs_retry_budget", "code_runs", "retry_budget >= 0"
    )
    op.create_check_constraint(
        "ck_code_runs_state_version", "code_runs", "state_version >= 0"
    )
    for column in ("operation", "plan_version", "retry_budget", "state_version"):
        op.alter_column("code_runs", column, server_default=None)

    op.add_column("code_run_events", sa.Column("payload_artifact_id", UUID))
    op.add_column("code_run_events", sa.Column("causation_event_id", UUID))
    op.create_foreign_key(
        None, "code_run_events", "artifacts", ["payload_artifact_id"], ["id"]
    )
    op.create_foreign_key(
        None, "code_run_events", "code_run_events", ["causation_event_id"], ["id"]
    )
    op.create_index(
        "ix_code_run_events_correlation_id", "code_run_events", ["correlation_id"]
    )

    op.create_table(
        "code_run_workspaces",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("code_runs.id"), nullable=False),
        sa.Column("integration_id", UUID, sa.ForeignKey("integrations.id")),
        sa.Column("repository_ref", sa.Text(), nullable=False),
        sa.Column("worktree_path", sa.Text(), nullable=False),
        sa.Column("branch_name", sa.String(240)),
        sa.Column("base_sha", sa.String(40), nullable=False),
        sa.Column("candidate_sha", sa.String(40)),
        sa.Column("cleanup_state", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cleaned_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("run_id", name="uq_code_run_workspaces_run_id"),
    )
    op.create_index(
        "ix_code_run_workspaces_cleanup_state",
        "code_run_workspaces",
        ["cleanup_state"],
    )
    op.create_table(
        "code_file_changes",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("code_runs.id"), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("change_no", sa.Integer(), nullable=False),
        sa.Column("expected_hash", sa.CHAR(64), nullable=False),
        sa.Column("before_hash", sa.CHAR(64), nullable=False),
        sa.Column("after_hash", sa.CHAR(64), nullable=False),
        sa.Column("patch_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "run_id", "path", "change_no", name="uq_code_file_changes_revision"
        ),
    )
    op.create_index(
        "ix_code_file_changes_run_status", "code_file_changes", ["run_id", "status"]
    )
    op.create_table(
        "code_file_change_requirements",
        sa.Column(
            "file_change_id",
            UUID,
            sa.ForeignKey("code_file_changes.id"),
            primary_key=True,
        ),
        sa.Column(
            "work_item_id", UUID, sa.ForeignKey("work_items.id"), primary_key=True
        ),
    )


def downgrade() -> None:
    op.drop_table("code_file_change_requirements")
    op.drop_index("ix_code_file_changes_run_status", table_name="code_file_changes")
    op.drop_table("code_file_changes")
    op.drop_index(
        "ix_code_run_workspaces_cleanup_state", table_name="code_run_workspaces"
    )
    op.drop_table("code_run_workspaces")
    op.drop_index("ix_code_run_events_correlation_id", table_name="code_run_events")
    op.drop_column("code_run_events", "causation_event_id")
    op.drop_column("code_run_events", "payload_artifact_id")
    op.drop_constraint("ck_code_runs_state_version", "code_runs", type_="check")
    op.drop_constraint("ck_code_runs_retry_budget", "code_runs", type_="check")
    op.drop_constraint("ck_code_runs_plan_version", "code_runs", type_="check")
    op.drop_constraint("uq_code_runs_system_idempotency", "code_runs", type_="unique")
    op.drop_index("ix_code_runs_execution_id", table_name="code_runs")
    for column in (
        "idempotency_key",
        "state_version",
        "retry_budget",
        "plan_version",
        "context_fingerprint",
        "operation",
        "repository_integration_id",
        "execution_id",
    ):
        op.drop_column("code_runs", column)
