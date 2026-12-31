"""Index verified project artifacts for reuse across stages.

Store section offsets and reference locations under the exact artifact version.
Rebuild a stale index from the verified source and keep approval checks separate.
"""

import hashlib
import json
import re
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import partial
from typing import TYPE_CHECKING
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.lifecycle.dependency_graph import (
    REFERENCE,
    DependencyImpact,
    DependencyLink,
    design_dependencies,
    downstream,
    markdown_edges,
    permission_links,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import DomainError

if TYPE_CHECKING:
    from core.v1.services.data_design.evidence import EvidenceItem
    from core.v1.services.lifecycle.evidence_service import PriorEvidence

_LIMIT = 5_000_000
_HEADING = re.compile(r"(?m)^## (?:((?:REQ|TC)-\d+) · )?")
_STORY = re.compile(r"\bREQ-\d{3,}\b")
_LOCAL = re.compile(r"(?m)^- \*\*Type:\*\* (functional|business)$")


class Section(BaseModel):
    """Use character offsets into the original text, including all qualifiers."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    owner: str | None
    start: int
    end: int
    dependencies: tuple[str, ...]
    shared: bool


class EvidenceIndex(BaseModel):
    """An artifact-local slice of the project index, independent of review status."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    identity: str
    version: UUID
    artifact_id: UUID
    object_id: UUID
    kind: str
    content_hash: str
    sections: tuple[Section, ...] = ()
    references: dict[str, tuple[str, ...]]
    scenario_counts: dict[str, int] = Field(default_factory=dict)
    owners: tuple[str, ...] = ()
    links: tuple[DependencyLink, ...] = ()
    uncertain: bool = False

    def matches(self, text: str) -> bool:
        """A caller may have projected or edited a copy of this source."""
        return hashlib.sha256(text.encode()).hexdigest() == self.content_hash

    def positions(self, group: str, keys: set[str]) -> set[int]:
        """Find rows connected to the requested identifiers in a typed array."""
        prefix = f"/{group}/"
        return {
            int(path[len(prefix) :].partition("/")[0])
            for key in keys
            for path in self.references.get(key, ())
            if path.startswith(prefix)
            and path[len(prefix) :].partition("/")[0].isdigit()
        }


@dataclass(frozen=True, slots=True)
class ProjectReferences:
    """Join current artifact indexes only within an authorized evidence selection."""

    version: UUID
    by_kind: dict[str, EvidenceIndex]

    @classmethod
    def bind(cls, sources: tuple[AISource, ...]) -> ProjectReferences | None:
        """Reject stale indexes, ambiguous owners and mixed versions."""
        by_kind = {}
        version = None
        for source in sources:
            index = source.evidence_index
            if (
                index is None
                or source.category in by_kind
                or index.kind != source.category
                or index.artifact_id != source.artifact_id
                or not isinstance(source.content, str)
                or not index.matches(source.content)
                or (version is not None and index.version != version)
            ):
                return None
            by_kind[source.category] = index
            version = index.version
        return cls(version, by_kind) if version is not None else None

    def positions(self, kind: str, group: str, keys: set[str]) -> set[int]:
        """Return candidate row positions. The consumer checks the typed owner."""
        return self.by_kind[kind].positions(group, keys)

    def impact(self, changed: set[str]) -> DependencyImpact:
        """Resolve the full chain of consumers within this authorized collection."""
        owners = {owner for index in self.by_kind.values() for owner in index.owners}
        links = [edge for index in self.by_kind.values() for edge in index.links]
        uncertain = any(index.uncertain for index in self.by_kind.values())
        return downstream(owners, links, changed, uncertain=uncertain)


def _digest(value: object) -> str:
    """Hash the canonical JSON representation of a cache key or payload."""
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _build(
    text: str,
    identity: str,
    digest: str,
    kind: str,
    version: UUID,
    artifact_id: UUID,
    object_id: UUID,
) -> EvidenceIndex:
    """Index the original document without rewriting its text or identifiers."""
    references: dict[str, list[str]] = {}
    sections = []
    counts: dict[str, int] = {}
    owners = set()
    links = []
    uncertain = False

    def record(location: str, values: set[str]) -> None:
        """Associate each identifier with its source location once per row."""
        for value in sorted(values):
            references.setdefault(value, []).append(location)

    if kind in {"requirement_baseline", "test_case_baseline", "context_package"}:
        if kind == "context_package":
            owners, links, uncertain = permission_links(text)
        headings = list(_HEADING.finditer(text))
        for i, heading in enumerate(headings):
            start = heading.start()
            end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
            body = text[start:end]
            refs = REFERENCE.findall(body)
            if owner := heading[1]:
                uncertain |= owner in owners
                owners.add(owner)
                children = set(re.findall(r"(?m)^### (REQ-\d+-SC-\d+)\b", body))
                owners.update(children)
                links.extend(markdown_edges(owner, body, str(start)))
            elif re.search(r"(?mi)^- \*\*(?:Open item|Conflict):\*\*", body):
                uncertain = True
            record(str(start), set(refs))
            for ref in refs:
                if "-SC-" in ref:
                    counts[ref] = counts.get(ref, 0) + 1
            sections.append(
                Section(
                    owner=heading[1],
                    start=start,
                    end=end,
                    dependencies=tuple(sorted(set(_STORY.findall(body)))),
                    shared=not bool(_LOCAL.search(body)),
                )
            )
    else:
        document = json.loads(text)
        json_links, json_owners, uncertain = design_dependencies(document)
        links.extend(json_links)
        owners.update(json_owners)

        # Index records by their JSON pointer. Shared metadata is retained
        # separately from the rows so a reference never grants authorization.
        def visit(value: object, path: str) -> None:
            """Walk JSON values using escaped pointers into the original document."""
            if isinstance(value, dict):
                for name, child in value.items():
                    visit(child, f"{path}/{name.replace('~', '~0').replace('/', '~1')}")
            elif isinstance(value, list):
                for i, child in enumerate(value):
                    visit(child, f"{path}/{i}")
            elif isinstance(value, str):
                refs = set(REFERENCE.findall(value))
                # An acceptance scenario is also owned by its parent requirement.
                if path.endswith("/scenario_id") and re.fullmatch(
                    r"REQ-\d+-SC-\d+", value
                ):
                    refs.add(value.partition("-SC-")[0])
                record(path, refs)

        visit(document, "")
    return EvidenceIndex(
        identity=identity,
        version=version,
        artifact_id=artifact_id,
        object_id=object_id,
        kind=kind,
        content_hash=digest,
        sections=tuple(sections),
        references={key: tuple(paths) for key, paths in references.items()},
        scenario_counts=counts,
        owners=tuple(sorted(owners)),
        links=tuple(links),
        uncertain=uncertain,
    )


def _valid(index: EvidenceIndex, text: str, identity: str, digest: str) -> bool:
    """Require the same artifact and a complete partition of its sections."""
    if (
        index.identity != identity
        or index.content_hash != digest
        or _digest(
            [
                str(index.version),
                str(index.artifact_id),
                str(index.object_id),
                digest,
                index.kind,
            ]
        )
        != identity
    ):
        return False
    if not index.sections:
        return True
    # Require a complete ordered partition. A partial cache cannot hide a story.
    starts = [m.start() for m in _HEADING.finditer(text)]
    return len(starts) == len(index.sections) and all(
        section.start == start
        and section.end == (starts[i + 1] if i + 1 < len(starts) else len(text))
        for i, (section, start) in enumerate(zip(index.sections, starts, strict=True))
    )


async def index_source(
    storage: ArtifactStorage,
    version: UUID,
    source: AISource,
    object_id: UUID,
    checksum: str,
) -> AISource:
    """Index only verified bytes, with an independent key for each artifact revision."""
    if not isinstance(source.content, str) or source.category not in {
        "context_package",
        "requirement_baseline",
        "data_source_catalog",
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
        "architecture_design",
        "test_case_baseline",
        "html_prototype",
        "synthetic_dataset",
        "implementation_plan",
    }:
        return source
    identity = _digest(
        [
            str(version),
            str(source.artifact_id),
            str(object_id),
            checksum,
            source.category,
        ]
    )
    key = f"evidence/{version}/project-index-v2/{identity}.json"
    text = source.content
    if hashlib.sha256(text.encode()).hexdigest() != checksum:
        return source
    try:
        saved = await read_json(storage, key, _LIMIT)
        if saved and saved.get("digest") == _digest(saved.get("index")):
            with suppress(ValidationError):
                index = EvidenceIndex.model_validate(saved["index"])
                if _valid(index, text, identity, checksum):
                    return replace(source, evidence_index=index)
        index = _build(
            text,
            identity,
            checksum,
            source.category,
            version,
            source.artifact_id,
            object_id,
        )
        payload = index.model_dump(mode="json")
        if len(json.dumps(payload).encode()) < _LIMIT - 128:
            await save_json(
                storage, key, {"index": payload, "digest": _digest(payload)}
            )
        return replace(source, evidence_index=index)
    except DomainError, OSError, ValueError, RecursionError:
        # The verified artifact is still available for ordinary full processing.
        return source


async def index_inputs[T: ("EvidenceItem", "PriorEvidence")](
    storage: ArtifactStorage, version: UUID, items: tuple[T, ...]
) -> tuple[T, ...]:
    """Attach private indexes to the approved inputs in their original order."""

    async def attach(item: T) -> T:
        """Preserve the input metadata when adding an index to its source."""
        source = await index_source(
            storage, version, item.source, item.object_id, item.checksum_sha256
        )
        return replace(item, source=source)

    return tuple(
        await run_independent((partial(attach, item) for item in items), limit=4)
    )
