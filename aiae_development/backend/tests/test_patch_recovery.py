"""Crash recovery reconciles prepared source bytes with durable patch audit events."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.code_change.edit_transaction import apply_prepared, prepare_edits
from core.v1.services.code_change.patch_journal import (
    journal_path,
    recover_journal,
    save_journal,
)
from model.api.v1.code_edit import CodeEdit
from tests.repository_fixture import RepositoryFixture
from utils.v1.errors import ConflictError


class PatchRecoveryTests(RepositoryFixture):
    async def prepare(self):
        run = SimpleNamespace(
            id=uuid4(),
            base_sha=self.sha,
            plan_hash="1" * 64,
            plan={"files": ["src/service.ts"]},
        )
        worktree = await self.repository.create_worktree(run.id, self.sha)
        run.worktree_path = str(worktree)
        import hashlib

        target = worktree / "src/service.ts"
        target.chmod(0o755)
        edits = prepare_edits(
            worktree,
            [
                CodeEdit(
                    path="src/service.ts",
                    expected_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
                    old_text="needle = 1",
                    new_text="needle = 2",
                )
            ],
            run.plan["files"],
        )
        patch_id = save_journal(self.repository, run, edits)
        return run, worktree, edits, patch_id

    async def test_uncommitted_patch_is_restored_after_worker_interruption(self):
        run, worktree, edits, patch_id = await self.prepare()
        apply_prepared(worktree, edits, patch_id)
        await recover_journal(
            SimpleNamespace(scalar=AsyncMock(return_value=None)), run, self.repository
        )
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())
        self.assertEqual((worktree / "src/service.ts").stat().st_mode & 0o777, 0o755)
        self.assertFalse(journal_path(self.repository, run).exists())

    async def test_committed_patch_survives_a_lost_commit_acknowledgment(self):
        run, worktree, edits, patch_id = await self.prepare()
        apply_prepared(worktree, edits, patch_id)
        session = SimpleNamespace(
            scalar=AsyncMock(
                return_value=SimpleNamespace(payload={"patch_id": patch_id})
            )
        )
        await recover_journal(session, run, self.repository)
        self.assertIn("needle = 2", (worktree / "src/service.ts").read_text())
        self.assertFalse(journal_path(self.repository, run).exists())

    async def test_recovery_preserves_unrelated_external_changes(self):
        run, worktree, edits, patch_id = await self.prepare()
        apply_prepared(worktree, edits, patch_id)
        (worktree / "src/service.ts").write_text("external change\n")
        with self.assertRaisesRegex(ConflictError, "unrelated source"):
            await recover_journal(
                SimpleNamespace(scalar=AsyncMock(return_value=None)),
                run,
                self.repository,
            )
        self.assertEqual((worktree / "src/service.ts").read_text(), "external change\n")
        self.assertTrue(journal_path(self.repository, run).exists())

    async def test_partial_owned_staging_file_is_cleaned_before_retry(self):
        run, worktree, edits, patch_id = await self.prepare()
        target = worktree / "src/service.ts"
        staging = target.with_name(f".{target.name}.{patch_id}.aiae-tmp")
        staging.write_bytes(edits[0].after[:10])
        await recover_journal(
            SimpleNamespace(scalar=AsyncMock(return_value=None)), run, self.repository
        )
        self.assertFalse(staging.exists())
        self.assertEqual(target.read_bytes(), edits[0].before)
