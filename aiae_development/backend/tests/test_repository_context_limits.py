"""Incomplete repository evidence stops planning before changes are made."""

from core.v1.services.code_change.context_sync import prepare_context
from core.v1.services.code_change.repository_context import read_context_files
from tests.repository_fixture import RepositoryFixture
from utils.v1.errors import ConflictError


class RepositoryContextLimitTests(RepositoryFixture):
    async def test_search_overflow_stops_before_partial_context_is_planned(self):
        for number in range(13):
            self.write(f"related/{number}.ts", "needle reference\n" * 5)
        self.git("add", ".")
        self.git("commit", "-qm", "many related references")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        with self.assertRaisesRegex(ConflictError, "budget exhausted"):
            await prepare_context(
                self.repository,
                sha,
                "Change needle behavior",
                ["src/service.ts"],
                "Approved context",
                self.provider(),
            )

    async def test_lfs_pointers_and_binary_sources_are_not_treated_as_code(self):
        self.write(
            "pointer.ts",
            "version https://git-lfs.github.com/spec/v1\noid sha256:test\n",
        )
        (self.repo / "binary.ts").write_bytes(b"needle\0secret")
        self.git("add", ".")
        self.git("commit", "-qm", "unsupported source types")
        sha = self.git("rev-parse", "HEAD").decode().strip()
        for path, message in (("pointer.ts", "Git LFS"), ("binary.ts", "Binary files")):
            with (
                self.subTest(path=path),
                self.assertRaisesRegex(ConflictError, message),
            ):
                await read_context_files(self.repo, sha, [path])
