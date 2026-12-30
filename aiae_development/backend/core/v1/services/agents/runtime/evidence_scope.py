"""Select supplemental evidence for drafts without changing approval lineage.

Keep lineage intact and retain full evidence when a draft or repair cannot be scoped.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Collection, Set
from dataclasses import asdict, astuple, dataclass, replace
from typing import TYPE_CHECKING
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource

if TYPE_CHECKING:
    from core.v1.services.context.source_context_builder import SourceContext
    from core.v1.services.lifecycle.source_manifest import ProjectSourceManifest

BUSINESS_DOCUMENTS = frozenset({"business_requirements", "business_rules"})
# Older requests used the artifact kind in place of the upload category.
SUPPLEMENTAL_DOCUMENTS = BUSINESS_DOCUMENTS | {"source_document"}
_REGISTER = "## Source register\n"
_CITATION = re.compile(r"\[[^\[\]\n]+ \| [a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\]")
_SUFFIX = re.compile(rf"(?: {_CITATION.pattern})+$", re.M)


def compact_context_citations(source: AISource) -> AISource:
    """Shorten repeated Context citations on prompt copies using their own register."""
    text = source.content
    if source.category != "context_package" or not isinstance(text, str):
        return source
    compact = compact_context_text(text)
    return replace(source, content=compact) if compact != text else source


def compact_context_text(text: str) -> str:
    """Keep repeated references short, with a reversible register in the package."""
    if text.count(_REGISTER) != 1 or "[source " in text:
        return text
    body, marker, register = text.partition(_REGISTER)
    counts = Counter(
        ref for tail in _SUFFIX.finditer(body) for ref in _CITATION.findall(tail[0])
    )
    entries = register.splitlines(keepends=True)
    aliases = {}
    for i, entry in enumerate(entries):
        label, _, ref = entry.rstrip("\n").partition(": ")
        if (
            label not in {"- Source", "- Formal answer", "- Project note"}
            or counts[ref] < 2
        ):
            continue
        if ref in aliases:
            return text
        aliases[ref] = f"[source {len(aliases) + 1}]"
        entries[i] = entry.replace(ref, f"{aliases[ref]} {ref}")
    if not aliases:
        return text
    # A literal reference inside a sentence is part of the claim. Only replace
    # the citation list at the end, preserving each document's position.
    body = _SUFFIX.sub(
        lambda tail: _CITATION.sub(lambda m: aliases.get(m[0], m[0]), tail[0]), body
    )
    compact = body + marker + "".join(entries)
    return compact if len(compact) < len(text) else text


def draft_sources(
    sources: tuple[AISource, ...],
    required: set[str],
    *,
    originals: tuple[AISource, ...],
) -> tuple[AISource, ...]:
    """Omit reviewed business text only on initial drafts with approved inputs."""
    available = {s.category for s in sources if s.content}
    if not {"requirement_baseline", *required} <= available or any(
        k.startswith("prior_") for k in available
    ):
        return sources
    documents = [
        doc
        for doc in originals
        if doc.category in BUSINESS_DOCUMENTS
        and isinstance(doc.content, str)
        and doc in sources
    ]
    contexts = [s for s in sources if s.category == "context_package"]
    if not documents or len(contexts) != 1 or not isinstance(contexts[0].content, str):
        return sources
    from pydantic import ValidationError

    from core.v1.services.context.package_revision import saved_package
    from core.v1.services.context.source_extractors import UNTRUSTED_SOURCE_NOTICE

    try:
        package = saved_package(contexts[0].content)
    except ValidationError:
        return sources
    if package is None:
        return sources
    omit = set()
    envelope = f"{UNTRUSTED_SOURCE_NOTICE}\n\nBEGIN SOURCE DATA\n"
    for doc in documents:
        text = doc.content
        if text.startswith(envelope) and text.endswith("\nEND SOURCE DATA"):
            text = text[len(envelope) : -len("\nEND SOURCE DATA")]
        lines = tuple(line for line in text.splitlines() if line.strip())
        if not lines:
            continue
        for section in package.sections:
            # Preserve clause order, qualifiers and repeated lines. An assumption,
            # another document or an open question interrupts the exact match.
            claims = tuple(
                row.text
                if row.classification == "supported"
                and row.source_references == [str(doc.artifact_id)]
                else None
                for row in section.statements
            )
            if any(
                claim == lines[0] and claims[i : i + len(lines)] == lines
                for i, claim in enumerate(claims)
            ):
                omit.add(doc)
                break
    return tuple(s for s in sources if s not in omit)


def repair_sources(
    sources: tuple[AISource, ...], selected: Set[str] | None
) -> tuple[AISource, ...]:
    """Unknown or absent selections mean the repair needs all available evidence."""
    if selected is None or not selected <= {str(s.artifact_id) for s in sources}:
        return sources
    return tuple(
        s
        for s in sources
        if s.category not in SUPPLEMENTAL_DOCUMENTS or str(s.artifact_id) in selected
    )


@dataclass(frozen=True, slots=True)
class EvidenceInput:
    """Identify one authorized artifact revision without retaining private text."""

    artifact_id: str
    kind: str
    object_id: str | None
    source_hash: str
    inventory_key: str | None
    availability: str = "eligible"


@dataclass(frozen=True, slots=True)
class EvidenceUse:
    """Record projected bytes and the locators verified by the caller's scope."""

    artifact_id: str
    kind: str
    state: str
    projection_hash: str | None
    locations: tuple[str, ...] = ()
    reason: str = "exact_input"


