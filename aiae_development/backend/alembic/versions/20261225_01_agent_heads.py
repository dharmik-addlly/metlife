"""Add tenant-isolated native controller heads without changing legacy threads."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261225_01"
down_revision = "20261213_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_heads",
        sa.Column("thread_id", sa.String(96), primary_key=True),
        sa.Column(
            "workspace_id",
            postgresql.UUID(),
            sa.ForeignKey("workspaces.id"),
            nullable=False,
        ),
        sa.Column("checkpoint_id", postgresql.UUID(), nullable=False),
        sa.Column("body", postgresql.JSONB(), nullable=False),
    )
    op.execute("ALTER TABLE agent_heads ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE agent_heads FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY workspace_isolation ON agent_heads "
        "USING (workspace_id = aiae_current_workspace_id()) "
        "WITH CHECK (workspace_id = aiae_current_workspace_id())"
    )


def downgrade() -> None:
    op.drop_table("agent_heads")
