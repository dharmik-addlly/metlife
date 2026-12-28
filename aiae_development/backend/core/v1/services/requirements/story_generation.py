"""Plan capability coverage, then expand stories and tests independently.

Each model task has one clear outcome. The application checks stable identities and
combines results; business scope and policy remain evidence-grounded model decisions.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Callable, Mapping
from dataclasses import replace
from functools import partial
from time import perf_counter
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.contracts import (
    combine_results as _combine,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.evidence_scope import (
    SUPPLEMENTAL_DOCUMENTS,
    draft_sources,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
    candidate_pointer,
    case_gap_owner,
    merge_group_reviews,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import (
    DeliveryPriority,
    PriorityRecommendation,
    RequirementImplementationDetailOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    RequirementScenarioOutput,
    StructuredOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.data_design.complexity import (
    simple_application_design as simple_case_design,
)
from core.v1.services.data_design.evidence import (
    compact_flow_sources,
    flow_prompt_sources,
    indexed_flow_prompt,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.requirements.baseline_contract import (
    CaseInstructionReview,
    DependencyReview,
    StoryDependencyError,
    case_instruction_issues,
    case_on_hold,
    compact_scenario_rows,
    context_has_no_open_items,
    is_internal_dependency,
    merge_case_revision,
    require_acyclic_story_dependencies,
    require_instruction_patch,
    require_no_new_owner_decisions,
    scope_scenarios,
)
from core.v1.services.requirements.case_design import case_design_sources
from core.v1.services.requirements.story_checks import scoped_messages
from core.v1.services.requirements.story_checks import validate_story as check_story
from core.v1.services.requirements.story_review import (
    review_story_patch,
    story_review_instruction,
    story_review_request,
)
from core.v1.services.requirements.story_scope import (
    bounded_context_draft,
    compact_sources,
    covers_inventory,
    explicit_context_ids,
    small_story_inventory,
    unchanged_assumptions,
    writer_sources,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import MAX_WORK_ITEM_TITLE_LENGTH
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

_OUTCOME_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b")
_CHUNK_ATTEMPTS = 3
_RETRYABLE_CHUNK_ERRORS = {"provider_invalid_response", "provider_output_truncated"}


class StoryTitle(StructuredOutput):
    """Replace only an oversized title in a structurally valid story."""

    title: str = Field(min_length=1, max_length=MAX_WORK_ITEM_TITLE_LENGTH)


class PlannedStory(StructuredOutput):
    """One independently deliverable capability and its unresolved decisions."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    title: str = Field(min_length=1)
    outcome: str = Field(min_length=1)
    priority: DeliveryPriority
    priority_recommendation: PriorityRecommendation | None
    source_references: list[Annotated[str, Field(min_length=1)]] = Field(min_length=1)
    unresolved_decisions: list[str]
    exclusive_context_sections: list[str] = Field(default_factory=list)
    answer_ids: list[str] = Field(default_factory=list)
    context_sections: list[str] = Field(default_factory=list)


class StoryPlan(StructuredOutput):
    """Inventory every capability before writing detailed acceptance scenarios."""

    stories: list[PlannedStory] = Field(min_length=1)
    assumptions: list[str]
    open_questions: list[str]


def _story_sources(
    sources: tuple[AISource, ...], plan: StoryPlan, story: PlannedStory
) -> tuple[AISource, ...]:
    """Omit only sections the reviewed plan assigned exclusively to other stories."""
    owners: dict[str, set[str]] = {}
    for item in plan.stories:
        for heading in item.exclusive_context_sections:
            owners.setdefault(heading, set()).add(item.requirement_id)
    if not owners and not story.context_sections:
        return sources
    contexts = [s for s in sources if s.category == "context_package"]
    if len(contexts) != 1 or not isinstance(contexts[0].content, str):
        return sources
    context = contexts[0]
    prefix, *parts = re.split(r"(?m)(?=^## )", context.content)
    sections = {part.splitlines()[0][3:]: part for part in parts}
    if (
        prefix.strip() != "# Context Package"
        or len(parts) != len(sections)
        or not owners.keys() <= sections.keys()
        or "Source register" not in sections
    ):
        return sources
    keep = {story.requirement_id, *re.findall(r"\bREQ-\d{3,}\b", story.outcome)}
    dependencies = [row for row in plan.stories if row.requirement_id in keep]
    needed = {name for row in dependencies for name in row.context_sections}
    claims = {key for row in dependencies for key in _OUTCOME_ID.findall(row.outcome)}
    assigned_sections = {name for row in plan.stories for name in row.context_sections}
    if not assigned_sections <= sections.keys():
        return sources
    selected = [prefix]
    for heading, body in sections.items():
        assigned = owners.get(heading, set())
        removable = heading not in needed and (
            (len(assigned) == 1 and not keep & assigned)
            or (not assigned and heading in assigned_sections)
        )
        if (
            heading == "Source register"
            # Assigning an exclusion to one owner must not hide the approved
            # scope boundary from other writers or invalidate their drafts.
            or heading.casefold() in {"scope", "out of scope", "exclusions"}
            or not removable
            # A named rule outranks a planner's incomplete section list. Keep
            # its conditions and exceptions together for both writer and reviewer.
            or claims & explicit_context_ids((replace(context, content=body),))
            or "- **Open item:**" in body
            or "- **Assumption:**" in body
            or not body.splitlines()[2:]
            or any(
                line and not line.startswith("- **Supported:** ")
                for line in body.splitlines()[1:]
            )
        ):
            selected.append(body)
    excerpt = "".join(selected)
    if excerpt == context.content:
        return sources
    # Never invalidate the shared document prefix for a single story slice.
    return (
        *(s for s in sources if s is not context),
        replace(context, content=excerpt, cacheable=False),
    )


def _verified_inventory(plan: StoryPlan, source: AISource, ids: set[str]) -> bool:
    """Allow a structural plan check only when nothing is delegated or unresolved."""
    references = {
        str(source.artifact_id),
        source.display_name,
        f"{source.display_name} | {source.artifact_id}",
    }
    if (
        plan.open_questions
        or len(plan.stories) > 5
        or any(
            story.unresolved_decisions
            or story.exclusive_context_sections
            or not set(story.source_references) <= references
            for story in plan.stories
        )
    ):
        return False
    return covers_inventory(ids, [story.outcome for story in plan.stories])


class _PlanRevision(StructuredOutput):
    """Resume the last structurally valid repair, still subject to full review."""

    plan: StoryPlan
    attempt: int = Field(ge=1, le=2)
    feedback: str


class StoryPlanPatch(StructuredOutput):
    """Replace named stories or append new ones. Omitted fields stay unchanged."""

    stories: list[PlannedStory]
    assumptions: list[str] | None = None
    open_questions: list[str] | None = None


class StoryFields(StructuredOutput):
    """Replace only the rejected scenario and implementation rows of one story."""

    acceptance_scenarios: list[RequirementScenarioOutput] = Field(default_factory=list)
    implementation_details: list[RequirementImplementationDetailOutput] = Field(
        default_factory=list
    )


def _row_repair(
    request: AIRequest, error: StructuredResponseError
) -> tuple[AIRequest, Callable[[BaseModel], BaseModel]] | None:
    """Recover independent rows only when their original positions are known."""
    schema = request.response_schema
    if (
        schema not in (StoryPlan, RequirementOutput)
        or error.diagnostics["category"] != "schema"
        or error.diagnostics["schema"] != schema.__name__
        or error.raw_response is None
    ):
        return None
    fields = (
        {"stories"}
        if schema is StoryPlan
        else {"acceptance_scenarios", "implementation_details"}
    )
    positions = set()
    for issue in error.diagnostics["issues"]:
        path = issue.get("path", [])
        if len(path) < 3 or path[0] not in fields or not isinstance(path[1], int):
            return None
        positions.add((path[0], path[1]))
    if not positions or len(positions) > 8:
        return None
    original = json.loads(error.raw_response)
    selected = {}
    for field, index in sorted(positions):
        row = original[field][index]
        if not isinstance(row, dict):
            return None
        if field == "stories" and row.get("requirement_id") != f"REQ-{index + 1:03d}":
            return None
        if field == "acceptance_scenarios" and (
            not isinstance(row.get("scenario_id"), str)
            or not row["scenario_id"].startswith(original["requirement_id"] + "-SC-")
        ):
            return None
        selected.setdefault(field, []).append(row)
    if schema is StoryPlan and len(original["stories"]) == len(positions):
        return None
    patch_schema = StoryPlanPatch if schema is StoryPlan else StoryFields
    repair = replace(
        request,
        response_schema=patch_schema,
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "requirements/story_generation_messages",
                    "repair_rejected_rows",
                    rows=json.dumps(selected, ensure_ascii=False),
                    issues=error.detail,
                ),
            ),
        ),
    )

    def merge(output: BaseModel) -> BaseModel:
        """Verify row identifiers before replacing the rejected entries."""
        patch = patch_schema.model_validate(output).model_dump()
        if any(
            rows is not None and len(rows) != len(selected.get(field, []))
            for field, rows in patch.items()
        ):
            raise error
        merged = {**original, **{field: list(original[field]) for field in selected}}
        for field, index in sorted(positions):
            row = patch[field].pop(0)
            for key in ("requirement_id", "scenario_id", "area"):
                if (
                    key in original[field][index]
                    and row.get(key) != original[field][index][key]
                ):
                    raise error
            merged[field][index] = row
        try:
            return schema.model_validate(merged, strict=True)
        except ValidationError as exc:
            raise error from exc

    return repair, merge