def _evidence_digest(value: object) -> str:
    """Serialize a provenance record deterministically without storing its source."""
    return hashlib.sha256(json.dumps(value, separators=(",", ":")).encode()).hexdigest()


def _source_hash(source: AISource) -> str:
    """Hash the displayed bytes without interpreting a binary upload as text."""
    content = source.content
    return hashlib.sha256(
        content.encode() if isinstance(content, str) else content
    ).hexdigest()


@dataclass(frozen=True, slots=True)
class RequestEvidenceSelection:
    """Separate the complete authorized stage inventory from the current projection.

    The inventory identifies the allowed inputs for this operation. The project
    index behind each inventory key retains its complete section and relationship
    inventory. Human approval continues to belong to the original artifact.
    """

    version: str
    inventory: tuple[EvidenceInput, ...]
    selected: tuple[EvidenceUse, ...]
    targets: tuple[str, ...]
    reason: str
    inventory_identity: str
    identity: str
    visible: tuple[tuple[str, str, str], ...]
    decision_inventory: tuple[str, ...]
    included_decisions: tuple[str, ...]
    project_sources: ProjectSourceManifest | None = None
    authority_identity: str | None = None

    def matches(self, sources: tuple[AISource, ...]) -> bool:
        """Ensure filtering, replacing, or reordering a source invalidates this
        selection.
        """
        return self.visible == tuple(
            (str(s.artifact_id), s.category, _source_hash(s)) for s in sources
        )

    def trace_summary(self) -> dict:
        """Expose counts and fixed reasons only. Raw identifiers remain in private
        receipts.
        """
        states = Counter(row.state for row in self.selected)
        return {
            "evidence_inventory_sha256": self.inventory_identity,
            "evidence_selection_sha256": self.identity,
            "evidence_inventory_count": len(self.inventory),
            "evidence_included_count": states["included"],
            "evidence_projected_count": states["projected"],
            "evidence_excluded_count": states["excluded"],
            "evidence_unreadable_count": states["unreadable"],
            "evidence_unresolved_count": states["unresolved"],
            "evidence_target_count": len(self.targets),
            "evidence_scope_reason": self.reason,
        }

    def record(self) -> dict:
        """Persist the contributing immutable inputs and selection alongside a
        checked result.
        """
        return {
            "policy": 1,
            "version": self.version,
            "inventory": [asdict(row) for row in self.inventory],
            **(
                {"project_source_inventory": self.project_sources.record()}
                if self.project_sources
                else {}
            ),
            "selection": [
                dict(asdict(row), locations=list(row.locations))
                for row in self.selected
            ],
            "decisions": [
                {
                    "decision_sha256": key,
                    "state": "included"
                    if key in self.included_decisions
                    else "outside_assignment",
                }
                for key in self.decision_inventory
            ],
            "targets": list(self.targets),
            **self.trace_summary(),
        }

    def matches_record(self, previous: object) -> bool:
        """Reuse verified work only when all its inputs and authority still match."""
        if not isinstance(previous, dict):
            return False
        current = self.record()
        before = dict(previous)
        old_manifest = before.pop("project_source_inventory", None)
        manifest = current.pop("project_source_inventory", None)
        if current != before:
            return False
        if old_manifest == manifest:
            return True
        # A historical receipt cannot authenticate a newly introduced project
        # identity. Only the catalog of unassigned documents may differ.
        if not manifest or not isinstance(old_manifest, dict):
            return False
        if (
            old_manifest.get("project") != manifest["project"]
            or old_manifest.get("version") != self.version
            or manifest["version"] != self.version
        ):
            return False
        try:
            linked = {row.artifact_id for row in (*self.inventory, *self.selected)}
            old_sources = old_manifest["sources"]
            if not isinstance(old_sources, list) or not all(
                isinstance(row, dict) for row in old_sources
            ):
                return False
            if old_manifest.get("sha256") != _evidence_digest(
                [manifest["project"], self.version, old_sources]
            ):
                return False
            previous_rows = {row["artifact_id"]: row for row in old_sources}
            if len(previous_rows) != len(old_sources):
                return False
            current_rows = {row["artifact_id"]: row for row in manifest["sources"]}
            return all(
                previous_rows.get(key) == current_rows.get(key) for key in linked
            )
        except KeyError, TypeError, ValueError:
            return False


