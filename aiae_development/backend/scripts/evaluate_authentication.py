"""Run a live, local authentication lifecycle evaluation; never create approvals."""

import argparse
import asyncio
import json
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from pydantic import BaseModel

from config.v1.artifact_storage_config import ArtifactStorageConfig
from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.build import BuildReader
from core.v1.services.build.drafting import draft_build
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.source_context_builder import SourceContext, SourceUse
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.generation import DataDesignGenerationService
from core.v1.services.data_design.rendering import DataDesignRenderer
from core.v1.services.data_design.specs import SPECS
from core.v1.services.planning.drafting import draft_implementation_plan
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.preview import render_preview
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
from scripts.authentication_evaluation import Evaluation
from utils.v1.enum import ArtifactClassification

DESIGN = (
    "context_package",
    "data_mapping_feasibility",
    "data_flow_design",
    "entity_relationship_design",
    "test_case_baseline",
)


async def run(
    output: Path, from_stage: str | None = None, *, capture_responses: bool = False
) -> None:
    """Use production prompts, validators, drafting engines and actual Docker checks."""
    evaluation = Evaluation(
        output, resume=from_stage is not None, capture_responses=capture_responses
    )
    draft_storage = LocalArtifactStorage(
        ArtifactStorageConfig(LOCAL_ARTIFACT_STORAGE_ROOT=output / "draft-cache")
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
        """Generate clarification, understanding and context with production engines."""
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
            kinds = list(spec.input_kinds)
            request = evaluation.request(
                spec.prompt,
                spec.schema,
                spec.prompt_version,
                [*kinds, "source_requirements"],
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

            result, _ = await evaluation.reviewed(request, validate)
            evaluation.add(spec.kind, result.output.model_dump_json(indent=2), "json")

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
        """Generate requirement-linked implementation tasks with exact input lineage."""
        result = await draft_implementation_plan(
            evaluation,
            evaluation.evidence("requirement_baseline", DESIGN),
            evaluation.progress,
            storage=draft_storage,
        )
        evaluation.add(
            "implementation_plan", result.output.model_dump_json(indent=2), "json"
        )

    async def prototype() -> None:
        """Generate and render the connected self-contained simulation prototype."""
        evidence = evaluation.evidence(
            "requirement_baseline", (*DESIGN, "implementation_plan")
        )
        feedback = output / "prototype-browser.json"
        if feedback.exists():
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
                        + json.dumps(json.loads(feedback.read_text())["errors"]),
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
                notice="Local evaluation prototype — simulated authentication",
            )
        )

    async def build() -> None:
        """Execute the isolated build engine and export its actual evidence."""
        evidence = evaluation.evidence(
            "requirement_baseline", (*DESIGN, "implementation_plan", "html_prototype")
        )
        feedback = output / "build-feedback.json"
        if feedback.exists():
            evidence = replace(
                evidence,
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
                AIAE_BUILD_PROFILES_FILE=Path(__file__).resolve().parents[1]
                / "docs/runtime-profiles/python-browser.json",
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
        project.mkdir(exist_ok=True)
        for file in bundle.project.files:
            path = project / file.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(file.content)
            path.chmod(0o755 if file.executable else 0o644)

    try:
        active = from_stage is None
        for name, operation in (
            ("context", context),
            ("requirements", requirements),
            ("data", data),
            ("test_cases", cases),
            ("planning", planning),
            ("prototype", prototype),
            ("build", build),
        ):
            active = active or name == from_stage
            if active:
                await evaluation.stage(name, operation)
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
        "--from-stage", choices=["data", "test_cases", "planning", "prototype", "build"]
    )
    args = parser.parse_args()
    asyncio.run(
        run(
            args.output.resolve(),
            args.from_stage,
            capture_responses=args.capture_model_responses,
        )
    )
