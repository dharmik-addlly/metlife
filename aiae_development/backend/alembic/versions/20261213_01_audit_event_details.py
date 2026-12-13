"""Keep structured before/after details in the append-only audit ledger."""

import sqlalchemy as sa

from alembic import op

revision = "20261213_01"
down_revision = "20261211_03"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("audit_events", sa.Column("details", sa.JSON(), nullable=True))


def downgrade():
    op.execute("LOCK TABLE audit_events IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM audit_events WHERE details IS NOT NULL) THEN
                RAISE EXCEPTION 'Downgrade would discard recorded audit event details';
            END IF;
        END $$;
    """)
    op.drop_column("audit_events", "details")
