"""Measure complete source preparation on generated PDFs without network model calls."""

import argparse
import asyncio
import hashlib
import json
import re
import resource
import sys
import tempfile
from collections import Counter
from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid5

from pypdf import PdfReader

from config.v1.metiq_config import GeminiConfig
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
from core.v1.services.context.corpus_index import extraction_contract, protected_slice
from core.v1.services.context.corpus_sections import (
    read_receipt,
    signature,
    snapshot_key,
)
from core.v1.services.context.large_source_evidence import (
    EvidenceFact,
    EvidenceFacts,
    LargeSourceEvidence,
)
from core.v1.services.context.pdf_evidence import OcrPageOutput
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
)
from core.v1.storage.artifact_storage import AsyncReadable
from core.v1.storage.bytes_reader import BytesAsyncReader
from scripts.corpus_capacity_fixtures import FOLLOW, HEADER, fixture_pdf
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import NotFoundError, ProviderUnavailableError

VERSION = uuid5(NAMESPACE_URL, "aiae-synthetic-capacity-dec-2026")
RULE = re.compile(r"^(?P<id>(?:REQ|BR|FR|AC|POL)-\d{3})(?:: | \| )")


class Disk:
    """Exercise the artifact streaming contract on a fresh local directory."""

    def __init__(self, folder: str | Path) -> None:
        """Use the temporary directory for this isolated comparison."""
        self.root = Path(folder)

    async def save(
        self, *, object_key: str, content: AsyncReadable, content_type: str
    ) -> None:
        """Persist one synthetic object under its requested key."""
        target = self.root / object_key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(await content.read(256_000_000))

    async def stream(self, key: str) -> AsyncIterator[bytes]:
        """Yield original fixture bytes with bounded file reads."""
        p = self.root / key
        if not p.is_file():
            raise NotFoundError("missing benchmark object")
        with p.open("rb") as f:
            while part := f.read(65536):
                yield part

    async def delete(self, key: str) -> None:
        """Remove a completed transient page checkpoint."""
        (self.root / key).unlink(missing_ok=True)


class Oracle:
    """Return fixture material facts, or transcribe an exact known test image."""

    def __init__(self, images: dict[str, str], stop: int = 0) -> None:
        """Count every fixture request and optionally interrupt one call."""
        self.images = images
        self.calls = Counter()
        self.stop = stop
        self.active = self.max_active = 0
        self.utf8 = 0

    async def generate(self, request: AIRequest) -> AIResult:
        """Return only facts or raster text present in the deterministic fixture."""
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            await asyncio.sleep(0)
            source = request.sources[0]
            value = source.content
            if request.response_schema is OcrPageOutput:
                self.calls["ocr"] += 1
                page = PdfReader(BytesIO(value)).pages[0]
                raster = page["/Resources"]["/XObject"]["/Image1"].get_object()
                text = self.images[hashlib.sha256(raster._data).hexdigest()]
                output = OcrPageOutput(readable=True, complete=True, text=text)
            else:
                kind = (
                    "reduction"
                    if request.system_instruction.startswith("Condense verified facts")
                    else "map"
                )
                self.calls[kind] += 1
                self.utf8 += len(value.encode())
                if self.stop and self.calls[kind] == self.stop:
                    raise ProviderUnavailableError("provider_timeout")
                facts = []
                for line in dict.fromkeys(value.splitlines()):
                    match = RULE.match(line)
                    if match:
                        facts.append(
                            EvidenceFact(
                                topic="Rule",
                                claim=line,
                                quote=line,
                                kind="case" if line.startswith("AC-") else "need",
                                identifier=match["id"],
                            )
                        )
                    elif line in (FOLLOW, HEADER):
                        facts.append(EvidenceFact(topic="Rule", claim=line, quote=line))
                if not facts:
                    # This quoted generic background fact is true everywhere it occurs.
                    phrase = (
                        "Operational reference material for the "
                        "controlled inventory exercise."
                    )
                    if phrase in value:
                        facts.append(
                            EvidenceFact(topic="Reference", claim=phrase, quote=phrase)
                        )
                output = EvidenceFacts(facts=facts, complete=True)
            return AIResult(
                output=output,
                provider="local-synthetic-oracle",
                model="local-fixture",
                latency_ms=0,
                input_token_count=None,
                output_token_count=None,
                response_hash="f" * 64,
            )
        finally:
            self.active -= 1


