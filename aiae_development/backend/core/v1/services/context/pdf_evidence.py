"""Extract searchable PDF text and OCR scanned pages in a bounded worker pool.

Only active pages are materialized in memory. OCR output is cached by source
checksum so retries and later workflow stages do not repeat provider calls.
"""

import asyncio
import hashlib
import platform
from contextlib import suppress
from dataclasses import replace
from functools import partial
from io import BytesIO
from typing import Protocol

from pydantic import Field
from pypdf import PdfReader, PdfWriter

from config.v1.metiq_config import GeminiConfig
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.context.local_ocr import simple_page
from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    extract_pdf_pages,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import DomainError, ProviderUnavailableError

_OCR_VERSION = "source-ocr-v3"
_OCR_PROMPT = render_prompt("context/pdf_evidence_messages", "ocr_prompt")


def ocr_contract(config: GeminiConfig) -> str:
    """Invalidate page and corpus caches after a reader, model or policy change."""
    fingerprint = hashlib.sha256(
        f"{_OCR_VERSION}:{config.GEMINI_MODEL}:{config.GEMINI_THINKING_LEVEL}:"
        f"{_OCR_PROMPT}:{config.GEMINI_LOCAL_OCR}".encode()
    )
    helper = config.GEMINI_LOCAL_OCR_HELPER
    if config.GEMINI_LOCAL_OCR and helper and helper.is_absolute():
        fingerprint.update(platform.release().encode())
        try:
            if helper.is_file():
                with helper.open("rb") as stream:
                    fingerprint.update(hashlib.file_digest(stream, "sha256").digest())
        except OSError:
            fingerprint.update(b"helper-unavailable")
    return fingerprint.hexdigest()


class EvidenceProgress(Protocol):
    """Report page progress without coupling OCR to workflow event details."""

    def emit(
        self,
        *,
        step: str,
        message: str,
        document_complete: bool = False,
        chunks_completed: int | None = None,
        chunks_total: int | None = None,
    ) -> None:
        """Emit one source preparation milestone."""
        ...


class OcrPageOutput(StructuredOutput):
    """Exact visible text transcribed from one PDF page."""

    readable: bool
    complete: bool
    text: str = Field(default="", max_length=200_000)


async def extract_pdf_text(
    source: AISource,
    checksum: str,
    provider: AIProvider,
    storage: ArtifactStorage,
    config: GeminiConfig,
    progress: EvidenceProgress,
) -> str:
    """Extract searchable text or OCR a scanned PDF page by page."""
    assert isinstance(source.content, bytes)
    try:
        pages = await asyncio.to_thread(
            extract_pdf_pages,
            source.content,
            DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
        )
    except SourceExtractionError:
        pages = ()
    if pages and all(pages):
        return _render_pages(pages)
    return await _cached_ocr(
        source,
        checksum,
        provider,
        storage,
        config,
        progress,
        searchable_pages=pages or None,
    )


