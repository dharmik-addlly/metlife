"""Exercise the consolidation against seeded, disposable PostgreSQL databases."""

import asyncio
import os
import subprocess
import sys
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from config.v1.database_config import db_config
from utils.v1.connections.schema import verify_rls_runtime

BACKEND_ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    os.environ.get("AIAE_TEST_MIGRATIONS") == "1",
    "Set AIAE_TEST_MIGRATIONS=1 with a role allowed to create test databases",
)
class SchemaConsolidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.name = f"aiae_migration_{uuid4().hex}"
        self.admin = psycopg.connect(
            db_config.get_psycopg_connection_string(), autocommit=True
        )
        self.admin.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.name))
        )
        self.addCleanup(self._drop_database)
        self.environment = {**os.environ, "POSTGRES_DB_NAME": self.name}
        self._migrate("upgrade", "20261103_16")
        self.connection = psycopg.connect(
            db_config.get_psycopg_connection_string(), dbname=self.name, autocommit=True
        )
        self.addCleanup(self.connection.close)
        self.ids = {
            key: uuid4()
            for key in (
                "user",
                "workspace",
                "system",
                "version",
                "artifact",
                "run",
                "execution",
                "integration",
                "tool",
                "worktree",
                "check",
                "event",
                "event_only",
            )
        }
        self._seed_legacy_records()

    def _drop_database(self) -> None:
        self.admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(self.name))
        )
        self.admin.close()

    def _migrate(self, *arguments: str, succeeds: bool = True) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", *arguments],
            cwd=BACKEND_ROOT,
            env=self.environment,
            capture_output=True,
            text=True,
            check=False,
        )
        if succeeds:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def _seed_legacy_records(self) -> None:
        statements = (
            """INSERT INTO users
                    (id, tenant_id, object_id, email, status, last_login_at)
               VALUES (%(user)s, 'tenant', 'object', 'migration@example.com', 'active',
                       '2026-11-10T00:00:00Z')""",
            """INSERT INTO workspaces
                    (id, workspace_key, region_code, environment, status)
               VALUES (%(workspace)s, 'migration', 'IN', 'development', 'active')""",
            """INSERT INTO systems (id, workspace_id, created_by_id, system_key,
                    market_code, status, current_stage, lifecycle_template_key)
               VALUES (%(system)s, %(workspace)s, %(user)s, 'migration', 'IN',
                       'active', 'context', 'standard')""",
            """INSERT INTO system_versions
                    (id, system_id, version_no, status, created_by_id, created_at)
               VALUES (%(version)s, %(system)s, 1, 'draft', %(user)s, now())""",
            """INSERT INTO artifacts (id, system_id, introduced_in_version_id,
                    created_by_id, kind, ingestion_method, scan_status,
                    extraction_status, artifact_revision, classification, uploaded_at)
               VALUES (%(artifact)s, %(system)s, %(version)s, %(user)s,
                       'context_package', 'generated', 'clean', 'completed', 1,
                       'internal', now())""",
            """INSERT INTO integrations (id, system_id, integration_type, provider_key,
                    endpoint_ref, scope_text, read_only, status)
               VALUES (%(integration)s, %(system)s, 'repository', 'git', '/repo',
                       'local', false, 'active')""",
            """INSERT INTO executions (id, system_id, system_version_id, run_type,
                    status, correlation_id, started_at, input_token_count,
                    output_token_count, state_version, retry_count)
               VALUES (%(execution)s, %(system)s, %(version)s, 'test', 'succeeded',
                       %(execution)s, '2026-11-10T00:00:00Z', 17, 7, 0, 0)""",
            """INSERT INTO code_runs (id, system_id, system_version_id,
                    context_package_id, created_by_id, repo_path, base_sha,
                    worktree_path, state, intent, plan, plan_hash, allowed_paths,
                    check_commands, event_sequence, created_at, updated_at,
                    operation, plan_version, retry_budget, state_version)
               VALUES (%(run)s, %(system)s, %(version)s, %(artifact)s, %(user)s,
                    '/repo', repeat('a', 40), '/worktree', 'workspace_ready',
                    'migration test', '{}', repeat('b', 64), '[]', '[]', 3,
                    now(), now(), 'code_change', 1, 2, 0)""",
            """INSERT INTO code_run_workspaces (id, run_id, integration_id,
                    repository_ref, worktree_path, branch_name, base_sha,
                    cleanup_state, created_at)
               VALUES (%(worktree)s, %(run)s, %(integration)s, '/repo', '/worktree',
                       'test-branch', repeat('a', 40), 'cleanup_pending',
                       '2026-11-10T00:00:00Z')""",
            """INSERT INTO execution_budgets (execution_id, max_attempts,
                    timeout_seconds, token_limit, spend_limit, currency,
                    reserved_amount, actual_amount, input_tokens, output_tokens,
                    updated_at)
               VALUES (%(execution)s, 3, 120, 10000, 10, 'USD', 1, 0.5, 199, 99,
                       '2026-11-10T00:00:00Z')""",
            """INSERT INTO tool_invocations (id, execution_id, integration_id,
                    tool_key, operation, request_hash, response_hash, status,
                    started_at, completed_at)
               VALUES (%(tool)s, %(execution)s, %(integration)s, 'git', repeat('x',90),
                       repeat('c',64), repeat('d',64), 'completed',
                       '2026-11-10T00:00:00Z', '2026-11-10T00:00:01Z')""",
            """INSERT INTO code_check_results (id, run_id, sequence, check_profile,
                    command_text, exit_code, status, started_at, completed_at)
               VALUES (%(check)s, %(run)s, 2, 'local_allowlist_v1',
                       'python -m unittest', 0, 'passed', now(), now())""",
            """INSERT INTO code_run_events (id, run_id, sequence, event_type,
                    payload, correlation_id, created_at)
               VALUES (%(event)s, %(run)s, 2, 'CheckFinished',
                 '{"argv":["python","-m","unittest"],"status":"passed",
                   "exit_code":0,"stdout":"ok","stderr":"","duration_ms":42,
                   "output_truncated":false,"changed_paths":["app.py"]}',
                 %(run)s, now())""",
            """INSERT INTO code_run_events (id, run_id, sequence, event_type,
                    payload, correlation_id, created_at)
               VALUES (%(event_only)s, %(run)s, 3, 'CheckFinished',
                 '{"argv":["python","a file.py"],"status":"failed",
                   "exit_code":1,"stdout":"","stderr":"failure"}',
                 %(run)s, now())""",
        )
        for statement in statements:
            self.connection.execute(statement, self.ids)

    def test_restricted_role_accepts_one_workspace_and_rejects_wrong_key(self) -> None:
        self._migrate("upgrade", "head")
        role = f"aiae_rls_test_{uuid4().hex}"

        async def check() -> None:
            engine = create_async_engine(
                db_config.get_database_url().set(database=self.name),
                connect_args=db_config.asyncpg_connect_args,
            )
            try:
                async with engine.connect() as connection:
                    transaction = await connection.begin()
                    try:
                        await connection.execute(text(f'CREATE ROLE "{role}" NOLOGIN'))
                        await connection.execute(
                            text(f'GRANT USAGE ON SCHEMA public TO "{role}"')
                        )
                        await connection.execute(
                            text(f'GRANT SELECT ON workspaces, systems TO "{role}"')
                        )
                        await connection.execute(text(f'SET LOCAL ROLE "{role}"'))
                        await connection.execute(
                            text(
                                "SELECT set_config('aiae.workspace_key', "
                                "'migration', true)"
                            )
                        )
                        await verify_rls_runtime(connection)
                        self.assertEqual(
                            await connection.scalar(
                                text("SELECT count(*) FROM systems")
                            ),
                            1,
                        )
                        await connection.execute(
                            text(
                                "SELECT set_config('aiae.workspace_key', 'other', true)"
                            )
                        )
                        self.assertEqual(
                            await connection.scalar(
                                text("SELECT count(*) FROM systems")
                            ),
                            0,
                        )
                        with self.assertRaisesRegex(
                            RuntimeError, "configured active workspace"
                        ):
                            await verify_rls_runtime(connection)
                    finally:
                        await transaction.rollback()
            finally:
                await engine.dispose()

        asyncio.run(check())

    def test_upgrade_preserves_evidence_constraints_and_rollback(self) -> None:
        c = self.connection
        old_events = c.execute(
            "SELECT id, payload FROM code_run_events ORDER BY sequence"
        ).fetchall()
        self._migrate("upgrade", "head")
        for table in ("tool_invocations", "execution_budgets", "code_run_workspaces"):
            self.assertIsNone(
                c.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]
            )
        row = c.execute(
            "SELECT input_token_count, budget_input_tokens, budget_output_tokens, "
            "actual_amount FROM executions WHERE id = %s",
            (self.ids["execution"],),
        ).fetchone()
        self.assertEqual(row[:3], (17, 199, 99))
        self.assertEqual(float(row[3]), 0.5)
        self.assertEqual(
            c.execute(
                "SELECT worktree_id, branch_name, cleanup_state, "
                "repository_integration_id "
                "FROM code_runs WHERE id = %s",
                (self.ids["run"],),
            ).fetchone(),
            (
                self.ids["worktree"],
                "test-branch",
                "cleanup_pending",
                self.ids["integration"],
            ),
        )
        self.assertEqual(
            c.execute(
                "SELECT status, tool_status, operation_type FROM execution_operations "
                "WHERE id = %s",
                (self.ids["tool"],),
            ).fetchone(),
            ("succeeded", "completed", "x" * 90),
        )
        self.assertEqual(
            c.execute(
                "SELECT details->>'stdout' FROM code_check_results WHERE id = %s",
                (self.ids["check"],),
            ).fetchone()[0],
            "ok",
        )
        self.assertEqual(
            c.execute(
                "SELECT command_text FROM code_check_results WHERE id = %s",
                (self.ids["event_only"],),
            ).fetchone()[0],
            "'python' 'a file.py'",
        )
        self.assertEqual(
            c.execute(
                "SELECT id, payload FROM code_run_events ORDER BY sequence"
            ).fetchall(),
            old_events,
        )
        self.assertIsNotNone(c.execute("SELECT last_login_at FROM users").fetchone()[0])
        with self.assertRaises(psycopg.errors.CheckViolation):
            c.execute(
                "UPDATE executions SET actual_amount = 11 WHERE id = %s",
                (self.ids["execution"],),
            )
        with self.assertRaises(psycopg.errors.CheckViolation):
            c.execute(
                "UPDATE code_runs SET cleanup_state = 'cleaned' WHERE id = %s",
                (self.ids["run"],),
            )
        with self.assertRaises(psycopg.Error):
            c.execute(
                "UPDATE code_check_results SET details = '{}' WHERE id = %s",
                (self.ids["check"],),
            )
        self._migrate("downgrade", "20261103_16")
        self.assertEqual(
            c.execute(
                "SELECT status, operation FROM tool_invocations WHERE id = %s",
                (self.ids["tool"],),
            ).fetchone(),
            ("completed", "x" * 90),
        )
        self.assertEqual(
            c.execute(
                "SELECT input_tokens, output_tokens FROM execution_budgets"
            ).fetchone(),
            (199, 99),
        )
        self.assertEqual(
            c.execute("SELECT id, cleanup_state FROM code_run_workspaces").fetchone(),
            (self.ids["worktree"], "cleanup_pending"),
        )
        self._migrate("upgrade", "head")

    def test_conflicting_workspace_aborts_without_dropping_records(self) -> None:
        self.connection.execute(
            "UPDATE code_run_workspaces SET base_sha = %s", ("f" * 40,)
        )
        error = self._migrate("upgrade", "head", succeeds=False)
        self.assertIn("Workspace conflicts", error)
        self.assertEqual(
            self.connection.execute(
                "SELECT count(*) FROM code_run_workspaces"
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.connection.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()[0],
            "20261103_16",
        )


if __name__ == "__main__":
    unittest.main()
