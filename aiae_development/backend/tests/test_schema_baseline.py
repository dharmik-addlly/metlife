"""Verify the AIAE baseline on disposable PostgreSQL databases."""

import asyncio
import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from config.v1.agent_run_config import agent_run_config
from config.v1.database_config import db_config
from core.v1.services.agents.graph import definition
from core.v1.services.agents.graph.checkpoints import PostgresStore, ThreadRouter
from core.v1.services.agents.runtime.budget import BudgetExhausted, ProjectBudget
from core.v1.services.agents.runtime.state import create_context_state
from core.v1.services.agents.runtime.transitions import Transition
from model.database.v1 import Base
from utils.v1.connections.schema import verify_rls_runtime
from utils.v1.errors import ConflictError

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

    def test_budget_remains_atomic_across_workers_and_restart(self) -> None:
        _, system, version = self._seed_workspace()

        async def check():
            engine = create_async_engine(
                db_config.get_database_url().set(database=self.name),
                connect_args=db_config.asyncpg_connect_args,
            )
            sessions = async_sessionmaker(engine, expire_on_commit=False)

            async def reserve(key):
                budget = ProjectBudget(system, version, False, sessions)
                async with budget.locked() as (ledger, now):
                    ledger.reserve(
                        key, "build_agent", "one", key, False, 250000, 20, now
                    )

            try:
                results = await asyncio.gather(
                    reserve("left"), reserve("right"), return_exceptions=True
                )
                self.assertEqual(results.count(None), 1, results)
                self.assertEqual(
                    sum(isinstance(e, BudgetExhausted) for e in results), 1
                )
                restart = ProjectBudget(system, version, True, sessions)
                async with restart.locked() as (ledger, _):
                    self.assertFalse(ledger.authorized_extension)
                    self.assertEqual(len(ledger.charges), 1)
                    key = next(iter(ledger.charges))
                    ledger.reconcile(dict(id=key, input_tokens=20, output_tokens=12))
                await reserve("next")
                async with restart.locked() as (ledger, _):
                    self.assertEqual(len(ledger.charges), 2)
                    self.assertEqual(ledger.charges[key].incoming, 20)
            finally:
                await engine.dispose()

        asyncio.run(check())

    def test_restart_and_competing_native_checkpoints(self) -> None:
        self._seed_workspace()
        workspace = self.connection.execute("SELECT id FROM workspaces").fetchone()[0]
        self.connection.execute("CREATE TABLE checkpoints (thread_id text)")
        self.connection.execute("INSERT INTO checkpoints VALUES ('old')")
        first = Transition(
            thread="new",
            command="work",
            kind="waiting",
            node="review",
            values={"workspace_id": str(workspace)},
            gate={"kind": "review"},
        )

        async def check() -> None:
            engine = create_async_engine(
                db_config.get_database_url().set(database=self.name),
                connect_args=db_config.asyncpg_connect_args,
            )
            try:
                sessions = async_sessionmaker(engine, expire_on_commit=False)
                await PostgresStore(sessions).save(first, None)
                store = PostgresStore(sessions)
                router = ThreadRouter(definition.build_graph(InMemorySaver()), store)
                self.assertEqual(
                    await router.resolve({"configurable": {"thread_id": "old"}}),
                    (router.legacy, None),
                )
                self.assertEqual(
                    await router.resolve({"configurable": {"thread_id": "new"}}),
                    (router.native, first),
                )
                choices = [
                    first.model_copy(update={"id": str(uuid4()), "command": choice})
                    for choice in ("accept", "reject")
                ]
                attempts = await asyncio.gather(
                    *(store.save(head, first.id) for head in choices),
                    return_exceptions=True,
                )
                self.assertEqual(attempts.count(None), 1)
                self.assertIsInstance(attempts[1 - attempts.index(None)], ConflictError)
                self.assertEqual(
                    await PostgresStore(sessions).read(first.thread),
                    choices[attempts.index(None)],
                )
                async with engine.begin() as connection:
                    await connection.execute(
                        text("INSERT INTO checkpoints VALUES ('new')")
                    )
                with self.assertRaises(ConflictError):
                    await router.resolve({"configurable": {"thread_id": "new"}})
            finally:
                await engine.dispose()

        asyncio.run(check())

    def test_resume_after_restart_across_an_engine_switch(self) -> None:
        user, system, version = self._seed_workspace()
        workspace = self.connection.execute("SELECT id FROM workspaces").fetchone()[0]
        self.connection.execute("CREATE TABLE checkpoints (thread_id text)")
        conversation = uuid4()
        state = create_context_state(
            operation="lifecycle",
            workspace_id=workspace,
            actor_id=user,
            system_id=system,
            system_version_id=version,
            conversation_id=conversation,
            correlation_id=uuid4(),
        )
        config = {"configurable": {"thread_id": f"context:{conversation}"}}
        calls = []

        async def clarify(state, step):
            calls.append("clarify")
            return {"phase": "waiting_for_answers", "question_batch_id": "batch"}

        async def answer(state, step):
            self.assertEqual(definition.interrupt({"kind": "answer"}), {"ok": True})
            calls.append("answer")
            return {"phase": "context_draft_started"}

        async def finish(state, step):
            calls.append("finish")
            return {"phase": "completed"}

        async def check():
            engine = create_async_engine(
                db_config.get_database_url().set(database=self.name),
                connect_args=db_config.asyncpg_connect_args,
            )

            def restart():
                store = PostgresStore(
                    async_sessionmaker(engine, expire_on_commit=False)
                )
                return ThreadRouter(definition.build_graph(InMemorySaver()), store)

            try:
                with patch.object(agent_run_config, "AIAE_AGENT_ENGINE", "native"):
                    first = await restart().ainvoke(
                        state,
                        config=config,
                        context=SimpleNamespace(correlation_id=uuid4()),
                    )
                self.assertEqual(first["__interrupt__"], ({"kind": "answer"},))
                await engine.dispose()
                with patch.object(agent_run_config, "AIAE_AGENT_ENGINE", "legacy"):
                    router = restart()
                    pinned = (await router.aget_state(config)).config
                    command = Command(resume={"ok": True})
                    context = SimpleNamespace(correlation_id=uuid4())
                    final = await router.ainvoke(
                        command, config=pinned, context=context
                    )
                    self.assertEqual(final["phase"], "completed")
                    with self.assertRaises(ConflictError):
                        await router.ainvoke(command, config=pinned, context=context)
                self.assertEqual(calls, ["clarify", "answer", "finish"])
            finally:
                await engine.dispose()

        with patch.multiple(
            definition,
            clarification_agent=clarify,
            _answer_gate=answer,
            context_package_agent=finish,
        ):
            asyncio.run(check())

    def test_restricted_role_accepts_one_workspace_and_rejects_wrong_key(self) -> None:
        self._seed_workspace()
        self.connection.execute(
            """INSERT INTO agent_heads(thread_id, workspace_id, checkpoint_id, body)
               SELECT 'rls', id, gen_random_uuid(), '{}'::jsonb FROM workspaces"""
        )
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
                            text(
                                "GRANT SELECT ON workspaces, systems, "
                                f'agent_heads TO "{role}"'
                            )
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
                        self.assertEqual(
                            await connection.scalar(
                                text("SELECT count(*) FROM agent_heads")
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
                        self.assertEqual(
                            await connection.scalar(
                                text("SELECT count(*) FROM agent_heads")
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

        (uid,) = c.execute("SELECT id FROM code_runs").fetchone()
        insert = """INSERT INTO code_run_events
            (id,run_id,sequence,event_type,payload,correlation_id,created_at)
            VALUES (%s,%s,%s,'progress','{}',%s,now())"""
        with psycopg.connect(
            db_config.get_psycopg_connection_string(), dbname=self.name, autocommit=True
        ) as listener:
            listener.execute("LISTEN aiae_notifications_changed")
            with c.transaction(force_rollback=True):
                c.execute(insert, (uuid4(), uid, 1, uuid4()))
            self.assertFalse(list(listener.notifies(timeout=0.1, stop_after=1)))
            with c.transaction():
                for index in (1, 2):
                    c.execute(insert, (uuid4(), uid, index, uuid4()))
            hints = list(listener.notifies(timeout=1, stop_after=2))
            key = "code:" + hashlib.sha256(uid.bytes).hexdigest()
            self.assertEqual([hint.payload for hint in hints], [key])

    def test_agent_commit_hints_exclude_rollbacks_and_heartbeats(self):
        from utils.v1.connections.signals import run_key

        user, system, version = self._seed_workspace()
        uid = uuid4()
        with psycopg.connect(
            db_config.get_psycopg_connection_string(), dbname=self.name, autocommit=True
        ) as listener:
            listener.execute("LISTEN aiae_agent_work")
            listener.execute("LISTEN aiae_notifications_changed")

            def hints(count):
                return {
                    (n.channel, n.payload)
                    for n in listener.notifies(
                        timeout=2 if count else 0.1, stop_after=count or 1
                    )
                }

            insert = """INSERT INTO agent_runs
                (id, system_id, system_version_id, created_by_id, action,
                 request_payload, request_hash, status, event_sequence, attempt_count,
                 correlation_id, created_at, updated_at)
                VALUES (%s, %s, %s, %s, 'chat', '{}', %s, 'queued', 0, 0,
                        %s, now(), now())"""
            args = (uid, system, version, user, "a" * 64, uuid4())
            with self.connection.transaction(force_rollback=True):
                self.connection.execute(insert, args)
            self.assertFalse(hints(0))
            with self.connection.transaction():
                self.connection.execute(insert, args)
                self.assertFalse(hints(0))
            self.assertEqual(hints(1), {("aiae_agent_work", "chat")})
            key = run_key(uid)
            self.connection.execute(
                "UPDATE agent_runs SET status='running',event_sequence=1 WHERE id=%s",
                (uid,),
            )
            self.assertEqual(hints(1), {("aiae_notifications_changed", key)})
            self.connection.execute(
                "UPDATE agent_runs SET lease_expires_at=now() WHERE id=%s", (uid,)
            )
            self.assertFalse(hints(0))
            self.connection.execute(
                "UPDATE agent_runs SET cancel_requested_at=now(), "
                "event_sequence=2 WHERE id=%s",
                (uid,),
            )
            self.assertEqual(
                hints(2),
                {("aiae_agent_work", key), ("aiae_notifications_changed", key)},
            )
