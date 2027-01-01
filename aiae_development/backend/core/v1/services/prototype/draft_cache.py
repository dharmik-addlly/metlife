"""Generate, review and repair one draft, reusing only fully reviewed cached results.

Cache identities include the prompt, model, exact evidence and prior draft/feedback.
Retries reuse completed inventory/application drafts. Persistence still checks
current authority.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import partial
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
    _schema_contract,
    request_digest,
    single_revision_target,
    source_identity,
)
from core.v1.services.agents.runtime.evidence_scope import draft_sources
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    candidate_pointer,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    schema_error,
)
from core.v1.services.data_design.evidence import (
    compact_review_mapping,
    flow_prompt_sources,
)
from core.v1.services.data_design.flow_scope import pack_request_routes
from core.v1.services.data_design.schemas import EntityRelationshipDesign
from core.v1.services.delivery_stages.architecture_draft import draft_architecture
from core.v1.services.delivery_stages.architecture_review import (
    ArchitectureClaimHistory,
    apply_architecture_revision,
    apply_evidence_revision,
    architecture_repair_request,
    local_architecture_claims,
    review_architecture_claims,
    review_control_edit,
)
from core.v1.services.delivery_stages.fixture_groups import (
    draft_case_setups,
    draft_catalog_groups,
    fixture_groups,
    repair_fixture_groups,
)
from core.v1.services.delivery_stages.fixture_repair import (
    FixtureCatalogDraft,
    FixtureSeedDraft,
    InvalidFixtureRevisionError,
    SyntheticDatasetRevision,
    apply_fixture_revision,
    fixture_generation_request,
    fixture_revision_request,
)
from core.v1.services.delivery_stages.fixture_review import (
    REVIEW_BATCH_SIZE,
    EarlyFixtureReviews,
    FixtureRejection,
    fixture_thinking,
    review_fixture_batches,
)
from core.v1.services.delivery_stages.schemas import (
    ArchitectureDesign,
    ArchitectureEvidenceRevision,
    ArchitectureRevision,
    SyntheticDataset,
)
from core.v1.services.planning.design_contract import plan_design_sources
from core.v1.services.planning.review_scope import PlanReview, link_planning_rules
from core.v1.services.planning.revisions import (
    apply_obligation_revision,
    apply_task_revision,
    merge_prerequisite_patch,
    obligation_revision_request,
    prerequisite_patch_request,
    task_revision_request,
)
from core.v1.services.planning.schemas import (
    ObligationRevision,
    PlanningBundle,
    PlanningObligations,
    SetupRevision,
    TaskPlan,
    TaskPlanRevision,
    TestPrerequisites,
)
from core.v1.services.prototype.application_revision import (
    TRUNCATED_EDIT_FEEDBACK,
    InvalidApplicationRevisionError,
    PrototypeApplicationRevision,
    PrototypeContinuation,
    PrototypePlanRevision,
    PrototypeSyntaxRevision,
    apply_continuation,
    apply_plan_revision,
    apply_revision_with_anchor_repair,
    apply_syntax_revision,
    continuation_request,
    generate_plan_revision,
    has_document_end,
    nested_action_hint,
    plan_revision_request,
    revision_request,
    syntax_repair_span,
    syntax_revision_request,
    unfinished_application,
)
from core.v1.services.prototype.browser_review import (
    browser_probe_sha256,
    layout_source,
)
from core.v1.services.prototype.controls import assemble_controls
from core.v1.services.prototype.parallel_repair import repair_screens, screen_groups
from core.v1.services.prototype.patch_review import (
    ApplicationRejection,
    _prototype_patch_scope,
    application_fixes,
    browser_repair_context,
    combine_patch_findings,
    omitted_screen_fixes,
    patch_review_options,
    plan_patch_review,
    recurring_repair,
    repair_markup,
    reviewed_click_corrections,
)
from core.v1.services.prototype.revision_scope import (
    appearance_screen,
    validate_appearance,
)
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.screen_drafting import draft_independent_screens
from core.v1.services.prototype.screen_review import (
    GROUP_PROMPT,
    SHARED_HTML_PROMPT,
    SHARED_PROMPT,
    plan_checklist_screens,
    review_screens,
    review_source,
)
from core.v1.services.requirements.baseline_contract import (
    compact_scenario_rows,
    executable_cases,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import ConflictError, ProviderUnavailableError


def _refresh_browser_rejection(saved: dict) -> dict:
    """Recheck the same HTML once when the browser validator changes."""
    if (
        not saved.get("browser_finding")
        or saved.get("browser_probe_sha256") == browser_probe_sha256()
    ):
        return saved
    # Keep independent review findings, even if a later edit made no change.
    history = []
    notes = saved.get("feedback_history", [])
    if isinstance(notes, list):
        for note in notes:
            with suppress(ValidationError):
                ArtifactQualityReview.model_validate_json(note)
                history.append(note)
    return {
        "candidate": saved.get("candidate"),
        "feedback": history[-1] if history else "",
        "feedback_history": history,
        "pending_review": True,
        "rejected_candidates": saved.get("rejected_candidates", 0),
    }


def _has_application_review(history: list[str]) -> bool:
    """Keep correction evidence identical across pending review retries."""
    for note in reversed(history):
        with suppress(ValidationError):
            ArtifactQualityReview.model_validate_json(note)
            return True
    return False


def _current_review_edits(history: list[str]) -> tuple[list[str], list[str]]:
    """Retain current corrections and exact locations for sizing a plan patch."""
    for index in range(len(history) - 1, -1, -1):
        try:
            review = ArtifactQualityReview.model_validate_json(history[index])
        except ValidationError:
            continue
        # Inferred gaps cite /html while the reviewer often names the screen
        # and control. Group only when both identify the same requirement and control.
        subsequent = history[index + 1 :]
        if any(f.location.startswith("/html") for f in review.findings):
            return ["\n".join(application_fixes(review)), *subsequent], []
        findings = [f for f in review.findings if f.severity in {"blocker", "material"}]
        fixes = "\n".join(
            dict.fromkeys(
                f"{finding.location}: {finding.issue}\n{finding.correction}"
                for finding in findings
            )
        )
        locations = (
            [f.location for f in findings]
            if all(f.confidence == "high" for f in findings)
            and all(note == TRUNCATED_EDIT_FEEDBACK for note in subsequent)
            else []
        )
        return ([fixes, *subsequent] if fixes else history[index:]), locations
    return history, []


def _current_review_feedback(history: list[str]) -> list[str]:
    """Retain current review findings and subsequent structural failures."""
    return _current_review_edits(history)[0]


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


def _first_prototype_request(request: AIRequest) -> AIRequest:
    """Give new drafts implementation hints without changing review or repair inputs."""
    hint = render_prompt(
        "interactive_prototype/draft_cache_messages",
        "navigation_controls"
        if request.response_schema is PrototypeApplication
        else "demo_sign_in",
    )
    # Keep executable steps, outcomes and decisions. The presentation-only
    # walkthrough stays available to the independent reviewer.
    sources = []
    for source in request.sources:
        if source.category == "requirement_baseline":
            source = compact_scenario_rows(source, keep_headings=True)
        elif source.category == "data_mapping_feasibility":
            source = compact_review_mapping(source)
        else:
            source = executable_cases(source)
        sources.append(source)
    return replace(
        request,
        messages=(*request.messages, AIMessage(role="user", text=hint)),
        sources=tuple(sources),
    )


def _simple_screen_plan(plan: PrototypePlan) -> bool:
    """Limit lighter first reviews to small, single-role UI inventories."""
    return (
        0 < len(plan.screens) <= 5
        and 0 < len(plan.coverage) <= 5
        and not plan.criterion_coverage
        and not plan.open_decisions
        and all(row.disposition == "screens" for row in plan.coverage)
        and not any(screen.open_decisions for screen in plan.screens)
        and len({role for screen in plan.screens for role in screen.roles}) == 1
        and len({journey.actor for journey in plan.journeys}) == 1
    )


def _small_planning_output(output: BaseModel) -> bool:
    """Bound initial review cost only while the draft stays small."""
    if isinstance(output, PlanningObligations):
        return sum(len(c.acceptance_criteria) for c in output.criteria) <= 64
    return isinstance(output, TaskPlan) and len(output.tasks) <= 8


def _first_implementation_pass(
    request: AIRequest,
    originals: tuple[AISource, ...],
    planning_inputs: tuple[AISource, ...] = (),
) -> AIRequest:
    """Use the reviewed plan for drafting. Preserve originals for review and repair."""
    required = {
        PrototypePlan: {
            "context_package",
            "data_flow_design",
            "architecture_design",
            "test_case_baseline",
            "data_mapping_feasibility",
            "entity_relationship_design",
        },
        PrototypeApplication: {"prototype_screen_plan"},
        TaskPlan: {"planning_obligations"},
        ArchitectureDesign: {"data_flow_design", "entity_relationship_design"},
        SyntheticDataset: {"test_case_baseline", "entity_relationship_design"},
    }.get(request.response_schema)
    if not required or request.recovery:
        return request
    sources = draft_sources(request.sources, required, originals=originals)
    if request.response_schema is TaskPlan and not any(
        source.category.startswith("prior_") for source in sources
    ):
        sources = link_planning_rules(sources)
        if planning_inputs:
            sources = plan_design_sources(planning_inputs, sources)
    return replace(request, sources=sources)


def _implementation_request(request: AIRequest, *, simple: bool = False) -> AIRequest:
    """Trim diagram detail only for coding against a reviewed screen plan."""
    categories = {s.category for s in request.sources}
    if not {"prototype_screen_plan", "requirement_baseline"} <= categories:
        return request
    # Retain the step graph, paths, decisions, controls and relationships.
    # The plan binds visible fields to mappings. Reviews still see every field.
    omit = {"data_flow_design": ("workflows", "steps")}
    if "data_mapping_feasibility" in categories:
        omit["entity_relationship_design"] = ("entities", "data_controls")

    def compact(source: AISource) -> AISource:
        """Project an approved source to the fields this draft needs."""
        projection = omit.get(source.category)
        if (
            not projection
            or source.media_type != "application/json"
            or not isinstance(source.content, str)
        ):
            return source
        try:
            data = json.loads(source.content)
        except ValueError, RecursionError:
            return source
        if not isinstance(data, dict):
            return source
        key, retained = projection
        evidence = data.get("evidence", data)
        if (
            not isinstance(evidence, dict)
            or key not in evidence
            or not evidence.get(retained)
        ):
            return source
        del evidence[key]
        if source.category == "data_flow_design":
            # The reviewed screen plan owns navigation. The graph still supplies
            # the business steps, conditions, actual paths and exclusions.
            evidence.pop("required_views", None)
            evidence.pop("branch_key", None)
        return replace(
            source, content=json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        )

    # A reviewed single-role plan already binds the storage fields and screens.
    # Keep approved mappings, flow, tests, decisions and any original UI guidance.
    skip = {"architecture_design", "entity_relationship_design"} if simple else set()
    return replace(
        request,
        sources=tuple(compact(s) for s in request.sources if s.category not in skip),
    )


def _repair_request(
    request: AIRequest,
    candidate: BaseModel | None,
    feedback: list[str],
    *,
    resumed: bool = False,
) -> AIRequest:
    """Preserve review findings without sending conflicting repair instructions."""
    if isinstance(candidate, PrototypeApplication):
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
            render_prompt("interactive_prototype/draft_cache_messages", "guidance_when")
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


async def _apply_draft_response(
    provider: AIProvider,
    request: AIRequest,
    result: AIResult,
    candidate: BaseModel | None,
    feedback: list[str],
    usage: list[AIResult],
) -> BaseModel:
    """Resolve a full response or patch before changing the recovery checkpoint."""
    response = request.response_schema.model_validate(result.output)
    if isinstance(response, ObligationRevision):
        assert isinstance(candidate, PlanningObligations)
        return apply_obligation_revision(candidate, response)
    if isinstance(response, FixtureSeedDraft):
        return response.materialize()
    if isinstance(response, PrototypeApplication):
        return assemble_controls(response)
    if isinstance(response, PrototypeContinuation):
        assert isinstance(candidate, PrototypeApplication)
        return assemble_controls(apply_continuation(candidate, response))
    if (
        isinstance(response, TestPrerequisites)
        and isinstance(candidate, TestPrerequisites)
        and request.prompt_version.endswith("-patch")
    ):
        return merge_prerequisite_patch(request, candidate, response)
    if isinstance(response, PrototypePlanRevision):
        assert isinstance(candidate, PrototypePlan)
        return apply_plan_revision(candidate, response)
    if isinstance(response, PrototypeApplicationRevision):
        assert isinstance(candidate, PrototypeApplication)
        updated = await apply_revision_with_anchor_repair(
            provider, request, candidate, response, usage
        )
        if request.owner_patch_target:
            validate_appearance(
                candidate.html, updated.html, request.owner_patch_target
            )
        return updated
    if isinstance(response, PrototypeSyntaxRevision):
        assert isinstance(candidate, PrototypeApplication)
        span = syntax_repair_span(candidate.html, feedback)
        assert span is not None
        return apply_syntax_revision(candidate, span, response)
    if isinstance(response, SyntheticDatasetRevision):
        assert isinstance(candidate, SyntheticDataset)
        updated = apply_fixture_revision(candidate, response, request=request)
        if updated == candidate:
            raise InvalidFixtureRevisionError(
                "The edit left the dataset unchanged. Correct the affected "
                "records or setup using a different edit."
            )
        return updated
    if isinstance(response, ArchitectureEvidenceRevision):
        assert isinstance(candidate, ArchitectureDesign)
        return apply_evidence_revision(candidate, response, feedback)
    if isinstance(response, ArchitectureRevision):
        assert isinstance(candidate, ArchitectureDesign)
        binding = request.revision_binding
        return apply_architecture_revision(
            candidate,
            response,
            view_target=binding[1]
            if binding and binding[0] == "architecture_view"
            else None,
        )
    if isinstance(response, (TaskPlanRevision, SetupRevision)):
        assert isinstance(candidate, TaskPlan)
        return apply_task_revision(
            candidate, response, feedback, target=request.owner_patch_target
        )
    return response


def _application_correction_sources(
    sources: tuple[AISource, ...],
) -> tuple[AISource, ...]:
    """Keep all executable cases and resolve repeated mapping citations once."""
    return tuple(
        flow_prompt_sources((source,))[0]
        if source.category in {"data_mapping_feasibility", "data_source_catalog"}
        else executable_cases(source)
        for source in sources
    )


def _related_browser_failure(notes: list[str]) -> str | None:
    """Keep the other half of an alternating navigation and action failure."""
    navigation = (
        "Check the failed actions in their actual demo role and record context."
    )
    business = "Business interaction failed."
    if notes[-1].startswith(navigation):
        other = business
    elif notes[-1].startswith(business):
        other = navigation
    else:
        return None
    ids = set(re.findall(r"\bSCR-\d+\b", notes[-1]))
    for earlier in reversed(notes[:-1]):
        if earlier.startswith(other) and ids.intersection(
            re.findall(r"\bSCR-\d+\b", earlier)
        ):
            return render_prompt(
                "interactive_prototype/draft_cache_messages",
                "paired_browser_checks",
                earlier=earlier,
            )
    return None


def _business_failure_steps(detail: str) -> set[tuple[str, str]]:
    """Identify repeated check steps even when the observed value changes."""
    return set(
        re.findall(
            r"^Business interaction failed\. Check (\d+): [^\n]*?, step (\d+) \(",
            detail,
            re.M,
        )
    )


def _browser_failure_signatures(detail: str) -> frozenset[str]:
    """Build normalized signatures across business, navigation and layout failures."""
    signatures = {
        f"check:{num}:step:{step}" for num, step in _business_failure_steps(detail)
    }
    if detail.startswith("Navigation check failed."):
        screens = sorted(set(re.findall(r"\bSCR-\d+\b", detail)))
        signatures.add(f"nav:{','.join(screens)}" if screens else "nav:general")
    elif "layout" in detail.lower() or "viewport" in detail.lower():
        screens = sorted(set(re.findall(r"\bSCR-\d+\b", detail)))
        signatures.add(f"layout:{','.join(screens)}" if screens else "layout:general")
    return frozenset(signatures)


def _escalated_repair_level(current: str) -> str:
    """Escalate repeated or no-op prototype repairs without ever downgrading."""
    rank = {"low": 0, "medium": 1, "high": 2}
    return max(
        (
            current,
            gemini_config.GEMINI_COMPLEX_THINKING_LEVEL,
            gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        ),
        key=lambda level: rank.get(level, 1),
    )


def _application_repair(
    request: AIRequest,
    candidate: PrototypeApplication,
    feedback: list[str],
    browser_finding: str | None,
    layout: str | None = None,
) -> AIRequest:
    """Use syntax, browser or review evidence to select the smallest HTML repair."""
    if request.owner_patch_target and (
        excerpt := appearance_screen(candidate.html, request.owner_patch_target)
    ):
        guidance = render_prompt(
            "interactive_prototype/drafting_messages",
            "appearance_edit",
            screen=request.owner_patch_target,
        )
        visual_request = replace(
            request,
            sources=tuple(
                s
                for s in request.sources
                if s.category
                not in {
                    "data_flow_design",
                    "data_mapping_feasibility",
                    "data_source_catalog",
                    "entity_relationship_design",
                    "test_case_baseline",
                    "architecture_design",
                    "synthetic_dataset",
                    "implementation_plan",
                }
            ),
        )
        return revision_request(
            _repair_request(visual_request, candidate, [*feedback, guidance]),
            candidate,
            excerpt=excerpt,
            feedback=tuple(feedback),
        )
    if span := syntax_repair_span(candidate.html, feedback):
        return syntax_revision_request(request, candidate.html, span, feedback)
    notes = _current_review_feedback(feedback)
    if (
        notes[-1].startswith(
            ("The HTML document is incomplete", "Continue the unfinished HTML")
        )
        and not has_document_end(candidate.html)
        and "</head>" in candidate.html.lower()
        and any(s.category == "prototype_screen_plan" for s in request.sources)
    ):
        # Completing a cut-off body is still initial implementation. A plan
        # alone can omit the business rules that govern the missing handlers.
        return continuation_request(
            _first_prototype_request(_implementation_request(request)), candidate
        )
    repair_input = request
    excerpt = None
    if notes[-1].startswith(
        (
            "The browser could not parse the preview JavaScript. Check inline script ",
            "Browser alert/confirm/prompt calls are unavailable",
            "Browser storage and cookies are unavailable",
            "Start with the HTML doctype",
            "End at the closing </html> tag",
            "Expose prototypePreview.navigate",
        )
    ):
        repair_input = replace(
            request,
            sources=(),
            messages=(),
            thinking_level="low",
            system_instruction=render_prompt(
                "interactive_prototype/draft_cache_messages", "syntax_repair"
            ),
        )
        notes = notes[-1:]
    elif browser_finding or notes[-1].startswith(
        (
            "The sample sign-in journey did not reach its next screens.",
            "Check the failed actions in their actual demo role and record context.",
            "Business interaction failed.",
            "Guided walkthrough failed.",
            "Phone layout",
            "Preview overflows",
            "Put the real button or link",
            "The sample account",
            "The manual sign-in form",
            "Sign-in journey action",
            "The navigation click handler",
            "Show the primary journey",
            "Include exactly one data-screen-id",
            "The HTML document is incomplete",
        )
    ):
        plans = tuple(
            s for s in request.sources if s.category == "prototype_screen_plan"
        )
        if plans:
            repair_input = replace(request, sources=plans)
            if browser_finding and "Phone layout hides a row action" in browser_finding:
                repair_input = replace(
                    repair_input,
                    messages=(
                        *request.messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "interactive_prototype/draft_cache_messages",
                                "phone_row_repair",
                            ),
                        ),
                    ),
                )
            steps = _business_failure_steps(browser_finding or "")
            if steps:
                repair_input = replace(
                    repair_input,
                    system_instruction=render_prompt(
                        "interactive_prototype/draft_cache_messages", "browser_repair"
                    ),
                    prompt_version=request.prompt_version + "-business-check-v1",
                )
                if any(steps & _business_failure_steps(note) for note in notes[:-1]):
                    repair_input = replace(
                        repair_input,
                        thinking_level=_escalated_repair_level(
                            repair_input.thinking_level
                        ),
                        messages=(
                            *repair_input.messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "interactive_prototype/draft_cache_messages",
                                    "repeated_browser_failure",
                                ),
                            ),
                        ),
                    )
                else:
                    if gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL in {
                        "low",
                        "adaptive",
                    }:
                        repair_input = replace(repair_input, thinking_level="low")
                    if (
                        len(notes) == 1
                        and notes[-1] == browser_finding
                        and all(
                            line.startswith("Business interaction failed. Check ")
                            for line in browser_finding.splitlines()
                        )
                    ):
                        repair_input, excerpt = browser_repair_context(
                            repair_input, candidate.html, steps
                        )
            elif (
                len(notes) == 1
                and gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL in {"low", "adaptive"}
            ):
                repair_input = replace(repair_input, thinking_level="low")
            # Include only prior corrections to the failing action here.
            # Independent review still receives the full checklist.
            related = _related_browser_failure(notes)
            notes = notes[-1:]
            if related:
                notes.insert(0, related)
            fixes = []
            if steps:
                fixes, cases = reviewed_click_corrections(request, feedback, steps)
                if cases:
                    repair_input = replace(
                        repair_input, sources=(*repair_input.sources, cases)
                    )
            if fixes:
                notes.insert(
                    0,
                    render_prompt(
                        "interactive_prototype/draft_cache_messages",
                        "preserve_click",
                        corrections="\n".join(fixes),
                    ),
                )
            if browser_finding and browser_finding not in notes:
                notes.insert(0, browser_finding)
    else:
        scoped = request
        if layout and isinstance(layout, str) and len(layout) <= 4096:
            # A reviewer can explicitly cite the host's layout report. Only
            # its exact content-derived ID may satisfy that source selection.
            scoped = replace(request, sources=(*request.sources, layout_source(layout)))
        repair_input, _ = _prototype_patch_scope(scoped, feedback)
        if repair_input is scoped:
            repair_input = request
        if len(feedback) == 1:
            excerpt = repair_markup(request, repair_input, candidate.html)
        if (
            len(feedback) == 1
            and excerpt is not None
            and gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL in {"low", "adaptive"}
        ):
            repair_input = replace(repair_input, thinking_level="low")
        else:
            repair_input = _adaptive_prototype_repair(repair_input)
        # Match first-pass drafting. Independent review retains the UAT walkthrough.
        repair_input = replace(
            repair_input,
            sources=_application_correction_sources(repair_input.sources),
        )
    if len(notes) > 1 and notes[-1].startswith(
        ("The patch made no change.", "The patches made no change.")
    ):
        # The empty response is a symptom. Anchor the next edit to the actual
        # check that still fails instead of asking the model to fix a no-op.
        notes = [*notes[:-2], notes[-1], browser_finding or notes[-2]]
        if request.thinking_level == "low":
            repair_input = replace(
                repair_input,
                thinking_level=_escalated_repair_level(repair_input.thinking_level),
            )
    if browser_finding and (hint := nested_action_hint(candidate.html)):
        notes = [*notes[:-1], notes[-1] + "\n" + hint]
    return revision_request(
        _repair_request(repair_input, candidate, notes),
        candidate,
        excerpt=excerpt,
        feedback=tuple(notes),
    )


def _adaptive_prototype_repair(request: AIRequest) -> AIRequest:
    """Escalate adaptive low-budget prototype drafts for non-local repairs."""
    if (
        gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL == "adaptive"
        and request.thinking_level == "low"
    ):
        return replace(
            request, thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
        )
    return request


def _draft_repair(
    request: AIRequest,
    candidate: BaseModel | None,
    feedback: list[str],
    *,
    resumed: bool = False,
    browser_finding: str | None = None,
    layout: str | None = None,
) -> AIRequest:
    """Build a correction request from the saved draft and its review findings."""
    if isinstance(candidate, ArchitectureDesign):
        return architecture_repair_request(request, candidate, feedback)
    if isinstance(candidate, SyntheticDataset):
        return fixture_revision_request(request, candidate, feedback)
    if (
        isinstance(candidate, TestPrerequisites)
        and feedback
        and (patch := prerequisite_patch_request(request, candidate, feedback[-1]))
    ):
        return patch
    if isinstance(candidate, TaskPlan):
        return task_revision_request(
            request, candidate, _current_review_feedback(feedback)
        )
    notes = feedback
    if isinstance(candidate, PrototypePlan):
        repair_input, _ = _prototype_patch_scope(
            request, feedback, repair_plan=candidate
        )
        if (
            len(feedback) == 1
            and gemini_config.GEMINI_PROTOTYPE_THINKING_LEVEL in {"low", "adaptive"}
        ):
            repair_input = replace(repair_input, thinking_level="low")
        else:
            repair_input = _adaptive_prototype_repair(repair_input)
        corrections, locations = _current_review_edits(notes)
        return plan_revision_request(
            repair_input,
            candidate,
            corrections,
            locations=[
                candidate_pointer(location, "PrototypePlan") for location in locations
            ],
        )
    if isinstance(candidate, PrototypeApplication):
        return _application_repair(
            request,
            candidate,
            feedback,
            browser_finding,
            layout,
        )
    if isinstance(candidate, PlanningObligations):
        return obligation_revision_request(request, candidate, notes)
    repair_input = request
    if request.response_schema is TestPrerequisites:
        # Keep the initial cache identity so corrected evidence supersedes
        # the rejected audit even when the repair uses a higher budget.
        repair_input = replace(
            request, thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        )
    return _repair_request(repair_input, candidate, notes, resumed=resumed)


def _review_options(
    request: AIRequest,
    output: BaseModel,
    stage: str,
    subjects: dict,
    *,
    scoped: bool,
    require_coverage: bool,
    light_first_review: bool,
    first: bool,
) -> dict:
    """Only a small first review can use the normal reasoning budget."""
    options = {"coverage_subjects": subjects} if subjects else {}
    if stage == "architecture":
        options["thinking_level"] = (
            gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
        )
    if stage in {"architecture", "synthetic_data"} or (
        require_coverage and isinstance(output, (PrototypePlan, PrototypeApplication))
    ):
        options.update(require_candidate_quotes=True, enforce_source_inventory=False)
    if not first or gemini_config.GEMINI_REVIEW_THINKING_LEVEL != "high":
        return options
    if scoped and light_first_review and isinstance(output, PrototypeApplication):
        options["thinking_level"] = gemini_config.GEMINI_THINKING_LEVEL
    elif request.thinking_level == "medium" and (
        (light_first_review and _small_planning_output(output))
        or (
            scoped and isinstance(output, PrototypePlan) and _simple_screen_plan(output)
        )
    ):
        options["thinking_level"] = request.thinking_level
    return options


async def _check_draft(check: Callable, candidate: BaseModel) -> None:
    """Use the same validation for fresh, cached and resumed drafts."""
    checked = check(candidate)
    if isawaitable(checked):
        await checked


def _saved_revision_base(request: AIRequest) -> BaseModel | None:
    """Load only compatible, generated artifacts from this version's evidence."""
    category = {
        TaskPlan: "prior_implementation_plan",
        SyntheticDataset: "prior_synthetic_dataset",
        ArchitectureDesign: "prior_architecture_design",
    }.get(request.response_schema)
    if not category:
        return None
    prior = next((s for s in request.sources if s.category == category), None)
    if prior is None:
        return None
    with suppress(ValidationError):
        if request.response_schema is TaskPlan:
            return PlanningBundle.model_validate_json(prior.content).plan
        candidate = request.response_schema.model_validate_json(prior.content)
        if isinstance(candidate, SyntheticDataset) and (
            candidate.origin != "generated"
            or any(isinstance(row, str) for row in candidate.scenario_coverage)
        ):
            return None
        return candidate
    return None


