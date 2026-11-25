"""AIAE-owned local Git tools with a narrow, auditable write surface.

LocalRepository limits file reads and writes to the configured repository and task
workspace. Git operations are executed through validated helpers so branch and path
changes remain auditable.
"""

import hashlib
from pathlib import Path
from uuid import UUID

from config.v1.code_change_config import CodeChangeConfig
from core.v1.services.code_change.edit_transaction import apply_prepared, prepare_edits
from core.v1.services.code_change.repository_utils import (
    _inside,
    checked_relative_path,
    git,
    git_bytes,
)
from model.api.v1.code_change import CodeEdit
from utils.v1.errors import BadRequestError, ConflictError


class LocalRepository:
    """Provide controlled persistence operations for local."""

    def __init__(self, repo: Path, workspace_root: Path) -> None:
        """Initialize the local repository with its required dependencies."""
        self.repo = repo
        self.workspace_root = workspace_root

    @classmethod
    async def open(cls, relative_repository: str) -> LocalRepository:
        """Open local using its configured tool."""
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
        """Capture the repository snapshot for local."""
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
        """Read and return repository blob data for local."""
        return await git_bytes(
            "show", f"{base_sha}:{path}", cwd=self.repo, output_limit=100_000
        )

    async def create_worktree(self, run_id: UUID, base_sha: str) -> Path:
        """Create worktree and return the resulting value."""
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        target = self.workspace_root / str(run_id)
        if target.exists():
            raise ConflictError("Run worktree already exists.")
        await git("worktree", "add", "--detach", str(target), base_sha, cwd=self.repo)
        return target

    def worktree(self, run_id: UUID, recorded: str | None) -> Path:
        """Create the isolated Git worktree for local."""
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
        """Update edits using the validated input."""
        return apply_prepared(worktree, prepare_edits(worktree, edits, allowed))

    @staticmethod
    async def diff(worktree: Path, allowed: list[str]) -> tuple[list[str], str]:
        """Build and return the repository diff for local."""
        changed = await git("diff", "--name-only", "HEAD", cwd=worktree)
        paths = [line for line in changed.splitlines() if line]
        untracked = await git(
            "ls-files", "--others", "--exclude-standard", cwd=worktree
        )
        if untracked or any(path not in allowed for path in paths):
            raise ConflictError("Worktree contains a change outside approved paths.")
        diff = await git("diff", "--no-ext-diff", "--binary", "HEAD", cwd=worktree)
        return paths, diff
