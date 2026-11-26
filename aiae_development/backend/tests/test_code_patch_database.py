"""Real PostgreSQL recovery and approval authority checks."""

import hashlib
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from sqlalchemy import select

from core.v1.services.code_change.edit_authority import require_edit_authority
from core.v1.services.code_change.patch_commit import commit_patch
from core.v1.services.code_change.patch_journal import journal_path
from core.v1.services.code_change.service import CodeChangeService
from model.api.v1.code_edit import CodeEditProposal
from model.database.v1 import (
    CodeFileChange,
)
from tests.code_patch_database_fixture import CodePatchDatabaseFixture
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import ConflictError


class CodePatchDatabaseTests(CodePatchDatabaseFixture):
    def proposal(self):
        content = (self.worktree / "src/service.ts").read_bytes()
        return CodeEditProposal(
            rationale="Apply the approved behavior",
            edits=[
                {
                    "path": "src/service.ts",
                    "expected_sha256": hashlib.sha256(content).hexdigest(),
                    "old_text": "needle = 1",
                    "new_text": "needle = 2",
                }
            ],
        )

    async def apply(self):
        await commit_patch(
            CodeChangeService,
            self.session,
            self.principal,
            self.code_run,
            self.repository,
            self.proposal(),
            {"files": [], "queries": [], "gaps": []},
            1,
            {"model": "controlled-test"},
            uuid4(),
        )

    async def test_committed_patch_is_retained_with_real_json_event_lookup(self):
        await self.apply()
        changes = (
            await self.session.scalars(
                select(CodeFileChange).where(CodeFileChange.run_id == self.code_run.id)
            )
        ).all()
        self.assertEqual(len(changes), 1)
        self.assertIn("needle = 2", (self.worktree / "src/service.ts").read_text())
        self.assertFalse(journal_path(self.repository, self.code_run).exists())

    async def test_failed_commit_restores_files_and_actual_database_state(self):
        with (
            patch.object(
                self.session,
                "commit",
                AsyncMock(side_effect=RuntimeError("database unavailable")),
            ),
            self.assertRaisesRegex(RuntimeError, "database unavailable"),
        ):
            await self.apply()
        self.assertEqual(self.code_run.state, "workspace_ready")
        self.assertIn("needle = 1", (self.worktree / "src/service.ts").read_text())
        self.assertFalse(
            (
                await self.session.scalars(
                    select(CodeFileChange).where(
                        CodeFileChange.run_id == self.code_run.id
                    )
                )
            ).all()
        )
        await self.apply()
        self.assertEqual(self.code_run.state, "edits_ready")

    async def test_current_approval_hash_and_status_are_rechecked(self):
        await require_edit_authority(
            CodeChangeService, self.session, self.principal, self.code_run, lock=True
        )
        self.plan_approval.invalidated_at = datetime.now(UTC)
        self.plan_approval.status = ApprovalStatus.INVALIDATED
        await self.session.flush()
        with self.assertRaisesRegex(ConflictError, "approval changed"):
            await require_edit_authority(
                CodeChangeService,
                self.session,
                self.principal,
                self.code_run,
                lock=True,
            )

    async def test_context_deferral_persists_without_source_changes(self):
        CodeChangeService._set_state(self.code_run, "needs_context")
        await self.session.commit()
        await self.session.refresh(self.code_run)
        self.assertEqual(self.code_run.state, "needs_context")
        self.assertIn("needle = 1", (self.worktree / "src/service.ts").read_text())
