"""Persist personal notifications and transactionally capture workflow changes."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "20261211_01"
down_revision = "20261210_02"
branch_labels = None
depends_on = None

TABLES = (
    "approvals",
    "messages",
    "agent_runs",
    "agent_run_events",
    "artifact_change_requests",
    "access_assignments",
    "systems",
    "github_deliveries",
)


def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table(
        "notifications",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("workspace_id", uuid, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("system_id", uuid, sa.ForeignKey("systems.id")),
        sa.Column("user_id", uuid, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("actor_id", uuid, sa.ForeignKey("users.id")),
        sa.Column("event_key", sa.String(64), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("section", sa.String(80)),
        sa.Column("subject_id", uuid),
        sa.Column("section_revision", sa.Integer()),
        sa.Column("href", sa.String(500)),
        sa.Column("requires_action", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "workspace_id",
            "user_id",
            "event_key",
            name="uq_notifications_recipient_event",
        ),
        sa.CheckConstraint(
            "state IN ('active', 'resolved', 'superseded')",
            name="ck_notifications_state",
        ),
        sa.CheckConstraint(
            "kind IN ('approval_required','changes_requested',"
            "'human_input_required','workflow_attention','assignment_changed')",
            name="ck_notifications_kind",
        ),
    )
    op.create_index(
        "ix_notifications_recipient_time",
        "notifications",
        ["workspace_id", "user_id", "occurred_at", "id"],
    )
    op.create_table(
        "notification_outbox",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("workspace_id", uuid, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("system_id", uuid, sa.ForeignKey("systems.id")),
        sa.Column("event_type", sa.String(40), nullable=False),
        sa.Column("subject_id", uuid, nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_notification_outbox_pending",
        "notification_outbox",
        ["processed_at", "created_at"],
    )
    for table in ("notifications", "notification_outbox"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY workspace_isolation ON {table} "
            "USING (workspace_id = aiae_current_workspace_id()) "
            "WITH CHECK (workspace_id = aiae_current_workspace_id())"
        )
    op.execute("""
        CREATE FUNCTION aiae_notification_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE
            n jsonb := to_jsonb(NEW);
            o jsonb := CASE WHEN TG_OP = 'UPDATE'
                THEN to_jsonb(OLD) ELSE '{}'::jsonb END;
            sid uuid; wid uuid;
        BEGIN
            IF TG_TABLE_NAME = 'messages' AND n->>'message_kind' NOT IN
                ('clarification_question','clarification_answer')
                THEN RETURN NEW; END IF;
            IF TG_TABLE_NAME = 'agent_run_events' AND n->>'event_type' NOT IN
                ('build_checks_failed','workflow_failed','build_decision_required')
                THEN RETURN NEW; END IF;
            IF TG_OP = 'UPDATE' THEN
                IF TG_TABLE_NAME = 'agent_runs'
                    AND n->>'status' IS NOT DISTINCT FROM o->>'status'
                    AND n->>'error_code' IS NOT DISTINCT FROM o->>'error_code'
                    THEN RETURN NEW; END IF;
                IF TG_TABLE_NAME = 'systems'
                    AND n->>'status' IS NOT DISTINCT FROM o->>'status'
                    AND n->'review_gate_approvers' IS NOT DISTINCT FROM
                        o->'review_gate_approvers'
                    THEN RETURN NEW; END IF;
                IF TG_TABLE_NAME = 'access_assignments'
                    AND n->>'status' IS NOT DISTINCT FROM o->>'status'
                    AND n->>'role_key' IS NOT DISTINCT FROM o->>'role_key'
                    THEN RETURN NEW; END IF;
            END IF;
            IF TG_TABLE_NAME = 'systems' THEN sid := NEW.id;
            ELSIF TG_TABLE_NAME = 'messages' THEN
                SELECT system_id INTO sid FROM conversations
                    WHERE id = NEW.conversation_id;
            ELSIF TG_TABLE_NAME = 'agent_run_events' THEN
                SELECT system_id INTO sid FROM agent_runs WHERE id = NEW.run_id;
            ELSIF TG_TABLE_NAME IN ('artifact_change_requests','github_deliveries')
                THEN SELECT system_id INTO sid FROM artifacts
                    WHERE id = NEW.artifact_id;
            ELSE sid := (n->>'system_id')::uuid; END IF;
            IF sid IS NOT NULL THEN
                SELECT workspace_id INTO wid FROM systems WHERE id = sid;
            ELSE wid := (n->>'workspace_id')::uuid; END IF;
            IF wid IS NULL THEN RETURN NEW; END IF;
            INSERT INTO notification_outbox
                (id,workspace_id,system_id,event_type,subject_id,payload,created_at)
            VALUES (gen_random_uuid(),wid,sid,TG_TABLE_NAME,NEW.id,
                json_build_object(
                    'user_id',n->>'user_id','actor_id',n->>'assigned_by_id',
                    'role_key',n->>'role_key','status',n->>'status',
                    'old_role_key',o->>'role_key','old_status',o->>'status',
                    'reviewers',n->'review_gate_approvers',
                    'old_reviewers',o->'review_gate_approvers'),now());
            RETURN NEW;
        END $$;
    """)
    for table in TABLES:
        op.execute(
            f"CREATE TRIGGER notification_change AFTER INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION aiae_notification_change()"
        )
    # Bootstrap outstanding facts rather than replaying historical audit events.
    op.execute("""INSERT INTO notification_outbox
        (id,workspace_id,system_id,event_type,subject_id,payload,created_at)
        SELECT gen_random_uuid(),workspace_id,id,'bootstrap',id,'{}'::json,now()
        FROM systems WHERE status NOT IN ('deleted','archived')""")


def downgrade():
    for table in reversed(TABLES):
        op.execute(f"DROP TRIGGER notification_change ON {table}")
    op.execute("DROP FUNCTION aiae_notification_change()")
    op.drop_table("notification_outbox")
    op.drop_table("notifications")
