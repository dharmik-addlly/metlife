"""Wake code change readers after a committed event append."""

from alembic import op

revision = "20261225_03"
down_revision = "20261225_02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Send a coalescible hint with no code, user or project content."""
    op.execute("""
        CREATE FUNCTION public.aiae_signal_code_event() RETURNS trigger
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        BEGIN
            PERFORM pg_notify('aiae_notifications_changed',
                'code:' || encode(sha256(uuid_send(NEW.run_id)), 'hex'));
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER trg_aiae_signal_code_event
        AFTER INSERT ON public.code_run_events FOR EACH ROW
        EXECUTE FUNCTION public.aiae_signal_code_event()
    """)


def downgrade() -> None:
    """Stop hints without modifying existing events or their sequence."""
    op.execute("DROP TRIGGER trg_aiae_signal_code_event ON public.code_run_events")
    op.execute("DROP FUNCTION public.aiae_signal_code_event()")