def _repair_scope(plan: StoryPlan, error: QualityReviewError) -> set[str]:
    """Resolve specific findings against the exact inventory under review."""
    ids = {story.requirement_id for story in plan.stories}
    targets = set()
    for finding in error.review.findings:
        path = (
            candidate_pointer(finding.location, type(plan).__name__)
            .strip("/")
            .split("/")
        )
        if path[0] in {"assumptions", "open_questions"}:
            targets.add(path[0])
        elif (
            path[0] == "stories"
            and len(path) > 1
            and path[1].isdecimal()
            and len(path[1]) <= 6
            and int(path[1]) < len(plan.stories)
        ):
            targets.add(plan.stories[int(path[1])].requirement_id)
        elif finding.item_key in ids:
            targets.add(finding.item_key)
        elif path[0] in ids:
            targets.add(path[0])
        else:
            # An inventory-wide gap may need a new owner or an existing one.
            return ids | {"assumptions", "open_questions"}
    return targets


def _merge_plan(plan: StoryPlan, patch: StoryPlanPatch, scope: set[str]) -> StoryPlan:
    """Keep stable IDs and reject unrelated edits before any model review."""
    stories = {story.requirement_id: story for story in plan.stories}
    updates = {story.requirement_id: story for story in patch.stories}
    fields = {
        name: getattr(patch, name)
        for name in ("open_questions", "assumptions")
        if getattr(patch, name) is not None
        and getattr(patch, name) != getattr(plan, name)
    }
    if (
        len(updates) != len(patch.stories)
        or (updates.keys() & stories.keys()) - scope
        or fields.keys() - scope
    ):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = "Return each edited ID once. Edit only the supplied targets."
        raise error
    merged = plan.model_copy(
        update={"stories": list((stories | updates).values()), **fields}
    )
    if merged == plan:
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = "The patch made no change. Correct the reported findings."
        raise error
    return merged


_PLAN_PROMPT = render_prompt("requirements/story_generation_messages", "plan_prompt")


def _routine_draft(request: AIRequest) -> AIRequest:
    """Route only small, textual first drafts under the deployment's model policy."""
    if (
        request.response_schema not in (RequirementOutput, TestCaseBaselineOutput)
        or request.recovery
        or request.thinking_level == "high"
        or not request.sources
    ):
        return request
    size = len(request.system_instruction.encode()) + sum(
        len(message.text.encode()) for message in request.messages
    )
    for source in request.sources:
        if not isinstance(source.content, str):
            return request
        size += len(source.content.encode())
    if size > gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES:
        return request
    return replace(
        request,
        model=gemini_config.GEMINI_ROUTINE_MODEL or request.model,
        thinking_level="low"
        if gemini_config.GEMINI_ROUTINE_THINKING_LEVEL == "low"
        else request.thinking_level,
    )


async def generate_chunk(
    provider: AIProvider,
    request: AIRequest,
    *,
    validate: Callable[[BaseModel], None] | None = None,
    fallback_sources: tuple[AISource, ...] | None = None,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
    routine: bool = False,
) -> AIResult:
    """Retry malformed or incomplete output without repeating other chunks."""
    started = perf_counter()
    checkpoint = None
    pending = None
    row_repair = None
    base = request
    initial = _routine_draft(request) if routine else request
    if storage is not None and checkpoint_scope is not None:
        scope = checkpoint_scope
        if fallback_sources is not None and request.sources != fallback_sources:
            scope = request_digest(
                replace(request, sources=fallback_sources), provider, scope=scope
            )
        if initial != request:
            scope = request_digest(initial, provider, scope=scope)
        digest = request_digest(request, provider, scope=scope)
        checkpoint = f"baseline-chunks/{digest}.json"
        saved = await read_draft(storage, checkpoint, request, validate)
        if saved is not None:
            return saved
        if request.response_schema in (StoryPlan, RequirementOutput):
            pending = await read_json(storage, checkpoint + ".pending", 5_000_000)
            if (
                pending
                and isinstance(raw := pending.get("draft"), str)
                and (hashlib.sha256(raw.encode()).hexdigest() == pending.get("hash"))
            ):
                try:
                    parse_response(raw, request.response_schema)
                except StructuredResponseError as error:
                    retry = (
                        replace(base, sources=fallback_sources)
                        if fallback_sources is not None
                        else base
                    )
                    row_repair = _row_repair(retry, error)
                    if row_repair:
                        base = retry
                        request = row_repair[0]
    results = []
    story_to_retitle: str | None = None
    for attempt in range(_CHUNK_ATTEMPTS):
        # A failed or incomplete draft always returns to the original model
        # and reasoning budget. Independent review has a separate policy.
        chunk = replace(
            initial if attempt == 0 and not row_repair else request,
            recovery=request.recovery or attempt > 0 or bool(row_repair),
        )
        try:
            result = await provider.generate(chunk)
            results.append(result)
            output = result.output
            if row_repair:
                output = row_repair[1](output)
            if story_to_retitle is not None:
                original = json.loads(story_to_retitle)
                original["title"] = StoryTitle.model_validate(output).title
                output = RequirementOutput.model_validate(original)
            if validate is not None:
                try:
                    validate(output)
                except ProviderUnavailableError:
                    story_to_retitle = None
                    row_repair = None
                    request = base
                    raise
            if checkpoint is not None and storage is not None:
                await save_draft(storage, checkpoint, output)
                if pending or row_repair:
                    await storage.delete(checkpoint + ".pending")
            if len(results) > 1 or story_to_retitle is not None or row_repair:
                return _combine(results, output, started)
            return result
        except ProviderUnavailableError as error:
            if (
                attempt == 0
                and initial.model != request.model
                and error.error_code in {"provider_unavailable", "provider_timeout"}
            ):
                continue
            if (
                attempt == 0
                and error.error_code == "provider_timeout"
                and chunk.response_schema is RequirementOutput
            ):
                # Transport stalls need no additional context or corrective prompt.
                continue
            if (
                attempt == _CHUNK_ATTEMPTS - 1
                or error.error_code not in _RETRYABLE_CHUNK_ERRORS
            ):
                raise
            if fallback_sources is not None and story_to_retitle is None:
                base = replace(base, sources=fallback_sources)
                request = base
            detail = getattr(error, "detail", str(error))
            if row_repair:
                # A malformed patch must never overwrite the original draft.
                request = row_repair[0]
            elif isinstance(error, StructuredResponseError):
                row_repair = _row_repair(base, error)
                if row_repair:
                    request = row_repair[0]
                    if (
                        checkpoint is not None
                        and storage is not None
                        and error.raw_response is not None
                    ):
                        raw = error.raw_response
                        await save_json(
                            storage,
                            checkpoint + ".pending",
                            {
                                "draft": raw,
                                "hash": hashlib.sha256(raw.encode()).hexdigest(),
                            },
                        )
                    continue
            if (
                story_to_retitle is None
                and request.response_schema is RequirementOutput
                and isinstance(error, StructuredResponseError)
                and error.raw_response is not None
                and [
                    (issue["path"], issue["issue"])
                    for issue in error.diagnostics["issues"]
                ]
                == [(["title"], "string_too_long")]
            ):
                # The provider validated every field except the title.
                story_to_retitle = error.raw_response
                request = replace(
                    base,
                    sources=(),
                    response_schema=StoryTitle,
                    thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
                    system_instruction=render_prompt(
                        "requirements/story_generation_messages",
                        "shorten_title",
                        limit=MAX_WORK_ITEM_TITLE_LENGTH,
                    ),
                    messages=(
                        AIMessage(
                            role="user",
                            text=json.dumps(
                                {"title": json.loads(story_to_retitle)["title"]},
                                ensure_ascii=False,
                            ),
                        ),
                    ),
                )
            if story_to_retitle is not None:
                continue
            request = replace(
                request,
                messages=(
                    *base.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "return_the_complete_assigned_chunk_concisely_include",
                            str_error=detail,
                        ),
                    ),
                ),
            )
    raise AssertionError("unreachable")


class StoryScenarioPatch(StructuredOutput):
    """Update existing proof or add a missing branch without replacing the story."""

    acceptance_scenarios: list[RequirementScenarioOutput] = Field(min_length=1)

    def apply_to(self, story: RequirementOutput) -> RequirementOutput:
        """Keep existing IDs, ownership, classification and untouched rows."""
        existing = {row.scenario_id: row for row in story.acceptance_scenarios}
        edits = {row.scenario_id: row for row in self.acceptance_scenarios}
        if len(edits) != len(self.acceptance_scenarios) or any(
            not key.startswith(story.requirement_id + "-SC-")
            or key in existing
            and (
                row.coverage_status != existing[key].coverage_status
                or row.scenario_type != existing[key].scenario_type
            )
            for key, row in edits.items()
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Use each assigned story scenario ID once. Preserve the original "
                "coverage status and scenario type on existing rows."
            )
            raise error
        return story.model_copy(
            update={"acceptance_scenarios": list((existing | edits).values())}
        )


def _scenario_gaps(error: QualityReviewError, owner: str) -> set[str]:
    """Narrow only unambiguous scenario findings for the current story."""

    def scenario_location(location: str) -> bool:
        """Only this review's single candidate can own the target."""
        return bool(
            re.fullmatch(
                r"(?:/requirements/0/|/)?acceptance_scenarios"
                r"(?:/\d+(?:/(?:given|when|then|title|coverage_rationale))?)?",
                candidate_pointer(location, "RequirementsBaselineOutput"),
            )
        )

    review = error.review
    if (
        any(c.status != "consistent" for c in review.decision_checks)
        or any(
            c.status != "covered"
            and (c.status != "missing" or not scenario_location(c.candidate_location))
            for c in review.coverage
        )
        or any(
            f.item_key != owner
            or f.severity != "material"
            or not scenario_location(f.location)
            for f in review.findings
        )
    ):
        return set()
    return {" ".join(f.issue.casefold().split()) for f in review.findings}


