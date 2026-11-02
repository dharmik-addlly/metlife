"""Add durable asynchronous agent runs and replayable workflow events.

Revision ID: 20261102_15
Revises: 20261030_14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261102_15"
down_revision: str | Sequence[str] | None = "20261030_14"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the durable agent queue, event log, isolation, and event guard."""
    op.create_table(
        "agent_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("system_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("system_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("request_payload", sa.JSON(), nullable=False),
        sa.Column("request_hash", sa.CHAR(64), nullable=False),
        sa.Column("idempotency_key", sa.CHAR(64), nullable=True),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("current_stage", sa.String(48), nullable=True),
        sa.Column("current_step", sa.String(64), nullable=True),
        sa.Column("current_message", sa.Text(), nullable=True),
        sa.Column("event_sequence", sa.Integer(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("lease_owner", sa.String(128), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["system_id"], ["systems.id"]),
        sa.ForeignKeyConstraint(["system_version_id"], ["system_versions.id"]),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["system_version_id", "system_id"],
            ["system_versions.id", "system_versions.system_id"],
            name="fk_agent_runs_version_system",
        ),
        sa.UniqueConstraint("id", "system_id", name="uq_agent_runs_id_system"),
        sa.UniqueConstraint(
            "system_id",
            "created_by_id",
            "idempotency_key",
            name="uq_agent_runs_system_actor_idempotency",
        ),
        sa.CheckConstraint(
            "length(request_hash) = 64", name="ck_agent_runs_request_hash"
        ),
        sa.CheckConstraint(
            "idempotency_key IS NULL OR length(idempotency_key) = 64",
            name="ck_agent_runs_idempotency_key",
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','waiting_human','completed','failed',"
            "'cancelled')",
            name="ck_agent_runs_status",
        ),
        sa.CheckConstraint(
            "event_sequence >= 0", name="ck_agent_runs_event_sequence"
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_agent_runs_attempt_count"),
        sa.CheckConstraint(
            "completed_at IS NULL OR started_at IS NULL OR completed_at >= started_at",
            name="ck_agent_runs_time",
        ),
    )
    op.create_index(
        "ix_agent_runs_system_created", "agent_runs", ["system_id", "created_at"]
    )
    op.create_index(
        "ix_agent_runs_claim",
        "agent_runs",
        ["status", "lease_expires_at", "created_at"],
    )
    op.create_table(
        "agent_run_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("agent_runs.id"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "run_id", "sequence", name="uq_agent_run_events_sequence"
        ),
        sa.CheckConstraint("sequence >= 1", name="ck_agent_run_events_sequence"),
    )
    op.create_index(
        "ix_agent_run_events_run_created",
        "agent_run_events",
        ["run_id", "created_at"],
    )
    _governance()


def _governance() -> None:
    """Apply workspace isolation and immutable event-history controls."""
    op.execute("ALTER TABLE agent_runs ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY workspace_isolation ON agent_runs USING (EXISTS (SELECT 1 "
        "FROM systems s WHERE s.id = agent_runs.system_id AND s.workspace_id = "
        "aiae_current_workspace_id())) WITH CHECK (EXISTS (SELECT 1 FROM systems s "
        "WHERE s.id = agent_runs.system_id AND s.workspace_id = "
        "aiae_current_workspace_id()))"
    )
    op.execute("ALTER TABLE agent_run_events ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY workspace_isolation ON agent_run_events USING (EXISTS "
        "(SELECT 1 FROM agent_runs r JOIN systems s ON s.id = r.system_id WHERE "
        "r.id = agent_run_events.run_id AND s.workspace_id = "
        "aiae_current_workspace_id())) WITH CHECK (EXISTS (SELECT 1 FROM agent_runs r "
        "JOIN systems s ON s.id = r.system_id WHERE r.id = agent_run_events.run_id "
        "AND s.workspace_id = aiae_current_workspace_id()))"
    )
    op.execute(
        "CREATE TRIGGER trg_agent_run_events_append_only BEFORE UPDATE OR DELETE ON "
        "agent_run_events FOR EACH ROW EXECUTE FUNCTION aiae_reject_mutation()"
    )


def downgrade() -> None:
    """Remove durable agent run storage and its database controls."""
    op.execute("DROP TRIGGER trg_agent_run_events_append_only ON agent_run_events")
    op.execute("DROP POLICY workspace_isolation ON agent_run_events")
    op.execute("ALTER TABLE agent_run_events DISABLE ROW LEVEL SECURITY")
    op.execute("DROP POLICY workspace_isolation ON agent_runs")
    op.execute("ALTER TABLE agent_runs DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_agent_run_events_run_created", table_name="agent_run_events")
    op.drop_table("agent_run_events")
    op.drop_index("ix_agent_runs_claim", table_name="agent_runs")
    op.drop_index("ix_agent_runs_system_created", table_name="agent_runs")
    op.drop_table("agent_runs")
