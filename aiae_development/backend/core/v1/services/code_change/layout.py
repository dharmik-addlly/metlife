"""Bind structural changes to canonical paths and immutable plan evidence.

Destination absence and declared moves are verified before opening a worktree.
"""

import os
from pathlib import Path, PurePosixPath

from core.v1.services.code_change.repository_search import context_path
from core.v1.services.code_change.repository_utils import git_bytes
from model.api.v1.code_change import FileOperation
from utils.v1.errors import BadRequestError, ConflictError

ABSENT = "0" * 64


def checked_target(root: Path, path: str) -> Path:
    """Reject path aliases, symlink traversal and unsafe Git control files."""
    relative = PurePosixPath(context_path(path))
    if (
        str(relative) != path
        or not relative.parts
        or any(
            p.lower()
            in {".git", ".gitattributes", ".gitmodules", ".gitignore", "agents.md"}
            or p.rstrip(" .") != p
            or ":" in p
            for p in relative.parts
        )
    ):
        raise BadRequestError("Invalid file operation target.")
    target = root / path
    if target.is_symlink() or target.resolve() != root.resolve() / path:
        raise ConflictError("Structural change crosses a symlink.")
    return target


def absent(root: Path, path: str) -> None:
    """Require an unoccupied path including broken links and ignored files."""
    target = checked_target(root, path)
    if os.path.lexists(target):
        raise ConflictError("Planned destination already exists.")
    for parent in target.parents:
        if parent == root:
            break
        if parent.exists() and not parent.is_dir():
            raise ConflictError("Destination parent is not a directory.")


async def validate_layout(
    root: Path, sha: str, operations: list[FileOperation]
) -> tuple[list[str], list[str]]:
    """Validate exact sources and destinations before indexing or model calls."""
    sources, targets = [], []
    for op in operations:
        if op.kind != "create":
            sources.append(op.path)
        if op.kind != "delete":
            targets.append(op.destination or op.path)
    paths = sources + targets
    if len(set(p.casefold() for p in paths)) != len(paths):
        raise BadRequestError("File operations must use disjoint paths.")
    for path in paths:
        checked_target(root, path)
        if any(str(parent) in paths for parent in PurePosixPath(path).parents):
            raise BadRequestError("File operation targets cannot overlap.")
    if targets:
        for path in targets:
            absent(root, path)
        existing = await git_bytes("ls-tree", "-z", sha, "--", *targets, cwd=root)
        if existing:
            raise BadRequestError("Destination is tracked in the approved commit.")
    return sources, targets


def pending_layout(plan: dict, files: dict[str, dict]) -> list[dict]:
    """Select only operations still pending on the initial candidate."""
    return [
        op
        for op in plan.get("operations", [])
        if (files[op["path"]]["sha256"] == ABSENT) == (op["kind"] == "create")
    ]
