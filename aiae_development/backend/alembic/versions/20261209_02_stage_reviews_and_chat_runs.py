"""Persist stage review overrides and link a chat reply to its change run."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261209_02"
down_revision = "20261209_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add independent gate overrides and the durable chat status link."""
    op.add_column(
        "systems",
        sa.Column(
            "review_gate_overrides",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "messages",
        sa.Column("change_run_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("messages", sa.Column("stage_change", sa.JSON(), nullable=True))
    op.create_foreign_key(
        "fk_messages_change_run_id_agent_runs",
        "messages",
        "agent_runs",
        ["change_run_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Restore the prior project-wide default and advisory reply schema."""
    op.drop_constraint(
        "fk_messages_change_run_id_agent_runs", "messages", type_="foreignkey"
    )
    op.drop_column("messages", "change_run_id")
    op.drop_column("messages", "stage_change")
    op.drop_column("systems", "review_gate_overrides")