def _rejection_digest(candidate: BaseModel, detail: str) -> str:
    """Bind rejection feedback to the exact candidate for retry cycle detection."""
    return hashlib.sha256(
        (candidate.model_dump_json() + "\0" + detail).encode()
    ).hexdigest()


def _review_anchor(scope: str, error: QualityReviewError) -> str:
    """Bind the rejected locations and evidence to one complete review scope."""
    return hashlib.sha256(
        json.dumps([scope, error.unresolved.defect_anchors()]).encode()
    ).hexdigest()


def _resume_application_review(
    candidate: BaseModel, saved: dict
) -> ApplicationRejection | None:
    """Reuse only a full verdict bound to this exact draft and review contract."""
    if (
        isinstance(candidate, PrototypeApplication)
        and saved.get("full_application_review") is True
        and not saved.get("pending_review")
        and saved.get("last_rejection")
        == _rejection_digest(candidate, saved["feedback"])
    ):
        with suppress(ValidationError):
            review = ArtifactQualityReview.model_validate_json(saved["feedback"])
            return ApplicationRejection(candidate, review)
    return None


def _fixture_checkpoint(
    candidate: BaseModel,
    fixture_rejection: FixtureRejection | None,
    fixture_review_scope: str | None,
) -> dict:
    """Keep the last verified review base separate from an unreviewed patch."""
    if not fixture_rejection or not fixture_review_scope:
        return {}
    fields: dict = {"fixture_review_scope": fixture_review_scope}
    if fixture_rejection.dataset is not candidate:
        fields["fixture_review_base"] = fixture_rejection.dataset.model_dump(
            mode="json"
        )
    return fields


