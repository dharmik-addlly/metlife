"""Allow governed code runs to pause for model-requested supporting evidence.

Revision ID: 20261118_20
Revises: 20261117_19
"""

from alembic import op

revision = "20261118_20"
down_revision = "20261117_19"
branch_labels = None
depends_on = None

_PREVIOUS = (
    "'created','context_ready','planning','awaiting_plan_approval',"
    "'workspace_ready','coding','edits_ready','integrating','local_build',"
    "'repair_ready','repairing','review_ready','reviewing',"
    "'awaiting_review_approval','awaiting_pr_ci','ready_for_pr_ci',"
    "'ready_for_sit','blocked','paused','stuck','failed','cancelled','completed'"
)


def upgrade() -> None:
    """Permit safe context deferral without recording a fabricated source patch."""
    op.drop_constraint("ck_code_runs_state", "code_runs", type_="check")
    op.create_check_constraint(
        "ck_code_runs_state",
        "code_runs",
        "state IN (" + _PREVIOUS + ",'needs_context')",
    )


def downgrade() -> None:
    """Retain deferred runs as blocked before restoring the earlier state contract."""
    op.execute(
        "UPDATE code_runs SET state='blocked', state_version=state_version+1 "
        "WHERE state='needs_context'"
    )
    op.drop_constraint("ck_code_runs_state", "code_runs", type_="check")
    op.create_check_constraint(
        "ck_code_runs_state", "code_runs", "state IN (" + _PREVIOUS + ")"
    )
