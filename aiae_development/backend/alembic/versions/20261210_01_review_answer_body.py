"""Keep the accepted answer alongside the original review conversation turn."""

import sqlalchemy as sa

from alembic import op

revision = "20261210_01"
down_revision = "20261209_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("review_answer_body", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "review_answer_body")
