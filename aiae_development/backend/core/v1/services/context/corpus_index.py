"""Build the complete source inventory before applying model input limits.

Store independently checked group results by authorized document lineage, preserve
exact positions, and publish a manifest only after rechecking the selected snapshot.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field, replace
from uuid import UUID
from weakref import WeakValueDictionary

from config.v1.metiq_config import GeminiConfig
from core.v1.services.agents.runtime.contracts import AIProvider, AISource
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import SourceInventoryItem
from core.v1.services.context.corpus_sections import (
    POLICY,
    Section,
    checksum,
    limiting_locations,
    linked_ids,
    manifest_documents,
    pdf_page_offsets,
    quote_spans,
    read_receipt,
    sections,
    signature,
    snapshot_key,
    source_contract,
    write_receipt,
)
from core.v1.services.context.large_source_evidence import (
    _EVIDENCE_VERSION,
    _MAP_PROMPT,
    EvidenceFact,
    LargeSourceEvidence,
    _section_results,
    _source_obligations,
)
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
    SourceObjectIdentity,
)
from core.v1.services.context.source_extractors import (
    UNTRUSTED_SOURCE_NOTICE,
    SourceExtractionError,
    label_untrusted_text,
)
from core.v1.services.context.source_inventory import PreparedSource
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from utils.v1.errors import DomainError, NotFoundError, ProviderUnavailableError

logger = logging.getLogger(__name__)
_DOCUMENT_LOCKS: WeakValueDictionary[tuple, asyncio.Lock] = WeakValueDictionary()


@asynccontextmanager
async def _document_lock(
    storage: ArtifactStorage, key: str, identity: SourceObjectIdentity
) -> AsyncIterator[None]:
    """Coordinate readers without sharing their permissions or extracted data."""
    if identity.object_key and isinstance(storage, LocalArtifactStorage):
        try:
            async with storage.lock_source(identity.object_key):
                yield
        except NotFoundError as exc:
            raise ProviderUnavailableError("source_evidence_incomplete") from exc
        return
    scope = (asyncio.get_running_loop(), id(storage), key)
    async with _DOCUMENT_LOCKS.setdefault(scope, asyncio.Lock()):
        yield


def extraction_contract(config: GeminiConfig) -> str:
    """Include the extraction instructions, chunking policy, reasoning and model."""
    from core.v1.services.context.pdf_evidence import ocr_contract

    return signature(
        [
            POLICY,
            _EVIDENCE_VERSION,
            _MAP_PROMPT,
            ocr_contract(config),
            config.GEMINI_MODEL,
            config.GEMINI_THINKING_LEVEL,
            config.GEMINI_EVIDENCE_CHUNK_BYTES,
        ]
    )


def _projection(
    source: AISource, facts: list[EvidenceFact], limits: list[tuple[int, int]]
) -> PreparedSource:
    """Carry all anchored facts, named controls and original table headers forward."""
    excerpt, inventory, passages = _source_obligations(source, facts)
    distinct = list(
        {(f.topic, f.claim, f.quote): f for f in facts if not f.identifier}.values()
    )
    text = excerpt + LargeSourceEvidence._render(distinct, verbatim=True, compact=True)
    known = {
        line
        for passage in (*passages, *(f.quote for f in facts))
        for line in passage.splitlines()
    }
    # A map can claim completeness while overlooking an ordinary untagged
    # sentence. Keep every distinct unrepresented source line, including its
    # original capitalization and spaces. The durable section map retains all
    # duplicates, order and neighbors. The caller rejects an oversized projection.
    assert isinstance(source.content, str)
    body = source.content
    wrapper = UNTRUSTED_SOURCE_NOTICE + "\n\nBEGIN SOURCE DATA\n"
    if body.startswith(wrapper) and body.endswith("\nEND SOURCE DATA"):
        body = body[len(wrapper) : -len("\nEND SOURCE DATA")]
    preserve = dict.fromkeys(source.content[a:b] for a, b in limits)
    pdf = (
        source.media_type == "application/pdf"
        or source.display_name.lower().endswith(".pdf")
    )
    markers = pdf and bool(pdf_page_offsets(body))
    for line in body.splitlines():
        if (
            line
            and line not in known
            and not (markers and line.startswith("Page ") and line[5:].isdecimal())
        ):
            preserve[line] = None
    additions = [line for line in preserve if line not in known]
    if additions:
        text = "\n".join([text, *additions])
        passages.extend(additions)
    return PreparedSource(
        artifact_id=source.artifact_id,
        display_name=source.display_name,
        category=source.category,
        media_type=source.media_type,
        content=text or "No material facts were extracted from this source.",
        passages=tuple(dict.fromkeys([*passages, *(f.quote for f in facts)])),
        inventory=tuple(inventory),
    )


@dataclass(slots=True)
class _DocumentIndex:
    """Keep one file's text and section workers in memory at a time."""

    source: AISource
    lineage: UUID
    checksum: str
    version: UUID
    storage: ArtifactStorage
    provider: AIProvider
    config: GeminiConfig
    contract: str
    progress: Callable[[int, int], None]
    expected_groups: int = field(default=0, init=False)
    verified_groups: set[int] = field(default_factory=set, init=False)

    def document_key(self) -> str:
        """Bind the document index to its exact object and extractor contract."""
        return (
            f"evidence/corpus/{self.version}/documents/{self.source.artifact_id}/"
            f"{self.checksum}-{self.contract}.json"
        )

    async def index(self) -> tuple[PreparedSource, dict]:
        """Bind matching receipts to this source and its current positions."""
        text = self.source.content
        assert isinstance(text, str)
        parts = sections(text, self.config.GEMINI_EVIDENCE_CHUNK_BYTES)
        self.expected_groups = len(parts)
        guard = source_contract(self.source, self.lineage, self.contract)
        root = f"evidence/corpus/{self.version}/groups/{guard}"
        # The extractor sees stable local source identity. Only the resulting exact
        # quotes can be rebound to a newly authorized artifact in this same lineage.
        stable_source = replace(self.source, artifact_id=self.lineage)
        slots = asyncio.Semaphore(self.config.GEMINI_EVIDENCE_MAX_CONCURRENCY)
        finished = reused = 0
        self.progress(0, len(parts))

        locks: dict[str, asyncio.Lock] = {}

        async def get_facts(key: str, excerpt: str) -> tuple[list[EvidenceFact], bool]:
            """Check one cached result or extract and save the current exact request."""
            receipt = await read_receipt(
                self.storage, key, max(500_000, len(excerpt.encode()) * 10)
            )
            if (
                receipt
                and receipt.get("text") == excerpt
                and receipt.get("contract") == guard
            ):
                facts = [EvidenceFact.model_validate(row) for row in receipt["facts"]]
                return facts, True
            facts = await LargeSourceEvidence._map(
                stable_source, excerpt, self.provider, self.config, slots
            )
            await write_receipt(
                self.storage,
                key,
                {
                    "contract": guard,
                    "text": excerpt,
                    "facts": [f.model_dump() for f in facts],
                },
                max(500_000, len(excerpt.encode()) * 10),
            )
            return facts, False

        async def group(index: int) -> tuple[list[EvidenceFact], dict]:
            """Reuse an exact section only with the same neighboring/header context."""
            nonlocal finished, reused
            part = parts[index]
            excerpt = part.excerpt(text)
            digest = checksum(excerpt)
            key = f"{root}/{digest}.json"
            lock = locks.setdefault(digest, asyncio.Lock())
            async with lock:
                facts, inherited = await get_facts(key, excerpt)
            reused += int(inherited)
            anchors = self._anchors(part, text, facts)
            self.verified_groups.add(index)
            finished += 1
            self.progress(finished, len(parts))
            return facts, {
                "receipt": key,
                "start": part.start,
                "end": part.end,
                "context_start": part.context_start,
                "context_end": part.context_end,
                "first_page": part.first_page,
                "last_page": part.last_page,
                "header": part.header,
                "section_sha256": checksum(text[part.start : part.end]),
                "excerpt_offset": (
                    len(part.header) + 1
                    if part.header
                    and part.header not in text[part.context_start : part.context_end]
                    else 0
                )
                + part.start
                - part.context_start,
                "source_references": linked_ids(text[part.start : part.end]),
                "fact_spans": anchors,
            }

        rows = await _section_results(
            len(parts), self.config.GEMINI_EVIDENCE_MAX_CONCURRENCY, group
        )
        facts = list(
            dict.fromkeys(
                f.model_dump_json() for group_facts, _ in rows for f in group_facts
            )
        )
        limits = list(limiting_locations(text))
        selected = _projection(
            self.source, [EvidenceFact.model_validate_json(f) for f in facts], limits
        )
        unclassified = tuple(
            text[p.start : p.end]
            for p, (values, _) in zip(parts, rows, strict=True)
            if not values
        )
        if unclassified:
            selected = replace(
                selected,
                content="\n".join((selected.content, *unclassified)),
                passages=tuple(dict.fromkeys([*selected.passages, *unclassified])),
            )
        if len(text.encode()) <= len(selected.content.encode()):
            selected = replace(selected, content=text, passages=(text,))
        from core.v1.services.context.large_source_evidence import _workflow_excerpt

        key = self.document_key()
        indexed = {
            "artifact_id": str(self.source.artifact_id),
            "source_sha256": self.checksum,
            "lineage": str(self.lineage),
            "text_sha256": checksum(text),
            "characters": len(text),
            "source_contract": guard,
            "projection": {
                "text": selected.content,
                "passages": list(selected.passages),
                "workflow": _workflow_excerpt(text) if selected.content != text else "",
            },
            "pages": max((p.last_page or 0 for p in parts), default=0),
            "page_offsets": pdf_page_offsets(text),
            "limiting_passages": limits,
            "sections": [entry for _, entry in rows],
            "inventory": [item.model_dump() for item in selected.inventory],
        }
        await write_receipt(self.storage, key, indexed, 25_000_000)
        summary = self._summary(indexed, key, reused)
        return selected, summary

    @staticmethod
    def _summary(indexed: dict, key: str, reused: int) -> dict:
        """Record the definitions and consumers needed for reconciliation."""
        definitions = {}
        for row in indexed["inventory"]:
            definitions.setdefault(row["identifier"], []).append(checksum(row["quote"]))
        return {
            "document_index": key,
            "document_sha256": signature(indexed),
            "lineage": indexed["lineage"],
            "pages": indexed["pages"],
            "groups": len(indexed["sections"]),
            "groups_reused": reused,
            "references": sorted(
                {
                    ref
                    for section in indexed["sections"]
                    for ref in section["source_references"]
                }
            ),
            "definitions": definitions,
            "named_rules": len(indexed["inventory"]),
            "section_inputs": [
                [part["section_sha256"], part["source_references"]]
                for part in indexed["sections"]
            ],
        }

    async def cached(
        self, identity: SourceObjectIdentity, preserve_workflow: bool
    ) -> tuple[PreparedSource, dict] | None:
        """Restore a pinned document after rechecking the authorized bytes."""
        if not identity.object_key or self.source.category == "data_sample":
            return None
        key = self.document_key()
        doc = await read_receipt(self.storage, key, 25_000_000)
        guard = source_contract(self.source, self.lineage, self.contract)
        if (
            not doc
            or doc.get("source_contract") != guard
            or doc.get("source_sha256") != self.checksum
        ):
            return None
        for section in doc["sections"]:
            receipt = await read_receipt(
                self.storage,
                section["receipt"],
                max(500_000, self.config.GEMINI_EVIDENCE_CHUNK_BYTES * 10),
            )
            if protected_slice(doc, section, receipt) is None:
                return None
        try:
            await SourceContextBuilder.verified_bytes(identity, self.storage)
        except SourceExtractionError, NotFoundError, KeyError, OSError:
            raise ProviderUnavailableError("source_evidence_incomplete") from None
        data = doc["projection"]
        prepared = PreparedSource(
            artifact_id=self.source.artifact_id,
            display_name=self.source.display_name,
            category=self.source.category,
            media_type=self.source.media_type,
            content=(data["workflow"] if preserve_workflow else "") + data["text"],
            passages=tuple(data["passages"]),
            inventory=tuple(
                SourceInventoryItem.model_validate(item) for item in doc["inventory"]
            ),
        )
        self.progress(len(doc["sections"]), len(doc["sections"]))
        return prepared, self._summary(doc, key, len(doc["sections"]))

    @staticmethod
    def _anchors(part: Section, text: str, facts: list[EvidenceFact]) -> list[dict]:
        """Reject invented citations and retain every original span."""
        results = []
        for i, fact in enumerate(facts):
            matches = list(
                quote_spans(text, fact.quote, part.context_start, part.context_end)
            )
            if not matches and fact.quote in part.header:
                matches = list(
                    quote_spans(
                        text,
                        fact.quote,
                        part.header_at,
                        part.header_at + len(part.header),
                    )
                )
            if not matches:
                raise ProviderUnavailableError("source_evidence_invalid_quote")
            results.append({"fact": i, "locations": matches})
        return results