async def _review_story(
    provider: AIProvider,
    request: AIRequest,
    story: PlannedStory,
    results: list[AIResult],
    validate: Callable[[BaseModel], None],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> AIResult:
    """Carry the original answer into an independent check of one assigned story."""
    started = perf_counter()
    draft = results[-1]
    findings: list[str] = []
    seen = {draft.output.model_dump_json()}
    previous_gaps: set[str] = set()
    added_proof = False
    for attempt in range(4):
        try:
            audit = await review_artifact(
                provider,
                story_review_request(request),
                RequirementsBaselineOutput(requirements=[draft.output]),
                review_instruction=story_review_instruction(single=True),
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                required_coverage_ids=set(story.answer_ids),
                include_generation_contract=False,
                resume_coverage=True,
                storage=storage,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            )
        except QualityReviewError as error:
            results.extend(error.usage)
            detail = error.repair_detail
            base = draft.output
            gaps = _scenario_gaps(error, base.requirement_id)
            # Only newly discovered branches after actual scenario growth can
            # justify a third local edit. It still requires an independent pass.
            if (
                attempt == 3
                or detail in findings
                or gaps & previous_gaps
                or (attempt == 2 and not (gaps and added_proof))
            ):
                raise
            previous_gaps.update(gaps)
            findings.append(detail)
            repair = replace(
                request,
                recovery=True,
                response_schema=StoryScenarioPatch if gaps else request.response_schema,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "correct_story_scenarios" if gaps else "correct_one_story",
                            story=draft.output.model_dump_json(),
                            findings="\n".join(findings),
                        ),
                    ),
                ),
            )

            def validate_patch(
                output: BaseModel, current: RequirementOutput = base
            ) -> None:
                """Validate all original and patched rows before checkpointing."""
                validate(StoryScenarioPatch.model_validate(output).apply_to(current))

            draft = await generate_chunk(
                provider,
                repair,
                validate=validate_patch if gaps else validate,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            )
            if gaps:
                merged = draft.output.apply_to(base)
                added_proof = len(merged.acceptance_scenarios) > len(
                    base.acceptance_scenarios
                )
                draft = replace(draft, output=merged)
            else:
                added_proof = False
            results.append(draft)
            candidate = draft.output.model_dump_json()
            if candidate in seen:
                raise
            seen.add(candidate)
        else:
            results.append(audit)
            return _combine(results, draft.output, started)
    raise AssertionError("Missing review result")


def _validate_plan(
    output: BaseModel,
    *,
    decisions: dict[str, tuple[str, str]],
    closed_context: bool,
    answer_keys: dict[str, str] | None = None,
) -> None:
    """Check that the story plan accounts for the approved context."""
    plan = StoryPlan.model_validate(output)
    if not decisions:
        # With no formal answers the only possible routing map is empty.
        # Do not change outcomes, source citations or unresolved decisions.
        unbound = [row for row in plan.stories if row.answer_ids]
        if unbound:
            logger.warning(
                "Discarding unbound answer references on %d stories: "
                "no saved answers were supplied.",
                len(unbound),
            )
            for row in unbound:
                row.answer_ids = []
    elif answer_keys:
        # Expand labels before checking for alias plus original duplicates.
        for row in plan.stories:
            row.answer_ids = [answer_keys.get(key, key) for key in row.answer_ids]
    if any(
        story.requirement_id != f"REQ-{number:03d}"
        for number, story in enumerate(plan.stories, 1)
    ):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = "Keep sequential requirement IDs starting at REQ-001."
        raise error
    if len(plan.stories) == 1 and not plan.stories[0].answer_ids:
        # There is only one eligible owner. Preserve all decisions on that story.
        plan.stories[0].answer_ids = list(decisions)
    mapped = {key for story in plan.stories for key in story.answer_ids}
    if decisions.keys() != mapped or any(
        len(row.answer_ids) != len(set(row.answer_ids)) for row in plan.stories
    ):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = (
            "Map every saved answer ID to each affected story, without duplicates."
        )
        raise error
    if closed_context:
        require_no_new_owner_decisions(
            has_open_questions=bool(plan.open_questions)
            or any(story.unresolved_decisions for story in plan.stories)
        )


