"""Keep unsubmitted requirements edits separate from numbered artifact versions."""

import sqlalchemy as sa

from alembic import op
from model.database.v1.base import GUID

revision = "20261203_04"
down_revision = "20261203_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "requirement_draft_items",
        sa.Column(
            "artifact_id", GUID(), sa.ForeignKey("artifacts.id"), primary_key=True
        ),
        sa.Column("requirement_id", sa.String(100), primary_key=True),
        sa.Column("change_id", GUID(), nullable=False),
        sa.Column(
            "context_object_id",
            GUID(),
            sa.ForeignKey("artifact_objects.id"),
            nullable=False,
        ),
        sa.Column("feedback_id", GUID(), sa.ForeignKey("artifact_change_requests.id")),
        sa.Column("edited_by_id", GUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("section", sa.Text(), nullable=False),
        sa.Column("item", sa.JSON(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("requirement_draft_items")
