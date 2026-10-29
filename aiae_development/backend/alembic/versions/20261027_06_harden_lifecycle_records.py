"""Harden approvals, executions, evidence deletion, tests, and releases.

Revision ID: 20261027_06
Revises: 20261027_05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261027_06"
down_revision: str | Sequence[str] | None = "20261027_05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    _approval_columns()
    _execution_columns()
    _evidence_columns()


def _approval_columns() -> None:
    columns = (
        sa.Column("authority_assignment_id", UUID),
        sa.Column("subject_hash", sa.CHAR(64)),
        sa.Column("input_fingerprint", sa.CHAR(64)),
        sa.Column("scope_text", sa.Text()),
        sa.Column("conditions_text", sa.Text()),
        sa.Column(
            "decision_revision", sa.Integer(), nullable=False, server_default="1"
        ),
        sa.Column("valid_from", sa.DateTime(timezone=True)),
        sa.Column("valid_until", sa.DateTime(timezone=True)),
        sa.Column("invalidated_at", sa.DateTime(timezone=True)),
        sa.Column("superseded_by_id", UUID),
    )
    for column in columns:
        op.add_column("approvals", column)
    op.create_foreign_key(
        "fk_approvals_authority_assignment",
        "approvals",
        "access_assignments",
        ["authority_assignment_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_approvals_superseded_by",
        "approvals",
        "approvals",
        ["superseded_by_id"],
        ["id"],
    )
    op.create_index("ix_approvals_validity", "approvals", ["status", "valid_until"])
    for name, expression in (
        (
            "ck_approvals_status",
            "status IN ('pending','approved','changes_requested','rejected','invalidated')",  # noqa: E501
        ),
        ("ck_approvals_decision_revision", "decision_revision >= 1"),
        (
            "ck_approvals_validity",
            "valid_until IS NULL OR valid_from IS NULL OR valid_until > valid_from",
        ),
        (
            "ck_approvals_decision_time",
            "decided_at IS NULL OR decided_at >= requested_at",
        ),
    ):
        op.create_check_constraint(name, "approvals", expression)
    op.alter_column("approvals", "decision_revision", server_default=None)


def _execution_columns() -> None:
    for column in (
        sa.Column("state_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_verified_step", sa.String(100)),
        sa.Column("last_verified_at", sa.DateTime(timezone=True)),
    ):
        op.add_column("executions", column)
    op.create_index(
        "ix_executions_status_started", "executions", ["status", "started_at"]
    )
    op.execute(
        "UPDATE executions SET completed_at=started_at WHERE completed_at<started_at"
    )
    checks = (
        (
            "ck_executions_status",
            "status IN ('queued','running','waiting_human','waiting_access','blocked',"
            "'paused','succeeded','completed','failed','cancelled')",
        ),
        ("ck_executions_state_version", "state_version >= 0"),
        ("ck_executions_retry_count", "retry_count >= 0"),
        (
            "ck_executions_input_tokens",
            "input_token_count IS NULL OR input_token_count >= 0",
        ),
        (
            "ck_executions_output_tokens",
            "output_token_count IS NULL OR output_token_count >= 0",
        ),
        ("ck_executions_latency", "latency_ms IS NULL OR latency_ms >= 0"),
        ("ck_executions_time", "completed_at IS NULL OR completed_at >= started_at"),
    )
    for name, expression in checks:
        op.create_check_constraint(name, "executions", expression)
    for column in ("state_version", "retry_count"):
        op.alter_column("executions", column, server_default=None)


def _evidence_columns() -> None:
    op.add_column(
        "artifact_objects",
        sa.Column(
            "legal_hold", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column("artifact_objects", sa.Column("deletion_approval_id", UUID))
    op.add_column(
        "artifact_objects", sa.Column("deleted_at", sa.DateTime(timezone=True))
    )
    op.create_foreign_key(
        "fk_artifact_objects_deletion_approval",
        "artifact_objects",
        "approvals",
        ["deletion_approval_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_artifact_objects_size", "artifact_objects", "size_bytes >= 0"
    )
    op.create_check_constraint(
        "ck_artifact_objects_governed_deletion",
        "artifact_objects",
        "storage_status <> 'deleted' OR "
        "(deleted_at IS NOT NULL AND deletion_approval_id IS NOT NULL AND legal_hold = false)",  # noqa: E501
    )
    op.alter_column("artifact_objects", "legal_hold", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_artifact_objects_governed_deletion", "artifact_objects", type_="check"
    )
    op.drop_constraint("ck_artifact_objects_size", "artifact_objects", type_="check")
    op.drop_constraint(
        "fk_artifact_objects_deletion_approval", "artifact_objects", type_="foreignkey"
    )
    for column in ("deleted_at", "deletion_approval_id", "legal_hold"):
        op.drop_column("artifact_objects", column)
    for name in (
        "ck_executions_time",
        "ck_executions_latency",
        "ck_executions_output_tokens",
        "ck_executions_input_tokens",
        "ck_executions_retry_count",
        "ck_executions_state_version",
        "ck_executions_status",
    ):
        op.drop_constraint(name, "executions", type_="check")
    op.drop_index("ix_executions_status_started", table_name="executions")
    for column in (
        "last_verified_at",
        "last_verified_step",
        "retry_count",
        "state_version",
    ):
        op.drop_column("executions", column)
    for name in (
        "ck_approvals_decision_time",
        "ck_approvals_validity",
        "ck_approvals_decision_revision",
        "ck_approvals_status",
    ):
        op.drop_constraint(name, "approvals", type_="check")
    op.drop_index("ix_approvals_validity", table_name="approvals")
    op.drop_constraint("fk_approvals_superseded_by", "approvals", type_="foreignkey")
    op.drop_constraint(
        "fk_approvals_authority_assignment", "approvals", type_="foreignkey"
    )
    for column in (
        "superseded_by_id",
        "invalidated_at",
        "valid_until",
        "valid_from",
        "decision_revision",
        "conditions_text",
        "scope_text",
        "input_fingerprint",
        "subject_hash",
        "authority_assignment_id",
    ):
        op.drop_column("approvals", column)
