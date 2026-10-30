"""Fail-closed checks for ZIP-based Office and Visio documents.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

import stat
import zipfile
from io import BytesIO
from pathlib import PurePosixPath

from utils.v1.guardrails.document.contracts import (
    DocumentRejectedError,
    GuardrailFinding,
)

ZIP_EXTENSIONS = frozenset({".docx", ".pptx", ".vsdx", ".xlsx"})
_EXPECTED_ROOTS = {
    ".docx": "word/",
    ".pptx": "ppt/",
    ".vsdx": "visio/",
    ".xlsx": "xl/",
}
_BLOCKED_MEMBER_SUFFIXES = (
    ".app",
    ".bat",
    ".cmd",
    ".com",
    ".dll",
    ".dylib",
    ".exe",
    ".hta",
    ".jar",
    ".js",
    ".msi",
    ".ps1",
    ".scr",
    ".sh",
    ".vba",
    ".vbs",
)


def validate_archive(
    extension: str,
    data: bytes,
    *,
    max_members: int,
    max_expanded_bytes: int,
    max_compression_ratio: int,
) -> None:
    """Validate archive and raise a clear error when it is invalid."""
    if extension not in ZIP_EXTENSIONS:
        return
    if not zipfile.is_zipfile(BytesIO(data)):
        _reject("invalid_archive", "The uploaded Office file is not a valid archive.")
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > max_members:
                _reject("archive_member_limit", "The archive contains too many files.")
            _validate_members(
                members,
                max_expanded_bytes=max_expanded_bytes,
                max_compression_ratio=max_compression_ratio,
            )
            names = {member.filename for member in members}
            expected_root = _EXPECTED_ROOTS[extension]
            if "[Content_Types].xml" not in names or not any(
                name.startswith(expected_root) for name in names
            ):
                _reject(
                    "archive_type_mismatch",
                    "The file content does not match its Office file extension.",
                )
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentRejectedError(
            GuardrailFinding("invalid_archive", "The archive cannot be read safely.")
        ) from exc


def _validate_members(
    members: list[zipfile.ZipInfo],
    *,
    max_expanded_bytes: int,
    max_compression_ratio: int,
) -> None:
    """Validate members and raise a clear error when it is invalid."""
    expanded_bytes = 0
    for member in members:
        path = PurePosixPath(member.filename.replace("\\", "/"))
        if path.is_absolute() or ".." in path.parts:
            _reject("archive_path_traversal", "The archive contains an unsafe path.")
        if member.flag_bits & 0x1:
            _reject("encrypted_archive", "Encrypted archive content is not allowed.")
        if stat.S_ISLNK(member.external_attr >> 16):
            _reject("archive_symlink", "Archive links are not allowed.")
        lowered = member.filename.casefold()
        if lowered.endswith(_BLOCKED_MEMBER_SUFFIXES) or "vbaproject.bin" in lowered:
            _reject(
                "active_archive_content",
                "The archive contains executable or macro content.",
            )
        expanded_bytes += member.file_size
        if expanded_bytes > max_expanded_bytes:
            _reject("archive_size_limit", "The expanded archive is too large.")
        compressed = max(member.compress_size, 1)
        if member.file_size > 1024 * 1024 and (
            member.file_size / compressed > max_compression_ratio
        ):
            _reject("archive_compression_ratio", "The archive has an unsafe ratio.")


def _reject(code: str, message: str) -> None:
    """Reject module with a controlled validation error."""
    raise DocumentRejectedError(GuardrailFinding(code, message))
