"""Add composite partial indexes matching AgentRunQueue.claim queries."""

import sqlalchemy as sa

from alembic import op

revision = "20261231_02"
down_revision = "20261231_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create partial indexes for queue ordering and sibling preemption checks."""
    op.create_index(
        "ix_agent_runs_claim_queue",
        "agent_runs",
        ["updated_at", "created_at", "id"],
        postgresql_where=sa.text("status IN ('queued', 'running')"),
    )
    op.create_index(
        "ix_agent_runs_abandoned_cancel",
        "agent_runs",
        ["lease_expires_at", "updated_at", "created_at", "id"],
        postgresql_where=sa.text(
            "status = 'running' AND cancel_requested_at IS NOT NULL"
        ),
    )
    op.create_index(
        "ix_agent_runs_prior_work",
        "agent_runs",
        ["system_id", "system_version_id", "status", "lease_expires_at"],
        postgresql_where=sa.text(
            "action <> 'chat' AND status IN ('queued', 'running')"
        ),
    )
    op.create_index(
        "ix_agent_runs_chat_predecessor",
        "agent_runs",
        ["system_id", "conversation_id", "created_at", "id"],
        postgresql_where=sa.text(
            "action = 'chat' AND status IN ('queued', 'running')"
        ),
    )


def downgrade() -> None:
    """Drop the AgentRunQueue.claim partial indexes."""
    op.drop_index("ix_agent_runs_chat_predecessor", table_name="agent_runs")
    op.drop_index("ix_agent_runs_prior_work", table_name="agent_runs")
    op.drop_index("ix_agent_runs_abandoned_cancel", table_name="agent_runs")
    op.drop_index("ix_agent_runs_claim_queue", table_name="agent_runs")
