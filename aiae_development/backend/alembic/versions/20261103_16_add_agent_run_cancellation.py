"""Add cooperative cancellation state to durable agent runs.

Revision ID: 20261103_16
Revises: 20261102_15
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261103_16"
down_revision: str | Sequence[str] | None = "20261102_15"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Record cancellation requests separately from their terminal outcome."""
    op.add_column(
        "agent_runs",
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Remove cooperative cancellation state."""
    op.drop_column("agent_runs", "cancel_requested_at")