async def generate_stories(
    provider: AIProvider,
    request: AIRequest,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
    allow_speculation: bool = True,
) -> AIResult:
    """Plan all capabilities and expand their stories concurrently."""
    started = perf_counter()
    request = replace(
        request, messages=tuple(m for m in request.messages if m.role == "user")
    )
    closed_context = context_has_no_open_items(request.sources)
    decisions = {
        key: (question, answer)
        for message in request.messages
        for key, question, answer in message.decision_records
    }
    answer_keys = {
        f"ANS{i}": key
        for i, key in enumerate(decisions, 1)
        if len(key) == 36 and f"ANS{i}" not in decisions
    }

    validate_plan = partial(
        _validate_plan, decisions=decisions, closed_context=closed_context
    )

    inventory = small_story_inventory(request)
    claim_ids = explicit_context_ids(request.sources)
    plan_prompt = _PLAN_PROMPT
    if claim_ids:
        plan_prompt += "\n" + render_prompt(
            "requirements/story_generation_messages",
            "assigned_claims",
            ids=json.dumps(sorted(claim_ids)),
        )
    draft_sources_for_plan = compact_sources(request.sources)
    # Inventory and plan patches have no implementation or scenario fields.
    planning_contract = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    bounded = bounded_context_draft(
        request,
        min(20_000, gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES)
        if decisions
        else gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES,
        allow_open=bool(decisions),
    )
    plan_request = replace(
        request,
        sources=draft_sources_for_plan,
        system_instruction=render_prompt(
            "requirements/story_generation_messages",
            "for_this_planning_step",
            request_system_instruction=planning_contract,
            plan_prompt=plan_prompt,
        ),
        response_schema=StoryPlan,
        prompt_version="story-plan-v16",
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL
        if inventory or bounded
        else gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )

    inventory_request = plan_request
    if answer_keys:
        labels = render_prompt(
            "requirements/story_generation_messages",
            "inventory_answer_keys",
            keys=json.dumps(answer_keys),
        )
        inventory_request = replace(
            plan_request, messages=(*plan_request.messages, AIMessage("user", labels))
        )
    initial = await generate_chunk(
        provider,
        inventory_request,
        fallback_sources=request.sources,
        validate=partial(validate_plan, answer_keys=answer_keys),
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )
    planning_results = [initial]
    plan = StoryPlan.model_validate(initial.output)
    checkpoint = None
    first_attempt = 0
    feedback = ""
    if storage is not None and checkpoint_scope is not None:
        digest = request_digest(
            plan_request,
            provider,
            scope=checkpoint_scope,
            initial=plan.model_dump_json(),
        )
        checkpoint = f"baseline-chunks/{digest}.revision.json"
        saved = await read_json(storage, checkpoint, 5_000_000)
        if saved is not None:
            try:
                payload = saved["revision"]
                if hashlib.sha256(payload.encode()).hexdigest() != saved["hash"]:
                    raise ValueError("Invalid revision checksum")
                revision = _PlanRevision.model_validate_json(payload)
                validate_plan(revision.plan)
                plan = revision.plan
                first_attempt = revision.attempt
                feedback = revision.feedback
            except KeyError, ValueError, AttributeError, ProviderUnavailableError:
                pass

    async def verify_plan(
        on_patch: Callable[[StoryPlan], object] | None = None,
    ) -> StoryPlan:
        """Check capability coverage and repair gaps before accepting the plan."""
        nonlocal plan, feedback
        previous_plan = plan_failure = None
        for attempt in range(first_attempt, 3):
            report_progress(
                progress,
                stage="requirements",
                step="reviewing_scope",
                message="Checking capability completeness alongside story drafting"
                if parallel
                else "Checking capability completeness before drafting stories",
            )
            if (
                inventory
                and not attempt
                and _verified_inventory(plan, request.sources[0], inventory)
            ):
                # Only the preliminary review is redundant. The full written stories
                # still require independent semantic review against the original.
                break
            review_request = replace(plan_request, sources=request.sources)
            if feedback:
                review_request = replace(
                    review_request,
                    recovery=True,
                    messages=(
                        *plan_request.messages,
                        AIMessage(
                            role="user",
                            text=render_prompt(
                                "shared/quality_review_messages",
                                "previous_findings",
                                findings=feedback,
                            ),
                        ),
                    ),
                )
            try:
                review = None
                if (
                    attempt == 1
                    and previous_plan is not None
                    and plan_failure is not None
                ):
                    review = await review_story_patch(
                        provider,
                        review_request,
                        previous_plan,
                        plan,
                        plan_failure,
                        storage,
                    )
                if review is None:
                    review = await review_artifact(
                        provider,
                        review_request,
                        plan,
                        require_candidate_quotes=True,
                        retry_invalid_response=True,
                        resume_coverage=True,
                        repair_quote_at_claimed_field=True,
                        storage=storage,
                        focus=render_prompt(
                            "requirements/story_generation_messages",
                            "review_capability_inventory_before_story_expansion_compare",
                        ),
                    )
            except QualityReviewError as error:
                if attempt == 2:
                    raise
                report_progress(
                    progress,
                    stage="requirements",
                    step="refining",
                    message="Repairing the parts of the story plan flagged in review",
                )
                planning_results.extend(error.usage)
                previous_plan, plan_failure = plan, error
                scope = _repair_scope(plan, error)
                feedback = error.repair_detail
            else:
                planning_results.append(review)
                break

            context = {
                "titles": {item.requirement_id: item.title for item in plan.stories},
                "editable_stories": [
                    item.model_dump()
                    for item in plan.stories
                    if item.requirement_id in scope
                ],
                **{
                    name: getattr(plan, name)
                    for name in ("assumptions", "open_questions")
                    if name in scope
                },
            }
            patch_request = replace(
                plan_request,
                recovery=True,
                response_schema=StoryPlanPatch,
                thinking_level=(
                    gemini_config.GEMINI_THINKING_LEVEL
                    if len(scope) <= 3 and all(key.startswith("REQ-") for key in scope)
                    else gemini_config.GEMINI_REVIEW_THINKING_LEVEL
                ),
                prompt_version="story-plan-patch-v3",
                system_instruction=render_prompt(
                    "requirements/story_generation_messages",
                    "patch_instruction",
                    request_system_instruction=planning_contract,
                ),
                messages=(
                    *plan_request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "repair_the_capability_inventory_before_expansion_preserve",
                            candidate=json.dumps(context, ensure_ascii=False),
                            error_detail=feedback,
                        ),
                    ),
                ),
            )

            def validate_patch(
                output: BaseModel, base: StoryPlan = plan, targets: set[str] = scope
            ) -> None:
                """Verify the entire patched plan."""
                validate_plan(
                    _merge_plan(base, StoryPlanPatch.model_validate(output), targets)
                )

            patch = await generate_chunk(
                provider,
                patch_request,
                fallback_sources=request.sources,
                validate=validate_patch,
            )
            planning_results.append(patch)
            plan = _merge_plan(plan, patch.output, scope)
            # Use the same bounded writer queue during the independent recheck.
            # Only the accepted plan selects results for assembly below.
            if (
                on_patch is not None
                and attempt == 0
                and plan.assumptions == initial_plan.assumptions
                and not plan.open_questions
                and not any(s.unresolved_decisions for s in plan.stories)
            ):
                on_patch(plan)
            if storage is not None and checkpoint is not None:
                payload = _PlanRevision(
                    plan=plan, attempt=attempt + 1, feedback=feedback
                ).model_dump_json()
                await save_json(
                    storage,
                    checkpoint,
                    {
                        "revision": payload,
                        "hash": hashlib.sha256(payload.encode()).hexdigest(),
                    },
                )

        return plan

    # A single request budget covers planning, drafting and local reviews.
    limit = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    local_review = bool(decisions) and len(plan.stories) > 1 and limit > 1
    context_id = (
        str(request.sources[0].artifact_id)
        if local_review
        and len(request.sources) == 1
        and request.sources[0].category == "context_package"
        else None
    )
    inherited = bool(plan.assumptions) and unchanged_assumptions(
        request.sources, plan.assumptions
    )
    if inherited and not bounded:
        bounded = bounded_context_draft(
            request, gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES, allow_open=True
        )
    parallel = (
        allow_speculation
        and not request.recovery
        and not first_attempt
        and len(plan.stories) > 1
        and limit > 1
        and not plan.open_questions
        and claim_ids
        <= {key for row in plan.stories for key in _OUTCOME_ID.findall(row.outcome)}
        and (not plan.assumptions or inherited)
        and not any(story.unresolved_decisions for story in plan.stories)
        and (local_review or (bounded and closed_context))
    )
    initial_plan = plan
    if not parallel:
        plan = await verify_plan()
    completed: set[str] = set()
    count = len(plan.stories)
    announced = False

    slots = asyncio.Semaphore(limit)

    def writer_request(story: PlannedStory, snapshot: StoryPlan) -> AIRequest:
        """Identify the exact story, answers, dependency titles and source slice."""
        assigned_ids = claim_ids.intersection(_OUTCOME_ID.findall(story.outcome))
        messages = (
            scoped_messages(request, set(story.answer_ids))
            if local_review
            else request.messages
        )
        if snapshot.assumptions or snapshot.open_questions:
            # These fields participate in the request and checkpoint keys.
            # Changing a shared premise invalidates every dependent draft.
            messages = (
                *messages,
                AIMessage(
                    "user",
                    snapshot.model_dump_json(include={"assumptions", "open_questions"}),
                ),
            )
        return replace(
            request,
            system_instruction=(
                render_prompt(
                    "requirements/story_generation_messages",
                    "this_call_expands_one_preassigned_story_apply",
                    request_system_instruction=request.system_instruction,
                    context_reference=render_prompt(
                        "requirements/story_generation_messages", "context_reference"
                    )
                    if context_id
                    else "",
                )
            ),
            messages=(
                *messages,
                AIMessage(
                    role="user",
                    text=(
                        render_prompt(
                            "requirements/story_generation_messages",
                            "expand_only_this_planned_story_into_complete",
                            story_model_dump_json=story.model_dump_json(
                                exclude_defaults=True
                            ),
                            assigned_ids=json.dumps(sorted(assigned_ids)),
                            plan_stories=json.dumps(
                                {
                                    item.requirement_id: item.title
                                    for item in snapshot.stories
                                }
                            ),
                        )
                    ),
                ),
            ),
            response_schema=RequirementOutput,
            sources=_story_sources(draft_sources_for_plan, snapshot, story),
        )

    async def expand(story: PlannedStory, writing: AIRequest, total: int) -> AIResult:
        """Expand one planned capability without changing its assigned identity."""
        nonlocal announced
        if not announced:
            announced = True
            report_progress(
                progress,
                stage="requirements",
                step="drafting_stories",
                message=f"Drafting {total} user {'story' if total == 1 else 'stories'}",
            )

        def validate(output: BaseModel) -> None:
            """Keep the assigned requirement identity during story expansion."""
            item = RequirementOutput.model_validate(output)
            if item.requirement_id != story.requirement_id:
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Keep the assigned requirement ID {story.requirement_id}."
                )
                raise error
            if closed_context:
                require_no_new_owner_decisions(stories=(item,))
            if local_review:
                if context_id and item.source_references == ["CTX"]:
                    item.source_references = [context_id]
                check_story(item, request)

        async with slots:
            result = await generate_chunk(
                provider,
                replace(writing, sources=writer_sources(writing.sources)),
                routine=not story.unresolved_decisions
                and (closed_context or local_review),
                fallback_sources=request.sources,
                validate=validate,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            )
        completed.add(story.requirement_id)
        report_progress(
            progress,
            stage="requirements",
            step="drafting_stories",
            message=f"Drafted {len(completed)} of {total} user stories",
        )
        if local_review:
            calls = [result]
            try:
                async with slots:
                    result = await _review_story(
                        provider,
                        writing,
                        story,
                        calls,
                        validate,
                        storage,
                        checkpoint_scope,
                    )
            except asyncio.CancelledError, ProviderUnavailableError:
                # A superseded review still consumed the calls it completed.
                planning_results.extend(calls)
                raise
        return result

    def assemble(
        snapshot: StoryPlan, results: list[AIResult]
    ) -> RequirementsBaselineOutput:
        """Combine drafted stories in plan order with the reviewed priorities."""
        return RequirementsBaselineOutput(
            requirements=[
                result.output.model_copy(
                    update={
                        "priority": story.priority,
                        "priority_recommendation": story.priority_recommendation,
                    }
                )
                for story, result in zip(snapshot.stories, results, strict=True)
            ],
            assumptions=snapshot.assumptions,
            open_questions=snapshot.open_questions,
        )

    if parallel:
        jobs: dict[tuple, asyncio.Task[AIResult]] = {}

        def writers(snapshot: StoryPlan) -> list[asyncio.Task[AIResult]]:
            """Reuse only identical writer inputs after the plan review."""
            ordered = []
            for story in snapshot.stories:
                writing = writer_request(story, snapshot)
                key = writing.work_key()
                if key not in jobs:
                    completed.discard(story.requirement_id)
                    jobs[key] = asyncio.create_task(
                        expand(story, writing, len(snapshot.stories))
                    )
                ordered.append(jobs[key])
            return ordered

        try:
            # Reserve a slot for the review. Its result may supersede queued
            # drafts or a slow writer, even if that writer has already failed.
            async with slots:
                active = writers(initial_plan)
                plan = await verify_plan(writers)
            if plan is not initial_plan:
                active = writers(plan)
                obsolete = set(jobs.values()).difference(active)
                for job in obsolete:
                    job.cancel()
                for outcome in await asyncio.gather(*obsolete, return_exceptions=True):
                    if isinstance(outcome, AIResult):
                        planning_results.append(outcome)
                    elif isinstance(outcome, ProviderUnavailableError) and (
                        outcome.error_code
                        in {
                            "provider_invalid_response",
                            "provider_output_truncated",
                            "provider_timeout",
                        }
                    ):
                        # Discard only failures local to a superseded request.
                        # Budget, quota and infrastructure errors still propagate.
                        continue
                    elif not isinstance(outcome, asyncio.CancelledError):
                        raise outcome
            results = await asyncio.gather(*active)
        finally:
            for job in jobs.values():
                if not job.done():
                    job.cancel()
            await asyncio.gather(*jobs.values(), return_exceptions=True)
    else:
        # Queue one more wave of drafts ahead of returning reviewers. Only
        # `slots` permits model calls, so the provider cap stays unchanged.
        results = await run_independent(
            (
                partial(expand, story, writer_request(story, plan), count)
                for story in plan.stories
            ),
            limit=2 * limit if local_review else limit,
        )
    output = assemble(plan, results)
    assembled = _combine([*planning_results, *results], output, started)
    # Parallel writers cannot see one another's edges. Reconcile once before
    # independent review so a graph correction does not consume a review turn.
    try:
        require_acyclic_story_dependencies(output.requirements)
    except StoryDependencyError as error:
        report_progress(
            progress,
            stage="requirements",
            step="refining",
            message="Checking which stories need to be implemented first",
        )
        return await repair_baseline(
            provider,
            request,
            assembled,
            error.item_reviews,
            storage=storage,
            checkpoint_scope=checkpoint_scope,
        )
    # The service checkpoints this exact baseline before the full comparison.
    return assembled


class _CaseConsistency(BaseModel):
    """Cross-story evidence retains executable outcomes and original case positions."""

    cases: list[dict]


def group_case_review(
    sources: tuple[AISource, ...], baseline: TestCaseBaselineOutput, scenarios: set[str]
) -> bool:
    """Split large reviews, keeping the complete evidence in the cross-story check."""
    owners = {key.partition("-SC-")[0] for key in scenarios}
    if len(owners) < 2:
        return False
    if len(scenarios) > 32:
        return True
    # Below the scenario cutoff, use extra calls only if the cross-check
    # and all story checks fit in the same wave.
    if len(owners) + 1 > gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY:
        return False
    if len(baseline.cases) > 32:
        return True
    limit = gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES
    original_bytes = sum(
        len(s.content.encode()) if isinstance(s.content, str) else len(s.content)
        for s in sources
        if s.category in SUPPLEMENTAL_DOCUMENTS
    )
    return original_bytes > limit and len(baseline.model_dump_json().encode()) > limit