async def _save_interruption(storage: ArtifactStorage, key: str, state: dict) -> None:
    """Keep diagnostic failures from masking the original interruption."""
    marker = key + ".progress"
    try:
        await write_receipt(storage, marker, state)
        # A different worker may have published and cleared its marker while
        # this write was in flight. Check after the write to close that race.
        published = await read_receipt(storage, key, 12_000_000)
        if published and published.get("status") == "complete":
            await storage.delete(marker)
    except (DomainError, OSError, KeyError) as exc:
        logger.warning("Could not save indexing progress: %s", type(exc).__name__)


async def prepare_corpus(
    context: SourceContext,
    candidates: list[AISource],
    materialize: Callable[[AISource, int], Awaitable[AISource]],
    provider: AIProvider,
    storage: ArtifactStorage,
    config: GeminiConfig,
    *,
    progress: ProgressReporter | None,
    stage: str,
    replacements: dict[UUID, UUID],
    validate_snapshot: Callable[[], Awaitable[None]],
    preserve_workflow: bool = False,
    page: int | None = None,
) -> SourceContext:
    """Index every selected document before applying the model input limit."""
    from core.v1.services.context.large_source_evidence import _workflow_excerpt

    contract = extraction_contract(config)
    manifest = manifest_documents(context, context.object_identities)
    key = snapshot_key(context.system_version_id, context.state_hash, contract)
    state = {
        "version": str(context.system_version_id),
        "state": context.state_hash,
        "contract": contract,
        "documents": manifest,
        "status": "indexing",
        "unavailable": {
            **{
                str(aid): "Missing selected source"
                for aid in context.selected_artifact_ids
                if aid not in {s.artifact_id for s in context.sources}
            },
            **{
                str(x.artifact_id): x.reason or "Unavailable"
                for x in context.sources_skipped
            },
        },
    }
    states = {row["artifact_id"]: row for row in manifest}
    identities = {item.artifact_id: item for item in context.object_identities}
    # Document and section receipts are the resume checkpoints. Persist the
    # outstanding group inventory only on interruption, never on every success.
    packed = []
    size = 0
    # Each document has its own lock and durable receipts; index independently
    # up to a bounded concurrency while preserving deterministic manifest order.
    doc_limit = max(1, min(4, config.GEMINI_EVIDENCE_MAX_CONCURRENCY))
    semaphore = asyncio.Semaphore(doc_limit)
    state_lock = asyncio.Lock()

    async def _index_one(
        i: int, candidate: AISource
    ) -> tuple[AISource, PreparedSource, dict]:
        """Index one document under its own receipt lock."""
        row = states[str(candidate.artifact_id)]
        work = None
        async with semaphore:
            try:
                source = candidate
                predecessor = replacements.get(source.artifact_id, source.artifact_id)
                lineage_key = f"evidence/corpus/{context.system_version_id}/lineages"
                saved_lineage = await read_receipt(
                    storage, f"{lineage_key}/{predecessor}.json", 2048
                )
                lineage = (
                    UUID(saved_lineage["lineage"])
                    if saved_lineage
                    and saved_lineage.get("artifact_id") == str(predecessor)
                    else predecessor
                )

                def update(
                    done: int,
                    total: int,
                    *,
                    entry: dict = row,
                    name: str = candidate.display_name,
                    position: int = i,
                ) -> None:
                    """Identify the current document and verified source groups."""
                    entry.update(groups_completed=done, groups_expected=total)
                    report_progress(
                        progress,
                        stage=stage,
                        step="indexing_source_sections",
                        message=f"Indexed {done} of {total} sections in {name}",
                        documents_completed=position,
                        documents_total=len(manifest),
                        current_document=name,
                        chunks_completed=done,
                        chunks_total=total,
                    )

                work = _DocumentIndex(
                    source,
                    lineage,
                    row["sha256"],
                    context.system_version_id,
                    storage,
                    provider,
                    config,
                    contract,
                    update,
                )
                identity = identities[source.artifact_id]
                async with _document_lock(storage, work.document_key(), identity):
                    # Recheck after waiting. A failed owner may have saved only part
                    # of the document, so normal recovery must still run on a miss.
                    cached = await work.cached(identity, preserve_workflow)
                    if cached:
                        projected, result = cached
                    else:
                        source = await materialize(candidate, i + 1)
                        if (
                            not isinstance(source.content, str)
                            or not source.content.strip()
                        ):
                            raise ProviderUnavailableError("source_evidence_incomplete")
                        work.source = source
                        projected, result = await work.index()
                        if preserve_workflow and projected.content != source.content:
                            projected = replace(
                                projected,
                                content=_workflow_excerpt(source.content)
                                + projected.content,
                            )
                if lineage != source.artifact_id:
                    await write_receipt(
                        storage,
                        f"{lineage_key}/{source.artifact_id}.json",
                        {
                            "artifact_id": str(source.artifact_id),
                            "lineage": str(lineage),
                        },
                    )
            except (Exception, asyncio.CancelledError) as error:
                async with state_lock:
                    if work and work.expected_groups:
                        row["pending_groups"] = sorted(
                            set(range(work.expected_groups)) - work.verified_groups
                        )
                        row["groups_completed"] = len(work.verified_groups)
                    row["status"] = "pending"
                    row["error"] = getattr(error, "error_code", type(error).__name__)
                    await _save_interruption(storage, key, state)
                raise
            return source, projected, result

    tasks = [
        asyncio.create_task(_index_one(i, candidate))
        for i, candidate in enumerate(candidates)
    ]
    pending = set(tasks)
    try:
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_EXCEPTION
            )
            for finished in done:
                if (exc := finished.exception()) is not None:
                    raise exc
    except BaseException:
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        raise
    indexed_results = [task.result() for task in tasks]
    for i, (candidate, (source, projected, result)) in enumerate(
        zip(candidates, indexed_results, strict=True)
    ):
        row = states[str(candidate.artifact_id)]
        row.update(result, status="indexed")
        # A lossless small file remains the best context. For other files include
        # every anchored claim, even if the complete downstream view must split.
        size += len(projected.content.encode())
        if size <= config.GEMINI_MAX_PREPARED_SOURCE_BYTES:
            packed.append(projected)
        else:
            packed.clear()
        candidates[i] = replace(candidate, content="")
        report_progress(
            progress,
            stage=stage,
            step="indexing_source_documents",
            message=(
                f"Indexed {result['pages']} pages and {result['groups']} groups "
                f"in {source.display_name}"
            ),
            documents_completed=i + 1,
            documents_total=len(manifest),
        )
    await validate_snapshot()
    state["status"] = "incomplete" if state["unavailable"] else "complete"
    state["projection_bytes"] = size
    definitions = {}
    for row in manifest:
        for identifier, quotes in row["definitions"].items():
            definitions.setdefault(identifier, []).append([row["lineage"], quotes])
    for row in manifest:
        # Include every known definition, including conflicting and repeated ones.
        # A shared permission edit changes each consumer's review input fingerprint.
        row["dependency_sha256"] = signature(
            [(ref, definitions.get(ref, [])) for ref in row["references"]]
        )
        row["unresolved_references"] = [
            ref for ref in row["references"] if ref not in definitions
        ]
        row["section_review_inputs"] = [
            signature([content, [(ref, definitions.get(ref, [])) for ref in refs]])
            for content, refs in row.pop("section_inputs")
        ]
    await write_receipt(storage, key, state)
    with suppress(NotFoundError, KeyError, OSError):
        await storage.delete(key + ".progress")
    if state["unavailable"]:
        raise ProviderUnavailableError(
            "source_evidence_incomplete",
            message=(
                f"{len(state['unavailable'])} selected source(s) are unavailable. "
                "The other indexed documents are saved for recovery."
            ),
        )
    if page is not None and len(context.sources) == 1:
        page_view = await _page_view(storage, context, config, page)
        if page_view is not None:
            return page_view
    if size > config.GEMINI_MAX_PREPARED_SOURCE_BYTES:
        raise ProviderUnavailableError(
            "source_evidence_too_dense",
            message=(
                "All documents are indexed. The complete evidence exceeds the "
                "review input limit. Resume with a larger review budget or a "
                "narrower authorized selection."
            ),
        )
    return replace(context, sources=tuple(packed))


