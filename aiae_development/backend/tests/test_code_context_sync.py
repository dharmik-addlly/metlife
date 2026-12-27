"""Planning, coding and repair consume refreshed context and reject stale evidence."""

import json

from tests.code_context_fixture import CodeContextFixture
from utils.v1.errors import ConflictError


class CodeContextSyncTests(CodeContextFixture):
    async def test_planner_and_each_edit_receive_synced_supporting_context(self):
        worktree = await self.create_plan()
        supplied = json.loads(self.provider_calls[-1].messages[0].text)
        self.assertEqual(supplied["editable_paths"], ["src/service.ts"])
        expected = {
            "src/service.ts",
            "tests/service.test.ts",
            "AGENTS.md",
            "package.json",
        }
        self.assertEqual(
            {f["path"] for f in supplied["repository_context"]["files"]}, expected
        )
        self.assertEqual(
            set(self.plan_payload["repository_context"]["paths"]), expected
        )
        await self.edit()
        self.assertNotIn(
            "src/service.ts",
            {
                file["path"]
                for file in self.edit_calls[0]["repository_context"]["files"]
            },
        )
        self.assertIn("needle = 2", (worktree / "src/service.ts").read_text())
        self.assertEqual(
            (self.repo / "src/service.ts").read_text(), "export const needle = 1;\n"
        )
        self.run.state = "repair_ready"
        await self.edit(before="2", after="3")
        self.assertIn("needle = 2", self.edit_calls[0]["files"][0]["content"])
        self.assertIn("needle = 3", (worktree / "src/service.ts").read_text())
        match = self.edit_calls[0]["repository_context"]["search"]["matches"][0]
        self.assertEqual(match["syntax"]["kind"], "declaration")
        self.assertEqual(match["text"], "export const needle = 2;")
        self.assertIn("repository_context", self.events.call_args.args[3])

    async def test_modified_dependency_blocks_before_model_or_patch(self):
        worktree = await self.create_plan()
        (worktree / "package.json").write_text('{"changed":true}')
        with self.assertRaisesRegex(ConflictError, "outside approved paths"):
            await self.edit()
        self.assertEqual(self.edit_calls, [])
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())

    async def test_dependency_change_during_generation_blocks_patch(self):
        worktree = await self.create_plan()

        def mutate():
            (worktree / "package.json").write_text('{"changed":true}')

        with self.assertRaisesRegex(ConflictError, "context changed"):
            await self.edit(hook=mutate)
        self.assertEqual(len(self.edit_calls), 1)
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())
        self.session.add.assert_not_called()

    async def test_stale_commit_blocks_before_edit_and_during_planning(self):
        await self.create_plan()
        self.write("new.ts", "new")
        self.git("add", ".")
        self.git("commit", "-qm", "new commit")
        with self.assertRaisesRegex(ConflictError, "HEAD changed"):
            await self.edit()
        self.assertEqual(self.edit_calls, [])

    async def test_commit_moving_during_model_plan_does_not_persist_plan(self):
        def move_head():
            self.write("new.ts", "new")
            self.git("add", ".")
            self.git("commit", "-qm", "new commit")

        with self.assertRaisesRegex(ConflictError, "HEAD changed"):
            await self.create_plan(plan_hook=move_head)
        self.session.add.assert_not_called()

    async def test_missing_snapshot_and_changed_approved_context_require_replanning(
        self,
    ):
        worktree = await self.create_plan()
        self.plan_payload.pop("repository_context")
        with self.assertRaisesRegex(ConflictError, "no repository context snapshot"):
            await self.edit()
        self.package.checksum_sha256 = "changed"
        with self.assertRaisesRegex(ConflictError, "Context Package changed"):
            await self.edit()
        self.assertIn("needle = 1", (worktree / "src/service.ts").read_text())
