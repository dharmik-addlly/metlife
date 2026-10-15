"""add execution source selection metadata

Revision ID: 20261015_03
Revises: 20261015_02
Create Date: 2026-10-15

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261015_03"
down_revision: str | Sequence[str] | None = "20261015_02"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "executions",
        sa.Column("source_selection_text", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("executions", "source_selection_text")
