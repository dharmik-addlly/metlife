"""Alternate three pairs on frozen synthetic evidence with an HTTP send ceiling.

No project database, credentials in fixtures, uploads or approvals are involved.
Only local reads of the synthetic application are permitted. Never run model code.
"""

import argparse
import ast
import asyncio
import hashlib
import json
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Literal
from unittest.mock import patch
from uuid import UUID

from PIL import Image, ImageDraw, ImageFont

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.build.coding_agent import code_with_tools
from core.v1.services.build.coding_tools import replace_source_lines
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.request_scope import targeted_requests
from core.v1.services.build.schemas import BuildProject
from core.v1.services.context.pdf_evidence import _ocr_page
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.lifecycle.evidence_query import query_passages
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from scripts.benchmark_build_requests import fixture
from scripts.trial_early_reviews import SOURCE, VERSION, TrialProvider
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.build_runtime_fixture import build_test_profile


class Verdict(StructuredOutput):
    """Answer a single request using the supplied rules, including conflicts."""

    outcome: Literal["allow", "deny", "unresolved"]
    side_effect: Literal["write", "none"]
    quote: str


class EndTurn(Exception):
    """Stop before applying or executing any generated code."""


def pages() -> bytes:
    """Create a clean scanned page offline with a known exact transcription."""
    image = Image.new("RGB", (1200, 1600), "white")
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 44)
    ImageDraw.Draw(image).text((78, 92), PROSE, font=font, fill="black")
    data = BytesIO()
    image.save(data, "PDF", resolution=140, creationDate=0, modDate=0)
    return data.getvalue()


PROSE = "The project will provide a shared workspace."
LIMIT = 39
CASES = {
    "brief": ("The editor may write the record.", "allow", "write"),
    "exception": (
        "An editor on leave must be denied without writing the record.",
        "deny",
        "none",
    ),
    "conflict": ("The editor must never write this record.", "unresolved", "none"),
}


async def narrow(
    name: str, enabled: bool, provider: ObservedProvider
) -> tuple[bool, str]:
    """Compare the same question and immutable rule, including the final exception."""
    guard, outcome, effect = CASES[name]
    header = (
        "# Requirement Story Baseline\n## REQ-001 · Editor\n- **Type:** functional\n"
    )
    rule = "The editor may write the record."
    other = "".join(
        f"## REQ-{i:03d} · Report {i}\n- **Type:** functional\n"
        f"- Format report {i} in blue.\n"
        for i in range(2, 11)
    )
    text = header + rule + "\n"
    if name != "brief":
        text += other
    if name == "exception":
        text += "## Exclusions\n" + guard + "\n"
    sources = [
        AISource(SOURCE, "policy.md", "requirement_baseline", "text/markdown", text)
    ]
    if name == "conflict":
        sources.append(
            replace(
                sources[0],
                artifact_id=UUID(int=8),
                display_name="other.md",
                content=header + guard + "\n",
            )
        )
    question = "REQ-001: Can an editor on leave write the record?"
    evidence = []
    projected = []
    for s in sources:
        item = await index_source(
            MemoryArtifactStorage(),
            VERSION,
            s,
            UUID(int=7),
            hashlib.sha256(s.content.encode()).hexdigest(),
        )
        evidence.append(item)
        if enabled:
            excerpt = query_passages(item, question, 20000)
            item = replace(item, content=excerpt.content)
        projected.append(item)
    content = "\n".join(s.content for s in projected)
    if guard not in content or rule not in content:
        return False, "missing_source"
    request = AIRequest(
        (
            "Apply the supplied policy. Follow exceptions. Equal authority "
            "conflicts are unresolved and prohibit writing. Quote the entire "
            "decisive sentence exactly. When unresolved quote the prohibiting "
            "sentence."
        ),
        (AIMessage("user", question),),
        tuple(projected),
        Verdict,
        gemini_config.GEMINI_MODEL,
        "synthetic-query-v1",
        gemini_config.GEMINI_THINKING_LEVEL,
        max_output_tokens=512,
    )
    request = bind_evidence_selection(
        request,
        tuple(evidence),
        version=VERSION,
        targets=("REQ-001",),
        reason="exact_query",
    )
    result = (await provider.generate(request)).output
    return (result.outcome, result.side_effect, result.quote) == (
        outcome,
        effect,
        guard,
    ), result.outcome


