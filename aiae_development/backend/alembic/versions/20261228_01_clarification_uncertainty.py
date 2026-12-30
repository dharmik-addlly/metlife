"""Keep explicit uncertainty separate from the text of a clarification reply."""

import sqlalchemy as sa

from alembic import op

revision = "20261228_01"
down_revision = "20261225_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Do not infer the original input mechanism from a historical reply."""
    op.add_column("messages", sa.Column("answer_not_sure", sa.Boolean(), nullable=True))


def downgrade() -> None:
    """Retain all existing message bodies."""
    op.drop_column("messages", "answer_not_sure")
