"""Save named gate reviewers and snapshot them on new approval records."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261209_04"
down_revision = "20261209_03"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep existing role-based gates and approvals unchanged."""
    op.add_column(
        "systems",
        sa.Column(
            "review_gate_approvers",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
    )
    op.add_column(
        "approvals",
        sa.Column("assigned_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_approvals_assigned_user_id_users",
        "approvals",
        "users",
        ["assigned_user_id"],
        ["id"],
    )


def downgrade() -> None:
    """Restore role-only approval assignment."""
    op.drop_constraint(
        "fk_approvals_assigned_user_id_users", "approvals", type_="foreignkey"
    )
    op.drop_column("approvals", "assigned_user_id")
    op.drop_column("systems", "review_gate_approvers")
