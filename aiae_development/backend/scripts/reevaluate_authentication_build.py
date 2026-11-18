"""Version the QA audit and repair a saved fixture using the shared Build engine.

This is an assisted regression evaluation, not a cold lifecycle or customer sign-off.
No application implementation is authored by this evaluator.
"""

import argparse
import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.editing import ProjectRepair, apply_repair
from core.v1.services.build.model_generation import check_verification, generate_checked
from core.v1.services.build.reader import BuildReader
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import (
    BuildBundle,
    TaskImplementation,
    VerificationSuite,
)
from core.v1.services.requirements.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from scripts.authentication_evaluation import Evaluation
from utils.v1.enum import ArtifactClassification


async def run(
    source: Path,
    output: Path,
    candidate: Path | None = None,
    feedback: Path | None = None,
    revision: str = "v4",
    proposal: Path | None = None,
    oracle: Path | None = None,
    verification: Path | None = None,
) -> None:
    """Use actual saved lineage, independent QA review, live Gemini and Docker."""
    evaluation = Evaluation(output)
    old = BuildBundle.model_validate_json(
        (candidate or source / "build.json").read_text()
    )
    rows = []
    for item in old.inputs:
        suffix = (
            "json"
            if item.kind
            in {
                "implementation_plan",
                "html_prototype",
                "data_mapping_feasibility",
                "data_flow_design",
                "entity_relationship_design",
            }
            else "md"
        )
        file = source / f"{item.kind}.{suffix}"
        content = file.read_text()
        if hashlib.sha256(content.encode()).hexdigest() != item.checksum_sha256:
            raise ValueError(
                "Saved input bytes differ from approved manifest: " + item.kind
            )
        rows.append(
            PriorEvidence(
                artifact_id=item.artifact_id,
                object_id=item.object_id,
                checksum_sha256=item.checksum_sha256,
                classification=ArtifactClassification.INTERNAL,
                source=AISource(
                    artifact_id=item.artifact_id,
                    display_name=file.name,
                    category=item.kind,
                    media_type="application/json"
                    if suffix == "json"
                    else "text/markdown",
                    content=content,
                ),
            )
        )
    first = rows[0]
    evidence = ApprovedEvidence(
        system_version_id=uuid5(NAMESPACE_URL, "authentication-v6-regression"),
        artifact_id=first.artifact_id,
        object_id=first.object_id,
        checksum_sha256=first.checksum_sha256,
        classification=first.classification,
        source=first.source,
        fingerprint=first.checksum_sha256,
        additional=tuple(rows[1:]),
        prior=None,
        review_messages=(
            AIMessage(
                role="user",
                text="Synthetic application regression evaluation. "
                "Preserve the original "
                "minimal two-screen scope. No customer or human approval is asserted.",
            ),
        ),
    )
    request = initial_request(evidence)
    suite_path = output / f"verification-{revision}.json"
    oracle_source = oracle.read_text() if oracle else None
    feedback_text = ""
    if feedback:
        failed = BuildBundle.model_validate_json(feedback.read_text())
        feedback_text = json.dumps(
            {
                "diagnoses": [d.model_dump() for d in failed.diagnoses],
                "latest_execution_log": failed.checks[-1].log,
            }
        )
    try:
        if suite_path.is_file():
            suite = VerificationSuite.model_validate_json(suite_path.read_text())
        elif verification:
            suite = VerificationSuite.model_validate_json(verification.read_text())
            await check_verification(
                evaluation,
                request,
                suite,
                {c.test_id for c in suite.cases},
                {r for c in suite.cases for r in c.requirement_ids},
                old.runtime,
            )
            save_snapshot(suite_path, suite)
        else:
            suite = old.verification
            carrier = old.project.model_copy(
                update={
                    "files": suite.files,
                    "tasks": [
                        TaskImplementation(
                            task_id="QA-AUDIT",
                            requirement_ids=sorted(
                                {r for c in suite.cases for r in c.requirement_ids}
                            ),
                            paths=[f.path for f in suite.files],
                            explanation="Explicit versioned test-only correction",
                        )
                    ],
                }
            )
            qa_request = replace(
                request,
                system_instruction=load_agent_prompt(AgentPromptName.BUILD_VERIFICATION)
                + "\nThis is an explicitly versioned QA audit. Return ProjectRepair "
                "against the supplied TEST files only. Preserve every original case "
                "identity, name and requirement ownership. Strengthen assertions "
                "against ALL original expected-result clauses. Keep fixtures isolated "
                "and close servers/browsers. Additional executable regressions are "
                "allowed. Independent observed counterexamples: an otherwise valid "
                "token with four exclamation marks appended to its signature was "
                "accepted; a signup password containing an escaped unpaired Unicode "
                "surrogate returned500. Require controlled rejection without "
                "weakening other checks. Do not change application source or scope.",
                response_schema=ProjectRepair,
                sources=tuple(
                    r.source
                    for r in rows
                    if r.source.category
                    in {"requirement_baseline", "test_case_baseline"}
                ),
                messages=(
                    AIMessage(
                        role="user",
                        text="Audit the suite against every original expected result. "
                        "Correct these observed assertion gaps: TC010 must inspect "
                        "actual stored salted hash and independently recompute it, "
                        "then verify persistence after restart; key permissions need "
                        "actual private mode bits, not mode-is-not-None; TC017 must "
                        "exercise both declared viewports, labels, keyboard focus "
                        "and live status rather than only overflow; invalid-session "
                        "UI cleanup must await the actual /me response before checking "
                        "final state. Do not invent internal schema assumptions. "
                        "Current test files and mappings:\n"
                        + suite.model_dump_json()
                        + (
                            "\nActual separately diagnosed QA failure:\n"
                            + feedback_text
                            if feedback_text
                            else ""
                        ),
                    ),
                ),
            )
            cases = {case.test_id for case in suite.cases}
            requirements = {r for case in suite.cases for r in case.requirement_ids}

            def combine(change: ProjectRepair) -> VerificationSuite:
                """Apply a test proposal while preserving original case identities."""
                from core.v1.services.build.schemas import ProjectFile

                files = apply_repair(carrier, change).files
                if oracle_source:
                    files = [
                        *files,
                        ProjectFile(
                            path="tests/test_independent_api.py",
                            content=oracle_source,
                        ),
                    ]
                return suite.model_copy(update={"files": files})

            async def validate(change: ProjectRepair) -> None:
                """Independently review the corrected suite before freezing it."""
                await check_verification(
                    evaluation,
                    qa_request,
                    combine(change),
                    cases,
                    requirements,
                    old.runtime,
                )

            if proposal:
                changes = ProjectRepair.model_validate_json(proposal.read_text())
                await validate(changes)
            else:
                changes = await generate_checked(evaluation, qa_request, validate)
            suite = combine(changes)
            save_snapshot(suite_path, suite)
            (output / "verification-revision.json").write_text(
                json.dumps(
                    {
                        "previous_sha256": hashlib.sha256(
                            old.verification.model_dump_json().encode()
                        ).hexdigest(),
                        "new_sha256": hashlib.sha256(
                            suite.model_dump_json().encode()
                        ).hexdigest(),
                        "baseline_cases_preserved": sorted(cases),
                        "scope": "Explicit QA audit; tests corrected separately "
                        "before application repair",
                        "changes": changes.model_dump(),
                        "reused_model_proposal": str(proposal) if proposal else None,
                    },
                    indent=2,
                )
            )
        settings = BuildConfig(
            AIAE_BUILD_ENABLED=True,
            AIAE_BUILD_ROOT=output / "workspaces",
            AIAE_BUILD_PROFILES=[old.runtime],
            AIAE_BUILD_TIMEOUT_SECONDS=300,
            AIAE_BUILD_REPAIRS=3,
            AIAE_BUILD_VERIFICATION_PROBES=2,
        )
        image = await image_identity(settings, old.runtime.image)
        baseline = await DockerBuildRunner(settings, image, old.runtime).check(
            old.project, suite, output / "before-repair", 0
        )
        save_snapshot(output / "before-repair.json", baseline)
        previous = old.model_copy(
            update={
                "verification": suite,
                "status": "checks_failed",
                "checks": [baseline],
            }
        )
        save_snapshot(output / "previous-candidate.json", previous)
        text = previous.model_dump_json()
        identity = uuid5(
            NAMESPACE_URL, str(output) + hashlib.sha256(text.encode()).hexdigest()
        )
        prior = PriorEvidence(
            artifact_id=identity,
            object_id=identity,
            checksum_sha256=hashlib.sha256(text.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                artifact_id=identity,
                display_name="previous-candidate.json",
                category="build_candidate",
                media_type="application/json",
                content=text,
            ),
        )
        result = await draft_build(
            evaluation, replace(evidence, prior=prior), settings, evaluation.progress
        )
        bundle = result.output
        save_snapshot(output / "build.json", bundle)
        (output / "source.zip").write_bytes(BuildReader.source_zip(bundle))
        (output / "qa.zip").write_bytes(BuildReader.qa_zip(bundle))
        (output / "project").mkdir(exist_ok=True)
        for file in bundle.project.files:
            target = output / "project" / file.path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(file.content)
        (output / "report.json").write_text(
            json.dumps(
                {
                    "scope": "Assisted fixture regression; reused lifecycle inputs; "
                    "shared Build orchestration",
                    "status": bundle.status,
                    "blocking_reason": bundle.blocking_reason,
                    "model_calls": bundle.model_calls,
                    "build_seconds": bundle.latency_ms / 1000,
                    "stage_timings_ms": bundle.stage_timings_ms,
                    "checks": [
                        {
                            "passed": c.passed,
                            "tests_run": c.tests_run,
                            "failures": c.failures,
                            "errors": c.errors,
                        }
                        for c in bundle.checks
                    ],
                    "sensitivity": [
                        {"title": e.title, "detected": e.detected}
                        for e in bundle.verification_experiments
                    ],
                },
                indent=2,
            )
        )
        print("QUALIFICATION", bundle.status, bundle.blocking_reason, flush=True)
    finally:
        await evaluation.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--qa-feedback", type=Path)
    parser.add_argument("--revision", default="v4", choices=["v4", "v5", "v6", "v7"])
    parser.add_argument("--proposal", type=Path)
    parser.add_argument("--oracle", type=Path)
    parser.add_argument("--verification", type=Path)
    args = parser.parse_args()
    asyncio.run(
        run(
            args.source.resolve(),
            args.output.resolve(),
            args.candidate.resolve() if args.candidate else None,
            args.qa_feedback.resolve() if args.qa_feedback else None,
            args.revision,
            args.proposal.resolve() if args.proposal else None,
            args.oracle.resolve() if args.oracle else None,
            args.verification.resolve() if args.verification else None,
        )
    )