def _decision_hashes(messages: tuple[AIMessage, ...]) -> tuple[str, ...]:
    """Bind validated decisions to their exact content while keeping text private."""
    return tuple(_evidence_digest(astuple(message)) for message in messages)


def _included_decisions(
    inventory: tuple[str, ...], messages: tuple[AIMessage, ...]
) -> tuple[str, ...]:
    """Mark only exact source-backed decisions forwarded in the current request."""
    if not inventory:
        return ()
    visible = set(_decision_hashes(messages))
    return tuple(key for key in inventory if key in visible)


def _selection(
    version: str,
    inventory: tuple[EvidenceInput, ...],
    sources: tuple[AISource, ...],
    targets: tuple[str, ...],
    reason: str,
    locations: dict[tuple[str, str], tuple[str, ...]],
    decision_inventory: tuple[str, ...] = (),
    included_decisions: tuple[str, ...] = (),
    project_sources: ProjectSourceManifest | None = None,
) -> RequestEvidenceSelection:
    """Bind the current version and every omission to the exact visible bytes."""
    inventory_binding = [
        version,
        [astuple(item) for item in inventory],
        decision_inventory,
    ]
    authority_identity = None
    if project_sources is not None:
        # A linked upload can be reclassified or superseded without changing
        # its bytes. Unassigned catalog entries must not invalidate this work.
        linked = {row.artifact_id for row in inventory}
        linked.update(str(source.artifact_id) for source in sources)
        authority_identity = _evidence_digest(
            [
                project_sources.project,
                project_sources.version,
                [
                    astuple(row)
                    for row in project_sources.sources
                    if row.artifact_id in linked
                ],
            ]
        )
        inventory_binding.append(authority_identity)
    inventory_hash = _evidence_digest(inventory_binding)
    originals = {(row.artifact_id, row.kind): row for row in inventory}
    visible = tuple((str(s.artifact_id), s.category, _source_hash(s)) for s in sources)
    entries = []
    seen = set()
    for artifact, kind, digest in visible:
        key = artifact, kind
        seen.add(key)
        original = originals.get(key)
        state = (
            "included" if original and original.source_hash == digest else "projected"
        )
        if original and original.availability in {"unreadable", "unresolved"}:
            state = original.availability
        basis = "exact_input" if state == "included" else reason
        entries.append(
            EvidenceUse(artifact, kind, state, digest, locations.get(key, ()), basis)
        )
    for key, row in originals.items():
        if key not in seen:
            state = (
                row.availability
                if row.availability in {"unreadable", "unresolved"}
                else "excluded"
            )
            entries.append(
                EvidenceUse(
                    row.artifact_id,
                    row.kind,
                    state,
                    None,
                    reason=(
                        "outside_assignment"
                        if row.availability == "eligible"
                        else row.availability
                    ),
                )
            )
    uses = tuple(entries)
    identity = _evidence_digest(
        [
            1,
            inventory_hash,
            [astuple(item) for item in uses],
            targets,
            reason,
            included_decisions,
        ]
    )
    return RequestEvidenceSelection(
        version,
        inventory,
        uses,
        targets,
        reason,
        inventory_hash,
        identity,
        visible,
        decision_inventory,
        included_decisions,
        project_sources,
        authority_identity,
    )


