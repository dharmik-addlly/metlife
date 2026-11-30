"""Run live model Build evaluations; synthetic fixtures are not customer approvals."""

import argparse
import asyncio
import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uuid import NAMESPACE_URL, uuid5

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.contracts import AIResult, AISource
from core.v1.services.build import BuildReader
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.schemas import (
    BuildBundle,
    VerificationCase,
    VerificationSuite,
)
from core.v1.services.build.validation import executor_identity, files_hash
from core.v1.services.requirements.evidence_service import PriorEvidence
from scripts.build_evaluation_cases import CASES, oracle_source
from tests.build_fixture import build_evidence


async def evaluate(domain: str, output: Path, resume: bool = False) -> None:
    """Generate and independently check one synthetic domain example."""
    requirements, cases = CASES[domain]
    target = output / domain
    target.mkdir(parents=True, exist_ok=resume)
    prior = (
        BuildBundle.model_validate_json((target / "build.json").read_text())
        if resume
        else None
    )
    evidence = build_evidence(
        requirements, cases, identities=prior.inputs if prior else None
    )
    if prior:
        text = prior.model_dump_json()
        identity = uuid5(NAMESPACE_URL, str(target) + text)
        evidence = replace(
            evidence,
            prior=PriorEvidence(
                artifact_id=identity,
                object_id=identity,
                checksum_sha256=hashlib.sha256(text.encode()).hexdigest(),
                classification=evidence.classification,
                source=AISource(
                    artifact_id=identity,
                    display_name="previous-build.json",
                    category="build_candidate",
                    media_type="application/json",
                    content=text,
                ),
            ),
        )
        backup = target / "before-resume-build.json"
        if not backup.exists():
            backup.write_text(prior.model_dump_json(indent=2))
    settings = BuildConfig(
        AIAE_BUILD_ENABLED=True,
        AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=True,
        AIAE_BUILD_ROOT=(target / "workspaces").resolve(),
    )
    provider = GeminiAIProvider(gemini_config)
    started = perf_counter()
    try:
        reuse_qualified = bool(
            prior
            and prior.status == "checks_passed"
            and prior.checks[-1].passed
            and prior.checks[-1].executor_sha256 == executor_identity()
            and prior.checks[-1].project_sha256 == files_hash(prior.project.files)
        )
        result = (
            AIResult(
                output=prior,
                provider="saved-evaluation",
                model=gemini_config.GEMINI_MODEL,
                input_token_count=0,
                output_token_count=0,
                latency_ms=0,
                response_hash=hashlib.sha256(
                    prior.model_dump_json().encode()
                ).hexdigest(),
            )
            if reuse_qualified
            else await draft_build(
                provider,
                evidence,
                settings,
                lambda update: print(
                    json.dumps({"domain": domain, **update}), flush=True
                ),
            )
        )
        bundle = result.output
        (target / "build.json").write_text(bundle.model_dump_json(indent=2))
        (target / "source.zip").write_bytes(BuildReader.source_zip(bundle))
        (target / "qa.zip").write_bytes(BuildReader.qa_zip(bundle))
        (target / "requirements.md").write_text(evidence.source.content)
        oracle = VerificationSuite(
            contract="Independent evaluator-owned public API checks",
            files=[dict(path="test_oracle.py", content=oracle_source(domain))],
            cases=[
                VerificationCase(
                    test_id=key, requirement_ids=["REQ-001", "REQ-002"], test_name=name
                )
                for key, name in zip(
                    cases,
                    [
                        "test_create",
                        "test_action",
                        "test_blocked",
                        "test_invalid",
                        "test_persistence",
                        "test_ui",
                    ],
                    strict=True,
                )
            ],
        )
        runner = DockerBuildRunner(settings, await image_identity(settings))
        folder = target / "independent"
        index = (
            max(
                (
                    int(p.name.removeprefix("attempt-"))
                    for p in folder.glob("attempt-*")
                    if p.name.removeprefix("attempt-").isdigit()
                ),
                default=-1,
            )
            + 1
        )
        check = await runner.check(bundle.project, oracle, folder, index)
        (target / "independent-check.json").write_text(check.model_dump_json(indent=2))
        report = {
            "domain": domain,
            "resumed_candidate": resume,
            "qualified_candidate_reused": reuse_qualified,
            "new_model_calls": 0 if reuse_qualified else bundle.model_calls,
            "build_latency_seconds": bundle.latency_ms / 1000,
            "fixture_type": "synthetic, not original Japan UAT",
            "generation_status": bundle.status,
            "first_attempt_passed": bundle.checks[0].passed,
            "repair_attempts": len(bundle.checks) - 1,
            "model_calls": bundle.model_calls,
            "independent_passed": check.passed,
            "independent_baseline_cases": len(oracle.cases),
            "executed_tests_including_developer": check.tests_run,
            "prompt_version": bundle.prompt_version,
            "code_review_ready": bool(bundle.reviews)
            and bundle.reviews[-1].assessment.verdict == "ready",
            "files": len(bundle.project.files),
            "tasks": len(bundle.project.tasks),
            "latency_seconds": round(perf_counter() - started, 2),
            "input_tokens": result.input_token_count,
            "output_tokens": result.output_token_count,
            "limitations": bundle.project.limitations,
        }
        (target / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report), flush=True)
    except Exception as error:
        (target / "failure.json").write_text(
            json.dumps({"type": type(error).__name__, "error": str(error)})
        )
        raise
    finally:
        await provider.aclose()


async def main() -> None:
    """Parse the selected cases and store all real evaluation evidence."""
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--domain", choices=["consent", "inventory", "all"], default="all"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    for domain in CASES if args.domain == "all" else [args.domain]:
        await evaluate(domain, args.output.resolve(), args.resume)


if __name__ == "__main__":
    asyncio.run(main())