async def create(
    storage: Disk, docs: int, pages: int, mode: str, change: str = ""
) -> tuple[SourceContext, dict[str, str], dict[UUID, UUID]]:
    """Create synthetic source snapshots with explicit replacement lineage."""
    identities = []
    sources = []
    images = {}
    replacements = {}
    for n in range(1, docs + 1):
        name = f"reference-{n:03d}.pdf"
        changed = (change == "local" and n == 3) or (change == "shared" and n == 1)
        aid = uuid5(VERSION, name + (change if changed else ""))
        data, truth = fixture_pdf(n, pages, mode == "scanned", change=change)
        images.update(truth)
        hash_value = hashlib.sha256(data).hexdigest()
        key = f"source/{aid}.pdf"
        if not (storage.root / key).is_file():
            await storage.save(
                object_key=key,
                content=BytesAsyncReader(data),
                content_type="application/pdf",
            )
        ident = SourceObjectIdentity(
            aid, uuid5(aid, hash_value), hash_value, key, len(data), ".pdf"
        )
        identities.append(ident)
        sources.append(AISource(aid, name, "general_document", "application/pdf", ""))
        if changed:
            replacements[aid] = uuid5(VERSION, name)
    context = SourceContext(
        VERSION,
        signature([(str(i.artifact_id), i.checksum_sha256) for i in identities]),
        tuple(i.artifact_id for i in identities),
        tuple(sources),
        (),
        (),
        ArtifactClassification.INTERNAL,
        tuple(identities),
    )
    return context, images, replacements


def inspect(
    context: SourceContext, prepared: SourceContext, docs: int, change: str
) -> dict:
    """Check fixture-defined semantic outcomes independently of provider decisions."""
    scope = [
        (source.content if isinstance(source.content, str) else "")
        for source in prepared.sources
    ]
    missing = []
    nquotes = 0
    for n, text in enumerate(scope, 1):
        exclusion = (
            "archived and withdrawn" if change == "local" and n == 3 else "archived"
        )
        power = "Deny" if change == "shared" else "Permit"
        rules = [
            f"REQ-{n:03d}: Use POL-001 when approving request {n}.",
            f"BR-{n:03d}: When review is pending, "
            "apply the condition on the next page.",
            FOLLOW,
            HEADER,
            f"AC-{n:03d} | pending | deny",
            f"FR-{n:03d}: Exclude {exclusion} requests from release.",
        ]
        if n == 1:
            rules.append(f"POL-001: {power} release by an assigned reviewer.")
        if n == 2:
            rules.append("POL-001: Never release a suspended record.")
        missing.extend([r for r in rules if r not in text])
        nquotes += len(rules)
    if (
        len(scope) != docs
        or prepared.system_version_id != context.system_version_id
        or prepared.state_hash != context.state_hash
        or prepared.selected_artifact_ids != context.selected_artifact_ids
        or prepared.classification != context.classification
        or prepared.sources_skipped
        or prepared.object_identities != context.object_identities
        or tuple(s.artifact_id for s in prepared.sources)
        != context.selected_artifact_ids
    ):
        missing.append(
            "prepared document selection differs from the benchmark snapshot"
        )
    return {
        "material_assertions": nquotes,
        "missing_assertions": len(missing),
        "first_missing": missing[:3],
    }


async def verify_stored_corpus(storage: Disk, rows: list[dict]) -> dict:
    """Verify source reconstruction and every reported quote offset."""
    verified = errors = 0
    for row in rows:
        doc = await read_receipt(storage, row["document_index"], 25_000_000)
        chunks, facts = [], []
        cursor = 0
        for part in doc["sections"]:
            receipt = await read_receipt(storage, part["receipt"], 4_000_000)
            text = protected_slice(doc, part, receipt)
            if text is None or part["start"] != cursor:
                errors += 1
                continue
            chunks.append(text)
            cursor = part["end"]
            for found in part["fact_spans"]:
                quote = receipt["facts"][found["fact"]]["quote"]
                facts.extend((start, end, quote) for start, end in found["locations"])
        original = "".join(chunks)
        errors += int(
            hashlib.sha256(original.encode()).hexdigest() != doc["text_sha256"]
        )
        errors += sum(original[start:end] != quote for start, end, quote in facts)
        verified += len(facts)
    return {"quote_positions_checked": verified, "source_or_quote_mismatches": errors}