def _resume_fixture_review(
    candidate: SyntheticDataset, request: AIRequest, saved: dict, scope: str
) -> FixtureRejection | None:
    """An invalid patch may follow the verdict without changing the dataset."""
    if saved.get("fixture_review_scope") != scope:
        return None
    for note in reversed(saved.get("feedback_history", [])):
        if _rejection_digest(candidate, note) not in saved.get("rejection_history", []):
            continue
        with suppress(ValidationError):
            review = ArtifactQualityReview.model_validate_json(note)
            return FixtureRejection(request, candidate, review)
    return None


async def _review_patch(
    provider: AIProvider,
    focused: tuple[AIRequest, PrototypeApplication | PrototypePlan, set[str], str],
    review_context: AIRequest,
    required: set[str],
    previous_review: ApplicationRejection | None,
    history: list[str],
    storage: ArtifactStorage | None,
    options: dict,
    usage: list[AIResult],
    full_review: Callable[[], Awaitable[AIResult]],
    *,
    complete_focus: str | None = None,
) -> AIResult:
    """Preserve only verified unchanged claims across consecutive patch reviews."""
    context, excerpt, affected, focus = focused
    pending = (
        {d.pending_decision for d in previous_review.review.decision_checks}
        if previous_review
        else set()
    )

    async def recheck() -> AIResult:
        """Require the same decision coverage on a wider fallback review."""
        result = await full_review()
        if pending and not pending <= {
            d.pending_decision for d in result.output.decision_checks
        }:
            usage.append(result)
            raise InvalidReviewResponseError()
        return result

    try:
        result = await review_artifact(
            provider,
            context,
            excerpt,
            focus=complete_focus or focus,
            required_coverage_ids=affected,
            include_generation_contract=False,
            resume_coverage=True,
            storage=storage,
            **patch_review_options(options, affected, required),
        )
    except QualityReviewError as issue:
        # All owners, the full candidate and every original source were already
        # reviewed under the full criteria. An uncertain repair scope keeps
        # the complete evidence on the next edit.
        if complete_focus and pending <= {
            d.pending_decision for d in issue.review.decision_checks
        }:
            raise
        previous = (
            previous_review.review
            if previous_review
            else ArtifactQualityReview.model_validate_json(history[-1])
        )
        _, targets = _prototype_patch_scope(review_context, [issue.detail], trim=False)
        combined = combine_patch_findings(previous, issue.review, affected, required)
        if not targets or not targets <= affected or combined is None:
            usage.extend(issue.usage)
            return await recheck()
        failure = QualityReviewError(combined)
        failure.usage = issue.usage
        raise failure from issue
    if pending and not pending <= {
        d.pending_decision for d in result.output.decision_checks
    }:
        usage.append(result)
        return await recheck()
    return result


def _drafting_progress(
    stage: str,
    progress: ProgressReporter | None,
    request: AIRequest,
    current: AIRequest,
    step: str,
    message: str,
    status: Literal["running", "completed"] = "running",
) -> None:
    """Report the milestones for the stage that owns this draft."""
    if stage == "prototype":
        label = (
            "screen plan"
            if request.response_schema is PrototypePlan
            else "interactive preview"
        )
        if status == "completed":
            message = {
                "cached": f"Reused the reviewed {label}",
                "generating": f"{label.capitalize()} drafted",
                "validating": f"{label.capitalize()} checks passed",
                "reviewing": f"{label.capitalize()} review complete",
            }[step]
        else:
            message = {
                "cached": f"Reused the reviewed {label}",
                "generating": f"Preparing the {label}",
                "validating": f"Checking the {label}",
                "reviewing": f"Reviewing the {label} against approved requirements",
            }[step]
            if step == "generating" and current.response_schema in (
                PrototypePlanRevision,
                PrototypeApplicationRevision,
                PrototypeContinuation,
                PrototypeSyntaxRevision,
            ):
                message = f"Patching the {label}"
    if stage == "synthetic_data":
        if status == "completed":
            message = {
                "cached": "Reused the reviewed test dataset",
                "generating": "Test fixtures drafted",
                "validating": "Fixture checks passed",
                "reviewing": "Fixture review complete",
            }[step]
        else:
            message = {
                "cached": "Reused the reviewed test dataset",
                "generating": "Preparing fixtures for the executable test cases",
                "validating": "Checking fixture rows and approved case prerequisites",
                "reviewing": "Reviewing the fixtures against the approved test cases",
            }[step]
            if (
                step == "generating"
                and current.response_schema is SyntheticDatasetRevision
            ):
                message = "Patching the affected test records and case setups"
    if stage in {"prototype", "architecture", "synthetic_data"}:
        report_progress(
            progress, stage=stage, step=step, message=message, status=status
        )


