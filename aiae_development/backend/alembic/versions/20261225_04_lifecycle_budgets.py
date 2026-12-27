"""Persist native lifecycle allowances across commands and worker restarts."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261225_04"
down_revision = "20261225_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Inherit the same project visibility as the parent version."""
    op.create_table(
        "lifecycle_budgets",
        sa.Column(
            "system_version_id",
            postgresql.UUID(),
            sa.ForeignKey("system_versions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("body", postgresql.JSONB(), nullable=False),
    )
    op.execute("ALTER TABLE lifecycle_budgets ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE lifecycle_budgets FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY workspace_isolation ON lifecycle_budgets
        USING (EXISTS (SELECT 1 FROM system_versions v
               JOIN systems s ON v.system_id = s.id
               WHERE v.id = lifecycle_budgets.system_version_id
                 AND s.workspace_id = aiae_current_workspace_id()))
    """)


def downgrade() -> None:
    """Remove version accounting on an explicit schema rollback."""
    op.drop_table("lifecycle_budgets")