async def review_case_groups(
    provider: AIProvider,
    request: AIRequest,
    baseline: TestCaseBaselineOutput,
    scenarios: set[str],
    storage: ArtifactStorage | None,
    *,
    scoped_patch: bool = False,
) -> AIResult:
    """Review independent owners, preserving original row numbers and proof."""
    started = perf_counter()
    assigned: dict[str, set[str]] = {}
    for key in scenarios:
        assigned.setdefault(key.partition("-SC-")[0], set()).add(key)
    instruction = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    positions: dict[str, set[int]] = {owner: set() for owner in assigned}
    subjects = {}
    for index, case in enumerate(baseline.cases):
        for owner in case.requirement_ids:
            if owner in positions:
                positions[owner].add(index)
            if not scoped_patch:
                subjects.setdefault(
                    owner, (f"/cases/{index}/expected_result", case.expected_result)
                )

    async def check(owner: str | None) -> AIResult | QualityReviewError:
        """Keep original row numbers for local findings and global dependencies."""
        options = dict(
            require_candidate_quotes=True,
            include_generation_contract=False,
            enforce_source_inventory=False,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            storage=storage,
            resume_coverage=True,
        )
        if owner is None:
            scoped = replace(
                request,
                prompt_version=request.prompt_version + "-cross-story",
                sources=case_review_sources(request.sources, None, None),
            )
            output = _CaseConsistency(
                cases=[
                    case.model_dump(exclude={"business_uat", "business_workflow"})
                    for case in baseline.cases
                ]
            )
            options.update(
                coverage_subjects=subjects,
                review_instruction=instruction
                + "\n\n"
                + render_prompt("test_cases/story_case_messages", "cross_story_review"),
            )
        else:
            checklist = assigned[owner]
            scoped = replace(
                request,
                prompt_version=request.prompt_version + "-story",
                sources=_case_sources(
                    tuple(
                        s
                        for s in request.sources
                        if scoped_patch or s.category not in SUPPLEMENTAL_DOCUMENTS
                    ),
                    {owner},
                ),
            )
            output = baseline
            options.update(
                review_rows={"cases": positions[owner]},
                required_coverage_ids=checklist,
                focus=case_review_focus(baseline, checklist),
                review_instruction=instruction
                + "\n\n"
                + render_prompt("test_cases/story_case_messages", "story_case_review"),
            )
            if scoped_patch:
                options["thinking_level"] = patch_review_level(baseline, checklist)
        try:
            return await review_artifact(provider, scoped, output, **options)
        except QualityReviewError as exc:
            return exc

    # A scoped patch already has complete coverage for every unaffected owner.
    # Its guidance includes the unchanged case index for consistency checks.
    owners = sorted(assigned, key=lambda k: (-len(assigned[k]), -len(positions[k]), k))
    targets = owners if scoped_patch else [None, *owners]
    results = await run_independent(partial(check, owner) for owner in targets)
    return merge_group_reviews(
        results, baseline, started, include_first_coverage=scoped_patch
    )


def case_review_level(
    request: AIRequest, baseline: TestCaseBaselineOutput, scenarios: set[str]
) -> Literal["low", "medium", "high"]:
    """Use normal reasoning only for a bounded first review with resolved data."""
    owners = {key.partition("-SC-")[0] for key in scenarios}
    if (
        request.recovery
        or not 0 < len(scenarios) <= 32
        or len(baseline.cases) > 32
        or any(case.category == "recovery" for case in baseline.cases)
        or not simple_case_design(request, owners)
    ):
        return gemini_config.GEMINI_REVIEW_THINKING_LEVEL
    return gemini_config.GEMINI_THINKING_LEVEL


def case_review_focus(
    baseline: TestCaseBaselineOutput,
    checklist: set[str],
) -> str:
    """Direct review to optional-only scenarios and unsupported branch claims."""
    required = {
        key
        for case in baseline.cases
        if case.mandatory and not case_on_hold(case)
        for key in case.scenario_ids
    }
    branches = {}
    for case in baseline.cases:
        if not checklist.intersection(case.scenario_ids):
            continue
        codes = {
            code
            for pair in re.findall(r"\b([A-Z]+\d+)\s*/\s*([A-Z]+\d+)\b", case.title)
            for code in pair
        }
        if codes:
            steps = " ".join([*case.preconditions, *case.steps])
            missing = codes - set(re.findall(r"\b[A-Z]+\d+\b", steps.upper()))
            if missing:
                branches[case.case_id] = sorted(missing)
    return render_prompt(
        "test_cases/story_case_messages",
        "review_independent_behavior",
        optional_only=", ".join(sorted(checklist - required)) or "none",
        missing_branches=json.dumps(branches, sort_keys=True),
    )


def patch_review_level(
    baseline: TestCaseBaselineOutput,
    checklist: set[str],
) -> Literal["low", "medium", "high"]:
    """Use normal reasoning for a small, routine repair after a complete review."""
    affected = [c for c in baseline.cases if checklist.intersection(c.scenario_ids)]
    if (
        0 < len(checklist) <= 16
        and 0 < len(affected) <= 20
        and all(
            c.category in {"positive", "negative", "edge", "boundary"}
            and not case_on_hold(c)
            for c in affected
        )
    ):
        return gemini_config.GEMINI_THINKING_LEVEL
    return gemini_config.GEMINI_REVIEW_THINKING_LEVEL


def _unique_case_fields(sources: tuple[AISource, ...]) -> dict[str, list[str]]:
    """Highlight primary keys beside their approved creation rules for drafting."""
    inputs = {source.category: source.content for source in sources}
    try:
        er = EntityRelationshipDesign.model_validate_json(
            inputs["entity_relationship_design"]
        )
        mapping = MappingFeasibilityDesign.model_validate_json(
            inputs["data_mapping_feasibility"]
        )
    except KeyError, ValidationError:
        return {}
    keys = {
        (binding, entity.entity_id, field.name)
        for entity in er.entities
        for field in entity.fields
        if field.primary_key
        and field.unique
        and field.evidence_status in {"approved", "observed"}
        for binding in field.mapping_ids
    }
    fields: dict[str, list[str]] = {}
    for row in mapping.mappings:
        if (
            row.status == "confirmed"
            and (row.mapping_id, row.target_entity_id, row.target_field) in keys
        ):
            for owner in row.requirement_ids:
                fields.setdefault(owner, []).append(
                    f"{row.mapping_id} {row.target_entity_id}.{row.target_field}"
                )
    return fields


# Bound paired drafts while leaving larger individual stories intact.
_MAX_PAIRED_SCENARIOS = 13


def _parallel_batches(
    owners: set[str], scenarios: dict[str, set[str]], width: int
) -> list[tuple[str, ...]]:
    """Use at most two stories per slot and bound combined output size."""
    ordered = sorted(owners, key=lambda k: (len(scenarios[k]), k))
    # Count feasible pairs without committing a large story to a pair.
    pairs = 0
    for right in range(len(ordered) - 1, 0, -1):
        if right <= pairs or len(ordered) - pairs <= width:
            break
        size = len(scenarios[ordered[pairs]]) + len(scenarios[ordered[right]])
        if size <= _MAX_PAIRED_SCENARIOS:
            pairs += 1
    # Use only the smallest stories needed to fill those pairs. Matching
    # opposite ends minimizes the largest combined scenario count.
    groups = [(ordered[i], ordered[2 * pairs - i - 1]) for i in range(pairs)]
    groups.extend((key,) for key in ordered[2 * pairs :])
    return sorted(groups, key=lambda group: -sum(len(scenarios[k]) for k in group))


def _case_batches(
    owners: set[str],
    scenarios: dict[str, set[str]],
    *,
    simple: bool,
    width: int | None = None,
) -> list[tuple[str, ...]]:
    """Pair small stories, keeping recovery and oversized stories independent."""
    ordered = sorted(owners)
    if len(owners) < 3 or any(not scenarios.get(key) for key in owners):
        return [(key,) for key in ordered]
    if not simple and width and 1 < width < len(owners):
        return _parallel_batches(owners, scenarios, width)
    if not simple:
        return [(key,) for key in ordered]
    limit = min(10, max(len(scenarios[key]) for key in ordered))
    groups = []
    while ordered:
        first = ordered.pop(0)
        second = min(
            (
                key
                for key in ordered
                if len(scenarios[first]) + len(scenarios[key]) <= limit
            ),
            key=lambda key: len(scenarios[key]),
            default=None,
        )
        if second:
            ordered.remove(second)
            groups.append((first, second))
        else:
            groups.append((first,))
    return groups


