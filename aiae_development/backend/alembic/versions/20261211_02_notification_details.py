"""Preserve section assignment summaries and notification explanations."""

import sqlalchemy as sa

from alembic import op

revision = "20261211_02"
down_revision = "20261211_01"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "notifications",
        sa.Column(
            "details", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")
        ),
    )


def downgrade():
    op.drop_column("notifications", "details")
