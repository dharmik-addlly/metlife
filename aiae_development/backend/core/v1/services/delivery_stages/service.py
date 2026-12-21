"""Generate new stages through existing evidence, quality review and atomic
storage.

Generation uses approved inputs, independent quality review and atomic artifact
persistence. Uploads follow the same validation and human review boundary
without model rewriting.
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.architecture_profile import (
    acceptance_environment,
    planned_profile,
    profile_instructions,
    record_architecture_profile,
    workspace_architecture_policy,
)
from core.v1.services.delivery_stages.fixture_links import fixture_link_warnings
from core.v1.services.delivery_stages.fixture_repair import (
    format_fixture_feedback,
    include_isolated_fixture_parents,
    reconcile_isolated_fixture_counts,
    restore_explicit_fixture_inputs,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    CaseFixture,
    SyntheticDataset,
)
from core.v1.services.delivery_stages.specs import SPECS
from core.v1.services.delivery_stages.validation import (
    approved_fixture_totals,
    validate_architecture,
    validate_dataset,
    validate_fixture_coverage,
)
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import deliverable_inputs
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.recovery import saved_deliverable
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.case_baseline import (
    case_sections,
    optional_case_holds,
    post_deployment_cases,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from utils.v1.enum import ArtifactClassification


class DeliveryStageService:
    """Reuse the governed generation pipeline for architecture and synthetic data."""

    @staticmethod
    async def generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider | None,
        storage: ArtifactStorage,
        correlation_id: UUID,
        stage: str,
        *,
        progress: ProgressReporter | None = None,
        after_build_approval: bool = False,
        uploaded: SyntheticDataset | None = None,
        before_commit: Callable[[UUID], Awaitable[None]] | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate or import a new immutable exact-input revision, never auto-
        approve.
        """
        started = perf_counter()
        if stage == "final_tests":
            from core.v1.services.build.final_testing import FinalTestingService

            return await FinalTestingService.generate(
                session,
                principal,
                system_id,
                conversation_id,
                storage,
                correlation_id,
                progress=progress,
                after_build_approval=after_build_approval,
            )
        spec = SPECS[stage]
        is_architecture = stage == "architecture"
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                message="Loading approved requirements and data design",
            )
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind="requirement_baseline",
            output_kind=spec.kind,
            supplemental_kinds=deliverable_inputs(spec.kind),
        )
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="inputs",
                status="completed",
                message="Approved requirements and data design loaded",
            )
        if uploaded is None:
            recovered = await saved_deliverable(
                session, system_id, conversation_id, evidence, gate_key=stage
            )
            if recovered is not None:
                return recovered
        prompt_version = "architecture-v13" if is_architecture else "synthetic-data-v13"
        profiles = BuildConfig().AIAE_BUILD_PROFILES if is_architecture else []
        profile = planned_profile(profiles)
        instruction = load_agent_prompt(spec.prompt)
        acceptance_context = ""
        if is_architecture:
            acceptance_context = acceptance_environment(
                profiles, pinned_id=profile.id if profile else None
            )
            instruction = "\n\n".join(
                (instruction, profile_instructions(profile), acceptance_context)
            )
        handle = await ExecutionService.start(
            session,
            system_id=system_id,
            system_version_id=evidence.system_version_id,
            run_type=spec.kind,
            agent_key=spec.prompt.value,
            step_key="generate",
            input_hash=evidence.fingerprint,
            source_selection_text=",".join(
                str(i.artifact_id) for i in (evidence, *evidence.additional)
            ),
            thread_id=str(conversation_id),
            model_name="uploaded-data"
            if uploaded is not None
            else gemini_config.GEMINI_MODEL,
            prompt_version=prompt_version,
            correlation_id=correlation_id,
        )
        approved_inputs = (
            evidence.source,
            *(item.source for item in evidence.additional),
        )
        architecture_sources = approved_inputs
        requirement_ids = (
            set(
                re.findall(
                    r"(?m)^#{1,6}[ \t]+(REQ-[0-9]{3,})(?=[ \t:·]|$)",
                    str(evidence.source.content),
                )
            )
            if is_architecture
            else set()
        )
        generation_inputs = (
            approved_inputs
            if is_architecture
            else tuple(
                source
                for source in approved_inputs
                if source.category
                in {
                    "requirement_baseline",
                    "entity_relationship_design",
                    "test_case_baseline",
                }
            )
        )
        request = AIRequest(
            system_instruction=instruction,
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/service_messages",
                        "create_the_complete_deliverable_from_approved_evidence",
                    ),
                ),
                *evidence.generation_messages,
            ),
            sources=(
                *generation_inputs,
                *((evidence.prior.source,) if evidence.prior else ()),
            ),
            response_schema=spec.schema,
            model=gemini_config.GEMINI_MODEL,
            prompt_version=prompt_version,
            # Dataset generation, repair and review use the model's native capacity.
            thinking_level="high" if is_architecture else "low",
        )
        dataset_review = (
            replace(
                request,
                system_instruction=load_agent_prompt(
                    AgentPromptName.SYNTHETIC_DATA_REVIEWER
                ),
                messages=evidence.decision_messages,
                sources=tuple(
                    source
                    for source in generation_inputs
                    if source.category == "test_case_baseline"
                ),
                prompt_version="synthetic-data-review-v10",
            )
            if not is_architecture and uploaded is None
            else None
        )
        expected_cases: dict[str, str] = {}
        deferred_cases: dict[str, str] = {}
        database_totals = {}
        data_model = None
        fixture_schema = None
        fixture_review_sources: tuple[AISource, ...] = ()
        usage = []

        def validate(output: ArchitectureDesign | SyntheticDataset) -> None:
            """Enforce schema identities and constraints before persisting output."""
            nonlocal fixture_review_sources
            if is_architecture:
                validate_architecture(
                    output,
                    requirement_ids,
                    {
                        str(item.artifact_id): item.content
                        for item in architecture_sources
                        if isinstance(item.content, str)
                    },
                    require_deployment=True,
                )
            else:
                assert data_model is not None
                if uploaded is None:
                    restore_explicit_fixture_inputs(output, expected_cases)
                    reconcile_isolated_fixture_counts(
                        output, expected_cases, database_totals
                    )
                    include_isolated_fixture_parents(output, data_model)
                report = validate_dataset(output, data_model)
                if not report["ok"]:
                    invalid(str(report["errors"][:30]))
                if uploaded is None:
                    validate_fixture_coverage(
                        output, expected_cases, approved_totals=database_totals
                    )
                    assert fixture_schema is not None
                    fixture_review_sources = (fixture_schema,)
                    warnings = fixture_link_warnings(output, data_model)
                    if warnings:
                        report = json.dumps(
                            {"count": len(warnings), "warnings": warnings[:30]}
                        )
                        fixture_review_sources += (
                            AISource(
                                artifact_id=uuid5(NAMESPACE_URL, report),
                                display_name="fixture-link-evidence.json",
                                category="fixture_link_evidence",
                                media_type="application/json",
                                content=report,
                            ),
                        )

        try:
            if is_architecture:
                assert provider is not None
                original = await approved_source_documents(
                    session,
                    principal,
                    system_id,
                    evidence,
                    provider,
                    storage,
                    progress,
                    stage=stage,
                )
                if original is not None:
                    architecture_sources = (*approved_inputs, *original.sources)
                    request = replace(
                        request, sources=(*request.sources, *original.sources)
                    )
                    evidence = replace(
                        evidence,
                        classification=ArtifactClassification.most_restrictive(
                            evidence.classification, original.classification
                        ),
                    )
            else:
                design = next(
                    source
                    for source in approved_inputs
                    if source.category == "entity_relationship_design"
                )
                data_model = EntityRelationshipDesign.model_validate_json(
                    design.content
                )
            if dataset_review is not None:
                assert provider is not None
                original = await approved_source_documents(
                    session,
                    principal,
                    system_id,
                    evidence,
                    provider,
                    storage,
                    progress,
                    stage=stage,
                )
                if original is not None:
                    request = replace(
                        request, sources=(*request.sources, *original.sources)
                    )
                    dataset_review = replace(
                        dataset_review,
                        sources=(*dataset_review.sources, *original.sources),
                    )
                    evidence = replace(
                        evidence,
                        classification=ArtifactClassification.most_restrictive(
                            evidence.classification, original.classification
                        ),
                    )
                baseline = dataset_review.sources[0]
                baseline_text = str(baseline.content)
                try:
                    expected_cases = case_sections(baseline_text)
                except ValueError as error:
                    invalid(str(error))
                deferred_cases = optional_case_holds(
                    baseline_text
                ) | post_deployment_cases(baseline_text)
                if deferred_cases:
                    expected_cases = {
                        test_id: section
                        for test_id, section in expected_cases.items()
                        if test_id not in deferred_cases
                    }
                    fixture_baseline = replace(
                        baseline, content="".join(expected_cases.values())
                    )
                    request = replace(
                        request,
                        sources=tuple(
                            fixture_baseline if source is baseline else source
                            for source in request.sources
                        ),
                    )
                    dataset_review = replace(
                        dataset_review,
                        sources=(fixture_baseline, *dataset_review.sources[1:]),
                    )
                assert data_model is not None
                fixture_schema = replace(
                    design,
                    display_name="approved-fixture-columns.json",
                    category="fixture_storage_schema",
                    content=json.dumps(
                        {
                            "scope": (
                                "These are the approved storage columns for fixture "
                                "tables. Application-generated identities outside "
                                "these columns belong in executable setup."
                            ),
                            "entity_purposes": {
                                e.entity_id: e.purpose for e in data_model.entities
                            },
                            "recovery_records": [
                                r.model_dump() for r in data_model.recovery_records
                            ],
                            "columns": {
                                entity.entity_id: [
                                    field.name for field in entity.fields
                                ]
                                for entity in data_model.entities
                            },
                        }
                    ),
                )
                database_totals = approved_fixture_totals(
                    expected_cases,
                    {entity.entity_id: entity.name for entity in data_model.entities},
                )
                if database_totals:
                    counts = [
                        {
                            "test_id": test_id,
                            "entity_id": check.entity_id,
                            "expected": check.expected,
                            "evidence_quote": check.evidence_quote,
                        }
                        for test_id, checks in database_totals.items()
                        for check in checks
                    ]
                    request = replace(
                        request,
                        messages=(
                            *request.messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "synthetic_test_data/fixture_messages",
                                    "database_totals",
                                    totals=json.dumps(counts, ensure_ascii=False),
                                ),
                            ),
                        ),
                    )
            if uploaded is None:
                output = await reviewed_draft(
                    provider,
                    request,
                    validate,
                    (
                        "\n\n".join(
                            (
                                load_agent_prompt(
                                    AgentPromptName.ARCHITECTURE_REVIEWER
                                ),
                                workspace_architecture_policy(),
                                acceptance_context,
                            )
                        )
                        if is_architecture
                        else ""
                    ),
                    usage,
                    progress,
                    storage,
                    stage=stage,
                    coverage_subjects=(
                        architecture_review_subjects if is_architecture else None
                    ),
                    review_messages=(
                        evidence.generation_messages if is_architecture else None
                    ),
                    review_request=dataset_review,
                    review_sources=(lambda: fixture_review_sources)
                    if fixture_schema is not None
                    else None,
                    required_coverage_ids=requirement_ids
                    if is_architecture
                    else set(expected_cases),
                    recheck_rejected=(
                        lambda detail: (
                            "needs a stored row or a concrete execution input."
                            in detail
                            or "Missing fixture dispositions for " in detail
                        )
                    )
                    if dataset_review is not None
                    else None,
                    reserve_review_repair=dataset_review is not None,
                    format_repair_feedback=format_fixture_feedback
                    if dataset_review is not None
                    else None,
                )
            else:
                output = uploaded
                await run_in_threadpool(validate, output)
            if deferred_cases:
                assert isinstance(output, SyntheticDataset)
                blocked = [
                    CaseFixture(
                        test_id=test_id, rows=[], disposition="blocked", reason=reason
                    )
                    for test_id, reason in sorted(deferred_cases.items())
                ]
                output = output.model_copy(
                    update={"scenario_coverage": [*output.scenario_coverage, *blocked]}
                )
            if is_architecture:
                output = record_architecture_profile(
                    output,
                    profile,
                    approved_model_sources=(
                        source.content
                        for source in approved_inputs
                        if isinstance(source.content, str)
                    ),
                )
            content = output.model_dump_json()
            result = AIResult(
                output=output,
                provider="uploaded" if uploaded else "reviewed-stage",
                model="uploaded-data"
                if uploaded is not None
                else gemini_config.GEMINI_MODEL,
                input_token_count=sum(r.input_token_count or 0 for r in usage),
                output_token_count=sum(r.output_token_count or 0 for r in usage),
                latency_ms=int((perf_counter() - started) * 1000)
                if uploaded is not None
                else sum(r.latency_ms for r in usage),
                response_hash=hashlib.sha256(content.encode()).hexdigest(),
            )
        except BaseException as error:
            await fail_provider(session, handle, error)
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message="Saving the solution design for review",
            )
        try:
            staged = await GeneratedArtifactService.stage_json(
                storage, content, session=session, handle=handle
            )
        except BaseException:
            await fail_staging(session, handle)
            raise
        response = await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            RenderedDeliverable(
                markdown=content,
                work_items=(),
                message_body=stage.replace("_", " ").title() + " ready for review.",
            ),
            staged,
            storage,
            handle,
            artifact_kind=spec.kind,
            filename=spec.kind + ".json",
            gate_key=stage,
            approval_roles=spec.roles,
            event_type=stage + ".created",
            correlation_id=correlation_id,
            result=result,
            media_type="application/json",
            file_extension=".json",
            before_commit=before_commit,
        )
        if is_architecture:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                status="completed",
                message="Solution design saved and ready for review",
            )
        return response


def architecture_review_subjects(output: BaseModel) -> dict[str, tuple[str, str]]:
    """Bind one independent semantic-review row to each node and connection."""
    architecture = ArchitectureDesign.model_validate(output)
    subjects = {}
    for view in architecture.views:
        if view.not_applicable is not None:
            subjects["ARCH-AI-NOT-APPLICABLE"] = (
                "ai.not_applicable.reason",
                view.not_applicable.reason,
            )
        for index, node in enumerate(view.nodes, 1):
            key = f"ARCH-{view.kind.upper()}-NODE-{index:03d}"
            subjects[key] = (
                f"{view.kind}.nodes[{index - 1}].responsibility",
                node.responsibility,
            )
        for index, edge in enumerate(view.edges, 1):
            key = f"ARCH-{view.kind.upper()}-EDGE-{index:03d}"
            subjects[key] = (f"{view.kind}.edges[{index - 1}].label", edge.label)
    return subjects
