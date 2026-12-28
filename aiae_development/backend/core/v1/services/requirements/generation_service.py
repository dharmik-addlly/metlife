"""Generate governed requirement and test-case baselines.

The service selects the fixed generation contract, gathers approved evidence and
validates structured provider output. Rendering and persistence are delegated to focused
collaborators before returning the new baseline.
"""

import hashlib
import json
import logging
import re
from dataclasses import dataclass, replace
from traceback import extract_tb
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    request_digest,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.context.package_revision import saved_package
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.deliverable import PENDING_TEST_DECISIONS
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
    CaseInstructionReview,
    approved_optional_scenarios,
    case_on_hold,
    context_has_no_open_items,
    enforce_case_policy,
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
    case_review_focus,
    case_review_level,
    case_review_scope,
    case_review_sources,
    ensure_case_instructions,
    generate_cases,
    generate_stories,
    group_case_review,
    independent_case_owners,
    patch_review_level,
    repair_baseline,
    repair_case_delta,
    review_case_groups,
)
from core.v1.services.requirements.story_review import (
    review_story_patch,
    story_review_instruction,
    story_review_request,
)
from core.v1.services.requirements.story_revision import revise_stories, saved_stories
from core.v1.services.requirements.story_scope import simple_baseline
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


def _log_case_failure(
    exc: ProviderUnavailableError, correlation_id: UUID, attempt: int
) -> None:
    """Distinguish substantive review findings from invalid executable instructions."""
    if isinstance(exc, QualityReviewError):
        logger.warning(
            "Test case review requested changes: correlation_id=%s attempt=%s "
            "findings=%s failed_coverage=%s failed_decisions=%s scoped_items=%s",
            correlation_id,
            attempt,
            len(exc.review.findings),
            sum(row.status != "covered" for row in exc.review.coverage),
            sum(row.status != "consistent" for row in exc.review.decision_checks),
            sorted(exc.item_reviews),
        )
        return
    frames = extract_tb(exc.__traceback__, limit=-2)
    issues = {
        key: [item.issue for item in review.findings]
        for key, review in getattr(exc, "item_reviews", {}).items()
        if isinstance(review, CaseInstructionReview)
    }
    logger.warning(
        "Test case validation rejected candidate: correlation_id=%s "
        "attempt=%s validator=%s%s",
        correlation_id,
        attempt,
        "/".join(f"{frame.name}:{frame.lineno}" for frame in frames),
        f" instruction_issues={issues}" if issues else "",
    )


def _reusable_test_baseline(
    previous_cases: str,
    prior_cases: dict,
    revalidate_prior: bool,
    requirement_ids: set[str],
    scenario_ids: set[str] | None,
) -> TestCaseBaselineOutput | None:
    """Verify the lossless merge base before deciding whether to skip generation."""
    # Read prior cases against their own links. A newly approved
    # scenario should require an addition, not discard the old draft.
    if not prior_cases:
        raise ConflictError(
            "The saved test cases could not be read safely for patching."
        )
    baseline = TestCaseBaselineOutput(
        cases=list(prior_cases.values()),
        retirements=saved_case_retirements(previous_cases),
    )
    old_owners = {key for case in baseline.cases for key in case.requirement_ids}
    old_scenarios = {key for case in baseline.cases for key in case.scenario_ids}
    round_trip = RequirementsRenderer.test_cases(baseline, old_owners, old_scenarios)
    if case_sections(round_trip.markdown) != case_sections(previous_cases):
        raise ConflictError("Patching this saved version would lose test case content.")
    if (
        revalidate_prior
        and round_trip.markdown == previous_cases
        and old_owners == requirement_ids
        and old_scenarios == scenario_ids
    ):
        return baseline
    return None


def _resume_review(
    request: AIRequest, pending: dict | None
) -> tuple[AIRequest, BaseModel | None]:
    """Restore only a valid pending draft and the findings attached to it."""
    if pending is None:
        return request, None
    feedback = pending.get("feedback")
    if not isinstance(feedback, list) or not all(isinstance(n, str) for n in feedback):
        return request, None
    try:
        draft = request.response_schema.model_validate(pending["draft"])
    except ValidationError, KeyError:
        return request, None
    notes = tuple(AIMessage(role="user", text=note) for note in feedback)
    return replace(request, messages=(*request.messages, *notes)), draft


