"""Safe abstention and stale approval regression checks."""

from uuid import uuid4

from pydantic import ValidationError

from core.v1.services.code_change.patch_journal import journal_path
from model.api.v1.code_edit import CodeEdit, CodeEditProposal
from tests.code_context_fixture import CodeContextFixture
from utils.v1.errors import ConflictError


class EditDecisionTests(CodeContextFixture):
    async def test_model_can_request_context_or_stop_without_a_patch(self):
        worktree = await self.create_plan()
        source = (worktree / "src/service.ts").read_bytes()
        for decision in ("needs_context", "blocked"):
            self.run.state = "workspace_ready"
            output = {
                "decision": decision,
                "rationale": "Required contract is missing",
                "edits": [],
            }
            if decision == "needs_context":
                output["context_request"] = {
                    "paths": [],
                    "queries": [],
                    "gaps": ["Need API contract"],
                }
            result = await self.edit(decision=output)
            self.assertEqual(result.state, decision)
            self.assertEqual((worktree / "src/service.ts").read_bytes(), source)
            self.assertFalse(self.session.changes)
            self.assertFalse(journal_path(self.repository, self.run).exists())

    async def test_no_op_and_inconsistent_edit_decisions_are_rejected(self):
        with self.assertRaises(ValidationError):
            CodeEdit(
                path="a", expected_sha256="1" * 64, old_text="same", new_text="same"
            )
        with self.assertRaises(ValidationError):
            CodeEditProposal(decision="edit", rationale="Cannot find source", edits=[])
        with self.assertRaises(ValidationError):
            CodeEditProposal(decision="needs_context", rationale="Need a contract")
        self.assertEqual(
            CodeEditProposal(decision="blocked", rationale="Unsafe scope").edits, []
        )

    async def test_context_change_during_generation_prevents_writes(self):
        worktree = await self.create_plan()
        with self.assertRaisesRegex(ConflictError, "Context Package changed"):
            await self.edit(
                hook=lambda: setattr(self.package, "checksum_sha256", "changed")
            )
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())
        self.assertFalse(self.session.changes)

    async def test_version_or_plan_approval_change_during_generation_prevents_writes(
        self,
    ):
        worktree = await self.create_plan()
        with self.assertRaisesRegex(ConflictError, "Working version changed"):
            await self.edit(
                hook=lambda: setattr(self.session, "current_version", uuid4())
            )
        self.session.current_version = self.run.system_version_id
        with self.assertRaisesRegex(ConflictError, "Code plan approval changed"):
            await self.edit(hook=lambda: setattr(self.session, "plan_approved", False))
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())

    async def test_failed_database_commit_restores_source_and_preserves_retry(self):
        worktree = await self.create_plan()
        self.session.saved = (
            self.run.state,
            self.run.event_sequence,
            self.run.state_version,
        )
        self.session.commit.side_effect = RuntimeError("simulated database failure")
        with self.assertRaisesRegex(RuntimeError, "database failure"):
            await self.edit()
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())
        self.assertFalse(journal_path(self.repository, self.run).exists())
        self.assertFalse(self.session.changes)
        self.session.commit.side_effect = self.session.persist
        await self.edit()
        self.assertIn("needle = 2", (worktree / "src/service.ts").read_text())
