"""Bind an optional selected item to the exact artifact a reviewer saw."""

import sqlalchemy as sa

from alembic import op

revision = "20261230_01"
down_revision = "20261228_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("messages", "artifact_change_requests"):
        op.add_column(table, sa.Column("revision_scope", sa.JSON(), nullable=True))


def downgrade() -> None:
    for table in ("artifact_change_requests", "messages"):
        op.drop_column(table, "revision_scope")
