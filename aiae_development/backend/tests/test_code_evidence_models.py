"""Database contracts for governed code and build evidence."""

import unittest

from sqlalchemy import CheckConstraint, UniqueConstraint

from model.database.v1 import (
    CODE_CHANGE_TABLE_NAMES,
    CodeCheckResult,
    CodeFileChange,
    CodeRun,
    CodeRunEvent,
)


def foreign_keys(table) -> dict[str, str]:
    return {key.parent.name: key.target_fullname for key in table.foreign_keys}


class CodeEvidenceModelTests(unittest.TestCase):
    def test_registry_contains_the_complete_code_evidence_model(self) -> None:
        tables = {
            CodeRun.__table__.name,
            CodeRunEvent.__table__.name,
            CodeFileChange.__table__.name,
            CodeCheckResult.__table__.name,
        }
        self.assertEqual(tables, set(CODE_CHANGE_TABLE_NAMES))

    def test_run_binds_context_and_repository_authority(self) -> None:
        table = CodeRun.__table__
        expected = {
            "system_id": "systems.id",
            "system_version_id": "system_versions.id",
            "context_package_id": "artifacts.id",
            "created_by_id": "users.id",
        }
        for column, target in expected.items():
            self.assertIn(
                target,
                {key.target_fullname for key in table.c[column].foreign_keys},
            )
        self.assertTrue(
            {"context_fingerprint", "plan_hash", "state_version"}
            <= set(table.columns.keys())
        )
        constraint_names = {item.name for item in table.constraints}
        self.assertTrue(
            {
                "ck_code_runs_worktree_complete",
                "ck_code_runs_cleaned_at",
                "ck_code_runs_state_version",
            }
            <= constraint_names
        )
        self.assertTrue(
            any(isinstance(item, CheckConstraint) for item in table.constraints)
        )

    def test_workspace_and_events_preserve_recovery_lineage(self) -> None:
        workspace = CodeRun.__table__
        event = CodeRunEvent.__table__
        self.assertIn("worktree_id", workspace.columns)
        self.assertIn("worktree_created_at", workspace.columns)
        self.assertIn("cleaned_at", workspace.columns)
        self.assertIn("cleanup_state", workspace.columns)
        self.assertEqual(foreign_keys(event)["run_id"], "code_runs.id")
        self.assertEqual(foreign_keys(event)["actor_id"], "users.id")
        self.assertIn("payload", event.columns)

    def test_file_changes_and_checks_require_a_code_run(self) -> None:
        for table in (CodeFileChange.__table__, CodeCheckResult.__table__):
            self.assertEqual(foreign_keys(table)["run_id"], "code_runs.id")
            self.assertFalse(table.c.run_id.nullable)
            self.assertTrue(
                any(isinstance(item, UniqueConstraint) for item in table.constraints)
            )