def bind_evidence_selection(
    request: AIRequest,
    approved_sources: tuple[AISource, ...],
    *,
    targets: Collection[str] = (),
    reason: str = "approved_inventory",
    decisions: tuple[AIMessage, ...] = (),
    version: UUID | None = None,
) -> AIRequest:
    """Record authorized inputs before a stage projection, independently of prompt
    formatting.
    """
    from core.v1.services.lifecycle.dependency_graph import REFERENCE

    if reason not in {
        "approved_inventory",
        "stage_projection",
        "linked_review",
        "local_repair",
        "exact_query",
        "wider_evidence",
    }:
        raise ValueError("Unknown evidence selection reason.")
    records = []
    versions = set()
    locators = {}
    keys = set(targets)
    if any(not REFERENCE.fullmatch(key) for key in keys):
        return request
    for source in approved_sources:
        digest = _source_hash(source)
        index = source.evidence_index
        if index:
            if (
                index.artifact_id != source.artifact_id
                or index.kind != source.category
                or digest != index.content_hash
            ):
                return request
            versions.add(index.version)
        identifier = str(source.artifact_id)
        records.append(
            EvidenceInput(
                identifier,
                source.category,
                str(index.object_id) if index else None,
                digest,
                index.identity if index else None,
            )
        )
        if index and keys:
            locators[identifier, source.category] = tuple(
                sorted({path for key in keys for path in index.references.get(key, ())})
            )
    if version is not None:
        versions.add(version)
    if (
        len(versions) != 1
        or not records
        or len({(r.artifact_id, r.kind) for r in records}) != len(records)
    ):
        return request
    if any(source.scope_fallback for source in request.sources):
        reason = "wider_evidence"
    decision_inventory = _decision_hashes(decisions)
    selection = _selection(
        str(versions.pop()),
        tuple(records),
        request.sources,
        tuple(sorted(keys)),
        reason,
        locators,
        decision_inventory,
        _included_decisions(decision_inventory, request.messages),
    )
    return replace(request, evidence_selection=selection)


def request_evidence_selection(request: AIRequest) -> RequestEvidenceSelection | None:
    """Rebind inherited receipts to current bytes after a later projection or repair."""
    original = request.evidence_selection
    if original is None:
        return None
    if any(
        source.evidence_index and str(source.evidence_index.version) != original.version
        for source in request.sources
    ):
        raise ValueError(
            "The selected evidence belongs to a different project version."
        )
    included = _included_decisions(original.decision_inventory, request.messages)
    if original.matches(request.sources) and original.included_decisions == included:
        return original
    previous = {(row.artifact_id, row.kind): row for row in original.selected}
    locations = {}
    for source in request.sources:
        key = str(source.artifact_id), source.category
        row = previous.get(key)
        if row and row.locations and row.projection_hash == _source_hash(source):
            locations[key] = row.locations
    return _selection(
        original.version,
        original.inventory,
        request.sources,
        original.targets,
        "selection_changed",
        locations,
        original.decision_inventory,
        included,
        original.project_sources,
    )


