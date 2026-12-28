"""Real Git checks for pinned search and complete source evidence."""

import json
from unittest.mock import patch

from pydantic import ValidationError

from core.v1.services.code_change import context_discovery
from core.v1.services.code_change.context_sync import prepare_context
from core.v1.services.code_change.repository_context import (
    read_context_files,
    verify_context,
)
from core.v1.services.code_change.repository_search import (
    repository_inventory,
    search_repository,
)
from model.api.v1.code_context import RepositorySelection
from tests.repository_fixture import RepositoryFixture
from utils.v1.errors import BadRequestError, ConflictError


class RepositoryContextTests(RepositoryFixture):
    def test_compact_discovery_retains_every_visible_path_and_size(self):
        items = [
            {"path": path, "bytes": i}
            for i, path in enumerate(
                ["AGENTS.md", "lib/a.py", "app/a.py", "src/d ir/文.py"]
                + [f"src/library/service{i}.ts" for i in range(200)]
            )
        ]
        packed = context_discovery._compact_inventory(items)
        decoded = {
            folder + name: size
            for folder, files in packed.items()
            for name, size in files.items()
        }
        self.assertEqual(decoded, {row["path"]: row["bytes"] for row in items})
        self.assertLess(len(json.dumps(packed)), len(json.dumps(items)) * 0.6)

    async def test_search_is_pinned_and_empty_matches_are_normal(self):
        self.write("src/service.ts", "DIRTY = needle\n")
        result = await search_repository(
            self.repo, self.sha, ["src/service.ts"], ["needle"]
        )
        self.assertEqual(
            result["matches"],
            [
                {
                    "path": "src/service.ts",
                    "line": 1,
                    "text": "export const needle = 1;",
                    "text_truncated": False,
                }
            ],
        )
        self.assertEqual(result["base_sha"], self.sha)
        empty = await search_repository(
            self.repo, self.sha, ["src/service.ts"], ["absent"]
        )
        self.assertEqual(empty["matches"], [])
        self.assertIn("DIRTY", (self.repo / "src/service.ts").read_text())

    async def test_literal_paths_queries_and_binary_exclusion(self):
        self.write("a[1]:x.txt", "--recurse-submodules\n.*needle\n")
        self.write("a1:x.txt", "OUTSIDE\n")
        (self.repo / "binary.dat").write_bytes(b"\0needle\n")
        self.git("add", ".")
        self.git("commit", "-qm", "special names")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        result = await search_repository(
            self.repo,
            sha,
            ["a[1]:x.txt", "binary.dat"],
            ["--recurse-submodules", ".*needle"],
        )
        self.assertEqual([m["line"] for m in result["matches"]], [1, 2])
        self.assertTrue(all(m["path"] == "a[1]:x.txt" for m in result["matches"]))
        no_regex = await search_repository(
            self.repo, sha, ["src/service.ts"], [".*needle"]
        )
        self.assertEqual(no_regex["matches"], [])
        with self.assertRaises(ConflictError):
            await search_repository(self.repo, "0" * 40, ["a[1]:x.txt"], ["needle"])

    async def test_inventory_excludes_sensitive_symlink_and_oversized_files(self):
        self.write("large.lock", "x" * 100_001)
        self.git("add", ".")
        self.git("commit", "-qm", "large file")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        inventory = await repository_inventory(self.repo, sha)
        paths = {item["path"] for item in inventory}
        self.assertEqual(
            paths,
            {"AGENTS.md", "package.json", "src/service.ts", "tests/service.test.ts"},
        )
        for path in ("../secret", ".env", ".npmrc", "service.key"):
            with self.subTest(path=path), self.assertRaises(BadRequestError):
                await search_repository(self.repo, sha, [path], ["needle"])
        for query in ("\n", "test\0value", "  "):
            with self.subTest(query=query), self.assertRaises(ValidationError):
                RepositorySelection(queries=[query])
        with self.assertRaises(BadRequestError):
            await repository_inventory(self.repo, "HEAD")

    async def test_discovery_reads_related_tests_and_project_conventions(self):
        provider = self.provider()
        evidence, audit = await prepare_context(
            self.repository,
            self.sha,
            "Change the existing needle behavior",
            ["src/service.ts"],
            "Approved behavior",
            provider,
        )
        paths = {file["path"] for file in evidence["files"]}
        self.assertEqual(
            paths,
            {"src/service.ts", "package.json", "AGENTS.md", "tests/service.test.ts"},
        )
        self.assertEqual(set(audit["file_hashes"]), paths)
        self.assertNotIn("files", audit)
        supplied = json.loads(provider.generate.call_args.args[0].messages[0].text)
        self.assertIn("inventory", supplied)
        self.assertNotIn("PRIVATE_TOKEN", json.dumps(supplied))
        with self.assertRaises(BadRequestError):
            await prepare_context(
                self.repository,
                self.sha,
                "Change behavior",
                ["src/service.ts"],
                "",
                self.provider(paths=["../secret"]),
            )
        with self.assertRaisesRegex(ConflictError, "Required repository context"):
            await prepare_context(
                self.repository,
                self.sha,
                "Change behavior",
                ["src/service.ts"],
                "",
                self.provider(gaps=["Missing required API contract"]),
            )

    async def test_full_file_tail_is_visible_and_context_budget_fails_explicitly(self):
        self.write("src/service.ts", "// padding\n" * 1500 + "needle tail\n")
        self.git("add", ".")
        self.git("commit", "-qm", "long source")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        files = await read_context_files(self.repo, sha, ["src/service.ts"])
        self.assertTrue(files[0]["content"].endswith("needle tail\n"))
        self.assertGreater(len(files[0]["content"]), 12_000)
        with (
            patch(
                "core.v1.services.code_change.repository_context.git_bytes",
                return_value=(b"f" * 40 + b" blob 90000\n" + b"x" * 90_000 + b"\n") * 3,
            ),
            self.assertRaisesRegex(ConflictError, "200 KB"),
        ):
            await read_context_files(self.repo, sha, ["a", "b", "c"])

    async def test_incomplete_blob_batch_is_rejected(self):
        with (
            patch(
                "core.v1.services.code_change.repository_context.git_bytes",
                return_value=b"malformed",
            ),
            self.assertRaisesRegex(ConflictError, "Invalid Git blob"),
        ):
            await read_context_files(self.repo, self.sha, ["a", "b"])

    async def test_changed_dependencies_head_and_symlinks_block_edits(self):
        worktree = await self.repository.create_worktree(
            __import__("uuid").uuid4(), self.sha
        )
        files = await read_context_files(
            worktree, self.sha, ["src/service.ts", "package.json"], working=True
        )
        hashes = {file["path"]: file["sha256"] for file in files}
        await verify_context(self.repo, worktree, self.sha, hashes)
        target = worktree / "package.json"
        original = target.read_bytes()
        target.write_text("changed")
        with self.assertRaisesRegex(ConflictError, "context changed"):
            await verify_context(self.repo, worktree, self.sha, hashes)
        target.write_bytes(original)
        target.unlink()
        target.symlink_to(self.repo / "package.json")
        with self.assertRaisesRegex(ConflictError, "outside the worktree"):
            await verify_context(self.repo, worktree, self.sha, hashes)
        target.unlink()
        target.write_bytes(original)
        self.write("new.ts", "new")
        self.git("add", ".")
        self.git("commit", "-qm", "head changed")
        with self.assertRaisesRegex(ConflictError, "HEAD changed"):
            await verify_context(self.repo, worktree, self.sha, hashes)
