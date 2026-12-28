"""Store suggested decisions separately from answers confirmed by the owner."""

import sqlalchemy as sa

from alembic import op

revision = "20261225_05"
down_revision = "20261225_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow existing questions to have no recommendation."""
    op.add_column("messages", sa.Column("recommended_answer", sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove only the optional recommendations."""
    op.drop_column("messages", "recommended_answer")
