"""Assemble bounded repository context for model reasoning.

Keep source paths and snapshot identities available for edit validation.
"""

import hashlib
from pathlib import Path

from core.v1.services.code_change.repository_search import checked_commit, context_path
from core.v1.services.code_change.repository_utils import _inside, git, git_bytes
from utils.v1.errors import ConflictError


async def require_base(repo: Path, base_sha: str) -> None:
    """Stop instead of silently rebasing an approved task onto a different commit."""
    if await git("rev-parse", "HEAD", cwd=repo) != checked_commit(base_sha):
        raise ConflictError(
            "Repository HEAD changed; refresh context and approve a new plan."
        )


def workspace_bytes(root: Path, path: str) -> bytes:
    """Read only regular files whose resolved location remains in the task worktree."""
    target = root / context_path(path)
    if (
        target.is_symlink()
        or not target.is_file()
        or not _inside(target.resolve(), root.resolve())
    ):
        raise ConflictError(
            "Repository context file is unavailable or outside the worktree."
        )
    with target.open("rb") as source:
        content = source.read(100_001)
    if len(content) > 100_000:
        raise ConflictError("Repository context file exceeds 100 KB.")
    return content


async def read_context_files(
    repo: Path, base_sha: str, paths: list[str], *, working: bool = False
) -> list[dict[str, str]]:
    """Read complete UTF-8 files within a fixed total evidence budget."""
    checked_commit(base_sha)
    files = []
    total = 0
    for path in dict.fromkeys(paths):
        path = context_path(path)
        content = (
            workspace_bytes(repo, path)
            if working
            else await git_bytes(
                "show", f"{base_sha}:{path}", cwd=repo, output_limit=100_000
            )
        )
        total += len(content)
        if total > 200_000:
            raise ConflictError(
                "Selected repository context exceeds 200 KB; narrow the task scope."
            )
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ConflictError(
                "Selected repository context must be UTF-8 text."
            ) from error
        if "\x00" in text:
            raise ConflictError("Binary files cannot be source context.")
        if text.startswith("version https://git-lfs.github.com/spec/v1\n"):
            raise ConflictError(
                "Resolve Git LFS objects before using them as source context."
            )
        files.append(
            {
                "path": path,
                "sha256": hashlib.sha256(content).hexdigest(),
                "content": text,
            }
        )
    return files


async def verify_context(
    source: Path, worktree: Path, base_sha: str, hashes: dict[str, str]
) -> None:
    """Recheck supplied files and both commits before applying a patch."""
    await require_base(source, base_sha)
    await require_base(worktree, base_sha)
    for path, digest in hashes.items():
        if hashlib.sha256(workspace_bytes(worktree, path)).hexdigest() != digest:
            raise ConflictError(
                "Repository context changed; refresh before making edits."
            )
