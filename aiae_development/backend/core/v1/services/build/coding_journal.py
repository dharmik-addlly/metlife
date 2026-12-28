"""Persist append-only coding observations and a replaceable session tail.

Pages remain in the task workspace. Readers validate their digests and order
before allowing any saved evidence to reenter the coding loop.
"""

import hashlib
from pathlib import Path
from typing import Annotated

from pydantic import Field, TypeAdapter

from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.coding_contracts import CodingObservation, CodingSession
from utils.v1.atomic_files import write_bytes_atomic

_PAGE_SIZE = 32
_PAGE = TypeAdapter(list[CodingObservation])


class _Head(CodingSession):
    """Reference only complete pages in the same trusted workspace."""

    pages: list[Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]] = Field(
        default_factory=list
    )


class CodingJournal:
    """Publish each page before the head that references it."""

    def __init__(self, path: Path) -> None:
        """Use one writer for the lifetime of an append-only coding session."""
        self.path = path
        self.pages: list[str] = []

    def _page(self, digest: str) -> Path:
        """Keep immutable pages beside the checkpoint for workspace retirement."""
        return self.path.with_name(f"{self.path.name}.{digest}.page")

    def load(self) -> CodingSession:
        """Read both original single-file journals and integrity-checked paged ones."""
        if not self.path.exists():
            return CodingSession()
        head = _Head.model_validate_json(self.path.read_bytes())
        rows = []
        for digest in head.pages:
            page = self._page(digest)
            if page.is_symlink():
                raise ValueError("Unexpected coding journal symlink")
            raw = page.read_bytes()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("Coding journal page changed")
            group = _PAGE.validate_json(raw)
            if len(group) != _PAGE_SIZE:
                raise ValueError("Incomplete coding journal page")
            rows.extend(group)
        self.pages = head.pages
        rows.extend(head.observations)
        if self.pages and any(row.sequence != index for index, row in enumerate(rows)):
            raise ValueError("Coding observations out of order")
        return CodingSession(
            **head.model_dump(exclude={"pages", "observations"}), observations=rows
        )

    def save(self, session: CodingSession) -> None:
        """Serialize at most one partial page on ordinary turns and write intents."""
        rows = session.observations
        offset = len(self.pages) * _PAGE_SIZE
        if len(rows) < offset:
            raise ValueError("Coding history truncated")
        while len(rows) - offset >= _PAGE_SIZE:
            raw = _PAGE.dump_json(rows[offset : offset + _PAGE_SIZE])
            digest = hashlib.sha256(raw).hexdigest()
            write_bytes_atomic(self._page(digest), raw)
            self.pages.append(digest)
            offset += _PAGE_SIZE
        if not self.pages:
            save_snapshot(self.path, session)
            return
        head = _Head(
            **(vars(session) | {"observations": rows[offset:], "pages": self.pages})
        )
        save_snapshot(self.path, head)
