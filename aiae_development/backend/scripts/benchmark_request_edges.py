"""Compare complete worksheet checks and mixed PDF extraction on synthetic inputs.

Use the local OCR helper for prose. Table transcription uses an exact raster
oracle. No network provider, credentials, customer documents or approvals.
"""

import argparse
import asyncio
import hashlib
import json
from io import BytesIO
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import Mock

from pypdf import PdfReader, PdfWriter

from config.v1.metiq_config import GeminiConfig
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
from core.v1.services.context.pdf_evidence import OcrPageOutput, extract_pdf_text
from core.v1.services.context.sample_profiles import SampleScan
from core.v1.services.context.source_extractors import extract_source
from core.v1.services.data_design.tabular_evidence import (
    SheetLayout,
    WorkbookLayout,
    _from_observations,
    _profile,
)
from scripts.corpus_capacity_fixtures import HEADER, fixture_pdf
from scripts.trial_request_efficiency import PROSE, SOURCE, pages
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.test_tabular_evidence import workbook_bytes


def raster(page: object) -> str:
    """Identify the exact raster of a PDF image page independent of object IDs."""
    images = page["/Resources"]["/XObject"]
    return hashlib.sha256(
        next(iter(images.values())).get_object().get_data()
    ).hexdigest()


def mixed() -> tuple[bytes, dict[str, str]]:
    """Interleave searchable, prose and dense scanned pages with one last exclusion."""
    base = PdfReader(BytesIO(fixture_pdf(1, 10, False)[0]))
    raw, truth = fixture_pdf(1, 10, True)
    table = PdfReader(BytesIO(raw)).pages[-2]
    prose = PdfReader(BytesIO(pages())).pages[0]
    expected = truth[
        hashlib.sha256(
            table["/Resources"]["/XObject"]["/Image1"].get_object()._data
        ).hexdigest()
    ]
    writer = PdfWriter()
    for page in (base.pages[0], prose, table, base.pages[-1]):
        writer.add_page(page)
    out = BytesIO()
    writer.write(out)
    return out.getvalue(), {raster(prose): PROSE, raster(table): expected}


class KnownPages:
    """Model-free transcription for exact, previously rendered fixture images."""

    def __init__(self, labels: dict[str, str]) -> None:
        """Keep OCR requests separate from cache and local recognizer results."""
        self.labels = labels
        self.calls = 0

    async def generate(self, request: AIRequest) -> AIResult:
        """Reject substitutions and count exactly one transcription per image."""
        self.calls += 1
        page = PdfReader(BytesIO(request.sources[0].content)).pages[0]
        text = self.labels[raster(page)]
        return AIResult(
            OcrPageOutput(readable=True, complete=True, text=text),
            "fixture",
            "known-pages",
            None,
            None,
            0,
            "f" * 64,
        )


def verify_sheet(data: bytes, pilot: bool) -> dict:
    """Check a rare blank and duplicate in the last two rows after header binding."""
    scan = SampleScan()
    layout = WorkbookLayout(sheets=[SheetLayout(sheet="Records", header_row=1)])
    start = perf_counter()
    text = extract_source(
        "sample.xlsx", data, max_output_characters=2_000_000, sample=scan
    )
    facts = scan.observations()
    output = _from_observations(facts, layout) if pilot else _profile(data, layout)
    assert output and len(facts) == 1 and "000012" in text
    ref, status = facts[0].columns
    assert (ref.duplicate_count, ref.candidate_identifier, status.empty) == (
        1,
        False,
        1,
    )
    assert (
        output["worksheets"][0]["data_rows"] == 10000
        and facts[0].data_rows[-1] == 10001
    )
    return dict(
        workload="xlsx",
        pilot=pilot,
        rows=10000,
        duplicates=1,
        empty=1,
        elapsed_ms=round((perf_counter() - start) * 1000, 2),
        digest=hashlib.sha256(json.dumps(output, sort_keys=True).encode()).hexdigest(),
    )


async def verify_pdf(
    data: bytes, labels: dict[str, str], helper: Path, pilot: bool
) -> list:
    """Check exact prose, the decision table, exception and warm-cache recovery."""
    cfg = GeminiConfig(
        _env_file=None, GEMINI_LOCAL_OCR=pilot, GEMINI_LOCAL_OCR_HELPER=helper
    )
    provider = KnownPages(labels)
    storage = MemoryArtifactStorage()
    results = []
    for warm in (False, True):
        before = provider.calls
        start = perf_counter()
        text = await extract_pdf_text(
            AISource(SOURCE, "mixed.pdf", "source_document", "application/pdf", data),
            hashlib.sha256(data).hexdigest(),
            provider,
            storage,
            cfg,
            Mock(),
        )
        expected = [
            "Page 1\nREQ-001",
            "Page 2\n" + PROSE,
            "Page 3\n" + HEADER,
            "AC-001 | pending | deny",
            "Page 4\nFR-001: Exclude archived",
        ]
        offsets = [text.index(token) for token in expected]
        assert offsets == sorted(offsets)
        calls = provider.calls - before
        assert calls == (0 if warm else (1 if pilot else 2))
        results.append(
            dict(
                workload="mixed_warm" if warm else "mixed_cold",
                pilot=pilot,
                oracle_transcriptions=calls,
                elapsed_ms=round((perf_counter() - start) * 1000, 2),
                digest=hashlib.sha256(text.encode()).hexdigest(),
            )
        )
    return results


async def main(path: Path, helper: Path) -> None:
    """Run three alternating pairs and require identical outputs for each workload."""
    data = workbook_bytes(
        [["id", "status"]]
        + [
            [f"{i if i != 10000 else 12:06d}", "pending" if i != 9999 else None]
            for i in range(1, 10001)
        ]
    )
    pdf, labels = mixed()
    runs = []
    for i in range(3):
        for pilot in (False, True) if i % 2 == 0 else (True, False):
            runs.append(verify_sheet(data, pilot))
            runs.extend(await verify_pdf(pdf, labels, helper, pilot))
    summary = {}
    for workload in ("xlsx", "mixed_cold", "mixed_warm"):
        sample = [r for r in runs if r["workload"] == workload]
        assert len({r["digest"] for r in sample}) == 1
        for enabled in (False, True):
            times = [r["elapsed_ms"] for r in sample if r["pilot"] == enabled]
            summary[workload + ("_pilot" if enabled else "_control")] = dict(
                median_ms=median(times), p95_nearest_rank_ms=max(times)
            )
    path.write_text(
        json.dumps(
            dict(
                method=(
                    "Three alternating pairs. Workbook reread vs retained profiles "
                    "and exact raster oracle vs Vision with oracle fallback. "
                    "Local timings exclude provider latency. p95 is exploratory."
                ),
                remote_sends=0,
                provider_tokens=None,
                summaries=summary,
                runs=runs,
            ),
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--helper", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    asyncio.run(main(args.output, args.helper))
