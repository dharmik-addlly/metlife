"""Keep requirement proposals with the conversation message that offered them."""

import sqlalchemy as sa

from alembic import op

revision = "20261203_03"
down_revision = "20261203_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("requirement_change", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "requirement_change")
