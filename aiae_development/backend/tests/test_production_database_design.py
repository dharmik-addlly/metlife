"""Production data controls required by the AIAE delivery blueprint."""

import os
import subprocess
import sys
import unittest
from pathlib import Path

from sqlalchemy import CheckConstraint, ForeignKeyConstraint

from model.database.v1 import (
    DELIVERY_CONTROL_TABLE_NAMES,
    ApprovalInput,
    Base,
    DataRetentionPolicy,
    DeliveryCandidate,
    Execution,
    ExecutionOperation,
    ManagedResource,
    WorkItemDependency,
)

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def constraint_names(table, kind=object) -> set[str]:
    return {
        item.name
        for item in table.constraints
        if item.name is not None and isinstance(item, kind)
    }


class ProductionDatabaseDesignTests(unittest.TestCase):
    def test_delivery_control_registry_is_complete(self) -> None:
        models = (
            WorkItemDependency,
            ApprovalInput,
            DeliveryCandidate,
            ExecutionOperation,
            DataRetentionPolicy,
            ManagedResource,
        )
        self.assertEqual(
            {model.__table__.name for model in models},
            set(DELIVERY_CONTROL_TABLE_NAMES),
        )

    def test_candidate_captures_exact_build_identity(self) -> None:
        table = DeliveryCandidate.__table__
        required = {
            "commit_sha",
            "image_digest",
            "config_artifact_id",
            "dependency_lock_artifact_id",
            "fixture_artifact_id",
            "evaluation_set_artifact_id",
            "model_version",
            "prompt_version",
            "toolchain_version",
            "policy_version",
            "identity_hash",
            "frozen_at",
        }
        self.assertTrue(required.issubset(table.columns.keys()))
        self.assertTrue(
            {
                "ck_delivery_candidates_commit_sha",
                "ck_delivery_candidates_identity_hash",
                "ck_delivery_candidates_frozen_at",
            }.issubset(constraint_names(table, CheckConstraint))
        )

    def test_cross_scope_ownership_is_database_enforced(self) -> None:
        expected = {
            "systems": {"fk_systems_working_version_system"},
            "approvals": {"fk_approvals_version_system"},
            "artifacts": {"fk_artifacts_version_system"},
            "executions": {"fk_executions_version_system"},
            "code_runs": {
                "fk_code_runs_version_system",
                "fk_code_runs_context_artifact_system",
            },
            "delivery_candidates": {
                "fk_delivery_candidates_version_system",
                "fk_delivery_candidates_code_run_system",
            },
            "managed_resources": {
                "fk_managed_resources_system_workspace",
                "fk_managed_resources_policy_workspace",
            },
        }
        for table_name, names in expected.items():
            self.assertTrue(
                names.issubset(
                    constraint_names(
                        Base.metadata.tables[table_name], ForeignKeyConstraint
                    )
                )
            )

    def test_budget_and_deletion_rules_are_constraints(self) -> None:
        budget = constraint_names(Execution.__table__, CheckConstraint)
        resource = constraint_names(ManagedResource.__table__, CheckConstraint)
        self.assertTrue(
            {
                "ck_executions_budget_complete",
                "ck_executions_budget_cap",
                "ck_executions_budget_tokens",
                "ck_executions_budget_timeout",
            }.issubset(budget)
        )
        self.assertTrue(
            {
                "ck_managed_resources_deletion",
                "ck_managed_resources_isolation",
                "ck_managed_resources_state",
            }.issubset(resource)
        )

    def test_postgresql_schema_contains_runtime_guards(self) -> None:
        environment = os.environ.copy()
        environment.setdefault("POSTGRES_PASSWORD", "offline-test-password")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                "alembic.ini",
                "upgrade",
                "head",
                "--sql",
            ],
            cwd=BACKEND_ROOT,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        sql = result.stdout
        for fragment in (
            "CREATE FUNCTION aiae_current_workspace_id()",
            "current_setting('aiae.workspace_key', true)",
            "ENABLE ROW LEVEL SECURITY",
            "CREATE POLICY workspace_isolation",
            "CREATE FUNCTION aiae_reject_mutation()",
            "CREATE FUNCTION aiae_guard_code_run_state()",
            "CREATE FUNCTION aiae_guard_execution_state()",
            "CREATE FUNCTION aiae_guard_approval()",
            "CREATE FUNCTION aiae_validate_resource_deletion()",
            "CREATE INDEX ix_approvals_pending_gate",
            "CREATE INDEX ix_execution_operations_reconcile",
        ):
            self.assertIn(fragment, sql)


if __name__ == "__main__":
    unittest.main()
