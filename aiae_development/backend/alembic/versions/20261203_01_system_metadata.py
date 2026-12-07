"""Persist the project name and description entered in the workspace."""

import sqlalchemy as sa

from alembic import op

revision = "20261203_01"
down_revision = "20261130_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("systems", sa.Column("display_name", sa.String(160), nullable=True))
    op.add_column("systems", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("systems", "description")
    op.drop_column("systems", "display_name")
