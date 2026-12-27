"""Integration checks for the code agent's Git and patch safety boundaries."""

import hashlib
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.code_change.edit_transaction import apply_prepared, prepare_edits
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_change import CodeEdit, CodeRunCreate
from utils.v1.errors import AuthorizationError, BadRequestError, ConflictError


class CodeChangeRepositoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "registered" / "pilot"
        self.repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.invalid"],
            cwd=self.repo,
            check=True,
        )
        subprocess.run(
            ["git", "config", "user.name", "AIAE Test"], cwd=self.repo, check=True
        )
        (self.repo / "feature.py").write_text("VALUE = 1\n")
        (self.repo / "other.py").write_text("OTHER = 1\n")
        subprocess.run(["git", "add", "."], cwd=self.repo, check=True)
        subprocess.run(["git", "commit", "-qm", "base"], cwd=self.repo, check=True)
        self.env = patch.dict(
            os.environ,
            {
                "AIAE_CODE_REPO_ROOT": str(self.root / "registered"),
                "AIAE_CODE_WORKTREE_ROOT": str(self.root / "worktrees"),
            },
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    async def test_pinned_worktree_and_hash_guard_preserve_source_checkout(
        self,
    ) -> None:
        repository = await LocalRepository.open("pilot")
        base_sha, hashes = await repository.snapshot(["feature.py"])
        (self.repo / "feature.py").write_text("VALUE = 99\n")
        worktree = await repository.create_worktree(uuid4(), base_sha)
        self.assertEqual((worktree / "feature.py").read_text(), "VALUE = 1\n")

        with self.assertRaises(ConflictError):
            prepare_edits(
                worktree,
                [
                    CodeEdit(
                        path="feature.py",
                        expected_sha256="0" * 64,
                        old_text="VALUE = 1",
                        new_text="VALUE = 2",
                    )
                ],
                ["feature.py"],
            )
        self.assertEqual((worktree / "feature.py").read_text(), "VALUE = 1\n")

        prepared = prepare_edits(
            worktree,
            [
                CodeEdit(
                    path="feature.py",
                    expected_sha256=hashes["feature.py"],
                    old_text="VALUE = 1",
                    new_text="VALUE = 2",
                )
            ],
            ["feature.py"],
        )
        self.assertEqual((worktree / "feature.py").read_text(), "VALUE = 1\n")
        changes = apply_prepared(worktree, prepared)
        self.assertEqual(
            changes[0]["after_sha256"], hashlib.sha256(b"VALUE = 2\n").hexdigest()
        )
        paths, diff = await LocalRepository.diff(worktree, ["feature.py"])
        self.assertEqual(paths, ["feature.py"])
        self.assertIn("+VALUE = 2", diff)
        self.assertEqual((self.repo / "feature.py").read_text(), "VALUE = 99\n")

    async def test_out_of_scope_and_symlink_edits_do_not_write(self) -> None:
        repository = await LocalRepository.open("pilot")
        base_sha, hashes = await repository.snapshot(["feature.py", "other.py"])
        worktree = await repository.create_worktree(uuid4(), base_sha)
        with self.assertRaises(BadRequestError):
            prepare_edits(
                worktree,
                [
                    CodeEdit(
                        path="other.py",
                        expected_sha256=hashes["other.py"],
                        old_text="OTHER = 1",
                        new_text="OTHER = 2",
                    )
                ],
                ["feature.py"],
            )
        with self.assertRaises(BadRequestError):
            prepare_edits(
                worktree,
                [
                    CodeEdit(
                        path="../feature.py",
                        expected_sha256=hashes["feature.py"],
                        old_text="VALUE = 1",
                        new_text="VALUE = 2",
                    )
                ],
                ["feature.py"],
            )
        (worktree / "feature.py").unlink()
        (worktree / "feature.py").symlink_to(self.repo / "feature.py")
        with self.assertRaises(BadRequestError):
            prepare_edits(
                worktree,
                [
                    CodeEdit(
                        path="feature.py",
                        expected_sha256=hashes["feature.py"],
                        old_text="VALUE = 1",
                        new_text="VALUE = 2",
                    )
                ],
                ["feature.py"],
            )

    async def test_review_rejects_untracked_or_unapproved_changes(self) -> None:
        repository = await LocalRepository.open("pilot")
        base_sha, _ = await repository.snapshot(["feature.py"])
        worktree = await repository.create_worktree(uuid4(), base_sha)
        (worktree / "other.py").write_text("OTHER = 2\n")
        with self.assertRaises(ConflictError):
            await LocalRepository.diff(worktree, ["feature.py"])
        (worktree / "other.py").write_text("OTHER = 1\n")
        (worktree / "rogue.txt").write_text("untracked")
        with self.assertRaises(ConflictError):
            await LocalRepository.diff(worktree, ["feature.py"])

    async def test_plan_gate_blocks_editor_and_repository_grant_is_exact(self) -> None:
        system_id = uuid4()
        run_id = uuid4()
        provider = SimpleNamespace(
            generate=lambda _request: self.fail("provider called")
        )
        with (
            patch.object(
                CodeChangeService,
                "_load",
                return_value=SimpleNamespace(state="awaiting_plan_approval"),
            ),
            self.assertRaises(ConflictError),
        ):
            await CodeChangeService.edit(
                object(), object(), system_id, run_id, provider, uuid4()
            )
        with (
            patch.dict(
                os.environ,
                {
                    "APP_ENVIRONMENT": "development",
                    "AIAE_CODE_PILOT_ENABLED": "true",
                    "AIAE_CODE_REPOSITORIES": '{"'
                    + str(system_id)
                    + '":["other-repository"]}',
                },
            ),
            self.assertRaises(AuthorizationError),
        ):
            await CodeChangeService._repository(system_id, "pilot")

    async def test_arbitrary_shell_profile_is_rejected_at_api_boundary(self) -> None:
        with self.assertRaises(ValidationError):
            CodeRunCreate(
                system_version_id=uuid4(),
                context_package_id=uuid4(),
                repository="pilot",
                intent="Implement the approved feature",
                allowed_paths=["feature.py"],
                check_commands=[["sh", "-c", "curl example.com"]],
            )
