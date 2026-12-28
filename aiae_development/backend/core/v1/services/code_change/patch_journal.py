"""Persist recoverable patch transaction milestones.

Distinguish completed operations from interrupted work before any replay.
"""

import base64
import json
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.code_change.edit_transaction import (
    PreparedEdit,
    atomic_write,
    digest,
    replace_file,
)
from core.v1.services.code_change.layout import absent
from core.v1.services.code_change.repository import LocalRepository
from core.v1.services.code_change.repository_context import workspace_bytes
from core.v1.services.code_change.repository_utils import git
from model.database.v1 import CodeRun, CodeRunEvent
from utils.v1.errors import ConflictError


def journal_path(repository: LocalRepository, run: CodeRun) -> Path:
    """Keep recovery bytes outside Git worktrees on the persistent workspace volume."""
    return repository.workspace_root / ".patch-journals" / f"{run.id}.json"


def save_journal(
    repository: LocalRepository, run: CodeRun, edits: list[PreparedEdit]
) -> str:
    """Flush an owner-only undo journal before the first source byte changes."""
    path = journal_path(repository, run)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.exists():
        raise ConflictError("A patch journal requires recovery before another edit.")
    patch_id = str(uuid4())
    value = {
        "patch_id": patch_id,
        "run_id": str(run.id),
        "plan_hash": run.plan_hash,
        "base_sha": run.base_sha,
        "edits": [
            {
                "path": edit.path,
                "mode": edit.mode,
                "before": base64.b64encode(edit.before).decode()
                if edit.before is not None
                else None,
                "after": base64.b64encode(edit.after).decode()
                if edit.after is not None
                else None,
            }
            for edit in edits
        ],
    }
    atomic_write(path, json.dumps(value).encode(), 0o600)
    return patch_id


async def recover_journal(
    session: AsyncSession,
    run: CodeRun,
    repository: LocalRepository,
) -> None:
    """Restore uncommitted candidates and preserve unrelated external edits."""
    path = journal_path(repository, run)
    if not path.exists():
        return
    if path.is_symlink() or path.stat().st_size > 4_000_000:
        raise ConflictError("Invalid patch recovery journal.")
    value = json.loads(path.read_text())
    token = str(UUID(value["patch_id"]))
    if (value["run_id"], value["plan_hash"], value["base_sha"]) != (
        str(run.id),
        run.plan_hash,
        run.base_sha,
    ):
        raise ConflictError("Patch journal belongs to a different approved snapshot.")
    event = await session.scalar(
        select(CodeRunEvent)
        .where(
            CodeRunEvent.run_id == run.id,
            CodeRunEvent.event_type == "PatchApplied",
            CodeRunEvent.payload["patch_id"].as_string() == value["patch_id"],
        )
        .limit(1)
    )
    committed = bool(event and event.payload.get("patch_id") == value["patch_id"])
    worktree = repository.worktree(run.id, run.worktree_path)
    prepared = []
    for item in value["edits"]:
        if item["path"] not in run.plan["files"]:
            raise ConflictError("Recovery path is outside the approved plan.")
        before, after = (
            base64.b64decode(item[key], validate=True)
            if item[key] is not None
            else None
            for key in ("before", "after")
        )
        if (worktree / item["path"]).exists():
            current = workspace_bytes(worktree, item["path"])
        else:
            absent(worktree, item["path"])
            current = None
        allowed = {digest(after)} if committed else {digest(before), digest(after)}
        if digest(current) not in allowed:
            raise ConflictError(
                "Recovery found unrelated source changes; journal retained."
            )
        prepared.append((item, before, current))
        target = worktree / item["path"]
        temporary = target.with_name(f".{target.name}.{token}.aiae-tmp")
        if temporary.exists():
            if temporary.is_symlink() or temporary.stat().st_size > 100_000:
                raise ConflictError(
                    "Recovery staging file is invalid; journal retained."
                )
            partial = temporary.read_bytes()
            if not (
                any(
                    data is not None and data.startswith(partial)
                    for data in (before, after)
                )
            ):
                raise ConflictError("Recovery staging file contains unrelated changes.")
            temporary.unlink()
    if not committed:
        for item, before, current in reversed(prepared):
            if current != before:
                replace_file(
                    worktree,
                    PreparedEdit(item["path"], current, before, item["mode"]),
                    token,
                )
            if before is None:
                await git(
                    "update-index", "--force-remove", "--", item["path"], cwd=worktree
                )
    path.unlink()
