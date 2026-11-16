"""Generate an explicitly unapproved preview from an earlier requirement file.

This opt-in provider smoke test exercises the production prompt and drafting pipeline.
It writes local review artifacts and never changes project stages or approval records.
"""

import argparse
import asyncio
import hashlib
import json
import time
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.agents.runtime.progress import WorkflowProgress
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.preview import render_preview
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.storage.dependencies import get_artifact_storage
from utils.v1.enum import ArtifactClassification


async def main() -> None:
    """Run a local provider smoke test and export its explicitly unapproved result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirement_file", type=Path)
    parser.add_argument("--support", type=Path, action="append", default=[])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--feedback", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    def item(path: Path, kind: str) -> PriorEvidence:
        """Identify a supplied regression input by its path and content checksum."""
        data = path.read_bytes()
        checksum = hashlib.sha256(data).hexdigest()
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
                content=data.decode(),
            ),
        )

    primary = item(args.requirement_file, "requirement_baseline")
    evidence = ApprovedEvidence(
        system_version_id=uuid5(NAMESPACE_URL, primary.checksum_sha256),
        artifact_id=primary.artifact_id,
        object_id=primary.object_id,
        checksum_sha256=primary.checksum_sha256,
        classification=primary.classification,
        fingerprint=primary.checksum_sha256,
        source=primary.source,
        prior=item(args.previous, "prior_html_prototype") if args.previous else None,
        additional=tuple(item(path, path.stem) for path in args.support),
        review_messages=(
            AIMessage(
                role="user",
                text=(
                    "This is a local regression preview of an earlier requirement "
                    "baseline, not a new scope approval. Supplied documents retain "
                    "their recorded authority. No approved field mapping or ER "
                    "artifact was available for this preview; show absent field "
                    "semantics as open decisions and block dependent actions. "
                    "No business sample dataset is supplied. Use honest empty "
                    "tables and fields."
                ),
            ),
        )
        + (
            (AIMessage(role="user", text=args.feedback.read_text()),)
            if args.feedback
            else ()
        ),
    )
    provider = GeminiAIProvider(gemini_config)
    started = time.perf_counter()
    timeline: list[dict] = []

    def progress(value: WorkflowProgress) -> None:
        """Record elapsed generation time without logging credentials or source data."""
        event = {**value, "elapsed_seconds": round(time.perf_counter() - started, 2)}
        timeline.append(event)
        print(json.dumps(event), flush=True)

    try:
        result = await draft_prototype(
            provider,
            evidence,
            progress,
            storage=get_artifact_storage(),
        )
    except Exception as exc:
        failure = {
            "status": "generation_failed",
            "human_approved": False,
            "model": gemini_config.GEMINI_MODEL,
            "prompt_version": gemini_config.GEMINI_PROTOTYPE_PROMPT_VERSION,
            "generation_seconds": round(time.perf_counter() - started, 2),
            "error_code": getattr(exc, "error_code", type(exc).__name__),
            "detail": getattr(exc, "detail", str(exc)),
            "progress_timeline": timeline,
        }
        (args.output / "generation-failure-report.json").write_text(
            json.dumps(failure, indent=2)
        )
        print(getattr(exc, "detail", type(exc).__name__), flush=True)
        raise
    finally:
        await provider.aclose()
    bundle = result.output
    generation_seconds = round(time.perf_counter() - started, 2)
    (args.output / "prototype.json").write_text(bundle.model_dump_json(indent=2))
    (args.output / "index.html").write_text(
        render_preview(
            bundle,
            notice="Earlier requirements regression preview · unapproved · "
            "data-design inputs pending",
        )
    )
    report = {
        "status": "generated_for_review",
        "human_approved": False,
        "screens": len(bundle.plan.screens),
        "format": "connected_application" if bundle.application else "screen_documents",
        "requirements": len(bundle.plan.coverage),
        "model": result.model,
        "input_tokens": result.input_token_count,
        "output_tokens": result.output_token_count,
        "prompt_version": bundle.prompt_version,
        "generation_seconds": generation_seconds,
        "progress_timeline": timeline,
        "limitations": [
            "Historical requirement baseline; current scope is not changed.",
            "Approved mapping/ER inputs were unavailable for this standalone preview.",
            "No supplied business dataset; placeholder/empty states only.",
            "This is a provider smoke test, not lifecycle acceptance.",
        ],
    }
    (args.output / "generation-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
