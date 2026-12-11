"""Allow section-scoped keys on project conversations."""

import sqlalchemy as sa

from alembic import op

revision = "20261211_03"
down_revision = "20261211_02"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "conversations", "view_key", existing_type=sa.String(40), type_=sa.String(101)
    )


def downgrade():
    op.execute("LOCK TABLE conversations IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM conversations WHERE length(view_key) > 40) THEN
                RAISE EXCEPTION 'Downgrade would truncate scoped conversation keys';
            END IF;
        END $$;
        """
    )
    op.alter_column(
        "conversations", "view_key", existing_type=sa.String(101), type_=sa.String(40)
    )
