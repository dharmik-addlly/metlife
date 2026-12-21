"""Review each uploaded document before producing a data source catalog.

The inventory preserves exact field names and source references across large document
sections so the final catalog can be checked against the reviewed evidence.
"""

import asyncio
import hashlib
import json
import re
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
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

_DOCUMENT_PROMPT = render_prompt(
    "data_design/source_inventory_messages", "document_prompt"
)
_MERGE_PROMPT = render_prompt("data_design/source_inventory_messages", "merge_prompt")


class DataDesignSourceInventory:
    """Prepare focused per-document inventories and merge them with field checks."""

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
                + ":inventory-v2:"
                + "|".join(
                    f"{source.artifact_id}:"
                    + hashlib.sha256(
                        source.content
                        if isinstance(source.content, bytes)
                        else source.content.encode()
                    ).hexdigest()
                    for source in context.sources
                )
            ).encode()
        ).hexdigest()
        cache_key = (
            f"evidence/{context.system_version_id}/inventory-{cache_identity}.json"
        )
        profiles = tuple(
            source for source in context.sources if source.category == "tabular_profile"
        )

        def reconcile(inventory: DataSourceInventoryDraft) -> DataSourceInventoryDraft:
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

        async def review(
            index: int, source: AISource
        ) -> tuple[int, DataSourceInventoryDraft]:
            """Review every bounded section of one uploaded source in order."""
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

            section_drafts = await asyncio.gather(
                *(
                    review_section(section_index, content)
                    for section_index, content in enumerate(sections)
                )
            )
            return index, await DataDesignSourceInventory._merge_drafts(
                section_drafts, provider, semaphore
            )

        tasks = [
            asyncio.create_task(review(index, source))
            for index, source in enumerate(context.sources)
        ]
        ordered: list[DataSourceInventoryDraft | None] = [None] * len(tasks)
        completed = 0
        try:
            for task in asyncio.as_completed(tasks):
                index, draft = await task
                ordered[index] = draft
                completed += 1
                report_progress(
                    progress,
                    stage=stage,
                    step="reviewing_documents",
                    message=f"Reviewed {completed} of {len(tasks)} documents",
                    documents_completed=completed,
                    documents_total=len(tasks),
                )
        except BaseException:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        drafts = [draft for draft in ordered if draft is not None]
        if not drafts:
            raise ProviderUnavailableError("source_evidence_incomplete")
        merged = reconcile(
            await DataDesignSourceInventory._merge_drafts(drafts, provider, semaphore)
        )
        await save_json(
            storage,
            cache_key,
            {"identity": cache_identity, "inventory": merged.model_dump(mode="json")},
        )
        return DataDesignSourceInventory._as_source(
            merged, "reviewed-data-source-inventory.json"
        )

    @staticmethod
    async def _merge_drafts(
        drafts: list[DataSourceInventoryDraft],
        provider: AIProvider,
        semaphore: asyncio.Semaphore,
    ) -> DataSourceInventoryDraft:
        """Merge bounded inventory pairs while checking exact field retention."""
        round_number = 0
        while len(drafts) > 1:
            round_number += 1

            async def merge_pair(
                index: int,
                current: list[DataSourceInventoryDraft],
                round_id: int,
            ) -> DataSourceInventoryDraft:
                """Merge one adjacent inventory pair without dropping exact fields."""
                pair = current[index : index + 2]
                if len(pair) == 1:
                    return pair[0]
                sources = tuple(
                    DataDesignSourceInventory._as_source(
                        item, f"inventory-{round_id}-{index + offset + 1}.json"
                    )
                    for offset, item in enumerate(pair)
                )
                async with semaphore:
                    return await DataDesignSourceInventory._request(
                        provider,
                        _MERGE_PROMPT,
                        sources,
                        render_prompt(
                            "data_design/source_inventory_messages",
                            "combine_both_inventories_and_retain_every_listed",
                        ),
                        required_fields=DataDesignSourceInventory.field_names(pair),
                    )

            drafts = list(
                await asyncio.gather(
                    *(
                        merge_pair(index, drafts, round_number)
                        for index in range(0, len(drafts), 2)
                    )
                )
            )
        return drafts[0]

    @staticmethod
    def field_names(drafts: list[DataSourceInventoryDraft]) -> set[str]:
        """Collect exact field names for a loss check after each merge."""
        return {
            field.name.casefold()
            for draft in drafts
            for source in draft.sources
            for field in source.fields
        }

    @staticmethod
    def _qualify_discovery(
        draft: DataSourceInventoryDraft, source: AISource
    ) -> DataSourceInventoryDraft:
        """Keep discovery answers below technical verification status."""
        if not re.search(
            r"questionnaire|clarification|discovery|responses?",
            source.display_name,
            re.IGNORECASE,
        ):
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
        instruction: str,
        sources: tuple[AISource, ...],
        message: str,
        *,
        required_fields: set[str] | None = None,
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
        for attempt in range(3):
            try:
                result = await provider.generate(request)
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
