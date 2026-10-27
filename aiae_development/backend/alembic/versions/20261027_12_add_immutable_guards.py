"""Add append-only evidence, state CAS, and governed deletion guards.

Revision ID: 20261027_12
Revises: 20261027_11
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_12"
down_revision: str | Sequence[str] | None = "20261027_11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APPEND_ONLY_TABLES = (
    "audit_events",
    "code_run_events",
    "approval_inputs",
    "evidence_links",
    "code_file_changes",
    "code_check_results",
    "code_review_packages",
    "recommendation_evidence",
    "monitoring_observations",
)


def upgrade() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_reject_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'DELETE'
             AND current_setting('aiae.maintenance_mode', true) = 'on'
             AND current_user = pg_get_userbyid(
               (SELECT relowner FROM pg_class WHERE oid = TG_RELID)
             ) THEN
            RETURN OLD;
          END IF;
          RAISE EXCEPTION '% is append-only', TG_TABLE_NAME
            USING ERRCODE = 'integrity_constraint_violation';
        END $$
        """
    )
    for table in APPEND_ONLY_TABLES:
        op.execute(
            f"CREATE TRIGGER trg_{table}_append_only BEFORE UPDATE OR DELETE ON {table} "  # noqa: E501
            "FOR EACH ROW EXECUTE FUNCTION aiae_reject_mutation()"
        )
    _state_guards()
    _artifact_guard()
    _deletion_guards()


def _state_guards() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_guard_code_run_state() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.system_id <> OLD.system_id
             OR NEW.system_version_id <> OLD.system_version_id
             OR NEW.context_package_id <> OLD.context_package_id
             OR NEW.created_by_id <> OLD.created_by_id
             OR NEW.base_sha <> OLD.base_sha
             OR NEW.plan_hash <> OLD.plan_hash THEN
            RAISE EXCEPTION 'code run identity is immutable';
          END IF;
          IF NEW.state IS DISTINCT FROM OLD.state THEN
            IF NEW.state_version <> OLD.state_version + 1 THEN
              RAISE EXCEPTION 'state transition requires next state_version';
            END IF;
          ELSIF NEW.state_version <> OLD.state_version THEN
            RAISE EXCEPTION 'state_version changes only with state';
          END IF;
          IF NEW.event_sequence < OLD.event_sequence THEN
            RAISE EXCEPTION 'event_sequence cannot decrease';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_code_runs_state BEFORE UPDATE ON code_runs "
        "FOR EACH ROW EXECUTE FUNCTION aiae_guard_code_run_state()"
    )
    op.execute(
        """
        CREATE FUNCTION aiae_guard_execution_state() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.status IS DISTINCT FROM OLD.status THEN
            IF NEW.state_version <> OLD.state_version + 1 THEN
              RAISE EXCEPTION 'execution transition requires next state_version';
            END IF;
          ELSIF NEW.state_version <> OLD.state_version THEN
            RAISE EXCEPTION 'state_version changes only with status';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_executions_state BEFORE UPDATE ON executions "
        "FOR EACH ROW EXECUTE FUNCTION aiae_guard_execution_state()"
    )


def _artifact_guard() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_guard_artifact_object() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF ROW(NEW.artifact_id, NEW.container_name, NEW.object_key,
                 NEW.blob_version_id, NEW.checksum_sha256, NEW.content_type,
                 NEW.size_bytes, NEW.promoted_from_id, NEW.created_at)
             IS DISTINCT FROM
             ROW(OLD.artifact_id, OLD.container_name, OLD.object_key,
                 OLD.blob_version_id, OLD.checksum_sha256, OLD.content_type,
                 OLD.size_bytes, OLD.promoted_from_id, OLD.created_at) THEN
            RAISE EXCEPTION 'artifact object identity and bytes are immutable';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_artifact_objects_immutable BEFORE UPDATE ON artifact_objects "  # noqa: E501
        "FOR EACH ROW EXECUTE FUNCTION aiae_guard_artifact_object()"
    )


def _deletion_guards() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_validate_artifact_deletion() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE approved boolean;
        BEGIN
          IF NEW.storage_status = 'deleted' AND OLD.storage_status <> 'deleted' THEN
            SELECT EXISTS (
              SELECT 1 FROM approvals p JOIN artifacts a ON a.system_id = p.system_id
              WHERE p.id = NEW.deletion_approval_id AND a.id = NEW.artifact_id
                AND p.status = 'approved'
                AND (p.valid_until IS NULL OR p.valid_until > CURRENT_TIMESTAMP)
            ) INTO approved;
            IF NEW.legal_hold OR NOT approved THEN
              RAISE EXCEPTION 'artifact deletion requires a valid approval and no hold';
            END IF;
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_artifact_objects_deletion BEFORE UPDATE ON artifact_objects "  # noqa: E501
        "FOR EACH ROW EXECUTE FUNCTION aiae_validate_artifact_deletion()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_artifact_objects_deletion ON artifact_objects")
    op.execute("DROP FUNCTION aiae_validate_artifact_deletion()")
    op.execute("DROP TRIGGER trg_artifact_objects_immutable ON artifact_objects")
    op.execute("DROP FUNCTION aiae_guard_artifact_object()")
    op.execute("DROP TRIGGER trg_executions_state ON executions")
    op.execute("DROP FUNCTION aiae_guard_execution_state()")
    op.execute("DROP TRIGGER trg_code_runs_state ON code_runs")
    op.execute("DROP FUNCTION aiae_guard_code_run_state()")
    for table in reversed(APPEND_ONLY_TABLES):
        op.execute(f"DROP TRIGGER trg_{table}_append_only ON {table}")
    op.execute("DROP FUNCTION aiae_reject_mutation()")