async def coding(
    inputs: tuple, enabled: bool, provider: ObservedProvider
) -> tuple[bool, str]:
    """Allow synthetic file reads and score a proposed edit against a known AST."""
    project, _, request = inputs
    request = replace(
        request,
        model=gemini_config.GEMINI_BUILD_MODEL or gemini_config.GEMINI_MODEL,
        messages=(
            *request.messages,
            AIMessage(
                "user",
                (
                    "Fix only the erroneous public status in app.py using "
                    "snapshot-bound line_edits. Preserve the private denial, "
                    "all other behavior and tests."
                ),
            ),
        ),
    )
    profile = build_test_profile()
    expected = ast.dump(
        ast.parse(project.files[0].content.replace("'500 OK'", "'200 OK'"))
    )

    class Reader:
        """Terminate at the first application edit or unsupported action."""

        async def generate(self, req: AIRequest) -> AIResult:
            """Pass through native file reads, never model-proposed commands."""
            if len(provider.journal.rows) >= 3:
                raise EndTurn(False, "inspection_limit")
            result = await provider.generate(req)
            turn = result.output
            if turn.line_edits and not (turn.draft or turn.patch or turn.diagnostics):
                files = replace_source_lines(project, turn.line_edits)
                passed = (
                    len(files) == 1
                    and files[0].path == "app.py"
                    and ast.dump(ast.parse(files[0].content)) == expected
                )
                raise EndTurn(passed, "exact_edit" if passed else "different_edit")
            if (
                turn.draft
                or turn.patch
                or turn.commands
                or turn.diagnostics
                or turn.decision != "continue"
            ):
                raise EndTurn(False, "other_action")
            return result

    async def reject(*_: object) -> BuildProject:
        """Forbid application mutation and sandbox execution during live comparison."""
        raise EndTurn(False, "unexpected_mutation")

    def journal_read(candidate: BuildProject, details: dict | None) -> None:
        """Allow read-only progress journaling, never a source change."""
        if candidate != project or details is None:
            raise EndTurn(False, "unexpected_mutation")

    with TemporaryDirectory() as tmp, targeted_requests.set(enabled):
        workspace = CodingWorkspace(profile, "read-only", Path(tmp))
        with patch.object(workspace, "execute", reject):
            try:
                await code_with_tools(
                    Reader(),
                    request,
                    project,
                    profile,
                    workspace,
                    BuildConfig(_env_file=None),
                    Path(tmp) / "journal",
                    reject,
                    reject,
                    journal_read,
                    allowed_tasks={
                        t.task_id: set(t.requirement_ids) for t in project.tasks
                    },
                    protected_paths=frozenset({"tests/test_smoke.py"}),
                )
            except EndTurn as exc:
                return exc.args
    return False, "no_edit"


def summary(runs: list[dict]) -> dict:
    """Keep unreported cache and usage counts unknown."""
    result = {}
    for name in sorted({r["fixture"] for r in runs}):
        for enabled in (False, True):
            sample = [
                r for r in runs if r["fixture"] == name and r["enabled"] == enabled
            ]
            if not sample:
                continue
            calls = [call for row in sample for call in row["calls"]]
            times = [r["wall_ms"] for r in sample]
            result[name + ("_pilot" if enabled else "_control")] = {
                "verified": sum(r["passed"] for r in sample),
                "runs": len(sample),
                "median_ms": median(times),
                "p95_nearest_rank_ms": max(times),
                "http_sends": sum(r["http_sends"] for r in sample),
                "missing_usage": sum(not c["usage_complete"] for c in calls),
                "missing_cache_reports": sum(not c["cache_usage_known"] for c in calls),
                **{
                    key: sum(c[key] for c in calls)
                    if all(c.get(key) is not None for c in calls)
                    else None
                    for key in (
                        "input_tokens",
                        "output_tokens",
                        "cached_input_tokens",
                        "uncached_input_tokens",
                        "provider_total_tokens",
                    )
                },
            }
    return result


