"""Keep original source offsets and bounded groups for an authorized snapshot.

Derive identities from the exact excerpt, adjacent text, table header and extractor
contract so that a replacement can reuse a matching section with fresh citations.
"""

import hashlib
import json
import re
from bisect import bisect_right
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.bytes_reader import BytesAsyncReader
from core.v1.storage.json_cache import read_json
from utils.v1.errors import ProviderUnavailableError

# Changing boundaries, attribution or dependencies invalidates old receipts.
POLICY = "section-index-v2"
_PAGE = re.compile(r"^Page (\d+)$", re.M)
_HEADING = re.compile(r"^(?:#{1,6} |Worksheet: |Section \d+(?:[.: ]|$))", re.M)
_IDENT = re.compile(r"\b[A-Z][A-Z0-9]{1,15}(?:-[A-Z0-9]+)*-\d+(?:-SC-\d+)?\b")
_TABLE = re.compile(r"(?:^[^\n]*[\t|][^\n]*(?:\n|$)){2,}", re.M)
_DECISION_HEADER = re.compile(
    r"\b(?:decision|condition|priority|default|outcome|rule)\b", re.I
)
_LIMITING_RULE = re.compile(
    r"\b(?:except|unless|prohibit(?:ed)?|den(?:y|ied)|never|only|cannot|"
    r"must not|may not|withdra(?:w|wn|wal)|exclud(?:e|ed)|permission|"
    r"unresolved|conflict)\b|(?:禁止|除外|例外|未決|未解決|のみ|できない)",
    re.I,
)


def requested_page(question: str | None) -> int | None:
    """Accept a literal single-page read request, never an interpretive scope."""
    match = re.fullmatch(
        r"(?:please\s+)?(?:show|read|quote|display|retrieve)"
        r"(?:\s+(?:the\s+)?text\s+(?:of|on))?\s+page\s+([1-9]\d{0,4})[.!?]?",
        (question or "").strip(),
        flags=re.I,
    )
    return int(match[1]) if match else None


def pdf_page_offsets(text: str) -> list[int]:
    """Index generated PDF markers only when their page sequence is unambiguous."""
    markers = list(_PAGE.finditer(text))
    if any(int(marker[1]) != i for i, marker in enumerate(markers, 1)):
        return []
    return [marker.start() for marker in markers]


def checksum(value: str) -> str:
    """Fingerprint exact UTF-8 text."""
    return hashlib.sha256(value.encode()).hexdigest()