def scoped_evidence_request(
    request: AIRequest, scoped: AIRequest, targets: Collection[str], *, reason: str
) -> AIRequest:
    """Carry the same complete inventory into the next verified stage projection."""
    prior = request.evidence_selection
    if prior is None:
        return bind_evidence_selection(
            scoped, request.sources, targets=targets, reason=reason
        )
    locators = {}
    for source in request.sources:
        index = source.evidence_index
        if (
            index
            and index.version.hex == UUID(prior.version).hex
            and index.artifact_id == source.artifact_id
        ):
            locators[str(source.artifact_id), source.category] = tuple(
                sorted(
                    {
                        path
                        for target in targets
                        for path in index.references.get(target, ())
                    }
                )
            )
    if any(s.scope_fallback for s in scoped.sources):
        reason = "wider_evidence"
    return replace(
        scoped,
        evidence_selection=_selection(
            prior.version,
            prior.inventory,
            scoped.sources,
            tuple(sorted(targets)),
            reason,
            locators,
            prior.decision_inventory,
            _included_decisions(prior.decision_inventory, scoped.messages),
            prior.project_sources,
        ),
    )


def source_context_selection(
    request: AIRequest, context: SourceContext, *, reason: str = "exact_query"
) -> AIRequest:
    """Record admitted upload objects, skipped sources and saved query projections.

    Object checksums come from the authorized snapshot; prepared prompt bytes may
    be rendered text, accounting for eligible uploads independently of extraction.
    """
    from core.v1.services.context.source_inventory import PreparedSource
    from core.v1.services.lifecycle.api_contract import ContractSource
    from core.v1.services.lifecycle.evidence_query import SavedQuerySource

    version = getattr(context, "system_version_id", None)
    if not isinstance(version, UUID):
        # An unbound preview can still be rendered, but cannot furnish reusable proof.
        return (
            replace(request, evidence_selection=None)
            if request.evidence_selection
            else request
        )
    skipped = getattr(context, "sources_skipped", ())
    sources = {s.artifact_id: s for s in request.sources}
    statuses = {
        str(s.artifact_id): (
            "unreadable" if "read safely" in (s.reason or "") else "ineligible"
        )
        for s in skipped
    }
    records = []
    locations = {}
    fallback = False
    for item in getattr(context, "object_identities", ()):
        s = sources.get(item.artifact_id)
        inventory_key = None
        if isinstance(s, ContractSource):
            locations[str(item.artifact_id), s.category] = s.locations
        if isinstance(s, PreparedSource) and s.inventory:
            identities = tuple(
                _evidence_digest(
                    (entry.source_reference, entry.kind, entry.identifier, entry.quote)
                )
                for entry in s.inventory
            )
            inventory_key = _evidence_digest(identities)
            locations[str(item.artifact_id), s.category] = tuple(
                "obligation/" + key for key in identities
            )
        records.append(
            EvidenceInput(
                str(item.artifact_id),
                s.category if s else "source_document",
                str(item.object_id),
                item.checksum_sha256,
                inventory_key,
                statuses.get(str(item.artifact_id), "eligible"),
            )
        )
    known = {r.artifact_id for r in records}
    for s in request.sources:
        key = str(s.artifact_id), s.category
        if key[0] in known:
            continue
        if isinstance(s, SavedQuerySource):
            if s.source_version != str(context.system_version_id):
                raise ValueError("Saved evidence belongs to a different version.")
            records.append(
                EvidenceInput(
                    *key,
                    s.source_object,
                    s.source_checksum,
                    s.inventory_key,
                    "eligible"
                    if s.locations
                    else "unreadable"
                    if s.query_reason == "unreadable"
                    else "unresolved",
                )
            )
            locations[key] = s.locations
            fallback |= s.query_reason not in {
                "linked_sections",
                "linked_records",
                "complete_source",
            }
        else:
            records.append(EvidenceInput(*key, None, _source_hash(s), None))
    excluded = {str(s.artifact_id) for s in skipped}
    for item in sorted(excluded - {r.artifact_id for r in records}):
        records.append(
            EvidenceInput(item, "source_document", None, "", None, statuses[item])
        )
    manifest = getattr(context, "project_source_manifest", None)
    if manifest and manifest.version != str(context.system_version_id):
        raise ValueError("The project inventory belongs to a different version.")
    result = _selection(
        str(context.system_version_id),
        tuple(records),
        request.sources,
        (),
        "wider_evidence" if fallback else reason,
        locations,
        project_sources=manifest,
    )
    return replace(request, evidence_selection=result)
