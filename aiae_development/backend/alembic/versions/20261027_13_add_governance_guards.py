"""Protect approval decisions, resource deletion, and operational queues.

Revision ID: 20261027_13
Revises: 20261027_12
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261027_13"
down_revision: str | Sequence[str] | None = "20261027_12"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECKS = (
    ("approval_inputs", "ck_approval_inputs_input_hash", "length(input_hash) = 64"),
    (
        "delivery_candidates",
        "ck_delivery_candidates_identity_hash",
        "length(identity_hash) = 64",
    ),
    (
        "delivery_candidates",
        "ck_delivery_candidates_frozen_at",
        "status NOT IN ('frozen','released') OR frozen_at IS NOT NULL",
    ),
    (
        "execution_operations",
        "ck_execution_operations_hashes",
        "length(request_hash) = 64 AND "
        "(response_hash IS NULL OR length(response_hash) = 64)",
    ),
    (
        "execution_operations",
        "ck_execution_operations_time",
        "updated_at >= created_at",
    ),
    (
        "data_retention_policies",
        "ck_data_retention_policies_status",
        "status IN ('draft','approved','superseded','retired')",
    ),
    (
        "data_retention_policies",
        "ck_data_retention_policies_effective_time",
        "effective_until IS NULL OR effective_until > effective_from",
    ),
    ("managed_resources", "ck_managed_resources_time", "updated_at >= created_at"),
)


def upgrade() -> None:
    for table, name, expression in CHECKS:
        op.create_check_constraint(name, table, expression)
    op.drop_constraint(
        "ck_managed_resources_deletion", "managed_resources", type_="check"
    )
    op.create_check_constraint(
        "ck_managed_resources_deletion",
        "managed_resources",
        "lifecycle_state <> 'deleted' OR "
        "(deletion_approval_id IS NOT NULL AND evidence_artifact_id IS NOT NULL "
        "AND last_verified_at IS NOT NULL AND legal_hold = false)",
    )
    _approval_guard()
    _resource_guard()
    _indexes()


def _approval_guard() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_guard_approval() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          IF ROW(NEW.approval_group_id, NEW.system_id, NEW.system_version_id,
                 NEW.gate_key, NEW.subject_type, NEW.subject_id,
                 NEW.required_role_key, NEW.requested_by_id, NEW.requested_at)
             IS DISTINCT FROM
             ROW(OLD.approval_group_id, OLD.system_id, OLD.system_version_id,
                 OLD.gate_key, OLD.subject_type, OLD.subject_id,
                 OLD.required_role_key, OLD.requested_by_id, OLD.requested_at) THEN
            RAISE EXCEPTION 'approval identity is immutable';
          END IF;
          IF OLD.status <> 'pending' THEN
            IF NOT (OLD.status = 'approved' AND NEW.status = 'invalidated'
                    AND NEW.invalidated_at IS NOT NULL) THEN
              RAISE EXCEPTION 'recorded approval decision is immutable';
            END IF;
          ELSIF NEW.status <> 'pending'
                AND (NEW.approver_id IS NULL OR NEW.decided_at IS NULL) THEN
            RAISE EXCEPTION 'approval decision requires approver and decision time';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_approvals_guard BEFORE UPDATE ON approvals "
        "FOR EACH ROW EXECUTE FUNCTION aiae_guard_approval()"
    )


def _resource_guard() -> None:
    op.execute(
        """
        CREATE FUNCTION aiae_validate_resource_deletion() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE approved boolean;
        BEGIN
          IF NEW.lifecycle_state = 'deleted' AND OLD.lifecycle_state <> 'deleted' THEN
            SELECT EXISTS (
              SELECT 1 FROM approvals p
              WHERE p.id = NEW.deletion_approval_id AND p.system_id = NEW.system_id
                AND p.status = 'approved'
                AND (p.valid_until IS NULL OR p.valid_until > CURRENT_TIMESTAMP)
            ) INTO approved;
            IF NEW.legal_hold OR NOT approved OR NEW.evidence_artifact_id IS NULL
               OR NEW.last_verified_at IS NULL THEN
              RAISE EXCEPTION 'resource deletion lacks approval or verification';
            END IF;
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER trg_managed_resources_deletion BEFORE UPDATE ON managed_resources "  # noqa: E501
        "FOR EACH ROW EXECUTE FUNCTION aiae_validate_resource_deletion()"
    )


def _indexes() -> None:
    op.execute(
        "CREATE INDEX ix_approvals_pending_gate ON approvals "
        "(system_id, system_version_id, gate_key, requested_at) WHERE status = 'pending'"  # noqa: E501
    )
    op.execute(
        "CREATE INDEX ix_execution_operations_reconcile ON execution_operations "
        "(updated_at) WHERE status = 'uncertain' OR reconciliation_state = 'pending'"
    )
    op.execute(
        "CREATE INDEX ix_artifact_objects_retention_due ON artifact_objects "
        "(retention_until) WHERE legal_hold = false AND storage_status <> 'deleted'"
    )
    op.execute(
        "CREATE INDEX ix_managed_resources_review_due ON managed_resources "
        "(review_due_at) WHERE lifecycle_state <> 'deleted'"
    )


def downgrade() -> None:
    for name, table in (
        ("ix_managed_resources_review_due", "managed_resources"),
        ("ix_artifact_objects_retention_due", "artifact_objects"),
        ("ix_execution_operations_reconcile", "execution_operations"),
        ("ix_approvals_pending_gate", "approvals"),
    ):
        op.drop_index(name, table_name=table)
    op.execute("DROP TRIGGER trg_managed_resources_deletion ON managed_resources")
    op.execute("DROP FUNCTION aiae_validate_resource_deletion()")
    op.execute("DROP TRIGGER trg_approvals_guard ON approvals")
    op.execute("DROP FUNCTION aiae_guard_approval()")
    op.drop_constraint(
        "ck_managed_resources_deletion", "managed_resources", type_="check"
    )
    op.create_check_constraint(
        "ck_managed_resources_deletion",
        "managed_resources",
        "lifecycle_state <> 'deleted' OR "
        "(deletion_approval_id IS NOT NULL AND legal_hold = false)",
    )
    for table, name, _expression in reversed(CHECKS):
        op.drop_constraint(name, table, type_="check")
