"""Apply a validated patch as one recoverable transaction.

Preserve rollback evidence and reject stale or unauthorized edits.
"""

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from core.v1.services.code_change.repository_context import workspace_bytes
from core.v1.services.code_change.repository_utils import checked_relative_path
from model.api.v1.code_edit import CodeEdit
from utils.v1.errors import BadRequestError, ConflictError


@dataclass
class PreparedEdit:
    """Retain original and candidate bytes for exact application and recovery."""

    path: str
    before: bytes
    after: bytes
    mode: int


def digest(content: bytes) -> str:
    """Fingerprint source bytes independently of text encoding or line endings."""
    return hashlib.sha256(content).hexdigest()


def prepare_edits(
    worktree: Path, edits: list[CodeEdit], allowed: list[str]
) -> list[PreparedEdit]:
    """Validate every replacement before preparing any filesystem mutation."""
    if not edits or len({edit.path for edit in edits}) != len(edits):
        raise BadRequestError("Require one nonempty edit per distinct file.")
    result = []
    for edit in edits:
        path = checked_relative_path(edit.path)
        if path not in allowed:
            raise BadRequestError("Edit path is outside the approved plan.")
        try:
            before = workspace_bytes(worktree, path)
        except ConflictError as error:
            raise BadRequestError(str(error)) from error
        if digest(before) != edit.expected_sha256:
            raise ConflictError("PATCH_CONTEXT_MISMATCH: file hash changed.")
        try:
            text = before.decode("utf-8")
        except UnicodeDecodeError as error:
            raise BadRequestError("Edit target must be UTF-8 text.") from error
        if text.count(edit.old_text) != 1:
            raise ConflictError("PATCH_CONTEXT_MISMATCH: source text must match once.")
        after = text.replace(edit.old_text, edit.new_text, 1).encode("utf-8")
        if after == before or len(after) > 100_000:
            raise BadRequestError("Edit must change source and remain within 100 KB.")
        result.append(
            PreparedEdit(
                path, before, after, stat.S_IMODE((worktree / path).stat().st_mode)
            )
        )
    return result


def atomic_write(
    target: Path, content: bytes, mode: int, token: str | None = None
) -> None:
    """Replace a file durably, preserving its executable permissions."""
    temporary = target.with_name(f".{target.name}.{token or uuid4().hex}.aiae-tmp")
    try:
        with temporary.open("xb") as output:
            os.fchmod(output.fileno(), mode)
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(target)
        directory = os.open(target.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        temporary.unlink(missing_ok=True)


def apply_prepared(
    worktree: Path,
    edits: list[PreparedEdit],
    token: str | None = None,
) -> list[dict[str, str]]:
    """Apply replacements, retaining original bytes for immediate I/O rollback."""
    written = []
    try:
        for edit in edits:
            if workspace_bytes(worktree, edit.path) != edit.before:
                raise ConflictError("Source changed before patch application.")
            atomic_write(worktree / edit.path, edit.after, edit.mode, token)
            written.append(edit)
    except BaseException:
        for edit in written:
            atomic_write(worktree / edit.path, edit.before, edit.mode, token)
        raise
    return [
        {
            "path": edit.path,
            "before_sha256": digest(edit.before),
            "after_sha256": digest(edit.after),
        }
        for edit in edits
    ]