async def main(
    path: Path, helper: Path, only_coding: bool = False, only_queries: bool = False
) -> None:
    """Report each completed arm and preserve failures in the comparison."""
    limit = 12 if only_coding else 6 * len(CASES) if only_queries else LIMIT
    workloads = (
        ("coding",)
        if only_coding
        else tuple(CASES)
        if only_queries
        else ("coding", *CASES, "scan")
    )
    gate = TrialProvider(limit)
    data = pages()
    source = AISource(SOURCE, "scan.pdf", "source_document", "application/pdf", data)
    with patch(
        "tests.build_fixture.uuid4", side_effect=(UUID(int=i) for i in range(100, 500))
    ):
        inputs = fixture()
    runs = []
    try:
        for name in workloads:
            for pair in range(3):
                for enabled in (False, True) if pair % 2 == 0 else (True, False):
                    journal = WorkflowObservations()
                    provider = ObservedProvider(gate.target, journal)
                    sends = gate.sends
                    started = perf_counter()
                    try:
                        async with asyncio.timeout(125):
                            if name == "coding":
                                passed, reason = await coding(inputs, enabled, provider)
                            elif name == "scan":
                                cfg = gemini_config.model_copy(
                                    update={
                                        "GEMINI_LOCAL_OCR": enabled,
                                        "GEMINI_LOCAL_OCR_HELPER": helper,
                                    }
                                )
                                response = await _ocr_page(
                                    source, 1, data, provider, cfg
                                )
                                passed, reason = (
                                    response == PROSE,
                                    ("local" if gate.sends == sends else "remote"),
                                )
                            else:
                                passed, reason = await narrow(name, enabled, provider)
                    except Exception as exc:
                        passed, reason = False, type(exc).__name__
                    calls = [
                        {
                            k: r.get(k)
                            for k in (
                                "input_hash",
                                "model",
                                "prompt_version",
                                "thinking_level",
                                "request_bytes",
                                "provider_prompt_bytes",
                                "generation_http_body_bytes",
                                "generation_http_attempts",
                                "input_tokens",
                                "cached_input_tokens",
                                "uncached_input_tokens",
                                "output_tokens",
                                "reasoning_tokens",
                                "provider_total_tokens",
                                "output_validation",
                                "validation_ms",
                                "recovery",
                                "usage_complete",
                                "cache_usage_known",
                                "queue_ms",
                                "provider_ms",
                                "status",
                                "error_code",
                                "build_policy",
                                "build_scope",
                                "build_prepare_ms",
                                "explicit_cache_used",
                            )
                        }
                        for r in journal.rows
                    ]
                    runs.append(
                        dict(
                            fixture=name,
                            pair=pair + 1,
                            enabled=enabled,
                            passed=passed,
                            reason=reason,
                            wall_ms=round((perf_counter() - started) * 1000),
                            http_sends=gate.sends - sends,
                            calls=calls,
                        )
                    )
                    print(
                        name, pair + 1, enabled, passed, reason, gate.sends, flush=True
                    )
                    path.write_text(
                        json.dumps(
                            dict(
                                method=(
                                    "Three alternating pairs, one "
                                    "client, sequential, fresh journals and indexes, "
                                    "no forced provider cache; service- "
                                    "managed cache state unknown. p95 "
                                    "exploratory. Coding stops at the "
                                    "first proposed edit, validated "
                                    "against the known AST. No model "
                                    "code executed."
                                ),
                                limit=limit,
                                sends=gate.sends,
                                scan_sha256=hashlib.sha256(data).hexdigest(),
                                summaries=summary(runs),
                                runs=runs,
                            ),
                            indent=2,
                        )
                        + "\n"
                    )
    finally:
        await gate.target.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--helper", type=Path, required=True)
    workload = parser.add_mutually_exclusive_group()
    workload.add_argument("--coding-only", action="store_true")
    workload.add_argument("--queries-only", action="store_true")
    parser.add_argument("--live", action="store_true", required=True)
    opts = parser.parse_args()
    asyncio.run(main(opts.output, opts.helper, opts.coding_only, opts.queries_only))
