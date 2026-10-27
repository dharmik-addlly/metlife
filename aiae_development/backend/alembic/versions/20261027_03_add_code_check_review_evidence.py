"""Add command-check and frozen review-package evidence.

Revision ID: 20261027_03
Revises: 20261027_02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_03"
down_revision: str | Sequence[str] | None = "20261027_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "code_check_results",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("code_runs.id"), nullable=False),
        sa.Column("test_run_id", UUID, sa.ForeignKey("test_runs.id")),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("check_profile", sa.String(80), nullable=False),
        sa.Column("command_text", sa.Text(), nullable=False),
        sa.Column("tool_version", sa.String(120)),
        sa.Column("exit_code", sa.Integer()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("log_artifact_id", UUID, sa.ForeignKey("artifacts.id")),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "run_id", "sequence", name="uq_code_check_results_sequence"
        ),
    )
    op.create_index(
        "ix_code_check_results_run_status",
        "code_check_results",
        ["run_id", "status"],
    )
    op.create_index(
        "ix_code_check_results_test_run_id", "code_check_results", ["test_run_id"]
    )
    op.create_table(
        "code_check_requirements",
        sa.Column(
            "check_result_id",
            UUID,
            sa.ForeignKey("code_check_results.id"),
            primary_key=True,
        ),
        sa.Column(
            "work_item_id", UUID, sa.ForeignKey("work_items.id"), primary_key=True
        ),
    )
    op.create_table(
        "code_review_packages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("code_runs.id"), nullable=False),
        sa.Column(
            "diff_artifact_id", UUID, sa.ForeignKey("artifacts.id"), nullable=False
        ),
        sa.Column(
            "evidence_artifact_id",
            UUID,
            sa.ForeignKey("artifacts.id"),
            nullable=False,
        ),
        sa.Column("candidate_sha", sa.String(40)),
        sa.Column("diff_sha256", sa.CHAR(64), nullable=False),
        sa.Column("unresolved_items", sa.Text()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_code_review_packages_run_status",
        "code_review_packages",
        ["run_id", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_code_review_packages_run_status", table_name="code_review_packages"
    )
    op.drop_table("code_review_packages")
    op.drop_table("code_check_requirements")
    op.drop_index("ix_code_check_results_test_run_id", table_name="code_check_results")
    op.drop_index("ix_code_check_results_run_status", table_name="code_check_results")
    op.drop_table("code_check_results")
