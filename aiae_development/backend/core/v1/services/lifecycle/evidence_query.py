"""Retrieve complete approved records for a narrow project question.

Use exact IDs and headings first. Related vocabulary only proposes candidates.
Uncertain ownership, reference cycles across unavailable sources, and conflicting
claims retain broader evidence; they cannot manufacture a verified answer.
"""

import json
import re
from dataclasses import dataclass
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.lifecycle.dependency_graph import REFERENCE
from core.v1.services.lifecycle.evidence_index import EvidenceIndex
from core.v1.storage.artifact_storage import ArtifactStorage

_TERMS = re.compile(r"[^\W_]+", re.UNICODE)
# Heading matches nominate records. Negative outcomes and access rules can
# govern a different record even when their text contains no explicit link.
_GUARD = re.compile(
    r"\b(?:permissions?|access|authori[sz]\w*|restrict\w*|except\w*|exclu\w*|unless|"
    r"deny|denies|denied|denials?|prohibit\w*|forbid\w*|withdraw\w*|revok\w*|"
    r"revocation|cannot|not|never|no|only (?:if|when|for|after|before)|"
    r"conflict\w*|unresolved|fail\w*)\b",
    re.I,
)
_STOP = frozenset(
    [
        "a",
        "an",
        "are",
        "as",
        "at",
        "and",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "how",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "which",
        "with",
    ]
)
_CONCEPTS = (
    frozenset(
        {"permission", "permissions", "authorization", "access", "role", "roles"}
    ),
    frozenset({"deny", "denied", "prohibit", "prohibited", "forbidden"}),
    frozenset({"withdraw", "withdrawal", "revoke", "revocation"}),
    frozenset({"retry", "recovery", "resume", "failure"}),
)


@dataclass(frozen=True, slots=True)
class QueryPassages:
    """The visible excerpt, its original locations and the reason for widening."""

    content: str
    locations: tuple[str, ...]
    reason: str


def _relevant_headings(query: str, names: dict[str, str]) -> set[str]:
    """Nominate heading matches; ambiguous matches must all be retained."""
    terms = set(_TERMS.findall(query.casefold())) - _STOP
    if not terms:
        return set()
    expanded = terms | set().union(*(v for v in _CONCEPTS if v & terms))
    scores = {
        key: len(words & terms) * 2 + len(words & expanded)
        for key, name in names.items()
        if (words := set(_TERMS.findall(name.casefold())) - _STOP) & expanded
    }
    return set(scores)


def _wider(text: str, budget: int, reason: str) -> QueryPassages:
    """Never present an arbitrary prefix as a complete answer to the question."""
    if len(text.encode()) <= budget:
        return QueryPassages(text, ("",), reason)
    notice = (
        "[The requested evidence could not be isolated within the current request. "
        "A complete answer requires a broader review of this saved artifact.]"
    )
    return QueryPassages(notice, (), "unresolved_scope")


def _linked_sections(
    source: AISource, index: EvidenceIndex, query: str, keys: set[str], budget: int
) -> QueryPassages:
    """Read complete owner sections together with their dependencies and shared
    controls.
    """
    text = source.content
    relevant = {s.owner: s for s in index.sections if s.owner}
    if (
        len(relevant) != sum(s.owner is not None for s in index.sections)
        or not relevant
    ):
        return _wider(text, budget, "ambiguous_scope")
    targets = set(keys)
    if not targets:
        headings = {
            k: text[s.start : s.end].partition("\n")[0] for k, s in relevant.items()
        }
        targets = _relevant_headings(query, headings)
    if not targets <= index.references.keys():
        return _wider(text, budget, "unresolved_target")
    locations = {p for key in targets for p in index.references.get(key, ())}
    selected = {
        s.owner for s in index.sections if str(s.start) in locations and s.owner
    }
    if not selected:
        return _wider(text, budget, "unresolved_target")
    selected.update(
        s.owner
        for s in index.sections
        if s.owner
        and (
            (index.kind == "requirement_baseline" and s.shared)
            or _GUARD.search(text[s.start : s.end].replace("_", " "))
        )
    )
    pending = list(selected)
    while pending:
        row = relevant[pending.pop()]
        linked = set(row.dependencies)
        if index.kind == "test_case_baseline":
            linked.update(re.findall(r"\bTC-\d+\b", text[row.start : row.end].upper()))
        linked -= selected
        # A reference to external material cannot be reconstructed here.
        if not linked <= relevant.keys():
            return _wider(text, budget, "unresolved_dependencies")
        selected.update(linked)
        pending.extend(linked)
    rows = [s for s in index.sections if s.owner is None or s.owner in selected]
    intro = text[: index.sections[0].start]
    result = intro + "".join(text[s.start : s.end] for s in rows)
    if len(result.encode()) > budget:
        return _wider(text, budget, "unresolved_scope")
    return QueryPassages(result, tuple(str(s.start) for s in rows), "linked_sections")