def _regenerate(request: AIRequest, feedback: list[str]) -> AIRequest:
    """Start from approved evidence after a repair reproduced its rejection."""
    notes = _current_review_feedback(feedback)
    messages = (
        *request.messages,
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


def _draft_failure(
    error: ProviderUnavailableError | ValidationError,
    request: AIRequest,
    current: AIRequest,
    repair_candidate: BaseModel | None,
    *,
    reviewing: bool,
) -> tuple[ProviderUnavailableError, BaseModel | None, bool]:
    """Classify recoverable draft failures and salvage truncated application HTML."""
    if isinstance(error, ValidationError) and current.response_schema not in (
        ArchitectureRevision,
        ArchitectureEvidenceRevision,
        ObligationRevision,
        TaskPlanRevision,
        SetupRevision,
        PrototypePlanRevision,
        PrototypeApplicationRevision,
        PrototypeContinuation,
        PrototypeSyntaxRevision,
        SyntheticDatasetRevision,
    ):
        raise error
    exc = (
        error
        if isinstance(error, ProviderUnavailableError)
        else schema_error(request.response_schema, error, None, "merged_revision")
    )
    pending_review = isinstance(exc, InvalidReviewResponseError)
    if (
        not reviewing
        and current.response_schema is SyntheticDatasetRevision
        and isinstance(error, (ValidationError, StructuredResponseError))
    ):
        issues = (
            error.diagnostics["issues"]
            if isinstance(error, StructuredResponseError)
            else []
        )
        exc = InvalidFixtureRevisionError(
            "Return a smaller valid revision against the unchanged base. "
            "Use cell_edits for individual values."
            + (" Schema errors: " + json.dumps(issues[:5]) if issues else "")
        )
    if (
        not reviewing
        and current.response_schema in (TaskPlanRevision, ObligationRevision)
        and isinstance(error, StructuredResponseError)
        and error.error_code == "provider_output_truncated"
    ):
        exc = ProviderUnavailableError(
            "provider_invalid_response",
            message="Patch cut off. Return only the changed items.",
        )
    if current.response_schema is PrototypeSyntaxRevision and (
        isinstance(error, ValidationError)
        or (
            isinstance(error, StructuredResponseError)
            and error.error_code == "provider_output_truncated"
        )
    ):
        exc = InvalidApplicationRevisionError(
            "The syntax repair was invalid. Return only the corrected fragment."
        )
    if (
        not reviewing
        and isinstance(exc, StructuredResponseError)
        and exc.error_code == "provider_output_truncated"
    ):
        if current.response_schema is PrototypeApplication:
            repair_candidate = unfinished_application(exc.raw_response)
            if repair_candidate is None:
                raise error
            exc = InvalidApplicationRevisionError(
                "Continue the unfinished HTML from its final unique anchor. "
                "Preserve the existing prefix and close the document."
            )
        elif current.response_schema in (
            PrototypePlanRevision,
            PrototypeApplicationRevision,
            PrototypeContinuation,
        ):
            exc = InvalidApplicationRevisionError(TRUNCATED_EDIT_FEEDBACK)
    if exc.error_code != "provider_invalid_response":
        if not (reviewing and exc.recoverable):
            raise error
        pending_review = True
    return exc, repair_candidate, pending_review


async def _restored_fixture(
    candidate: SyntheticDataset,
    saved: dict,
    review: AIRequest,
    check: Callable,
    review_sources: Callable[[], tuple[AISource, ...]] | None,
    review_scope: Callable[[BaseModel, dict, tuple[AISource, ...]], str],
) -> FixtureRejection | None:
    """Recover a reviewed base after an intermediate patch failed validation."""
    try:
        base = SyntheticDataset.model_validate(
            saved.get("fixture_review_base", candidate)
        )
        await _check_draft(check, base)
    except ValidationError:
        return None
    except ProviderUnavailableError as error:
        if error.error_code != "provider_invalid_response":
            raise
        return None
    supplemental = review_sources() if review_sources else ()
    return _resume_fixture_review(
        base,
        replace(review, sources=(*review.sources, *supplemental)),
        saved,
        review_scope(base, {}, supplemental),
    )


async def _validated_cache(
    storage: ArtifactStorage | None,
    key: str,
    request: AIRequest,
    check: Callable,
    reviewed: bool,
    scope: Callable[[BaseModel], str],
    *,
    refresh_feedback: str | None,
) -> tuple[BaseModel | None, str | None, bool]:
    """Recover editable data separately from the exact current review verdict."""
    if storage is None or refresh_feedback is not None:
        return None, None, False
    cached = await read_json(storage, key, 5_000_000)
    if cached is None:
        return None, None, False
    try:
        output = request.response_schema.model_validate(
            cached["candidate"] if reviewed else cached
        )
    except ValidationError, KeyError, TypeError:
        return None, None, False
    try:
        await _check_draft(check, output)
        return output, None, not reviewed or cached.get("review_scope") == scope(output)
    except ValidationError, KeyError, TypeError:
        return None, None, False
    except ProviderUnavailableError as error:
        if error.error_code != "provider_invalid_response":
            raise
        if isinstance(
            output,
            (
                PrototypePlan,
                PrototypeApplication,
                ArchitectureDesign,
                SyntheticDataset,
                TaskPlan,
            ),
        ):
            return output, getattr(error, "detail", error.message), False
        return None, None, False


@dataclass
class _SavedRepair:
    """Validated, editable draft state. No saved feedback can grant approval."""

    data: dict
    candidate: BaseModel
    history: list[str]
    rejected: int
    rejection_history: list[str]
    regenerate: bool


def _read_repair(
    saved: dict | None,
    request: AIRequest,
    review_contract: str,
    *,
    scoped: bool,
    invalid_cache: BaseModel | None,
) -> _SavedRepair | None:
    """Validate an entire checkpoint before replacing any active repair state."""
    if not saved:
        return None
    if (
        scoped
        and invalid_cache is not None
        and saved.get("candidate") == invalid_cache.model_dump(mode="json")
    ):
        return None
    if saved.get("contract") != review_contract:
        # A policy change invalidates feedback, while the editable draft survives.
        saved = {
            "candidate": saved.get("candidate"),
            "feedback": "",
            "pending_review": True,
        }
    elif scoped and request.response_schema is PrototypeApplication:
        saved = _refresh_browser_rejection(saved)
    try:
        candidate = request.response_schema.model_validate(saved["candidate"])
        detail = saved["feedback"]
        history = saved.get("feedback_history", [detail])
        rejected = int(saved.get("rejected_candidates", 0))
    except ValidationError, KeyError, ValueError, TypeError, OverflowError:
        return None
    if (
        not isinstance(detail, str)
        or not isinstance(history, list)
        or (not history and saved.get("pending_review") is not True)
        or not all(isinstance(item, str) for item in history)
        or rejected < 0
    ):
        return None
    previous = saved.get("rejection_history", [saved.get("last_rejection")])
    hashes = (
        [h for h in previous[-8:] if isinstance(h, str) and len(h) == 64]
        if isinstance(previous, list)
        else []
    )
    regenerate = (
        not isinstance(
            candidate,
            (
                PrototypePlan,
                PrototypeApplication,
                SyntheticDataset,
                TaskPlan,
                TestPrerequisites,
            ),
        )
        and saved.get("regenerate_next") is True
    )
    return _SavedRepair(saved, candidate, history, rejected, hashes, regenerate)


def _saved_screen_findings(
    saved: _SavedRepair, scope: str
) -> ArtifactQualityReview | None:
    """Reuse missed-fix feedback only for the exact rejected plan and evidence."""
    detail = saved.data["feedback"]
    if saved.data.get("last_rejection") != _rejection_digest(saved.candidate, detail):
        return None
    with suppress(ValidationError):
        review = ArtifactQualityReview.model_validate_json(detail)
        if _review_anchor(scope, QualityReviewError(review)) in saved.rejection_history:
            return review
    return None


def _recover_evidence_review(detail: str, enabled: bool) -> QualityReviewError | None:
    """Recover a structured rejection only when the stage can repair its evidence."""
    if enabled:
        with suppress(ValidationError):
            return QualityReviewError(ArtifactQualityReview.model_validate_json(detail))
    return None


def _restore_screen_review(
    restored: _SavedRepair,
    scoped: bool,
    focus: str | None,
    subjects: Callable[[BaseModel], dict] | None,
    sources: Callable[[], tuple[AISource, ...]] | None,
    scope_for: Callable[[BaseModel, dict, tuple[AISource, ...]], str],
) -> dict[str, ArtifactQualityReview]:
    """Restore exact screen findings only after a completed rejected plan review."""
    candidate, saved = restored.candidate, restored.data
    if not (
        scoped
        and isinstance(candidate, PrototypePlan)
        and focus is not None
        and saved.get("last_rejection")
        and not saved.get("pending_review")
    ):
        return {}
    scope = scope_for(
        candidate, subjects(candidate) if subjects else {}, sources() if sources else ()
    )
    verdict = _saved_screen_findings(restored, scope)
    return {scope: verdict} if verdict else {}


def _resumed_plan_review(
    candidate: BaseModel,
    saved: dict,
    coverage_subjects: Callable | None,
    review_sources: Callable | None,
    scope: Callable,
) -> PlanReview | None:
    """Restore only a rejected plan whose exact evidence and verdict still match."""
    if (
        not isinstance(candidate, TaskPlan)
        or not coverage_subjects
        or not saved.get("failed_plan_scope")
        or saved.get("pending_review")
        or saved.get("last_rejection")
        != _rejection_digest(candidate, saved["feedback"])
    ):
        return None
    subjects = coverage_subjects(candidate)
    supplemental = review_sources() if review_sources else ()
    if scope(candidate, subjects, supplemental) != saved["failed_plan_scope"]:
        return None
    try:
        verdict = ArtifactQualityReview.model_validate_json(saved["feedback"])
    except ValidationError:
        return None
    # The same checks as a live correction select changed items and their
    # dependents. Ambiguity falls back to reviewing all subjects.
    return PlanReview(candidate.model_copy(deep=True), subjects, supplemental, verdict)


async def _resume_fixture_checks(
    candidate: BaseModel,
    saved: dict,
    review: AIRequest | None,
    check: Callable,
    review_sources: Callable | None,
    review_scope: Callable,
    feedback_history: list[str],
) -> tuple[FixtureRejection | None, str | None, str, bool]:
    """Recheck saved fixture constraints before paying for another repair."""
    detail = saved["feedback"]
    pending_review = saved.get("pending_review") is True
    fixture_rejection = fixture_review_scope = None
    # Older checkpoints lack the validation phase. Recognize the original
    # constraint and named-record diagnostics without treating a rejected
    # semantic review or a malformed patch as a local validation failure.
    fixture_constraint_failure = isinstance(candidate, SyntheticDataset) and (
        saved.get("fixture_validation_failed") is True
        or detail.startswith(("[{'table':", '[{"table":'))
        or re.match(r"TC-\d{3,} must seed named prerequisite records: ", detail)
        or (
            "The edit left the dataset unchanged." in detail
            and any(
                note.startswith(("[{'table':", '[{"table":'))
                or re.match(
                    r"TC-\d{3,} must seed named prerequisite records: ", note
                )
                for note in feedback_history
            )
        )
    )
    if review is not None and saved.get("fixture_review_scope"):
        fixture_rejection = await _restored_fixture(
            candidate,
            saved,
            review,
            check,
            review_sources,
            review_scope,
        )
        fixture_review_scope = saved["fixture_review_scope"]
    if fixture_constraint_failure and not pending_review:
        # The saved error belongs to an older validation pass. Rebuild the
        # repair instruction from the current check, retaining independent
        # findings even if a local validator now accepts the candidate.
        feedback_history[:] = [
            note
            for note in feedback_history
            if note != detail
            and not note.startswith(("[{'table':", '[{"table":'))
            and not re.match(r"TC-\d{3,} must seed named prerequisite records: ", note)
        ]
        try:
            await _check_draft(check, candidate)
        except ProviderUnavailableError as error:
            if error.error_code != "provider_invalid_response":
                raise
            detail = getattr(error, "detail", error.message)
            feedback_history.append(detail)
        else:
            detail = ""
            pending_review = True
    return fixture_rejection, fixture_review_scope, detail, pending_review


def _report_fixture_failure(
    exc: ProviderUnavailableError,
    detail: str,
    attempt: int,
    pending_review: bool,
    progress: ProgressReporter | None,
    stage: str,
) -> None:
    """Keep a failed case's identifiers and repair phase in progress events."""
    reason = (
        "case or catalog review"
        if isinstance(exc, QualityReviewError)
        else "invalid patch"
        if isinstance(exc, InvalidFixtureRevisionError)
        else "row or relationship constraints"
        if detail.startswith('[{"table":')
        else "case prerequisites"
        if "TC-" in detail
        else "response validation"
    )
    case_ids = sorted(set(re.findall(r"\bTC-\d{3,}\b", detail)))
    exc.fixture_diagnostic = {
        "phase": reason,
        "case_ids": case_ids,
        "entity_ids": sorted(set(re.findall(r"\bENT-\d{3,}\b", detail))),
        "attempt": attempt,
    }
    if not pending_review:
        report_progress(
            progress,
            stage=stage,
            step="refining",
            message=f"Fixture repair needed after {reason}"
            + (f" for {len(case_ids)} cases." if case_ids else "."),
            revision_task_ids=case_ids or None,
        )


def _review_context(
    request: AIRequest,
    independent_review: AIRequest | None,
    output: BaseModel,
    previous_candidate: BaseModel | None,
    feedback_history: list[str],
    supplemental: tuple[AISource, ...],
    *,
    stage: str,
    prototype: bool,
    previous_review: ApplicationRejection | None,
    incremental: bool,
) -> tuple[AIRequest, set[str] | None]:
    """Bind review evidence and reminders to the entire change since rejection."""
    review_context = independent_review or request
    if incremental:
        review_context = replace(
            review_context,
            messages=(
                *review_context.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "shared/quality_review_messages", "incremental_plan"
                    ),
                ),
            ),
        )
    if isinstance(output, PrototypeApplication) and (
        previous_review or _has_application_review(feedback_history)
    ):
        # The first independent review saw both representations.
        # Retain all executable cases when checking a correction.
        review_context = replace(
            review_context,
            sources=_application_correction_sources(review_context.sources),
        )
    checklist_screens = None
    # Carry the findings into both full and focused checks.
    if feedback_history and (
        independent_review is None or prototype or isinstance(output, TaskPlan)
    ):
        notes = (
            _current_review_feedback(feedback_history)
            if prototype or (stage == "planning" and supplemental)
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
        checklist_screens = plan_checklist_screens(
            output, previous_candidate, feedback_history
        )
    if supplemental:
        review_context = replace(
            review_context,
            sources=(*review_context.sources, *supplemental),
        )
    return review_context, checklist_screens


def _initial_draft_request(
    current: AIRequest,
    request: AIRequest,
    original_documents: tuple[AISource, ...],
    *,
    recheck: bool,
    first_application: bool,
    light_first_review: bool,
    planning_inputs: tuple[AISource, ...] = (),
) -> AIRequest:
    """Narrow evidence for first drafts while preserving resumed review inputs."""
    if recheck:
        return current
    if current is request and (original_documents or planning_inputs):
        current = _first_implementation_pass(
            request, original_documents, planning_inputs
        )
    if first_application and request.response_schema is PrototypeApplication:
        draft = _implementation_request(
            current,
            simple=light_first_review
            and current.response_schema is PrototypeApplication,
        )
        categories = {s.category for s in draft.sources}
        if {"prototype_screen_plan", "data_mapping_feasibility"} <= categories:
            # Draft UI against the reviewed plan and mappings; keep architecture
            # and raw source catalogs on the full request for independent review.
            draft = replace(
                draft,
                sources=tuple(
                    s
                    for s in draft.sources
                    if s.category not in {"data_source_catalog", "architecture_design"}
                ),
            )
        return draft
    return current


def _draft_identity(
    request: AIRequest,
    stage: str,
    focus: str | None,
    prototype_scope: str | None,
    edit_prior: bool,
    revision_base: BaseModel | None,
    review_messages: tuple[AIMessage, ...] | None,
) -> str:
    """Keep generation inputs and human feedback independent of review policy."""
    return request_digest(
        request,
        None,
        contract="draft-v6",
        stage=stage,
        reviewed=focus is not None,
        prototype_scope=prototype_scope,
        edit_prior=edit_prior,
        prior=hashlib.sha256(revision_base.model_dump_json().encode()).hexdigest()
        if revision_base is not None
        else None,
        feedback=[
            (m.role, m.text, m.questions_with_replies) for m in review_messages or ()
        ],
    )


def _writer_request(
    current: AIRequest,
    request: AIRequest,
    fixture_request: Callable[[AIRequest], AIRequest],
    *,
    first_pass: bool,
) -> AIRequest:
    """Apply the generation contract only to its matching draft type."""
    if current.response_schema is SyntheticDataset:
        return fixture_request(current)
    if first_pass and current.response_schema is request.response_schema:
        return _first_prototype_request(current)
    return current


async def _generate_candidate(
    provider: AIProvider,
    current: AIRequest,
    candidate: BaseModel | None,
    feedback: list[str],
    usage: list[AIResult],
    storage: ArtifactStorage | None,
    required: set[str] | None,
    *,
    recovery: bool,
) -> tuple[BaseModel, AIResult]:
    """Select the architecture writer or the provider and apply the response once."""
    call = replace(current, recovery=recovery)
    if current.response_schema is ArchitectureDesign:
        # Only baseline requirements belong in the design's coverage table.
        # Owner questions are checked separately in the whole-design review.
        requirements = {key for key in required or () if key.startswith("REQ-")}
        result = await draft_architecture(provider, storage, requirements, call)
    elif current.response_schema is PrototypePlanRevision and isinstance(
        candidate, PrototypePlan
    ):
        result = await generate_plan_revision(provider, call, candidate)
    else:
        if current.response_schema is ArchitectureRevision:
            call = pack_request_routes(call)
        result = await provider.generate(call)
    usage.append(result)
    output = await _apply_draft_response(
        provider, current, result, candidate, feedback, usage
    )
    return output, result


def _applied_screen_revision(
    previous: ApplicationRejection | None,
    candidate: BaseModel | None,
    current: AIRequest,
    result: AIResult,
    usage: list[AIResult],
) -> PrototypeApplicationRevision | None:
    """Only an unmodified edit list proves the scope of a screen correction."""
    if (
        previous is not None
        and candidate is previous.base
        and current.response_schema is PrototypeApplicationRevision
        and usage[-1] is result
    ):
        return PrototypeApplicationRevision.model_validate(result.output)
    return None


def _use_catalog_groups(
    current: AIRequest,
    model: EntityRelationshipDesign,
    required: set[str] | None,
) -> bool:
    """Split large initial catalogs once there are enough tables and cases."""
    return (
        current.response_schema is SyntheticDataset
        and len(required or ()) >= 3 * REVIEW_BATCH_SIZE
        and len(model.entities) >= 6
    )


def _pending_setup_request(
    request: AIRequest,
    current: AIRequest,
    candidate: BaseModel,
    required: set[str] | None,
    model: EntityRelationshipDesign | None,
) -> AIRequest | None:
    """Restore the full baseline when a table repair supplied only a case slice."""
    if (
        model is None
        or not isinstance(candidate, SyntheticDataset)
        or len(candidate.scenario_coverage) >= len(required or ())
    ):
        return None
    if current.response_schema is FixtureCatalogDraft:
        return current
    return fixture_generation_request(request, allow_series=True)


def _fixture_writer_request(
    base: AIRequest,
    required: set[str] | None,
    batch_fixtures: bool,
    has_model: bool,
    rejected: int,
) -> AIRequest:
    """Rebuild the same case setup requests when resuming a saved catalog."""
    initial = fixture_generation_request(base, allow_series=len(required or ()) >= 16)
    if not (batch_fixtures and has_model and not rejected):
        return initial
    return replace(
        initial,
        response_schema=FixtureCatalogDraft,
        system_instruction=initial.system_instruction
        + "\n\n"
        + render_prompt("synthetic_test_data/fixture_messages", "catalog_draft"),
        fixture_case_ids=tuple(sorted(required or ())),
    )


async def _review_architecture(
    provider: AIProvider,
    request: AIRequest,
    draft: ArchitectureDesign,
    subjects: dict,
    storage: ArtifactStorage | None,
    usage: list[AIResult],
    focus: str,
    passed: dict[str, set[str]],
    check_design: partial,
    history: ArchitectureClaimHistory | None,
) -> None:
    """Keep small designs in one call and split only larger diagrams."""
    if len(subjects) > 32:
        await review_architecture_claims(
            provider,
            request,
            draft,
            subjects,
            storage,
            usage,
            focus,
            passed,
            cross_review=partial(check_design, coverage_subjects=None),
            history=history,
        )
    elif history is not None and storage is not None:
        usage.append(
            await history.review_small(
                storage, request, provider, focus, draft, subjects, check_design
            )
        )
    else:
        usage.append(await check_design())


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
    planning_inputs: tuple[AISource, ...] = (),
    edit_prior: bool = True,
    required_coverage_ids: set[str] | None = None,
    coverage_subjects: Callable[[BaseModel], dict[str, tuple[str, str]]] | None = None,
    review_subset: Callable[[BaseModel, dict], dict] | None = None,
    recheck_rejected: Callable[[str], bool] | None = None,
    review_messages: tuple[AIMessage, ...] | None = None,
    review_request: AIRequest | None = None,
    review_sources: Callable[[], tuple[AISource, ...]] | None = None,
    repair_review_evidence: Callable[[BaseModel, QualityReviewError], Awaitable[bool]]
    | None = None,
    refresh_feedback: str | None = None,
    reserve_review_repair: bool = False,
    prototype_scope: str | None = None,
    original_documents: tuple[AISource, ...] = (),
    screen_designs: tuple[AISource, ...] = (),
    light_first_review: bool = False,
    prepared_inventory: Callable[[AIRequest], Awaitable[AIResult | None]] | None = None,
    fixture_model: EntityRelationshipDesign | None = None,
    early_fixtures: EarlyFixtureReviews | None = None,
    on_checked: Callable[[BaseModel], None] | None = None,
    review_plan: Callable | None = None,
    cache_check: Callable | None = None,
    precheck: Callable[[PrototypeApplication, str], Awaitable[None]] | None = None,
    architecture_history: ArchitectureClaimHistory | None = None,
    affected_screens: set[str] | None = None,
    repair_checkpoint: Callable[[], dict] | None = None,
    restore_repair: Callable[[dict], None] | None = None,
) -> BaseModel:
    """Reuse a checked draft. Only intermediate evidence can skip its own review."""

    current = request

    def drafting_progress(
        step: str, message: str, status: Literal["running", "completed"] = "running"
    ) -> None:
        """Report the current generation or repair step for this draft."""
        _drafting_progress(stage, progress, request, current, step, message, status)

    repair = partial(_draft_repair, request)

    independent_review = review_request or (
        replace(request, messages=review_messages)
        if review_messages is not None
        else None
    )
    prototype = request.response_schema in (PrototypePlan, PrototypeApplication)
    scoped = prototype and prototype_scope is not None
    revision_base = initial_candidate if prototype else None

    passed_claims: dict[str, set[str]] = {}
    draft_id = _draft_identity(
        request,
        stage,
        focus,
        prototype_scope,
        edit_prior,
        revision_base,
        review_messages,
    )
    key = f"prototype-cache/{draft_id}.json"
    review_contract = request_digest(
        independent_review or request,
        None,
        draft=draft_id,
        required_ids=sorted(required_coverage_ids or ()),
        focus=focus,
        independent=independent_review is not None,
        screen_review=[
            SHARED_HTML_PROMPT
            if request.response_schema is PrototypeApplication
            else SHARED_PROMPT,
            GROUP_PROMPT,
            "scope-before-packing-v1",
        ]
        if scoped
        else None,
        claims=(
            render_prompt(
                "interactive_prototype/draft_cache_messages", "architecture_claims"
            ),
            render_prompt(
                "interactive_prototype/draft_cache_messages", "architecture_permissions"
            ),
            gemini_config.GEMINI_THINKING_LEVEL,
        )
        if stage == "architecture"
        else None,
        subject_review=("plan-groups-v1" if review_plan is not None else "plan-v2")
        if request.response_schema is TaskPlan
        else bool(coverage_subjects),
        review_prompt=review_request.system_instruction
        if review_request is not None
        else artifact_review_prompt(request.response_schema.__name__),
        review_model=gemini_config.GEMINI_REVIEW_MODEL,
        review_thinking=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        review_schema=_schema_contract(ArtifactQualityReview)
        if focus is not None
        else None,
        light_first_review=light_first_review,
    )

    def review_scope(
        candidate: BaseModel, subjects: dict, supplemental: tuple[AISource, ...]
    ) -> str:
        """Bind the verdict to the validated output, coverage and evidence."""
        return hashlib.sha256(
            json.dumps(
                [
                    review_contract,
                    hashlib.sha256(candidate.model_dump_json().encode()).hexdigest(),
                    subjects,
                    *(
                        [
                            render_prompt(
                                "synthetic_test_data/fixture_messages", "batch_review"
                            ),
                            REVIEW_BATCH_SIZE,
                        ]
                        if batch_fixtures
                        else []
                    ),
                    type(provider).__module__ + "." + type(provider).__qualname__,
                    [source_identity(source) for source in supplemental],
                ],
                sort_keys=True,
            ).encode()
        ).hexdigest()

    fixture_review = (
        request.response_schema is SyntheticDataset
        and review_request is not None
        and bool(required_coverage_ids)
        and any(s.category == "test_case_baseline" for s in review_request.sources)
    )
    batch_fixtures = (
        fixture_review and len(required_coverage_ids or ()) > REVIEW_BATCH_SIZE
    )
    fixture_rejection: FixtureRejection | None = None
    fixture_review_scope = None
    cached_candidate, cached_defect, valid = await _validated_cache(
        storage,
        key,
        request,
        cache_check or check,
        focus is not None,
        lambda output: review_scope(
            output,
            coverage_subjects(output) if coverage_subjects else {},
            review_sources() if review_sources else (),
        ),
        refresh_feedback=refresh_feedback,
    )
    if valid:
        assert cached_candidate is not None
        drafting_progress("cached", "Reused the reviewed solution design", "completed")
        return cached_candidate
    if refresh_feedback is not None:
        current = repair(None, [refresh_feedback])
    rejected = 0
    browser_finding = None
    browser_finding_streak = 0
    browser_failure_counts: dict[str, int] = {}
    feedback_history = [] if refresh_feedback is None else [refresh_feedback]
    repair_candidate = cached_candidate or initial_candidate
    recheck_candidate = repair_candidate is not None
    if cached_defect is not None:
        feedback_history = [cached_defect]
        rejected = 1
        current = repair(cached_candidate, feedback_history)
        recheck_candidate = False
    elif (
        revision_base is not None
        and (review_messages or scoped)
        and edit_prior
        and cached_candidate is None
        and refresh_feedback is None
    ):
        feedback_history = [
            "Apply changes from the current approved inputs and review comments. "
            "Keep unrelated behavior unchanged."
        ]
        current = repair(revision_base, feedback_history)
        recheck_candidate = False
    current = _initial_draft_request(
        current,
        request,
        original_documents if focus is not None else (),
        recheck=recheck_candidate,
        first_application=scoped and cached_defect is None and refresh_feedback is None,
        light_first_review=light_first_review,
        planning_inputs=planning_inputs,
    )
    if repair_candidate is None and (base := _saved_revision_base(request)):
        # Keep prior identity in the cache key. The patch builder supplies the
        # editable content once, without the enclosing plan or its old inputs.
        repair_candidate = base
        repair = partial(
            _draft_repair,
            replace(
                request,
                sources=tuple(
                    s for s in request.sources if not s.category.startswith("prior_")
                ),
            ),
        )
        if review_messages:
            feedback_history = [
                "Apply current review comments and recorded decisions. "
                "Preserve unaffected items and their identifiers."
            ]
            target = single_revision_target(review_messages)
            if isinstance(base, ArchitectureDesign):
                current = architecture_repair_request(
                    request,
                    base,
                    feedback_history,
                    view_target=target,
                    owner_comments=review_messages,
                )
            else:
                current = repair(base, feedback_history)
        else:
            # A refreshed upstream input can leave this deliverable valid.
            recheck_candidate = True
    # Working copies survive a provider or reviewer change. Only the exact
    # contract key above can reuse a completed review.
    repair_key = key + ".repair.json"
    if scoped:
        scope = f"{prototype_scope}:{request.response_schema.__name__}"
        repair_key = (
            "prototype-cache/"
            + hashlib.sha256(scope.encode()).hexdigest()
            + ".repair.json"
        )
    application_rejection: ApplicationRejection | None = None
    saved_review = None
    saved_screen_findings = {}
    resume_catalog = False
    last_rejection = None
    rejection_history: list[str] = []
    regenerate_next = False
    plan_review: PlanReview | None = None
    if storage is not None and refresh_feedback is None:
        restored = _read_repair(
            await read_json(storage, repair_key, 5_000_000),
            request,
            review_contract,
            scoped=scoped,
            invalid_cache=cached_candidate if cached_defect is not None else None,
        )
        if restored:
            try:
                saved = restored.data
                candidate = restored.candidate
                saved_screen_findings = _restore_screen_review(
                    restored,
                    scoped,
                    focus,
                    coverage_subjects,
                    review_sources,
                    review_scope,
                )
                rejected = restored.rejected
                feedback_history = restored.history
                if saved.get("browser_finding") in feedback_history:
                    browser_finding = saved["browser_finding"]
                    raw_streak = saved.get("browser_finding_streak", 0)
                    if isinstance(raw_streak, int) and not isinstance(raw_streak, bool):
                        browser_finding_streak = max(0, raw_streak)
                    raw_counts = saved.get("browser_failure_counts")
                    if isinstance(raw_counts, dict):
                        browser_failure_counts = {
                            str(k): v
                            for k, v in raw_counts.items()
                            if isinstance(v, int) and not isinstance(v, bool) and v > 0
                        }
                last_rejection = saved.get("last_rejection")
                rejection_history = restored.rejection_history
                repair_candidate = candidate
                regenerate_next = restored.regenerate
                plan_review = _resumed_plan_review(
                    candidate, saved, coverage_subjects, review_sources, review_scope
                )
                (
                    fixture_rejection,
                    fixture_review_scope,
                    detail,
                    pending_review,
                ) = await _resume_fixture_checks(
                    candidate,
                    saved,
                    review_request if fixture_review else None,
                    check,
                    review_sources,
                    review_scope,
                    feedback_history,
                )
                recheck_candidate = pending_review or (
                    recheck_rejected is not None and recheck_rejected(detail)
                )
                application_rejection = _resume_application_review(candidate, saved)
                if not recheck_candidate:
                    current = (
                        _regenerate(request, feedback_history)
                        if regenerate_next
                        else repair(
                            candidate,
                            feedback_history,
                            resumed=True,
                            browser_finding=browser_finding,
                            layout=saved.get("layout")
                            if application_rejection
                            else None,
                        )
                    )
                resume_catalog = (
                    batch_fixtures
                    and fixture_model is not None
                    and isinstance(candidate, SyntheticDataset)
                    and len(candidate.scenario_coverage)
                    < len(required_coverage_ids or ())
                    and pending_review
                    and saved.get("pending_setups") is True
                )
                saved_review = _recover_evidence_review(
                    detail, repair_review_evidence is not None
                )
            except ValidationError, KeyError, ValueError, TypeError:
                pass
            if restore_repair is not None:
                restore_repair(saved)
    if (
        saved_review is not None
        and repair_candidate is not None
        and repair_review_evidence is not None
        and await repair_review_evidence(repair_candidate, saved_review)
    ):
        recheck_candidate = True
    review_repair_reserved = reserve_review_repair
    rejected_reviews: dict[str, ArtifactQualityReview] = {}
    nudged = False
    attempt_limit = max_attempts
    partial_plan_base: PrototypePlan | None = None
    attempt = 0

    def fixture_request(base: AIRequest) -> AIRequest:
        """Apply the current candidate and repair scope to the fixture writer."""
        return _fixture_writer_request(
            base,
            required_coverage_ids,
            batch_fixtures,
            fixture_model is not None,
            rejected,
        )

    async def save_pending(candidate: BaseModel, *, catalog: bool = False) -> None:
        """Keep an exact draft if validation or review needs a later retry."""
        if storage is not None:
            await save_json(
                storage,
                repair_key,
                {
                    "contract": review_contract,
                    "candidate": candidate.model_dump(mode="json"),
                    "feedback": feedback_history[-1] if feedback_history else "",
                    "feedback_history": feedback_history,
                    "rejected_candidates": rejected,
                    "pending_review": True,
                    **({"pending_setups": True} if catalog else {}),
                    "rejection_history": rejection_history,
                    **_fixture_checkpoint(
                        candidate, fixture_rejection, fixture_review_scope
                    ),
                    **(repair_checkpoint() if repair_checkpoint else {}),
                },
            )

    # A structural or browser fix before the first model review does not
    # consume the simple preview's review budget. Resumed reviews stay strict.
    new_preview = (
        scoped
        and light_first_review
        and request.response_schema is PrototypeApplication
        and not (
            repair_candidate or feedback_history or request.recovery or last_rejection
        )
    )
    while attempt < attempt_limit:
        attempt += 1
        reviewing = replayed = False
        checking_fixture = False
        layout = None
        review_id = None
        previous_review, application_rejection = application_rejection, None
        previous_candidate = repair_candidate
        revision = None
        focused = None
        try:
            if recheck_candidate and repair_candidate is not None:
                recheck_candidate = False
                output = repair_candidate
                current = fixture_request(request) if resume_catalog else request
                resume_catalog = False
            elif (
                batch_fixtures
                and fixture_model is not None
                and not rejected
                and _use_catalog_groups(current, fixture_model, required_coverage_ids)
            ):
                current = fixture_request(current)
                output = await draft_catalog_groups(
                    provider, current, fixture_model, usage, storage, review_contract
                )
            elif (
                isinstance(repair_candidate, SyntheticDataset)
                and current.response_schema is SyntheticDatasetRevision
                and not current.owner_patch_target
                and (
                    batches := fixture_groups(
                        repair_candidate, feedback_history, request
                    )
                )
            ):
                report_progress(
                    progress,
                    stage=stage,
                    step="generating",
                    message=f"Repairing {len(batches)} independent groups of cases.",
                )
                output = await repair_fixture_groups(
                    provider,
                    request,
                    repair_candidate,
                    batches,
                    usage,
                    storage=storage,
                    scope=review_contract,
                )
            elif (
                previous_review is not None
                and repair_candidate is previous_review.base
                and current.response_schema is PrototypeApplicationRevision
                and not current.owner_patch_target
                and (groups := screen_groups(previous_review.review))
            ):
                report_progress(
                    progress,
                    stage=stage,
                    step="generating",
                    message=f"Correcting {len(groups)} groups of screens in parallel",
                )
                output, revision = await repair_screens(
                    provider,
                    previous_review.base,
                    previous_review.review,
                    groups,
                    lambda base, note: _application_repair(request, base, [note], None),
                    usage,
                    storage=storage,
                    scope=review_contract,
                )
                if output == repair_candidate:
                    raise InvalidApplicationRevisionError(
                        "The patches made no change. Try a different edit."
                    )
            else:
                drafting_progress(
                    "generating",
                    "Updating the affected architecture components"
                    if current.response_schema
                    in (ArchitectureRevision, ArchitectureEvidenceRevision)
                    else "Designing the application architecture",
                )
                current = _writer_request(
                    current,
                    request,
                    fixture_request,
                    first_pass=scoped and attempt == 1,
                )
                output = None
                if (
                    scoped
                    and current.response_schema is PrototypeApplication
                    and attempt == 1
                    and not (
                        repair_candidate
                        or feedback_history
                        or edit_prior
                        or rejected
                        or last_rejection
                    )
                ):
                    output = await draft_independent_screens(
                        provider,
                        current,
                        storage,
                        review_contract,
                        usage,
                        screen_designs,
                    )
                if (
                    prepared_inventory is not None
                    and current.response_schema is PrototypePlan
                    and attempt == 1
                    and repair_candidate is None
                    and not feedback_history
                    and (prepared := await prepared_inventory(current))
                ):
                    output = PrototypePlan.model_validate(prepared.output)
                if output is None:
                    output, result = await _generate_candidate(
                        provider,
                        current,
                        repair_candidate,
                        feedback_history,
                        usage,
                        storage,
                        required_coverage_ids,
                        recovery=rejected > 0 or last_rejection is not None,
                    )
                    revision = _applied_screen_revision(
                        previous_review, repair_candidate, current, result, usage
                    )
                drafting_progress(
                    "generating", "Application architecture drafted", "completed"
                )
                if (
                    prototype
                    and rejected
                    and repair_candidate is not None
                    and output == repair_candidate
                ):
                    raise InvalidApplicationRevisionError(
                        "The patch made no change. Try a different edit."
                    )
            # Retain the previous base for structural failures. A patch with only
            # addressable citation errors can be completed with a row edit.
            if not isinstance(output, ArchitectureDesign) or repair_candidate is None:
                repair_candidate = output
            if scoped or isinstance(output, TaskPlan):
                # Persist before browser checks or the parallel prerequisite
                # audit so interrupted checks resume from the same candidate.
                await save_pending(output)
            drafting_progress(
                "validating",
                "Checking architecture references and requirements coverage",
            )
            try:
                setup_request = batch_fixtures and _pending_setup_request(
                    request, current, output, required_coverage_ids, fixture_model
                )
                if setup_request:
                    # Group checkpoints refer to these exact row numbers. Retain
                    # the catalog until the merged dataset reaches review.
                    await save_pending(output, catalog=True)
                    output = await draft_case_setups(
                        provider,
                        setup_request,
                        output,
                        fixture_model,
                        required_coverage_ids or set(),
                        usage,
                        storage,
                        review_contract,
                        early=early_fixtures if attempt == 1 and not rejected else None,
                        defer_named_repairs=True,
                    )
                    repair_candidate = output
                if (
                    precheck is not None
                    and browser_finding
                    and not recheck_candidate
                    and isinstance(output, PrototypeApplication)
                    and isinstance(previous_candidate, PrototypeApplication)
                    and previous_candidate.html != output.html
                ):
                    await precheck(output, browser_finding)
                if cached_defect is not None or output is not cached_candidate:
                    checking_fixture = isinstance(output, SyntheticDataset)
                    await _check_draft(check, output)
                    checking_fixture = False
                    if browser_finding and isinstance(output, PrototypeApplication):
                        # The complete browser gate just passed on this HTML.
                        # Keep independent review findings and user feedback.
                        feedback_history = [
                            note for note in feedback_history if note != browser_finding
                        ]
                        browser_finding = None
                        browser_finding_streak = 0
            except ProviderUnavailableError as failure:
                if isinstance(output, ArchitectureDesign) and local_architecture_claims(
                    output, getattr(failure, "detail", failure.message)
                ):
                    repair_candidate = output
                raise
            except ConflictError:
                if isinstance(output, PrototypeApplication) and not scoped:
                    await save_pending(output)
                raise
            repair_candidate = output
            drafting_progress(
                "validating",
                "Architecture references and coverage checked",
                "completed",
            )
            drafting_progress(
                "reviewing", "Reviewing the solution design against approved inputs"
            )
            if on_checked is not None:
                on_checked(output)
            subjects = coverage_subjects(output) if coverage_subjects else {}
            pending_subjects = (
                review_subset(output, subjects) if review_subset else subjects
            )
            supplemental = review_sources() if review_sources is not None else ()
            incremental = False
            if focus is not None:
                review_id = review_scope(output, subjects, supplemental)
                if current is not request and review_id in rejected_reviews:
                    replayed = True
                    raise QualityReviewError(rejected_reviews[review_id])
                # A partial patch can leave an entire requested screen untouched.
                # Spend at most one remaining attempt on just those controls.
                # Review the combined change against the original rejected plan.
                if partial_plan_base is not None:
                    previous_candidate, partial_plan_base = partial_plan_base, None
                elif (
                    scoped
                    and current.response_schema is PrototypePlanRevision
                    and isinstance(previous_candidate, PrototypePlan)
                    and isinstance(output, PrototypePlan)
                    and attempt < attempt_limit
                    and (
                        prior := (saved_screen_findings | rejected_reviews).get(
                            review_scope(previous_candidate, subjects, supplemental)
                        )
                    )
                    and (
                        missed := omitted_screen_fixes(
                            previous_candidate, output, prior
                        )
                    )
                ):
                    partial_plan_base = previous_candidate
                    remaining = prior.model_copy(update={"findings": missed})
                    current = repair(output, [remaining.model_dump_json()])
                    report_progress(
                        progress,
                        stage=stage,
                        step="generating",
                        message="Completing missed screen-plan changes before review",
                    )
                    continue
                if (
                    plan_review is not None
                    and current.response_schema is TaskPlanRevision
                    and isinstance(output, TaskPlan)
                    and pending_subjects == subjects
                ):
                    pending_subjects = plan_review.pending(
                        output,
                        subjects,
                        supplemental,
                        (independent_review or request).sources,
                    )
                    incremental = pending_subjects != subjects
            review_options = _review_options(
                request,
                output,
                stage,
                pending_subjects,
                scoped=scoped,
                require_coverage=required_coverage_ids is not None,
                light_first_review=light_first_review,
                first=new_preview
                if isinstance(output, PrototypeApplication)
                else not (
                    rejected or feedback_history or last_rejection or revision_base
                ),
            )
            new_preview = False
            if focus is not None:
                review_context, checklist_screens = _review_context(
                    request,
                    independent_review,
                    output,
                    previous_candidate,
                    feedback_history,
                    supplemental,
                    stage=stage,
                    prototype=prototype,
                    previous_review=previous_review,
                    incremental=incremental,
                )
                if not scoped and not isinstance(output, TaskPlan):
                    await save_pending(output)
                reviewing = True
                review_context = replace(
                    review_context, recovery=rejected > 0 or last_rejection is not None
                )

                architecture_review = (
                    isinstance(output, ArchitectureDesign) and required_coverage_ids
                )
                fixture_targets = (
                    fixture_rejection.affected_cases(
                        review_context, output, required_coverage_ids
                    )
                    if fixture_rejection
                    and isinstance(output, SyntheticDataset)
                    and required_coverage_ids
                    else None
                )
                if fixture_review and fixture_rejection and fixture_targets is None:
                    report_progress(
                        progress,
                        stage=stage,
                        step="reviewing",
                        message="Rechecking all cases because the changes or findings "
                        "cannot be isolated safely.",
                    )
                if fixture_review and not (batch_fixtures or fixture_targets):
                    review_options["thinking_level"] = fixture_thinking(
                        output, review_context, required_coverage_ids
                    )
                check_design = partial(
                    review_artifact,
                    provider,
                    replace(
                        review_context,
                        sources=tuple(map(review_source, review_context.sources)),
                    )
                    if isinstance(output, (PrototypeApplication, PrototypePlan))
                    else review_context,
                    output,
                    focus=focus,
                    required_coverage_ids=required_coverage_ids,
                    review_instruction=review_request.system_instruction
                    if review_request is not None
                    else None,
                    include_generation_contract=independent_review is None,
                    resume_coverage=True,
                    storage=storage,
                    **review_options,
                )

                if (
                    previous_review
                    and revision
                    and isinstance(output, PrototypeApplication)
                    and required_coverage_ids
                ):
                    focused = previous_review.focused_review(
                        review_context, output, revision, required_coverage_ids
                    )

                if scoped and current.response_schema is PrototypePlanRevision:
                    focused = plan_patch_review(
                        review_context,
                        previous_candidate,
                        output,
                        feedback_history,
                        required_coverage_ids or set(),
                    )
                control_review = None
                if (
                    isinstance(output, ArchitectureDesign)
                    and isinstance(previous_candidate, ArchitectureDesign)
                    and current.response_schema is ArchitectureRevision
                    and rejected >= 1
                ):
                    control_review = await review_control_edit(
                        provider,
                        review_context,
                        previous_candidate,
                        output,
                        feedback_history,
                        storage,
                    )
                if control_review is not None:
                    usage.append(control_review)
                elif focused:
                    # Shared edits with open decisions can already require the
                    # entire application. Keep the edits and decision checklist,
                    # and use the independent full review criteria on that pass.
                    complete_application = (
                        isinstance(output, PrototypeApplication)
                        and independent_review is not None
                        and review_request is None
                        and focused[1] == output
                        and focused[2] == required_coverage_ids
                        and focused[0].sources == review_context.sources
                    )
                    # The shared review cache cannot validate the extra decision
                    # checklist. Store a fallback pass only after that validation
                    # in the draft cache below.
                    if previous_review and previous_review.review.decision_checks:
                        check_design = partial(check_design, storage=None)
                    usage.append(
                        await _review_patch(
                            provider,
                            focused,
                            review_context,
                            required_coverage_ids,
                            previous_review,
                            feedback_history,
                            storage,
                            review_options,
                            usage,
                            check_design,
                            complete_focus=focus if complete_application else None,
                        )
                    )
                elif architecture_review:
                    drafting_progress(
                        "reviewing",
                        "Checking components and requirements across both views",
                    )
                    await _review_architecture(
                        provider,
                        review_context,
                        output,
                        subjects,
                        storage,
                        usage,
                        focus,
                        passed_claims,
                        check_design,
                        architecture_history,
                    )
                elif (
                    scoped
                    and required_coverage_ids
                    and isinstance(output, (PrototypePlan, PrototypeApplication))
                ):
                    effective_affected = affected_screens
                    if (
                        effective_affected is None
                        and isinstance(output, PrototypeApplication)
                        and isinstance(previous_candidate, PrototypeApplication)
                        and previous_candidate.html != output.html
                        and (
                            previous_review is not None or initial_candidate is not None
                        )
                    ):
                        from core.v1.services.prototype.patch_review import (
                            _ScreenMarkup,
                        )

                        old_markup = _ScreenMarkup(previous_candidate.html)
                        new_markup = _ScreenMarkup(output.html)
                        if (
                            old_markup.screens.keys() == new_markup.screens.keys()
                            and old_markup.shared_content()
                            == new_markup.shared_content()
                            and old_markup.bindings == new_markup.bindings
                        ):
                            changed_ids = {
                                sid
                                for sid in new_markup.screens
                                if old_markup.screens[sid] != new_markup.screens[sid]
                            }
                            if 0 < len(changed_ids) < len(new_markup.screens):
                                effective_affected = changed_ids
                    await review_screens(
                        provider,
                        review_context,
                        output,
                        storage,
                        usage,
                        check_design,
                        affected=effective_affected,
                        designs=screen_designs,
                        checklist_screens=checklist_screens,
                        prior_review=previous_review.review
                        if previous_review and feedback_history
                        else None,
                    )
                elif review_plan is not None and isinstance(output, TaskPlan):
                    await review_plan(output, pending_subjects, check_design)
                elif batch_fixtures or fixture_targets:
                    await review_fixture_batches(
                        provider,
                        review_context,
                        output,
                        required_coverage_ids,
                        storage,
                        usage,
                        progress,
                        affected=fixture_targets,
                        previous=fixture_rejection,
                        early=early_fixtures if attempt == 1 and not rejected else None,
                    )
                else:
                    usage.append(await check_design())
                reviewing = False
                drafting_progress(
                    "reviewing", "Solution design review complete", "completed"
                )
            if storage is not None:
                payload = {
                    "candidate": output.model_dump(mode="json"),
                    "review_scope": review_id,
                }
                writes = [
                    save_json(
                        storage,
                        key,
                        output.model_dump(mode="json") if focus is None else payload,
                    )
                ]
                if stage != "architecture" and focus is not None:
                    writes.append(
                        save_json(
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
                    )
                await asyncio.gather(*writes)
                if not scoped:
                    await storage.delete(repair_key)
            return output
        except (ProviderUnavailableError, ValidationError) as error:
            exc, repair_candidate, pending_review = _draft_failure(
                error, request, current, repair_candidate, reviewing=reviewing
            )
            if (
                (reviewing or replayed)
                and review_id is not None
                and isinstance(exc, QualityReviewError)
            ):
                # Keep failures local to this repair budget. They cannot grant a pass.
                rejected_reviews[review_id] = exc.review
                if isinstance(repair_candidate, TaskPlan):
                    plan_review = PlanReview(
                        repair_candidate.model_copy(deep=True),
                        dict(subjects),
                        supplemental,
                        exc.review,
                    )
            if (scoped or fixture_review) and isinstance(exc, QualityReviewError):
                usage.extend(exc.usage)
            detail = getattr(exc, "detail", exc.message)
            if fixture_review:
                _report_fixture_failure(
                    exc, detail, attempt, pending_review, progress, stage
                )
            # Preserve the scope when an anchored patch itself is rejected.
            invalid_patch = isinstance(
                exc, (InvalidApplicationRevisionError, InvalidFixtureRevisionError)
            ) or (prototype and isinstance(error, ValidationError))
            if getattr(exc, "browser_check", False):
                new_signatures = _browser_failure_signatures(detail)
                if not pending_review:
                    if new_signatures:
                        for sig in new_signatures:
                            browser_failure_counts[sig] = (
                                browser_failure_counts.get(sig, 0) + 1
                            )
                        if len(browser_failure_counts) > 32:
                            oldest = next(iter(browser_failure_counts))
                            browser_failure_counts.pop(oldest)
                        browser_finding_streak = max(
                            browser_failure_counts[sig] for sig in new_signatures
                        )
                    else:
                        browser_finding_streak = 0
                browser_finding = detail
            elif not invalid_patch:
                browser_finding = None
                browser_finding_streak = 0
                browser_failure_counts = {}
            repeated_patch = False
            if not pending_review:
                rejected += 1
                if isinstance(exc, QualityReviewError):
                    feedback_history = (
                        [refresh_feedback] if refresh_feedback is not None else []
                    )
                elif browser_finding and _business_failure_steps(detail):
                    # Keep one previous occurrence across saved repair attempts.
                    # The request builder needs it to switch strategies.
                    matches = [note for note in feedback_history if note == detail]
                    if len(matches) > 1:
                        feedback_history.remove(detail)
                else:
                    feedback_history = [
                        note for note in feedback_history if note != detail
                    ]
                feedback_history.append(detail)
                if isinstance(exc, QualityReviewError):
                    feedback_history.extend(
                        recurring_repair(previous_review, exc.review)
                    )
                if repair_candidate is not None:
                    exc.rejected_candidate_hash = hashlib.sha256(
                        repair_candidate.model_dump_json().encode()
                    ).hexdigest()
                    rejection = _rejection_digest(repair_candidate, detail)
                    if reviewing and isinstance(exc, QualityReviewError) and review_id:
                        # The review scope includes the complete candidate,
                        # evidence, supplemental sources and review contract.
                        # Keep exact verdict hashes for restoration separately.
                        anchor = _review_anchor(review_id, exc)
                        if anchor in rejection_history:
                            exc.retry_stopped = True
                        rejection_history = [*rejection_history[-7:], anchor]
                    # An A → B → A cycle has already failed on these exact
                    # bytes and findings. Keep the editable candidate for retry.
                    repeated_patch = (
                        prototype
                        or isinstance(
                            repair_candidate,
                            (
                                SyntheticDataset,
                                ArchitectureDesign,
                                TaskPlan,
                                TestPrerequisites,
                            ),
                        )
                    ) and rejection in rejection_history
                    rejection_history = [*rejection_history[-7:], rejection]
                    regenerate_next = (
                        not prototype
                        and rejection == last_rejection
                        and not isinstance(
                            repair_candidate,
                            (
                                ArchitectureDesign,
                                SyntheticDataset,
                                TaskPlan,
                                TestPrerequisites,
                            ),
                        )
                    )
                    last_rejection = rejection
            if (
                scoped
                and reviewing
                and isinstance(exc, QualityReviewError)
                and isinstance(repair_candidate, PrototypeApplication)
            ):
                application_rejection = ApplicationRejection(
                    repair_candidate, exc.review
                )
                layout = next(
                    (
                        s.content
                        for s in supplemental
                        if s.category == "prototype_layout"
                        and isinstance(s.content, str)
                    ),
                    None,
                )
            if (
                fixture_review
                and reviewing
                and isinstance(exc, QualityReviewError)
                and isinstance(repair_candidate, SyntheticDataset)
            ):
                fixture_rejection = FixtureRejection(
                    review_context, repair_candidate, exc.review
                )
                fixture_review_scope = review_scope(
                    repair_candidate, subjects, supplemental
                )
            saved_repair = None
            if storage is not None and repair_candidate is not None:
                saved_repair = {
                    "contract": review_contract,
                    "candidate": repair_candidate.model_dump(mode="json"),
                    "feedback": detail,
                    **(
                        {
                            "browser_finding": browser_finding,
                            "browser_finding_streak": browser_finding_streak,
                            "browser_failure_counts": browser_failure_counts,
                            "browser_probe_sha256": browser_probe_sha256(),
                        }
                        if browser_finding
                        else {}
                    ),
                    "feedback_history": feedback_history,
                    "rejected_candidates": rejected,
                    "pending_review": pending_review,
                    **({"fixture_validation_failed": True} if checking_fixture else {}),
                    "last_rejection": last_rejection,
                    "full_application_review": application_rejection is not None,
                    **({"layout": layout} if layout else {}),
                    **(
                        {"failed_plan_scope": review_id}
                        if reviewing
                        and isinstance(exc, QualityReviewError)
                        and isinstance(repair_candidate, TaskPlan)
                        else {}
                    ),
                    "rejection_history": rejection_history,
                    "regenerate_next": regenerate_next,
                    **_fixture_checkpoint(
                        repair_candidate, fixture_rejection, fixture_review_scope
                    ),
                    **(repair_checkpoint() if repair_checkpoint else {}),
                }
                await save_json(storage, repair_key, saved_repair)
            semantic_rejection = isinstance(exc, QualityReviewError)
            if (
                not pending_review
                and getattr(exc, "browser_check", False)
                and browser_finding_streak >= 4
            ):
                exc.retry_stopped = True
            if exc.retry_stopped:
                raise
            if replayed:
                if nudged or attempt >= attempt_limit:
                    raise
                nudged = True
                regenerate_next = False
            elif pending_review or repeated_patch:
                raise
            if prototype and repair_candidate is None and attempt >= 2:
                # No parseable response to patch. Bound retries of the initial request.
                raise
            if attempt == attempt_limit:
                # Allow one extra edit for an unusable patch, never a rewrite.
                if attempt > max_attempts or not (
                    invalid_patch or (review_repair_reserved and semantic_rejection)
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
                    _regenerate(request, feedback_history)
                    if regenerate_next
                    else repair(
                        repair_candidate,
                        feedback_history,
                        browser_finding=browser_finding,
                        layout=layout,
                    )
                )
                if replayed:
                    current = replace(
                        current,
                        messages=(
                            *current.messages,
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "shared/quality_review_messages",
                                    "repeated_candidate",
                                ),
                            ),
                        ),
                    )
    raise AssertionError("Unreachable generation attempt")