@dataclass(frozen=True, slots=True)
class _ReviewRoute:
    """Use strict review unless the exact draft qualifies for a narrower prompt."""

    level: Literal["low", "medium", "high"] | None = None
    include_contract: bool = True
    story_instruction: str | None = None
    checkpoint: dict | None = None


def _consequence_checks(
    request: AIRequest, required: set[str] | None
) -> tuple[AIRequest, set[str] | None]:
    """Give the existing review explicit checks for cross-cutting postconditions.

    A single numbered rule can govern several gates. Its first occurrence
    cannot establish that every gate implements the same downstream effect.
    Selection only adds proof obligations. The full evidence remains authoritative.
    """
    contexts = [s.content for s in request.sources if s.category == "context_package"]
    if len(contexts) != 1 or not isinstance(contexts[0], str):
        return request, required
    package = saved_package(contexts[0])
    if not package:
        return request, required
    clauses = {}
    for section in package.sections:
        for statement in section.statements:
            if statement.classification != "supported":
                continue
            text = statement.text
            scope = re.search(r"\b(any|all|every|each)\b", text, re.I)
            transition = re.search(
                r"\b(must|shall|before|after|until|unless|stops?|passes|pass|fails?|denied)\b",
                text,
                re.I,
            )
            recovery = re.search(
                r"\b(interrupted|incomplete|stalled|failed|resume|recovery|paused)\b",
                text,
                re.I,
            ) and re.search(
                r"\b(find|locate|view|inspect|show|see|monitor)\b", text, re.I
            )
            if (scope and transition) or recovery:
                clauses[text] = bool(
                    recovery or re.search(r"\b(must|shall|stops?)\b", text, re.I)
                )
    if not clauses:
        return request, required
    # Bound additional proof rows independently of document length. Never
    # truncate a rule or remove the original Context from the review.
    checks = {}
    budget = 4096
    for text in sorted(clauses, key=clauses.get, reverse=True):
        size = len(text.encode())
        if size <= budget and len(checks) < 12:
            checks[f"CHECK_{len(checks) + 1}"] = text
            budget -= size
    if not checks:
        return request, required
    message = render_prompt(
        "requirements/story_generation_messages",
        "check_consequences",
        checks=json.dumps(checks, ensure_ascii=False),
    )
    return (
        replace(request, messages=(*request.messages, AIMessage("user", message))),
        set(required or ()) | checks.keys(),
    )


