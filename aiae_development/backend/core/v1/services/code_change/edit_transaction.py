"""Apply a validated patch as one recoverable transaction.

Preserve rollback evidence and reject stale or unauthorized edits.
"""

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from core.v1.services.code_change.layout import ABSENT, absent, checked_target
from core.v1.services.code_change.repository_context import workspace_bytes
from core.v1.services.code_change.repository_utils import checked_relative_path
from model.api.v1.code_edit import CodeEdit
from utils.v1.errors import BadRequestError, ConflictError


@dataclass
class PreparedEdit:
    """Retain original and candidate bytes for exact application and recovery."""

    path: str
    before: bytes | None
    after: bytes | None
    mode: int


def digest(content: bytes | None) -> str:
    """Fingerprint source bytes independently of text encoding or line endings."""
    return ABSENT if content is None else hashlib.sha256(content).hexdigest()


def prepare_edits(
    worktree: Path,
    edits: list[CodeEdit],
    allowed: list[str],
    operations: list[dict] | None = None,
) -> list[PreparedEdit]:
    """Validate every replacement before preparing any filesystem mutation."""
    operations = operations or []
    creates = {op["path"] for op in operations if op["kind"] == "create"}
    structural = {op["path"] for op in operations if op["kind"] != "create"}
    if not creates <= {e.path for e in edits}:
        raise BadRequestError("Every approved create requires contents.")
    if (not edits and not operations) or len({edit.path for edit in edits}) != len(
        edits
    ):
        raise BadRequestError("Require one nonempty edit per distinct file.")
    result = []
    for edit in edits:
        path = checked_relative_path(edit.path)
        if path not in allowed or path in structural:
            raise BadRequestError("Edit path is outside the approved plan.")
        if path in creates:
            absent(worktree, path)
            data = edit.new_text.encode()
            if (
                edit.expected_sha256 != ABSENT
                or edit.old_text
                or not data
                or len(data) > 100000
                or b"\0" in data
            ):
                raise BadRequestError("Invalid new file content or identity.")
            result.append(PreparedEdit(path, None, data, 0o644))
            continue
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
    for op in operations:
        path = op["path"]
        if op["kind"] == "create":
            continue
        if path not in allowed or op["kind"] not in {"delete", "rename"}:
            raise BadRequestError("Operation is outside the approved scope.")
        before = workspace_bytes(worktree, path)
        mode = stat.S_IMODE(checked_target(worktree, path).stat().st_mode)
        if op["kind"] == "rename":
            dest = op["destination"]
            if dest not in allowed:
                raise BadRequestError("Unapproved rename destination.")
            absent(worktree, dest)
            result.append(PreparedEdit(dest, None, before, mode))
        result.append(PreparedEdit(path, before, None, mode))
    if len({edit.path for edit in result}) != len(result):
        raise BadRequestError("Structural edits overlap.")
    return result


def sync_directory(path: Path) -> None:
    """Flush changes to directory entries before recording the candidate."""
    directory = os.open(path, os.O_RDONLY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def atomic_write(
    target: Path, content: bytes, mode: int, token: str | None = None
) -> None:
    """Replace a file durably, preserving its executable permissions."""
    temporary = target.with_name(f".{target.name}.{token or uuid4().hex}.aiae-tmp")
    opened = temporary.open("xb")
    try:
        with opened as output:
            os.fchmod(output.fileno(), mode)
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        temporary.replace(target)
        sync_directory(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


def replace_file(root: Path, edit: PreparedEdit, token: str | None = None) -> None:
    """Apply or reverse one file transition only from its expected state."""
    target = root / edit.path
    if edit.before is None:
        absent(root, edit.path)
        target.parent.mkdir(parents=True, exist_ok=True)
        checked_target(root, edit.path)
        if edit.after is None:
            raise BadRequestError("Empty structural operation.")
        # Install by hard link so a racing external create is never overwritten.
        temp = target.with_name(f".{target.name}.{token or uuid4().hex}.aiae-tmp")
        opened = temp.open("xb")
        try:
            with opened as stream:
                os.fchmod(stream.fileno(), edit.mode)
                stream.write(edit.after)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, target)
        finally:
            temp.unlink(missing_ok=True)
        sync_directory(target.parent)
        return
    if workspace_bytes(root, edit.path) != edit.before:
        raise ConflictError("Source changed before patch application.")
    if edit.after is None:
        checked_target(root, edit.path).unlink()
        sync_directory(target.parent)
    else:
        atomic_write(target, edit.after, edit.mode, token)


def apply_prepared(
    worktree: Path,
    edits: list[PreparedEdit],
    token: str | None = None,
) -> list[dict[str, str]]:
    """Apply replacements, retaining original bytes for immediate I/O rollback."""
    written = []
    try:
        for edit in edits:
            replace_file(worktree, edit, token)
            written.append(edit)
    except BaseException:
        for edit in reversed(written):
            replace_file(
                worktree,
                PreparedEdit(edit.path, edit.after, edit.before, edit.mode),
                token,
            )
        raise
    return [
        {
            "path": edit.path,
            "before_sha256": digest(edit.before),
            "after_sha256": digest(edit.after),
        }
        for edit in edits
    ]
