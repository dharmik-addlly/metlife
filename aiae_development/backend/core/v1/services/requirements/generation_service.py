"""Generate governed requirement and test-case baselines.

The service selects the fixed generation contract, gathers approved evidence and
validates structured provider output. Rendering and persistence are delegated to focused
collaborators before returning the new baseline.
"""

import re
from dataclasses import replace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    review_artifact,
)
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
from core.v1.services.requirements.baseline_contract import (
    highest_case_number,
    historical_ids,
    require_business_views,
    require_case_revision,
    require_revision_identity,
)
from core.v1.services.requirements.case_baseline import case_sections
from core.v1.services.requirements.generation_specs import (
    REQUIREMENTS_SPEC,
    TEST_CASES_SPEC,
    GenerationSpec,
)
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_generation import (
    generate_cases,
    generate_stories,
    repair_baseline,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import WorkItem
from utils.v1.errors import ProviderUnavailableError

_MAX_GENERATION_ATTEMPTS = 5


class RequirementsGenerationService:
    """Coordinate requirements generation business operations."""

    @staticmethod
    async def generate_requirements(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate requirements from the approved inputs."""
        return await RequirementsGenerationService._generate(
            session,
            principal,
            system_id,
            conversation_id,
            provider,
            storage,
            correlation_id,
            REQUIREMENTS_SPEC,
            progress,
        )

    @staticmethod
    async def generate_test_cases(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        *,
        progress: ProgressReporter | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate test cases from the approved inputs."""
        return await RequirementsGenerationService._generate(
            session,
            principal,
            system_id,
            conversation_id,
            provider,
            storage,
            correlation_id,
            TEST_CASES_SPEC,
            progress,
        )

    @staticmethod
    async def _generate(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        spec: GenerationSpec,
        progress: ProgressReporter | None = None,
    ) -> RequirementsArtifactResponse:
        """Generate requirements generation from approved evidence."""
        stage = "requirements" if spec.kind == "requirement_baseline" else "test_cases"
        report_progress(
            progress,
            stage=stage,
            step="preparing_sources",
            message=(
                "Preparing the approved business context"
                if stage == "requirements"
                else "Preparing the approved user stories"
            ),
        )
        evidence = await ArtifactEvidenceService.load(
            session,
            principal,
            system_id,
            conversation_id,
            storage,
            artifact_kind=spec.input_kind,
            output_kind=spec.kind,
            supplemental_kinds=spec.supplemental_input_kinds,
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
                str(item)
                for item in (
                    evidence.artifact_id,
                    *(value.artifact_id for value in evidence.additional),
                )
            ),
            thread_id=str(conversation_id),
            model_name=gemini_config.GEMINI_MODEL,
            prompt_version=spec.prompt_version,
            correlation_id=correlation_id,
        )
        try:
            requirement_ids = None
            scenario_ids = None
            retired: set[str] = set()
            if evidence.prior is not None:
                retired = historical_ids(
                    list(
                        (
                            await session.execute(
                                select(
                                    WorkItem.item_key, WorkItem.acceptance_criteria
                                ).where(
                                    WorkItem.system_version_id
                                    == evidence.system_version_id,
                                    WorkItem.item_type
                                    == (
                                        "requirement"
                                        if spec.kind == "requirement_baseline"
                                        else "test_scenario"
                                    ),
                                )
                            )
                        ).tuples()
                    )
                )
                await session.commit()
            if spec.kind != "requirement_baseline":
                requirement_ids = set(
                    await session.scalars(
                        select(WorkItem.item_key).where(
                            WorkItem.system_version_id == evidence.system_version_id,
                            WorkItem.item_type == "requirement",
                            WorkItem.status == "approved",
                        )
                    )
                )
                await session.commit()
                scenario_ids = set(
                    re.findall(
                        r"\bREQ-[0-9]{3,}-SC-[0-9]{2,}\b", evidence.source.content
                    )
                )
                if not scenario_ids:
                    raise ProviderUnavailableError("provider_invalid_response")
            prior_case_revision = (
                evidence.prior is not None and requirement_ids is not None
            )
            previous_cases = (
                str(evidence.prior.source.content) if prior_case_revision else ""
            )
            if prior_case_revision:
                retired.update(case_sections(previous_cases))
            high_water = highest_case_number(retired)
            request = AIRequest(
                system_instruction=load_agent_prompt(spec.prompt),
                messages=(
                    AIMessage(
                        role="user",
                        text=(
                            render_prompt(
                                "requirements/generation_service_messages",
                                "generate_the_governed",
                                replace=f"{spec.kind.replace('_', ' ')}",
                            )
                        ),
                    ),
                    *evidence.review_messages,
                    *(
                        (
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "requirements/generation_service_messages",
                                    "case_revision_floor",
                                    largest_id=f"TC-{high_water:03d}",
                                ),
                            ),
                        )
                        if prior_case_revision
                        else ()
                    ),
                ),
                sources=(
                    evidence.source,
                    *(item.source for item in evidence.additional),
                    *((evidence.prior.source,) if evidence.prior else ()),
                ),
                response_schema=spec.schema,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=spec.prompt_version,
                max_output_tokens=None,
                thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
            )
            report_progress(
                progress,
                stage=stage,
                step="drafting",
                message=(
                    "Creating detailed user stories and scenarios"
                    if stage == "requirements"
                    else ("Creating evidence-based acceptance test cases")
                ),
            )
            review_request = request
            scoped_feedback = {}
            result = None
            for attempt in range(_MAX_GENERATION_ATTEMPTS):
                try:
                    if scoped_feedback:
                        result = await repair_baseline(
                            provider, review_request, result, scoped_feedback
                        )
                    elif evidence.prior is not None or result is not None:
                        result = await provider.generate(request)
                    elif requirement_ids is None:
                        result = await generate_stories(provider, request, progress)
                    else:
                        result = await generate_cases(
                            provider,
                            request,
                            requirement_ids,
                            scenario_ids or set(),
                            progress,
                        )
                    report_progress(
                        progress,
                        stage=stage,
                        step="checking",
                        message=(
                            "Checking each story for detail and traceability"
                            if stage == "requirements"
                            else "Checking test coverage and traceability"
                        ),
                    )
                    rendered = (
                        RequirementsRenderer.requirements(result.output, evidence)
                        if requirement_ids is None
                        else RequirementsRenderer.test_cases(
                            result.output,
                            requirement_ids,
                            scenario_ids or set(),
                        )
                    )
                    if requirement_ids is not None:
                        require_business_views(result.output)
                    if (
                        evidence.prior is None
                        and requirement_ids is not None
                        and result.output.retirements
                    ):
                        error = ProviderUnavailableError("provider_invalid_response")
                        error.detail = "A first test baseline has no retirements."
                        raise error
                    if prior_case_revision:
                        require_case_revision(
                            previous_cases,
                            rendered.markdown,
                            retired,
                            result.output,
                        )
                    if evidence.prior is not None:
                        require_revision_identity(
                            str(evidence.prior.source.content),
                            rendered.markdown,
                            retired,
                        )
                    case_review = review_request
                    if prior_case_revision:
                        prior_case_source = replace(
                            evidence.prior.source, category="revision_reference"
                        )
                        case_review = replace(
                            review_request,
                            sources=(*review_request.sources, prior_case_source),
                        )
                    review_result = await review_artifact(
                        provider,
                        case_review,
                        result.output,
                        require_candidate_quotes=True,
                        required_coverage_ids=scenario_ids,
                        retry_invalid_response=True,
                    )
                    result = replace(
                        result,
                        input_token_count=(result.input_token_count or 0)
                        + (review_result.input_token_count or 0),
                        output_token_count=(result.output_token_count or 0)
                        + (review_result.output_token_count or 0),
                        cached_input_token_count=(result.cached_input_token_count or 0)
                        + (review_result.cached_input_token_count or 0),
                        latency_ms=result.latency_ms + review_result.latency_ms,
                    )
                    break
                except ProviderUnavailableError as exc:
                    if (
                        exc.error_code != "provider_invalid_response"
                        or attempt == _MAX_GENERATION_ATTEMPTS - 1
                        or isinstance(exc, InvalidReviewResponseError)
                    ):
                        raise
                    scoped_feedback = getattr(exc, "item_reviews", {})
                    if requirement_ids is not None and (
                        evidence.prior is not None
                        or (
                            result is not None
                            and any(
                                len(case.requirement_ids) != 1
                                for case in result.output.cases
                            )
                        )
                    ):
                        scoped_feedback = {}
                    report_progress(
                        progress,
                        stage=stage,
                        step="refining",
                        message=(
                            f"Refining {len(scoped_feedback)} stories after review"
                            if scoped_feedback
                            else "Refining the draft after reviewing its details"
                        ),
                    )
                    request = replace(
                        request,
                        messages=(
                            *request.messages,
                            *(
                                [
                                    AIMessage(
                                        role="assistant",
                                        text=result.output.model_dump_json(),
                                    )
                                ]
                                if result is not None
                                else []
                            ),
                            AIMessage(
                                role="user",
                                text=(
                                    render_prompt(
                                        "requirements/generation_service_messages",
                                        "the_previous_candidate_failed_application_validation_return",
                                        exc_detail=getattr(exc, "detail", ""),
                                    )
                                ),
                            ),
                        ),
                    )
                    review_request = replace(
                        review_request,
                        messages=(
                            *review_request.messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "requirements/generation_service_messages",
                                    "verify_these_prior_findings_against_the_current",
                                    exc_detail=getattr(exc, "detail", ""),
                                ),
                            ),
                        ),
                    )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        try:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message=(
                    "Saving the completed user stories"
                    if stage == "requirements"
                    else "Saving the completed test cases"
                ),
            )
            staged = await GeneratedArtifactService.stage_markdown(
                storage,
                rendered.markdown,
                session=session,
                handle=handle,
            )
        except BaseException as exc:
            await fail_staging(session, handle)
            raise exc
        response = await ArtifactPersistence.persist(
            session,
            principal,
            system_id,
            conversation_id,
            evidence,
            rendered,
            staged,
            storage,
            handle,
            artifact_kind=spec.kind,
            filename=spec.filename,
            gate_key=spec.gate_key,
            approval_roles=spec.roles,
            event_type=spec.event_type,
            correlation_id=correlation_id,
            result=result,
        )
        report_progress(
            progress,
            stage=stage,
            step="completed",
            status="completed",
            message=(
                "The user stories are ready"
                if stage == "requirements"
                else "The test cases are ready"
            ),
        )
        return response
