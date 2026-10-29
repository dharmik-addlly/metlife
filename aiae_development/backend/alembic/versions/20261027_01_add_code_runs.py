"""Add governed code runs and immutable ordered events.

Revision ID: 20261027_01
Revises: 20261015_03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_01"
down_revision: str | Sequence[str] | None = "20261015_03"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "code_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "system_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("systems.id"),
            nullable=False,
        ),
        sa.Column(
            "system_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("system_versions.id"),
            nullable=False,
        ),
        sa.Column(
            "context_package_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("artifacts.id"),
            nullable=False,
        ),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("repo_path", sa.Text(), nullable=False),
        sa.Column("base_sha", sa.String(40), nullable=False),
        sa.Column("worktree_path", sa.Text(), nullable=True),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("intent", sa.Text(), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("plan_hash", sa.String(64), nullable=False),
        sa.Column("allowed_paths", sa.JSON(), nullable=False),
        sa.Column("check_commands", sa.JSON(), nullable=False),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_code_runs_system_version", "code_runs", ["system_id", "system_version_id"]
    )
    op.create_table(
        "code_run_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("code_runs.id"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("run_id", "sequence", name="uq_code_run_events_sequence"),
    )
    op.create_index(
        "ix_code_run_events_run_created", "code_run_events", ["run_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_code_run_events_run_created", table_name="code_run_events")
    op.drop_table("code_run_events")
    op.drop_index("ix_code_runs_system_version", table_name="code_runs")
    op.drop_table("code_runs")