def _linked_json(
    source: AISource, index: EvidenceIndex, query: str, keys: set[str], budget: int
) -> QueryPassages:
    """Select complete typed records and preserve shared document-level declarations."""
    from core.v1.services.lifecycle.dependency_graph import record_owner

    text = source.content
    try:
        document = json.loads(text)
    except ValueError, RecursionError:
        return _wider(text, budget, "unverified_scope")
    names = {}
    records = {}
    guarded = set()
    links = {}

    def connect(a: str, b: str) -> None:
        """Keep the full owner when a required row is nested in a typed parent."""
        links.setdefault(a, set()).add(b)
        links.setdefault(b, set()).add(a)

    def identify(
        value: object, path: str, group: str, parent: str | None = None
    ) -> None:
        """Identify every complete owned row; free text can nominate but never
        exclude controls.
        """
        if isinstance(value, dict):
            if owner := record_owner(group, value):
                if parent:
                    connect(parent, owner)
                parent = owner
                names[owner] = " ".join(
                    v
                    for k, v in value.items()
                    if k in {"name", "title", "label", "purpose"} and isinstance(v, str)
                )
                records[path] = owner
                if _GUARD.search(
                    json.dumps(value, ensure_ascii=False).replace("_", " ")
                ):
                    guarded.add(owner)
            for key, child in value.items():
                identify(
                    child,
                    path + "/" + key.replace("~", "~0").replace("/", "~1"),
                    key,
                    parent,
                )
        elif isinstance(value, list):
            for i, row in enumerate(value):
                identify(row, f"{path}/{i}", group, parent)

    identify(document, "", "")
    targets = keys or _relevant_headings(query, names)
    if not targets or not targets <= index.references.keys():
        return _wider(text, budget, "unresolved_target")
    selected = set(targets) | guarded
    for edge in index.links:
        connect(edge.dependency, edge.consumer)
    pending = list(selected)
    while pending:
        next_ids = links.get(pending.pop(), set()) - selected
        selected.update(next_ids)
        pending.extend(next_ids)
    if not selected.intersection(records.values()):
        return _wider(text, budget, "unresolved_target")
    retained = []

    def keep(value: object, path: str) -> object:
        """Retain original row order and all structure without a typed local owner."""
        if isinstance(value, dict):
            return {
                k: keep(v, path + "/" + k.replace("~", "~0").replace("/", "~1"))
                for k, v in value.items()
            }
        if isinstance(value, list):
            rows = []
            for i, row in enumerate(value):
                loc = f"{path}/{i}"
                owner = records.get(loc)
                if owner is None or owner in selected:
                    rows.append(keep(row, loc))
                    if owner:
                        retained.append(loc)
            return rows
        return value

    projected = json.dumps(
        keep(document, ""), ensure_ascii=False, separators=(",", ":")
    )
    # Nested rows may have a separate owner from the enclosing list item.
    # Never claim a successful retrieval if a selected child was dropped.
    if set(retained) != {path for path, key in records.items() if key in selected}:
        return _wider(text, budget, "unresolved_dependencies")
    if len(projected.encode()) > budget:
        return _wider(text, budget, "unresolved_scope")
    return QueryPassages(projected, tuple(sorted(retained)), "linked_records")


def query_passages(source: AISource, query: str, budget: int) -> QueryPassages:
    """Return complete linked Markdown sections or the broader required artifact."""
    text = source.content
    if not isinstance(text, str):
        return QueryPassages(
            "[This saved artifact requires a readable text source.]", (), "unreadable"
        )
    if re.search(r"\b(?:all|every|complete|entire|overview)\b", query, re.I):
        return _wider(text, budget, "complete_source")
    index = source.evidence_index
    if (
        not index
        or not index.matches(text)
        or index.kind != source.category
        or index.artifact_id != source.artifact_id
        or index.uncertain
    ):
        return _wider(text, budget, "unverified_scope")
    canonical = {ref.casefold(): ref for ref in index.references}
    keys = {canonical.get(ref.casefold(), ref) for ref in REFERENCE.findall(query)}
    if index.sections and index.kind in {"requirement_baseline", "test_case_baseline"}:
        return _linked_sections(source, index, query, keys, budget)
    if index.owners and source.media_type == "application/json":
        return _linked_json(source, index, query, keys, budget)
    return _wider(text, budget, "complete_source")


@dataclass(frozen=True, slots=True)
class SavedQuerySource(AISource):
    """Retain private provenance for a verified saved-artifact excerpt."""

    source_version: str = ""
    source_object: str = ""
    source_checksum: str = ""
    inventory_key: str | None = None
    locations: tuple[str, ...] = ()
    query_reason: str = "complete_source"


async def indexed_query(
    storage: ArtifactStorage,
    version: UUID,
    source: AISource,
    object_id: UUID,
    checksum: str,
    query: str,
    budget: int,
) -> SavedQuerySource:
    """Build the private index after the caller checks current access and object
    bytes.
    """
    from core.v1.services.lifecycle.evidence_index import index_source

    indexed = await index_source(storage, version, source, object_id, checksum)
    result = query_passages(indexed, query, budget)
    return SavedQuerySource(
        artifact_id=source.artifact_id,
        display_name=source.display_name,
        category="saved_" + source.category,
        media_type="text/plain",
        content=result.content,
        cacheable=result.content == source.content,
        source_version=str(version),
        source_object=str(object_id),
        source_checksum=checksum,
        inventory_key=indexed.evidence_index.identity
        if indexed.evidence_index
        else None,
        locations=result.locations,
        query_reason=result.reason,
    )