def _initial_review(
    request: AIRequest,
    provider: AIProvider,
    candidate: RequirementsBaselineOutput | TestCaseBaselineOutput,
    scenario_ids: set[str] | None,
    *,
    first: bool,
    feedback: bool,
    resumed: dict | None,
) -> _ReviewRoute:
    """Pin the first review to its evidence, contract, provider and candidate."""
    if not first:
        return _ReviewRoute()
    simple = False
    level = instruction = None
    if isinstance(candidate, RequirementsBaselineOutput):
        simple = simple_baseline(request, candidate)
        if (
            not feedback
            and len(candidate.requirements) > 1
            and any(message.decision_records for message in request.messages)
        ):
            instruction = story_review_instruction(single=False)
        if simple:
            level = gemini_config.GEMINI_THINKING_LEVEL
    else:
        level = case_review_level(request, candidate, scenario_ids or set())
    checkpoint = None
    if not feedback and (instruction or level == gemini_config.GEMINI_THINKING_LEVEL):
        draft = candidate.model_dump(mode="json")
        identity = request_digest(
            request,
            provider,
            draft=draft,
            scenarios=sorted(scenario_ids or ()),
            **({"combined": instruction} if instruction else {}),
        )
        checkpoint = {"draft": draft, "first_review_id": identity}
    if resumed is not None and (
        checkpoint is None
        or resumed.get("feedback") != []
        or resumed.get("first_review_id") != checkpoint["first_review_id"]
    ):
        return _ReviewRoute()
    return _ReviewRoute(
        level=level,
        include_contract=not simple and instruction is None,
        story_instruction=instruction,
        checkpoint=checkpoint,
    )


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
                rows = await session.execute(
                    select(WorkItem.item_key, WorkItem.acceptance_criteria).where(
                        WorkItem.system_version_id == evidence.system_version_id,
                        WorkItem.item_type
                        == (
                            "requirement"
                            if spec.kind == "requirement_baseline"
                            else "test_scenario"
                        ),
                    )
                )
                retired = historical_ids([(key, criteria) for key, criteria in rows])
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
            story_base = saved_stories(evidence) if requirement_ids is None else None
            prior_baseline = None if evidence.review_messages else story_base
            if prior_case_revision:
                prior_baseline = _reusable_test_baseline(
                    previous_cases,
                    prior_cases,
                    evidence.revalidate_prior,
                    requirement_ids,
                    scenario_ids,
                )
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
            review_request = replace(
                request,
                system_instruction=generation_contract,
                sources=tuple(
                    s
                    for s in request.sources
                    if story_base is None or s.category != "prior_requirement_baseline"
                ),
            )
            closed_context = requirement_ids is None and context_has_no_open_items(
                (evidence.source,)
            )
            original_messages = request.messages

            def draft_key(*contract: str, per_run: bool = True) -> str:
                """Reuse chunks on retry and keep review feedback run-specific."""
                identity = [
                    str(conversation_id),
                    str(correlation_id) if per_run else None,
                    evidence.fingerprint,
                    str(evidence.prior.object_id) if evidence.prior else None,
                    request.response_schema.__name__,
                    *contract,
                    original.state_hash if original is not None else None,
                    [(message.role, message.text) for message in original_messages],
                ]
                digest = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
                return f"baseline-review/{digest}.json"

            # generate_chunk also hashes the exact request, fallback sources,
            # schema and provider, then validates the saved output on every hit.
            chunk_scope = draft_key("baseline-chunks-v2", per_run=False)
            contract_key = draft_key(
                request.system_instruction,
                request.prompt_version,
                request.model,
                request.thinking_level,
            )
            # A draft is never an approval. Keep the run and approved inputs
            # fixed, then validate recovered cases under the current contract.
            review_key = (
                draft_key("case-draft-v1")
                if requirement_ids is not None
                else contract_key
            )
            pending = await read_json(
                storage, review_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES
            )
            if pending is None and review_key != contract_key:
                # An interrupted worker may have saved the older checkpoint format.
                pending = await read_json(
                    storage, contract_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES
                )
                if pending is not None:
                    review_key = contract_key
            review_request, pending_output = _resume_review(review_request, pending)
            scoped_feedback = {}
            scoped_candidate = None
            review_failure = None
            previous_checklist = scenario_ids
            detail = ""
            result = None
            candidate = None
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
                            model="prior-baseline" if checking_prior else request.model,
                            input_token_count=0,
                            output_token_count=0,
                            latency_ms=0,
                            response_hash=hashlib.sha256(
                                saved_output.model_dump_json().encode()
                            ).hexdigest(),
                        )
                    elif scoped_feedback:
                        # Chunk repair has its own bounded retries. Do not fall
                        # back to a whole-baseline request if they are exhausted.
                        result = None
                        result = await repair_baseline(
                            provider,
                            replace(review_request, messages=original_messages),
                            scoped_candidate,
                            scoped_feedback,
                            storage=storage,
                            checkpoint_scope=chunk_scope,
                            supplemental_ids=frozenset(
                                str(source.artifact_id) for source in original.sources
                            )
                            if original is not None and attempt == 1
                            else frozenset(),
                        )
                    elif (
                        isinstance(candidate, TestCaseBaselineOutput)
                        and not prior_cases
                    ):
                        # Even an unlocated or cross-story finding gets a delta.
                        previous = replace(result, output=candidate)
                        result = None
                        result = await repair_case_delta(
                            provider,
                            replace(review_request, messages=original_messages),
                            previous,
                            detail,
                            storage=storage,
                            checkpoint_scope=chunk_scope,
                        )
                    elif story_base is not None:
                        result = await revise_stories(
                            provider,
                            request,
                            story_base,
                            evidence.generation_messages,
                            detail,
                        )
                    elif evidence.prior is not None:
                        result = await provider.generate(
                            replace(request, recovery=attempt > 0)
                        )
                    elif requirement_ids is None:
                        result = await generate_stories(
                            provider,
                            request,
                            progress,
                            storage=storage,
                            checkpoint_scope=chunk_scope,
                            allow_speculation=(
                                agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
                                and evidence.system_version_id
                                not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
                            ),
                        )
                    else:
                        result = await generate_cases(
                            provider,
                            request,
                            requirement_ids,
                            scenario_ids or set(),
                            progress,
                            storage=storage,
                            checkpoint_scope=chunk_scope,
                        )
                    report_progress(
                        progress,
                        stage=stage,
                        step="checking",
                        message=(
                            "Checking each story for detail and traceability"
                            if stage == "requirements"
                            else "Validating test cases and scenario links"
                        ),
                    )
                    candidate = result.output
                    if prior_cases and isinstance(candidate, TestCaseRevisionOutput):
                        candidate = merge_case_revision(prior_cases, candidate)
                    if isinstance(candidate, TestCaseBaselineOutput) and (
                        attempt > 0 or (prior_cases and not checking_prior)
                    ):
                        # Repair additions before review. Keep the previous comparison
                        # base and save only edits to an approved version.
                        patched = replace(result, output=candidate)
                        result = None
                        result = await ensure_case_instructions(
                            provider,
                            replace(review_request, messages=original_messages),
                            patched,
                            progress,
                            storage=storage,
                            checkpoint_scope=chunk_scope,
                        )
                        candidate = result.output
                    if isinstance(candidate, TestCaseBaselineOutput):
                        candidate = enforce_case_policy(
                            candidate,
                            str(evidence.source.content),
                            scenario_ids or set(),
                        )
                        if prior_cases:
                            result = replace(
                                result,
                                output=TestCaseRevisionOutput(
                                    cases=[
                                        case
                                        for case in candidate.cases
                                        if prior_cases.get(case.case_id) != case
                                    ],
                                    retirements=candidate.retirements,
                                ),
                            )
                        else:
                            result = replace(result, output=candidate)
                    if isinstance(candidate, RequirementsBaselineOutput):
                        # Keep the latest complete baseline for cross-story
                        # feedback, including on the first generation.
                        story_base = candidate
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
                        executable = {
                            key
                            for case in candidate.cases
                            if case.mandatory and not case_on_hold(case)
                            for key in case.scenario_ids
                        }
                        missing = (
                            (scenario_ids or set())
                            - executable
                            - approved_optional_scenarios(str(evidence.source.content))
                        )
                        if missing:
                            rendered = replace(
                                rendered, approval_blocker=PENDING_TEST_DECISIONS
                            )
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
                    route = _initial_review(
                        case_review,
                        provider,
                        candidate,
                        scenario_ids,
                        first=attempt == 0 and evidence.prior is None,
                        feedback=bool(evidence.review_messages),
                        resumed=pending if resumed_output is not None else None,
                    )
                    review_level = route.level
                    if saved_output is None:
                        try:
                            draft = route.checkpoint or {
                                "draft": result.output.model_dump(mode="json")
                            }
                            checkpoint = {
                                **draft,
                                "feedback": [
                                    note.text
                                    for note in review_request.messages[
                                        len(original_messages) :
                                    ]
                                ],
                            }
                            await save_json(storage, review_key, checkpoint)
                            pending = checkpoint
                        except Exception:
                            logger.warning(
                                "Could not save the draft for review recovery.",
                                exc_info=True,
                            )
                    focus = None
                    review_rows = None
                    review_result = None
                    checklist = scenario_ids
                    if isinstance(candidate, TestCaseBaselineOutput):
                        if (
                            review_failure
                            and scoped_candidate is not None
                            and not prior_case_revision
                        ):
                            checklist, guidance = case_review_scope(
                                scoped_candidate.output,
                                candidate,
                                review_failure,
                                scenario_ids or set(),
                                previous_checklist=previous_checklist,
                            )
                            if guidance:
                                review_level = patch_review_level(candidate, checklist)
                                review_rows = {
                                    "cases": {
                                        index
                                        for index, case in enumerate(candidate.cases)
                                        if checklist.intersection(case.scenario_ids)
                                    }
                                }
                                # Keep shared inputs ahead of patch-specific guidance.
                                case_review = replace(
                                    case_review,
                                    messages=(
                                        *case_review.messages,
                                        AIMessage("user", guidance),
                                    ),
                                )
                        report_progress(
                            progress,
                            stage=stage,
                            step="checking",
                            message=(
                                f"Reviewing {len(checklist)} of "
                                f"{len(scenario_ids)} acceptance scenarios"
                            ),
                        )
                        scoped_patch = review_rows is not None
                        if not prior_case_revision and (
                            independent_case_owners(candidate, checklist)
                            if scoped_patch
                            else group_case_review(
                                case_review.sources, candidate, checklist
                            )
                        ):
                            review_result = await review_case_groups(
                                provider,
                                replace(case_review, recovery=attempt > 0),
                                candidate,
                                checklist,
                                storage,
                                scoped_patch=scoped_patch,
                            )
                        else:
                            focus = case_review_focus(candidate, checklist)
                            case_review = replace(
                                case_review,
                                sources=case_review_sources(
                                    case_review.sources, checklist, scenario_ids
                                ),
                            )
                    previous_checklist = checklist
                    if route.story_instruction:
                        case_review = story_review_request(case_review)
                        checklist = {
                            key
                            for message in original_messages
                            for key, _, _ in message.decision_records
                        }
                    elif isinstance(candidate, RequirementsBaselineOutput) and any(
                        message.decision_records for message in original_messages
                    ):
                        focus = render_prompt(
                            "requirements/story_generation_messages",
                            "review_consistency",
                        )
                    if (
                        attempt == 1
                        and isinstance(candidate, RequirementsBaselineOutput)
                        and scoped_candidate is not None
                        and review_failure
                    ):
                        review_result = await review_story_patch(
                            provider,
                            case_review,
                            scoped_candidate.output,
                            candidate,
                            review_failure,
                            storage,
                        )
                    if review_result is None:
                        if isinstance(candidate, RequirementsBaselineOutput):
                            case_review, checklist = _consequence_checks(
                                case_review, checklist
                            )
                        review_result = await review_artifact(
                            provider,
                            replace(case_review, recovery=attempt > 0),
                            candidate,
                            focus=focus,
                            review_instruction=route.story_instruction,
                            include_generation_contract=route.include_contract
                            and review_rows is None,
                            review_rows=review_rows,
                            thinking_level=review_level,
                            require_candidate_quotes=True,
                            required_coverage_ids=checklist,
                            # Test cases cite approved scenarios, even when supplier
                            # documents use a different requirement numbering scheme.
                            enforce_source_inventory=requirement_ids is None,
                            retry_invalid_response=True,
                            resume_coverage=True,
                            storage=storage,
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
                        result is not None
                        and exc.error_code == "provider_invalid_response"
                    ):
                        exc.rejected_candidate_hash = hashlib.sha256(
                            result.output.model_dump_json().encode()
                        ).hexdigest()
                    if (
                        requirement_ids is not None
                        and exc.error_code == "provider_invalid_response"
                    ):
                        _log_case_failure(exc, correlation_id, attempt + 1)
                    if (
                        exc.error_code != "provider_invalid_response"
                        or attempt == _MAX_GENERATION_ATTEMPTS - 1
                        or isinstance(exc, InvalidReviewResponseError)
                        # Each planned story, case group and scoped repair has
                        # already retried locally before propagating a failure.
                        or (
                            result is None
                            and (
                                scoped_feedback
                                or evidence.prior is None
                                or candidate is not None
                            )
                        )
                    ):
                        raise
                    detail = (
                        exc.repair_detail
                        if isinstance(exc, QualityReviewError)
                        else getattr(exc, "detail", "")
                    )
                    review_failure = (
                        exc if isinstance(exc, QualityReviewError) else None
                    )
                    scoped_feedback = getattr(exc, "item_reviews", {})
                    if (
                        (
                            scoped_feedback
                            or (
                                review_failure
                                and isinstance(candidate, TestCaseBaselineOutput)
                            )
                        )
                        and result is not None
                        and candidate is not None
                    ):
                        scoped_candidate = replace(result, output=candidate)
                    else:
                        scoped_feedback = {}
                    report_progress(
                        progress,
                        stage=stage,
                        step="refining",
                        message=(
                            "Patching test cases flagged in review"
                            if requirement_ids is not None
                            else "Refining the items flagged in review"
                            if scoped_feedback
                            else "Refining the draft after reviewing its details"
                        ),
                    )
                    if (
                        story_base is None
                        and not scoped_feedback
                        and (requirement_ids is None or prior_cases)
                    ):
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
                                            exc_detail=detail,
                                        )
                                    ),
                                ),
                            ),
                        )
                    review_request = replace(
                        review_request,
                        messages=(
                            *original_messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "requirements/generation_service_messages",
                                    "verify_these_prior_findings_against_the_current",
                                    exc_detail=detail,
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