async def _cached_ocr(
    source: AISource,
    checksum: str,
    provider: AIProvider,
    storage: ArtifactStorage,
    config: GeminiConfig,
    progress: EvidenceProgress,
    *,
    searchable_pages: tuple[str, ...] | None,
) -> str:
    """Reuse OCR text or transcribe every scanned PDF page."""
    contract = ocr_contract(config)
    key = f"evidence/{source.artifact_id}/{checksum}-{_OCR_VERSION}-{contract}.json"
    cached = await read_json(
        storage,
        key,
        config.GEMINI_OCR_MAX_OUTPUT_BYTES + 1_000_000,
    )
    if (
        cached is not None
        and cached.get("checksum") == checksum
        and cached.get("version") == _OCR_VERSION
        and isinstance(cached.get("text"), str)
        and len(cached["text"].encode()) <= config.GEMINI_OCR_MAX_OUTPUT_BYTES
        and cached.get("text_sha256")
        == hashlib.sha256(cached["text"].encode()).hexdigest()
    ):
        return cached["text"]

    assert isinstance(source.content, bytes)
    try:
        reader = await asyncio.to_thread(PdfReader, BytesIO(source.content))
        page_count = await asyncio.to_thread(len, reader.pages)
    except Exception as exc:
        raise ProviderUnavailableError("large_pdf_requires_text_extraction") from exc

    if searchable_pages is None:
        pages = [""] * page_count
    elif len(searchable_pages) != page_count:
        raise ProviderUnavailableError("large_pdf_requires_text_extraction")
    else:
        pages = list(searchable_pages)
    missing = [index for index, text in enumerate(pages) if not text]
    if len(missing) > config.GEMINI_OCR_MAX_PAGES:
        raise ProviderUnavailableError("source_evidence_too_dense")
    if len(_render_pages(tuple(pages)).encode()) > (config.GEMINI_OCR_MAX_OUTPUT_BYTES):
        raise ProviderUnavailableError("source_evidence_too_dense")
    width = config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    progress.emit(
        step="reading_document_pages",
        message=f"Reading pages in {source.display_name}",
        chunks_completed=0,
        chunks_total=len(missing),
    )
    completed = 0
    # Keep individual pages only while a multi-page transcription is unfinished.
    # A resumed page is checked against the document identity, OCR contract and page.
    page_keys = (
        {i + 1: f"{key}.{i + 1}.page" for i in missing} if len(missing) > 1 else {}
    )

    reader_lock = asyncio.Lock()

    async def transcribe(page_no: int) -> str:
        """Transcribe one page using its saved result when available."""
        page_key = page_keys.get(page_no)
        if page_key:
            saved = await read_json(storage, page_key, 1_300_000)
            value = saved.get("text") if saved else None
            if (
                isinstance(value, str)
                and value.strip()
                and len(value) <= 200_000
                and saved.get("digest")
                == hashlib.sha256((page_key + value).encode()).hexdigest()
            ):
                return value
        # PdfReader has a shared seek position. Only extraction needs the lock.
        async with reader_lock:
            [(_, content)] = await asyncio.to_thread(
                _selected_page_batch, reader, [page_no - 1]
            )
        value = await _ocr_page(source, page_no, content, provider, config)
        if page_key:
            with suppress(DomainError, OSError):
                await save_json(
                    storage,
                    page_key,
                    {
                        "text": value,
                        "digest": hashlib.sha256(
                            (page_key + value).encode()
                        ).hexdigest(),
                    },
                )
        return value

    failure: Exception | None = None

    async def read_page(position: int, index: int) -> None:
        """Fill free slots and preserve successful checkpoints on failure."""
        nonlocal completed, failure
        # Drain the initial admitted pages even if one failed before its peers
        # were scheduled. Stop admitting new pages after the first error.
        if failure is not None and position >= width:
            return
        try:
            pages[index] = await transcribe(index + 1)
            if (
                len(_render_pages(tuple(pages)).encode())
                > config.GEMINI_OCR_MAX_OUTPUT_BYTES
            ):
                raise ProviderUnavailableError("source_evidence_too_dense")
            completed += 1
            progress.emit(
                step="reading_document_pages",
                message=(
                    f"Read {completed} of {len(missing)} scanned pages in "
                    f"{source.display_name}"
                ),
                chunks_completed=completed,
                chunks_total=len(missing),
            )
        except Exception as exc:
            failure = failure or exc

    try:
        async with asyncio.timeout(config.GEMINI_OCR_TIMEOUT_SECONDS):
            await run_independent(
                (partial(read_page, pos, index) for pos, index in enumerate(missing)),
                limit=width,
            )
            if failure is not None:
                raise failure
    except TimeoutError as exc:
        raise ProviderUnavailableError("provider_timeout") from exc
    text = _render_pages(tuple(pages))
    if not text:
        raise ProviderUnavailableError("large_pdf_requires_text_extraction")
    await save_json(
        storage,
        key,
        {
            "checksum": checksum,
            "version": _OCR_VERSION,
            "text": text,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
        },
    )

    async def remove_checkpoint(page_key: str) -> None:
        """Discard the temporary transcription checkpoint after use."""
        with suppress(DomainError, OSError, KeyError):
            await storage.delete(page_key)

    await run_independent(
        (partial(remove_checkpoint, page_key) for page_key in page_keys.values()),
        limit=width,
    )
    return text


def _selected_page_batch(
    reader: PdfReader,
    page_indices: list[int],
) -> list[tuple[int, bytes]]:
    """Materialize selected PDF pages as bounded single-page inputs."""
    try:
        page_inputs: list[tuple[int, bytes]] = []
        for page_index in page_indices:
            writer = PdfWriter()
            writer.add_page(reader.pages[page_index])
            output = BytesIO()
            writer.write(output)
            page_inputs.append((page_index + 1, output.getvalue()))
        return page_inputs
    except Exception as exc:
        raise ProviderUnavailableError("large_pdf_requires_text_extraction") from exc


async def _ocr_page(
    source: AISource,
    page_no: int,
    content: bytes,
    provider: AIProvider,
    config: GeminiConfig,
) -> str:
    """Try simple prose locally and route all uncertainty to the existing provider."""
    if config.GEMINI_LOCAL_OCR and config.GEMINI_LOCAL_OCR_HELPER:
        local = await simple_page(config.GEMINI_LOCAL_OCR_HELPER, content)
        if local:
            return local
    result = await provider.generate(
        AIRequest(
            system_instruction=_OCR_PROMPT,
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "context/pdf_evidence_messages",
                        "transcribe_page",
                        page_no=f"{page_no}",
                    ),
                ),
            ),
            sources=(replace(source, content=content),),
            response_schema=OcrPageOutput,
            model=config.GEMINI_MODEL,
            prompt_version=_OCR_VERSION,
            thinking_level=config.GEMINI_THINKING_LEVEL,
        )
    )
    if not isinstance(result.output, OcrPageOutput):
        raise ProviderUnavailableError("provider_invalid_response")
    if not result.output.complete or not result.output.readable:
        raise ProviderUnavailableError("source_evidence_incomplete")
    text = result.output.text.strip()
    if result.output.readable and not text:
        raise ProviderUnavailableError("provider_invalid_response")
    return text


def _render_pages(pages: tuple[str, ...]) -> str:
    """Render non-empty page text with stable original page numbers."""
    return "\n\n".join(
        f"Page {page_no}\n{text}" for page_no, text in enumerate(pages, start=1) if text
    )


__all__ = ["OcrPageOutput", "extract_pdf_text"]