async def source_sections(
    storage: ArtifactStorage,
    context: SourceContext,
    config: GeminiConfig,
    artifact_id: UUID,
) -> dict | None:
    """Read a section map from a currently selected, authorized source."""
    contract = extraction_contract(config)
    key = snapshot_key(context.system_version_id, context.state_hash, contract)
    saved = await read_receipt(storage, key, 12_000_000)
    if (
        not saved
        or saved.get("status") != "complete"
        or saved.get("state") != context.state_hash
    ):
        return None
    current = next(
        (i for i in context.object_identities if i.artifact_id == artifact_id), None
    )
    if not current or not any(s.artifact_id == artifact_id for s in context.sources):
        return None
    if current.object_key:
        try:
            await SourceContextBuilder.verified_bytes(current, storage)
        except SourceExtractionError, NotFoundError, KeyError, OSError:
            return None
    row = next(
        (r for r in saved["documents"] if r["artifact_id"] == str(artifact_id)), None
    )
    if (
        not row
        or row["sha256"] != current.checksum_sha256
        or row["object_id"] != str(current.object_id)
    ):
        return None
    body = await read_receipt(storage, row["document_index"], 25_000_000)
    if body and signature(body) == row["document_sha256"]:
        return dict(
            body,
            section_review_inputs=row["section_review_inputs"],
            unresolved_references=row["unresolved_references"],
        )
    return None


