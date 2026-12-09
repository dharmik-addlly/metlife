"""Snapshot the set of named reviewers on new approval records."""

import sqlalchemy as sa

from alembic import op

revision = "20261209_05"
down_revision = "20261209_04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Keep the existing single-reviewer records readable."""
    op.add_column("approvals", sa.Column("assigned_user_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Refuse to discard named review assignments that cannot be represented."""
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (
                SELECT 1 FROM approvals
                WHERE json_array_length(assigned_user_ids) > 1
            ) OR EXISTS (
                SELECT 1 FROM systems s, json_each(s.review_gate_approvers) r
                WHERE CASE WHEN json_typeof(r.value) = 'array'
                    THEN json_array_length(r.value) > 1 ELSE false END
            ) THEN
                RAISE EXCEPTION 'Previous schema cannot store multiple gate reviewers';
            END IF;
        END $$;
    """)
    op.execute("""
        UPDATE approvals SET assigned_user_id = (assigned_user_ids ->> 0)::uuid
        WHERE assigned_user_ids IS NOT NULL
    """)
    op.execute("""
        UPDATE systems s SET review_gate_approvers = (
            SELECT json_object_agg(r.key, CASE WHEN json_typeof(r.value) = 'array'
                THEN r.value -> 0 ELSE r.value END)
            FROM json_each(s.review_gate_approvers) r
        ) WHERE s.review_gate_approvers::text <> '{}'
    """)
    op.drop_column("approvals", "assigned_user_ids")
