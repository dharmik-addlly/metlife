"""Bound revision-history lookups by version, subject, and output artifact.

Revision ID: 20261129_22
Revises: 20261118_21
"""

from alembic import op

revision = "20261129_22"
down_revision = "20261118_21"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Support paged history and its batched review/execution lookups."""
    op.create_index(
        "ix_artifacts_revision_page",
        "artifacts",
        ["system_id", "introduced_in_version_id", "kind", "artifact_revision", "id"],
    )
    op.create_index(
        "ix_approvals_system_subject", "approvals", ["system_id", "subject_id"]
    )
    op.create_index(
        "ix_executions_system_output", "executions", ["system_id", "output_artifact_id"]
    )


def downgrade() -> None:
    """Remove lookup indexes without changing stored approvals or artifacts."""
    op.drop_index("ix_executions_system_output", table_name="executions")
    op.drop_index("ix_approvals_system_subject", table_name="approvals")
    op.drop_index("ix_artifacts_revision_page", table_name="artifacts")