def signature(values: object) -> str:
    """Hash structured manifests without ambiguous or locale-dependent separators."""
    return checksum(
        json.dumps(values, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    )


def snapshot_key(version: UUID, state: str, contract: str) -> str:
    """Derive the immutable scope of one source selection and extraction contract."""
    return f"evidence/corpus/{version}/{signature([state, contract, POLICY])}.json"


@dataclass(frozen=True, slots=True)
class Section:
    """One contiguous original span and the adjacent context shown to its extractor."""

    start: int
    end: int
    context_start: int
    context_end: int
    header: str
    header_at: int
    first_page: int | None
    last_page: int | None

    def excerpt(self, text: str) -> str:
        """Retain neighboring rules and the governing table header when applicable."""
        body = text[self.context_start : self.context_end]
        return (
            self.header + "\n" + body
            if self.header and self.header not in body
            else body
        )


def _groups(text: str, size: int) -> Iterator[tuple[int, int]]:
    """Pack complete sections, pages or rows before splitting long lines."""
    # Natural section boundaries remain stable when another section changes length.
    tables = [
        (m.start(), m.end())
        for m in _TABLE.finditer(text)
        if _DECISION_HEADER.search(m[0].splitlines()[0])
    ]
    ends = [hi for _, hi in tables]
    starts = [
        0,
        *(match.start() for match in _HEADING.finditer(text) if match.start()),
        len(text),
    ]
    for start, end in zip(starts[:-1], starts[1:], strict=True):
        position = start
        while position < end:
            window = text[position : min(end, position + size)]
            data = window.encode()
            if len(data) > size:
                window = data[:size].decode(errors="ignore")
            stop = position + len(window)
            if stop < end:
                # Prefer page boundaries. Leave at least half a full group unless
                # an explicitly headed section ended earlier.
                lower = position + max(1, len(window) // 2)
                page = text.rfind("\nPage ", lower, stop)
                line = page if page >= lower else text.rfind("\n", lower, stop)
                if line >= lower:
                    stop = line + 1
                table_index = bisect_right(ends, stop)
                if table_index < len(tables):
                    lo, hi = tables[table_index]
                    if lo < stop < hi:
                        if len(text[lo:hi].encode()) > size:
                            raise ProviderUnavailableError(
                                "source_evidence_too_dense",
                                message=(
                                    "A decision table exceeds the section budget. "
                                    "Resume with its header, conditions, defaults "
                                    "and exceptions in one group."
                                ),
                            )
                        stop = lo if position < lo else hi
            yield position, stop
            position = stop


def sections(text: str, size: int) -> list[Section]:
    """Preserve all offsets, page numbers and table dependencies for every group."""
    pages = [(m.start(), int(m[1])) for m in _PAGE.finditer(text)]
    offsets = [p[0] for p in pages]
    result = []
    # Reserve bytes for headers and adjacent text. Cap the mapped group independently.
    for start, end in _groups(text, max(512, size - 2308)):
        left = max(0, start - 192)
        right = min(len(text), end + 192)
        line_start = text.rfind("\n", 0, start)
        line = text[
            line_start + 1 : text.find("\n", start)
            if "\n" in text[start : start + 1024]
            else min(len(text), start + 1024)
        ]
        header = ""
        header_at = -1
        if "\t" in line or "|" in line:
            pos = line_start
            while pos > 0:
                prev = text.rfind("\n", 0, pos)
                prior = text[prev + 1 : pos]
                if "\t" not in prior and "|" not in prior:
                    break
                header = prior
                header_at = prev + 1
                pos = prev
        if len(header.encode()) > 768:
            # A long header controls every row. Use the whole header or fail closed.
            raise ProviderUnavailableError("source_evidence_too_dense")
        first = max(0, bisect_right(offsets, start) - 1)
        last = max(0, bisect_right(offsets, end - 1) - 1)
        result.append(
            Section(
                start,
                end,
                left,
                right,
                header,
                header_at,
                pages[first][1] if pages else None,
                pages[last][1] if pages else None,
            )
        )
    return result


def linked_ids(text: str) -> list[str]:
    """Track explicit external and internal requirement and scenario references."""
    return sorted(set(_IDENT.findall(text)))


def limiting_locations(text: str) -> Iterator[tuple[int, int]]:
    """Index every occurrence of an explicit restriction in the original text."""
    offset = 0
    for row in text.splitlines(keepends=True):
        line = row.rstrip("\r\n")
        if _LIMITING_RULE.search(line) and line.strip():
            yield offset, offset + len(line)
        offset += len(row)


def source_contract(source: AISource, scope: UUID, contract: str) -> str:
    """Prevent sharing across document lineage, rule version, file role or provider."""
    return signature(
        [
            POLICY,
            str(scope),
            source.display_name,
            source.category,
            source.media_type,
            contract,
        ]
    )


async def read_receipt(storage: ArtifactStorage, key: str, limit: int) -> dict | None:
    """Check the complete content against the saved fingerprint."""
    entry = await read_json(storage, key, limit)
    if (
        entry
        and isinstance(body := entry.get("body"), dict)
        and signature(body) == entry.get("sha256")
    ):
        return body
    return None


async def write_receipt(
    storage: ArtifactStorage, key: str, value: dict, limit: int = 12_000_000
) -> None:
    """Replace one complete verified checkpoint atomically."""
    record = {"sha256": signature(value), "body": value}
    payload = json.dumps(record, ensure_ascii=False).encode()
    if len(payload) > limit:
        raise ProviderUnavailableError(
            "source_evidence_too_dense",
            message=(
                "The complete index entry exceeds its storage limit. "
                "The verified sections are saved for recovery."
            ),
        )
    await storage.save(
        object_key=key,
        content=BytesAsyncReader(payload),
        content_type="application/json",
    )


def quote_spans(
    text: str, quote: str, start: int, end: int
) -> Iterator[tuple[int, int]]:
    """Keep every exact original location, including repeated source statements."""
    pos = start
    while (index := text.find(quote, pos, end)) >= 0:
        yield index, index + len(quote)
        pos = index + 1


def manifest_documents(
    context: SourceContext, identities: Sequence[SourceObjectIdentity]
) -> list[dict]:
    """Bind selected file versions and the recorded permission scope to a snapshot."""
    files = {str(identity.artifact_id): identity for identity in identities}
    rows = []
    for source in context.sources:
        identity = files[str(source.artifact_id)]
        rows.append(
            {
                "artifact_id": str(source.artifact_id),
                "object_id": str(identity.object_id),
                "sha256": identity.checksum_sha256,
                "category": source.category,
                "status": "pending",
            }
        )
    return rows
