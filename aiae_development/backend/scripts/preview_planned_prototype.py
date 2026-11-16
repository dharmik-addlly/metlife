"""Exercise task planning and optional HTML generation on unapproved local fixtures.

This provider smoke test does not record human approvals or change project stages.
Production planning/prototyping must use the governed API and its exact-version gates.
"""

import argparse
import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.preview import render_preview
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.storage.dependencies import get_artifact_storage
from utils.v1.enum import ArtifactClassification


class FixtureTraceProvider:
    """Record every local fixture attempt for diagnosis without altering generation."""

    def __init__(self, provider: GeminiAIProvider, directory: Path) -> None:
        """Attach an output directory to the local fixture provider trace."""
        self.provider = provider
        self.directory = directory
        self.calls: list[dict] = []

    async def generate(self, request: AIRequest) -> AIResult:
        """Save successful structured attempts, including candidates later rejected."""
        index = len(self.calls) + 1
        self.calls.append(
            {
                "schema": request.response_schema.__name__,
                "status": "running",
                "model": request.model,
                "prompt_version": request.prompt_version,
            }
        )
        try:
            result = await self.provider.generate(request)
            self.directory.mkdir(parents=True, exist_ok=True)
            (
                self.directory / f"{index:02}-{request.response_schema.__name__}.json"
            ).write_text(result.output.model_dump_json(indent=2))
            self.calls[index - 1].update(
                status="returned",
                latency_ms=result.latency_ms,
                input_tokens=result.input_token_count,
                output_tokens=result.output_token_count,
            )
            return result
        except Exception:
            self.calls[index - 1]["status"] = "failed"
            raise

    async def aclose(self) -> None:
        """Close the underlying Gemini client after the local fixture evaluation."""
        await self.provider.aclose()


def source(path: Path, kind: str) -> PriorEvidence:
    """Identify exact local fixture bytes without implying formal approval."""
    content = path.read_text()
    checksum = hashlib.sha256(content.encode()).hexdigest()
    identifier = uuid5(NAMESPACE_URL, str(path.resolve()) + checksum)
    return PriorEvidence(
        artifact_id=identifier,
        object_id=identifier,
        checksum_sha256=checksum,
        classification=ArtifactClassification.INTERNAL,
        source=AISource(
            artifact_id=identifier,
            display_name=path.name,
            category=kind,
            media_type="text/markdown",
            content=content,
        ),
    )


async def main() -> None:
    """Generate reviewed fixture tasks and optionally check their prototype context."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=Path)
    parser.add_argument("--test-cases", type=Path, required=True)
    parser.add_argument("--support", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prototype", action="store_true")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--record-attempts", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    primary = source(args.requirements, "requirement_baseline")
    evidence = ApprovedEvidence(
        system_version_id=uuid5(NAMESPACE_URL, primary.checksum_sha256),
        artifact_id=primary.artifact_id,
        object_id=primary.object_id,
        checksum_sha256=primary.checksum_sha256,
        classification=primary.classification,
        fingerprint=primary.checksum_sha256,
        source=primary.source,
        prior=None,
        additional=(
            source(args.test_cases, "test_case_baseline"),
            *(source(p, p.stem) for p in args.support),
        ),
        review_messages=(
            AIMessage(
                role="user",
                text="Unapproved synthetic local fixture, not current project scope. "
                + (
                    "Use supplied support artifacts with their stated statuses; "
                    "they are local evaluation evidence, not project approvals. "
                    if args.support
                    else "No business dataset or approved mapping/ER is supplied. "
                    "Preserve Mapping pending. "
                )
                + "Safe memory-only draft operations explicitly "
                "required by the fixture are permitted; do not invent real "
                "persistence, policy, integration or approvals.",
            ),
        ),
    )
    provider = GeminiAIProvider(gemini_config)
    if args.record_attempts:
        provider = FixtureTraceProvider(provider, args.output / "attempts")
    storage = None if args.no_cache else get_artifact_storage()
    report = {
        "status": "running",
        "human_approved": False,
        "model": gemini_config.GEMINI_MODEL,
        "draft_cache_enabled": not args.no_cache,
        "planning_prompt": gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION,
        "prototype_prompt": gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
    }
    progress_events = []
    started = perf_counter()
    try:
        plan_result = await draft_implementation_plan(
            provider, evidence, progress_events.append, storage=storage
        )
        plan = plan_result.output
        plan_file = args.output / "implementation_plan.json"
        plan_file.write_text(plan.model_dump_json(indent=2))
        report.update(
            planning_seconds=round(perf_counter() - started, 2),
            requirements=len(plan.plan.coverage),
            tasks=len(plan.plan.tasks),
            source_criteria=sum(len(t.source_criteria) for t in plan.plan.tasks),
            obligation_entries=len(plan.obligations),
            obligation_outcomes=sum(
                len(item.acceptance_criteria) for item in plan.obligations
            ),
            tasks_per_requirement={
                c.requirement_id: len(c.task_ids) for c in plan.plan.coverage
            },
        )
        print(json.dumps(report), flush=True)
        if args.prototype:
            plan_input = source(plan_file, "implementation_plan")
            before_prototype = perf_counter()
            result = await draft_prototype(
                provider,
                replace(evidence, additional=(*evidence.additional, plan_input)),
                progress_events.append,
                storage=storage,
            )
            bundle = result.output
            (args.output / "prototype.json").write_text(
                bundle.model_dump_json(indent=2)
            )
            (args.output / "index.html").write_text(
                render_preview(
                    bundle,
                    notice="Unapproved local planning/prototype fixture; "
                    "no lifecycle approvals recorded",
                )
            )
            report.update(
                prototype_seconds=round(perf_counter() - before_prototype, 2),
                screens=len(bundle.plan.screens),
                screen_task_links={
                    s.screen_id: s.task_ids for s in bundle.plan.screens
                },
            )
        report["status"] = "generated_for_local_review"
    except Exception as exc:
        report.update(status="failed", error=getattr(exc, "detail", type(exc).__name__))
        raise
    finally:
        report["total_seconds"] = round(perf_counter() - started, 2)
        if args.record_attempts:
            report["provider_calls"] = provider.calls
        report["refinements"] = [
            e for e in progress_events if e.get("step") == "refining"
        ]
        (args.output / "generation-report.json").write_text(
            json.dumps(report, indent=2)
        )
        await provider.aclose()
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
