"""Allow project owners to make new lifecycle reviews optional."""

import sqlalchemy as sa

from alembic import op

revision = "20261209_01"
down_revision = "20261207_01"
branch_labels = None
depends_on = None


def _replace_approval_guard(*, policy: bool) -> None:
    identity = (
        " OR NEW.review_optional IS DISTINCT FROM OLD.review_optional" if policy else ""
    )
    waiver = (
        " AND NOT (OLD.review_optional AND NEW.status = 'approved' "
        "AND NEW.authority_assignment_id IS NULL)"
        if policy
        else ""
    )
    stale = (
        """OR (NEW.status = 'approved' AND OLD.invalidated_at IS NULL
                      AND NEW.invalidated_at IS NOT NULL
                      AND (to_jsonb(NEW) - 'invalidated_at')
                            = (to_jsonb(OLD) - 'invalidated_at'))"""
        if policy
        else ""
    )
    op.execute(f"""
        CREATE OR REPLACE FUNCTION public.aiae_guard_approval() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF ROW(NEW.approval_group_id, NEW.system_id, NEW.system_version_id,
                 NEW.gate_key, NEW.subject_type, NEW.subject_id,
                 NEW.required_role_key, NEW.requested_by_id, NEW.requested_at)
             IS DISTINCT FROM
             ROW(OLD.approval_group_id, OLD.system_id, OLD.system_version_id,
                 OLD.gate_key, OLD.subject_type, OLD.subject_id,
                 OLD.required_role_key, OLD.requested_by_id, OLD.requested_at)
             {identity} THEN
            RAISE EXCEPTION 'approval identity is immutable';
          END IF;
          IF OLD.status <> 'pending' THEN
            IF NOT (OLD.status = 'approved' AND ((NEW.status = 'invalidated'
                    AND NEW.invalidated_at IS NOT NULL) {stale})) THEN
              RAISE EXCEPTION 'recorded approval decision is immutable';
            END IF;
          ELSIF NEW.status <> 'pending'
                AND (NEW.decided_at IS NULL OR (NEW.approver_id IS NULL{waiver})) THEN
            RAISE EXCEPTION 'approval decision requires approver and decision time';
          END IF;
          RETURN NEW;
        END $$;
        """)


def upgrade() -> None:
    op.add_column(
        "systems",
        sa.Column(
            "require_human_reviews",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "approvals",
        sa.Column(
            "review_optional", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    _replace_approval_guard(policy=True)


def downgrade() -> None:
    _replace_approval_guard(policy=False)
    op.drop_column("approvals", "review_optional")
    op.drop_column("systems", "require_human_reviews")
