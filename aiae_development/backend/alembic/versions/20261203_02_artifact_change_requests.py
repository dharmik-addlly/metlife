"""Record change requests against existing approved artifact revisions."""

import sqlalchemy as sa

from alembic import op
from model.database.v1.base import GUID

revision = "20261203_02"
down_revision = "20261203_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "artifact_change_requests",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("artifact_id", GUID(), sa.ForeignKey("artifacts.id"), nullable=False),
        sa.Column("requested_by_id", GUID(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_artifact_change_requests_artifact",
        "artifact_change_requests",
        ["artifact_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_table("artifact_change_requests")
