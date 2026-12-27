"""Review each uploaded document before producing a data source catalog.

The inventory preserves exact field names and source references across large document
sections so the final catalog can be checked against the reviewed evidence.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
    request_digest,
    source_identity,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.data_design.schemas import DataSourceInventoryDraft
from core.v1.services.data_design.source_reconciliation import (
    qualify_catalog_evidence,
    reconcile_database_references,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ProviderUnavailableError

_DISCOVERY_FILE = re.compile(r"questionnaire|clarification|discovery|responses?", re.I)
_DOCUMENT_PROMPT = render_prompt(
    "data_design/source_inventory_messages", "document_prompt"
)
_MERGE_PROMPT = render_prompt("data_design/source_inventory_messages", "merge_prompt")


class DataDesignSourceInventory:
    """Prepare focused per-document inventories and merge them with field checks."""

    @staticmethod
    async def prepare_single_pdf(
        context: SourceContext, provider: AIProvider, storage: ArtifactStorage
    ) -> SourceContext:
        """Use complete page evidence directly when a single short PDF fits."""
        if len(context.sources) != 1 or len(context.object_identities) != 1:
            return context
        (source,) = context.sources
        (identity,) = context.object_identities
        limit = min(
            gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES,
            gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES,
        )
        if (
            identity.artifact_id != source.artifact_id
            or source.media_type != "application/pdf"
            or not isinstance(source.content, bytes)
            or len(source.content) > limit
            or _DISCOVERY_FILE.search(source.display_name)
        ):
            return context
        # Use the same page extraction and OCR as the inventory builder.
        # Never summarize a long document to fit the direct catalog path.
        text = await LargeSourceEvidence.as_text(
            source, identity.checksum_sha256, provider, storage
        )
        if (
            not isinstance(text.content, str)
            or not text.content
            or LargeSourceEvidence._bytes(text.content) > limit
            or re.search(r"(?m)^Row \d+\t", text.content)
        ):
            return context
        return replace(context, sources=(text,))

    @staticmethod
    async def build(
        context: SourceContext,
        provider: AIProvider,
        storage: ArtifactStorage,
        *,
        progress: ProgressReporter | None = None,
        stage: str = "data_sources",
    ) -> AISource:
        """Return one inventory source that covers every reviewed document."""
        cache_identity = hashlib.sha256(
            (
                _DOCUMENT_PROMPT
                + _MERGE_PROMPT
                + gemini_config.GEMINI_MODEL
                + gemini_config.GEMINI_THINKING_LEVEL
                + str(gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES)
                + ":inventory-v3:"
                + json.dumps([source_identity(s) for s in context.sources])
            ).encode()
        ).hexdigest()
        cache_key = (
            f"evidence/{context.system_version_id}/inventory-{cache_identity}.json"
        )
        # Scope intermediate work to this project version. Exact section
        # requests remain reusable when an unrelated file is added or changed.
        scope = f"evidence/{context.system_version_id}/inventory-parts"
        profiles = tuple(
            source for source in context.sources if source.category == "tabular_profile"
        )

        def reconcile(inventory: DataSourceInventoryDraft) -> DataSourceInventoryDraft:
            """Reconcile references in the proposed catalog before validating it."""
            sources = reconcile_database_references(inventory.sources)
            return inventory.model_copy(
                update={"sources": qualify_catalog_evidence(sources, profiles)}
            )

        cached = await read_json(storage, cache_key, 25_000_000)
        if cached and cached.get("identity") == cache_identity:
            try:
                inventory = DataSourceInventoryDraft.model_validate(cached["inventory"])
                return DataDesignSourceInventory._as_source(
                    reconcile(inventory), "reviewed-data-source-inventory.json"
                )
            except KeyError, ValidationError:
                pass
        identities = {item.artifact_id: item for item in context.object_identities}
        width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        semaphore = asyncio.Semaphore(width)

        completed = 0

        async def review(source: AISource) -> DataSourceInventoryDraft:
            """Review every bounded section of one uploaded source in order."""
            nonlocal completed
            text_source = await LargeSourceEvidence.as_text(
                source,
                identities[source.artifact_id].checksum_sha256,
                provider,
                storage,
            )
            assert isinstance(text_source.content, str)
            sections = (
                list(
                    LargeSourceEvidence._chunks(
                        text_source.content,
                        gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES,
                    )
                )
                if LargeSourceEvidence._bytes(text_source.content)
                > gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                else [text_source.content]
            )

            async def review_section(
                section_index: int, content: str
            ) -> DataSourceInventoryDraft:
                """Inventory one bounded section while preserving source identity."""
                section = replace(
                    text_source,
                    artifact_id=uuid5(
                        NAMESPACE_URL,
                        f"{source.artifact_id}:section:{section_index}",
                    ),
                    display_name=(
                        f"{source.display_name}, section {section_index + 1}"
                        if len(sections) > 1
                        else source.display_name
                    ),
                    content=content,
                )
                listed_rows = LargeSourceEvidence._listed_source_rows(content)
                excerpts = (
                    (
                        AISource(
                            artifact_id=uuid5(
                                NAMESPACE_URL,
                                f"field-rows:{section.artifact_id}",
                            ),
                            display_name=f"Field-list rows from {section.display_name}",
                            category="source_excerpt",
                            media_type="text/plain",
                            content=LargeSourceEvidence._render(listed_rows),
                        ),
                    )
                    if listed_rows
                    else ()
                )
                async with semaphore:
                    draft = await DataDesignSourceInventory._request(
                        provider,
                        storage,
                        scope,
                        _DOCUMENT_PROMPT,
                        (section, *excerpts),
                        render_prompt(
                            "data_design/source_inventory_messages",
                            "inventory_this_section_and_preserve_every_named",
                        ),
                    )
                return DataDesignSourceInventory._exclude_pending_examples(
                    DataDesignSourceInventory._qualify_discovery(draft, section),
                    section,
                )

            draft = await DataDesignSourceInventory._review_and_merge(
                [
                    partial(review_section, index, content)
                    for index, content in enumerate(sections)
                ],
                provider,
                semaphore,
                storage,
                scope,
            )
            completed += 1
            report_progress(
                progress,
                stage=stage,
                step="reviewing_documents",
                message=f"Reviewed {completed} of {len(context.sources)} documents",
                documents_completed=completed,
                documents_total=len(context.sources),
            )
            return draft

        inventory = await DataDesignSourceInventory._review_and_merge(
            [partial(review, source) for source in context.sources],
            provider,
            semaphore,
            storage,
            scope,
        )
        merged = reconcile(inventory)
        await save_json(
            storage,
            cache_key,
            {"identity": cache_identity, "inventory": merged.model_dump(mode="json")},
        )
        return DataDesignSourceInventory._as_source(
            merged, "reviewed-data-source-inventory.json"
        )

    @staticmethod
    async def _review_and_merge(
        reviews: list[Callable[[], Awaitable[DataSourceInventoryDraft]]],
        provider: AIProvider,
        semaphore: asyncio.Semaphore,
        storage: ArtifactStorage,
        scope: str,
    ) -> DataSourceInventoryDraft:
        """Merge adjacent pairs as they finish, preserving order and cache keys."""
        if not reviews:
            raise ProviderUnavailableError("source_evidence_incomplete")
        if len(reviews) == 1:
            return await reviews[0]()

        waiting: dict[tuple[int, int], DataSourceInventoryDraft] = {}
        result: DataSourceInventoryDraft | None = None

        async def merge_pair(
            pair: list[DataSourceInventoryDraft], index: int, round_id: int
        ) -> DataSourceInventoryDraft:
            """Merge adjacent inventories and require every input field to survive."""
            sources = tuple(
                DataDesignSourceInventory._as_source(
                    item, f"inventory-{round_id}-{index + offset + 1}.json"
                )
                for offset, item in enumerate(pair)
            )
            async with semaphore:
                return await DataDesignSourceInventory._request(
                    provider,
                    storage,
                    scope,
                    _MERGE_PROMPT,
                    sources,
                    render_prompt(
                        "data_design/source_inventory_messages",
                        "combine_both_inventories_and_retain_every_listed",
                    ),
                    required_fields=DataDesignSourceInventory.field_names(pair),
                )

        async def collect(index: int) -> None:
            """Advance a reviewed inventory through each available pairwise merge."""
            nonlocal result
            draft = await reviews[index]()
            size = len(reviews)
            round_id = 1
            while size > 1:
                # An unpaired final draft advances unchanged. For other pairs the
                # first finisher frees its slot and the second owns the merge.
                sibling = index ^ 1
                if sibling < size:
                    other = waiting.pop((round_id, sibling), None)
                    if other is None:
                        waiting[round_id, index] = draft
                        return
                    pair = [other, draft] if index % 2 else [draft, other]
                    draft = await merge_pair(pair, min(index, sibling), round_id)
                index //= 2
                size = (size + 1) // 2
                round_id += 1
            result = draft

        await run_independent(partial(collect, index) for index in range(len(reviews)))
        assert result is not None
        return result

    @staticmethod
    def field_names(drafts: list[DataSourceInventoryDraft]) -> set[tuple[str, ...]]:
        """Identify fields across renumbered inventories without conflating systems."""
        return {
            (
                source.system_name.strip().casefold(),
                (source.object_name or source.name).strip().casefold(),
                source.direction,
                source.origin,
                field.name.casefold(),
            )
            for draft in drafts
            for source in draft.sources
            for field in source.fields
        }

    @staticmethod
    def _qualify_discovery(
        draft: DataSourceInventoryDraft, source: AISource
    ) -> DataSourceInventoryDraft:
        """Keep discovery answers below technical verification status."""
        if not _DISCOVERY_FILE.search(source.display_name):
            return draft
        sources = []
        for item in draft.sources:
            fields = [
                field.model_copy(update={"availability": "described"})
                if field.availability == "verified"
                else field
                for field in item.fields
            ]
            sources.append(
                item.model_copy(
                    update={
                        "existence": (
                            "described"
                            if item.existence == "verified"
                            else item.existence
                        ),
                        "access": (
                            "pending" if item.access == "available" else item.access
                        ),
                        "sample_data": (
                            "unknown"
                            if item.sample_data == "available"
                            else item.sample_data
                        ),
                        "fields": fields,
                    }
                )
            )
        return draft.model_copy(update={"sources": sources})

    @staticmethod
    def _exclude_pending_examples(
        draft: DataSourceInventoryDraft, source: AISource
    ) -> DataSourceInventoryDraft:
        """Do not turn a pending questionnaire's example fields into source facts."""
        if not isinstance(source.content, str):
            return draft
        rows = {
            int(match.group(1)): line
            for line in source.content.splitlines()
            if (match := re.match(r"^Row (\d+)\t", line))
        }
        coded_rows = {
            code: line
            for line in rows.values()
            for code in re.findall(r"\b[A-Z]{2,5}-\d{3}\b", line)
        }

        def pending(reference: str) -> bool:
            """Return whether a citation points only to an unresolved example."""
            match = re.search(r"\bRow (\d+)\b", reference)
            line = rows.get(int(match.group(1))) if match else None
            if line is None:
                code = re.search(r"\b[A-Z]{2,5}-\d{3}\b", reference)
                line = coded_rows.get(code.group(0)) if code else None
            return bool(
                line and "\tPENDING" in line and "need to confirm" in line.casefold()
            )

        sources = []
        for item in draft.sources:
            fields = [
                field
                for field in item.fields
                if not all(pending(ref) for ref in field.source_references)
            ]
            if not fields and all(pending(ref) for ref in item.source_references):
                continue
            sources.append(item.model_copy(update={"fields": fields}))
        return draft.model_copy(update={"sources": sources})

    @staticmethod
    def _as_source(draft: DataSourceInventoryDraft, name: str) -> AISource:
        """Wrap a reviewed inventory as immutable provider evidence."""
        return AISource(
            artifact_id=uuid5(NAMESPACE_URL, name + draft.model_dump_json()),
            display_name=name,
            category="data_source_inventory",
            media_type="application/json",
            content=draft.model_dump_json(),
        )

    @staticmethod
    async def _request(
        provider: AIProvider,
        storage: ArtifactStorage,
        scope: str,
        instruction: str,
        sources: tuple[AISource, ...],
        message: str,
        *,
        required_fields: set[tuple[str, ...]] | None = None,
    ) -> DataSourceInventoryDraft:
        """Generate and validate one source inventory or merge result."""
        request = AIRequest(
            system_instruction=instruction,
            messages=(AIMessage(role="user", text=message),),
            sources=sources,
            response_schema=DataSourceInventoryDraft,
            model=gemini_config.GEMINI_MODEL,
            prompt_version="data-source-inventory-v1",
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )
        digest = request_digest(request, provider, fields=sorted(required_fields or ()))
        key = f"{scope}/{digest}.json"
        saved = await read_draft(storage, key, request)
        if saved and (
            not required_fields
            or required_fields <= DataDesignSourceInventory.field_names([saved.output])
        ):
            return saved.output
        for attempt in range(3):
            try:
                result = await provider.generate(replace(request, recovery=attempt > 0))
            except ProviderUnavailableError as exc:
                if exc.error_code != "provider_invalid_response" or attempt == 2:
                    raise
                request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "data_design/source_inventory_messages",
                                "return_a_complete_schema_valid_inventory",
                            ),
                        ),
                    ),
                )
                continue
            if not isinstance(result.output, DataSourceInventoryDraft):
                raise ProviderUnavailableError("provider_invalid_response")
            present = DataDesignSourceInventory.field_names([result.output])
            missing = (required_fields or set()) - present
            if not missing:
                await save_draft(storage, key, result.output)
                return result.output
            if attempt == 2:
                raise ProviderUnavailableError("source_evidence_incomplete")
            request = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=(
                            render_prompt(
                                "data_design/source_inventory_messages",
                                "the_combined_inventory_omitted_these_exact_field",
                                ensure_ascii_false=json.dumps(
                                    sorted(missing), ensure_ascii=False
                                ),
                            )
                        ),
                    ),
                ),
            )
        raise AssertionError("unreachable")
