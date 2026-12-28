"""Assemble bounded repository context for model reasoning.

Keep source paths and snapshot identities available for edit validation.
"""

import asyncio
import hashlib
from io import BytesIO
from pathlib import Path

from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.code_change.layout import ABSENT, absent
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
        or target.resolve() != root.resolve() / context_path(path)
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


async def _blobs(repo: Path, sha: str, paths: list[str]) -> list[bytes]:
    """Fetch the exact commit blobs in one process with bounded framed output."""
    if not paths:
        return []
    if len(paths) == 1:
        return [
            await git_bytes("show", f"{sha}:{paths[0]}", cwd=repo, output_limit=100_000)
        ]
    request = "".join(f"{sha}:{path}\n" for path in paths).encode()
    try:
        stream = BytesIO(
            await git_bytes(
                "cat-file",
                "--batch",
                cwd=repo,
                input_data=request,
                output_limit=200_000 + 96 * len(paths),
            )
        )
    except ConflictError as error:
        if "output exceeded" in str(error):
            raise ConflictError(
                "Selected repository context exceeds 200 KB."
            ) from error
        raise
    blobs = []
    for _path in paths:
        header = stream.readline(96).split()
        if len(header) != 3 or header[1] != b"blob" or not header[2].isdigit():
            raise ConflictError("Invalid Git blob in the context batch.")
        size = int(header[2])
        if size > 100_000:
            raise ConflictError("Repository context file exceeds 100 KB.")
        body = stream.read(size)
        if len(body) != size or stream.read(1) != b"\n":
            raise ConflictError("Incomplete Git blob in repository context.")
        blobs.append(body)
    if stream.read(1):
        raise ConflictError("Unexpected bytes after Git context batch.")
    return blobs


def _working_files(root: Path, paths: list[str]) -> list[bytes]:
    """Read worktree bytes without blocking concurrent agent sessions."""
    total = 0
    contents = []
    for path in paths:
        data = workspace_bytes(root, path)
        total += len(data)
        if total > 200_000:
            raise ConflictError("Selected repository context exceeds 200 KB.")
        contents.append(data)
    return contents


async def read_context_files(
    repo: Path, base_sha: str, paths: list[str], *, working: bool = False
) -> list[dict[str, str]]:
    """Read complete UTF-8 files within a fixed total evidence budget."""
    checked_commit(base_sha)
    paths = list(dict.fromkeys(context_path(p) for p in paths))
    contents = (
        await asyncio.to_thread(_working_files, repo, paths)
        if working
        else await _blobs(repo, base_sha, paths)
    )
    files = []
    total = 0
    for path, content in zip(paths, contents, strict=True):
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
    await gather_ordered(
        (require_base(source, base_sha), require_base(worktree, base_sha))
    )
    present = {path: digest for path, digest in hashes.items() if digest != ABSENT}
    for path in hashes.keys() - present.keys():
        absent(worktree, path)
    contents = await asyncio.to_thread(_working_files, worktree, list(present))
    for content, digest in zip(contents, present.values(), strict=True):
        if hashlib.sha256(content).hexdigest() != digest:
            raise ConflictError(
                "Repository context changed; refresh before making edits."
            )