async def _page_view(
    storage: ArtifactStorage, context: SourceContext, config: GeminiConfig, page: int
) -> SourceContext | None:
    """Return the complete requested PDF page from independently verified sections."""
    source = context.sources[0]
    if (
        source.media_type != "application/pdf"
        and not source.display_name.lower().endswith(".pdf")
    ):
        return None
    doc = await source_sections(storage, context, config, source.artifact_id)
    offsets = doc.get("page_offsets", []) if doc else []
    if not 0 < page <= len(offsets):
        return None
    start = offsets[page - 1]
    end = offsets[page] if page < len(offsets) else doc["characters"]
    pieces = []
    for section in doc["sections"]:
        lo = max(start, section["start"])
        hi = min(end, section["end"])
        if lo >= hi:
            continue
        receipt = await read_receipt(
            storage,
            section["receipt"],
            max(500_000, config.GEMINI_EVIDENCE_CHUNK_BYTES * 10),
        )
        raw = protected_slice(doc, section, receipt)
        if raw is None:
            return None
        pieces.append(raw[lo - section["start"] : hi - section["start"]])
    passage = "".join(pieces)
    if len(passage) != end - start:
        return None
    if page == len(offsets):
        passage = passage.removesuffix("\nEND SOURCE DATA")
    projected = label_untrusted_text(passage)
    if len(projected.encode()) > config.GEMINI_MAX_PREPARED_SOURCE_BYTES:
        raise ProviderUnavailableError(
            "source_evidence_too_dense",
            message=f"Page {page} exceeds the review input limit.",
        )
    view = PreparedSource(
        artifact_id=source.artifact_id,
        display_name=source.display_name,
        category=source.category,
        media_type=source.media_type,
        content=projected,
        passages=(passage,),
    )
    return replace(context, sources=(view,))


async def read_section(
    storage: ArtifactStorage,
    context: SourceContext,
    config: GeminiConfig,
    artifact_id: UUID,
    index: int,
) -> str | None:
    """Retrieve original text from a verified, authorized section map."""
    doc = await source_sections(storage, context, config, artifact_id)
    if not doc or not 0 <= index < len(doc["sections"]):
        return None
    section = doc["sections"][index]
    receipt = await read_receipt(
        storage,
        section["receipt"],
        max(500_000, config.GEMINI_EVIDENCE_CHUNK_BYTES * 10),
    )
    return protected_slice(doc, section, receipt)


def protected_slice(doc: dict, section: dict, receipt: dict | None) -> str | None:
    """Confirm the exact original offsets of one checksummed section receipt."""
    if not receipt or receipt.get("contract") != doc["source_contract"]:
        return None
    start = section["excerpt_offset"]
    text = receipt["text"][start : start + section["end"] - section["start"]]
    return text if checksum(text) == section["section_sha256"] else None
