"""Wake the queue, cancellation monitor and live cursors only after commit."""

from alembic import op

revision = "20261225_02"
down_revision = "20261225_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Emit coalescible routing hints without sending any run content."""
    op.execute("""
        CREATE FUNCTION public.aiae_signal_agent_run() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE
            stream_key text;
        BEGIN
            IF NEW.status = 'queued' AND
                (TG_OP = 'INSERT' OR OLD.status IS DISTINCT FROM NEW.status) THEN
                PERFORM pg_notify('aiae_agent_work',
                    CASE WHEN NEW.action = 'chat' THEN 'chat' ELSE 'workflow' END);
            END IF;
            IF TG_OP = 'UPDATE' AND (
                OLD.event_sequence IS DISTINCT FROM NEW.event_sequence OR
                OLD.status IS DISTINCT FROM NEW.status OR
                OLD.cancel_requested_at IS DISTINCT FROM NEW.cancel_requested_at
            ) THEN
                stream_key := 'run:' || encode(sha256(uuid_send(NEW.id)), 'hex');
                PERFORM pg_notify('aiae_notifications_changed', stream_key);
                IF OLD.cancel_requested_at IS NULL
                    AND NEW.cancel_requested_at IS NOT NULL THEN
                    PERFORM pg_notify('aiae_agent_work', stream_key);
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER trg_aiae_signal_agent_run
        AFTER INSERT OR UPDATE OF event_sequence, status, cancel_requested_at
        ON public.agent_runs FOR EACH ROW
        EXECUTE FUNCTION public.aiae_signal_agent_run()
    """)


def downgrade() -> None:
    """Remove the hints without touching durable runs or replay cursors."""
    op.execute("DROP TRIGGER trg_aiae_signal_agent_run ON public.agent_runs")
    op.execute("DROP FUNCTION public.aiae_signal_agent_run()")
