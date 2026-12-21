"""Generate governed requirement and test-case baselines.

The service selects the fixed generation contract, gathers approved evidence and
validates structured provider output. Rendering and persistence are delegated to focused
collaborators before returning the new baseline.
"""

import hashlib
import json
import logging
from contextlib import suppress
from dataclasses import replace
from traceback import extract_tb
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.evidence_queries import approved_requirement_items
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
    context_has_no_open_items,
    highest_case_number,
    historical_ids,
    merge_case_revision,
    require_acyclic_story_dependencies,
    require_business_views,
    require_case_revision,
    require_no_new_owner_decisions,
    require_revision_identity,
    saved_case_retirements,
    saved_cases,
    scenario_heading_ids,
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
from core.v1.storage.json_cache import read_json, save_json
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import WorkItem
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError

_MAX_GENERATION_ATTEMPTS = 5
logger = logging.getLogger(__name__)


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
            original = None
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
                requirements = await session.execute(
                    approved_requirement_items(
                        evidence.system_version_id, evidence.artifact_id
                    ).with_only_columns(WorkItem.item_key, WorkItem.acceptance_criteria)
                )
                scenarios_by_story = {
                    key: scenario_heading_ids(criteria, key)
                    for key, criteria in requirements
                }
                await session.commit()
                if not scenarios_by_story or not all(scenarios_by_story.values()):
                    raise ConflictError(
                        "The approved requirement baseline needs a declared acceptance "
                        "scenario for each story before test cases can be generated."
                    )
                requirement_ids = set(scenarios_by_story)
                scenario_ids = set().union(*scenarios_by_story.values())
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
                    evidence = replace(
                        evidence,
                        classification=ArtifactClassification.most_restrictive(
                            evidence.classification, original.classification
                        ),
                    )
            prior_case_revision = (
                evidence.prior is not None and requirement_ids is not None
            )
            previous_cases = (
                str(evidence.prior.source.content) if prior_case_revision else ""
            )
            if prior_case_revision:
                retired.update(case_sections(previous_cases))
            prior_cases = saved_cases(previous_cases) if prior_case_revision else {}
            prior_baseline = None
            if prior_cases:
                try:
                    baseline = TestCaseBaselineOutput(
                        cases=list(prior_cases.values()),
                        retirements=saved_case_retirements(previous_cases),
                    )
                    round_trip = RequirementsRenderer.test_cases(
                        baseline,
                        requirement_ids or set(),
                        scenario_ids or set(),
                    )
                    if case_sections(round_trip.markdown) != case_sections(
                        previous_cases
                    ):
                        prior_cases = {}
                    elif (
                        evidence.revalidate_prior
                        and round_trip.markdown == previous_cases
                    ):
                        prior_baseline = baseline
                except ProviderUnavailableError:
                    prior_cases = {}
            high_water = highest_case_number(retired)
            generation_contract = load_agent_prompt(spec.prompt)
            request = AIRequest(
                system_instruction=generation_contract
                + (
                    "\n\n"
                    + render_prompt(
                        "requirements/generation_service_messages",
                        "case_revision_delta",
                    )
                    if prior_cases
                    else ""
                ),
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
                    *evidence.generation_messages,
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
                    *(original.sources if original is not None else ()),
                    *((evidence.prior.source,) if evidence.prior else ()),
                ),
                response_schema=TestCaseRevisionOutput if prior_cases else spec.schema,
                model=gemini_config.GEMINI_MODEL,
                prompt_version=spec.prompt_version,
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
            review_request = replace(request, system_instruction=generation_contract)
            closed_context = requirement_ids is None and context_has_no_open_items(
                (evidence.source,)
            )
            original_messages = request.messages
            review_key = (
                "baseline-review/"
                + hashlib.sha256(
                    json.dumps(
                        [
                            str(conversation_id),
                            str(correlation_id),
                            evidence.fingerprint,
                            str(evidence.prior.object_id) if evidence.prior else None,
                            request.response_schema.__name__,
                            request.system_instruction,
                            request.prompt_version,
                            request.model,
                            request.thinking_level,
                            original.state_hash if original is not None else None,
                            [
                                (message.role, message.text)
                                for message in original_messages
                            ],
                        ]
                    ).encode()
                ).hexdigest()
                + ".json"
            )
            pending = await read_json(
                storage, review_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES
            )
            pending_output = None
            if pending is not None:
                feedback = pending.get("feedback")
                if isinstance(feedback, list) and all(
                    isinstance(note, str) for note in feedback
                ):
                    with suppress(ValidationError, KeyError):
                        pending_output = request.response_schema.model_validate(
                            pending["draft"]
                        )
                    if pending_output is not None:
                        review_request = replace(
                            review_request,
                            messages=(
                                *original_messages,
                                *(
                                    AIMessage(role="user", text=note)
                                    for note in feedback
                                ),
                            ),
                        )
            scoped_feedback = {}
            result = None
            for attempt in range(_MAX_GENERATION_ATTEMPTS):
                try:
                    resumed_output = pending_output if attempt == 0 else None
                    checking_prior = (
                        attempt == 0
                        and resumed_output is None
                        and prior_baseline is not None
                    )
                    saved_output = prior_baseline if checking_prior else resumed_output
                    if saved_output is not None:
                        result = AIResult(
                            output=saved_output,
                            provider="saved-artifact",
                            model="prior-test-baseline"
                            if checking_prior
                            else request.model,
                            input_token_count=0,
                            output_token_count=0,
                            latency_ms=0,
                            response_hash=hashlib.sha256(
                                saved_output.model_dump_json().encode()
                            ).hexdigest(),
                        )
                    elif scoped_feedback:
                        result = await repair_baseline(
                            provider, review_request, result, scoped_feedback
                        )
                    elif evidence.prior is not None or result is not None:
                        result = await provider.generate(request)
                    elif requirement_ids is None:
                        result = await generate_stories(
                            provider, request, progress, storage=storage
                        )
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
                    candidate = (
                        merge_case_revision(prior_cases, result.output)
                        if prior_cases and not checking_prior
                        else result.output
                    )
                    if isinstance(candidate, RequirementsBaselineOutput):
                        require_acyclic_story_dependencies(candidate.requirements)
                    if closed_context:
                        require_no_new_owner_decisions(
                            has_open_questions=bool(candidate.open_questions),
                            stories=candidate.requirements,
                        )
                    rendered = (
                        RequirementsRenderer.requirements(candidate, evidence)
                        if requirement_ids is None
                        else RequirementsRenderer.test_cases(
                            candidate,
                            requirement_ids,
                            scenario_ids or set(),
                        )
                    )
                    if requirement_ids is not None:
                        require_business_views(candidate)
                    if (
                        evidence.prior is None
                        and requirement_ids is not None
                        and candidate.retirements
                    ):
                        error = ProviderUnavailableError("provider_invalid_response")
                        error.detail = "A first test baseline has no retirements."
                        raise error
                    if prior_case_revision and not checking_prior:
                        require_case_revision(
                            previous_cases,
                            rendered.markdown,
                            retired,
                            candidate,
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
                    try:
                        review_result = await review_artifact(
                            provider,
                            case_review,
                            candidate,
                            focus=(
                                render_prompt(
                                    "test_cases/story_case_messages",
                                    "review_independent_behavior",
                                )
                                if requirement_ids is not None
                                else None
                            ),
                            require_candidate_quotes=True,
                            required_coverage_ids=scenario_ids,
                            # Test cases cite approved scenarios, even when supplier
                            # documents use a different requirement numbering scheme.
                            enforce_source_inventory=requirement_ids is None,
                            retry_invalid_response=True,
                            storage=storage,
                        )
                    except ProviderUnavailableError as error:
                        if error.retryable_generation and saved_output is None:
                            try:
                                await save_json(
                                    storage,
                                    review_key,
                                    {
                                        "draft": result.output.model_dump(mode="json"),
                                        "feedback": [
                                            note.text
                                            for note in review_request.messages[
                                                len(original_messages) :
                                            ]
                                        ],
                                    },
                                )
                            except Exception:
                                logger.warning(
                                    "Could not save the draft for review recovery.",
                                    exc_info=True,
                                )
                        raise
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
                        requirement_ids is not None
                        and exc.error_code == "provider_invalid_response"
                    ):
                        frames = extract_tb(exc.__traceback__, limit=-2)
                        logger.warning(
                            "Test case validation rejected candidate: "
                            "correlation_id=%s attempt=%s validator=%s",
                            correlation_id,
                            attempt + 1,
                            "/".join(
                                f"{frame.name}:{frame.lineno}" for frame in frames
                            ),
                        )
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
                            *original_messages,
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
        if pending is not None:
            try:
                await storage.delete(review_key)
            except Exception:
                logger.warning(
                    "Could not remove the completed review draft.", exc_info=True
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
