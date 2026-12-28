"""Prepare bounded, quote-backed source evidence for Context agents.

Large sources are read in small model requests. The resulting evidence is cached by
source checksum and extraction contract so later Context steps can reuse it. Raw source
artifacts remain authoritative; the cache is only a prompt preparation aid.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, replace
from itertools import chain
from typing import Literal
from uuid import UUID

from pydantic import Field, ValidationError
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import gather_ordered
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import source_need_inventory
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.context.package_revision import acceptance_cases
from core.v1.services.context.pdf_evidence import extract_pdf_text
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    label_untrusted_text,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.database.v1 import Artifact
from utils.v1.enum import ArtifactExtractionStatus
from utils.v1.errors import NotFoundError, ProviderUnavailableError

_EVIDENCE_VERSION = "source-evidence-v4"
_MAP_INVALID_RESPONSE_RETRIES = 2
_MAP_EMPTY_FACT_RETRIES = 1
_MAP_PROMPT = render_prompt("context/large_source_evidence_messages", "map_prompt")
_REDUCE_PROMPT = render_prompt(
    "context/large_source_evidence_messages", "reduce_prompt"
)
EvidencePurpose = Literal[
    "clarification",
    "context_package",
    "context_chat",
    "data_design",
]

_PURPOSE_FOCUS: dict[EvidencePurpose, str] = {
    "clarification": (
        render_prompt("context/large_source_evidence_messages", "focus_clarification")
    ),
    "context_package": (
        render_prompt("context/large_source_evidence_messages", "focus_context_package")
    ),
    "context_chat": (
        render_prompt("context/large_source_evidence_messages", "focus_context_chat")
    ),
    "data_design": (
        render_prompt("context/large_source_evidence_messages", "focus_data_design")
    ),
}


_WORKFLOW_TABLE = re.compile(
    r"^(?:agent|(?:approval |decision )?gate|scenario|journey|route|step)"
    r"(?: name| id)? *[\t|]",
    re.I,
)
_WORKFLOW_DEFINITION = re.compile(
    r"^(?:(?:agent|gate|scenario|journey|route|step) +)?[AGS]\d+\b"
    r"(?: *[·:–—-]| +[^\t|]+[\t|])|^(?:agent|gate|scenario|journey) *[:·]",
    re.I,
)


def _source_obligations(source: AISource) -> str:
    """Keep identified source rows visible to the independent completeness check."""
    needs = source_need_inventory((source,), include_context_tables=True)
    cases = acceptance_cases((source,))
    if not needs and not cases:
        return ""
    # Keep the original headers, separators and competing versions of a row.
    rows = []
    table = []
    wanted = set(needs) | set(cases)
    identified = set(needs.values()) | set(cases.values())
    for line in chain(str(source.content).splitlines(), ("",)):
        if "\t" in line or "|" in line or (table and line.strip() in cases):
            table.append(line)
            continue
        if any(
            row.strip() in identified
            or re.split(r"[\t|]", row.strip(" |"), maxsplit=1)[0].strip(" *`") in wanted
            for row in table
        ):
            rows.extend((*table, ""))
        table = []
    return label_untrusted_text("\n".join(rows)) + "\n" if rows else ""


def _workflow_excerpt(text: str) -> str:
    """Keep original workflow rows alongside a potentially lossy cached summary."""
    rows = {}
    in_table = False
    for line in text.splitlines():
        row = line.strip(" \t|#*")
        if "\t" not in row and "|" not in row:
            in_table = False
        elif _WORKFLOW_TABLE.match(row):
            in_table = True
        if in_table or _WORKFLOW_DEFINITION.match(row):
            rows[line] = None
    return label_untrusted_text("\n".join(rows)) + "\n" if rows else ""


@dataclass(frozen=True, slots=True)
class _EvidenceProgress:
    """Report document and chunk counts for one source being prepared."""

    reporter: ProgressReporter | None
    stage: str
    document_name: str
    document_index: int
    documents_total: int

    def emit(
        self,
        *,
        step: str,
        message: str,
        document_complete: bool = False,
        chunks_completed: int | None = None,
        chunks_total: int | None = None,
    ) -> None:
        """Emit one nontechnical source preparation milestone."""
        report_progress(
            self.reporter,
            stage=self.stage,
            step=step,
            message=message,
            current_document=self.document_name,
            documents_completed=(
                self.document_index if document_complete else self.document_index - 1
            ),
            documents_total=self.documents_total,
            chunks_completed=chunks_completed,
            chunks_total=chunks_total,
        )


class EvidenceFact(StructuredOutput):
    """One claim anchored to an exact quote in an approved source."""

    topic: str = Field(min_length=1, max_length=80)
    claim: str = Field(min_length=1, max_length=500)
    quote: str = Field(min_length=1, max_length=500)


class EvidenceFacts(StructuredOutput):
    """A bounded model extraction with an explicit coverage signal."""

    facts: list[EvidenceFact] = Field(default_factory=list, max_length=40)
    complete: bool


async def _section_results[T](
    count: int, width: int, process: Callable[[int], Awaitable[T]]
) -> list[T]:
    """Refill free slots, drain running calls on failure and keep source order."""
    pending = iter(range(count))
    results: dict[int, T] = {}
    failure: Exception | None = None

    async def worker() -> None:
        """Process queued evidence work until completion or failure."""
        nonlocal failure
        while failure is None and (index := next(pending, None)) is not None:
            try:
                results[index] = await process(index)
            except Exception as error:
                failure = failure or error

    async with asyncio.TaskGroup() as group:
        tasks = [group.create_task(worker()) for _ in range(min(count, width))]
    for task in tasks:
        task.result()
    if failure is not None:
        raise failure
    return [results[i] for i in range(count)]


@dataclass(frozen=True, slots=True, repr=False)
class PreparedDocuments:
    """Complete text only, held between two nodes of one authorized request."""

    selection: SourceContext
    prepared: SourceContext
    byte_limit: int


class LargeSourceEvidence:
    """Prepare large sources without sending the full corpus in one request."""

    @staticmethod
    async def as_text(
        source: AISource,
        checksum: str,
        provider: AIProvider,
        storage: ArtifactStorage,
        config: GeminiConfig = gemini_config,
    ) -> AISource:
        """Extract PDF text or OCR it without reducing its evidence."""
        if isinstance(source.content, str):
            return source
        progress = _EvidenceProgress(None, "data_sources", source.display_name, 1, 1)
        extracted = await extract_pdf_text(
            source, checksum, provider, storage, config, progress
        )
        return replace(source, content=label_untrusted_text(extracted))

    @staticmethod
    async def prepare(
        context: SourceContext,
        provider: AIProvider,
        storage: ArtifactStorage,
        config: GeminiConfig = gemini_config,
        *,
        purpose: EvidencePurpose = "context_package",
        focus: str | None = None,
        preserve_workflow: bool = False,
        progress: ProgressReporter | None = None,
        progress_stage: str = "context",
        session: AsyncSession | None = None,
        on_complete_text: Callable[[PreparedDocuments], None] | None = None,
        documents: PreparedDocuments | None = None,
    ) -> SourceContext:
        """Return small sources or a task-specific, evidence-backed context."""
        documents_total = len(context.sources)
        if not context.sources:
            return context

        # The caller has reloaded access, selection, scan state and object identities.
        # Only complete text is shared. A summary depends on the stage's purpose.
        if (
            purpose == "context_package"
            and documents is not None
            and documents.selection == context
            and documents.byte_limit == config.GEMINI_MAX_PREPARED_SOURCE_BYTES
        ):
            report_progress(
                progress,
                stage=progress_stage,
                step="reusing_documents",
                message="Reusing verified documents from clarification",
            )
            return documents.prepared

        identities = {item.artifact_id: item for item in context.object_identities}
        materialized_ids: list[UUID] = []
        source_candidates = list(context.sources)

        def tracking(source: AISource, index: int) -> _EvidenceProgress:
            """Keep document numbers stable across extraction and summarization."""
            return _EvidenceProgress(
                progress, progress_stage, source.display_name, index, documents_total
            )

        async def materialize(source: AISource, index: int) -> AISource:
            """Read the file and measure PDF text before deciding to summarize."""
            identity = identities.get(source.artifact_id)
            if source.content == "" and identity is not None:
                try:
                    source = await SourceContextBuilder.materialize_deferred_source(
                        source, identity, storage, config
                    )
                except SourceExtractionError, NotFoundError, KeyError, OSError:
                    raise ProviderUnavailableError(
                        "source_evidence_incomplete"
                    ) from None
                materialized_ids.append(source.artifact_id)
            if isinstance(source.content, bytes):
                if identity is None:
                    raise ProviderUnavailableError("source_evidence_incomplete")
                extracted = await extract_pdf_text(
                    source,
                    identity.checksum_sha256,
                    provider,
                    storage,
                    config,
                    tracking(source, index),
                )
                source = replace(source, content=label_untrusted_text(extracted))
            return source

        deferred = any(
            source.content == ""
            and identities.get(source.artifact_id) is not None
            and identities[source.artifact_id].object_key is not None
            for source in context.sources
        )
        if deferred:
            # Office archives include styles and media that never enter the prompt.
            # Measure extracted bytes, retaining at most one over-budget source.
            actual_size = 0
            for index, source in enumerate(source_candidates):
                source = await materialize(source, index + 1)
                source_candidates[index] = source
                actual_size += LargeSourceEvidence._bytes(source.content)
                if actual_size > config.GEMINI_MAX_PREPARED_SOURCE_BYTES:
                    break
            else:
                prepared_context = replace(context, sources=tuple(source_candidates))
                LargeSourceEvidence._report_ready_sources(
                    prepared_context, progress, progress_stage
                )
                if session is not None:
                    await LargeSourceEvidence._mark_extracted(session, materialized_ids)
                if purpose == "clarification" and on_complete_text is not None:
                    on_complete_text(
                        PreparedDocuments(
                            context,
                            prepared_context,
                            config.GEMINI_MAX_PREPARED_SOURCE_BYTES,
                        )
                    )
                return prepared_context
        elif (
            sum(
                LargeSourceEvidence._bytes(source.content)
                for source in source_candidates
            )
            <= config.GEMINI_MAX_PREPARED_SOURCE_BYTES
        ):
            LargeSourceEvidence._report_ready_sources(context, progress, progress_stage)
            return context

        per_source = min(
            config.GEMINI_EVIDENCE_SOURCE_BYTES,
            max(
                250,
                int(config.GEMINI_MAX_PREPARED_SOURCE_BYTES * 0.9) // documents_total,
            ),
        )
        prepared: list[AISource] = []
        prepared_bytes = 0
        for index, source in enumerate(source_candidates, start=1):
            source_progress = tracking(source, index)
            if source.content == "" or isinstance(source.content, bytes):
                source = await materialize(source, index)
            assert isinstance(source.content, str)
            source_bytes = LargeSourceEvidence._bytes(source.content)
            if (
                source_bytes <= per_source
                and prepared_bytes + source_bytes
                <= config.GEMINI_MAX_PREPARED_SOURCE_BYTES
            ):
                prepared.append(source)
                prepared_bytes += source_bytes
                source_candidates[index - 1] = replace(source, content="")
                source_progress.emit(
                    step="reviewing_documents",
                    message=f"Reviewed document {index} of {documents_total}",
                    document_complete=True,
                )
                continue
            checksum = identities[source.artifact_id].checksum_sha256
            excerpt = _workflow_excerpt(source.content) if preserve_workflow else ""
            if purpose in {"clarification", "context_package"}:
                excerpt += _source_obligations(source)
            available = (
                config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                - prepared_bytes
                - per_source * (documents_total - index)
                - LargeSourceEvidence._bytes(excerpt)
            )
            if excerpt and available <= 0:
                raise ProviderUnavailableError("source_evidence_too_dense")
            digest = await LargeSourceEvidence._cached_digest(
                source,
                checksum,
                min(per_source, available) if excerpt else per_source,
                purpose,
                focus,
                provider,
                storage,
                config,
                source_progress,
                fallback_target=available,
            )
            digest = excerpt + digest
            prepared.append(replace(source, content=digest))
            prepared_bytes += LargeSourceEvidence._bytes(digest)
            source_candidates[index - 1] = replace(source, content="")
            source_progress.emit(
                step="reviewing_documents",
                message=f"Reviewed document {index} of {documents_total}",
                document_complete=True,
            )
        prepared_context = replace(context, sources=tuple(prepared))
        if prepared_bytes > config.GEMINI_MAX_PREPARED_SOURCE_BYTES:
            raise ProviderUnavailableError("source_evidence_too_dense")
        if session is not None and materialized_ids:
            await LargeSourceEvidence._mark_extracted(session, materialized_ids)
        return prepared_context

    @staticmethod
    async def _mark_extracted(
        session: AsyncSession,
        artifact_ids: list[UUID],
    ) -> None:
        """Persist successful deferred extraction after every source is prepared."""
        await session.execute(
            update(Artifact)
            .where(
                Artifact.id.in_(artifact_ids),
                Artifact.extraction_status != ArtifactExtractionStatus.COMPLETE,
            )
            .values(extraction_status=ArtifactExtractionStatus.COMPLETE)
        )
        await session.commit()

    @staticmethod
    def _report_ready_sources(
        context: SourceContext,
        progress: ProgressReporter | None,
        stage: str,
    ) -> None:
        """Report documents that fit without evidence chunking."""
        total = len(context.sources)
        for index, source in enumerate(context.sources, start=1):
            _EvidenceProgress(progress, stage, source.display_name, index, total).emit(
                step="reviewing_documents",
                message=f"Reviewed document {index} of {total}",
                document_complete=True,
            )

    @staticmethod
    async def _cached_digest(
        source: AISource,
        checksum: str,
        target: int,
        purpose: EvidencePurpose,
        focus: str | None,
        provider: AIProvider,
        storage: ArtifactStorage,
        config: GeminiConfig,
        progress: _EvidenceProgress | None = None,
        *,
        fallback_target: int = 0,
    ) -> str:
        """Reuse a source digest or create it from a resumable fact ledger."""
        cache_settings = (
            f"{config.GEMINI_MODEL}:{config.GEMINI_THINKING_LEVEL}:"
            f"{config.GEMINI_EVIDENCE_CHUNK_BYTES}:{_MAP_PROMPT}:{_REDUCE_PROMPT}"
        )
        cache_suffix = hashlib.sha256(cache_settings.encode()).hexdigest()[:12]
        stem = (
            f"evidence/{source.artifact_id}/"
            f"{checksum}-{_EVIDENCE_VERSION}-{cache_suffix}"
        )
        query = LargeSourceEvidence._safe_focus(focus)
        digest_settings = f"{purpose}:{query}"
        if query:
            digest_settings = "user-focus-v2:" + digest_settings
        digest_suffix = hashlib.sha256(digest_settings.encode()).hexdigest()[:12]
        key = f"{stem}-{target}-{digest_suffix}.json"
        cached = await read_json(storage, key, target * 4)
        if (
            cached is not None
            and cached.get("checksum") == checksum
            and cached.get("version") == _EVIDENCE_VERSION
            and isinstance(cached.get("digest"), str)
            and LargeSourceEvidence._bytes(cached["digest"]) <= target
            and cached.get("digest_sha256")
            == hashlib.sha256(cached["digest"].encode()).hexdigest()
        ):
            assert isinstance(source.content, str)
            chunk_total = sum(
                1
                for _ in LargeSourceEvidence._chunks(
                    source.content, config.GEMINI_EVIDENCE_CHUNK_BYTES
                )
            )
            LargeSourceEvidence._report_chunks(
                progress, source, chunk_total, chunk_total
            )
            return cached["digest"]

        ledger_key = f"{stem}.ledger.json"
        manifest_key = f"{stem}.manifest.json"
        ledger = await read_json(storage, ledger_key, 25_000_000)
        assert isinstance(source.content, str)
        facts: list[EvidenceFact] = []
        ledger_loaded = False
        if ledger and ledger.get("checksum") == checksum:
            try:
                facts = [
                    EvidenceFact.model_validate(value) for value in ledger["facts"]
                ]
                ledger_loaded = not any(
                    fact.quote not in source.content for fact in facts
                )
            except KeyError, TypeError, ValidationError:
                pass
        if not ledger_loaded:
            chunks = list(
                LargeSourceEvidence._chunks(
                    source.content, config.GEMINI_EVIDENCE_CHUNK_BYTES
                )
            )
            chunk_hashes = [
                hashlib.sha256(chunk.encode()).hexdigest() for chunk in chunks
            ]
            manifest = await read_json(storage, manifest_key, 2_000_000)
            completed = LargeSourceEvidence._manifest_completed(
                manifest, checksum, chunk_hashes
            )
            LargeSourceEvidence._report_chunks(
                progress,
                source,
                len(completed),
                len(chunks),
            )
            await LargeSourceEvidence._save_manifest(
                storage,
                manifest_key,
                checksum,
                chunk_hashes,
                completed,
                "extracting",
            )
            width = config.GEMINI_EVIDENCE_MAX_CONCURRENCY
            slots = asyncio.Semaphore(width)
            processed = 0

            async def extract(index: int) -> list[EvidenceFact]:
                """Extract evidence for a chunk and advance shared progress."""
                nonlocal processed
                completed.discard(index + 1)
                result = await LargeSourceEvidence._load_or_extract_chunk(
                    source,
                    chunks[index],
                    chunk_hashes[index],
                    f"{stem}.part-{index + 1:05}.json",
                    provider,
                    storage,
                    config,
                    slots,
                )
                completed.add(index + 1)
                processed += 1
                if processed % width == 0 or processed == len(chunks):
                    LargeSourceEvidence._report_chunks(
                        progress, source, len(completed), len(chunks)
                    )
                return result

            try:
                facts_by_chunk = await _section_results(len(chunks), width, extract)
            except Exception:
                await LargeSourceEvidence._save_manifest(
                    storage,
                    manifest_key,
                    checksum,
                    chunk_hashes,
                    completed,
                    "extracting",
                )
                raise
            facts = [fact for chunk in facts_by_chunk for fact in chunk]
            await save_json(
                storage,
                ledger_key,
                {
                    "checksum": checksum,
                    "version": _EVIDENCE_VERSION,
                    "chunks_reviewed": len(chunks),
                    "facts": [fact.model_dump() for fact in facts],
                },
            )
            await LargeSourceEvidence._save_manifest(
                storage,
                manifest_key,
                checksum,
                chunk_hashes,
                completed,
                "reducing",
            )
        else:
            chunks = list(
                LargeSourceEvidence._chunks(
                    source.content, config.GEMINI_EVIDENCE_CHUNK_BYTES
                )
            )
            chunk_hashes = [
                hashlib.sha256(chunk.encode()).hexdigest() for chunk in chunks
            ]
            completed = set(range(1, len(chunks) + 1))
            LargeSourceEvidence._report_chunks(
                progress,
                source,
                len(completed),
                len(chunks),
            )
            await LargeSourceEvidence._save_manifest(
                storage,
                manifest_key,
                checksum,
                chunk_hashes,
                completed,
                "reducing",
            )
        # No second model pass is needed if the full verified ledger fits
        # without using the allowance reserved for the remaining sources.
        digest = LargeSourceEvidence._render(facts)
        if not digest or LargeSourceEvidence._bytes(digest) > max(
            target, fallback_target
        ):
            digest = await LargeSourceEvidence._reduce(
                source, facts, target, purpose, focus, provider, config
            )
        if LargeSourceEvidence._bytes(digest) <= target:
            await save_json(
                storage,
                key,
                {
                    "checksum": checksum,
                    "version": _EVIDENCE_VERSION,
                    "digest": digest,
                    "digest_sha256": hashlib.sha256(digest.encode()).hexdigest(),
                },
            )
        await LargeSourceEvidence._save_manifest(
            storage,
            manifest_key,
            checksum,
            chunk_hashes,
            completed,
            "complete",
        )
        return digest

    @staticmethod
    def _listed_source_rows(text: str) -> list[EvidenceFact]:
        """Keep exact spreadsheet rows with long enumerations through summarization."""
        sheet = ""
        rows: list[EvidenceFact] = []
        for line in text.splitlines():
            if line.startswith("Worksheet: "):
                sheet = line.removeprefix("Worksheet: ")
            elif (
                re.match(r"^Row \d+\t", line)
                and len(line.split("\t")) >= 5
                and line.count(",") >= 6
                and re.search(
                    r"\b(field|attribute|column|dictionary)\b",
                    line[:160],
                    re.IGNORECASE,
                )
            ):
                row_label = line.split("\t", 1)[0]
                for excerpt in LargeSourceEvidence._chunks(line, 450):
                    rows.append(
                        EvidenceFact(
                            topic="Listed source values",
                            claim=f"Exact list in worksheet {sheet}, {row_label}.",
                            quote=excerpt,
                        )
                    )
        return rows

    @staticmethod
    def _report_chunks(
        progress: _EvidenceProgress | None,
        source: AISource,
        completed: int,
        total: int,
    ) -> None:
        """Report verified section counts for one document."""
        if progress is None:
            return
        progress.emit(
            step="reviewing_document_sections",
            message=(
                f"Reviewed {completed} of {total} sections in {source.display_name}"
            ),
            chunks_completed=completed,
            chunks_total=total,
        )

    @staticmethod
    async def _load_or_extract_chunk(
        source: AISource,
        chunk: str,
        chunk_hash: str,
        chunk_key: str,
        provider: AIProvider,
        storage: ArtifactStorage,
        config: GeminiConfig,
        slots: asyncio.Semaphore,
    ) -> list[EvidenceFact]:
        """Reuse one verified chunk result or extract and persist it."""
        cached = await read_json(storage, chunk_key, 500_000)
        if cached and cached.get("chunk_sha256") == chunk_hash:
            try:
                facts = [
                    EvidenceFact.model_validate(value) for value in cached["facts"]
                ]
                if not any(fact.quote not in chunk for fact in facts):
                    return facts
            except KeyError, TypeError, ValidationError:
                pass

        facts = await LargeSourceEvidence._map(source, chunk, provider, config, slots)
        await save_json(
            storage,
            chunk_key,
            {
                "chunk_sha256": chunk_hash,
                "facts": [fact.model_dump() for fact in facts],
            },
        )
        return facts

    @staticmethod
    def _manifest_completed(
        manifest: dict | None,
        checksum: str,
        chunk_hashes: list[str],
    ) -> set[int]:
        """Recover progress only when the manifest describes this exact corpus."""
        if not manifest or manifest.get("checksum") != checksum:
            return set()
        if manifest.get("version") != _EVIDENCE_VERSION:
            return set()
        if manifest.get("chunk_sha256") != chunk_hashes:
            return set()
        values = manifest.get("completed_chunks")
        if not isinstance(values, list):
            return set()
        return {
            value
            for value in values
            if isinstance(value, int) and 1 <= value <= len(chunk_hashes)
        }

    @staticmethod
    async def _save_manifest(
        storage: ArtifactStorage,
        key: str,
        checksum: str,
        chunk_hashes: list[str],
        completed: set[int],
        status: str,
    ) -> None:
        """Persist resumable source progress after each bounded work wave."""
        await save_json(
            storage,
            key,
            {
                "checksum": checksum,
                "version": _EVIDENCE_VERSION,
                "status": status,
                "chunks_total": len(chunk_hashes),
                "completed_chunks": sorted(completed),
                "chunk_sha256": chunk_hashes,
            },
        )

    @staticmethod
    def _chunks(text: str, size: int) -> Iterator[str]:
        """Split at paragraph boundaries under a conservative UTF-8 byte budget."""
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            if LargeSourceEvidence._bytes(text[start:end]) > size:
                low, high = start + 1, end
                while low < high:
                    middle = (low + high + 1) // 2
                    if LargeSourceEvidence._bytes(text[start:middle]) <= size:
                        low = middle
                    else:
                        high = middle - 1
                end = low
            if end < len(text):
                boundary = text.rfind("\n", start + size // 2, end)
                if boundary > start:
                    end = boundary + 1
            yield text[start:end]
            if end == len(text):
                break
            start = max(start + 1, end - min(250, size // 10))

    @staticmethod
    async def _map(
        source: AISource,
        chunk: str,
        provider: AIProvider,
        config: GeminiConfig,
        slots: asyncio.Semaphore,
        invalid_response_attempt: int = 0,
        empty_fact_attempt: int = 0,
    ) -> list[EvidenceFact]:
        """Extract facts from one chunk and reject unsupported quotes."""
        try:
            # Only the model call holds a slot. A split must release its parent
            # before either child can enter the same bounded pool.
            async with slots:
                output = await LargeSourceEvidence._ask(
                    source, chunk, _MAP_PROMPT, provider, config
                )
        except ProviderUnavailableError as exc:
            if exc.error_code != "provider_invalid_response":
                raise
            if invalid_response_attempt < _MAP_INVALID_RESPONSE_RETRIES:
                return await LargeSourceEvidence._map(
                    source,
                    chunk,
                    provider,
                    config,
                    slots,
                    invalid_response_attempt + 1,
                    empty_fact_attempt,
                )
            if LargeSourceEvidence._bytes(chunk) <= 750:
                raise
            return await LargeSourceEvidence._map_split(
                source, chunk, provider, config, slots
            )
        if (
            output.complete
            and not output.facts
            and empty_fact_attempt < _MAP_EMPTY_FACT_RETRIES
        ):
            return await LargeSourceEvidence._map(
                source,
                chunk,
                provider,
                config,
                slots,
                invalid_response_attempt,
                empty_fact_attempt + 1,
            )
        anchored: list[EvidenceFact] = []
        invalid_quote = False
        for fact in output.facts:
            quote = LargeSourceEvidence._anchor_quote(chunk, fact.quote)
            if quote is None:
                invalid_quote = True
                break
            anchored.append(fact.model_copy(update={"quote": quote}))
        if not output.complete or invalid_quote:
            error_code = (
                "source_evidence_invalid_quote"
                if invalid_quote
                else "source_evidence_incomplete"
            )
            if LargeSourceEvidence._bytes(chunk) <= 750:
                raise ProviderUnavailableError(error_code)
            return await LargeSourceEvidence._map_split(
                source, chunk, provider, config, slots
            )
        return anchored

    @staticmethod
    async def _map_split(
        source: AISource,
        chunk: str,
        provider: AIProvider,
        config: GeminiConfig,
        slots: asyncio.Semaphore,
    ) -> list[EvidenceFact]:
        """Retry evidence extraction against two smaller source excerpts."""
        middle = LargeSourceEvidence._split_middle(chunk)
        left, right = await gather_ordered(
            LargeSourceEvidence._map(source, part, provider, config, slots)
            for part in (chunk[:middle], chunk[middle:])
        )
        return [*left, *right]

    @staticmethod
    def _split_middle(text: str) -> int:
        """Split retry text near its middle without cutting a line when possible."""
        middle = len(text) // 2
        left = text.rfind("\n", max(1, middle - 500), middle)
        right = text.find("\n", middle, min(len(text), middle + 500))
        candidates = [value + 1 for value in (left, right) if 0 < value < len(text) - 1]
        return min(candidates, key=lambda value: abs(value - middle), default=middle)

    @staticmethod
    def _anchor_quote(source: str, quote: str) -> str | None:
        """Resolve harmless formatting normalization to one exact source substring."""
        if quote in source:
            return quote
        source_tokens = LargeSourceEvidence._quote_tokens(source)
        quote_tokens = [
            value for value, _, _ in LargeSourceEvidence._quote_tokens(quote)
        ]
        if len(quote_tokens) < 4 or len(quote_tokens) > len(source_tokens):
            return None
        values = [value for value, _, _ in source_tokens]
        matches = [
            index
            for index in range(len(values) - len(quote_tokens) + 1)
            if values[index : index + len(quote_tokens)] == quote_tokens
        ]
        if len(matches) != 1:
            return None
        start = source_tokens[matches[0]][1]
        end = source_tokens[matches[0] + len(quote_tokens) - 1][2]
        return source[start:end]

    @staticmethod
    def _quote_tokens(text: str) -> list[tuple[str, int, int]]:
        """Tokenize quote text while ignoring Markdown-only decoration."""
        ignored = {"*", "`"}
        tokens = [
            (match.group(0).casefold(), match.start(), match.end())
            for match in re.finditer(r"\w+|[^\w\s]", text, flags=re.UNICODE)
            if match.group(0) not in ignored
        ]
        return tokens

    @staticmethod
    async def _reduce(
        source: AISource,
        facts: list[EvidenceFact],
        target: int,
        purpose: EvidencePurpose,
        focus: str | None,
        provider: AIProvider,
        config: GeminiConfig,
    ) -> str:
        """Compress a source ledger while preserving verified source quotes."""
        if not facts:
            return "No material facts were extracted from this source."
        known_quotes = {fact.quote for fact in facts}
        current = facts
        while True:
            rendered = LargeSourceEvidence._render(current)
            if LargeSourceEvidence._bytes(rendered) <= target:
                return rendered
            next_facts: list[EvidenceFact] = []
            batches = LargeSourceEvidence._fact_batches(
                current, config.GEMINI_EVIDENCE_CHUNK_BYTES
            )
            width = config.GEMINI_EVIDENCE_MAX_CONCURRENCY
            instruction = render_prompt(
                "context/large_source_evidence_messages",
                "current_task_focus",
                reduce_prompt=f"{_REDUCE_PROMPT}",
                purpose_focus_purpose=f"{_PURPOSE_FOCUS[purpose]}",
                target=f"{target}",
            )

            async def reduce_batch(
                index: int,
                parts: list[list[EvidenceFact]] = batches,
                prompt: str = instruction,
            ) -> list[EvidenceFact]:
                """Reduce one batch of facts against the current size target."""
                output = await LargeSourceEvidence._ask(
                    source,
                    LargeSourceEvidence._render(parts[index]),
                    prompt,
                    provider,
                    config,
                    focus=focus,
                )
                if not output.complete or not output.facts:
                    raise ProviderUnavailableError("source_evidence_incomplete")
                anchored: list[EvidenceFact] = []
                for fact in output.facts:
                    quote = LargeSourceEvidence._anchor_known_quote(
                        fact.quote, known_quotes
                    )
                    if quote is None:
                        raise ProviderUnavailableError("source_evidence_invalid_quote")
                    anchored.append(fact.model_copy(update={"quote": quote}))
                return anchored

            for rows in await _section_results(len(batches), width, reduce_batch):
                next_facts.extend(rows)
            if LargeSourceEvidence._bytes(
                LargeSourceEvidence._render(next_facts)
            ) >= LargeSourceEvidence._bytes(rendered):
                raise ProviderUnavailableError("source_evidence_too_dense")
            current = next_facts

    @staticmethod
    def _safe_focus(focus: str | None) -> str:
        """Normalize a task query for stable caching and bounded prompting."""
        return " ".join((focus or "").split())[:2_000]

    @staticmethod
    def _anchor_known_quote(quote: str, known_quotes: set[str]) -> str | None:
        """Resolve one reduced quote to a unique verified ledger quotation."""
        if quote in known_quotes:
            return quote
        proposed = [value for value, _, _ in LargeSourceEvidence._quote_tokens(quote)]
        if len(proposed) < 4:
            return None
        matches = [
            candidate
            for candidate in known_quotes
            if [value for value, _, _ in LargeSourceEvidence._quote_tokens(candidate)]
            == proposed
        ]
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _focus_instruction(focus: str | None) -> str:
        """Render an optional user query as task focus rather than source evidence."""
        normalized = LargeSourceEvidence._safe_focus(focus)
        return (
            "\n"
            + render_prompt(
                "context/large_source_evidence_messages",
                "focus_instruction_when",
                normalized=json.dumps(normalized, ensure_ascii=False),
            )
            if normalized
            else ""
        )

    @staticmethod
    def _render(facts: list[EvidenceFact]) -> str:
        """Render facts as bounded prompt evidence with exact quotes."""
        return "\n".join(
            f"- {fact.topic}: {fact.claim} Exact source quote: {fact.quote!r}"
            for fact in facts
        )

    @staticmethod
    def _bytes(text: str | bytes) -> int:
        """Measure UTF-8 bytes as a conservative prompt size bound."""
        return len(text if isinstance(text, bytes) else text.encode("utf-8"))

    @staticmethod
    def _fact_batches(facts: list[EvidenceFact], size: int) -> list[list[EvidenceFact]]:
        """Group fact records within one model request size budget."""
        batches: list[list[EvidenceFact]] = []
        batch: list[EvidenceFact] = []
        length = 0
        for fact in facts:
            fact_length = LargeSourceEvidence._bytes(
                LargeSourceEvidence._render([fact])
            )
            if batch and length + 1 + fact_length > size:
                batches.append(batch)
                batch = []
                length = 0
            if batch:
                length += 1
            batch.append(fact)
            length += fact_length
        if batch:
            batches.append(batch)
        return batches

    @staticmethod
    async def _ask(
        source: AISource,
        text: str,
        instruction: str,
        provider: AIProvider,
        config: GeminiConfig,
        *,
        focus: str | None = None,
    ) -> EvidenceFacts:
        """Request strictly structured extraction from the configured provider."""
        result = await provider.generate(
            AIRequest(
                system_instruction=instruction,
                messages=(
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "context/large_source_evidence_messages",
                            "extract_verified_source_evidence",
                        )
                        + LargeSourceEvidence._focus_instruction(focus),
                    ),
                ),
                sources=(replace(source, content=text),),
                response_schema=EvidenceFacts,
                model=config.GEMINI_MODEL,
                prompt_version=_EVIDENCE_VERSION,
                thinking_level=config.GEMINI_THINKING_LEVEL,
            )
        )
        if not isinstance(result.output, EvidenceFacts):
            raise ProviderUnavailableError("provider_invalid_response")
        return result.output
