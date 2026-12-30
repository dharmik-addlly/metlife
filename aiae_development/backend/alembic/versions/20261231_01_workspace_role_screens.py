"""Store lifecycle screen selections by workspace role."""

import sqlalchemy as sa

from alembic import op

revision = "20261231_01"
down_revision = "20261230_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("workspaces", sa.Column("role_screens", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("workspaces", "role_screens")