async def measure(
    storage: Disk, docs: int, pages: int, mode: str, variant: str, runs: list[str]
) -> list[dict]:
    """Time source preparation and record independent checks for each cache state."""
    cfg = GeminiConfig(
        GEMINI_SECTION_CORPUS_INDEX=variant == "section",
        GEMINI_EVIDENCE_CHUNK_BYTES=90_000 if variant == "90k" else 45_000,
        GEMINI_MAX_PREPARED_SOURCE_BYTES=150_000,
        GEMINI_LOCAL_OCR=False,
        GEMINI_OCR_MAX_PAGES=200,
        GEMINI_EVIDENCE_SOURCE_BYTES=12_000,
        GEMINI_EVIDENCE_MAX_CONCURRENCY=4,
    )
    ctx, images, replacements = await create(storage, docs, pages, mode)
    output = []
    original_dependencies = []
    change = ""
    for trial in runs:
        if trial in ("local", "shared"):
            change = trial
            ctx, images, replacements = await create(storage, docs, pages, mode, change)
        stop = 5 if trial == "interrupt" else 0
        model = Oracle(images, stop)
        start = perf_counter()
        progress = {}
        try:
            prep = await LargeSourceEvidence.prepare(
                ctx,
                model,
                storage,
                cfg,
                replacements=replacements,
                progress=progress.update,
                purpose="context_package",
            )
            checks = inspect(ctx, prep, docs, change)
            status = (
                "complete" if not checks["missing_assertions"] else "missing_evidence"
            )
        except ProviderUnavailableError as exc:
            status = exc.error_code
            checks = {}
        elapsed = perf_counter() - start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        record = {
            "trial": trial,
            "format": mode,
            "variant": variant,
            "documents": docs,
            "pages_each": pages,
            "status": status,
            "seconds": round(elapsed, 3),
            "peak_process_rss_mib": round(
                peak / (1024**2 if sys.platform == "darwin" else 1024), 2
            ),
            "generation_requests": dict(model.calls),
            "remote_model_sends": 0,
            "model_tokens": None,
            "extraction_request_utf8_bytes": model.utf8,
            "max_concurrent_requests": model.max_active,
            **checks,
        }
        if variant == "section":
            key = snapshot_key(VERSION, ctx.state_hash, extraction_contract(cfg))
            saved = await read_receipt(storage, key, 10_000_000)
            if saved is None:
                saved = await read_receipt(storage, key + ".progress", 10_000_000)
            if saved:
                rows = saved["documents"]
                record.update(
                    index_status=saved["status"],
                    indexed_documents=sum(r.get("status") == "indexed" for r in rows),
                    indexed_pages=sum(r.get("pages", 0) for r in rows),
                    indexed_groups=sum(r.get("groups", 0) for r in rows),
                    reused_groups=sum(r.get("groups_reused", 0) for r in rows),
                )
                if trial == "interrupt":
                    record["verified_groups_before_interruption"] = sum(
                        r.get("groups_completed", 0) for r in rows
                    )
                    record["pending_groups_in_current_document"] = [
                        group for r in rows for group in r.get("pending_groups", [])
                    ]
                if change == "shared":
                    record["consumers_of_changed_policy"] = sum(
                        "POL-001" in r.get("references", []) for r in rows
                    )
                if saved["status"] == "complete":
                    verification_start = perf_counter()
                    record.update(await verify_stored_corpus(storage, rows))
                    record["independent_source_check_seconds"] = round(
                        perf_counter() - verification_start, 3
                    )
                    keys = [row["dependency_sha256"] for row in rows]
                    if change and original_dependencies:
                        record["changed_dependency_bindings"] = sum(
                            left != right
                            for left, right in zip(
                                original_dependencies, keys, strict=True
                            )
                        )
                    else:
                        original_dependencies = keys
                    if record["source_or_quote_mismatches"]:
                        record["status"] = "invalid_citation"
        output.append(record)
        print(json.dumps(record), flush=True)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=int, default=100)
    parser.add_argument("--pages", type=int, choices=(8, 100, 200), required=True)
    parser.add_argument("--format", choices=("searchable", "scanned"), required=True)
    parser.add_argument("--variant", choices=("45k", "90k", "section"), required=True)
    parser.add_argument("--runs", nargs="+", default=["cold", "warm"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="aiae-capacity-") as folder:
        rows = asyncio.run(
            measure(
                Disk(folder),
                args.docs,
                args.pages,
                args.format,
                args.variant,
                args.runs,
            )
        )
    args.output.write_text(json.dumps(rows, indent=2) + "\n")
