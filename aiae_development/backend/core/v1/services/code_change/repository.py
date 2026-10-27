"""AIAE-owned local Git tools with a narrow, auditable write surface."""

import asyncio
import hashlib
import os
from pathlib import Path, PurePosixPath
from uuid import UUID

from config.v1.code_change_config import CodeChangeConfig
from model.api.v1.code_change import CodeEdit
from utils.v1.errors import BadRequestError, ConflictError


def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def checked_relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or ".." in path.parts
        or "." in path.parts
        or value.startswith("-")
        or "\\" in value
        or "\x00" in value
        or any(ord(character) < 32 for character in value)
        or any(part in {".git", ".env"} for part in path.parts)
    ):
        raise BadRequestError("Invalid repository path.")
    return path.as_posix()


async def git(
    *args: str, cwd: Path, timeout: int = 30, output_limit: int = 1_000_000
) -> str:
    process = await asyncio.create_subprocess_exec(
        "git",
        *args,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError as error:
        process.kill()
        await process.communicate()
        raise ConflictError("Git command timed out.") from error
    if len(stdout) > output_limit or len(stderr) > 4096:
        raise ConflictError("Git output exceeded the configured limit.")
    if process.returncode:
        raise ConflictError(
            f"Git command failed: {stderr.decode(errors='replace')[:500]}"
        )
    return stdout.decode(errors="replace").strip()


class LocalRepository:
    def __init__(self, repo: Path, workspace_root: Path) -> None:
        self.repo = repo
        self.workspace_root = workspace_root

    @classmethod
    async def open(cls, relative_repository: str) -> LocalRepository:
        settings = CodeChangeConfig()
        configured = settings.AIAE_CODE_REPO_ROOT
        if not configured:
            raise ConflictError("Code repositories are not configured on this server.")
        root = Path(configured).expanduser().resolve(strict=True)
        relative = checked_relative_path(relative_repository)
        repo = (root / relative).resolve(strict=True)
        if not _inside(repo, root) or not repo.is_dir():
            raise BadRequestError("Repository is outside the configured root.")
        actual_root = Path(
            await git("rev-parse", "--show-toplevel", cwd=repo)
        ).resolve()
        if actual_root != repo:
            raise BadRequestError("Repository path must name a Git root.")
        configured_workspace = settings.AIAE_CODE_WORKTREE_ROOT
        if not configured_workspace:
            raise ConflictError(
                "Code worktree storage is not configured on this server."
            )
        workspace_root = Path(configured_workspace).expanduser().resolve()
        if _inside(workspace_root, repo) or _inside(repo, workspace_root):
            raise BadRequestError(
                "Worktree storage must be outside the source repository."
            )
        return cls(repo, workspace_root)

    async def snapshot(self, paths: list[str]) -> tuple[str, dict[str, str]]:
        base_sha = await git("rev-parse", "HEAD", cwd=self.repo)
        hashes: dict[str, str] = {}
        for raw in paths:
            path = checked_relative_path(raw)
            await git("ls-files", "--error-unmatch", "--", path, cwd=self.repo)
            # Read the pinned commit, not dirty files in the source checkout.
            content = await self._blob(base_sha, path)
            hashes[path] = hashlib.sha256(content).hexdigest()
        return base_sha, hashes

    async def _blob(self, base_sha: str, path: str) -> bytes:
        process = await asyncio.create_subprocess_exec(
            "git",
            "show",
            f"{base_sha}:{path}",
            cwd=self.repo,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await process.communicate()
        if process.returncode or len(stdout) > 100_000:
            raise BadRequestError("Selected source file is missing or exceeds 100 KB.")
        return stdout

    async def source_context(
        self, base_sha: str, paths: list[str]
    ) -> list[dict[str, str]]:
        result = []
        for path in paths:
            content = await self._blob(base_sha, path)
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise BadRequestError(
                    "Selected source file must be UTF-8 text."
                ) from error
            result.append(
                {
                    "path": path,
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "content": text[:12_000],
                }
            )
        return result

    async def create_worktree(self, run_id: UUID, base_sha: str) -> Path:
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        target = self.workspace_root / str(run_id)
        if target.exists():
            raise ConflictError("Run worktree already exists.")
        await git("worktree", "add", "--detach", str(target), base_sha, cwd=self.repo)
        return target

    def worktree(self, run_id: UUID, recorded: str | None) -> Path:
        expected = (self.workspace_root / str(run_id)).resolve()
        if (
            recorded is None
            or Path(recorded).resolve() != expected
            or not expected.is_dir()
        ):
            raise ConflictError("Run worktree is unavailable or its path changed.")
        return expected

    @staticmethod
    def apply_edits(
        worktree: Path, edits: list[CodeEdit], allowed: list[str]
    ) -> list[dict[str, str]]:
        prepared = []
        if len({edit.path for edit in edits}) != len(edits):
            raise BadRequestError("Only one edit per file is allowed in an action.")
        for edit in edits:
            path = checked_relative_path(edit.path)
            if path not in allowed:
                raise BadRequestError("Edit path is outside the approved plan.")
            target = worktree / path
            if (
                target.is_symlink()
                or not target.is_file()
                or not _inside(target.resolve(), worktree)
            ):
                raise BadRequestError("Edit target is not a regular worktree file.")
            before = target.read_bytes()
            if (
                len(before) > 100_000
                or hashlib.sha256(before).hexdigest() != edit.expected_sha256
            ):
                raise ConflictError("PATCH_CONTEXT_MISMATCH: file hash changed.")
            try:
                source = before.decode("utf-8")
            except UnicodeDecodeError as error:
                raise BadRequestError("Edit target must be UTF-8 text.") from error
            if source.count(edit.old_text) != 1:
                raise ConflictError(
                    "PATCH_CONTEXT_MISMATCH: source text must match once."
                )
            after = source.replace(edit.old_text, edit.new_text, 1).encode("utf-8")
            if len(after) > 100_000:
                raise BadRequestError("Edited file exceeds 100 KB.")
            prepared.append((target, before, after, path))
        # Validate all edits before writing; retain bytes for I/O rollback.
        written = []
        try:
            for target, before, after, _path in prepared:
                temporary = target.with_name(f".{target.name}.aiae-tmp")
                with temporary.open("xb") as output:
                    output.write(after)
                    output.flush()
                    os.fsync(output.fileno())
                temporary.replace(target)
                written.append((target, before))
        except BaseException:
            for target, before in written:
                target.write_bytes(before)
            raise
        return [
            {
                "path": path,
                "before_sha256": hashlib.sha256(before).hexdigest(),
                "after_sha256": hashlib.sha256(after).hexdigest(),
            }
            for _, before, after, path in prepared
        ]

    @staticmethod
    async def diff(worktree: Path, allowed: list[str]) -> tuple[list[str], str]:
        changed = await git("diff", "--name-only", "HEAD", cwd=worktree)
        paths = [line for line in changed.splitlines() if line]
        untracked = await git(
            "ls-files", "--others", "--exclude-standard", cwd=worktree
        )
        if untracked or any(path not in allowed for path in paths):
            raise ConflictError("Worktree contains a change outside approved paths.")
        diff = await git("diff", "--no-ext-diff", "--binary", "HEAD", cwd=worktree)
        return paths, diff
