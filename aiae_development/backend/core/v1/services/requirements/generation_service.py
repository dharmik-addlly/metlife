"""Generate governed requirement and test-case baselines.

The service selects the fixed generation contract, gathers approved evidence and
validates structured provider output. Rendering and persistence are delegated to focused
collaborators before returning the new baseline.
"""

import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from functools import partial
from time import perf_counter
from traceback import extract_tb
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.prompts import load_agent_prompt, render_prompt
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    reported_total,
    request_digest,
    single_revision_target,
)
from core.v1.services.agents.runtime.evidence_scope import (
    RequestEvidenceSelection,
    bind_evidence_selection,
    compact_context_citations,
)
from core.v1.services.agents.runtime.preparation import (
    take_prepared_requirements,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    _group_item_findings,
    check_source_inventory,
    review_artifact,
    source_need_inventory,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    CoverageCheck,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.context.context_records import ContextRecord, read_context_record
from core.v1.services.context.package_review import ContextChange
from core.v1.services.context.package_revision import saved_package
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.deliverable import (
    PENDING_TEST_DECISIONS,
    RenderedDeliverable,
)
from core.v1.services.lifecycle.evidence_queries import (
    approved_requirement_items,
    review_comments,
)
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
    review_note,
)
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
    public_review_findings,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.services.lifecycle.review_draft import (
    RECHECK_REQUIREMENTS,
    REQUIREMENTS_REVIEW_PENDING,
    ReviewDraft,
    review_metadata,
)
from core.v1.services.requirements.baseline_contract import (
    CaseInstructionReview,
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
from core.v1.services.requirements.case_coverage import assess_test_coverage
from core.v1.services.requirements.case_revision import (
    case_review_binding,
    prior_cases_verified,
    record_case_review,
)
from core.v1.services.requirements.generation_specs import (
    REQUIREMENTS_SPEC,
    TEST_CASES_SPEC,
    GenerationSpec,
)
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_coverage import (
    EarlyDomainReviews,
    case_fields,
    review_domains,
    verify_worksheet_review,
)
from core.v1.services.requirements.story_generation import (
    EarlyCaseReviews,
    case_patch_feedback,
    case_review_focus,
    case_review_level,
    case_review_scope,
    case_review_sources,
    compact_story_feedback,
    detail_patch_targets,
    ensure_case_instructions,
    generate_cases,
    generate_stories,
    group_case_review,
    independent_case_owners,
    owner_case_review_scope,
    patch_review_level,
    repair_baseline,
    repair_case_delta,
    review_case_groups,
    review_story_consistency,
)
from core.v1.services.requirements.story_review import (
    StoryCorrections,
    review_story_patch,
    story_corrections,
    story_review_instruction,
    story_review_request,
)
from core.v1.services.requirements.story_revision import revise_stories, saved_stories
from core.v1.services.requirements.story_scope import package_decisions, simple_baseline
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import Artifact, Conversation, Execution, Message, WorkItem
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError

_MAX_GENERATION_ATTEMPTS = 5
_MAX_BASELINE_REPAIRS = 2
_LARGE_SCENARIO_COUNT = 24
_REQUIREMENTS_REVIEW_CONTRACT = "requirements-review-v5"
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


def _restored_review(
    pending: dict | None, candidate: BaseModel | None, key: str
) -> AIResult | None:
    """Resume publication only for an exact, fully reviewed Requirements snapshot."""
    if (
        isinstance(candidate, RequirementsBaselineOutput)
        and pending
        and pending.get("verified") is True
        and pending.get("key") == key
        and pending.get("digest") == _checkpoint_digest(pending)
    ):
        return AIResult(
            candidate, "reviewed-cache", "saved-artifact", 0, 0, 0, pending["digest"]
        )
    return None


def _checkpoint_digest(pending: dict) -> str:
    """Bind the candidate, evidence allocation and feedback to one snapshot."""
    payload = {key: value for key, value in pending.items() if key != "digest"}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class _ReviewRoute:
    """Use strict review unless the exact draft qualifies for a narrower prompt."""

    level: Literal["low", "medium", "high"] | None = None
    include_contract: bool = True
    story_instruction: str | None = None
    checkpoint: dict | None = None


def _fixed_story_inputs(messages: tuple[AIMessage, ...]) -> bool:
    """Only the baseline request and uniquely identified formal replies qualify."""
    if not messages or messages[0].decision_records:
        return False
    seen = set()
    for message in messages[1:]:
        if message.role != "user" or not message.decision_records:
            return False
        for key, question, answer in message.decision_records:
            try:
                if (
                    key in seen
                    or str(UUID(key)) != key
                    or not question.strip()
                    or not answer.strip()
                ):
                    return False
            except ValueError:
                return False
            seen.add(key)
    return True


def _initial_story_inputs(
    messages: tuple[AIMessage, ...], notes: tuple[AIMessage, ...]
) -> bool:
    """Keep initial review notes in both gates, outside formal answer routing."""
    if not notes:
        return _fixed_story_inputs(messages)
    if (
        len(messages) <= len(notes)
        or messages[-len(notes) :] != notes
        or any(
            n.role != "user" or n.decision_records or not n.text.strip() for n in notes
        )
    ):
        return False
    formal = messages[: -len(notes)]
    return len(formal) > 1 and _fixed_story_inputs(formal)


def _reviewed_change(record: ContextRecord, markdown: str) -> bool:
    """Require a clean audit, an actual edited statement and its exact citation."""
    owner, review = record.owner_review, record.review
    if (
        not owner
        or not review
        or review.findings
        or any(check.status != "covered" for check in review.coverage)
        or any(check.status != "consistent" for check in review.decision_checks)
    ):
        return False
    reference = f"Conversation note | {owner.feedback_id}"
    register = markdown.partition("\n## Source register\n")[2].splitlines()
    if (
        sum(
            bool(
                re.fullmatch(
                    rf"- Project note: (?:\[source \d+\] )?\[{re.escape(reference)}\]",
                    line,
                )
            )
            for line in register
        )
        != 1
    ):
        return False
    package = saved_package(markdown)
    if package is None:
        return False
    edits = {
        f"/sections/{i}/statements/{j}/text": statement
        for i, section in enumerate(package.sections)
        for j, statement in enumerate(section.statements)
    }
    paths = set(owner.changed_paths)
    if (
        len(paths) != len(owner.changed_paths)
        or not paths <= edits.keys()
        or not any(
            str(owner.feedback_id) in edits[path].source_references for path in paths
        )
    ):
        return False
    assignments = ContextChange(owner.changed_paths, owner.removed).proof_paths()
    verified = set()
    for check in review.coverage:
        match = COVERAGE_ID.match(check.evidence)
        if not match or not re.fullmatch(r"CONTEXT-CHANGE(?:-\d+)?", match[1]):
            continue
        key = match[1]
        if key not in assignments or key in verified:
            return False
        path = assignments[key]
        if (
            check.candidate_location != path
            or not check.candidate_quote
            or check.candidate_quote not in edits[path].text
        ):
            return False
        verified.add(key)
    return verified == assignments.keys()


async def _legacy_note_matches(
    session: AsyncSession,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
    feedback_id: UUID,
) -> bool:
    """Older Context records have only an ID. Recheck the original input digest."""
    from core.v1.services.context.context_approval_service import ContextApprovalService

    message = await session.get(Message, feedback_id, populate_existing=True)
    if (
        not message
        or message.conversation_id != conversation_id
        or review_note(message, None) != evidence.review_messages[0]
    ):
        return False
    conversation = await session.get(Conversation, conversation_id)
    artifact = await session.get(Artifact, evidence.artifact_id)
    if (
        not conversation
        or not artifact
        or conversation.system_version_id != evidence.system_version_id
        or artifact.system_id != conversation.system_id
        or artifact.introduced_in_version_id != evidence.system_version_id
    ):
        return False
    try:
        await ContextApprovalService.require_fresh_evidence(
            session, conversation.system_id, conversation, artifact, at_generation=True
        )
    except ConflictError:
        return False
    return True


async def initial_requirements_inputs(
    session: AsyncSession,
    storage: ArtifactStorage,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
) -> ApprovedEvidence:
    """Deduplicate an audited Context edit only in the initial generation view."""
    source = evidence.source
    if (
        evidence.prior is not None
        or len(evidence.review_messages) != 1
        or source.category != "context_package"
        or source.artifact_id != evidence.artifact_id
        or not isinstance(source.content, str)
        or hashlib.sha256(source.content.encode()).hexdigest()
        != evidence.checksum_sha256
    ):
        return evidence
    note = evidence.review_messages[0]
    if note != AIMessage("user", note.text):
        return evidence
    record = await read_context_record(storage, evidence.artifact_id, source.content)
    if (
        not record
        or not record.owner_review
        or not _reviewed_change(record, source.content)
    ):
        return evidence
    owner = record.owner_review
    if owner.review_message_sha256 is not None:
        if (
            hashlib.sha256(note.text.encode()).hexdigest()
            != owner.review_message_sha256
        ):
            return evidence
    else:
        matches = await _legacy_note_matches(
            session, conversation_id, evidence, owner.feedback_id
        )
        await session.commit()
        if not matches:
            return evidence
    return replace(evidence, review_messages=())


async def _approved_rule_index(
    storage: ArtifactStorage, evidence: ApprovedEvidence, initial: bool
) -> tuple[tuple[int, str, int], ...]:
    """Read verified rule coordinates only for the exact initial Context artifact."""
    source = evidence.source
    if (
        not initial
        or evidence.prior is not None
        or not isinstance(source.content, str)
        or source.artifact_id != evidence.artifact_id
    ):
        return ()
    record = await read_context_record(storage, evidence.artifact_id, source.content)
    if record is None:
        return ()
    return tuple((row.id, row.heading, row.line) for row in record.rules)


def _consequence_checks(
    request: AIRequest, required: set[str] | None, *, retained: set[str] | None = None
) -> tuple[AIRequest, set[str] | None]:
    """Ask the reviewer about every supported clause, in any language.

    Reference the original lines in place on long documents. Each statement
    owns its own verdict, even when neighbouring rules cite the same field.
    """
    contexts = [s for s in request.sources if s.category == "context_package"]
    if len(contexts) != 1 or not isinstance(contexts[0].content, str):
        return request, required
    source = compact_context_citations(contexts[0])
    if request.context_rules:
        lines = source.content.splitlines()
        statements = [
            lines[number - 1]
            for _, _, number in request.context_rules
            if lines[number - 1].startswith("- **Supported:** ")
        ]
    else:
        package = saved_package(source.content)
        if not package:
            return request, required
        statements = [
            row.text
            for section in package.sections
            for row in section.statements
            if row.classification == "supported"
        ]
    if not statements:
        return request, required
    keys = set(required or ())
    number = 0

    def next_key() -> str:
        """Allocate a checklist ID distinct from existing obligations."""
        nonlocal number
        number += 1
        while f"CHECK_{number}" in keys:
            number += 1
        key = f"CHECK_{number}"
        keys.add(key)
        return key

    if len(statements) <= 12 and sum(len(t.encode()) for t in statements) <= 4096:
        checks = {next_key(): text for text in dict.fromkeys(statements)}
    else:
        lines = source.content.splitlines(keepends=True)
        indexes = [
            i for i, line in enumerate(lines) if line.startswith("- **Supported:** ")
        ]
        if len(indexes) != len(statements):
            return request, required
        for index in indexes:
            key = next_key()
            fields = case_fields(lines[index])
            if fields:
                # Keep the original row intact and bind each cell in order.
                # A routing result alone cannot prove another cell's outcome.
                labels = [f"{key}_{i}" for i in range(1, len(fields) + 1)]
                keys.update(labels)
                if not retained or not set(labels) <= retained:
                    lines[index] = (
                        lines[index].rstrip("\r\n") + " [" + ",".join(labels) + "]\n"
                    )
            if not retained or key not in retained:
                lines[index] = lines[index].rstrip("\r\n") + f" [{key}]\n"
        labelled = replace(source, content="".join(lines), cacheable=False)
        # Keep remaining cacheable sources ahead of the mutated source so the
        # Gemini explicit prefix cache isn't truncated to zero.
        others = [s for s in request.sources if s is not contexts[0]]
        request = replace(
            request,
            sources=(
                *(s for s in others if s.cacheable),
                labelled,
                *(s for s in others if not s.cacheable),
            ),
        )
        checks = {}
    if retained:
        keys.difference_update(retained)
        checks = {key: text for key, text in checks.items() if key not in retained}
    message = render_prompt(
        "requirements/story_generation_messages",
        "check_consequences",
        checks=json.dumps(checks, ensure_ascii=False) if checks else "",
    )
    return (
        replace(request, messages=(*request.messages, AIMessage("user", message))),
        keys,
    )


def _early_domains(
    early: EarlyCaseReviews | None,
    provider: AIProvider,
    request: AIRequest,
    storage: ArtifactStorage,
    eligible: bool,
) -> None:
    """Use the first-pass reviewer and the approved checklist for completed groups."""
    if not early or not eligible:
        return
    limit = getattr(provider, "concurrency_limit", 8)
    if (
        gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 4
        or not isinstance(limit, int)
        or limit < 4
    ):
        return
    answers = {
        key for message in request.messages for key, _, _ in message.decision_records
    }
    labelled, required = _consequence_checks(story_review_request(request), answers)
    if not required or len(required) < 64:
        return
    review = partial(
        review_artifact,
        provider,
        focus=None,
        include_generation_contract=False,
        parallel_story_check=True,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        require_candidate_quotes=True,
        retry_invalid_response=True,
        resume_coverage=True,
        storage=storage,
    )
    early.domains = EarlyDomainReviews(
        review, replace(labelled, recovery_task="story-coverage"), required
    )


async def _review_checklist(
    review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: BaseModel,
    checklist: set[str] | None,
    owners: tuple[tuple[int, str], ...],
    initial: AIRequest | None,
    failure: QualityReviewError | None,
    before: AIResult | None,
    early: EarlyDomainReviews | None = None,
) -> AIResult:
    """Keep the same evidence partition on recovery, including full fallback."""
    if isinstance(candidate, RequirementsBaselineOutput) and owners:
        return await review_domains(
            review,
            request,
            candidate,
            checklist or set(),
            owners,
            previous=(initial, failure.review) if initial and failure else None,
            early=early,
            before=before.output
            if before and isinstance(before.output, RequirementsBaselineOutput)
            else None,
        )
    return await review(request, candidate)


def _parallel_challenge(
    candidate: BaseModel,
    messages: tuple[AIMessage, ...],
    closed: bool,
    source_count: int,
    eligible: bool,
    notes: tuple[AIMessage, ...] = (),
) -> bool:
    """Reserve a separate counterexample pass for large or settled baselines."""
    if (
        not eligible
        or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY < 2
        or not isinstance(candidate, RequirementsBaselineOutput)
        or len(candidate.requirements) < 3
    ):
        return False
    return _large_story_set(candidate) or (
        closed
        and source_count == 1
        and any(m.decision_records for m in messages)
        and _initial_story_inputs(messages, notes)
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
        if not feedback and len(candidate.requirements) > 1:
            instruction = story_review_instruction(single=False)
        if simple:
            level = gemini_config.GEMINI_DESIGN_THINKING_LEVEL
    else:
        level = case_review_level(request, candidate, scenario_ids or set())
    checkpoint = None
    if not feedback and (instruction or level == request.thinking_level):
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
        include_contract=False
        if isinstance(candidate, TestCaseBaselineOutput)
        else not simple and instruction is None,
        story_instruction=instruction,
        checkpoint=checkpoint,
    )


def _case_patch_checkpoint(
    request: AIRequest,
    provider: AIProvider,
    candidate: TestCaseBaselineOutput,
    scenarios: set[str],
    checklist: set[str],
    guidance: str,
    owner_feedback: dict[str, list[str]] | None = None,
) -> dict:
    """Bind the validated patch scope to the exact draft, inputs and review rules."""
    scope = {
        "draft": candidate.model_dump(mode="json"),
        "checklist": sorted(checklist),
        "guidance": guidance,
    }
    if owner_feedback:
        scope["owner_feedback"] = owner_feedback
    return {
        **scope,
        "patch_review_id": request_digest(
            request,
            provider,
            contract="case-patch-review-v1",
            scenarios=sorted(scenarios),
            model=gemini_config.GEMINI_REVIEW_MODEL,
            level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            standard=artifact_review_prompt("TestCaseBaselineOutput"),
            evidence=load_agent_prompt("evidence_contract"),
            local=render_prompt("test_cases/story_case_messages", "story_case_review"),
            shared=render_prompt(
                "test_cases/story_case_messages", "cross_story_review"
            ),
            **scope,
        ),
    }


def _resume_case_patch(
    request: AIRequest,
    provider: AIProvider,
    candidate: TestCaseBaselineOutput,
    scenarios: set[str],
    pending: dict | None,
) -> tuple[set[str], str]:
    """Restore only the work still due. A resumed patch must pass its review."""
    if not pending or not pending.get("patch_review_id"):
        return scenarios, ""
    ids = pending.get("checklist")
    guidance = pending.get("guidance")
    if (
        not isinstance(ids, list)
        or not all(isinstance(key, str) for key in ids)
        or not isinstance(guidance, str)
        or not guidance
        or not set(ids) < scenarios
        or not ids
    ):
        return scenarios, ""
    checklist = set(ids)
    feedback = pending.get("owner_feedback")
    if feedback is not None and (
        not isinstance(feedback, dict)
        or feedback.keys() != {key.partition("-SC-")[0] for key in checklist}
        or any(
            not isinstance(notes, list)
            or len(notes) != 2
            or not all(isinstance(note, str) and note for note in notes)
            for notes in feedback.values()
        )
    ):
        return scenarios, ""
    expected = _case_patch_checkpoint(
        request, provider, candidate, scenarios, checklist, guidance, feedback
    )
    if pending["patch_review_id"] != expected["patch_review_id"]:
        return scenarios, ""
    return checklist, guidance


def _case_patch_route(
    route: _ReviewRoute,
    request: AIRequest,
    provider: AIProvider,
    candidate: TestCaseBaselineOutput,
    scenarios: set[str],
    *,
    resumed: dict | None,
    previous: AIResult | None,
    failure: QualityReviewError | None,
    previous_checklist: set[str] | None,
) -> tuple[_ReviewRoute, set[str], str]:
    """Recover or establish the same review scope before persisting a patch."""
    if resumed is not None:
        ids, guidance = _resume_case_patch(
            request, provider, candidate, scenarios, resumed
        )
        if guidance:
            route = replace(route, checkpoint=resumed)
        return route, ids, guidance
    if failure is None or previous is None:
        return route, scenarios, ""
    ids, guidance = case_review_scope(
        previous.output,
        candidate,
        failure,
        scenarios,
        previous_checklist=previous_checklist,
    )
    if guidance:
        # Keep small patches in one call. Parallel checks pay off once the
        # affected scenarios exceed the routine review budget.
        feedback = {}
        if len(ids) > 16 and not any(m.decision_records for m in request.messages):
            feedback = case_patch_feedback(previous.output, candidate, failure, ids)
        checkpoint = _case_patch_checkpoint(
            request, provider, candidate, scenarios, ids, guidance, feedback
        )
        route = replace(route, checkpoint=checkpoint)
    return route, ids, guidance


def _corrected_review_route(
    route: _ReviewRoute,
    candidate: BaseModel,
    evidence: ApprovedEvidence,
    failure: QualityReviewError | None,
    owners: tuple[tuple[int, str], ...],
) -> _ReviewRoute:
    """Preserve story review routing across repair and checkpoint recovery."""
    if (
        (failure or owners)
        and evidence.prior is None
        and (not evidence.review_messages or owners)
        and isinstance(candidate, RequirementsBaselineOutput)
        and len(candidate.requirements) > 1
    ):
        return _ReviewRoute(
            include_contract=False,
            story_instruction=story_review_instruction(single=False),
            checkpoint=route.checkpoint,
        )
    return route


def _baseline_review_route(
    review_request: AIRequest,
    provider: AIProvider,
    candidate: RequirementsBaselineOutput | TestCaseBaselineOutput,
    evidence: ApprovedEvidence,
    scenario_ids: set[str] | None,
    *,
    first: bool,
    feedback: bool,
    resumed: dict | None,
    prior_case_revision: bool,
    prior_review: dict,
    review_failure: QualityReviewError | None,
    rule_owners: tuple[tuple[int, str], ...],
    scoped_candidate: AIResult | None,
    previous_checklist: set[str] | None,
    owner_base: TestCaseBaselineOutput | None,
    owner_target: str | None,
) -> tuple[
    AIRequest,
    _ReviewRoute,
    Literal["low", "medium", "high"] | None,
    set[str] | None,
    str,
]:
    """Choose the evidence and independent review for this baseline attempt."""
    case_review = review_request
    if prior_case_revision:
        prior_case_source = replace(
            evidence.prior.source, category="revision_reference"
        )
        case_review = replace(
            review_request,
            sources=tuple(
                prior_case_source if s.category == "prior_test_case_baseline" else s
                for s in review_request.sources
            ),
        )
    route = _initial_review(
        case_review,
        provider,
        candidate,
        scenario_ids,
        first=first,
        feedback=feedback,
        resumed=resumed,
    )
    review_level = route.level
    route = _corrected_review_route(
        route, candidate, evidence, review_failure, rule_owners
    )
    if prior_review and len(candidate.requirements) > 1:
        route = replace(
            route,
            include_contract=False,
            story_instruction=story_review_instruction(single=False),
        )
    checklist = scenario_ids
    guidance = ""
    if isinstance(candidate, TestCaseBaselineOutput) and not prior_case_revision:
        route, checklist, guidance = _case_patch_route(
            route,
            case_review,
            provider,
            candidate,
            scenario_ids or set(),
            resumed=resumed,
            previous=scoped_candidate,
            failure=review_failure,
            previous_checklist=previous_checklist,
        )
    if isinstance(candidate, TestCaseBaselineOutput) and owner_base is not None:
        checklist, guidance = owner_case_review_scope(
            owner_base, candidate, owner_target, scenario_ids or set()
        )
    return case_review, route, review_level, checklist, guidance


def _large_story_set(candidate: RequirementsBaselineOutput) -> bool:
    """Identify baselines that benefit from bounded scenario review groups."""
    return (
        sum(len(s.acceptance_scenarios) for s in candidate.requirements)
        > _LARGE_SCENARIO_COUNT
    )


def _story_progress(feedback: dict, *, checking: bool) -> str:
    """Describe the specific requirement owners currently under repair or review."""
    ids = sorted(key for key in feedback if re.fullmatch(r"REQ-\d{3,6}", key))
    if ids:
        action = "Rechecking" if checking else "Correcting"
        target = ", ".join(ids) if len(ids) <= 4 else f"{len(ids)} stories"
        return f"{action} {target} against the approved context"
    return (
        "Checking each story for detail and traceability"
        if checking
        else "Refining the items flagged in review"
    )


def _stop_story_repairs(
    error: ProviderUnavailableError,
    previous: QualityReviewError | None,
    attempt: int,
    reviewing_stories: bool,
    *,
    large_baseline: bool = False,
    candidate: RequirementsBaselineOutput | None = None,
) -> bool:
    """Bound semantic repairs independently of transport and format retries."""
    if not reviewing_stories or not isinstance(error, QualityReviewError):
        return False
    # A differently worded prompt cannot fix an unchanged rejected field.
    repeated = (
        previous is not None
        and bool(error.review.findings)
        and bool(getattr(error, "rejected_candidate_hash", None))
        and getattr(previous, "rejected_candidate_hash", None)
        == error.rejected_candidate_hash
        and error.unresolved.defect_anchors() == previous.unresolved.defect_anchors()
    )
    # On a large baseline, reserve a second repair for a localized example
    # after coverage passed. A changed rule needs another full consistency pass.
    broad_recheck = (
        large_baseline
        and attempt >= 1
        and (
            not getattr(error, "verified_primary", None)
            or not error.item_reviews
            or any(
                f.severity == "blocker" or "/acceptance_scenarios/" not in f.location
                for f in error.review.findings
            )
        )
    )
    if (
        broad_recheck
        and candidate is not None
        and getattr(error, "verified_primary", None)
    ):
        # A reviewer can point to a valid rule to explain a missing example.
        # Only a fully bound scenario patch may use the last automatic pass.
        targets = detail_patch_targets(candidate, error.item_reviews)
        if (
            targets
            and set(targets.values()) == set(error.item_reviews)
            and all(path.endswith("/acceptance_scenarios") for path in targets)
            and all(f.severity != "blocker" for f in error.review.findings)
        ):
            broad_recheck = False
    if repeated or broad_recheck or attempt >= _MAX_BASELINE_REPAIRS:
        error.retry_stopped = True
        return True
    return False


def _can_keep_review_draft(error: ProviderUnavailableError, *, resumed: bool) -> bool:
    """Allow one durable recovery of a transient review outage before handoff."""
    if error.error_code not in {
        "provider_invalid_response",
        "provider_output_truncated",
        "provider_timeout",
        "provider_unavailable",
        "provider_rate_limit",
        "provider_quota",
    }:
        return False
    claim = current_claim.get()
    return not error.retryable_generation or resumed or bool(claim and claim[2] > 1)


def _held_requirements(
    result: AIResult,
    error: ProviderUnavailableError,
    usage: list[AIResult],
    started: float,
) -> ReviewDraft:
    """Expose only stories that passed local checks. Never cache these as verified."""
    findings = (
        public_review_findings(error) if isinstance(error, QualityReviewError) else []
    )
    stories = result.output.requirements
    for finding in findings:
        pointer = re.fullmatch(
            r"/requirements/(\d{1,6})/acceptance_scenarios/(\d{1,6})(?:/\w+)?",
            finding["location"],
        )
        if pointer and int(pointer[1]) < len(stories):
            story = stories[int(pointer[1])]
            index = int(pointer[2])
            if story.requirement_id == finding["item_key"] and index < len(
                story.acceptance_scenarios
            ):
                finding["scenario_id"] = story.acceptance_scenarios[index].scenario_id
    # A later repair can fail before producing a usable edit. Its predecessor's
    # review may already be in the aggregate of rejected attempts.
    measured = {
        id(row): row for row in (result, *usage, *getattr(error, "usage", ()))
    }.values()
    return ReviewDraft.from_result(
        replace(
            result,
            input_token_count=reported_total(row.input_token_count for row in measured),
            output_token_count=reported_total(
                row.output_token_count for row in measured
            ),
            cached_input_token_count=reported_total(
                row.cached_input_token_count for row in measured
            ),
            latency_ms=round((perf_counter() - started) * 1000),
        ),
        findings,
    )


async def _pending_review(
    storage: ArtifactStorage, review_key: str, contract_key: str
) -> tuple[str, dict | None]:
    """Recover a run-specific checkpoint, including the previous key format."""
    pending = await read_json(storage, review_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
    if pending is None and review_key != contract_key:
        # An interrupted worker may have saved the older checkpoint format.
        pending = await read_json(
            storage, contract_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES
        )
        if pending is not None:
            review_key = contract_key
    return review_key, pending


def _story_review_identity(
    request: AIRequest, provider: AIProvider, **scope: object
) -> str:
    """Invalidate working and published checkpoints when either review changes."""
    return request_digest(
        request,
        provider,
        **scope,
        contract=_REQUIREMENTS_REVIEW_CONTRACT,
        review_model=gemini_config.GEMINI_REVIEW_MODEL,
        review_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        review_prompt=story_review_instruction(single=False),
        coverage_prompt=render_prompt(
            "requirements/story_generation_messages", "review_domain"
        ),
        challenge_prompt=render_prompt(
            "requirements/story_generation_messages", "challenge_scenarios"
        ),
    )


async def _restore_checkpoint(
    storage: ArtifactStorage,
    key: str,
    contract_key: str,
    chunk_scope: str,
    request: AIRequest,
    provider: AIProvider,
    *,
    evidence: ApprovedEvidence,
) -> tuple[str, dict | None, AIRequest, BaseModel | None]:
    """Join private and foreground work only for identical approved inputs."""
    portable = (
        request.response_schema is RequirementsBaselineOutput and not evidence.prior
    )
    if portable:
        identity = _story_review_identity(request, provider, scope=chunk_scope)
        key = f"baseline-review/{identity}.json"
    target = key
    key, pending = await _pending_review(storage, key, contract_key)
    if (
        portable
        and pending
        and key != contract_key
        and (pending.get("key") != key or not pending.get("digest"))
    ):
        pending = None
    if (
        pending
        and "digest" in pending
        and pending["digest"] != _checkpoint_digest(pending)
    ):
        # A modified working copy needs a fresh, strict review.
        pending = {"draft": pending.get("draft"), "feedback": pending.get("feedback")}
    restored, draft = _resume_review(request, pending)
    if (
        portable
        and draft is not None
        and key != target
        and pending.get("rejection")
        and pending.get("key") == key
        and pending.get("digest") == _checkpoint_digest(pending)
    ):
        # Older workflows used a run-specific key for a reviewed Context.
        # The next write must use the full input identity across retries.
        key = target
        pending = {**pending, "key": key}
        pending["digest"] = _checkpoint_digest(pending)
    return key, pending, restored, draft


async def _save_review(
    storage: ArtifactStorage,
    review_key: str,
    result: AIResult,
    route: _ReviewRoute,
    feedback: tuple[AIMessage, ...],
    pending: dict | None,
    *,
    owners: tuple[tuple[int, str], ...] = (),
    verified: bool = False,
    rejection: QualityReviewError | None = None,
) -> dict | None:
    """Retain the previous checkpoint if staging the current review fails."""
    try:
        draft = route.checkpoint or {"draft": result.output.model_dump(mode="json")}
        checkpoint = {**draft, "feedback": [note.text for note in feedback]}
        if isinstance(result.output, RequirementsBaselineOutput):
            checkpoint.update(owners=owners, verified=verified, key=review_key)
            if rejection and not verified:
                checkpoint["rejection"] = rejection.review.model_dump(mode="json")
                if scope := getattr(rejection, "challenge_scope", None):
                    checkpoint["challenge_scope"] = scope
                primary = getattr(rejection, "verified_primary", None)
                if isinstance(primary, ArtifactQualityReview):
                    checkpoint["verified_primary"] = primary.model_dump(mode="json")
            checkpoint["digest"] = _checkpoint_digest(checkpoint)
        await save_json(storage, review_key, checkpoint)
        return checkpoint
    except Exception:
        logger.warning("Could not save the draft for review recovery.", exc_info=True)
        return pending


def _saved_story_repair(
    pending: dict | None, candidate: BaseModel | None, key: str
) -> tuple[AIResult | None, QualityReviewError | None]:
    """Resume a rejected draft at its latest repair, never as a completed review."""
    if (
        not isinstance(candidate, RequirementsBaselineOutput)
        or not pending
        or pending.get("key") != key
        or pending.get("verified") is not False
        or not pending.get("rejection")
        or pending.get("digest") != _checkpoint_digest(pending)
        or pending.get("draft") != candidate.model_dump(mode="json")
    ):
        return None, None
    try:
        review = ArtifactQualityReview.model_validate(pending["rejection"])
        primary = (
            ArtifactQualityReview.model_validate(pending["verified_primary"])
            if "verified_primary" in pending
            else None
        )
    except ValidationError:
        return None, None
    if not review.findings or review.decision_checks:
        return None, None
    failure = QualityReviewError(review)
    failure.item_reviews = _group_item_findings(review, candidate, [])
    if not failure.item_reviews:
        return None, None
    digest = hashlib.sha256(candidate.model_dump_json().encode()).hexdigest()
    failure.rejected_candidate_hash = digest
    if isinstance(pending.get("challenge_scope"), str):
        failure.challenge_scope = pending["challenge_scope"]
    if primary is not None and not primary.findings and not primary.decision_checks:
        failure.verified_primary = primary
    return AIResult(
        candidate, "saved-artifact", "rejected-draft", 0, 0, 0, digest
    ), failure


def _held_input_identity(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    system_id: UUID,
    conversation_id: UUID,
    rules: tuple[tuple[int, str, int], ...],
) -> str:
    """Bind a published repair to the approved snapshot and both review contracts."""
    request = _baseline_request(
        REQUIREMENTS_SPEC,
        evidence,
        load_agent_prompt(REQUIREMENTS_SPEC.prompt),
        (),
    )
    return _story_review_identity(
        request,
        provider,
        system=str(system_id),
        conversation=str(conversation_id),
        version=str(evidence.system_version_id),
        checksum=evidence.checksum_sha256,
        classification=str(evidence.classification),
        rule_index=rules,
    )


def _preview_selection(
    held: dict | None, evidence: ApprovedEvidence, request: AIRequest
) -> RequestEvidenceSelection | None:
    """Reconstruct the original scope solely to compare a saved review digest."""
    if not held or evidence.source.evidence_index is None:
        return None
    preview_source = replace(evidence.source, evidence_index=None)
    return bind_evidence_selection(
        request,
        (preview_source,),
        decisions=evidence.decision_messages,
        version=evidence.system_version_id,
    ).evidence_selection


async def _published_rejection(
    session: AsyncSession,
    storage: ArtifactStorage,
    evidence: ApprovedEvidence,
    provider: AIProvider,
    system_id: UUID,
    conversation_id: UUID,
) -> tuple[dict | None, tuple[tuple[int, str, int], ...], tuple[AIMessage, ...]]:
    """Restore a private rejection only for the exact published text and inputs."""
    prior = evidence.prior
    key = f"baseline-review/held/{prior.artifact_id}.json"
    try:
        published = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
    except Exception:
        logger.warning("Could not read the published story review.", exc_info=True)
        return None, (), ()
    if (
        not published
        or not isinstance(published.get("checkpoint"), dict)
        or published.get("key") != key
        or published.get("digest") != _checkpoint_digest(published)
        or published.get("published_checksum") != prior.checksum_sha256
        or published.get("approved_object") != str(evidence.object_id)
        or type(published.get("initial_comment_count")) is not int
        or published["initial_comment_count"] < 0
    ):
        return None, (), ()
    # The first Requirements run can include the original brief and Context
    # comments. They still apply when the owner requests only the saved fixes.
    notes = ()
    if count := published["initial_comment_count"]:
        comments = await review_comments(session, conversation_id, limit=count)
        notes = tuple(review_note(message, None) for message in comments)
        await session.commit()
    evidence = replace(evidence, review_messages=notes)
    rules = await _approved_rule_index(storage, replace(evidence, prior=None), True)
    identity = published.get("held_inputs")
    if identity != _held_input_identity(
        evidence, provider, system_id, conversation_id, rules
    ):
        # A prepared draft can precede publication of the derived source index.
        # Match the original contract exactly, then review with the current index.
        preview = replace(
            evidence, source=replace(evidence.source, evidence_index=None)
        )
        if identity != _held_input_identity(
            preview, provider, system_id, conversation_id, ()
        ):
            return None, (), ()
    pending = published["checkpoint"]
    if (
        not isinstance(pending.get("key"), str)
        or not isinstance(pending.get("feedback"), list)
        or not all(isinstance(note, str) for note in pending["feedback"])
    ):
        return None, (), ()
    try:
        candidate = RequirementsBaselineOutput.model_validate(pending.get("draft"))
        markdown = RequirementsRenderer.requirements(candidate, evidence).markdown
    except ValidationError, ProviderUnavailableError:
        return None, (), ()
    previous, _ = _saved_story_repair(pending, candidate, pending.get("key"))
    if previous is None or markdown != prior.source.content:
        return None, (), ()
    return pending, rules, notes


async def _retain_rejection(
    storage: ArtifactStorage,
    artifact_id: UUID,
    approved_object: UUID,
    pending: dict,
    markdown: str,
) -> None:
    """Attach the private repair evidence to the immutable saved artifact."""
    key = f"baseline-review/held/{artifact_id}.json"
    published = {
        **pending,
        "key": key,
        "approved_object": str(approved_object),
        "published_checksum": hashlib.sha256(markdown.encode()).hexdigest(),
    }
    published["digest"] = _checkpoint_digest(published)
    try:
        await save_json(storage, key, published)
    except Exception:
        logger.warning("Could not retain the published story review.", exc_info=True)


async def _clear_review(
    storage: ArtifactStorage, review_key: str, pending: dict | None
) -> None:
    """Discard a pending draft only after successful artifact persistence."""
    if pending is not None:
        try:
            await storage.delete(review_key)
        except Exception:
            logger.warning(
                "Could not remove the completed review draft.", exc_info=True
            )


def _render_baseline(
    candidate: RequirementsBaselineOutput | TestCaseBaselineOutput,
    evidence: ApprovedEvidence,
    requirement_ids: set[str] | None,
    scenario_ids: set[str] | None,
    retired: set[str],
    *,
    closed_context: bool,
    prior_case_revision: bool,
    previous_cases: str,
    checking_prior: bool,
) -> RenderedDeliverable:
    """Validate decisions, coverage and revision identity before independent review."""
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
        coverage = assess_test_coverage(
            str(evidence.source.content), scenario_ids or set(), candidate.cases
        )
        rendered = replace(
            rendered,
            test_coverage=coverage,
            approval_blocker=PENDING_TEST_DECISIONS if coverage["blocked"] else None,
        )
    if evidence.prior is None and requirement_ids is not None and candidate.retirements:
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
    return rendered


def _story_repair_targets(
    candidate: BaseModel,
    feedback: dict[str, BaseModel],
    evidence: ApprovedEvidence,
    failure: QualityReviewError | None,
    *,
    followup: bool,
    resuming_held: bool = False,
    sources: tuple[AISource, ...] = (),
) -> dict[str, str] | None:
    """Recompute editable fields against the current candidate on each repair."""
    if (
        not isinstance(candidate, RequirementsBaselineOutput)
        or (evidence.prior is not None and not resuming_held)
        or failure is None
    ):
        return None
    # Feedback carried by the approved Context is part of the initial
    # evidence. It stays in the writer and both checks. Only a revision
    # of an existing Requirements baseline changes the editing contract.
    targets = detail_patch_targets(candidate, feedback, sources=sources)
    if (
        followup
        and len(targets) != 1
        and not all(path.endswith("/acceptance_scenarios") for path in targets)
    ):
        return None
    return targets


async def _check_story_corrections(
    run_review: Callable[..., Awaitable[AIResult]],
    original_review: AIRequest,
    candidate: RequirementsBaselineOutput,
    corrections: StoryCorrections,
    answer_ids: set[str] | None,
    checklist_level: Literal["low", "medium", "high"],
    rejected_usage: list[AIResult],
) -> AIResult | None:
    """Accept only verified field corrections, falling back to a full review."""
    # A changed peer can invalidate a hidden owner even when its cited field
    # remains identical. Bind the whole candidate before reusing any proof.
    if (
        corrections.candidate_hash
        != hashlib.sha256(candidate.model_dump_json().encode()).hexdigest()
    ):
        return None
    # Answers and edits always need fresh proofs. Check the full source inventory
    # locally before omitting exact, independently verified worksheet verdicts.
    focused, pending_ids = _consequence_checks(
        original_review,
        answer_ids,
        retained=set(corrections.retained),
    )
    focused = replace(
        focused,
        recovery=True,
        recovery_task="story-corrections",
        prompt_version=f"{focused.prompt_version}-corrections-v2",
        messages=(*focused.messages, corrections.guidance()),
    )
    visible = corrections.visible
    owners = (
        visible.keys()
        if visible
        else {r.requirement_id for r in candidate.requirements}
    )
    required = set(pending_ids or ()) | corrections.edits.keys() | owners
    inventory = source_need_inventory(focused.sources)
    reuse_inventory = bool(inventory.keys() & corrections.retained.keys())
    if reuse_inventory:
        check_source_inventory(candidate, candidate.model_dump_json(), inventory)
        required.update(inventory.keys() - corrections.retained.keys())
    try:
        reviewed = await run_review(
            focused,
            candidate,
            required_coverage_ids=required,
            review_rows={"requirements": set(visible.values())} if visible else None,
            enforce_source_inventory=not reuse_inventory,
            thinking_level=checklist_level,
        )
    except InvalidReviewResponseError as exc:
        if not exc.recoverable_response:
            raise
        rejected_usage.extend(exc.usage)
        return None
    review_result = corrections.verified(reviewed, required=required)
    if review_result is None:
        rejected_usage.append(reviewed)
    return review_result


async def _primary_story_review(
    fallback: Callable[[], Awaitable[AIResult]],
    corrections: StoryCorrections | None,
    run_review: Callable[..., Awaitable[AIResult]],
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    answer_ids: set[str] | None,
    level: Literal["low", "medium", "high"],
    usage: list[AIResult],
    followup: list[CoverageCheck],
) -> AIResult:
    """Recheck exact changes first and retain proofs for a bounded follow-up."""
    if corrections:
        try:
            result = await _check_story_corrections(
                run_review, request, candidate, corrections, answer_ids, level, usage
            )
        except QualityReviewError as error:
            required = answer_ids or set()
            _, checks = _consequence_checks(request, required)
            followup.extend(
                corrections.followup_proofs(
                    error,
                    candidate,
                    (checks or set()) | set(source_need_inventory(request.sources)),
                )
            )
            raise
        if result is not None:
            return result
    return await fallback()


def _baseline_request(
    spec: GenerationSpec,
    evidence: ApprovedEvidence,
    generation_contract: str,
    documents: tuple[AISource, ...],
    *,
    context_rules: tuple[tuple[int, str, int], ...] = (),
    prior_cases: bool = False,
    prior_case_revision: bool = False,
    high_water: int = 0,
) -> AIRequest:
    """Use the same prompt and evidence for review-time and foreground writers."""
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
            *(
                (*package_decisions(evidence.source), *evidence.review_messages)
                if spec.kind == "requirement_baseline"
                else evidence.generation_messages
            ),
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
        sources=(evidence.source,)
        if spec.kind == "requirement_baseline"
        else (
            evidence.source,
            *(item.source for item in evidence.additional),
            *documents,
            *((evidence.prior.source,) if evidence.prior else ()),
        ),
        response_schema=TestCaseRevisionOutput if prior_cases else spec.schema,
        context_rules=context_rules,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=spec.prompt_version,
        thinking_level=(
            gemini_config.GEMINI_DESIGN_THINKING_LEVEL
            if spec.kind == "requirement_baseline"
            else gemini_config.GEMINI_THINKING_LEVEL
        ),
    )
    return bind_evidence_selection(
        request,
        request.sources,
        decisions=getattr(evidence, "decision_messages", ()),
        version=evidence.system_version_id,
    )


def _first_case_scope(
    evidence: ApprovedEvidence, original: SourceContext | None
) -> str | None:
    """Share first drafts across stage conversations for the exact input snapshot."""
    if (
        not isinstance(evidence, ApprovedEvidence)
        or evidence.prior is not None
        or evidence.review_messages
        or not any(
            item.source.category == "architecture_design"
            for item in evidence.additional
        )
    ):
        return None
    return json.dumps(
        [
            str(evidence.system_version_id),
            [
                (str(item.artifact_id), str(item.object_id), item.checksum_sha256)
                for item in (evidence, *evidence.additional)
            ],
            str(evidence.classification),
            original.state_hash if original else None,
        ]
    )


async def _approved_case_scope(
    session: AsyncSession, evidence: ApprovedEvidence
) -> tuple[set[str], set[str]]:
    """Resolve the approved story and scenario inventories before case drafting."""
    requirements = await session.execute(
        approved_requirement_items(
            evidence.system_version_id, evidence.artifact_id
        ).with_only_columns(WorkItem.item_key, WorkItem.acceptance_criteria)
    )
    scenarios_by_story = {
        key: scenario_heading_ids(criteria, key) for key, criteria in requirements
    }
    await session.commit()
    if not scenarios_by_story or not all(scenarios_by_story.values()):
        raise ConflictError(
            "The approved requirement baseline needs a declared acceptance "
            "scenario for each story before test cases can be generated."
        )
    return set(scenarios_by_story), set().union(*scenarios_by_story.values())


async def _prior_baseline_review(
    session: AsyncSession | None,
    storage: ArtifactStorage,
    evidence: ApprovedEvidence,
    spec: GenerationSpec,
    provider: AIProvider,
    system_id: UUID,
    conversation_id: UUID,
) -> tuple[
    ApprovedEvidence, set[str], dict, dict | None, tuple[tuple[int, str, int], ...]
]:
    """Recover published findings, rule assignments and retired IDs for a revision."""
    retired: set[str] = set()
    prior_review = {}
    held = None
    held_rules = ()
    if evidence.prior is not None:
        if spec.kind == "requirement_baseline":
            prior_review = review_metadata(
                await session.scalar(
                    select(Execution.result_summary).where(
                        Execution.output_artifact_id == evidence.prior.artifact_id,
                        Execution.status == "succeeded",
                    )
                )
            )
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
        if prior_review:
            notes = tuple(
                m
                for m in evidence.review_messages
                if m.text.split("\n", 2)[-1] != RECHECK_REQUIREMENTS
            )
            if (
                not notes
                and len(evidence.review_messages) == 1
                and evidence.review_messages[0]
                == AIMessage("user", evidence.review_messages[0].text)
                and not prior_review["review_incomplete"]
            ):
                held, held_rules, notes = await _published_rejection(
                    session,
                    storage,
                    evidence,
                    provider,
                    system_id,
                    conversation_id,
                )
            if not held and (findings := prior_review["review_findings"]):
                notes += (
                    AIMessage(
                        "user",
                        render_prompt(
                            "requirements/generation_service_messages",
                            "verify_these_prior_findings_against_the_current",
                            exc_detail=json.dumps(findings, ensure_ascii=False),
                        ),
                    ),
                )
            evidence = replace(evidence, review_messages=notes)
    return evidence, retired, prior_review, held, held_rules


async def _apply_case_policy(
    provider: AIProvider,
    result: AIResult,
    prior_cases: dict,
    attempt: int,
    checking_prior: bool,
    review_request: AIRequest,
    original_messages: tuple[AIMessage, ...],
    progress: ProgressReporter | None,
    storage: ArtifactStorage,
    chunk_scope: str,
    evidence: ApprovedEvidence,
    scenario_ids: set[str] | None,
) -> tuple[BaseModel, AIResult]:
    """Validate the case policy and retain the delta against approved cases."""
    candidate = result.output
    if prior_cases and isinstance(candidate, TestCaseRevisionOutput):
        candidate = merge_case_revision(prior_cases, candidate)
    if isinstance(candidate, TestCaseBaselineOutput) and (
        attempt > 0 or (prior_cases and not checking_prior)
    ):
        # Repair additions before review. Keep the previous comparison
        # base and save only edits to an approved version.
        patched = replace(result, output=candidate)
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
        validate_policy = partial(
            enforce_case_policy,
            approved=str(evidence.source.content),
            scenarios=scenario_ids or set(),
        )
        try:
            candidate = validate_policy(candidate)
        except ProviderUnavailableError as exc:
            # Only deterministic, case-bound failures may enter this repair.
            # Never spend another writer call on an incomplete baseline or
            # silently rewrite a saved case outside the requested revision.
            findings = getattr(exc, "item_reviews", None)
            cases = {case.case_id: case for case in candidate.cases}
            if (
                checking_prior
                or exc.error_code != "provider_invalid_response"
                or exc.retry_stopped
                or not isinstance(findings, dict)
                or not findings
                or len(cases) != len(candidate.cases)
                or not findings.keys() <= cases.keys()
                or any(
                    prior_cases.get(key) == cases[key]
                    or not review.findings
                    or review.coverage
                    or review.decision_checks
                    or any(
                        item.item_key != key or item.location != key
                        for item in review.findings
                    )
                    for key, review in findings.items()
                )
            ):
                raise
            report_progress(
                progress,
                stage="test_cases",
                step="refining",
                message=f"Correcting policy checks in {len(findings)} test cases",
            )
            repair_request = replace(review_request, messages=original_messages)
            result = await repair_baseline(
                provider,
                repair_request,
                replace(result, output=candidate),
                findings,
                storage=storage,
                checkpoint_scope=chunk_scope,
            )
            result = await ensure_case_instructions(
                provider,
                repair_request,
                result,
                progress,
                storage=storage,
                checkpoint_scope=chunk_scope,
            )
            candidate = validate_policy(result.output)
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
    return candidate, result


def _prior_writer_request(
    request: AIRequest,
    evidence: ApprovedEvidence,
    prior_review: dict,
    owner_base: TestCaseBaselineOutput | None,
    owner_target: str | None,
    previous_cases: str,
    attempt: int,
) -> AIRequest:
    """Provide an exact editable case or the complete hand-formatted held artifact."""
    writer = request
    if prior_review:
        # A hand-formatted held draft cannot be merged as typed
        # stories. Give the full writer the owner's actual text.
        writer = replace(
            request,
            sources=(
                *request.sources,
                replace(evidence.prior.source, category="revision_reference"),
            ),
        )
    if owner_base is not None and attempt == 0:
        sections = case_sections(previous_cases)
        writer = replace(
            request,
            sources=tuple(
                replace(source, content=sections[owner_target])
                if source.category == "prior_test_case_baseline"
                else source
                for source in request.sources
            ),
        )
    return writer


async def _verified_case_revision(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    requirement_ids: set[str] | None,
    scenario_ids: set[str] | None,
    system_id: UUID,
    review_request: AIRequest,
    storage: ArtifactStorage,
    prior_cases: dict,
    previous_cases: str,
) -> tuple[str | None, str | None, TestCaseBaselineOutput | None]:
    """Bind a single-target owner edit to the exact prior test review when available."""
    case_binding = None
    owner_base = None
    owner_target = single_revision_target(evidence.review_messages)
    if requirement_ids is not None and isinstance(evidence, ApprovedEvidence):
        case_binding = case_review_binding(
            review_request, evidence, provider, scenario_ids or set(), system_id
        )
        if owner_target in prior_cases and await prior_cases_verified(
            storage, evidence.prior, case_binding
        ):
            owner_base = TestCaseBaselineOutput(
                cases=list(prior_cases.values()),
                retirements=saved_case_retirements(previous_cases),
            )
    return case_binding, owner_target, owner_base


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
        review_origin: UUID | None = None,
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
            review_origin=review_origin,
        )

    @staticmethod
    async def prepare_first_case_group(
        session: AsyncSession,
        provider: AIProvider,
        storage: ArtifactStorage,
        evidence: ApprovedEvidence,
        original: SourceContext | None,
    ) -> None:
        """Draft one private case group from the reviewed architecture."""
        scope = _first_case_scope(evidence, original)
        if scope is None:
            return
        requirements, scenarios = await _approved_case_scope(session, evidence)
        spec = TEST_CASES_SPEC
        request = _baseline_request(
            spec,
            evidence,
            load_agent_prompt(spec.prompt),
            original.sources if original else (),
        )
        await generate_cases(
            provider,
            request,
            requirements,
            scenarios,
            storage=storage,
            first_group_scope=scope,
            prepare_first_only=True,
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
        review_origin: UUID | None = None,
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
            review_origin=review_origin,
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
        *,
        review_origin: UUID | None = None,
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
            include_decisions=spec.kind != "requirement_baseline",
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
            generation_inputs = (
                await initial_requirements_inputs(
                    session, storage, conversation_id, evidence
                )
                if spec.kind == "requirement_baseline"
                else evidence
            )
            prepared = await take_prepared_requirements(
                system_id, conversation_id, generation_inputs, spec.kind, progress
            )
            if prepared is None:
                early = EarlyCaseReviews()
                try:
                    (
                        rendered,
                        result,
                        review_key,
                        pending,
                    ) = await RequirementsGenerationService._compose(
                        system_id,
                        conversation_id,
                        provider,
                        storage,
                        correlation_id,
                        generation_inputs,
                        spec,
                        progress,
                        session=session,
                        principal=principal,
                        review_origin=review_origin,
                        early=early,
                    )
                finally:
                    await early.aclose()
            else:
                # Revalidate with current approval and decisions before publishing.
                result = prepared.shared_copy()
                require_acyclic_story_dependencies(result.output.requirements)
                rendered = _render_baseline(
                    result.output,
                    evidence,
                    None,
                    None,
                    set(),
                    closed_context=True,
                    prior_case_revision=False,
                    previous_cases="",
                    checking_prior=False,
                )
                review_key = prepared.prepared_review_key or ""
                pending = {} if review_key else None
            if isinstance(result, ReviewDraft):
                rendered = replace(
                    rendered,
                    approval_blocker=REQUIREMENTS_REVIEW_PENDING,
                    message_body=REQUIREMENTS_REVIEW_PENDING,
                )
        except BaseException as exc:
            await fail_provider(session, handle, exc)
        try:
            report_progress(
                progress,
                stage=stage,
                step="saving",
                message=(
                    "Saving the user stories for recheck"
                    if isinstance(result, ReviewDraft)
                    else "Saving the completed user stories"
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
            result_summary=result.summary()
            if isinstance(result, ReviewDraft)
            else None,
        )
        if isinstance(result, ReviewDraft) and result.rejection_checkpoint:
            await _retain_rejection(
                storage,
                response.artifact_id,
                evidence.object_id,
                result.rejection_checkpoint,
                rendered.markdown,
            )
        if pending and pending.get("case_review_binding"):
            await record_case_review(
                storage,
                response.artifact_id,
                pending["case_review_binding"],
                hashlib.sha256(rendered.markdown.encode()).hexdigest(),
            )
        await _clear_review(storage, review_key, pending)
        report_progress(
            progress,
            stage=stage,
            step="completed",
            status="completed",
            message=(
                REQUIREMENTS_REVIEW_PENDING
                if isinstance(result, ReviewDraft)
                else "The user stories are ready"
                if stage == "requirements"
                else "The test cases are ready"
            ),
        )
        return response

    @staticmethod
    async def _compose(
        system_id: UUID,
        conversation_id: UUID,
        provider: AIProvider,
        storage: ArtifactStorage,
        correlation_id: UUID,
        evidence: ApprovedEvidence,
        spec: GenerationSpec,
        progress: ProgressReporter | None = None,
        *,
        session: AsyncSession | None = None,
        principal: CurrentPrincipal | None = None,
        review_origin: UUID | None = None,
        early: EarlyCaseReviews | None = None,
    ) -> tuple[RenderedDeliverable, AIResult, str, dict | None]:
        """Draft, validate and review without creating an execution or publishing."""
        stage = "requirements" if spec.kind == "requirement_baseline" else "test_cases"
        if session is None and (
            evidence.prior is not None or spec != REQUIREMENTS_SPEC
        ):
            raise ValueError("Only an initial requirements draft can be prepared")
        requirement_ids = None
        scenario_ids = None
        original = None
        (
            evidence,
            retired,
            prior_review,
            held,
            held_rules,
        ) = await _prior_baseline_review(
            session, storage, evidence, spec, provider, system_id, conversation_id
        )
        if spec.kind != "requirement_baseline":
            requirement_ids, scenario_ids = await _approved_case_scope(
                session, evidence
            )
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
        prior_case_revision = evidence.prior is not None and requirement_ids is not None
        previous_cases = (
            str(evidence.prior.source.content) if prior_case_revision else ""
        )
        if prior_case_revision:
            retired.update(case_sections(previous_cases))
        prior_cases = saved_cases(previous_cases) if prior_case_revision else {}
        story_base = saved_stories(evidence) if requirement_ids is None else None
        prior_baseline = None if evidence.review_messages or held else story_base
        if prior_case_revision:
            prior_baseline = _reusable_test_baseline(
                previous_cases,
                prior_cases,
                evidence.revalidate_prior,
                requirement_ids,
                scenario_ids,
            )
        high_water = highest_case_number(retired)
        context_rules = (
            held_rules
            if held
            else await _approved_rule_index(storage, evidence, requirement_ids is None)
        )
        generation_contract = load_agent_prompt(spec.prompt)
        request = _baseline_request(
            spec,
            evidence,
            generation_contract,
            original.sources if original is not None else (),
            context_rules=context_rules,
            prior_cases=bool(prior_cases),
            prior_case_revision=prior_case_revision,
            high_water=high_water,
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
        case_binding, owner_target, owner_base = await _verified_case_revision(
            evidence,
            provider,
            requirement_ids,
            scenario_ids,
            system_id,
            review_request,
            storage,
            prior_cases,
            previous_cases,
        )
        closed_context = requirement_ids is None and context_has_no_open_items(
            (evidence.source,)
        )
        original_messages = request.messages
        preview_selection = _preview_selection(held, evidence, request)
        generation_started = perf_counter()
        rejected_usage: list[AIResult] = []
        if requirement_ids is not None and (
            len(scenario_ids or ()) <= 32
            or len(requirement_ids or ()) < 2
            or evidence.prior
            or evidence.review_messages
            or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY <= 1
            or agent_run_config.AIAE_AGENT_TOKEN_LIMIT is not None
            or evidence.system_version_id
            in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        ):
            early = None
        allow_overlap = (
            requirement_ids is None
            and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
            and evidence.system_version_id
            not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        )
        dual_review = (
            allow_overlap
            and closed_context
            and (evidence.prior is None or held is not None)
            and len(request.sources) == 1
            and gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY > 1
            and _initial_story_inputs(original_messages, evidence.review_messages)
        )

        def draft_key(*contract: str, per_run: bool = True) -> str:
            """Reuse chunks on retry and keep review feedback run-specific."""
            # The object ID is assigned only after Context is stored. For
            # initial drafts bind to the immutable artifact and exact bytes,
            # so a worker handoff can reuse individual completed calls.
            scope: str | list[str] = evidence.fingerprint
            if (
                not per_run
                and isinstance(evidence, ApprovedEvidence)
                and requirement_ids is None
                and not evidence.prior
                and not evidence.additional
                and not evidence.review_messages
                and not evidence.revalidate_prior
                and not evidence.prior_owner_replies
                and not evidence.build_decision_answers
                and not evidence.execution_plan
                and not evidence.execution_fixture
            ):
                scope = [
                    str(system_id),
                    str(evidence.system_version_id),
                    str(evidence.artifact_id),
                    evidence.checksum_sha256,
                    str(evidence.classification),
                ]
            identity = [
                str(conversation_id),
                str(review_origin or correlation_id) if per_run else None,
                scope,
                str(evidence.prior.object_id) if evidence.prior else None,
                request.response_schema.__name__,
                *contract,
                original.state_hash if original is not None else None,
                [(message.role, message.text) for message in original_messages],
                [
                    (message.role, message.text, message.decision_records)
                    for message in getattr(evidence, "decision_messages", ())
                ],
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
            *(_REQUIREMENTS_REVIEW_CONTRACT,) if requirement_ids is None else (),
        )
        # A draft is never an approval. Keep the run and approved inputs
        # fixed, then validate recovered cases under the current contract.
        review_key = (
            draft_key("case-draft-v1") if requirement_ids is not None else contract_key
        )
        review_key, pending, review_request, pending_output = await _restore_checkpoint(
            storage,
            review_key,
            contract_key,
            chunk_scope,
            review_request,
            provider,
            evidence=evidence,
        )
        if pending is None and held:
            # A retry in this execution may already have a newer working copy.
            pending = {**held, "key": review_key}
            pending["digest"] = _checkpoint_digest(pending)
            review_request, pending_output = _resume_review(review_request, pending)
        scoped_candidate, review_failure = _saved_story_repair(
            pending, pending_output, review_key
        )
        scoped_feedback = getattr(review_failure, "item_reviews", {})
        if scoped_candidate is not None:
            pending_output = None
        previous_checklist = scenario_ids
        detail = ""
        result = None
        candidate = None
        challenged = False
        carried_proofs: list[CoverageCheck] = []
        review_sources = ()
        rule_owners = (
            tuple(tuple(pair) for pair in pending.get("owners", ()))
            if pending_output is not None or scoped_candidate is not None
            else ()
        )
        initial_checklist = None
        last_reviewed = None
        if scoped_candidate is not None:
            # A new worker can lose the repair call before it has its own draft.
            # Revalidate the saved baseline against the current local contract.
            previous = scoped_candidate.output
            story_base = previous
            require_acyclic_story_dependencies(previous.requirements)
            saved = _render_baseline(
                previous,
                evidence,
                None,
                None,
                retired,
                closed_context=closed_context,
                prior_case_revision=False,
                previous_cases="",
                checking_prior=False,
            )
            last_reviewed = (saved, scoped_candidate, review_failure)
        report_progress(
            progress,
            stage=stage,
            step="drafting",
            message=(
                "Creating evidence-based acceptance test cases"
                if stage == "test_cases"
                else "Resuming the saved user stories for review"
                if last_reviewed or pending_output is not None or prior_review
                else "Creating detailed user stories and scenarios"
            ),
        )
        for attempt in range(_MAX_GENERATION_ATTEMPTS):
            if attempt and early is not None:
                await early.aclose()
                early = None
            reviewing_stories = False
            detail_targets = None
            followup = attempt == 2 and bool(carried_proofs)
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
                    detail_targets = _story_repair_targets(
                        scoped_candidate.output,
                        scoped_feedback,
                        evidence,
                        review_failure,
                        followup=followup,
                        resuming_held=held is not None,
                        sources=review_sources,
                    )
                    result = await repair_baseline(
                        provider,
                        replace(
                            review_request,
                            messages=original_messages,
                            recovery_task="story-repair",
                        ),
                        scoped_candidate,
                        scoped_feedback,
                        storage=storage,
                        checkpoint_scope=chunk_scope,
                        detail_targets=detail_targets,
                        review_sources=review_sources,
                        supplemental_ids=frozenset(
                            str(source.artifact_id) for source in original.sources
                        )
                        if original is not None and attempt == 1
                        else frozenset(),
                    )
                elif isinstance(candidate, TestCaseBaselineOutput) and not prior_cases:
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
                    writer = _prior_writer_request(
                        request,
                        evidence,
                        prior_review,
                        owner_base,
                        owner_target,
                        previous_cases,
                        attempt,
                    )
                    result = await provider.generate(
                        replace(writer, recovery=attempt > 0)
                    )
                elif requirement_ids is None:
                    _early_domains(
                        early,
                        provider,
                        review_request,
                        storage,
                        dual_review and not evidence.prior,
                    )
                    result = await generate_stories(
                        provider,
                        request,
                        progress,
                        storage=storage,
                        checkpoint_scope=chunk_scope,
                        baseline_review=True,
                        allow_speculation=allow_overlap,
                        dual_review=dual_review and attempt == 0,
                        review_notes=evidence.review_messages,
                        early_review=early.offer_domains if early else None,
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
                        early=early if attempt == 0 else None,
                        reviewer=review_request,
                        first_group_scope=_first_case_scope(evidence, original)
                        if attempt == 0
                        else None,
                    )
                report_progress(
                    progress,
                    stage=stage,
                    step="checking",
                    message=(
                        _story_progress(scoped_feedback, checking=True)
                        if stage == "requirements"
                        else "Validating test cases and scenario links"
                    ),
                )
                # A failed policy repair must never checkpoint an unverified draft.
                unverified, result = result, None
                candidate, result = await _apply_case_policy(
                    provider,
                    unverified,
                    prior_cases,
                    attempt,
                    checking_prior,
                    review_request,
                    original_messages,
                    progress,
                    storage,
                    chunk_scope,
                    evidence,
                    scenario_ids,
                )
                if isinstance(candidate, RequirementsBaselineOutput):
                    # Keep the latest complete baseline for cross-story
                    # feedback, including on the first generation.
                    story_base = candidate
                    require_acyclic_story_dependencies(candidate.requirements)
                rendered = _render_baseline(
                    candidate,
                    evidence,
                    requirement_ids,
                    scenario_ids,
                    retired,
                    closed_context=closed_context,
                    prior_case_revision=prior_case_revision,
                    previous_cases=previous_cases,
                    checking_prior=checking_prior,
                )
                case_review, route, review_level, checklist, guidance = (
                    _baseline_review_route(
                        review_request,
                        provider,
                        candidate,
                        evidence,
                        scenario_ids,
                        first=attempt == 0 and evidence.prior is None,
                        feedback=bool(evidence.review_messages) and not dual_review,
                        resumed=pending if resumed_output is not None else None,
                        prior_case_revision=prior_case_revision,
                        prior_review=prior_review,
                        review_failure=review_failure,
                        rule_owners=rule_owners,
                        scoped_candidate=scoped_candidate,
                        previous_checklist=previous_checklist,
                        owner_base=owner_base,
                        owner_target=owner_target,
                    )
                )
                if saved_output is None:
                    pending = await _save_review(
                        storage,
                        review_key,
                        result,
                        route,
                        review_request.messages[len(original_messages) :],
                        pending,
                        owners=rule_owners or result.rule_owners,
                    )
                focus = None
                review_rows = None
                review_result = _restored_review(pending, resumed_output, review_key)
                reviewing_stories = isinstance(candidate, RequirementsBaselineOutput)
                if isinstance(candidate, TestCaseBaselineOutput):
                    # A scoped reviewer must see every finding assigned to its
                    # visible rows. Keep the combined review for mixed feedback.
                    has_prior_feedback = case_review.messages != original_messages
                    owner_feedback = (route.checkpoint or {}).get("owner_feedback")
                    if owner_feedback and (
                        getattr(provider, "concurrency_limit", 8) < 2
                        or agent_run_config.AIAE_AGENT_TOKEN_LIMIT is not None
                        or evidence.system_version_id
                        in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
                    ):
                        owner_feedback = None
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
                    if (
                        not prior_case_revision
                        and (not has_prior_feedback or owner_feedback)
                        and (
                            independent_case_owners(candidate, checklist)
                            if scoped_patch
                            else group_case_review(
                                case_review.sources, candidate, checklist
                            )
                        )
                    ):
                        review_result = await review_case_groups(
                            provider,
                            replace(
                                case_review,
                                messages=original_messages
                                if owner_feedback
                                else case_review.messages,
                                recovery=attempt > 0,
                            ),
                            candidate,
                            checklist,
                            storage,
                            owner_feedback=owner_feedback,
                            early=early
                            if attempt == 0
                            and saved_output is None
                            and not scoped_patch
                            else None,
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
                    and not detail_targets
                    and not challenged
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
                    original_review = case_review
                    corrections = None
                    answer_ids = checklist
                    if isinstance(candidate, RequirementsBaselineOutput):
                        case_review, checklist = _consequence_checks(
                            case_review, checklist
                        )
                        review_sources = case_review.sources
                        # A resumed challenge can reuse the exact primary
                        # proofs bound to this rejected draft and its inputs.
                        if (
                            (
                                (attempt > 0 and challenged)
                                or (
                                    attempt == 0
                                    and dual_review
                                    and getattr(
                                        review_failure, "verified_primary", None
                                    )
                                    is not None
                                )
                            )
                            and route.story_instruction
                            and closed_context
                            and _initial_story_inputs(
                                original_messages, evidence.review_messages
                            )
                            and len(original_review.sources) == 1
                            and scoped_candidate is not None
                            and review_failure is not None
                            and checklist
                        ):
                            required = checklist | set(
                                source_need_inventory(case_review.sources)
                            )
                            corrections = story_corrections(
                                scoped_candidate.output,
                                candidate,
                                review_failure,
                                required,
                                labelled=case_review,
                                carried=tuple(carried_proofs),
                                resumed=pending_output is not None,
                                rule_owners=rule_owners,
                            )
                    parallel_challenge = _parallel_challenge(
                        candidate,
                        original_messages,
                        closed_context,
                        len(request.sources),
                        (attempt == 0 or challenged)
                        and bool(route.story_instruction)
                        and allow_overlap,
                        evidence.review_messages,
                    )
                    checklist_level = gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                    run_review = partial(
                        review_artifact,
                        provider,
                        focus=focus,
                        review_instruction=route.story_instruction,
                        include_generation_contract=route.include_contract
                        and review_rows is None,
                        review_rows=review_rows,
                        parallel_story_check=bool(parallel_challenge and checklist),
                        thinking_level=checklist_level
                        if parallel_challenge and checklist
                        else review_level,
                        require_candidate_quotes=True,
                        required_coverage_ids=checklist,
                        # Test cases cite approved scenarios, even when supplier
                        # documents use a different requirement numbering scheme.
                        enforce_source_inventory=requirement_ids is None,
                        retry_invalid_response=True,
                        resume_coverage=True,
                        storage=storage,
                    )
                    check = partial(
                        _review_checklist,
                        run_review,
                        replace(
                            case_review,
                            recovery=attempt > 0,
                            recovery_task="story-coverage",
                        ),
                        candidate,
                        checklist,
                        initial=initial_checklist,
                        failure=review_failure,
                        before=scoped_candidate,
                        early=early.domains if early else None,
                    )
                    rule_owners = rule_owners or result.rule_owners
                    primary_review = partial(
                        _primary_story_review,
                        partial(check, owners=rule_owners),
                        corrections,
                        run_review,
                        original_review,
                        candidate,
                        answer_ids,
                        checklist_level,
                        rejected_usage,
                        carried_proofs if attempt == 1 else [],
                    )
                    if parallel_challenge:
                        challenged = True
                        if initial_checklist is None:
                            # A second repair replaces the first round's findings.
                            # Keep the approved messages and checklist instruction
                            # stable, including when recovering a rejected draft.
                            prefix_size = len(review_request.messages)
                            initial_checklist = replace(
                                case_review,
                                messages=(
                                    *original_messages,
                                    *case_review.messages[prefix_size:],
                                ),
                            )
                        review_result = await review_story_consistency(
                            provider,
                            original_review,
                            candidate,
                            primary_review,
                            storage,
                            chunk_scope,
                            review_notes=evidence.review_messages,
                            changed_rows=corrections.challenge_rows
                            if corrections
                            else (),
                            previous=scoped_candidate.output
                            if scoped_candidate and review_failure
                            else None,
                            failure=review_failure,
                            preview_selection=preview_selection,
                        )
                    elif review_result is None:
                        review_result = await primary_review()
                    review_result = await verify_worksheet_review(
                        run_review, case_review, candidate, review_result
                    )
                usage = [result, review_result, *rejected_usage]
                result = replace(
                    result,
                    input_token_count=reported_total(
                        r.input_token_count for r in usage
                    ),
                    output_token_count=reported_total(
                        r.output_token_count for r in usage
                    ),
                    cached_input_token_count=reported_total(
                        r.cached_input_token_count for r in usage
                    ),
                    latency_ms=round((perf_counter() - generation_started) * 1000),
                )
                break
            except ProviderUnavailableError as exc:
                if reviewing_stories:
                    last_reviewed = (rendered, result, exc)
                if result is not None and exc.error_code == "provider_invalid_response":
                    exc.rejected_candidate_hash = hashlib.sha256(
                        result.output.model_dump_json().encode()
                    ).hexdigest()
                if (
                    isinstance(candidate, TestCaseBaselineOutput)
                    and isinstance(exc, QualityReviewError)
                    and review_failure
                    and scoped_candidate is not None
                    and scoped_candidate.output == candidate
                    and exc.unresolved.defect_anchors()
                    == review_failure.unresolved.defect_anchors()
                ):
                    # The writer already attempted this correction. The pending
                    # draft remains available for a new review or explicit edit.
                    exc.retry_stopped = True
                if (
                    requirement_ids is not None
                    and exc.error_code == "provider_invalid_response"
                ):
                    _log_case_failure(exc, correlation_id, attempt + 1)
                if (
                    exc.error_code != "provider_invalid_response"
                    or exc.retry_stopped
                    or attempt == _MAX_GENERATION_ATTEMPTS - 1
                    or _stop_story_repairs(
                        exc,
                        review_failure,
                        attempt,
                        reviewing_stories,
                        large_baseline=reviewing_stories
                        and _large_story_set(candidate),
                        candidate=candidate if reviewing_stories else None,
                    )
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
                    if (
                        reviewing_stories
                        and isinstance(exc, QualityReviewError)
                        and isinstance(candidate, RequirementsBaselineOutput)
                        and result is not None
                        and exc.item_reviews
                    ):
                        pending = await _save_review(
                            storage,
                            review_key,
                            replace(result, output=candidate),
                            _ReviewRoute(),
                            (
                                AIMessage(
                                    "user",
                                    render_prompt(
                                        "requirements/generation_service_messages",
                                        "verify_these_prior_findings_against_the_current",
                                        exc_detail=compact_story_feedback(exc),
                                    ),
                                ),
                            ),
                            pending,
                            owners=rule_owners,
                            rejection=exc,
                        )
                    # Give the worker its first durable retry for a transient
                    # outage. A failed edit must never replace the last valid draft.
                    if last_reviewed is not None and _can_keep_review_draft(
                        exc, resumed=review_origin is not None or not reviewing_stories
                    ):
                        saved, reviewed, rejection = last_reviewed
                        draft = _held_requirements(
                            reviewed, rejection, rejected_usage, generation_started
                        )
                        if (
                            isinstance(evidence, ApprovedEvidence)
                            and (held or evidence.prior is None)
                            and isinstance(rejection, QualityReviewError)
                            and pending
                            and pending.get("digest") == _checkpoint_digest(pending)
                            and pending.get("key") == review_key
                            and pending.get("rejection")
                            == rejection.review.model_dump(mode="json")
                            and pending.get("verified") is False
                            and pending.get("draft")
                            == reviewed.output.model_dump(mode="json")
                        ):
                            draft = replace(
                                draft,
                                rejection_checkpoint={
                                    "checkpoint": pending,
                                    "initial_comment_count": len(
                                        evidence.review_messages
                                    ),
                                    "held_inputs": _held_input_identity(
                                        evidence,
                                        provider,
                                        system_id,
                                        conversation_id,
                                        context_rules,
                                    ),
                                },
                            )
                        return saved, draft, review_key, pending
                    raise
                detail = (
                    exc.repair_detail
                    if isinstance(exc, QualityReviewError)
                    else getattr(exc, "detail", "")
                )
                review_failure = exc if isinstance(exc, QualityReviewError) else None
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
                # Both stages retain writer usage in local repairs. A rejected
                # review is separate, including successful sibling checks.
                if review_failure:
                    rejected_usage.extend(review_failure.usage)
                if (
                    requirement_ids is None
                    and result is not None
                    and not scoped_feedback
                ):
                    rejected_usage.append(result)
                report_progress(
                    progress,
                    stage=stage,
                    step="refining",
                    message=(
                        "Patching test cases flagged in review"
                        if requirement_ids is not None
                        else _story_progress(scoped_feedback, checking=False)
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
                                exc_detail=(
                                    compact_story_feedback(review_failure)
                                    if review_failure
                                    and isinstance(
                                        candidate, RequirementsBaselineOutput
                                    )
                                    else detail
                                ),
                            ),
                        ),
                    ),
                )
        if requirement_ids is None and not (pending and pending.get("verified")):
            pending = await _save_review(
                storage,
                review_key,
                result,
                _ReviewRoute(),
                (),
                pending,
                owners=rule_owners,
                verified=True,
            )
        if case_binding and not rendered.approval_blocker:
            pending = {**(pending or {}), "case_review_binding": case_binding}
        return rendered, result, review_key, pending
