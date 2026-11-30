"""Run a live, local authentication lifecycle evaluation; never create approvals."""

import argparse
import asyncio
import json
import re
import shutil
import subprocess
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from pydantic import BaseModel

from config.v1.artifact_storage_config import ArtifactStorageConfig
from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.build import BuildReader
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.final_testing import FinalTestReport
from core.v1.services.build.handover import acceptance_results
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.schemas import BuildBundle
from core.v1.services.build.validation import files_hash
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.source_context_builder import SourceContext, SourceUse
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.generation import (
    _FOCUSED_REVIEW,
    DataDesignGenerationService,
)
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.data_design.specs import SPECS
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.validation import (
    validate_architecture,
    validate_dataset,
)
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.preview import render_preview
from core.v1.services.requirements.evidence_queries import deliverable_inputs
from core.v1.services.requirements.generation_specs import (
    REQUIREMENTS_SPEC,
    TEST_CASES_SPEC,
)
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_generation import (
    generate_cases,
    generate_stories,
)
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from scripts.authentication_evaluation import NOTICE, Evaluation
from utils.v1.enum import ArtifactClassification

DESIGN = (
    "context_package",
    "data_mapping_feasibility",
    "data_flow_design",
    "entity_relationship_design",
    "test_case_baseline",
)


async def run(
    output: Path,
    from_stage: str | None = None,
    *,
    through_stage: str | None = None,
    capture_responses: bool = False,
    runtime_profiles: Path | None = None,
    notice: str = NOTICE,
    identity: str = "authentication-evaluation",
    preview_notice: str = "Local evaluation prototype — simulated authentication",
    data_kind: str | None = None,
) -> None:
    """Use production prompts, validators, drafting engines and actual Docker
    checks.
    """
    evaluation = Evaluation(
        output,
        resume=from_stage is not None,
        capture_responses=capture_responses,
        identity=identity,
        notice=notice,
    )
    draft_storage = LocalArtifactStorage(
        ArtifactStorageConfig(ARTIFACT_STORAGE_ROOT=output / "draft-cache")
    )
    original = evaluation.add(
        "source_requirements", (output / "requirements.md").read_text()
    )
    sources = SourceContext(
        system_version_id=original.artifact_id,
        state_hash=original.checksum_sha256,
        selected_artifact_ids=(original.artifact_id,),
        sources=(original.source,),
        sources_used=(SourceUse(original.artifact_id, original.source.display_name),),
        sources_skipped=(),
        classification=ArtifactClassification.INTERNAL,
        object_identities=(),
    )

    async def context() -> None:
        """Generate clarification, understanding and context with production
        engines.
        """
        request = evaluation.request(
            AgentPromptName.CLARIFICATION,
            ClarificationBatchOutput,
            "clarification-auth-evaluation",
            ["source_requirements"],
        )
        clarification = await evaluation.generate(request)
        evaluation.add(
            "clarifications", clarification.output.model_dump_json(indent=2), "json"
        )
        result, markdown = await UnderstandingService._generate_markdown(
            evaluation, sources, sources, (), (), evaluation.progress
        )
        understanding = evaluation.add("understanding", markdown)
        state = SimpleNamespace(
            artifact=SimpleNamespace(id=understanding.artifact_id),
            message=SimpleNamespace(body=markdown),
            execution=None,
        )
        _, markdown = await ContextPackageService._generate_markdown(
            evaluation, sources, sources, state, (), evaluation.progress
        )
        evaluation.add("context_package", markdown)

    async def requirements() -> None:
        """Derive and review the requirement baseline from exact source evidence."""
        spec = REQUIREMENTS_SPEC
        evidence = evaluation.evidence("context_package", [])
        request = evaluation.request(
            spec.prompt, spec.schema, spec.prompt_version, ["context_package"]
        )
        _, rendered = await evaluation.reviewed(
            request,
            lambda value: RequirementsRenderer.requirements(value, evidence),
            lambda req: generate_stories(evaluation, req, evaluation.progress),
        )
        evaluation.add(spec.kind, rendered.markdown)

    async def data() -> None:
        """Generate all four data-design artifacts with real origin validation."""
        requirement_ids = set(
            re.findall(
                r"\bREQ-\d{3,}\b",
                evaluation.rows["requirement_baseline"].source.content,
            )
        )
        for spec in SPECS.values():
            if data_kind and spec.kind != data_kind:
                continue
            kinds = list(spec.input_kinds)
            request = evaluation.request(
                spec.prompt,
                spec.schema,
                spec.prompt_version,
                [*kinds, "source_requirements"],
            )
            feedback = output / f"{spec.kind}-review-feedback.json"
            if feedback.exists():
                request = replace(
                    request,
                    messages=(
                        *request.messages,
                        AIMessage(role="user", text=feedback.read_text()),
                    ),
                )
            evidence = DataDesignEvidence(
                system_version_id=original.artifact_id,
                classification=ArtifactClassification.INTERNAL,
                fingerprint=original.checksum_sha256,
                inputs=tuple(evaluation.rows[k] for k in kinds),
                raw_context=sources,
                review_messages=(),
                prior=None,
            )

            def validate(
                value: BaseModel,
                request: AIRequest = request,
                spec: object = spec,
                evidence: DataDesignEvidence = evidence,
            ) -> object:
                """Validate references and render a versioned data-design candidate."""
                DataDesignRenderer.reference_ids(value, request.sources)
                return DataDesignGenerationService._render(
                    spec, value, evidence, requirement_ids
                )

            result, _ = await evaluation.reviewed(
                request, validate, focus=_FOCUSED_REVIEW.get(spec.step, "")
            )
            evaluation.add(spec.kind, result.output.model_dump_json(indent=2), "json")
        if data_kind:
            evaluation.stages["data"]["revised_artifact"] = data_kind

    async def architecture() -> None:
        """Generate both architecture views from actual approved-equivalent
        evidence.
        """
        request = evaluation.request(
            AgentPromptName.ARCHITECTURE,
            ArchitectureDesign,
            "architecture-v1",
            ["requirement_baseline", *deliverable_inputs("architecture_design")],
        )
        usage = []
        ids = set(
            re.findall(
                r"\bREQ-\d{3,}\b",
                evaluation.rows["requirement_baseline"].source.content,
            )
        )
        output = await reviewed_draft(
            evaluation,
            request,
            lambda value: validate_architecture(value, ids),
            "Check requirement evidence, architecture connections and boundaries.",
            usage,
            evaluation.progress,
            draft_storage,
            stage="architecture",
        )
        evaluation.add("architecture_design", output.model_dump_json(indent=2), "json")

    async def synthetic_data() -> None:
        """Generate actual ER-constrained rows, rejecting invalid keys and values."""
        feedback = output / "synthetic-data-review-feedback.json"
        request = evaluation.request(
            AgentPromptName.SYNTHETIC_DATA,
            SyntheticDataset,
            "synthetic_data-v1",
            ["requirement_baseline", *deliverable_inputs("synthetic_dataset")],
        )
        if feedback.exists():
            feedback_document = json.loads(feedback.read_text())
            accepted = evaluation.rows.get("synthetic_dataset")
            if accepted is not None:
                # Historical QA must not keep reinstalling an obsolete bad draft.
                # The last accepted rows are only a revision aid; current ER and
                # scenario checks/review still run before accepting any new output.
                feedback_document["prior_candidate"] = json.loads(
                    accepted.source.content
                )
                feedback_document["candidate_status"] = (
                    "Last accepted dataset, not the old rejected draft. Findings "
                    "below are historical checks: verify them against this candidate "
                    "and the current evidence; preserve fixes already present."
                )
            request = replace(
                request,
                messages=(
                    *request.messages,
                    AIMessage(role="user", text=json.dumps(feedback_document)),
                ),
            )
        model = EntityRelationshipDesign.model_validate_json(
            evaluation.rows["entity_relationship_design"].source.content
        )

        def check(value: SyntheticDataset) -> None:
            """Validate generated rows against every approved ER constraint."""
            report = validate_dataset(value, model)
            (output / "dataset-validation.json").write_text(
                json.dumps(report, indent=2)
            )
            if not report["ok"]:
                from core.v1.services.prototype.validation import invalid

                invalid(str(report["errors"][:25]))

        usage = []
        value = await reviewed_draft(
            evaluation,
            request,
            check,
            "Check ER types, keys, scenario coverage and synthetic-only content.",
            usage,
            evaluation.progress,
            draft_storage,
            stage="synthetic_data",
        )
        evaluation.add("synthetic_dataset", value.model_dump_json(indent=2), "json")

    async def cases() -> None:
        """Generate and review test coverage for all original scenarios."""
        spec = TEST_CASES_SPEC
        text = evaluation.rows["requirement_baseline"].source.content
        req_ids = set(re.findall(r"\bREQ-\d{3,}\b", text))
        scenario_ids = set(re.findall(r"\bREQ-\d{3,}-SC-\d{2,}\b", text))
        request = evaluation.request(
            spec.prompt,
            spec.schema,
            spec.prompt_version,
            [spec.input_kind, *spec.supplemental_input_kinds],
        )
        _, rendered = await evaluation.reviewed(
            request,
            lambda value: RequirementsRenderer.test_cases(value, req_ids, scenario_ids),
            lambda req: generate_cases(evaluation, req, req_ids, evaluation.progress),
        )
        evaluation.add(spec.kind, rendered.markdown)

    async def planning() -> None:
        """Generate requirement-linked implementation tasks with exact input
        lineage.
        """
        result = await draft_implementation_plan(
            evaluation,
            evaluation.evidence(
                "requirement_baseline", deliverable_inputs("implementation_plan")
            ),
            evaluation.progress,
            storage=draft_storage,
        )
        evaluation.add(
            "implementation_plan", result.output.model_dump_json(indent=2), "json"
        )

    async def prototype() -> None:
        """Generate and render the connected self-contained simulation prototype."""
        evidence = evaluation.evidence(
            "requirement_baseline", deliverable_inputs("html_prototype")
        )
        review_feedback = output / "prototype-review-feedback.json"
        if review_feedback.exists():
            findings = json.loads(review_feedback.read_text()).get("findings", [])
            if findings:
                evidence = replace(
                    evidence,
                    prior=evaluation.rows.get("html_prototype"),
                    review_messages=(
                        *evidence.review_messages,
                        AIMessage(
                            role="user",
                            text="Resolve these independent local prototype QA "
                            "findings while retaining approved scope: "
                            + json.dumps(findings),
                        ),
                    ),
                )
        feedback = output / "prototype-browser.json"
        browser_errors = (
            json.loads(feedback.read_text()).get("errors", [])
            if feedback.exists()
            else []
        )
        if browser_errors:
            evidence = replace(
                evidence,
                prior=evaluation.rows.get("html_prototype"),
                review_messages=(
                    *evidence.review_messages,
                    AIMessage(
                        role="user",
                        text="Repair the actual sandbox browser errors "
                        "without changing approved scope. Use in-memory navigation. "
                        "Keep simulation clear through concise inline help, not review "
                        "tools or state handlers. Browser errors: "
                        + json.dumps(browser_errors),
                    ),
                ),
            )
        result = await draft_prototype(
            evaluation,
            evidence,
            evaluation.progress,
            storage=draft_storage,
        )
        evaluation.add(
            "html_prototype", result.output.model_dump_json(indent=2), "json"
        )
        (output / "prototype.html").write_text(
            render_preview(
                result.output,
                notice=preview_notice,
            )
        )
        browser = await asyncio.to_thread(
            subprocess.run,
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "-v",
                f"{Path(__file__).resolve().parent}:/scripts:ro",
                "-v",
                f"{output}:/evidence:ro",
                "-v",
                f"{output}:/screenshots",
                "aiae-python-browser:build",
                "python",
                "/scripts/prototype_browser_smoke.py",
                "/evidence/prototype.html",
                "--screenshots",
                "/screenshots",
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        browser_report = (
            browser.stdout
            if browser.stdout.strip().startswith("{")
            else json.dumps({"passed": False, "errors": [browser.stderr[-1000:]]})
        )
        (output / "prototype-browser.json").write_text(browser_report)
        if browser.returncode:
            raise ValueError(
                "Prototype browser smoke failed; inspect prototype-browser.json: "
                + browser.stderr[-500:]
            )

    async def build() -> None:
        """Execute the isolated build engine and export its actual evidence."""
        evidence = evaluation.evidence(
            "requirement_baseline", deliverable_inputs("build_candidate")
        )
        feedback = output / "build-feedback.json"
        if feedback.exists():
            evidence = replace(
                evidence,
                prior=evaluation.rows.get("build"),
                review_messages=(
                    *evidence.review_messages,
                    AIMessage(
                        role="user",
                        text="Repair the previous complete candidate "
                        "using actual independent diagnostics; do not change "
                        "the frozen verification or approved scope:\n"
                        + feedback.read_text(),
                    ),
                ),
            )
        result = await draft_build(
            evaluation,
            evidence,
            BuildConfig(
                AIAE_BUILD_ENABLED=True,
                AIAE_BUILD_ROOT=output / "workspaces",
                AIAE_BUILD_PROFILES_FILE=runtime_profiles
                or (
                    Path(__file__).resolve().parents[1]
                    / "docs/runtime-profiles/react-fastapi.json"
                ),
                AIAE_BUILD_TIMEOUT_SECONDS=300,
                AIAE_BUILD_REPAIRS=3,
            ),
            evaluation.progress,
        )
        bundle = result.output
        evaluation.add("build", bundle.model_dump_json(indent=2), "json")
        (output / "source.zip").write_bytes(BuildReader.source_zip(bundle))
        (output / "qa.zip").write_bytes(BuildReader.qa_zip(bundle))
        project = output / "project"
        if project.exists():
            shutil.rmtree(project)
        project.mkdir()
        for file in bundle.project.files:
            path = project / file.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(file.content)
            path.chmod(0o755 if file.executable else 0o644)
        evaluation.stages["build"].update(
            passed=bundle.status == "checks_passed",
            source_sha256=files_hash(bundle.project.files),
        )
        if bundle.status != "checks_passed":
            raise ValueError(
                bundle.blocking_reason or "Build checks failed; inspect build.json."
            )

    async def final_tests() -> None:
        """Reexecute immutable source and frozen tests without any model repairs."""
        bundle = BuildBundle.model_validate_json((output / "build.json").read_text())
        started = perf_counter()
        settings = BuildConfig(
            AIAE_BUILD_ENABLED=True,
            AIAE_BUILD_TIMEOUT_SECONDS=300,
        )
        runner = DockerBuildRunner(settings, bundle.checks[-1].image_id, bundle.runtime)
        check = await runner.check(
            bundle.project,
            bundle.verification,
            output / "final-regression" / str(len(evaluation.stages)),
            len(evaluation.stages.get("final_tests", {}).get("runs", [])),
        )
        if check.project_sha256 != files_hash(bundle.project.files):
            raise ValueError("Final execution source differs from saved build.")
        if check.verification_sha256 != files_hash(bundle.verification.files):
            raise ValueError("Final execution tests differ from frozen baseline.")
        cases = acceptance_results(bundle.model_copy(update={"checks": [check]}))
        passed = sum(c["automated_result"] == "passed" for c in cases)
        failed = sum(c["automated_result"] == "failed" for c in cases)
        skipped = sum(c["automated_result"] == "skipped" for c in cases)
        report = FinalTestReport(
            build_artifact_id=evaluation.rows["build"].artifact_id,
            source_sha256=check.project_sha256,
            source_kind="local-evaluation-candidate; no production approval",
            merge_sha=None,
            check=check,
            cases=cases,
            passed=check.passed
            and all(
                c["automated_result"] == "passed"
                for c in cases[: len(bundle.verification.cases)]
            ),
            latency_ms=int((perf_counter() - started) * 1000),
            passed_cases=passed,
            failed_cases=failed,
            not_run_cases=len(cases) - passed - failed - skipped,
            skipped_cases=skipped,
            automated_pass_rate=passed / len(cases) if cases else None,
        )
        (output / "final-test-report.json").write_text(report.model_dump_json(indent=2))
        evaluation.stages["final_tests"].update(
            passed_cases=passed, failed_cases=failed, not_run_cases=report.not_run_cases
        )
        if not report.passed:
            raise ValueError(
                "Fresh final regression failed; inspect final-test-report.json."
            )

    try:
        active = from_stage is None
        for name, operation in (
            ("context", context),
            ("requirements", requirements),
            ("data", data),
            ("architecture", architecture),
            ("test_cases", cases),
            ("prototype", prototype),
            ("synthetic_data", synthetic_data),
            ("planning", planning),
            ("build", build),
            ("final_tests", final_tests),
        ):
            active = active or name == from_stage
            if active:
                await evaluation.stage(name, operation)
            if name == through_stage:
                break
    finally:
        await evaluation.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--capture-model-responses",
        action="store_true",
        help="Keep full intermediate outputs for debugging; metrics are always saved.",
    )
    parser.add_argument(
        "--from-stage",
        choices=[
            "data",
            "architecture",
            "test_cases",
            "prototype",
            "synthetic_data",
            "planning",
            "build",
            "final_tests",
        ],
    )
    parser.add_argument(
        "--runtime-profiles",
        type=Path,
        help="Operator-provisioned runtime catalog matching the test brief.",
    )
    parser.add_argument(
        "--through-stage",
        choices=[
            "data",
            "architecture",
            "test_cases",
            "prototype",
            "synthetic_data",
            "planning",
            "build",
            "final_tests",
        ],
        help="Stop after this stage, preserving earlier artifacts for a later resume.",
    )
    args = parser.parse_args()
    stage_order = [
        "data",
        "architecture",
        "test_cases",
        "prototype",
        "synthetic_data",
        "planning",
        "build",
        "final_tests",
    ]
    if (
        args.from_stage
        and args.through_stage
        and stage_order.index(args.through_stage) < stage_order.index(args.from_stage)
    ):
        parser.error("--through-stage must follow --from-stage")
    asyncio.run(
        run(
            args.output.resolve(),
            args.from_stage,
            through_stage=args.through_stage,
            capture_responses=args.capture_model_responses,
            runtime_profiles=args.runtime_profiles,
        )
    )
