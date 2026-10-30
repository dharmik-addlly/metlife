"""Orchestrates deterministic safety checks for uploaded documents.

This module provides a focused technical helper shared by backend components without
owning business workflow decisions.
"""

from pathlib import PurePath

from utils.v1.guardrails.document.archive_validator import validate_archive
from utils.v1.guardrails.document.contracts import (
    DocumentGuardrailResult,
    DocumentRejectedError,
    GuardrailFinding,
    GuardrailVerdict,
)

_ACTIVE_PDF_MARKERS = (b"/JavaScript", b"/Launch", b"/OpenAction")
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_EICAR_MARKER = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
_EXECUTABLE_MAGICS = (
    b"MZ",
    b"\x7fELF",
    b"\xca\xfe\xba\xbe",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
)


class DocumentGuardrail:
    """Define the data and behavior for document guardrail."""

    def __init__(
        self,
        *,
        max_bytes: int,
        max_archive_members: int,
        max_archive_expanded_bytes: int,
        max_archive_compression_ratio: int,
    ) -> None:
        """Initialize the document guardrail with its required dependencies."""
        self._max_bytes = max_bytes
        self._max_archive_members = max_archive_members
        self._max_archive_expanded_bytes = max_archive_expanded_bytes
        self._max_archive_compression_ratio = max_archive_compression_ratio

    @property
    def max_bytes(self) -> int:
        """Return max bytes."""
        return self._max_bytes

    async def inspect(
        self,
        *,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> DocumentGuardrailResult:
        """Inspect document guardrail and return its guardrail findings."""
        del content_type  # Reserved for stricter media-type policy by deployment.
        if not data:
            self._reject("empty_file", "The uploaded file is empty.")
        if len(data) > self._max_bytes:
            self._reject(
                "file_size_limit",
                f"File size exceeds the {self._max_bytes} bytes limit.",
            )
        extension = PurePath(filename).suffix.casefold()
        self._validate_file_family(extension, data)
        validate_archive(
            extension,
            data,
            max_members=self._max_archive_members,
            max_expanded_bytes=self._max_archive_expanded_bytes,
            max_compression_ratio=self._max_archive_compression_ratio,
        )
        has_active_pdf_content = extension == ".pdf" and any(
            marker in data for marker in _ACTIVE_PDF_MARKERS
        )
        if has_active_pdf_content:
            self._reject(
                "active_pdf_content",
                "PDF actions and embedded scripts are not allowed.",
            )
        self._validate_content_signatures(data)
        return DocumentGuardrailResult(
            verdict=GuardrailVerdict.CLEAN,
            guardrail="aiae-document-guardrail",
        )

    @staticmethod
    def _reject(code: str, message: str) -> None:
        """Reject document guardrail with a controlled validation error."""
        raise DocumentRejectedError(GuardrailFinding(code, message))

    def _validate_file_family(self, extension: str, data: bytes) -> None:
        """Validate file family and raise a clear error when it is invalid."""
        detected = None
        expected = None
        if data.startswith(b"%PDF-"):
            detected = "pdf"
        elif data.startswith(b"PK\x03\x04"):
            detected = "office_archive"
        elif data.startswith(_OLE_MAGIC):
            detected = "legacy_office"
        if extension == ".pdf":
            expected = "pdf"
        elif extension in {".docx", ".pptx", ".vsdx", ".xlsx"}:
            expected = "office_archive"
        elif extension == ".xls":
            expected = "legacy_office"
        if detected is not None and detected != expected:
            self._reject(
                "file_type_mismatch",
                "The file content does not match its file extension.",
            )

    def _validate_content_signatures(self, data: bytes) -> None:
        """Validate content signatures and raise a clear error when it is invalid."""
        if _EICAR_MARKER in data:
            self._reject(
                "unsafe_test_signature",
                "The file contains a known unsafe test signature.",
            )
        if data.startswith(_EXECUTABLE_MAGICS):
            self._reject(
                "executable_content",
                "Executable content cannot be uploaded as a source document.",
            )
