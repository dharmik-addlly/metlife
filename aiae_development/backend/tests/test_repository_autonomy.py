"""Bounded autonomy with real temporary Git objects and deterministic decisions."""

import asyncio
import json
from uuid import uuid4

from pydantic import ValidationError

from model.api.v1.build_code import StartCodeAction
from tests.code_context_fixture import CodeContextFixture
from utils.v1.errors import BadRequestError, ConflictError


def lookup(path):
    return dict(
        decision="needs_context",
        rationale="Need contract",
        context_request={"paths": [path]},
    )


def consult(*roles):
    return dict(
        decision="consult",
        rationale="Check convention",
        consultations=[
            dict(role=role, question="Which value?", paths=["src/service.ts"])
            for role in roles
        ],
    )


class RepositoryAutonomyTests(CodeContextFixture):
    def test_discovery_requires_explicit_opt_in_and_excludes_explicit_grants(self):
        request = dict(
            action="start_code",
            system_version_id=uuid4(),
            context_package_id=uuid4(),
            repository="repo",
            intent="Update service value",
        )
        for params in (
            {},
            {"discover_paths": "true"},
            {"discover_paths": True, "allowed_paths": ["src/service.ts"]},
        ):
            with self.assertRaises(ValidationError):
                StartCodeAction(**request, **params)
        self.assertTrue(StartCodeAction(**request, discover_paths=True).discover_paths)

    async def test_discovered_plan_freezes_only_planned_paths(self):
        self.write("src/AGENTS.md", "Keep exported names stable.")
        self.git("add", "src/AGENTS.md")
        self.git("commit", "-qm", "guidance")
        self.sha = self.git("rev-parse", "HEAD").decode().strip()
        await self.create_plan(discover=True)
        prompt = json.loads(self.provider_calls[-1].messages[0].text)
        self.assertIn("src/AGENTS.md", self.plan_payload["repository_context"]["paths"])
        self.assertNotIn("src/AGENTS.md", prompt["editable_paths"])
        self.assertEqual(self.run.allowed_paths, ["src/service.ts"])
        self.assertEqual(
            list(self.plan_payload["selected_file_hashes"]), self.run.allowed_paths
        )
        await self.edit()
        self.assertEqual(self.run.state, "edits_ready")

    async def test_late_dependency_is_read_only_and_survives_repair(self):
        self.write("contract.ts", "export const LIMIT = 2;\n")
        self.git("add", "contract.ts")
        self.git("commit", "-qm", "contract")
        self.sha = self.git("rev-parse", "HEAD").decode().strip()
        tree = await self.create_plan()

        async def decide(prompt):
            if not prompt.get("inspection"):
                return lookup("contract.ts")
            self.assertEqual(prompt["inspection"]["read"], ["contract.ts"])
            self.assertEqual([f["path"] for f in prompt["files"]], ["src/service.ts"])

        await self.edit(decision=decide)
        self.assertEqual(len(self.edit_calls), 2)
        self.run.state = "repair_ready"
        await self.edit("2", "3")
        self.assertIn(
            "contract.ts",
            [f["path"] for f in self.edit_calls[0]["repository_context"]["files"]],
        )
        self.assertEqual(
            (tree / "contract.ts").read_text(), "export const LIMIT = 2;\n"
        )

    async def test_secret_or_unapproved_write_stops_before_mutation(self):
        await self.create_plan()
        with self.assertRaises(BadRequestError):
            await self.edit(decision=lookup(".env"))
        with self.assertRaises(BadRequestError):
            await self.edit(
                decision=dict(
                    rationale="write test",
                    edits=[
                        dict(
                            path="package.json",
                            expected_sha256="0" * 64,
                            old_text="a",
                            new_text="b",
                        )
                    ],
                )
            )
        self.assertFalse(self.session.changes)

    async def test_ignored_untracked_files_invalidate_workspace(self):
        self.write(".gitignore", "build.tmp\n")
        self.git("add", ".gitignore")
        self.git("commit", "-qm", "ignore")
        self.sha = self.git("rev-parse", "HEAD").decode().strip()
        tree = await self.create_plan()
        (tree / "build.tmp").write_text("unexpected")
        with self.assertRaisesRegex(ConflictError, "outside approved paths"):
            await self.edit()
        self.assertFalse(self.edit_calls)

    async def test_repeated_query_stops_without_patch(self):
        await self.create_plan()
        decision = lookup("package.json")
        decision["context_request"]["queries"] = ["not_found"]
        await self.edit(decision=decision)
        self.assertEqual(self.run.state, "needs_context")
        self.assertEqual(len(self.edit_calls), 2)
        self.assertFalse(self.session.changes)

    async def test_delegates_overlap_deduplicate_and_only_see_selected_source(self):
        await self.create_plan()
        arrived = asyncio.Event()
        delegates = []

        async def decide(prompt):
            if "question" in prompt:
                self.assertEqual(list(prompt["files"]), ["src/service.ts"])
                delegates.append(prompt)
                if len(delegates) == 2:
                    arrived.set()
                await asyncio.wait_for(arrived.wait(), 2)
                return dict(
                    path="src/service.ts",
                    quote="needle = 1",
                    finding="current value is one",
                )
            if "advice" not in prompt:
                return consult("tests", "interfaces", "tests")
            self.assertEqual(
                [r["role"] for r in prompt["advice"]], ["tests", "interfaces"]
            )

        await self.edit(decision=decide)
        self.assertEqual(len(delegates), 2)
        self.assertEqual(self.run.state, "edits_ready")
        self.assertNotIn(
            "current value is one", json.dumps(self.session.events[-1].payload)
        )

    async def test_citation_must_exist(self):
        await self.create_plan()

        async def decide(prompt):
            if "question" in prompt:
                return dict(path="src/service.ts", quote="imagined", finding="unknown")
            return consult("tests")

        with self.assertRaisesRegex(ConflictError, "citation"):
            await self.edit(decision=decide)
        self.assertFalse(self.session.changes)

    async def test_stale_run_cannot_write_even_after_resume(self):
        await self.create_plan()

        def concurrent_transition():
            self.run.state_version += 2

        with self.assertRaisesRegex(ConflictError, "changed during editing"):
            await self.edit(hook=concurrent_transition)
        self.assertFalse(self.session.changes)

    async def test_invalid_anchor_is_corrected_once_before_writes(self):
        await self.create_plan()

        async def decide(prompt):
            if "correction" not in prompt:
                file = prompt["files"][0]
                return dict(
                    rationale="fix",
                    edits=[
                        dict(
                            path=file["path"],
                            expected_sha256=file["sha256"],
                            old_text="missing",
                            new_text="correct",
                        )
                    ],
                )
            self.assertIn("anchor", prompt["correction"])

        await self.edit(decision=decide)
        self.assertEqual(len(self.edit_calls), 2)
        self.assertEqual(len(self.session.changes), 1)

    async def test_candidate_cycle_stops_before_another_patch_or_check(self):
        tree = await self.create_plan()
        await self.edit()
        self.run.state = "repair_ready"
        await self.edit("2", "3")
        self.run.state = "repair_ready"
        await self.edit("3", "2")
        self.assertEqual(self.run.state, "blocked")
        self.assertEqual(len(self.session.changes), 2)
        self.assertIn("needle = 3", (tree / "src/service.ts").read_text())
