"""Verify the AIAE baseline on disposable PostgreSQL databases."""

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
from model.database.v1 import Base
from utils.v1.connections.schema import verify_rls_runtime

BACKEND_ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(
    os.environ.get("AIAE_TEST_MIGRATIONS") == "1",
    "Set AIAE_TEST_MIGRATIONS=1 with a role allowed to create test databases",
)
class SchemaBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.name = f"aiae_migration_{uuid4().hex}"
        self.admin = psycopg.connect(
            db_config.get_psycopg_connection_string(), autocommit=True
        )
        self.admin.execute(
            sql.SQL("CREATE DATABASE {}").format(sql.Identifier(self.name))
        )
        self.addCleanup(self._drop_database)
        self._migrate("upgrade", "head")
        self.connection = psycopg.connect(
            db_config.get_psycopg_connection_string(), dbname=self.name, autocommit=True
        )
        self.addCleanup(self.connection.close)

    def _drop_database(self) -> None:
        self.admin.execute(
            sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(self.name))
        )
        self.admin.close()

    def _migrate(self, *arguments: str) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-c", "alembic.ini", *arguments],
            cwd=BACKEND_ROOT,
            env={**os.environ, "POSTGRES_DB_NAME": self.name},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def _seed_workspace(self) -> tuple:
        user_id = uuid4()
        workspace_id = uuid4()
        system_id = uuid4()
        version_id = uuid4()
        self.connection.execute(
            """INSERT INTO users (id, tenant_id, object_id, email, status)
               VALUES (%s, 'tenant', 'object', 'baseline@example.com', 'active')""",
            (user_id,),
        )
        self.connection.execute(
            """INSERT INTO workspaces (id, workspace_key, region_code,
                   environment, status)
               VALUES (%s, 'baseline-test', 'IN', 'development', 'active')""",
            (workspace_id,),
        )
        self.connection.execute(
            """INSERT INTO systems (id, workspace_id, created_by_id, system_key,
                   market_code, status, current_stage, lifecycle_template_key)
               VALUES (%s, %s, %s, 'baseline-test', 'IN', 'active',
                   'context', 'standard')""",
            (system_id, workspace_id, user_id),
        )
        self.connection.execute(
            """INSERT INTO system_versions (id, system_id, version_no, status,
                   created_by_id, created_at)
               VALUES (%s, %s, 1, 'draft', %s, now())""",
            (version_id, system_id, user_id),
        )
        return user_id, system_id, version_id

    def test_upgrade_from_either_legacy_revision(self) -> None:
        user, system, _ = self._seed_workspace()
        self.connection.execute(
            """INSERT INTO access_assignments
               (id, user_id, system_id, role_key, is_primary, status,
                assigned_by_id, assigned_at)
               VALUES (%s, %s, %s, 'business_owner', true, 'active', %s, now())""",
            (uuid4(), user, system, user),
        )
        for has_answer_column in (True, False):
            with self.subTest(has_answer_column=has_answer_column):
                self._migrate("downgrade", "20261210_01")
                if not has_answer_column:
                    self.connection.execute(
                        "ALTER TABLE messages DROP COLUMN review_answer_body"
                    )
                self._migrate("upgrade", "head")
                self.connection.execute(
                    "SELECT review_answer_body FROM messages LIMIT 0"
                )
                owners = self.connection.execute(
                    """SELECT user_id FROM access_assignments
                       WHERE system_id = %s AND role_key = 'project_owner'""",
                    (system,),
                ).fetchall()
                self.assertEqual(owners, [(user,)] if has_answer_column else [])

    def test_baseline_matches_models_and_can_be_reapplied(self) -> None:
        self._migrate("check")
        columns = self.connection.execute(
            """SELECT table_name, column_name FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name <> 'alembic_version'"""
        ).fetchall()
        self.assertEqual(
            set(columns),
            {
                (table.name, column.name)
                for table in Base.metadata.tables.values()
                for column in table.columns
            },
        )
        self.connection.execute("CREATE TABLE public.external_test_table (id int)")
        self._migrate("downgrade", "base")
        tables = self.connection.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
        self.assertEqual(set(tables), {("alembic_version",), ("external_test_table",)})
        self._migrate("upgrade", "head")

    def test_restricted_role_accepts_one_workspace_and_rejects_wrong_key(self) -> None:
        self._seed_workspace()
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
                                "'baseline-test', true)"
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

    def test_code_run_guards_reject_invalid_state_and_partial_worktree(self) -> None:
        user, system, version = self._seed_workspace()
        artifact = uuid4()
        c = self.connection
        c.execute(
            """INSERT INTO artifacts (id, system_id, introduced_in_version_id,
                   created_by_id, kind, ingestion_method, scan_status,
                   extraction_status, artifact_revision, classification, uploaded_at)
               VALUES (%s, %s, %s, %s, 'context_package', 'generated', 'clean',
                   'completed', 1, 'internal', now())""",
            (artifact, system, version, user),
        )
        c.execute(
            """INSERT INTO code_runs (id, system_id, system_version_id,
                   context_package_id, created_by_id, repo_path, base_sha, state,
                   intent, plan, plan_hash, allowed_paths, check_commands,
                   event_sequence, created_at, updated_at, operation, state_version)
               VALUES (%s, %s, %s, %s, %s, '/repo', repeat('a', 40), 'created',
                   'baseline test', '{}', repeat('b', 64), '[]', '[]', 0, now(), now(),
                   'code_change', 0)""",
            (uuid4(), system, version, artifact, user),
        )
        with self.assertRaises(psycopg.errors.CheckViolation):
            c.execute("UPDATE code_runs SET worktree_path = '/incomplete'")
        with self.assertRaises(psycopg.errors.RaiseException):
            c.execute("UPDATE code_runs SET state = 'planning'")
        self.assertEqual(
            c.execute("SELECT state FROM code_runs").fetchone(), ("created",)
        )