def case_evidence(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Index repeated citations without removing steps, scenarios or legacy views."""
    result = []
    for source in sources:
        if (
            source.category == "data_flow_design"
            and source.media_type == "application/json"
            and isinstance(source.content, str)
        ):
            try:
                graph = DataFlowDesign.model_validate_json(source.content)
                if not any(
                    view.scenario_ids for view in graph.workflows
                ) and graph.model_dump(mode="json") == json.loads(source.content):
                    source = replace(source, content=indexed_flow_prompt(graph))
            except ValidationError, RecursionError:
                pass
        result.append(source)
    return compact_flow_sources(tuple(result), include_er=True)


def case_review_sources(
    sources: tuple[AISource, ...],
    checklist: set[str] | None,
    scenarios: set[str] | None,
) -> tuple[AISource, ...]:
    """Keep the complete candidate and shared rules for cross-case comparisons."""
    if checklist and scenarios and checklist < scenarios:
        owners = {key.partition("-SC-")[0] for key in checklist}
        if {
            key for key in scenarios if key.partition("-SC-")[0] in owners
        } == checklist:
            return _case_sources(sources, owners)
    full = flow_prompt_sources(
        compact_flow_sources(case_evidence(sources), include_flow=True)
    )
    # Cross-story review needs the full set of scenarios. Reuse the same
    # lossless field layout as the writers without applying owner filtering.
    return tuple(compact_scenario_rows(s, keep_headings=True) for s in full)


def _case_sources(
    sources: tuple[AISource, ...], owners: set[str]
) -> tuple[AISource, ...]:
    """Keep shared evidence first for caching. Never remove a graph step or rule."""
    packed = case_evidence(case_design_sources(sources, owners))
    stable = []
    assigned = []
    for original, source in zip(packed, scope_scenarios(packed, owners), strict=True):
        if source.category == "data_flow_design":
            source = _assigned_workflows(source, owners)
        # Scope the original headings first. Keep full scenario values and
        # share only the repeated field labels on the outgoing prompt copy.
        source = compact_scenario_rows(source, keep_headings=True)
        if source != original or not source.cacheable:
            assigned.append(replace(source, cacheable=False))
        else:
            stable.append(source)
    return flow_prompt_sources(
        compact_flow_sources(tuple(stable) + tuple(assigned), include_flow=True)
    )


def _assigned_workflows(source: AISource, owners: set[str]) -> AISource:
    """Skip unrelated display routes only if the graph retains their branches."""
    if (
        not owners
        or source.media_type != "application/json"
        or not isinstance(source.content, str)
    ):
        return source
    try:
        data = json.loads(source.content)
        workflows = data["workflows"]
        if not isinstance(workflows, list) or any(
            not isinstance(view["scenario_ids"], list)
            or not isinstance(view["branches"], list)
            for view in workflows
        ):
            return source
        keep = [
            view
            for view in workflows
            if not view["scenario_ids"]
            or any(key.partition("-SC-")[0] in owners for key in view["scenario_ids"])
        ]
        represented = {
            key.partition("-SC-")[0] for view in keep for key in view["scenario_ids"]
        }
        if len(keep) == len(workflows) or not owners <= represented:
            return source
        branches = {
            (step["step_id"], edge["condition"])
            for step in data["steps"]
            for edge in step["transitions"]
        }
        if any(
            (edge["from_step_id"], edge["condition"]) not in branches
            for view in workflows
            for edge in view["branches"]
        ):
            return source
        data["workflows"] = keep
        return replace(
            source, content=json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        )
    except ValueError, TypeError, KeyError, AttributeError, RecursionError:
        return source


async def generate_cases(
    provider: AIProvider,
    request: AIRequest,
    requirement_ids: set[str],
    scenario_ids: set[str],
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
) -> AIResult:
    """Cover every approved story instead of asking for a representative case sample."""
    started = perf_counter()
    request = replace(
        request, messages=tuple(m for m in request.messages if m.role == "user")
    )

    # Each case group uses the approved scenario and design. The complete
    # request remains available to the fallback and independent reviewer.
    inputs = request.sources
    if not request.recovery:
        inputs = draft_sources(
            inputs,
            {
                "data_flow_design",
                "data_mapping_feasibility",
                "entity_relationship_design",
                "architecture_design",
            },
            originals=inputs,
        )
    unique_fields = _unique_case_fields(inputs)
    scenarios_by_requirement: dict[str, set[str]] = {}
    for scenario_id in scenario_ids:
        requirement_id, _, _ = scenario_id.partition("-SC-")
        scenarios_by_requirement.setdefault(requirement_id, set()).add(scenario_id)

    completed = 0

    async def expand(owners: tuple[str, ...]) -> AIResult:
        """Draft a bounded batch and keep every case under its own story."""
        nonlocal completed
        expected = set().union(
            *(scenarios_by_requirement.get(key, set()) for key in owners)
        )
        remaining = expected.copy()

        def validate(output: BaseModel) -> None:
            """Validate each generated test case before saving the baseline."""
            baseline = TestCaseBaselineOutput.model_validate(output)
            actual = {
                scenario for case in baseline.cases for scenario in case.scenario_ids
            }
            wrong_requirement = any(
                len(case.requirement_ids) != 1
                or case.requirement_ids[0] not in owners
                or not set(case.scenario_ids)
                <= scenarios_by_requirement.get(case.requirement_ids[0], set())
                for case in baseline.cases
            )
            if (
                wrong_requirement
                or not actual
                or not actual <= remaining
                or (remaining != expected and actual != remaining)
            ):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    f"Use only {owners}. Each case must belong to its scenario owner. "
                    f"Missing approved scenarios: {sorted(remaining - actual)}. "
                    f"Unexpected scenarios: {sorted(actual - remaining)}."
                )
                raise error

        async def draft_missing() -> AIResult:
            """Draft the outstanding assigned scenarios for this batch."""
            active_owners = [
                key
                for key in owners
                if remaining & scenarios_by_requirement.get(key, set())
            ]
            instruction = render_prompt(
                "test_cases/story_case_messages",
                "draft_assigned_cases",
                requirement_id=", ".join(active_owners),
                scenario_ids=", ".join(sorted(remaining)),
                unique_fields=json.dumps(
                    {
                        key: unique_fields[key]
                        for key in active_owners
                        if key in unique_fields
                    },
                    separators=(",", ":"),
                ),
            )
            return await generate_chunk(
                provider,
                replace(
                    request,
                    messages=(*request.messages, AIMessage("user", instruction)),
                    sources=(
                        sources
                        if len(active_owners) == len(owners)
                        else _case_sources(inputs, set(active_owners))
                    ),
                    recovery=request.recovery or remaining != expected,
                ),
                routine=len(active_owners) == 1 and len(expected) == 1,
                fallback_sources=request.sources,
                validate=validate,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            )

        sources = _case_sources(inputs, set(owners))
        group_started = perf_counter()
        result = await draft_missing()
        for case in result.output.cases:
            remaining.difference_update(case.scenario_ids)
        if remaining:
            extra = await draft_missing()
            result = _combine(
                [result, extra],
                TestCaseBaselineOutput(
                    cases=[*result.output.cases, *extra.output.cases]
                ),
                group_started,
            )
        completed += len(owners)
        report_progress(
            progress,
            stage="test_cases",
            step="drafting_cases",
            message=(
                f"Prepared test cases for {completed} of {len(requirement_ids)} stories"
            ),
        )
        return result

    batches = _case_batches(
        requirement_ids,
        scenarios_by_requirement,
        width=None
        if request.recovery
        else gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
        simple=not request.recovery
        and len(scenario_ids) <= 32
        and simple_case_design(request, requirement_ids),
    )
    results = await run_independent(partial(expand, batch) for batch in batches)
    cases = sorted(
        (case for result in results for case in result.output.cases),
        key=lambda case: case.requirement_ids[0],
    )
    output = TestCaseBaselineOutput(
        cases=[
            case.model_copy(update={"case_id": f"TC-{index:03d}"})
            for index, case in enumerate(cases, 1)
        ]
    )
    draft = _combine(results, output, started)
    return await ensure_case_instructions(
        provider,
        request,
        draft,
        progress,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )


class ReloadInstruction(StructuredOutput):
    """Add a same-record assertion without changing existing executable steps."""

    case_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    after_step: int = Field(ge=0)
    same_record_check: str = Field(min_length=1)


class ReloadPatch(StructuredOutput):
    """Return one insertion for each case missing a browser reload."""

    insertions: list[ReloadInstruction] = Field(min_length=1)


def _insert_reloads(
    original: dict[str, TestCaseOutput], patch: ReloadPatch
) -> TestCaseBaselineOutput:
    """Apply reload steps only to the specified test cases."""
    edits = {edit.case_id: edit for edit in patch.insertions}
    if len(edits) != len(patch.insertions) or edits.keys() != original.keys():
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = "Return one insertion per supplied case ID."
        raise error
    cases = []
    for key, case in original.items():
        edit = edits[key]
        if edit.after_step > len(case.steps):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = f"{key}: after_step must be between 0 and {len(case.steps)}."
            raise error
        steps = case.steps.copy()
        steps.insert(edit.after_step, f"Reload the page. {edit.same_record_check}")
        cases.append(case.model_copy(update={"steps": steps}))
    output = TestCaseBaselineOutput(cases=cases)
    require_instruction_patch(original, output)
    return output


async def _repair_reloads(
    provider: AIProvider,
    request: AIRequest,
    affected: list[TestCaseOutput],
    *,
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> AIResult:
    """Use only the cases that already specify a reload in their expected behaviour."""
    original = {case.case_id: case for case in affected}

    def validate(output: BaseModel) -> None:
        """Check the corrected cases against the reload contract."""
        _insert_reloads(original, ReloadPatch.model_validate(output))

    patch = await generate_chunk(
        provider,
        replace(
            request,
            recovery=True,
            response_schema=ReloadPatch,
            thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
            system_instruction=render_prompt(
                "test_cases/story_case_messages", "insert_reload"
            ),
            sources=(),
            messages=(
                AIMessage(
                    "user", TestCaseBaselineOutput(cases=affected).model_dump_json()
                ),
            ),
        ),
        validate=validate,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )
    return replace(patch, output=_insert_reloads(original, patch.output))


async def ensure_case_instructions(
    provider: AIProvider,
    request: AIRequest,
    draft: AIResult,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> AIResult:
    """Preflight both first drafts and patches before spending a review attempt."""
    output = draft.output
    issues = case_instruction_issues(output)
    if not issues:
        return draft
    report_progress(
        progress,
        stage="test_cases",
        step="refining",
        message=f"Correcting steps in {len(issues)} of {len(output.cases)} cases",
    )
    return await repair_baseline(
        provider,
        request,
        draft,
        issues,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )


def _linked_cases(cases: list[TestCaseOutput], targets: set[str]) -> set[str]:
    """Follow shared owners and explicit case references in both directions."""
    links: dict[str, set[str]] = {}
    for case in cases:
        references = re.findall(
            r"\bTC-\d+\b", case.model_dump_json(exclude={"case_id"})
        )
        for key in (*case.requirement_ids, *references):
            links.setdefault(case.case_id, set()).add(key)
            links.setdefault(key, set()).add(case.case_id)
    pending = list(targets)
    reached = targets.copy()
    while pending:
        adjacent = links.get(pending.pop(), set()) - reached
        pending.extend(adjacent)
        reached.update(adjacent)
    return reached


def independent_case_owners(
    baseline: TestCaseBaselineOutput, scenarios: set[str]
) -> bool:
    """Keep linked owners in the same review, even through an unchanged case."""
    owners = {key.partition("-SC-")[0] for key in scenarios}
    return (
        len(owners) > 1
        and gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY > 1
        and all(
            _linked_cases(baseline.cases, {owner}) & owners == {owner}
            for owner in owners
        )
    )


def case_review_scope(
    before: TestCaseBaselineOutput,
    after: TestCaseBaselineOutput,
    failure: QualityReviewError,
    scenarios: set[str],
    *,
    previous_checklist: set[str] | None = None,
) -> tuple[set[str], str]:
    """Reuse only complete, unaffected coverage after a draft patch."""
    old = {case.case_id: case for case in before.cases}
    current = {case.case_id: case for case in after.cases}
    owners = {key.partition("-SC-")[0] for key in scenarios}
    targets = set(failure.item_reviews)
    if (
        before.retirements != after.retirements
        or len(old) != len(before.cases)
        or len(current) != len(after.cases)
        or not old.keys() <= current.keys()
        or not targets <= old.keys() | owners
        or any(check.status != "consistent" for check in failure.review.decision_checks)
    ):
        return scenarios, ""
    for key, case in old.items():
        if (
            case.requirement_ids != current[key].requirement_ids
            or case.scenario_ids != current[key].scenario_ids
        ):
            return scenarios, ""
    changed = {key for key, case in current.items() if old.get(key) != case}
    if not changed:
        return scenarios, ""

    reviewed = set()
    for row in failure.review.coverage:
        subject = COVERAGE_ID.match(row.evidence)
        if not subject or subject[1] not in scenarios:
            # Additional checks can cover an approved rule beyond the scenario
            # list. They never count as a verdict for an assigned scenario.
            owner = case_gap_owner(row)
            if (
                not owner
                or owner not in owners
                or not failure.item_reviews
                or "-SC-" in row.evidence
            ):
                return scenarios, ""
            targets.add(owner)
            continue
        if subject[1] in reviewed:
            return scenarios, ""
        reviewed.add(subject[1])
        if row.status != "covered":
            targets.add(subject[1].partition("-SC-")[0])
    if reviewed != (
        previous_checklist if previous_checklist is not None else scenarios
    ):
        return scenarios, ""

    # Cross-story findings can name several owners, so item_reviews may be empty.
    # An unlocated finding or conflicting identifiers must get a complete review.
    if not failure.item_reviews:
        for finding in failure.review.findings:
            keys = set(re.findall(r"\b(?:REQ|TC)-\d{3,}\b", finding.location))
            if (
                not keys
                or not keys <= old.keys() | owners
                or (finding.item_key and finding.item_key not in keys)
            ):
                return scenarios, ""
            targets.update(keys)
    if not targets:
        return scenarios, ""
    reached = _linked_cases([*before.cases, *after.cases], targets | changed)
    if not reached <= current.keys() | owners:
        return scenarios, ""
    affected = {key for key in scenarios if key.partition("-SC-")[0] in reached}
    if not affected or affected == scenarios:
        return scenarios, ""
    return affected, render_prompt(
        "test_cases/story_case_messages",
        "verify_case_patch",
        case_ids=", ".join(sorted(changed)),
        unchanged=json.dumps(
            [
                [case.case_id, case.title, case.expected_result]
                for case in after.cases
                if case.case_id not in reached
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    )


async def repair_case_delta(
    provider: AIProvider,
    request: AIRequest,
    prior: AIResult,
    detail: str,
    *,
    storage: ArtifactStorage,
    checkpoint_scope: str,
) -> AIResult:
    """When a finding spans owners, require edits against the frozen draft."""
    started = perf_counter()
    previous = {case.case_id: case for case in prior.output.cases}

    def validate(output: BaseModel) -> None:
        """Validate the proposed changes to individual test cases."""
        patch = TestCaseRevisionOutput.model_validate(output)
        ids = {case.case_id for case in patch.cases}
        if (
            patch.retirements
            or not ids
            or len(ids) != len(patch.cases)
            or (len(previous) > 1 and previous.keys() <= ids)
            or any(
                case.case_id in previous
                and (
                    case == previous[case.case_id]
                    or case.requirement_ids != previous[case.case_id].requirement_ids
                )
                for case in patch.cases
            )
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Patch only changed cases. Keep IDs and owners. No retirements."
            )
            raise error

    patch = await generate_chunk(
        provider,
        replace(
            request,
            response_schema=TestCaseRevisionOutput,
            recovery=True,
            sources=case_review_sources(request.sources, None, None),
            messages=(
                *request.messages,
                AIMessage("assistant", prior.output.model_dump_json()),
                AIMessage(
                    "user",
                    render_prompt(
                        "test_cases/story_case_messages",
                        "repair_draft_delta",
                        detail=detail,
                    ),
                ),
            ),
        ),
        validate=validate,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )
    merged = merge_case_revision(previous, patch.output)
    result = _combine([prior, patch], merged, started)
    return replace(result, latency_ms=result.latency_ms + prior.latency_ms)


class DependencyUpdate(StructuredOutput):
    """Replace only the internal prerequisites on one story."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    prerequisites: list[Annotated[str, Field(pattern=r"^REQ-[0-9]{3,}$")]]


class DependencyPatch(StructuredOutput):
    """Apply linked prerequisite changes atomically to an existing baseline."""

    updates: list[DependencyUpdate] = Field(min_length=1)

    def propose(
        self, baseline: RequirementsBaselineOutput, scope: set[str]
    ) -> RequirementsBaselineOutput:
        """Stage scoped edits without accepting the resulting graph."""
        changes = {row.requirement_id: row.prerequisites for row in self.updates}
        known = {item.requirement_id for item in baseline.requirements}
        if len(changes) != len(self.updates) or not changes.keys() <= scope & known:
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = "Use each edited requirement ID once and only from findings."
            raise error
        stories = []
        for story in baseline.requirements:
            if story.requirement_id in changes:
                external = [
                    d for d in story.dependencies if not is_internal_dependency(d)
                ]
                story = story.model_copy(
                    update={"dependencies": [*changes[story.requirement_id], *external]}
                )
            stories.append(story)
        return baseline.model_copy(update={"requirements": stories})

    def apply_to(
        self, baseline: RequirementsBaselineOutput, scope: set[str]
    ) -> RequirementsBaselineOutput:
        """Accept only a complete repair, including when replaying a checkpoint."""
        candidate = self.propose(baseline, scope)
        require_acyclic_story_dependencies(candidate.requirements)
        return candidate


def _dependency_message(
    baseline: RequirementsBaselineOutput,
    findings: Mapping[str, BaseModel],
    rejection: str | None,
) -> AIMessage:
    """Show the current links, every mutual pair and witnesses for longer loops."""
    links = {row.requirement_id: set(row.dependencies) for row in baseline.requirements}
    payload: dict[str, object] = {
        "graph": [
            row.model_dump(
                include={"requirement_id", "title", "description", "dependencies"}
            )
            for row in baseline.requirements
        ],
        "mutual_pairs": [
            [key, target]
            for key, targets in links.items()
            for target in sorted(targets)
            if key < target and key in links.get(target, ())
        ],
        "findings": {
            key: review.model_dump(
                include={"findings": {"__all__": {"issue", "evidence"}}}
            )["findings"]
            for key, review in findings.items()
        },
    }
    if rejection:
        payload["rejected_patch"] = rejection
    return AIMessage("user", json.dumps(payload, ensure_ascii=False))


async def _repair_dependencies(
    provider: AIProvider,
    request: AIRequest,
    baseline: RequirementsBaselineOutput,
    findings: Mapping[str, BaseModel],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> AIResult:
    """Accumulate scoped edits in memory; checkpoint only the complete repair."""
    started = perf_counter()
    messages = tuple(m for m in request.messages if m.role == "user")
    initial = replace(
        request,
        recovery=True,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt(
            "requirements/story_generation_messages", "repair_dependencies"
        ),
        messages=(*messages, _dependency_message(baseline, findings, None)),
        response_schema=DependencyPatch,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        prompt_version="story-dependencies-v2",
    )
    checkpoint = None
    if storage is not None and checkpoint_scope is not None:
        digest = request_digest(initial, provider, scope=checkpoint_scope)
        checkpoint = f"baseline-chunks/{digest}.json"
        saved = await read_draft(storage, checkpoint, initial)
        if saved is not None:
            try:
                restored = DependencyPatch.model_validate(saved.output).apply_to(
                    baseline, set(findings)
                )
            except ProviderUnavailableError:
                logger.warning("Rejected invalid saved story prerequisites.")
            else:
                return replace(saved, output=restored)

    current, pending = baseline, findings
    retained: dict[str, DependencyUpdate] = {}
    results = []
    rejection = None
    for attempt in range(_CHUNK_ATTEMPTS):
        chunk = initial
        if attempt:
            chunk = replace(
                initial,
                messages=(*messages, _dependency_message(current, pending, rejection)),
            )
        try:
            result = await provider.generate(chunk)
            results.append(result)
            patch = DependencyPatch.model_validate(result.output)
            candidate = patch.propose(current, set(pending))
        except ProviderUnavailableError as error:
            if (
                attempt == _CHUNK_ATTEMPTS - 1
                or error.error_code not in _RETRYABLE_CHUNK_ERRORS
            ):
                raise
            rejection = getattr(error, "detail", str(error))
            continue

        updates = {row.requirement_id: row for row in patch.updates}
        try:
            require_acyclic_story_dependencies(candidate.requirements)
        except StoryDependencyError as error:
            if attempt == _CHUNK_ATTEMPTS - 1:
                raise
            if invalid := error.invalid_rows.intersection(updates):
                rejection = "Unknown, repeated or self prerequisites on: " + ", ".join(
                    sorted(invalid)
                )
            elif extra := error.item_reviews.keys() - pending.keys():
                rejection = "New cycle through fixed stories: " + ", ".join(
                    sorted(extra)
                )
            elif candidate == current:
                rejection = "The proposal left the same invalid links unchanged."
            else:
                current, pending = candidate, error.item_reviews
                retained.update(updates)
                rejection = None
            continue

        if storage is not None and checkpoint is not None:
            complete = DependencyPatch(updates=list((retained | updates).values()))
            await save_draft(storage, checkpoint, complete)
        return _combine(results, candidate, started)
    raise AssertionError("unreachable")


def _case_repair_groups(
    cases: list[TestCaseOutput], findings: dict[str, BaseModel]
) -> list[dict[str, BaseModel]]:
    """Keep shared owners and transitive case links together."""
    if len(findings) < 2 or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY == 1:
        return [findings]
    known = {case.case_id for case in cases} | {
        owner for case in cases for owner in case.requirement_ids
    }
    if not findings.keys() <= known:
        return [findings]
    groups: list[tuple[set[str], dict[str, BaseModel]]] = []
    for key, review in sorted(findings.items()):
        references = set(re.findall(r"\b(?:REQ|TC)-\d+\b", review.model_dump_json()))
        if not references <= known:
            return [findings]
        linked = _linked_cases(cases, references | {key})
        if not linked <= known:
            return [findings]
        group = {key: review}
        remaining = []
        for prior, items in groups:
            if linked.isdisjoint(prior):
                remaining.append((prior, items))
            else:
                linked.update(prior)
                group.update(items)
        groups = [*remaining, (linked, group)]
    return [group for _, group in sorted(groups, key=lambda entry: min(entry[1]))]


async def _repair_case_group(
    provider: AIProvider,
    request: AIRequest,
    baseline: TestCaseBaselineOutput,
    findings: dict[str, BaseModel],
    *,
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    supplemental_ids: frozenset[str],
    isolated: bool,
) -> AIResult:
    """Validate a single group against the immutable baseline before merging."""
    affected = [
        case
        for case in baseline.cases
        if case.case_id in findings or set(case.requirement_ids) & findings.keys()
    ]
    instructions_only = all(
        isinstance(item, CaseInstructionReview) for item in findings.values()
    )
    if (
        instructions_only
        and affected
        and all(case.business_uat or case.audience == "technical" for case in affected)
    ):
        return await _repair_reloads(
            provider,
            request,
            affected,
            storage=storage,
            checkpoint_scope=checkpoint_scope,
        )
    original = {case.case_id: case for case in affected}
    ownership = {frozenset(case.requirement_ids) for case in affected} | {
        frozenset({key}) for key in findings if key.startswith("REQ-")
    }
    # Only narrow optional documents already authorized for this request.
    selections = [
        item.repair_source_ids
        for review in findings.values()
        for item in review.findings
    ]
    if supplemental_ids and selections and None not in selections:
        selected = {key for group in selections if group is not None for key in group}
        if selected <= {str(source.artifact_id) for source in request.sources}:
            request = replace(
                request,
                sources=tuple(
                    source
                    for source in request.sources
                    if str(source.artifact_id) not in supplemental_ids - selected
                ),
            )
    owners = set().union(*ownership)
    sources = (
        scope_scenarios(request.sources, owners, instructions_only=True)
        if instructions_only
        else _case_sources(request.sources, owners)
    )
    first = next(iter(findings.values()))
    review = first.model_copy(
        update={
            field: [row for item in findings.values() for row in getattr(item, field)]
            for field in ("coverage", "decision_checks", "findings")
        }
    )
    reserved = {case.case_id for case in baseline.cases} - original.keys()

    def validate(output: BaseModel) -> None:
        """Keep changed cases and scenario links within the assigned ownership."""
        patch = TestCaseBaselineOutput.model_validate(output)
        if instructions_only:
            require_instruction_patch(original, patch)
        ids = {case.case_id for case in patch.cases}
        # Some replies echo the current case alongside an addition. Keep the
        # original row and validate only actual edits, without hiding duplicate
        # IDs, out-of-scope cases, retirements or an entirely unchanged reply.
        edits = [case for case in patch.cases if case != original.get(case.case_id)]
        if (
            not edits
            or len(ids) != len(patch.cases)
            or patch.retirements
            or ids & reserved
            or any(
                frozenset(case.requirement_ids) not in ownership
                or any(
                    scenario.partition("-SC-")[0] not in case.requirement_ids
                    for scenario in case.scenario_ids
                )
                or (
                    case.case_id in original
                    and set(case.requirement_ids)
                    != set(original[case.case_id].requirement_ids)
                )
                for case in edits
            )
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Keep IDs and ownership inside the supplied scope for selected cases."
            )
            raise error
        if isolated:
            # A worker cannot make a new reference to a peer's temporary ID.
            for case in edits:
                refs = set(
                    re.findall(r"\bTC-\d+\b", case.model_dump_json(exclude={"case_id"}))
                )
                if refs - original.keys():
                    error = ProviderUnavailableError("provider_invalid_response")
                    error.detail = (
                        "Do not link to temporary IDs or cases outside the group."
                    )
                    raise error

    return await generate_chunk(
        provider,
        replace(
            request,
            recovery=True,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt(
                "requirements/story_generation_messages",
                "case_repair_scope",
                next_number=max(int(case.case_id[3:]) for case in baseline.cases) + 1,
            ),
            sources=sources,
            messages=(
                *(message for message in request.messages if message.role == "user"),
                AIMessage(
                    "user",
                    render_prompt(
                        "requirements/story_generation_messages",
                        "repair_selected_cases",
                        key=json.dumps(sorted(sorted(group) for group in ownership)),
                        key_model_dump_json=TestCaseBaselineOutput(
                            cases=affected
                        ).model_dump_json(),
                        review_model_dump_json=review.model_dump_json(),
                    ),
                ),
            ),
            response_schema=TestCaseBaselineOutput,
        ),
        fallback_sources=None if instructions_only else request.sources,
        validate=validate,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )


async def repair_baseline(
    provider: AIProvider,
    request: AIRequest,
    prior: AIResult,
    findings: dict[str, BaseModel],
    *,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
    supplemental_ids: frozenset[str] = frozenset(),
) -> AIResult:
    """Repair against one snapshot and merge the edits in order."""
    started = perf_counter()
    baseline = prior.output
    if isinstance(baseline, RequirementsBaselineOutput):
        full_sources = request.sources
        request = replace(request, sources=compact_sources(full_sources))
        if findings and all(isinstance(r, DependencyReview) for r in findings.values()):
            patches = [
                await _repair_dependencies(
                    provider, request, baseline, findings, storage, checkpoint_scope
                )
            ]
            output = patches[0].output
        else:
            items = {item.requirement_id: item for item in baseline.requirements}

            async def repair_story(key: str, review: BaseModel) -> AIResult:
                """Apply a story's review findings without rewriting its peers."""

                def validate(output: BaseModel) -> None:
                    """Reject a replacement that changes the assigned story ID."""
                    if RequirementOutput.model_validate(output).requirement_id != key:
                        error = ProviderUnavailableError("provider_invalid_response")
                        error.detail = f"Keep the original ID and ownership for {key}."
                        raise error

                return await generate_chunk(
                    provider,
                    replace(
                        request,
                        recovery=True,
                        system_instruction=render_prompt(
                            "requirements/story_generation_messages",
                            "instruction",
                            request_system_instruction=request.system_instruction,
                            optional_detail=render_prompt(
                                "requirements/story_generation_messages",
                                "optional_detail_when",
                            ),
                        ),
                        messages=(
                            *(m for m in request.messages if m.role == "user"),
                            AIMessage(
                                "user",
                                render_prompt(
                                    "requirements/story_generation_messages",
                                    "repair_only",
                                    key=key,
                                    key_model_dump_json=items[key].model_dump_json(),
                                    review_model_dump_json=review.model_dump_json(),
                                ),
                            ),
                        ),
                        response_schema=RequirementOutput,
                    ),
                    fallback_sources=full_sources,
                    validate=validate,
                    storage=storage,
                    checkpoint_scope=checkpoint_scope,
                )

            patches = await run_independent(
                partial(repair_story, key, review) for key, review in findings.items()
            )
            items.update(
                (patch.output.requirement_id, patch.output) for patch in patches
            )
            output = baseline.model_copy(update={"requirements": list(items.values())})
    else:
        groups = _case_repair_groups(baseline.cases, findings)
        patches = await run_independent(
            partial(
                _repair_case_group,
                provider,
                request,
                baseline,
                group,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
                supplemental_ids=supplemental_ids,
                isolated=len(groups) > 1,
            )
            for group in groups
        )
        previous = {case.case_id: case for case in baseline.cases}
        replacement = {}
        additions = []
        for patch in patches:
            for case in patch.output.cases:
                if case == previous.get(case.case_id):
                    continue
                if case.case_id in previous:
                    replacement[case.case_id] = case
                else:
                    additions.append(case)
        # Temporary IDs are local to a worker. Allocate final IDs only after
        # every group has passed validation, in stable group and row order.
        next_id = max(int(key.removeprefix("TC-")) for key in previous) + 1
        cases = [replacement.get(case.case_id, case) for case in baseline.cases]
        cases.extend(
            case.model_copy(update={"case_id": f"TC-{next_id + index:03d}"})
            for index, case in enumerate(additions)
        )
        output = baseline.model_copy(update={"cases": cases})
    result = _combine([prior, *patches], output, started)
    return replace(result, latency_ms=result.latency_ms + prior.latency_ms)
