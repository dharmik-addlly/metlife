"""Database contracts for governed code and build evidence."""

import unittest

from sqlalchemy import CheckConstraint, UniqueConstraint

from model.database.v1 import (
    CODE_CHANGE_TABLE_NAMES,
    CodeCheckRequirement,
    CodeCheckResult,
    CodeFileChange,
    CodeFileChangeRequirement,
    CodeReviewPackage,
    CodeRun,
    CodeRunEvent,
    CodeRunWorkspace,
)


def foreign_keys(table) -> dict[str, str]:
    return {key.parent.name: key.target_fullname for key in table.foreign_keys}


class CodeEvidenceModelTests(unittest.TestCase):
    def test_registry_contains_the_complete_code_evidence_model(self) -> None:
        tables = {
            CodeRun.__table__.name,
            CodeRunEvent.__table__.name,
            CodeRunWorkspace.__table__.name,
            CodeFileChange.__table__.name,
            CodeFileChangeRequirement.__table__.name,
            CodeCheckResult.__table__.name,
            CodeCheckRequirement.__table__.name,
            CodeReviewPackage.__table__.name,
        }
        self.assertEqual(tables, set(CODE_CHANGE_TABLE_NAMES))

    def test_run_binds_context_execution_and_repository_authority(self) -> None:
        table = CodeRun.__table__
        expected = {
            "system_id": "systems.id",
            "system_version_id": "system_versions.id",
            "context_package_id": "artifacts.id",
            "created_by_id": "users.id",
            "execution_id": "executions.id",
            "repository_integration_id": "integrations.id",
        }
        for column, target in expected.items():
            self.assertIn(
                target,
                {key.target_fullname for key in table.c[column].foreign_keys},
            )
        self.assertTrue(
            {"context_fingerprint", "plan_version", "retry_budget", "state_version"}
            <= set(table.columns.keys())
        )
        constraint_names = {item.name for item in table.constraints}
        self.assertTrue(
            {
                "uq_code_runs_system_idempotency",
                "ck_code_runs_plan_version",
                "ck_code_runs_retry_budget",
                "ck_code_runs_state_version",
            }
            <= constraint_names
        )
        self.assertTrue(
            any(isinstance(item, CheckConstraint) for item in table.constraints)
        )

    def test_workspace_and_events_preserve_recovery_lineage(self) -> None:
        workspace = CodeRunWorkspace.__table__
        event = CodeRunEvent.__table__
        self.assertEqual(foreign_keys(workspace)["run_id"], "code_runs.id")
        self.assertIn("candidate_sha", workspace.columns)
        self.assertIn("cleanup_state", workspace.columns)
        self.assertEqual(foreign_keys(event)["payload_artifact_id"], "artifacts.id")
        self.assertEqual(
            foreign_keys(event)["causation_event_id"], "code_run_events.id"
        )

    def test_file_checks_and_review_use_normalized_evidence_links(self) -> None:
        change = CodeFileChange.__table__
        check = CodeCheckResult.__table__
        review = CodeReviewPackage.__table__
        self.assertEqual(foreign_keys(change)["patch_artifact_id"], "artifacts.id")
        self.assertEqual(foreign_keys(check)["test_run_id"], "test_runs.id")
        self.assertEqual(foreign_keys(check)["log_artifact_id"], "artifacts.id")
        self.assertEqual(foreign_keys(review)["diff_artifact_id"], "artifacts.id")
        self.assertEqual(foreign_keys(review)["evidence_artifact_id"], "artifacts.id")
        for table in (change, check):
            self.assertTrue(
                any(isinstance(item, UniqueConstraint) for item in table.constraints)
            )
