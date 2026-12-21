"""Generate, review and repair one draft, reusing only fully reviewed cached results.

Cache identities include the prompt, model, exact evidence and prior draft/feedback.
Retries reuse completed inventory/application drafts. Persistence still checks
current authority.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import replace
from inspect import isawaitable
from typing import Literal

from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.delivery_stages.fixture_repair import (
    SyntheticDatasetRevision,
    apply_fixture_revision,
    fixture_revision_request,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    SyntheticDataset,
)
from core.v1.services.planning.schemas import (
    PlanningObligations,
    TaskPlan,
    TestPrerequisites,
)
from core.v1.services.prototype.application_revision import (
    InvalidApplicationRevisionError,
    PrototypeApplicationRevision,
    apply_revision,
    has_document_end,
    revision_request,
)
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ConflictError, ProviderUnavailableError


def _current_review_feedback(history: list[str]) -> list[str]:
    """Retain current review findings and subsequent structural failures."""
    for index in range(len(history) - 1, -1, -1):
        try:
            review = ArtifactQualityReview.model_validate_json(history[index])
        except ValidationError:
            continue
        fixes = "\n".join(
            dict.fromkeys(
                f"{finding.location}: {finding.issue}\n{finding.correction}"
                for finding in review.findings
                if finding.severity in {"blocker", "material"}
            )
        )
        return [fixes, *history[index + 1 :]] if fixes else history[index:]
    return history


def _actionable_stage_review(
    stage: str, candidate: BaseModel | None, error: QualityReviewError
) -> bool:
    """Identify stage drafts that can resume a correction from saved review evidence."""
    if not (
        (
            stage == "prototype"
            and isinstance(candidate, (PrototypeApplication, PrototypePlan))
        )
        or (stage == "synthetic_data" and isinstance(candidate, SyntheticDataset))
        or (stage == "architecture" and isinstance(candidate, ArchitectureDesign))
        or (
            stage == "planning"
            and isinstance(
                candidate, (PlanningObligations, TaskPlan, TestPrerequisites)
            )
        )
    ):
        return False
    review = ArtifactQualityReview.model_validate_json(error.detail)
    return any(
        finding.severity in {"blocker", "material"}
        and finding.confidence in {"high", "medium"}
        and finding.location.strip()
        and finding.issue.strip()
        and finding.correction.strip()
        for finding in review.findings
    )


def _repair_request(
    request: AIRequest,
    candidate: BaseModel | None,
    feedback: list[str],
    *,
    resumed: bool = False,
    replace_document: bool = False,
) -> AIRequest:
    """Preserve review findings without sending conflicting repair instructions."""
    if isinstance(candidate, PrototypeApplication) and not replace_document:
        # revision_request attaches the authoritative HTML once, after this guidance.
        guidance = render_prompt(
            "interactive_prototype/draft_cache_messages",
            "guidance",
            feedback=feedback[-1],
            fromkeys_feedback="\n".join(dict.fromkeys(feedback[:-1])),
        )
        messages = (AIMessage(role="user", text=guidance),)
    else:
        guidance = (
            render_prompt(
                "interactive_prototype/draft_cache_messages",
                "replace_application_document",
            )
            if replace_document
            else render_prompt(
                "interactive_prototype/draft_cache_messages", "guidance_when"
            )
            if resumed
            else render_prompt(
                "interactive_prototype/draft_cache_messages", "guidance_otherwise"
            )
        )
        messages = (
            *(
                (AIMessage(role="assistant", text=candidate.model_dump_json()),)
                if candidate is not None
                else ()
            ),
            AIMessage(
                role="user",
                text=render_prompt(
                    "interactive_prototype/draft_cache_messages",
                    "preserve_valid_structure_and_behavior_verify_all",
                    guidance=guidance,
                    fromkeys_feedback="\n".join(dict.fromkeys(feedback)),
                ),
            ),
        )
    return replace(request, messages=(*request.messages, *messages))


async def reviewed_draft(
    provider: AIProvider,
    request: AIRequest,
    check: Callable,
    focus: str | None,
    usage: list[AIResult],
    progress: ProgressReporter | None,
    storage: ArtifactStorage | None = None,
    *,
    stage: str = "prototype",
    max_attempts: int = 3,
    initial_candidate: BaseModel | None = None,
    required_coverage_ids: set[str] | None = None,
    coverage_subjects: Callable[[BaseModel], dict[str, tuple[str, str]]] | None = None,
    recheck_rejected: Callable[[str], bool] | None = None,
    review_messages: tuple[AIMessage, ...] | None = None,
    review_request: AIRequest | None = None,
    review_sources: Callable[[], tuple[AISource, ...]] | None = None,
    repair_review_evidence: Callable[[BaseModel, QualityReviewError], Awaitable[bool]]
    | None = None,
    refresh_feedback: str | None = None,
    reserve_review_repair: bool = False,
    format_repair_feedback: Callable[[str], str] | None = None,
) -> BaseModel:
    """Reuse a checked draft. Only intermediate evidence can skip its own review."""

    def drafting_progress(
        step: str, message: str, status: Literal["running", "completed"] = "running"
    ) -> None:
        """Report the milestones for the stage that owns this draft."""
        if stage == "synthetic_data":
            message = {
                "cached": "Reused the reviewed test dataset",
                "generating": "Preparing fixtures for the executable test cases",
                "validating": "Checking fixture rows and approved case prerequisites",
                "reviewing": "Reviewing the fixtures against the approved test cases",
            }[step]
        if stage in {"architecture", "synthetic_data"}:
            report_progress(
                progress, stage=stage, step=step, message=message, status=status
            )

    def repair(
        candidate: BaseModel | None,
        feedback: list[str],
        *,
        resumed: bool = False,
        replace_document: bool = False,
    ) -> AIRequest:
        """Build a correction request from the saved draft and its review findings."""
        if isinstance(candidate, SyntheticDataset):
            feedback = feedback[-3:]
        notes = (
            [format_repair_feedback(item) for item in feedback]
            if format_repair_feedback
            else feedback
        )
        if stage == "planning" and review_sources is not None:
            notes = _current_review_feedback(notes)
        if isinstance(candidate, SyntheticDataset):
            # Recent findings can constrain separate cases sharing the same row.
            return fixture_revision_request(request, candidate, notes)
        if isinstance(candidate, PrototypeApplication):
            # The next draft receives full validation and independent review.
            # Old coverage transcripts repeat already-correct behavior.
            notes = _current_review_feedback(notes)
            if not has_document_end(candidate.html):
                # A truncated draft has no dependable application to preserve.
                # Scoped revisions can still refer to the complete prior version.
                candidate = (
                    initial_candidate
                    if isinstance(initial_candidate, PrototypeApplication)
                    and has_document_end(initial_candidate.html)
                    else None
                )
                replace_document = True
            elif not replace_document:
                if notes[-1].startswith(
                    "The browser could not parse the preview JavaScript. "
                    "Check inline script "
                ):
                    # A parser error only needs the exact document and location.
                    # The repaired draft still runs every check and review against
                    # the original business evidence.
                    syntax_request = replace(request, sources=(), messages=())
                    return revision_request(
                        _repair_request(syntax_request, candidate, notes[-1:]),
                        candidate,
                    )
                if notes[-1].startswith(
                    (
                        "The sample sign-in journey did not reach its next screens.",
                        "Check the failed actions in their actual demo role "
                        "and record context.",
                    )
                ) and (
                    plan_sources := tuple(
                        source
                        for source in request.sources
                        if source.category == "prototype_screen_plan"
                    )
                ):
                    # The reviewed plan defines the routes and demo actors. The
                    # acceptance review still receives the original evidence.
                    repair_input = replace(request, sources=plan_sources)
                    return revision_request(
                        _repair_request(repair_input, candidate, notes), candidate
                    )
                return revision_request(
                    _repair_request(request, candidate, notes), candidate
                )
        return _repair_request(
            request,
            candidate,
            notes,
            resumed=resumed,
            replace_document=replace_document,
        )

    independent_review = review_request or (
        replace(request, messages=review_messages)
        if review_messages is not None
        else None
    )
    revision_base = (
        initial_candidate
        if isinstance(initial_candidate, PrototypeApplication) and review_messages
        else None
    )

    def regenerate(feedback: list[str]) -> AIRequest:
        """Start from approved evidence after a repair reproduced its rejection."""
        notes = _current_review_feedback(feedback)
        if format_repair_feedback is not None:
            notes = [format_repair_feedback(item) for item in notes]
        messages = (
            *request.messages,
            *(
                (AIMessage(role="assistant", text=revision_base.model_dump_json()),)
                if revision_base is not None
                else ()
            ),
            AIMessage(
                role="user",
                text=render_prompt(
                    "interactive_prototype/draft_cache_messages",
                    "regenerate_rejected_draft",
                    findings="\n".join(notes),
                ),
            ),
        )
        return replace(request, messages=messages)

    identity = json.dumps(
        {
            "contract": "prototype-draft-v4",
            "prompt": request.system_instruction,
            "version": request.prompt_version,
            "model": request.model,
            "focus": focus,
            **(
                {
                    "prototype_revision_base": hashlib.sha256(
                        revision_base.html.encode()
                    ).hexdigest()
                }
                if revision_base is not None
                else {}
            ),
            **({"subject_review": "bound-claims-v2"} if coverage_subjects else {}),
            **(
                {
                    "independent_review": [
                        (m.role, m.text) for m in independent_review.messages
                    ]
                }
                if independent_review is not None
                else {}
            ),
            "review_model": gemini_config.GEMINI_REVIEW_MODEL,
            "review_prompt": (
                review_request.system_instruction
                if review_request is not None
                else artifact_review_prompt(request.response_schema.__name__)
            ),
            **(
                {
                    "review_version": review_request.prompt_version,
                    "review_sources": [
                        (str(s.artifact_id), s.category, str(s.content))
                        for s in review_request.sources
                    ],
                }
                if review_request is not None
                else {}
            ),
            "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            "schema": request.response_schema.model_json_schema(),
            "messages": [(m.role, m.text) for m in request.messages],
            "sources": [
                (str(s.artifact_id), s.category, str(s.content))
                for s in request.sources
            ],
        },
        sort_keys=True,
    )
    key = "prototype-cache/" + hashlib.sha256(identity.encode()).hexdigest() + ".json"
    cached_candidate = None
    if storage is not None and refresh_feedback is None:
        cached = await read_json(storage, key, 5_000_000)
        if cached is not None:
            try:
                output = request.response_schema.model_validate(
                    cached if review_sources is None else cached["candidate"]
                )
                checked = check(output)
                if isawaitable(checked):
                    await checked
                if review_sources is None or cached["review_sources"] == [
                    str(source.artifact_id) for source in review_sources()
                ]:
                    drafting_progress(
                        "cached", "Reused the reviewed solution design", "completed"
                    )
                    return output
                cached_candidate = output
            except ValidationError, KeyError, TypeError:
                pass
            except ProviderUnavailableError as error:
                if error.error_code != "provider_invalid_response":
                    raise
    current = request if refresh_feedback is None else repair(None, [refresh_feedback])
    rejected = 0
    feedback_history = [] if refresh_feedback is None else [refresh_feedback]
    repair_candidate = cached_candidate or initial_candidate
    recheck_candidate = repair_candidate is not None
    if (
        revision_base is not None
        and cached_candidate is None
        and refresh_feedback is None
    ):
        feedback_history = ["Apply the recorded screen-specific review comment."]
        current = repair(revision_base, feedback_history)
        recheck_candidate = False
    repair_key = key + ".repair.json"
    saved_review = None
    last_rejection = None
    regenerate_next = False
    if storage is not None and refresh_feedback is None:
        saved = await read_json(storage, repair_key, 5_000_000)
        if saved:
            try:
                candidate = request.response_schema.model_validate(saved["candidate"])
                repair_candidate = candidate
                detail = saved["feedback"]
                if not isinstance(detail, str):
                    raise ValueError
                feedback_history = saved.get("feedback_history", [detail])
                pending_review = saved.get("pending_review") is True
                if (
                    not isinstance(feedback_history, list)
                    or (not feedback_history and not pending_review)
                    or not all(isinstance(item, str) for item in feedback_history)
                ):
                    raise ValueError
                rejected = int(saved.get("rejected_candidates", 0))
                last_rejection = saved.get("last_rejection")
                regenerate_next = saved.get("regenerate_next") is True
                fixture_key_failure = (
                    isinstance(candidate, SyntheticDataset)
                    and detail.startswith("[{'table':")
                    and "Foreign key has no referenced parent value:" in detail
                )
                if isinstance(candidate, PrototypeApplication) or fixture_key_failure:
                    try:
                        checked = check(candidate)
                        if isawaitable(checked):
                            await checked
                    except ProviderUnavailableError as error:
                        if error.error_code != "provider_invalid_response":
                            raise
                        detail = getattr(error, "detail", error.message)
                        if not feedback_history or detail != feedback_history[-1]:
                            feedback_history.append(detail)
                    else:
                        pending_review = pending_review or fixture_key_failure
                recheck_candidate = pending_review or (
                    recheck_rejected is not None and recheck_rejected(detail)
                )
                if not recheck_candidate:
                    current = (
                        regenerate(feedback_history)
                        if regenerate_next
                        else repair(
                            candidate,
                            feedback_history,
                            resumed=True,
                            replace_document=saved.get("replace_document") is True,
                        )
                    )
                if repair_review_evidence is not None:
                    with suppress(ValidationError):
                        saved_review = QualityReviewError(
                            ArtifactQualityReview.model_validate_json(detail)
                        )
            except ValidationError, KeyError, ValueError, TypeError:
                pass
    if (
        saved_review is not None
        and repair_candidate is not None
        and repair_review_evidence is not None
        and await repair_review_evidence(repair_candidate, saved_review)
    ):
        recheck_candidate = True
    review_repair_reserved = reserve_review_repair
    attempt_limit = max_attempts
    attempt = 0

    async def save_pending(candidate: BaseModel) -> None:
        """Keep an exact draft if validation or review needs a later retry."""
        if storage is not None:
            await save_json(
                storage,
                repair_key,
                {
                    "candidate": candidate.model_dump(mode="json"),
                    "feedback": feedback_history[-1] if feedback_history else "",
                    "feedback_history": feedback_history,
                    "rejected_candidates": rejected,
                    "pending_review": True,
                },
            )

    while attempt < attempt_limit:
        attempt += 1
        reviewing = False
        try:
            if recheck_candidate and repair_candidate is not None:
                recheck_candidate = False
                output = repair_candidate
                current = request
            else:
                drafting_progress(
                    "generating", "Designing the application architecture"
                )
                result = await provider.generate(current)
                drafting_progress(
                    "generating", "Application architecture drafted", "completed"
                )
                usage.append(result)
                if current.response_schema is PrototypeApplicationRevision:
                    assert isinstance(repair_candidate, PrototypeApplication)
                    output = apply_revision(
                        repair_candidate,
                        PrototypeApplicationRevision.model_validate(result.output),
                    )
                elif current.response_schema is SyntheticDatasetRevision:
                    assert isinstance(repair_candidate, SyntheticDataset)
                    output = apply_fixture_revision(
                        repair_candidate,
                        SyntheticDatasetRevision.model_validate(result.output),
                    )
                else:
                    output = current.response_schema.model_validate(result.output)
            repair_candidate = output
            drafting_progress(
                "validating",
                "Checking architecture references and requirements coverage",
            )
            try:
                checked = check(output)
                if isawaitable(checked):
                    await checked
            except ConflictError:
                if isinstance(output, PrototypeApplication):
                    await save_pending(output)
                raise
            drafting_progress(
                "validating",
                "Architecture references and coverage checked",
                "completed",
            )
            drafting_progress(
                "reviewing", "Reviewing the solution design against approved inputs"
            )
            review_options = (
                {"coverage_subjects": coverage_subjects(output)}
                if coverage_subjects is not None
                else {}
            )
            if stage in {"architecture", "synthetic_data"} or (
                required_coverage_ids is not None
                and isinstance(output, (PrototypePlan, PrototypeApplication))
            ):
                review_options.update(
                    require_candidate_quotes=True, enforce_source_inventory=False
                )
            supplemental = review_sources() if review_sources is not None else ()
            if focus is not None:
                review_context = independent_review or request
                if independent_review is None and feedback_history:
                    notes = (
                        _current_review_feedback(feedback_history)
                        if stage == "planning" and supplemental
                        else feedback_history
                    )
                    checklist = render_prompt(
                        "shared/quality_review_messages",
                        "previous_findings",
                        findings="\n".join(dict.fromkeys(notes)),
                    )
                    review_context = replace(
                        review_context,
                        messages=(
                            *review_context.messages,
                            AIMessage(role="user", text=checklist),
                        ),
                    )
                if supplemental:
                    review_context = replace(
                        review_context,
                        sources=(*review_context.sources, *supplemental),
                    )
                await save_pending(output)
                reviewing = True
                usage.append(
                    await review_artifact(
                        provider,
                        review_context,
                        output,
                        focus=focus,
                        required_coverage_ids=required_coverage_ids,
                        review_instruction=review_request.system_instruction
                        if review_request is not None
                        else None,
                        include_generation_contract=independent_review is None,
                        storage=storage,
                        **review_options,
                    )
                )
                reviewing = False
                drafting_progress(
                    "reviewing", "Solution design review complete", "completed"
                )
            if storage is not None:
                payload = output.model_dump(mode="json")
                if review_sources is not None:
                    payload = {
                        "candidate": payload,
                        "review_sources": [str(s.artifact_id) for s in supplemental],
                    }
                await save_json(storage, key, payload)
                if stage != "architecture" and focus is not None:
                    await save_json(
                        storage,
                        key + ".feedback.json",
                        {
                            "rejected_candidates": rejected,
                            "status": "reviewed",
                            "candidate_sha256": hashlib.sha256(
                                output.model_dump_json().encode()
                            ).hexdigest(),
                        },
                    )
                await storage.delete(repair_key)
            return output
        except ProviderUnavailableError as exc:
            pending_review = isinstance(exc, InvalidReviewResponseError)
            if exc.error_code != "provider_invalid_response":
                if not (reviewing and exc.recoverable):
                    raise
                pending_review = True
            detail = getattr(exc, "detail", exc.message)
            replace_document = isinstance(exc, InvalidApplicationRevisionError)
            if not pending_review:
                rejected += 1
                if not replace_document:
                    feedback_history = [
                        note for note in feedback_history if note != detail
                    ]
                    feedback_history.append(detail)
                if repair_candidate is not None and not replace_document:
                    rejection = hashlib.sha256(
                        (repair_candidate.model_dump_json() + "\0" + detail).encode()
                    ).hexdigest()
                    regenerate_next = rejection == last_rejection
                    last_rejection = rejection
            saved_repair = None
            if storage is not None and repair_candidate is not None:
                saved_repair = {
                    "candidate": repair_candidate.model_dump(mode="json"),
                    "feedback": detail,
                    "feedback_history": feedback_history,
                    "rejected_candidates": rejected,
                    "pending_review": pending_review,
                    "replace_document": replace_document,
                    "last_rejection": last_rejection,
                    "regenerate_next": regenerate_next,
                }
                await save_json(storage, repair_key, saved_repair)
            semantic_rejection = isinstance(exc, QualityReviewError)
            if pending_review:
                raise
            if attempt == attempt_limit:
                # An unusable patch has produced no candidate to validate. Give
                # its full-document fallback one turn, even on the last attempt.
                if attempt > max_attempts or not (
                    replace_document or (review_repair_reserved and semantic_rejection)
                ):
                    if (
                        reviewing
                        and isinstance(exc, QualityReviewError)
                        and storage is not None
                        and saved_repair is not None
                        and refresh_feedback is None
                        and _actionable_stage_review(stage, repair_candidate, exc)
                        and await read_json(storage, repair_key, 5_000_000)
                        == saved_repair
                    ):
                        # The graph binds this draft to the failed command.
                        # Only a saved, readable candidate can resume here.
                        exc.recoverable_response = True
                    raise
                attempt_limit += 1
            if semantic_rejection:
                review_repair_reserved = False
            report_progress(
                progress,
                stage=stage,
                step="refining",
                message=f"Refining {stage} after validation and review",
            )
            if (
                repair_review_evidence is not None
                and repair_candidate is not None
                and isinstance(exc, QualityReviewError)
                and await repair_review_evidence(repair_candidate, exc)
            ):
                recheck_candidate = True
            else:
                current = (
                    regenerate(feedback_history)
                    if regenerate_next and not replace_document
                    else repair(
                        repair_candidate,
                        feedback_history,
                        replace_document=replace_document,
                    )
                )
    raise AssertionError("Unreachable generation attempt")
