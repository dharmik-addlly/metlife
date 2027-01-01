"""Plan capability coverage, then expand stories and tests independently.

Each model task has one clear outcome. The application checks stable identities and
combines results; business scope and policy remain evidence-grounded model decisions.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections import defaultdict
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Coroutine,
    Iterable,
    Mapping,
)
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, replace
from functools import cache, partial
from time import perf_counter
from typing import Annotated, Literal
from uuid import NAMESPACE_URL, uuid5

from pydantic import BaseModel, Field, ValidationError, field_validator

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
    ProviderMeter,
    request_digest,
)
from core.v1.services.agents.runtime.contracts import (
    combine_results as _combine,
)
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.evidence_scope import (
    SUPPLEMENTAL_DOCUMENTS,
    RequestEvidenceSelection,
    draft_sources,
    scoped_evidence_request,
)
from core.v1.services.agents.runtime.preparation import preparing_package
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFieldIndex,
    StoryOwnershipConflict,
    candidate_pointer,
    case_gap_owner,
    merge_group_reviews,
    review_artifact,
    source_need_inventory,
)
from core.v1.services.agents.runtime.quality_review_models import (
    IndexedReview,
    ReviewFinding,
    ReviewGap,
    ScopedRepairReview,
    StoryScenarioReview,
)
from core.v1.services.agents.runtime.schemas import (
    DeliveryPriority,
    PriorityRecommendation,
    RequirementImplementationDetailOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    RequirementScenarioOutput,
    RequirementScenarioType,
    StructuredOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.context.package_revision import saved_package
from core.v1.services.data_design.complexity import (
    simple_application_design as simple_case_design,
)
from core.v1.services.data_design.evidence import (
    design_prompt_sources,
)
from core.v1.services.data_design.schemas import (
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.requirements.baseline_contract import (
    CaseInstructionReview,
    CasePolicyReview,
    DependencyReview,
    StoryDependencyError,
    case_instruction_issues,
    case_on_hold,
    compact_scenario_rows,
    context_has_no_open_items,
    enforce_case_policy,
    is_internal_dependency,
    merge_case_revision,
    require_acyclic_story_dependencies,
    require_instruction_patch,
    require_no_new_owner_decisions,
    scenario_conditions,
    scope_scenarios,
)
from core.v1.services.requirements.case_design import (
    case_design_index,
    case_design_sources,
    owner_scenarios,
)
from core.v1.services.requirements.scenario_evidence import authority_index
from core.v1.services.requirements.story_checks import (
    local_review_reasons,
    scoped_messages,
)
from core.v1.services.requirements.story_checks import validate_story as check_story
from core.v1.services.requirements.story_coverage import (
    EarlyDomainReviews,
    _case_labels,
    case_fields,
)
from core.v1.services.requirements.story_handoffs import (
    SharedDecision,
    StoryEvidence,
    shared_evidence,
)
from core.v1.services.requirements.story_review import (
    review_story_patch,
    scenario_addition_target,
    scenario_recheck_rows,
    story_review_instruction,
    story_review_request,
)
from core.v1.services.requirements.story_revision import StoryRevision
from core.v1.services.requirements.story_scope import (
    WORKSHEET_CASE,
    answer_citations,
    bounded_context_draft,
    compact_sources,
    covers_inventory,
    explicit_context_ids,
    numbered_plan_sources,
    section_keys_for,
    small_story_inventory,
    statement_headings,
    unchanged_assumptions,
    writer_rule_labels,
    writer_sources,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import MAX_WORK_ITEM_TITLE_LENGTH
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

_OUTCOME_ID = re.compile(r"\b[A-Z][A-Z0-9_]*-\d+\b")
_CLAIM_ID = re.compile(r"\b(?:[A-Z][A-Z0-9_]*-\d+|[A-Z]+[0-9]+)\b")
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
    context_statement_ids: list[int] = Field(default_factory=list)
    shared_decisions: list[SharedDecision] = Field(
        default_factory=list, exclude_if=lambda rows: not rows
    )
    related_story_ids: list[str] | None = Field(
        default=None, exclude_if=lambda ids: ids is None
    )

    @field_validator("title", mode="before")
    @classmethod
    def trim_title(cls, value: object) -> object:
        """Keep invisible edge padding out of every other writer's title index."""
        return value.strip(" \t\r\n\u200b\ufeff") if isinstance(value, str) else value


class StoryPlan(StructuredOutput):
    """Inventory every capability before writing detailed acceptance scenarios."""

    stories: list[PlannedStory] = Field(min_length=1)
    assumptions: list[str]
    open_questions: list[str]


def _writer_peers(plan: StoryPlan, story: PlannedStory) -> dict[str, str]:
    """Keep named and shared links. Uncertain plans keep all titles."""
    others = {
        row.requirement_id: row
        for row in plan.stories
        if row.requirement_id != story.requirement_id
    }
    titles = {key: row.title for key, row in others.items()}
    if (
        story.related_story_ids is None
        or plan.assumptions
        or plan.open_questions
        or not set(story.related_story_ids) <= others.keys()
        or story.unresolved_decisions
    ):
        return titles
    named = set(story.related_story_ids) | set(_OUTCOME_ID.findall(story.outcome))
    for key, row in others.items():
        if (
            row.related_story_ids is None
            or story.requirement_id in row.related_story_ids
            or story.requirement_id in _OUTCOME_ID.findall(row.outcome)
            or set(row.answer_ids).intersection(story.answer_ids)
            or set(row.context_statement_ids).intersection(story.context_statement_ids)
        ):
            named.add(key)
    return {key: value for key, value in titles.items() if key in named}


def _worksheet_links(sources: tuple[AISource, ...]) -> dict[str, set[str]]:
    """Index direct worksheet references without assigning linked cases to a writer."""
    links: dict[str, set[str]] = {}
    for source in sources:
        if source.category != "context_package" or not isinstance(source.content, str):
            continue
        for line in source.content.partition("## Source register\n")[0].splitlines():
            if not line.startswith("- **Supported:** "):
                continue
            if case := WORKSHEET_CASE.match(line.removeprefix("- **Supported:** ")):
                links.setdefault(case[1], set()).update(_CLAIM_ID.findall(line))
    return links


def _worksheet_excerpt(
    body: str, worksheet: dict[str, set[str]], linked: set[str]
) -> str:
    """Scope complete case-only sections, keeping mixed sections intact."""
    heading, *rows = body.splitlines(keepends=True)
    visible = [heading]
    for row in rows:
        if not row.strip():
            visible.append(row)
            continue
        case = WORKSHEET_CASE.match(row.removeprefix("- **Supported:** "))
        if not case or case[1] not in worksheet or not case_fields(row):
            return body
        if case[1] in linked:
            visible.append(row)
    return "".join(visible) if any(row.strip() for row in visible[1:]) else ""


type _AnswerSections = dict[str, dict[str, list[str]]]


def _story_sources(
    sources: tuple[AISource, ...],
    plan: StoryPlan,
    story: PlannedStory,
    *,
    worksheet: dict[str, set[str]] | None = None,
    handoff: StoryEvidence | None = None,
    answer_sections: _AnswerSections | None = None,
    headings_for: Callable[
        [tuple[AISource, ...]], dict[int, tuple[str, int]]
    ] = statement_headings,
) -> tuple[AISource, ...]:
    """Omit only evidence the plan assigns to other stories."""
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
    if handoff is None:
        handoff = shared_evidence(plan, context.content, headings_for(sources))[
            story.requirement_id
        ]
    keep = {story.requirement_id, *re.findall(r"\bREQ-\d{3,}\b", story.outcome)}
    dependencies = [row for row in plan.stories if row.requirement_id in keep]
    claims = {key for row in dependencies for key in _CLAIM_ID.findall(row.outcome)}
    claims.update(handoff.cases)
    if worksheet is None:
        worksheet = _worksheet_links(sources)
    # A boundary test can reference a fixture whose own expected result sits
    # in a different section. Keep both rows, even with no numbered aliases.
    linked = claims | {
        ref for key in claims for ref in worksheet.get(key, ()) if ref in worksheet
    }
    needed = {name for row in dependencies for name in row.context_sections}
    referenced = set()
    if handoff.rules or handoff.references:
        coordinates = headings_for(sources)
        if not (handoff.rules | handoff.references) <= coordinates.keys():
            return sources
        needed.update(coordinates[uid][0] for uid in handoff.rules)
        lines = context.content.splitlines()
        referenced = {lines[coordinates[uid][1] - 1] for uid in handoff.references}
    protected = {"scope", "out of scope", "exclusions"}
    text = context.content
    # A formal answer can govern a rule in another section. The plan routes
    # the answer message, but its cited facts must travel with it as well.
    if story.answer_ids:
        if answer_sections is None:
            answer_sections = _answer_sections(context)
        for key in story.answer_ids:
            protected.update(answer_sections.get(key, ()))
    # Grants can govern actions outside their owning story. Keep the entire
    # section, including qualifiers, even if individual rows are assigned.
    protected.update(
        part.splitlines()[0].casefold()
        for part in text.split("\n## ")[1:]
        if "- **Supported:** Permission · " in part
    )
    case_owners = {
        key for row in plan.stories for key in _CLAIM_ID.findall(row.outcome)
    }
    scoped_case_sections = (
        bool(worksheet)
        and worksheet.keys() <= case_owners
        and not plan.open_questions
        and not plan.assumptions
        and all(
            row.related_story_ids is not None and not row.unresolved_decisions
            for row in plan.stories
        )
    )
    numbered_sections = set()
    if any(row.context_statement_ids for row in plan.stories):
        headings = headings_for(sources)
        readers: dict[int, set[str]] = {}
        shared = set(owners)
        for row in plan.stories:
            routed = set()
            for uid in row.context_statement_ids:
                if uid not in headings:
                    return sources
                heading, _ = headings[uid]
                if heading not in row.context_sections:
                    return sources
                numbered_sections.add(heading)
                readers.setdefault(uid, set()).add(row.requirement_id)
                routed.add(heading)
            # Narrow a heading only if every interested story opted in.
            shared.update(set(row.context_sections) - routed)
        lines = text.splitlines(keepends=True)
        # Keep linked cases visible even if the model assigned a worksheet
        # alias to one writer but mentioned its business ID elsewhere.
        for uid, assigned in readers.items():
            _, number = headings[uid]
            line = lines[number - 1].removeprefix("- **Supported:** ")
            if case := WORKSHEET_CASE.match(line):
                key = case[1]
                if key not in case_owners or key in linked or claims & worksheet[key]:
                    assigned.add(story.requirement_id)
        for uid, assigned in readers.items():
            heading, number = headings[uid]
            if (
                len(assigned) == 1
                and uid not in handoff.rules
                and uid not in handoff.references
                and not assigned & keep
                and heading in needed
                and heading not in shared
                and heading.casefold() not in protected
            ):
                lines[number - 1] = ""
        text = "".join(lines)
    prefix, *parts = re.split(r"(?m)(?=^## )", text)
    sections = {part.splitlines()[0][3:]: part for part in parts}
    if (
        prefix.strip() != "# Context Package"
        or len(parts) != len(sections)
        or not owners.keys() <= sections.keys()
        or "Source register" not in sections
    ):
        return sources
    assigned_sections = {name for row in plan.stories for name in row.context_sections}
    if not assigned_sections <= sections.keys():
        return sources
    selected = [prefix]
    for heading, body in sections.items():
        if (
            scoped_case_sections
            and heading not in numbered_sections
            and heading not in owners
            and heading.casefold() not in protected
        ):
            visible = linked
            if heading in needed:
                # An interested reader also needs tests naming its fixtures.
                visible = linked | {
                    key for key, refs in worksheet.items() if refs & claims
                }
            body = _worksheet_excerpt(body, worksheet, visible)
            if not body:
                continue
        assigned = owners.get(heading, set())
        removable = heading not in needed and (
            (len(assigned) == 1 and not keep & assigned)
            or (not assigned and heading in assigned_sections)
        )
        if (
            heading == "Source register"
            # Assigning an exclusion to one owner must not hide the approved
            # scope boundary from other writers or invalidate their drafts.
            or heading.casefold() in protected
            or not removable
            # A named rule outranks a planner's incomplete section list. Keep
            # its conditions and exceptions together for both writer and reviewer.
            or linked & explicit_context_ids((replace(context, content=body),))
            or "- **Open item:**" in body
            or "- **Assumption:**" in body
            or not body.splitlines()[2:]
            or any(
                line and not line.startswith("- **Supported:** ")
                for line in body.splitlines()[1:]
            )
        ):
            selected.append(body)
        elif referenced:
            # A phrase is a retrieval hint only. Preserve the original rule
            # and citation without pulling in the rest of its section.
            matching = [line for line in body.splitlines() if line in referenced]
            if matching:
                selected.append(f"## {heading}\n\n" + "\n".join(matching) + "\n\n")
    excerpt = "".join(selected)
    if excerpt == context.content or (
        len(context.content.encode()) >= 4_000
        and len(excerpt.encode()) >= int(0.8 * len(context.content.encode()))
    ):
        return sources
    # Never invalidate the shared document prefix for a single story slice.
    return (
        *(s for s in sources if s is not context and s.cacheable),
        replace(context, content=excerpt, cacheable=False),
        *(s for s in sources if s is not context and not s.cacheable),
    )


def _answer_sections(source: AISource) -> _AnswerSections:
    """Keep cited sections and their supported rules together for each answer."""
    if not isinstance(source.content, str):
        return {}
    try:
        package = saved_package(source.content)
    except ValueError:
        return {}
    if not package:
        return {}
    result: _AnswerSections = {}
    for section in package.sections:
        for statement in section.statements:
            for reference in statement.source_references:
                sections = result.setdefault(reference, {})
                rules = sections.setdefault(section.heading.casefold(), [])
                if statement.classification == "supported":
                    rules.append(statement.text)
    return result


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


def _reconciled_plan(
    plan: StoryPlan, source: AISource, claims: set[str], headings: frozenset[str]
) -> bool:
    """Permit a focused boundary check only when the final reviews own proof."""
    if plan.open_questions or plan.assumptions or len(plan.stories) < 3:
        return False
    assigned = set()
    for story in plan.stories:
        if (
            story.unresolved_decisions
            or story.related_story_ids is None
            or story.source_references != [str(source.artifact_id)]
            or not set(story.context_sections) <= headings
            or story.exclusive_context_sections
            or not story.outcome.strip()
        ):
            return False
        assigned.update(_CLAIM_ID.findall(story.outcome))
    return claims <= assigned


def _complete_plan_assignments(
    plan: StoryPlan,
    source: AISource,
    aliases: dict[int, tuple[str, int]],
    claims: set[str],
) -> bool:
    """Prove unambiguous ownership before deferring semantics to final review."""
    if (
        plan.assumptions
        or plan.open_questions
        or not isinstance(source.content, str)
        or len({s.title.strip().casefold() for s in plan.stories}) != len(plan.stories)
    ):
        return False
    package = saved_package(source.content)
    if not package:
        return False
    sections = {section.heading: section for section in package.sections}
    if len(sections) != len(package.sections):
        return False
    covered: set[str] = set()
    section_owners: dict[str, set[str]] = defaultdict(set)
    rule_owners: dict[int, set[str]] = defaultdict(set)
    for story in plan.stories:
        if (
            story.unresolved_decisions
            or story.related_story_ids is None
            or story.exclusive_context_sections
            or story.shared_decisions
            or not story.outcome.strip()
            or story.source_references != [str(source.artifact_id)]
            or not story.context_sections
            or not set(story.context_sections) <= sections.keys()
        ):
            return False
        for name in story.context_sections:
            section_owners[name].add(story.requirement_id)
        for key in story.context_statement_ids:
            if key not in aliases or aliases[key][0] not in story.context_sections:
                return False
            rule_owners[key].add(story.requirement_id)
        covered.update(_CLAIM_ID.findall(story.outcome))
    if not claims <= covered or set(section_owners) != sections.keys():
        return False
    for heading, section in sections.items():
        if any(row.classification != "supported" for row in section.statements):
            return False
        keys = {key for key, (owner, _) in aliases.items() if owner == heading}
        if len(section_owners[heading]) == 1:
            # A writer that selected individual rows receives only those rows.
            # If none were selected, the complete section is in its prompt.
            chosen = keys & rule_owners.keys()
            if chosen and chosen != keys:
                return False
        elif (
            len(keys) != len(section.statements)
            or any(len(rule_owners[key]) != 1 for key in keys)
            or {owner for key in keys for owner in rule_owners[key]}
            != section_owners[heading]
        ):
            return False
    return True


class _PlanRevision(StructuredOutput):
    """Resume the last structurally valid repair, still subject to full review."""

    plan: StoryPlan
    attempt: int = Field(ge=1, le=3)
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


def _new_routing_gap(
    error: QualityReviewError, scope: set[str], edited: set[str]
) -> bool:
    """Allow one more patch only for newly exposed, local evidence assignments."""
    return (
        bool(scope)
        and not scope & edited
        and all(key.startswith("REQ-") for key in scope)
        and all(
            re.fullmatch(
                r"/?stories/\d+/(?:context_sections|exclusive_context_sections|context_statement_ids)(?:/\d+)?",
                candidate_pointer(item.location, "StoryPlan"),
            )
            for item in error.review.findings
        )
    )


def _drop_invalid_shared_decisions(
    plan: StoryPlan,
    *,
    statements: dict[int, tuple[str, int]] | None,
    worksheet_ids: frozenset[str],
) -> None:
    """Keep evidence global when optional shared_decisions links cite invalid IDs."""
    ids = {story.requirement_id for story in plan.stories}
    valid_rules = (statements or {}).keys()
    for story in plan.stories:
        if not story.shared_decisions:
            continue
        kept = []
        for decision in story.shared_decisions:
            if (
                set(decision.readers) <= ids - {story.requirement_id}
                and set(decision.rule_ids) <= valid_rules
                and set(decision.example_ids) <= worksheet_ids
            ):
                kept.append(decision)
            else:
                logger.warning(
                    "Dropping invalid shared_decisions link on %s "
                    "(keeping evidence global): readers=%s rule_ids=%s example_ids=%s",
                    story.requirement_id,
                    decision.readers,
                    decision.rule_ids,
                    decision.example_ids,
                )
        story.shared_decisions = kept


def _closed_context_patch(patch: StoryPlanPatch) -> StoryPlanPatch:
    """Exclude owner requests that the approved package cannot authorize."""
    if not patch.open_questions and not any(
        row.unresolved_decisions for row in patch.stories
    ):
        return patch
    return patch.model_copy(
        update={
            "open_questions": None,
            "stories": [
                row.model_copy(update={"unresolved_decisions": []})
                if row.unresolved_decisions
                else row
                for row in patch.stories
            ],
        }
    )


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
    if request.response_schema is TestCaseBaselineOutput:
        body_size = sum(len(message.text.encode()) for message in request.messages)
        for source in request.sources:
            if not isinstance(source.content, str):
                return request
            body_size += len(source.content.encode())
        if body_size > max(gemini_config.GEMINI_MAX_PREPARED_SOURCE_BYTES, 360_000):
            return request
    else:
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
        # A short story still defines business rules and acceptance scenarios.
        thinking_level="low"
        if request.response_schema is TestCaseBaselineOutput
        and gemini_config.GEMINI_ROUTINE_THINKING_LEVEL == "low"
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
    checkpoint_request: AIRequest | None = None,
    attempts: int = _CHUNK_ATTEMPTS,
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
        # Private hints may guide the initial plan, but the full fallback must
        # be bound to the same canonical evidence as the primary checkpoint.
        canonical = checkpoint_request or request
        if fallback_sources is not None and canonical.sources != fallback_sources:
            scope = request_digest(
                replace(canonical, sources=fallback_sources), provider, scope=scope
            )
        if initial != request:
            scope = request_digest(initial, provider, scope=scope)
        digest = request_digest(canonical, provider, scope=scope)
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
    rejected_case_outputs: set[str] = set()
    for attempt in range(attempts):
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
                except ProviderUnavailableError as error:
                    if isinstance(
                        output, (TestCaseBaselineOutput, TestCaseRevisionOutput)
                    ):
                        # The validator and assigned cases are fixed within this
                        # chunk. New prompt wording cannot make the same edit valid.
                        digest = hashlib.sha256(
                            output.model_dump_json().encode()
                        ).hexdigest()
                        if digest in rejected_case_outputs:
                            error.retry_stopped = True
                            error.rejected_candidate_hash = digest
                        rejected_case_outputs.add(digest)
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
            if error.retry_stopped or error.retry_after_seconds or attempts == 1:
                raise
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
                attempt == attempts - 1
                or error.error_code not in _RETRYABLE_CHUNK_ERRORS
            ):
                logger.warning(
                    "Chunk draft failed permanently: schema=%s attempt=%d/%d "
                    "error_code=%s detail=%s",
                    chunk.response_schema.__name__,
                    attempt + 1,
                    attempts,
                    error.error_code,
                    str(getattr(error, "detail", error))[:300],
                )
                raise
            if fallback_sources is not None and story_to_retitle is None:
                base = replace(base, sources=fallback_sources)
                request = base
            detail = getattr(error, "detail", str(error))
            logger.warning(
                "Chunk draft rejected; retrying: schema=%s attempt=%d/%d "
                "error_code=%s detail=%s",
                chunk.response_schema.__name__,
                attempt + 1,
                attempts,
                error.error_code,
                detail[:300],
            )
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
                    thinking_level="low",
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


class StoryCounterexamples(StructuredOutput):
    """Concrete contradictions found independently of source coverage."""

    gaps: list[ReviewGap]


class ScenarioRecheck(StoryCounterexamples):
    """Record which changed or disputed examples were checked against the baseline."""

    checked_rows: list[str]


def _consistency_candidate(candidate: RequirementsBaselineOutput) -> str:
    """Share repeated metadata while keeping named fields and row indices intact."""
    omit = {"title", "scenario_type"}
    if all(
        scenario.coverage_status == "specified"
        for story in candidate.requirements
        for scenario in story.acceptance_scenarios
    ):
        # Conditional outcomes need the rationale and decision status to
        # distinguish open policy from an unconditional behavioral claim.
        omit.update({"coverage_rationale", "coverage_status"})
    visible = candidate.model_dump(
        exclude={
            "requirements": {"__all__": {"acceptance_scenarios": {"__all__": omit}}}
        }
    )
    stories = visible["requirements"]
    refs = stories[0]["source_references"]
    if all(story["source_references"] == refs for story in stories):
        visible["source_references_for_all_requirements"] = refs
        for story in stories:
            del story["source_references"]
    for story in stories:
        for detail in story["implementation_details"]:
            if detail["status"] == "specified":
                del detail["status"]
    # Large baselines repeat the same four column labels for every scenario.
    # Keep the original array positions and every value, including the extra
    # decision fields when present. Small drafts keep readable named records.
    if sum(len(s["acceptance_scenarios"]) for s in stories) > 64:
        columns = list(stories[0]["acceptance_scenarios"][0])
        visible["acceptance_scenario_columns"] = columns
        for story in stories:
            story["acceptance_scenarios"] = [
                [scenario[key] for key in columns]
                for scenario in story["acceptance_scenarios"]
            ]
    return json.dumps(visible, ensure_ascii=False, separators=(",", ":"))


async def review_story_consistency(
    provider: AIProvider,
    request: AIRequest,
    candidate: RequirementsBaselineOutput,
    review: Callable[[], Awaitable[AIResult]],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    *,
    review_notes: tuple[AIMessage, ...] = (),
    changed_rows: tuple[str, ...] = (),
    previous: RequirementsBaselineOutput | None = None,
    failure: QualityReviewError | None = None,
    preview_selection: RequestEvidenceSelection | None = None,
) -> AIResult:
    """Check the executable examples while the primary reviewer checks coverage."""
    started = perf_counter()
    visible = _consistency_candidate(candidate)
    projected = AISource(
        uuid5(NAMESPACE_URL, visible),
        "scenarios.json",
        "candidate_for_review",
        "application/json",
        visible,
        cacheable=False,
    )
    decisions = tuple(m for m in request.messages if m.decision_records) + review_notes
    challenge = replace(
        request,
        sources=compact_sources(request.sources),
        messages=decisions,
        system_instruction=render_prompt(
            "requirements/story_generation_messages", "challenge_scenarios"
        ),
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        prompt_version="story-counterexamples-v5",
        response_schema=StoryCounterexamples,
    )
    # The primary coverage check may need to start over even after the independent
    # probe finished. Reuse that probe only for the same evidence and decisions.
    scope = request_digest(challenge, provider)
    if failure is not None:
        previous_scope = getattr(failure, "challenge_scope", None)
        # An approved context can gain an index after a preview. Match the
        # original prompt, model, decisions and bytes before reusing its verdict.
        same_scope = previous_scope == scope or (
            preview_selection is not None
            and previous_scope
            == request_digest(
                replace(challenge, evidence_selection=preview_selection), provider
            )
        )
        if not same_scope:
            changed_rows = ()
        elif previous is not None and not changed_rows:
            changed_rows = scenario_recheck_rows(previous, candidate, failure)
    index = authority_index(request.sources, candidate)
    if cases := index.candidates(set(index.cases)):
        decisions += (
            AIMessage(
                "user",
                render_prompt(
                    "requirements/story_generation_messages",
                    "compare_grants",
                    evidence=index.evidence(cases),
                ),
            ),
        )
    challenge = replace(
        challenge,
        sources=(*challenge.sources, projected),
        messages=decisions,
    )
    if changed_rows:
        # Keep all approved evidence, rules and scenarios in view. The prior
        # challenge proved the unchanged examples. Check the changed examples
        # and their effects on any other story, with explicit row coverage.
        challenge = replace(
            challenge,
            response_schema=ScenarioRecheck,
            system_instruction=render_prompt(
                "requirements/story_generation_messages",
                "recheck_counterexamples",
                rows=json.dumps(changed_rows),
            ),
            messages=(
                *challenge.messages,
                AIMessage("user", compact_story_feedback(failure)),
            )
            if failure
            else challenge.messages,
        )

    def verify_rows(output: BaseModel) -> None:
        """An empty, partial or stale response cannot certify a repair."""
        checked = [
            _repair_pointer(row)
            for row in ScenarioRecheck.model_validate(output).checked_rows
        ]
        if len(checked) != len(changed_rows) or set(checked) != set(changed_rows):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Verify every listed row exactly once and report all gaps. "
                f"Copy these row paths into checked_rows: {json.dumps(changed_rows)}"
            )
            raise error

    async def primary() -> AIResult | QualityReviewError:
        """Keep review findings available to the independent consistency check."""
        try:
            return await review()
        except QualityReviewError as failure:
            return failure

    main, probe = await run_independent(
        (
            primary,
            partial(
                generate_chunk,
                provider,
                challenge,
                validate=verify_rows if changed_rows else None,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            ),
        )
    )
    if not probe.output.gaps:
        if isinstance(main, QualityReviewError):
            main.usage = (*main.usage, probe)
            main.challenge_scope = scope
            raise main
        return _combine([probe, main], main.output, started)
    # A negative result is additional repair evidence. A successful probe
    # alone never establishes source coverage or permits publication.
    gaps = IndexedReview(
        # The grouping code needs the same pointer for the finding and its
        # missing verdict, including escaped paths to a scenario collection.
        gaps=[
            gap.model_copy(update={"location": _repair_pointer(gap.location)})
            for gap in probe.output.gaps
        ],
        matches=[],
        decision_checks=[],
    ).expand()
    counterexamples = QualityReviewError(gaps)
    counterexamples.usage = (probe,)
    try:
        return merge_group_reviews(
            [main, counterexamples], candidate, started, include_first_coverage=True
        )
    except QualityReviewError as error:
        error.challenge_scope = scope
        # A correction may reuse the successful coverage verdict after verifying
        # its candidate and approved inputs, even when another execution resumes it.
        if isinstance(main, AIResult):
            error.verified_primary = main.output
        raise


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


@dataclass(frozen=True)
class RuleTarget:
    """Only a specific existing rule and explicitly missing details are editable."""

    index: int | None
    additions: bool
    scenarios: bool = True


class StoryRulePatch(StructuredOutput):
    """Bind one corrected rule and its required executable examples together."""

    corrected_detail: str | None = Field(min_length=1)
    new_details: list[RequirementImplementationDetailOutput]
    acceptance_scenarios: list[RequirementScenarioOutput]

    def apply_rule(
        self, story: RequirementOutput, target: RuleTarget
    ) -> RequirementOutput:
        """Keep the existing rule's identity, status and all unassigned rows."""
        details = story.implementation_details.copy()
        prior = details[target.index] if target.index is not None else None
        patched = story
        if self.acceptance_scenarios:
            patched = StoryScenarioPatch(
                acceptance_scenarios=self.acceptance_scenarios
            ).apply_to(story)
        added = {d.detail.strip() for d in self.new_details}
        if (
            (
                prior is None
                and (not target.additions or self.corrected_detail is not None)
            )
            or (
                prior is not None
                and (
                    prior.status != "specified"
                    or not self.corrected_detail
                    or self.corrected_detail.split() == prior.detail.split()
                )
            )
            or (
                target.scenarios
                and patched.acceptance_scenarios == story.acceptance_scenarios
            )
            or bool(self.new_details) != target.additions
            or any(d.status != "specified" for d in self.new_details)
            or len(added) != len(self.new_details)
            or added.intersection(
                {
                    "",
                    (self.corrected_detail or "").strip(),
                    *(d.detail.strip() for d in details),
                }
            )
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Change the assigned rule and its scenarios. Supply new, specified "
                "details only when the review requests additions."
            )
            raise error
        if target.index is not None:
            details[target.index] = details[target.index].model_copy(
                update={"detail": self.corrected_detail}
            )
        return patched.model_copy(
            update={"implementation_details": [*details, *self.new_details]}
        )


def _local_test_subjects(
    error: QualityReviewError, story: RequirementOutput
) -> frozenset[str]:
    """Recognize a local test ID only when it names one verified rule gap."""
    if len(error.usage) != 1 or not isinstance(
        proposal := error.usage[0].output, StoryScenarioReview
    ):
        return frozenset()
    coverage = error.review.coverage
    if len(coverage) != len(proposal.matches) + len(proposal.gaps):
        return frozenset()
    eligible = {
        f"TEST_{i}"
        for i, rule in enumerate(story.implementation_details)
        if rule.status == "specified"
    }
    seen = set()
    for check in coverage:
        subject = COVERAGE_ID.match(check.evidence)
        if subject:
            if subject[1] in seen or check.status != "missing":
                eligible.discard(subject[1])
            seen.add(subject[1])
    return frozenset(seen & eligible)


def _scenario_gaps(
    error: QualityReviewError,
    owner: str,
    *,
    detail_paths: frozenset[str] = frozenset(),
    scenarios: list[RequirementScenarioOutput] | None = None,
    test_subjects: frozenset[str] = frozenset(),
) -> set[str]:
    """Narrow only unambiguous scenario findings for the current story."""

    def scenario_location(location: str, key: str | None = owner) -> bool:
        """Only this review's single candidate can own the target."""
        path = candidate_pointer(
            location.replace(r"\/", "/"), "RequirementsBaselineOutput"
        )
        if path in detail_paths:
            return key == owner
        match = re.fullmatch(
            r"/?(?:requirements/0/)?acceptance_scenarios"
            r"(?:/(0|[1-9][0-9]{0,5})(?:/(?:given|when|then|title|coverage_rationale))?)?",
            path,
        )
        if match is None:
            return False
        if match[1] is None or scenarios is None:
            return key == owner
        index = int(match[1])
        # A scenario ID can identify its owner only when the exact row agrees.
        return index < len(scenarios) and (
            key == owner
            or (key == scenarios[index].scenario_id and key.startswith(owner + "-SC-"))
        )

    def finding_owner(finding: ReviewFinding) -> str | None:
        """The single-story reviewer may return the test ID as its item key."""
        if finding.item_key in test_subjects:
            subject = COVERAGE_ID.match(finding.evidence)
            if subject and subject[1] == finding.item_key:
                return owner
        return finding.item_key

    review = error.review
    if (
        any(c.status != "consistent" for c in review.decision_checks)
        or any(
            c.status != "covered"
            and (
                c.status not in {"missing", "conflict"}
                or not scenario_location(c.candidate_location)
            )
            for c in review.coverage
        )
        or any(
            f.severity != "material"
            or not scenario_location(f.location, finding_owner(f))
            for f in review.findings
        )
    ):
        return set()
    return {" ".join(f.issue.casefold().split()) for f in review.findings}


def _scenario_identities(item: RequirementOutput) -> set[tuple[str, str, str]]:
    """An added example must preserve the identity and status of prior cases."""
    return {
        (row.scenario_id, row.scenario_type, row.coverage_status)
        for row in item.acceptance_scenarios
    }


def _proposed_story(
    error: QualityReviewError,
    story: RequirementOutput,
    target: RuleTarget | None,
    validate: Callable[[BaseModel], None],
) -> RequirementOutput | None:
    """Only trust edits from one complete review of this exact candidate."""
    if len(error.usage) != 1:
        return None
    proposal = error.usage[0].output
    if (
        not isinstance(proposal, StoryScenarioReview)
        or proposal.corrected_index != (target.index if target else None)
        # A partial verdict can surface blockers before all citations validate.
        or len(error.review.coverage) != len(proposal.matches) + len(proposal.gaps)
    ):
        return None
    try:
        if target is not None:
            candidate = StoryRulePatch(
                corrected_detail=proposal.corrected_detail,
                new_details=proposal.new_details,
                acceptance_scenarios=proposal.acceptance_scenarios,
            ).apply_rule(story, target)
        else:
            if proposal.corrected_detail is not None or proposal.new_details:
                return None
            candidate = StoryScenarioPatch(
                acceptance_scenarios=proposal.acceptance_scenarios
            ).apply_to(story)
        validate(candidate)
    except ProviderUnavailableError, ValidationError:
        # Preserve the findings and let the existing writer repair them.
        return None
    return candidate if candidate != story else None


def _rule_target(
    error: QualityReviewError,
    story: RequirementOutput,
    *,
    test_subjects: frozenset[str] = frozenset(),
) -> RuleTarget | None:
    """Allow missing rules and at most one unambiguous existing rule."""
    paths = {
        candidate_pointer(f.location.replace(r"\/", "/"), "RequirementsBaselineOutput")
        for f in error.review.findings
    }
    details = [p for p in paths if "/implementation_details/" in p]
    collection = "/requirements/0/implementation_details"
    if collection in paths:
        verdicts = {
            check.status
            for check in error.review.coverage
            if candidate_pointer(
                check.candidate_location.replace(r"\/", "/"),
                "RequirementsBaselineOutput",
            )
            == collection
        }
        if verdicts != {"missing"}:
            return None
    if not details and collection in paths:
        if not _scenario_gaps(
            error,
            story.requirement_id,
            detail_paths=frozenset({collection}),
            scenarios=story.acceptance_scenarios,
            test_subjects=test_subjects,
        ):
            return None
        return RuleTarget(None, True, bool(paths - {collection}))
    if len(details) != 1:
        return None
    match = re.fullmatch(
        r"/?requirements/0/implementation_details/(0|[1-9][0-9]{0,5})/detail",
        details[0],
    )
    if not match:
        return None
    index = int(match[1])
    allowed = frozenset({details[0], collection} & paths)
    if (
        index >= len(story.implementation_details)
        or story.implementation_details[index].status != "specified"
        or not _scenario_gaps(
            error,
            story.requirement_id,
            detail_paths=allowed,
            scenarios=story.acceptance_scenarios,
            test_subjects=test_subjects,
        )
    ):
        return None
    return RuleTarget(index, collection in allowed, bool(paths - allowed))


def compact_story_feedback(error: QualityReviewError) -> str:
    """Undo duplicate coverage prose introduced by IndexedReview.expand for prompts."""
    return _compact_feedback(json.loads(error.repair_detail))


def _compact_feedback(detail: dict) -> str:
    """Collapse identical checks and findings in the prompt copy only."""
    for name in ("coverage", "findings", "decision_checks"):
        detail[name] = list(
            {json.dumps(row, sort_keys=True): row for row in detail[name]}.values()
        )
    unique = {}
    for finding in detail["findings"]:
        key = finding["location"], finding["issue"], finding["evidence"]
        unique[key] = finding if key not in unique else None
    remaining = []
    for check in detail["coverage"]:
        key = check["candidate_location"], check["explanation"], check["evidence"]
        finding = unique.get(key)
        if (
            finding is None
            or check["candidate_quote"] is not None
            or check["candidate_reference"] is not None
            or "coverage_status" in finding
        ):
            remaining.append(check)
        else:
            finding["coverage_status"] = check["status"]
    detail["coverage"] = remaining
    return json.dumps(detail, ensure_ascii=False, separators=(",", ":"))


async def _write_story_repair(
    provider: AIProvider,
    request: AIRequest,
    base: RequirementOutput,
    validate: Callable[[BaseModel], None],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    *,
    target: RuleTarget | None,
    scenario_only: bool,
    feedback: str,
) -> AIResult:
    """Fall back to the writer when no complete, in-scope proposal is available."""
    current = base.model_dump_json()
    if target is not None:
        schema = StoryRulePatch
        if target.index is None:
            instruction = render_prompt(
                "requirements/story_generation_messages",
                "add_rules_and_scenarios",
                story=current,
                findings=feedback,
            )
        else:
            instruction = render_prompt(
                "requirements/story_generation_messages",
                "correct_rule_and_scenarios",
                index=str(target.index),
                additions=str(target.additions).lower(),
                scenarios=str(target.scenarios).lower(),
                story=current,
                findings=feedback,
            )
    else:
        schema = StoryScenarioPatch if scenario_only else request.response_schema
        instruction = render_prompt(
            "requirements/story_generation_messages",
            "correct_story_scenarios" if scenario_only else "correct_one_story",
            story=current,
            findings=feedback,
        )
    repair = replace(
        request,
        recovery=True,
        response_schema=schema,
        messages=(*request.messages, AIMessage("user", instruction)),
    )

    def merge(output: BaseModel) -> RequirementOutput:
        """Apply the scoped correction to the original story."""
        if target is not None:
            return StoryRulePatch.model_validate(output).apply_rule(base, target)
        return StoryScenarioPatch.model_validate(output).apply_to(base)

    patching = scenario_only or target is not None
    result = await generate_chunk(
        provider,
        repair,
        validate=(lambda output: validate(merge(output))) if patching else validate,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )
    return replace(result, output=merge(result.output)) if patching else result


async def _review_story(
    provider: AIProvider,
    request: AIRequest,
    story: PlannedStory,
    results: list[AIResult],
    validate: Callable[[BaseModel], None],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    *,
    plan: StoryPlan | None = None,
    propose_scenarios: bool = False,
    progress: ProgressReporter | None = None,
) -> AIResult:
    """Carry the original answer into an independent check of one assigned story."""
    started = perf_counter()
    draft = results[-1]
    # Keep the complete original review as the retry key. Only the prompt shrinks.
    findings: dict[str, str] = {}
    seen = {draft.output.model_dump_json()}
    previous_gaps: set[str] = set()
    added_proof = False
    changed: set[str] = set()
    changed_rules: set[int] = set()
    checks: list[str] = []
    for attempt in range(4):
        if attempt:
            report_progress(
                progress,
                stage="requirements",
                step="checking",
                message=f"Rechecking {draft.output.requirement_id} after corrections",
            )
        review_request = story_review_request(request)
        required = changed | {f"RULE_{index}" for index in changed_rules}
        if checks:
            review_request = replace(
                review_request,
                messages=(
                    *review_request.messages,
                    AIMessage(
                        "user",
                        render_prompt(
                            "requirements/story_generation_messages",
                            "story_regression_checks",
                            issues=json.dumps(checks, ensure_ascii=False),
                        ),
                    ),
                ),
            )
        if checks or (propose_scenarios and attempt == 0):
            instruction = (
                load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
                + "\n\n"
                + render_prompt(
                    "requirements/story_generation_messages",
                    "verify_scenario_changes" if checks else "review_closed_story",
                )
            )
        else:
            instruction = story_review_instruction(single=True)
        propose = propose_scenarios and attempt < 3
        try:
            audit = await review_artifact(
                provider,
                review_request,
                # A story repair can only edit the story. Keep the same shared
                # decisions the writer saw and the final baseline will publish.
                RequirementsBaselineOutput(
                    requirements=[draft.output],
                    assumptions=plan.assumptions if plan else [],
                    open_questions=plan.open_questions if plan else [],
                ),
                review_instruction=instruction,
                propose_scenarios=propose,
                # Only a complete, scenario-only proposal can reuse rule checks.
                require_rule_tests=propose_scenarios
                and (not checks or bool(changed_rules)),
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                required_coverage_ids=set(story.answer_ids) | required,
                include_generation_contract=False,
                resume_coverage=True,
                storage=storage,
                thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            )
        except QualityReviewError as error:
            results.extend(error.usage)
            detail = error.repair_detail
            base = draft.output
            test_subjects = (
                _local_test_subjects(error, base)
                if propose and (not checks or changed_rules)
                else frozenset()
            )
            gaps = _scenario_gaps(
                error,
                base.requirement_id,
                scenarios=base.acceptance_scenarios,
                test_subjects=test_subjects,
            )
            target = (
                None if gaps else _rule_target(error, base, test_subjects=test_subjects)
            )
            issues = {
                " ".join(f.issue.casefold().split()) for f in error.review.findings
            }
            # Keep the three-edit ceiling. The last edit requires new evidence
            # gaps after real progress, with a bounded scope and a fresh review.
            if (
                attempt == 3
                or detail in findings
                or ((gaps or target) and issues & previous_gaps)
                or (
                    attempt == 2
                    and not ((gaps and added_proof) or (target and target.scenarios))
                )
            ):
                raise
            previous_gaps.update(issues)
            findings[detail] = compact_story_feedback(error)
            scoped = (
                propose_scenarios
                and bool(gaps or target)
                and any(
                    isinstance(item.output, StoryScenarioReview) for item in error.usage
                )
            )
            proposed = (
                _proposed_story(error, base, target, validate) if scoped else None
            )
            if proposed is not None:
                # The reviewer already reported usage for this proposal. A new
                # independent call must still verify the actual merged draft.
                draft = replace(draft, output=proposed)
            else:
                draft = await _write_story_repair(
                    provider,
                    request,
                    base,
                    validate,
                    storage,
                    checkpoint_scope,
                    target=target,
                    scenario_only=bool(gaps),
                    feedback="\n".join(findings.values()),
                )
                results.append(draft)

            if scoped:
                previous = {row.scenario_id: row for row in base.acceptance_scenarios}
                changed.update(
                    row.scenario_id
                    for row in draft.output.acceptance_scenarios
                    if row != previous.get(row.scenario_id)
                )
                changed_rules.update(
                    i
                    for i, rule in enumerate(draft.output.implementation_details)
                    if i >= len(base.implementation_details)
                    or rule != base.implementation_details[i]
                )
            elif changed_rules:
                # A full rewrite invalidates positional rule references.
                changed_rules = set(range(len(draft.output.implementation_details)))
            # A reviewer using a test ID as owner may supply a local edit,
            # but the merged story still needs the complete rule audit.
            checks = (
                [f.issue for f in error.review.findings]
                if proposed is not None
                and not any(f.item_key in test_subjects for f in error.review.findings)
                else []
            )
            current_ids = _scenario_identities(draft.output)
            if not changed.issubset(key for key, _, _ in current_ids):
                raise
            added_proof = _scenario_identities(base) < current_ids
            candidate = draft.output.model_dump_json()
            if candidate in seen:
                raise
            seen.add(candidate)
        else:
            # review_artifact binds every required ID to its actual field
            # and rejects any negative coverage row before caching a pass.
            results.append(audit)
            return _combine(results, draft.output, started)
    raise AssertionError("Missing review result")


def _validate_plan(
    output: BaseModel,
    *,
    decisions: dict[str, tuple[str, str]],
    closed_context: bool,
    answer_keys: dict[str, str] | None = None,
    headings: frozenset[str] = frozenset(),
    section_keys: dict[str, str] | None = None,
    statements: dict[int, tuple[str, int]] | None = None,
    worksheet_ids: frozenset[str] = frozenset(),
) -> None:
    """Check that the story plan accounts for the approved context."""
    plan = StoryPlan.model_validate(output)
    for row in plan.stories:
        # Models can copy a complete Markdown heading instead of the label.
        # Resolve only exact source text. Unknown names still retain all evidence.
        for names in (row.context_sections, row.exclusive_context_sections):
            for i, name in enumerate(names):
                if (
                    section_keys
                    and name not in headings
                    and section_keys.get(name) in headings
                ):
                    names[i] = section_keys[name]
                elif (
                    name not in headings
                    and name.startswith("## ")
                    and name[3:] in headings
                ):
                    names[i] = name[3:]
        if row.context_statement_ids:
            row.context_statement_ids = sorted(set(row.context_statement_ids))
            if statements is not None and any(
                key not in statements or statements[key][0] not in row.context_sections
                for key in row.context_statement_ids
            ):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    "Use only printed statement numbers within each story's "
                    "context_sections. Omit uncertain assignments."
                )
                raise error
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
        # The planner sometimes repeats its temporary answer keys in an open
        # decision. Expand only whole keys, preserving IDs such as TASK-ANS1.
        def expand_decision(text: str) -> str:
            """Replace temporary answer keys with their canonical decision IDs."""
            return re.sub(
                r"(?<![\w-])ANS\d+(?![\w-])",
                lambda match: answer_keys.get(match[0], match[0]),
                text,
            )

        plan.open_questions = [expand_decision(q) for q in plan.open_questions]
        # Expand labels before checking for alias plus original duplicates.
        for row in plan.stories:
            row.answer_ids = [answer_keys.get(key, key) for key in row.answer_ids]
            row.unresolved_decisions = [
                expand_decision(q) for q in row.unresolved_decisions
            ]
    if any(
        story.requirement_id != f"REQ-{number:03d}"
        for number, story in enumerate(plan.stories, 1)
    ):
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = "Keep sequential requirement IDs starting at REQ-001."
        raise error
    ids = {story.requirement_id for story in plan.stories}
    for story in plan.stories:
        for decision in story.shared_decisions:
            if (
                not set(decision.readers) <= ids - {story.requirement_id}
                or not set(decision.rule_ids) <= (statements or {}).keys()
                or not set(decision.example_ids) <= worksheet_ids
            ):
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = (
                    "Shared decisions require other existing story IDs, printed "
                    "rule numbers and exact approved worksheet IDs. If unsure, "
                    "keep the shared evidence global and omit the link."
                )
                raise error
        peers = story.related_story_ids or []
        if len(peers) != len(set(peers)) or not set(peers) <= (
            ids - {story.requirement_id}
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = "List only distinct existing peer IDs in related_story_ids."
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


def _validate_expanded_story(
    output: BaseModel,
    *,
    story: PlannedStory,
    request: AIRequest,
    closed_context: bool,
    local_review: bool,
    context_id: str | None,
) -> None:
    """Keep the assigned requirement identity during story expansion."""
    item = RequirementOutput.model_validate(output)
    if item.requirement_id != story.requirement_id:
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = f"Keep the assigned requirement ID {story.requirement_id}."
        raise error
    if closed_context:
        require_no_new_owner_decisions(stories=(item,))
    if local_review:
        if context_id and item.source_references == ["CTX"]:
            item.source_references = [context_id]
        check_story(item, request)


def _pair_writers(
    requests: list[tuple[PlannedStory, AIRequest]],
    source: AISource,
    worksheet: dict[str, set[str]],
    *,
    rule_labels: dict[tuple[str, str], int] | None = None,
) -> list[tuple[PlannedStory, AIRequest, PlannedStory, AIRequest, AIRequest]]:
    """Pair light assignments only when one ordered source copy serves both."""
    if not isinstance(source.content, str):
        return []
    original = [line for line in source.content.splitlines() if line.strip()]
    if len(set(original)) != len(original):
        return []
    available = []
    for story, writing in requests:
        if (
            len(writing.sources) != 1
            or story.unresolved_decisions
            or story.related_story_ids is None
            or story.shared_decisions
            or len(set(_CLAIM_ID.findall(story.outcome)) & worksheet.keys()) > 3
        ):
            continue
        text = writing.sources[0].content
        if not isinstance(text, str) or len(text.encode()) > 24_000:
            continue
        selected = [line for line in text.splitlines() if line.strip()]
        lines = set(selected)
        if [line for line in original if line in lines] == selected:
            available.append((story, writing, lines))
    pairs = []
    while len(available) >= 2:
        first, left, a = available.pop(0)
        # A shared request must actually remove duplicated source text.
        index = max(range(len(available)), key=lambda i: len(a & available[i][2]))
        second, right, b = available[index]
        if left.system_instruction != right.system_instruction:
            continue
        text = "\n".join(line for line in original if line in a or line in b)
        text = text.replace("\n## ", "\n\n## ")
        text = re.sub(r"(?m)^(## (?!Source register).*\n)", r"\1\n", text)
        if len(text.encode()) > 28_000 or len(text) > 0.8 * (
            len(left.sources[0].content) + len(right.sources[0].content)
        ):
            continue
        available.pop(index)
        merged = replace(source, content=text, cacheable=False)
        messages = tuple(dict.fromkeys((*left.messages[:-1], *right.messages[:-1])))
        combined = replace(
            left,
            sources=writer_sources((merged,), labels=rule_labels),
            response_schema=RequirementsBaselineOutput,
            prompt_version="story-pair-v2",
            system_instruction=left.system_instruction
            + "\n\n"
            + render_prompt("requirements/story_generation_messages", "paired_writers"),
            messages=(
                *messages,
                AIMessage(
                    "user",
                    render_prompt(
                        "requirements/story_generation_messages",
                        "expand_only_this_planned_story_into_complete",
                    ),
                ),
                left.messages[-1],
                right.messages[-1],
            ),
        )
        pairs.append((first, left, second, right, combined))
    return pairs


def _initial_writers(
    requests: list[tuple[PlannedStory, AIRequest]],
    sources: tuple[AISource, ...],
    limit: int,
    *,
    assumptions: bool,
    settled: bool,
    decisions: bool,
    combined: bool,
) -> list[tuple[PlannedStory, AIRequest]]:
    """Select speculative writers while leaving a slot for mandatory plan review."""
    eligible = [pair for pair in requests if pair[1].sources == sources]
    if assumptions:
        return eligible
    overflow = len(requests) - limit
    if limit > 2 and settled:
        # The plan review owns one slot. Start every assignment that fits,
        # including focused writers that receive only their own evidence.
        if overflow < 0:
            return requests
        if len(eligible) >= limit - 1 and not combined:
            return eligible
        scoped = sorted(
            (pair for pair in requests if pair[1].sources != sources),
            key=lambda pair: (
                sum(len(s.content) for s in pair[1].sources),
                len(pair[0].related_story_ids or ()),
                len(pair[0].context_statement_ids),
            ),
            reverse=True,
        )
        # Fixed answers and a closed package allow queued writers to start
        # as slots free up. Each still waits for plan approval before review.
        eligible.extend(scoped if combined else scoped[: limit - 1 - len(eligible)])
    elif not eligible and not decisions and 0 < overflow <= limit // 2:
        # A small final batch would otherwise wait a whole wave.
        return requests[-overflow:]
    return eligible


class _WriterSlots:
    """Keep disputed assignments out of the provider queue during plan repairs."""

    def __init__(self, slots: asyncio.Semaphore) -> None:
        """Initialize writer slot gating with an active repaired event."""
        self.slots = slots
        self.blocked: set[str] = set()
        self.repaired = asyncio.Event()

    def pause(self, plan: StoryPlan, scope: set[str]) -> None:
        """Changes to shared assumptions or questions affect every writer."""
        self.blocked = (
            {row.requirement_id for row in plan.stories}
            if scope & {"assumptions", "open_questions"}
            else scope
        )
        self.repaired.clear()

    def resume(self) -> None:
        """Release only surviving requests after obsolete tasks have drained."""
        self.blocked.clear()
        self.repaired.set()

    @asynccontextmanager
    async def acquire(self, *owners: str) -> AsyncIterator[None]:
        """Leave capacity for stable peers, including a surviving paired writer."""
        while True:
            async with self.slots:
                if not self.blocked.issuperset(owners):
                    yield
                    return
            await self.repaired.wait()


EarlyStoryReview = Callable[
    [tuple[str, ...], tuple[tuple[int, str], ...], dict[str, RequirementOutput]],
    None,
]


async def _gather_writers(
    plan: StoryPlan,
    active: list[asyncio.Task[AIResult | None]],
    request: AIRequest,
    early_review: EarlyStoryReview | None,
) -> list[AIResult | None]:
    """Expose finished writers only after the final plan has selected their tasks."""
    if early_review is None or len(active) < 8:
        return await asyncio.gather(*active)
    ids = tuple(story.requirement_id for story in plan.stories)
    owners = review_owners(request, plan)
    pending = set(active)
    completed = {}
    by_task = dict(zip(active, plan.stories, strict=True))
    while pending:
        done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            result = task.result()
            if result is None:
                return await asyncio.gather(*active)
            story = by_task[task]
            completed[story.requirement_id] = _assembled_story(
                story, result
            ).model_copy(deep=True)
        if pending:
            early_review(ids, owners, completed.copy())
    return [task.result() for task in active]


async def _collect_parallel_writers(
    initial_plan: StoryPlan,
    writers: Callable,
    verify_plan: Callable,
    slots: asyncio.Semaphore,
    approved: asyncio.Event | None,
    jobs: dict[tuple, asyncio.Task],
    shared_writers: dict[asyncio.Task, set[tuple]],
    request: AIRequest,
    early_review: EarlyStoryReview | None,
) -> tuple[StoryPlan, list[AIResult | None]]:
    """Keep the review slot available and discard superseded tasks on every exit."""
    try:
        # Reserve a slot for the review. Its result may supersede queued
        # drafts or a slow writer, even if that writer has already failed.
        async with slots:
            active = await writers(initial_plan)
            plan = await verify_plan(writers)
        # Release completed writers once their exact plan has been verified.
        if approved is not None and plan is initial_plan:
            approved.set()
        if plan is not initial_plan or len(active) != len(plan.stories):
            active = await writers(plan, verified=True)
        if approved is not None and plan is not initial_plan:
            approved.set()
        results = await _gather_writers(plan, active, request, early_review)
    finally:
        remaining = {*jobs.values(), *shared_writers}
        for job in remaining:
            if not job.done():
                job.cancel()
        await asyncio.gather(*remaining, return_exceptions=True)
    return plan, results


async def _discard_obsolete_writers(
    requests: list[tuple[PlannedStory, AIRequest]],
    jobs: dict[tuple, asyncio.Task],
    shared_writers: dict[asyncio.Task, set[tuple]],
    planning_results: list[AIResult],
) -> None:
    """Withdraw speculative requests whose inputs changed after plan review."""
    if jobs:
        wanted = {writing.work_key() for _, writing in requests}
        obsolete = {jobs.pop(key) for key in jobs.keys() - wanted}
        for task, keys in list(shared_writers.items()):
            keys.intersection_update(wanted)
            if not keys:
                obsolete.add(task)
                del shared_writers[task]
        if obsolete:
            await _drain_superseded(obsolete, planning_results)


async def _drain_superseded(
    obsolete: set[asyncio.Task], planning_results: list[AIResult]
) -> None:
    """Charge completed drafts and propagate shared provider or budget failures."""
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
        elif isinstance(outcome, BaseException) and not isinstance(
            outcome, asyncio.CancelledError
        ):
            raise outcome


def _settled_context(
    request: AIRequest, review_notes: tuple[AIMessage, ...] = ()
) -> bool:
    """Only the first baseline with the complete approved Context qualifies."""
    if (
        request.recovery
        or len(request.sources) != 1
        or request.sources[0].category != "context_package"
        or not isinstance(request.sources[0].content, str)
        # The service's first message requests the baseline. Keep local
        # checks for project notes or uncertainty beyond the formal answers.
        or any(
            not m.decision_records
            for m in request.messages[1:]
            if m not in review_notes
        )
    ):
        return False
    try:
        context = saved_package(request.sources[0].content)
    except ValueError:
        return False
    return context is not None and all(
        row.classification == "supported"
        for section in context.sections
        for row in section.statements
    )


class _BatchPaused(Exception):
    """Stop before dispatch after a sibling needs a checkpointed retry."""


class _StoryBatch(ProviderMeter):
    """Finish admitted calls but never start new ones after a review interruption."""

    def __init__(self, provider: AIProvider, durable: bool) -> None:
        """Preserve the same provider identity in draft and review keys."""
        self.target = provider
        self.provider = (
            provider.provider if isinstance(provider, ProviderMeter) else provider
        )
        self.durable = durable
        self.error: InvalidReviewResponseError | None = None

    def pause(self, error: InvalidReviewResponseError) -> None:
        """Do not defer outages, terminal rejections or uncheckpointed failures."""
        if not self.durable or not error.recoverable:
            raise error
        self.error = self.error or error

    async def generate(self, request: AIRequest) -> AIResult:
        """Stop queued writers and follow-up calls without cancelling active peers."""
        if self.error is not None:
            raise _BatchPaused
        return await self.target.generate(request)

    async def collect(self, work: Awaitable[AIResult]) -> AIResult | None:
        """Shield admitted peers only while a saved review can be resumed."""
        try:
            return await work
        except InvalidReviewResponseError as error:
            self.pause(error)
        except _BatchPaused:
            pass
        return None

    async def aclose(self) -> None:
        """The caller retains ownership of the underlying provider."""

    def checked(self, results: list[AIResult | None]) -> list[AIResult]:
        """Propagate the original interruption before any baseline is assembled."""
        if self.error is not None:
            raise self.error
        if any(r is None for r in results):
            raise RuntimeError("Missing story review result")
        return [r for r in results if r is not None]


class _LinkedStoryReviews:
    """Run a deferred review as soon as an accepted story points to it."""

    def __init__(self, limit: int, work: _StoryBatch) -> None:
        """Track references and completed checks for this baseline only."""
        self.work = work
        self.limit = limit
        self.required: set[str] = set()
        self.deferred: dict[str, Callable[[], Awaitable[AIResult]]] = {}
        self.updated: dict[str, AIResult] = {}

    async def follow(self, result: AIResult, *, settled: bool) -> None:
        """Follow links from final results, including those introduced by repairs."""
        if not settled:
            # Every story already has a mandatory local check in this mode.
            return
        batch = [result]
        while batch:
            targets = {}
            for row in batch:
                item = row.output
                for key in _OUTCOME_ID.findall(item.model_dump_json()):
                    if key == item.requirement_id:
                        continue
                    self.required.add(key)
                    # Claim the check before yielding. Two owners may finish together.
                    if key in self.deferred:
                        targets[key] = self.deferred.pop(key)
            if not targets:
                break

            # The closures share the writer semaphore. Await them here so a
            # failure or cancellation drains the whole group before returning.
            async def check(
                target: Callable[[], Awaitable[AIResult]],
            ) -> AIResult | None:
                """Apply the same recovery policy inside a linked group."""
                return await self.work.collect(target())

            results = await run_independent(
                (partial(check, target) for target in targets.values()),
                limit=self.limit,
            )
            batch = self.work.checked(results)
            self.updated.update(zip(targets, batch, strict=True))

    def merge(self, results: list[AIResult]) -> list[AIResult]:
        """Keep plan order and account for each reviewed replacement once."""
        return [self.updated.get(r.output.requirement_id, r) for r in results]


def _assembled_story(story: PlannedStory, result: AIResult) -> RequirementOutput:
    """Apply the reviewed priority consistently to partial and final candidates."""
    return result.output.model_copy(
        update={
            "priority": story.priority,
            "priority_recommendation": story.priority_recommendation,
        }
    )


def _assemble_stories(
    snapshot: StoryPlan, results: list[AIResult]
) -> RequirementsBaselineOutput:
    """Combine drafted stories in plan order with the reviewed priorities."""
    return RequirementsBaselineOutput(
        requirements=[
            _assembled_story(story, result)
            for story, result in zip(snapshot.stories, results, strict=True)
        ],
        assumptions=snapshot.assumptions,
        open_questions=snapshot.open_questions,
    )


def _inventory_request(
    request: AIRequest,
    plan_request: AIRequest,
    answer_keys: dict[str, str],
    *,
    closed_context: bool = False,
    worksheet_ids: frozenset[str] = frozenset(),
) -> tuple[AIRequest, AIRequest]:
    """Keep unpublished story ideas in the planner only, bound to the exact evidence."""
    inventory_request = plan_request
    constraints = []
    if not worksheet_ids and any(
        s.category == "context_package" for s in request.sources
    ):
        constraints.append(
            render_prompt(
                "requirements/story_generation_messages", "inventory_no_worksheet_ids"
            )
        )
    if closed_context:
        constraints.append(
            render_prompt(
                "requirements/story_generation_messages", "inventory_closed_context"
            )
        )
    if constraints:
        inventory_request = replace(
            inventory_request,
            messages=(
                *inventory_request.messages,
                AIMessage("user", "\n".join(constraints)),
            ),
        )
    if answer_keys:
        labels = render_prompt(
            "requirements/story_generation_messages",
            "inventory_answer_keys",
            keys=json.dumps(answer_keys),
        )
        if len(plan_request.sources) == 1:
            citations = answer_citations(plan_request.sources[0])
            markers = {
                alias: citations[key]
                for alias, key in answer_keys.items()
                if key in citations
            }
            if markers:
                labels += "\n" + render_prompt(
                    "requirements/story_generation_messages",
                    "inventory_decision_citations",
                    markers=json.dumps(markers, ensure_ascii=False),
                )
        inventory_request = replace(
            inventory_request,
            messages=(*inventory_request.messages, AIMessage("user", labels)),
        )
    if keys := section_keys_for(request.sources):
        labels = render_prompt(
            "requirements/story_generation_messages",
            "inventory_section_keys",
            keys=json.dumps(keys, ensure_ascii=False),
        )
        inventory_request = replace(
            inventory_request,
            messages=(*inventory_request.messages, AIMessage("user", labels)),
        )
    canonical = inventory_request
    preview = preparing_package.get()
    if (
        preview
        and preview.stories
        and not request.recovery
        and request.sources == (preview.evidence.source,)
    ):
        guidance = render_prompt(
            "requirements/story_generation_messages",
            "settled_stories",
            stories=json.dumps(preview.stories, ensure_ascii=False),
        )
        inventory_request = replace(
            inventory_request,
            messages=(*inventory_request.messages, AIMessage("user", guidance)),
        )
    return inventory_request, canonical


def _peer_context(
    snapshot: StoryPlan,
    story: PlannedStory,
    handoff: StoryEvidence,
    sources: tuple[AISource, ...],
    full_sources: tuple[AISource, ...],
    *,
    baseline_review: bool,
    has_decisions: bool,
) -> dict[str, str]:
    """Prefer handoff summaries only where the evidence slice saved room."""
    peers = _writer_peers(snapshot, story)
    peers.update(
        (row.requirement_id, row.title)
        for row in snapshot.stories
        if row.requirement_id in handoff.peers
    )
    if (
        not baseline_review
        or snapshot.open_questions
        or snapshot.assumptions
        or len(sources) != 1
        or sources == full_sources
    ):
        return peers
    # Other readers keep their titles. Decision-bearing stories receive
    # summaries only for explicitly named dependencies and shared handoffs.
    direct = (
        set(story.related_story_ids or ())
        | set(_OUTCOME_ID.findall(story.outcome))
        | handoff.peers
    )
    if story.related_story_ids is None and not has_decisions:
        direct.update(peers)
    # The slice and case assignment already contain the approved rules,
    # examples and peer identities for these handoffs.
    linked = direct.intersection(peers)
    if handoff.rules:
        linked.difference_update(handoff.peers)
    if not linked:
        return peers
    saved = len(full_sources[0].content.encode()) - len(sources[0].content.encode())
    remaining = min(saved, 4096) - len(json.dumps(peers, ensure_ascii=False).encode())
    if remaining <= 0:
        return peers
    allowance = remaining // len(linked)
    for item in snapshot.stories:
        key = item.requirement_id
        if key not in linked:
            continue
        size = len(json.dumps(item.outcome, ensure_ascii=False).encode())
        title = len(json.dumps(peers[key], ensure_ascii=False).encode())
        if size - title <= allowance:
            peers[key] = item.outcome
    return peers


def _example_assignment(
    cases: set[str], handoff: StoryEvidence, answer_rules: tuple[str, ...] = ()
) -> str:
    """Distinguish executable case assignments from adjacent examples."""
    prompts = []
    if cases:
        prompts.append(
            render_prompt(
                "requirements/story_generation_messages",
                "writer_cases",
                cases=json.dumps(sorted(cases)),
            )
        )
    if handoff.peers:
        prompts.append(
            render_prompt(
                "requirements/story_generation_messages",
                "handoff_cases",
                cases=json.dumps(sorted(handoff.cases - cases)),
                peers=json.dumps(sorted(handoff.peers)),
            )
        )
    if answer_rules:
        # Long decisions already have their full text in the protected sections.
        # Never excerpt a rule mid-condition to fit the reminder.
        rules = json.dumps(answer_rules, ensure_ascii=False)
        if len(rules.encode()) <= 4096:
            prompts.append(
                render_prompt(
                    "requirements/story_generation_messages",
                    "writer_answers",
                    rules=rules,
                )
            )
    return "\n".join(prompts)


async def _plan_checkpoint(
    provider: AIProvider,
    plan_request: AIRequest,
    plan: StoryPlan,
    validate_plan: Callable[[StoryPlan], object],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> tuple[str | None, StoryPlan, bool, str]:
    """Restore a verified plan revision bound to the exact initial plan and request."""
    checkpoint = None
    resumed_plan = False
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
                resumed_plan = True
                feedback = revision.feedback
            except KeyError, ValueError, AttributeError, ProviderUnavailableError:
                pass
    return checkpoint, plan, resumed_plan, feedback


async def _draft_pair(
    first: PlannedStory,
    second: PlannedStory,
    paired: AIRequest,
    *,
    batch: _StoryBatch,
    writer_slot: Callable[..., AbstractAsyncContextManager[None]],
    validate: Callable[..., None],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    usage: list[AIResult],
) -> dict[str, AIResult]:
    """Keep a valid sibling when one story needs a separate correction."""
    expected = {first.requirement_id: first, second.requirement_id: second}

    async with writer_slot(first.requirement_id, second.requirement_id):
        try:
            result = await generate_chunk(
                batch,
                paired,
                attempts=1,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            )
        except ProviderUnavailableError as error:
            if (
                error.retry_stopped
                or error.retry_after_seconds
                or error.error_code not in _RETRYABLE_CHUNK_ERRORS
            ):
                raise
            return {}
    # Count the shared call even if its first consumer is superseded or neither
    # returned story is valid. Each surviving consumer carries only its output.
    usage.append(result)
    output = result.output
    ids = [item.requirement_id for item in output.requirements]
    if (
        output.assumptions
        or output.open_questions
        or len(set(ids)) != len(ids)
        or not set(ids) <= expected.keys()
    ):
        return {}
    valid = {}
    for item in output.requirements:
        try:
            validate(item, story=expected[item.requirement_id])
        except ProviderUnavailableError:
            continue
        valid[item.requirement_id] = replace(result, output=item).shared_copy()
    return valid


def _prepare_story_plan_request(
    request: AIRequest,
    draft_sources_for_plan: tuple[AISource, ...],
    dual_review: bool,
    baseline_review: bool,
    decisions: dict[str, tuple[str, str]],
    review_notes: tuple[AIMessage, ...],
) -> tuple[
    AIRequest,
    AIRequest,
    dict[int, tuple[str, int]] | None,
    dict[str, str] | None,
    bool,
    bool,
    set[str],
    tuple[AISource, ...],
    str,
    bool,
]:
    """Build planning sources, prompt, thinking budget, and review-mode flags."""
    rule_index, headings = _plan_headings(request)
    if rule_index is None:
        rule_index = statement_headings(draft_sources_for_plan)
    combined = (
        dual_review
        and baseline_review
        and bool(decisions)
        and _settled_context(request, review_notes)
    )
    inventory = small_story_inventory(request)
    claim_ids = explicit_context_ids(request.sources)
    plan_prompt = _planning_instruction(claim_ids)
    full_plan_sources = numbered_plan_sources(request.sources, headings=rule_index)
    evidence_contract = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    bounded = bounded_context_draft(
        request,
        min(20_000, gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES)
        if decisions
        else gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES,
        allow_open=bool(decisions),
    )
    if not (inventory or bounded or combined):
        request = replace(
            request, thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
        )
    plan_request = replace(
        request,
        sources=compact_sources(full_plan_sources),
        system_instruction=render_prompt(
            "requirements/story_generation_messages",
            "for_this_planning_step",
            request_system_instruction=evidence_contract,
            plan_prompt=plan_prompt,
        ),
        response_schema=StoryPlan,
        prompt_version="story-plan-v24",
    )
    return (
        request,
        plan_request,
        rule_index,
        headings,
        combined,
        inventory,
        claim_ids,
        full_plan_sources,
        evidence_contract,
        bounded,
    )


def _writer_source_index(
    request: AIRequest,
    draft_sources_for_plan: tuple[AISource, ...],
    rule_index: dict[int, tuple[str, int]] | None,
    decisions: dict[str, tuple[str, str]],
) -> tuple[
    dict[str, dict[str, list[str]]],
    dict[str, str],
    dict[int, str],
    set[str],
    tuple[AISource, ...],
]:
    """Build reusable answer and policy citation tables for parallel story writers."""
    answer_sections = (
        _answer_sections(draft_sources_for_plan[0])
        if decisions and len(draft_sources_for_plan) == 1
        else {}
    )
    citations = answer_citations(draft_sources_for_plan[0]) if answer_sections else {}
    rule_labels = writer_rule_labels(draft_sources_for_plan, rule_index)
    numbered_policies = set(rule_labels.values())
    full_writer_sources = (
        writer_sources(draft_sources_for_plan, labels=rule_labels, compact_status=False)
        if rule_labels or citations
        else request.sources
    )
    return (
        answer_sections,
        citations,
        rule_labels,
        numbered_policies,
        full_writer_sources,
    )


def _can_parallelize_writers(
    allow_speculation: bool,
    request: AIRequest,
    resumed_plan: bool,
    plan: StoryPlan,
    limit: int,
    inherited: bool,
    baseline_review: bool,
    claim_ids: set[str],
    local_review: bool,
    bounded: bool,
    closed_context: bool,
) -> bool:
    """Determine whether story writers may overlap with plan verification."""
    assigned = claim_ids <= {
        key for row in plan.stories for key in _CLAIM_ID.findall(row.outcome)
    }
    return bool(
        allow_speculation
        and not request.recovery
        and not resumed_plan
        and _may_overlap_writers(plan, limit, inherited)
        and (baseline_review or assigned)
        and (
            local_review
            or (bounded and closed_context)
            or (baseline_review and _unrelated_to_open_decisions(plan))
        )
    )


def _story_plan_decisions(
    request: AIRequest,
) -> tuple[bool, dict[str, tuple[str, str]], dict[str, str]]:
    """Extract closure status, decision records, and temporary answer aliases."""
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
    return closed_context, decisions, answer_keys


async def generate_stories(
    provider: AIProvider,
    request: AIRequest,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
    allow_speculation: bool = True,
    baseline_review: bool = False,
    dual_review: bool = False,
    review_notes: tuple[AIMessage, ...] = (),
    early_review: EarlyStoryReview | None = None,
) -> AIResult:
    """Plan all capabilities and expand their stories concurrently."""
    started = perf_counter()
    request = replace(
        request, messages=tuple(m for m in request.messages if m.role == "user")
    )
    closed_context, decisions, answer_keys = _story_plan_decisions(request)

    draft_sources_for_plan = compact_sources(request.sources)
    (
        request,
        plan_request,
        rule_index,
        headings,
        combined,
        inventory,
        claim_ids,
        full_plan_sources,
        evidence_contract,
        bounded,
    ) = _prepare_story_plan_request(
        request,
        draft_sources_for_plan,
        dual_review,
        baseline_review,
        decisions,
        review_notes,
    )
    worksheet = _worksheet_links(draft_sources_for_plan)
    validate_plan = partial(
        _validate_plan,
        decisions=decisions,
        closed_context=closed_context,
        section_keys=section_keys_for(request.sources),
        statements=rule_index,
        worksheet_ids=frozenset(worksheet),
        headings=headings,
    )

    worksheet_ids = frozenset(worksheet)
    inventory_request, canonical = _inventory_request(
        request,
        plan_request,
        answer_keys,
        closed_context=closed_context,
        worksheet_ids=worksheet_ids,
    )
    closed_context_retries = 0

    def validate_initial_plan(output: BaseModel) -> None:
        """Drop invalid optional routing links and cap closed-context retries."""
        nonlocal closed_context_retries
        if isinstance(output, StoryPlan):
            _drop_invalid_shared_decisions(
                output, statements=rule_index, worksheet_ids=worksheet_ids
            )
        try:
            validate_plan(output, answer_keys=answer_keys)
        except ProviderUnavailableError as error:
            if (
                closed_context
                and isinstance(output, StoryPlan)
                and "no open owner decisions" in getattr(error, "detail", "")
            ):
                if closed_context_retries == 0:
                    closed_context_retries = 1
                    raise
                logger.warning(
                    "Clearing unauthorized open items on closed-context StoryPlan "
                    "after repair pass (open_questions=%d).",
                    len(output.open_questions),
                )
                output.open_questions = []
                for row in output.stories:
                    row.unresolved_decisions = []
                return
            raise

    preview = preparing_package.get()
    # Private suggestions guide the planner only. They are absent after a
    # restart, so use the canonical inventory contract for the validated plan.
    # Every reuse still validates assignment and runs the independent plan gate.
    initial = await generate_chunk(
        provider,
        inventory_request,
        fallback_sources=full_plan_sources,
        validate=validate_initial_plan,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
        checkpoint_request=canonical,
    )
    # A pending Context version can still be revised. Share only the plan
    # until the approved inputs match exactly.
    if preview and preview.hold_writers:
        await preview.approval.wait()
    planning_results = [initial]
    plan = StoryPlan.model_validate(initial.output)
    checkpoint, plan, resumed_plan, feedback = await _plan_checkpoint(
        provider, plan_request, plan, validate_plan, storage, checkpoint_scope
    )

    async def verify_plan(
        on_patch: Callable[[StoryPlan, bool], Awaitable[object]] | None = None,
    ) -> StoryPlan:
        """Check capability coverage and repair gaps before accepting the plan."""
        nonlocal plan, feedback
        previous_plan = plan_failure = None
        # The checkpoint records progress in an earlier invocation. Charging
        # its attempts again can replay a cached rejection forever. Recheck the
        # saved plan first. A third patch is reserved for a new routing gap
        # exposed by earlier repairs. A fourth review must accept that patch.
        edited: set[str] = set()
        if (
            gemini_config.GEMINI_CONSOLIDATE_PROVEN_REVIEWS
            and dual_review
            and baseline_review
            and closed_context
            and not resumed_plan
            and not feedback
            and _settled_context(request, review_notes)
            and _complete_plan_assignments(
                plan, request.sources[0], rule_index, claim_ids
            )
        ):
            return plan
        for attempt in range(4):
            report_progress(
                progress,
                stage="requirements",
                step="reviewing_scope",
                message="Checking capability completeness alongside story drafting"
                if parallel and jobs
                else "Checking capability completeness before drafting stories",
            )
            if (
                inventory
                and not (resumed_plan or attempt)
                and _verified_inventory(plan, request.sources[0], inventory)
            ):
                # Only the preliminary review is redundant. The full written stories
                # still require independent semantic review against the original.
                break
            review_request = replace(
                plan_request,
                sources=full_plan_sources
                if any(row.context_statement_ids for row in plan.stories)
                else request.sources,
            )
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
                    # Ownership was checked locally. The independent baseline
                    # reviews will require proof for every source and decision.
                    focused = (
                        combined
                        and not (resumed_plan or attempt or feedback)
                        and _reconciled_plan(
                            plan, request.sources[0], claim_ids, headings
                        )
                    )
                    review = await review_artifact(
                        provider,
                        review_request,
                        plan,
                        require_candidate_quotes=True,
                        enforce_source_inventory=not focused,
                        retry_invalid_response=True,
                        resume_coverage=True,
                        repair_quote_at_claimed_field=True,
                        storage=storage,
                        include_generation_contract=False,
                        review_instruction=evidence_contract
                        + "\n\n"
                        + render_prompt(
                            "requirements/story_generation_messages",
                            "review_story_boundaries"
                            if focused
                            else (
                                "review_capability_inventory_before_story_expansion_compare"
                            ),
                        ),
                    )
            except QualityReviewError as error:
                scope = _repair_scope(plan, error)
                if attempt == 3 or (
                    attempt == 2 and not _new_routing_gap(error, scope, edited)
                ):
                    raise
                edited.update(scope)
                writer_slots.pause(plan, scope)
                report_progress(
                    progress,
                    stage="requirements",
                    step="refining",
                    message="Repairing the parts of the story plan flagged in review",
                )
                planning_results.extend(error.usage)
                previous_plan, plan_failure = plan, error
                feedback = error.repair_detail
            else:
                planning_results.append(review)
                break

            context = {
                "titles": {item.requirement_id: item.title for item in plan.stories},
                "editable_stories": [
                    item.model_dump(exclude_defaults=True)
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
                thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
                if len(scope) > 3 or not all(k.startswith("REQ-") for k in scope)
                else request.thinking_level,
                prompt_version="story-plan-patch-v4",
                system_instruction=render_prompt(
                    "requirements/story_generation_messages",
                    "patch_instruction",
                    request_system_instruction=evidence_contract,
                ),
                messages=(
                    *plan_request.messages,
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "requirements/story_generation_messages",
                            "repair_the_capability_inventory_before_expansion_preserve",
                            candidate=json.dumps(
                                context, ensure_ascii=False, separators=(",", ":")
                            ),
                            error_detail=feedback,
                        ),
                    ),
                ),
            )

            def validate_patch(output: BaseModel, targets: set[str] = scope) -> None:
                """Keep the exact merged plan that passed every local check."""
                nonlocal plan, previous_plan
                candidate = StoryPlanPatch.model_validate(output)
                if closed_context:
                    candidate = _closed_context_patch(candidate)
                merged = _merge_plan(plan, candidate, targets)
                _drop_invalid_shared_decisions(
                    merged, statements=rule_index, worksheet_ids=worksheet_ids
                )
                validate_plan(merged)
                if candidate is not output:
                    # Check the repaired outcome against all evidence before
                    # expanding a plan that proposed an unsupported dependency.
                    previous_plan = None
                plan = merged

            patch = await generate_chunk(
                provider,
                patch_request,
                fallback_sources=full_plan_sources,
                validate=validate_patch,
            )
            planning_results.append(patch)
            # Use the same bounded writer queue during the independent recheck.
            # Only the accepted plan selects results for assembly below.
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

            if on_patch is not None:
                await on_patch(
                    plan,
                    attempt == 0
                    and plan.assumptions == initial_plan.assumptions
                    and not plan.open_questions
                    and not any(s.unresolved_decisions for s in plan.stories),
                )

        return plan

    # A single request budget covers planning, drafting and local reviews.
    limit = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    local_review = bool(decisions) and len(plan.stories) > 1 and limit > 1
    context_id = _writer_context_id(request, local_review)
    inherited = bool(plan.assumptions) and unchanged_assumptions(
        request.sources, plan.assumptions
    )
    if inherited and not bounded:
        bounded = bounded_context_draft(
            request, gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES, allow_open=True
        )

    def assigned(snapshot: StoryPlan) -> bool:
        """Only draft ahead of review once every explicit claim has an owner."""
        return claim_ids <= {
            key for row in snapshot.stories for key in _CLAIM_ID.findall(row.outcome)
        }

    parallel = _can_parallelize_writers(
        allow_speculation,
        request,
        resumed_plan,
        plan,
        limit,
        inherited,
        baseline_review,
        claim_ids,
        local_review,
        bounded,
        closed_context,
    )
    initial_plan = plan
    jobs: dict[tuple, asyncio.Task[AIResult | None]] = {}
    slots = asyncio.Semaphore(limit)
    writer_slots = _WriterSlots(slots)
    if not parallel:
        plan = await verify_plan()
        writer_slots.resume()
    completed: set[str] = set()
    count = len(plan.stories)
    announced = False

    writer_instruction = _writer_instruction(request, evidence_contract, context_id)
    routing_fields = {"context_statement_ids", "related_story_ids", "shared_decisions"}
    if not local_review:
        # The writer's inputs already contain the selected evidence and handoffs.
        # Only per-story review also consults the section assignments.
        routing_fields.update({"context_sections", "exclusive_context_sections"})

    # Parse this stage's immutable Context copy once across writers and plan
    # corrections. Recompute routing and ownership against each current plan.
    # Citation compaction only changes suffixes. The approved source and its
    # compact prompt copy have the same line offsets and rule identities.

    def headings_for(sources: tuple[AISource, ...]) -> dict[int, tuple[str, int]]:
        """Reuse the approved coordinates only on the equivalent prompt copy."""
        if rule_index is not None and sources == draft_sources_for_plan:
            return rule_index
        return statement_headings(sources)

    cached_headings = cache(headings_for)
    indexed_plan = None
    handoffs = {}
    (
        answer_sections,
        citations,
        rule_labels,
        numbered_policies,
        full_writer_sources,
    ) = _writer_source_index(request, draft_sources_for_plan, rule_index, decisions)

    def writer_request(story: PlannedStory, snapshot: StoryPlan) -> AIRequest:
        """Carry handoff rules across slices without forwarding unrelated answers."""
        nonlocal indexed_plan, handoffs
        if indexed_plan is not snapshot:
            handoffs = shared_evidence(
                snapshot,
                draft_sources_for_plan[0].content if rule_index else "",
                rule_index,
            )
            indexed_plan = snapshot
        handoff = handoffs[story.requirement_id]
        assigned_ids = claim_ids.intersection(_CLAIM_ID.findall(story.outcome))
        cases = assigned_ids & worksheet.keys()
        sources = _story_sources(
            draft_sources_for_plan,
            snapshot,
            story,
            worksheet=worksheet,
            handoff=handoff,
            answer_sections=answer_sections,
            headings_for=cached_headings,
        )
        peers = _peer_context(
            snapshot,
            story,
            handoff,
            sources,
            draft_sources_for_plan,
            baseline_review=baseline_review,
            has_decisions=bool(decisions),
        )
        messages = (
            scoped_messages(request, set(story.answer_ids))
            if local_review
            else request.messages
        )
        # The plan's inventory numbers refer to this exact Context. Keep the
        # original statements in place and point at them from the assignment.
        policy_ids = numbered_policies & (
            set(story.context_statement_ids) | handoff.rules | handoff.references
        )
        markers = [citations[key] for key in story.answer_ids if key in citations]
        answer_rules = tuple(
            dict.fromkeys(
                rule
                for key in story.answer_ids
                if key not in citations
                for section in answer_sections.get(key, {}).values()
                for rule in section
            )
        )
        examples = _example_assignment(cases, handoff, answer_rules)
        if policy_ids or markers:
            examples += "\n" + render_prompt(
                "requirements/story_generation_messages",
                "writer_policy_rows",
                rows=json.dumps(sorted(policy_ids)),
                answers=json.dumps(markers),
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
            system_instruction=writer_instruction,
            messages=(
                *messages,
                AIMessage(
                    role="user",
                    text=(
                        render_prompt(
                            "requirements/story_generation_messages",
                            "story_assignment",
                            story_model_dump_json=story.model_dump_json(
                                exclude_defaults=True,
                                exclude=routing_fields,
                            ),
                            assigned_ids=json.dumps(sorted(assigned_ids - cases)),
                            case_assignment=examples,
                            plan_stories=json.dumps(
                                peers, ensure_ascii=False, separators=(",", ":")
                            ),
                        )
                    ),
                ),
            ),
            response_schema=RequirementOutput,
            sources=sources,
        )

    # Writers may get ahead of the plan. Do not spend a review on a draft
    # until its inputs survive plan verification. Never hold a slot while waiting.
    approved = (
        asyncio.Event() if parallel and local_review and baseline_review else None
    )

    settled = bool(
        baseline_review
        and local_review
        and context_id
        and closed_context
        and not resumed_plan
        and _settled_context(request, review_notes if combined else ())
    )
    batch = _StoryBatch(provider, storage is not None and checkpoint_scope is not None)
    linked = _LinkedStoryReviews(limit, batch)

    draft_pair = partial(
        _draft_pair,
        batch=batch,
        writer_slot=writer_slots.acquire,
        validate=partial(
            _validate_expanded_story,
            request=request,
            closed_context=closed_context,
            local_review=local_review,
            context_id=context_id,
        ),
        storage=storage,
        checkpoint_scope=checkpoint_scope,
        usage=planning_results,
    )

    async def expand(
        story: PlannedStory,
        writing: AIRequest,
        total: int,
        shared: asyncio.Task[dict[str, AIResult]] | None = None,
    ) -> AIResult | None:
        """Let admitted peers checkpoint work before a recoverable review retry."""
        work = write_and_check(story, writing, total, shared)
        if parallel and approved is None:
            return await work
        return await batch.collect(work)

    async def write_and_check(
        story: PlannedStory,
        writing: AIRequest,
        total: int,
        shared: asyncio.Task[dict[str, AIResult]] | None = None,
    ) -> AIResult:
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

        validate = partial(
            _validate_expanded_story,
            story=story,
            request=request,
            closed_context=closed_context,
            local_review=local_review,
            context_id=context_id,
        )

        # The reviewer and patcher need the assignment and original decisions,
        # but instructions to write an entire first draft conflict with both.
        guidance = AIMessage(
            "user",
            render_prompt(
                "requirements/story_generation_messages",
                "expand_only_this_planned_story_into_complete",
            ),
        )
        # The pair belongs to both writers. The scheduler cancels it when
        # neither surviving assignment uses it, or the stage exits.
        result = (
            (await asyncio.shield(shared)).get(story.requirement_id) if shared else None
        )
        if result is None:
            async with writer_slots.acquire(story.requirement_id):
                result = await generate_chunk(
                    batch,
                    replace(
                        writing,
                        sources=writer_sources(writing.sources, labels=rule_labels),
                        messages=(
                            *writing.messages[:-1],
                            guidance,
                            writing.messages[-1],
                        ),
                    ),
                    routine=not story.unresolved_decisions
                    and (closed_context or local_review),
                    fallback_sources=full_writer_sources,
                    validate=validate,
                    storage=storage,
                    checkpoint_scope=checkpoint_scope,
                )
        completed.add(story.requirement_id)
        report_progress(
            progress,
            stage="requirements",
            step="drafting_stories",
            chunks_completed=len(completed),
            chunks_total=total,
            message=f"Drafted {len(completed)} of {total} user "
            f"{'story' if total == 1 else 'stories'}",
        )
        if local_review:
            calls = [result]

            async def review() -> AIResult:
                """Review one planned story within the shared concurrency budget."""
                async with slots:
                    return await _review_story(
                        batch,
                        replace(
                            writing,
                            sources=writer_sources(
                                writing.sources,
                                labels=rule_labels,
                                compact_status=False,
                            ),
                        ),
                        story,
                        calls,
                        validate,
                        storage,
                        checkpoint_scope,
                        plan=plan,
                        progress=progress,
                        propose_scenarios=baseline_review
                        and closed_context
                        and not story.unresolved_decisions
                        and not plan.open_questions
                        and not plan.assumptions,
                    )

            try:
                if approved is not None:
                    await approved.wait()
                if (
                    combined
                    and len(plan.stories) >= 3
                    and not plan.assumptions
                    and not plan.open_questions
                    and not story.unresolved_decisions
                    and story.related_story_ids is not None
                    and not (
                        {"unsettled_scope", "incomplete_coverage", "unbound_evidence"}
                        & local_review_reasons(story, result.output, plan, decisions)
                    )
                    and result.output.priority != "decision_required"
                    and all(
                        d.status == "specified"
                        for d in result.output.implementation_details
                    )
                    and all(
                        sc.coverage_status == "specified"
                        for sc in result.output.acceptance_scenarios
                    )
                ):
                    # Each statement and decision goes to the coverage reviewer.
                    # Dependencies, grants and counterexamples belong with the
                    # complete scenario graph, which a single writer cannot see.
                    return result
                if (
                    settled
                    and not (combined and len(plan.stories) >= 3)
                    and story.requirement_id not in linked.required
                    and writing.sources == draft_sources_for_plan
                    and not local_review_reasons(story, result.output, plan, decisions)
                ):
                    linked.deferred[story.requirement_id] = review
                else:
                    result = await review()
                    if batch.error is None:
                        await linked.follow(result, settled=settled)
            except asyncio.CancelledError, ProviderUnavailableError:
                # A superseded review still consumed the calls it completed.
                planning_results.extend(calls)
                raise
        return result

    if parallel:
        shared_writers: dict[asyncio.Task, set[tuple]] = {}

        async def writers(
            snapshot: StoryPlan, can_start: bool = True, *, verified: bool = False
        ) -> list[asyncio.Task[AIResult | None]]:
            """Reuse only identical writer inputs after the plan review."""
            by_id = {}
            requests = [
                (story, writer_request(story, snapshot)) for story in snapshot.stories
            ]
            await _discard_obsolete_writers(
                requests, jobs, shared_writers, planning_results
            )
            # Resume only the queued requests whose exact inputs survived.
            writer_slots.resume()
            if not can_start or (not verified and not assigned(snapshot)):
                return []
            unresolved = any(row.unresolved_decisions for row in snapshot.stories)
            if not verified and unresolved:
                ready = _unrelated_to_open_decisions(snapshot)
                requests = [
                    pair for pair in requests if pair[0].requirement_id in ready
                ]
            elif not verified and snapshot is initial_plan and baseline_review:
                requests = _initial_writers(
                    requests,
                    draft_sources_for_plan,
                    limit,
                    assumptions=bool(snapshot.assumptions),
                    settled=settled or (not decisions and not request.messages[1:]),
                    decisions=bool(decisions),
                    combined=combined,
                )
            pairs = {}
            if (
                combined
                and settled
                and len(requests) >= 4
                and len(requests) > limit
                and not snapshot.assumptions
            ):
                ready = [(s, w) for s, w in requests if w.work_key() not in jobs]
                for first, left, second, right, paired in _pair_writers(
                    ready, draft_sources_for_plan[0], worksheet, rule_labels=rule_labels
                ):
                    task = asyncio.create_task(draft_pair(first, second, paired))
                    pairs[left.work_key()] = pairs[right.work_key()] = task
                    shared_writers[task] = {left.work_key(), right.work_key()}
            for story, writing in requests:
                key = writing.work_key()
                if key not in jobs:
                    completed.discard(story.requirement_id)
                    jobs[key] = asyncio.create_task(
                        expand(story, writing, len(snapshot.stories), pairs.get(key))
                    )
                by_id[story.requirement_id] = jobs[key]
            # Scheduling priority must never determine assembly order.
            return [
                by_id[s.requirement_id]
                for s in snapshot.stories
                if s.requirement_id in by_id
            ]

        plan, results = await _collect_parallel_writers(
            initial_plan,
            writers,
            verify_plan,
            slots,
            approved,
            jobs,
            shared_writers,
            request,
            early_review if combined else None,
        )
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
    results = linked.merge(batch.checked(results))
    output = _assemble_stories(plan, results)
    assembled = _combine([*planning_results, *results], output, started)
    assembled = replace(
        assembled, rule_owners=review_owners(request, plan, dual_review)
    )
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


def _planning_instruction(claim_ids: set[str]) -> str:
    """Attach the explicit inventory only when the source supplies named claims."""
    if not claim_ids:
        return _PLAN_PROMPT
    return (
        _PLAN_PROMPT
        + "\n"
        + render_prompt(
            "requirements/story_generation_messages",
            "assigned_claims",
            ids=json.dumps(sorted(claim_ids)),
        )
    )


def _writer_context_id(request: AIRequest, local_review: bool) -> str | None:
    """Alias only one approved source and only when its owner can be verified."""
    if (
        local_review
        and len(request.sources) == 1
        and request.sources[0].category == "context_package"
    ):
        return str(request.sources[0].artifact_id)
    return None


def _writer_instruction(
    request: AIRequest, evidence_contract: str, context_id: str | None
) -> str:
    """Avoid resending planning instructions while preserving caller contracts."""
    contract = request.system_instruction
    if contract == load_agent_prompt(AgentPromptName.REQUIREMENTS):
        contract = (
            evidence_contract
            + "\n\n"
            + render_prompt("requirements/story_generation_messages", "story_writer")
        )
    return render_prompt(
        "requirements/story_generation_messages",
        "this_call_expands_one_preassigned_story_apply",
        request_system_instruction=contract,
        context_reference=render_prompt(
            "requirements/story_generation_messages", "context_reference"
        )
        if context_id
        else "",
    )


def _may_overlap_writers(plan: StoryPlan, limit: int, inherited: bool) -> bool:
    """Only settled assignments can start ahead of the independent plan review."""
    return (
        len(plan.stories) > 1
        and limit > 1
        and (not plan.assumptions or inherited)
        and (
            (
                not plan.open_questions
                and not any(story.unresolved_decisions for story in plan.stories)
            )
            or bool(_unrelated_to_open_decisions(plan))
        )
    )


def _unrelated_to_open_decisions(plan: StoryPlan) -> set[str]:
    """Allow only isolated, explicitly bounded writers while peers await decisions."""
    if (
        plan.assumptions
        or not set(plan.open_questions)
        <= {question for row in plan.stories for question in row.unresolved_decisions}
        or any(
            row.related_story_ids is None or not row.context_sections
            for row in plan.stories
        )
    ):
        return set()
    ambiguous = [row for row in plan.stories if row.unresolved_decisions]
    if not ambiguous:
        return set()
    # A named dependency, shared section or shared formal answer can transfer a
    # policy decision. Close transitively before admitting unrelated work.
    blocked = {row.requirement_id for row in ambiguous}
    sections, answers = set(), set()
    while True:
        previous = blocked.copy()
        for row in plan.stories:
            if row.requirement_id in blocked:
                sections.update(row.context_sections)
                answers.update(row.answer_ids)
                blocked.update(row.related_story_ids)
        for row in plan.stories:
            if (
                blocked.intersection(row.related_story_ids)
                or sections.intersection(row.context_sections)
                or answers.intersection(row.answer_ids)
                or row.shared_decisions
            ):
                blocked.add(row.requirement_id)
        if previous == blocked:
            break
    return {row.requirement_id for row in plan.stories} - blocked


def _plan_headings(
    request: AIRequest,
) -> tuple[dict[int, tuple[str, int]] | None, frozenset[str]]:
    """Establish the available headings and verified rule aliases for this plan."""
    index = (
        statement_headings(request.sources, request.context_rules)
        if request.context_rules
        else None
    )
    headings = frozenset(
        line[3:]
        for source in request.sources
        if source.category == "context_package" and isinstance(source.content, str)
        for line in source.content.splitlines()
        if line.startswith("## ")
    )
    return index, headings


def review_owners(
    request: AIRequest, plan: StoryPlan, enabled: bool = True
) -> tuple[tuple[int, str], ...]:
    """Use exact row aliases and explicit case ownership, including older plans."""
    if not enabled or not request.sources:
        return ()
    headings = statement_headings(request.sources, request.context_rules)
    content = request.sources[0].content
    if (
        plan.open_questions
        or plan.assumptions
        or not headings
        or not isinstance(content, str)
    ):
        return ()
    lines = content.splitlines()
    cases = {}
    for _, number in headings.values():
        text = lines[number - 1].removeprefix("- **Supported:** ")
        if match := WORKSHEET_CASE.match(text):
            cases[match[1]] = number
    owners = set()
    handoffs = shared_evidence(plan, content, headings)
    assigned = {
        alias for story in plan.stories for alias in story.context_statement_ids
    }
    # A blanket heading assignment must not send every worksheet case to
    # every reader. Keep declared owners, explicit handoffs and every actual
    # candidate mention (added during review). Unknown ownership stays broad.
    declared_cases = {
        cases[key]
        for row in plan.stories
        for key in _CLAIM_ID.findall(row.outcome)
        if key in cases
    }
    # Older plans supply section readers without individual rule aliases.
    # Shared and unassigned rules still go through the global review.
    for story in plan.stories:
        handoff = handoffs[story.requirement_id]
        owners.update(
            (headings[uid][1], story.requirement_id)
            for uid in handoff.rules | handoff.references
            if uid in headings
        )
        owners.update(
            (cases[key], story.requirement_id) for key in handoff.cases if key in cases
        )
        for alias, (heading, number) in headings.items():
            if (
                alias not in assigned
                and heading in story.context_sections
                and number not in declared_cases
            ):
                owners.add((number, story.requirement_id))
        for alias in story.context_statement_ids:
            if alias in headings:
                owners.add((headings[alias][1], story.requirement_id))
        for case in _CLAIM_ID.findall(story.outcome):
            if case in cases:
                owners.add((cases[case], story.requirement_id))
    return tuple(sorted(owners))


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


async def _check_case_owner(
    provider: AIProvider,
    request: AIRequest,
    baseline: TestCaseBaselineOutput,
    owner: str,
    checklist: set[str],
    positions: set[int],
    storage: ArtifactStorage | None,
    read_design: Callable,
    *,
    scoped_patch: bool = False,
) -> AIResult | QualityReviewError:
    """Review one owner's exact numbered rows against its approved evidence."""
    scoped = replace(
        request,
        prompt_version=request.prompt_version + "-story",
        sources=_case_sources(
            request.sources
            if scoped_patch
            else draft_sources(
                request.sources, {"context_package"}, originals=request.sources
            ),
            {owner},
            assigned=checklist,
            read_design=read_design,
        ),
    )
    scoped = scoped_evidence_request(request, scoped, checklist, reason="linked_review")
    try:
        return await review_artifact(
            provider,
            scoped,
            baseline,
            review_rows={"cases": positions},
            required_coverage_ids=checklist,
            focus=case_review_focus(baseline, checklist),
            review_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            )
            + "\n\n"
            + render_prompt("test_cases/story_case_messages", "story_case_review"),
            require_candidate_quotes=True,
            include_generation_contract=False,
            enforce_source_inventory=False,
            storage=storage,
            resume_coverage=True,
            thinking_level=patch_review_level(baseline, checklist)
            if scoped_patch
            else gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        )
    except QualityReviewError as exc:
        return exc


def _case_review_key(
    request: AIRequest,
    baseline: TestCaseBaselineOutput,
    checklist: set[str],
    positions: set[int],
) -> tuple:
    """Bind the reviewed owner rows and absolute citations to the exact evidence."""
    return (
        request.work_key(),
        frozenset(checklist),
        tuple((i, baseline.cases[i].model_dump_json()) for i in sorted(positions)),
    )


class EarlyCaseReviews:
    """Own early reviews until the final baseline consumes them or exits."""

    def __init__(self) -> None:
        """Start with an empty private inventory of in-flight case reviews."""
        self.domains: EarlyDomainReviews | None = None
        self.jobs: dict[str, tuple[tuple, asyncio.Task]] = {}

    def offer_domains(
        self,
        ids: tuple[str, ...],
        owners: tuple[tuple[int, str], ...],
        ready: dict[str, RequirementOutput],
    ) -> None:
        """Offer completed stories only when the first review supports partitioning."""
        if self.domains:
            self.domains.offer(ids, owners, ready)

    def start(self, owner: str, key: tuple, review: Coroutine) -> None:
        """Start the review under its exact numbered owner rows."""
        self.jobs[owner] = (key, asyncio.create_task(review))

    async def match(self, owner: str, key: tuple) -> asyncio.Task | None:
        """Drain stale work before sending a replacement for the same owner."""
        job = self.jobs.get(owner)
        if job is None:
            return None
        previous, task = job
        if previous == key:
            return task
        del self.jobs[owner]
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return None

    async def aclose(self) -> None:
        """Cancel and join unused speculative reviews."""
        if self.domains:
            await self.domains.aclose()
            self.domains = None
        tasks = [task for _, task in self.jobs.values()]
        self.jobs.clear()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


async def review_case_groups(
    provider: AIProvider,
    request: AIRequest,
    baseline: TestCaseBaselineOutput,
    scenarios: set[str],
    storage: ArtifactStorage | None,
    *,
    scoped_patch: bool = False,
    early: EarlyCaseReviews | None = None,
    owner_feedback: dict[str, list[str]] | None = None,
) -> AIResult:
    """Review independent owners, preserving original row numbers and proof."""
    started = perf_counter()
    if early is not None and (
        scoped_patch
        or owner_feedback
        or baseline.retirements
        or not independent_case_owners(baseline, scenarios)
    ):
        # A new cross-owner link, feedback or retirement changes review context.
        await early.aclose()
        early = None
    assigned: dict[str, set[str]] = {}
    for key in scenarios:
        assigned.setdefault(key.partition("-SC-")[0], set()).add(key)
    instruction = load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
    positions: dict[str, set[int]] = {owner: set() for owner in assigned}
    read_design = case_design_index()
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
            local = request
            if owner_feedback:
                local = replace(
                    request,
                    messages=(
                        *request.messages,
                        *(AIMessage("user", text) for text in owner_feedback[owner]),
                    ),
                )
            if early is not None and positions[owner]:
                key = _case_review_key(
                    local, baseline, assigned[owner], positions[owner]
                )
                ready = await early.match(owner, key)
                if ready is not None:
                    return await ready
            return await _check_case_owner(
                provider,
                local,
                baseline,
                owner,
                assigned[owner],
                positions[owner],
                storage,
                read_design,
                scoped_patch=scoped_patch,
            )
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


def _case_assignments(
    batches: list[tuple[str, ...]],
    scenarios: dict[str, set[str]],
    sources: tuple[AISource, ...],
    width: int,
) -> list[tuple[tuple[str, ...], set[str]]]:
    """Split a long story only when the available slots can cover the result."""
    jobs = [
        (batch, set().union(*(scenarios[key] for key in batch))) for batch in batches
    ]
    if len(jobs) > width or len(jobs) < 2:
        return jobs
    largest, ids = max(jobs, key=lambda job: len(job[1]))
    if len(largest) != 1 or len(ids) <= 16:
        return jobs
    baseline = [s.content for s in sources if s.category == "requirement_baseline"]
    if len(baseline) != 1 or not isinstance(baseline[0], str):
        return jobs
    # Keep the owner and its shared rules visible to both writers. Only the
    # assigned scenarios change. The joint review sees the complete set.
    rows = [row for row in scenario_conditions(baseline[0]) if row[0] in ids]
    if len(rows) != len(ids) or {row[0] for row in rows} != ids:
        return jobs
    sizes = [sum(len(value.encode()) for value in row) for row in rows]
    total = sum(sizes)
    midpoint = min(range(1, len(rows)), key=lambda i: abs(total - 2 * sum(sizes[:i])))
    left = {row[0] for row in rows[:midpoint]}
    rest = [job for job in jobs if job[0] != largest]
    if len(jobs) == width:
        # Repack whole stories into the remaining slots, largest first.
        small = sorted(
            (owner for owners, _ in rest for owner in owners),
            key=lambda key: (-len(scenarios[key]), key),
        )
        rest = [((), set()) for _ in range(width - 2)]
        for owner in small:
            i = min(range(len(rest)), key=lambda i: len(rest[i][1]))
            owners, assigned = rest[i]
            if len(owners) >= 3 or len(assigned) + len(scenarios[owner]) > 16:
                return jobs
            rest[i] = (owners + (owner,), assigned | scenarios[owner])
        if any(not owners for owners, _ in rest):
            return jobs
    proposed = [(largest, left), (largest, ids - left), *rest]
    if max(len(batch) for _, batch in proposed) >= len(ids):
        return jobs
    return sorted(proposed, key=lambda job: -len(job[1]))


def case_evidence(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Share the design projection while retaining legacy case-specific views."""
    from core.v1.services.data_design.flow_scope import pack_scenario_routes

    return tuple(
        pack_scenario_routes(source)
        for source in design_prompt_sources(sources, preserve_case_views=True)
    )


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
            return _case_sources(sources, owners, assigned=checklist)
    full = case_evidence(sources)
    # Cross-story review needs the full set of scenarios. Reuse the same
    # lossless field layout as the writers without applying owner filtering.
    return tuple(compact_scenario_rows(s, keep_headings=True) for s in full)


def _case_sources(
    sources: tuple[AISource, ...],
    owners: set[str],
    *,
    assigned: set[str] | None = None,
    read_design: Callable | None = None,
) -> tuple[AISource, ...]:
    """Keep shared evidence first for caching. Never remove a graph step or rule."""
    required_scenarios = (
        assigned if assigned is not None else owner_scenarios(sources, owners)
    )
    scoped = case_design_sources(
        sources,
        owners,
        observe=True,
        read=read_design or case_design_index(),
        required_scenarios=required_scenarios,
    )
    # Keep the complete design on a failed dependency check. Standalone
    # legacy inputs can still use the existing lossless table formatting.
    packed = tuple(
        s
        if s.scope_fallback and required_scenarios and s.category != "data_flow_design"
        else compact
        for s, compact in zip(
            scoped,
            case_evidence(tuple(_assigned_workflows(s, owners) for s in scoped)),
            strict=True,
        )
    )
    stable = []
    variable = []
    for parent, original, source in zip(
        sources, scoped, scope_scenarios(packed, owners, assigned=assigned), strict=True
    ):
        # Scope the original headings first. Keep full scenario values and
        # share only the repeated field labels on the outgoing prompt copy.
        source = compact_scenario_rows(source, keep_headings=True)
        if (
            original.category == "data_mapping_feasibility"
            and original.evidence_index
            and isinstance(parent.content, str)
            and original.evidence_index.matches(parent.content)
            and not original.scope_fallback
            and isinstance(original.content, str)
            and isinstance(source.content, str)
        ):
            # _mapping_scope has verified the typed assignment, referenced fields,
            # shared rules and unsettled rows. Bind those exact pre-format values
            # and the final prompt bytes. Any later edit restores full-parent scope.
            dependency = json.dumps(
                [
                    "case-mapping-v1",
                    sorted(owners),
                    sorted(required_scenarios),
                    original.content,
                ]
            )
            source = replace(
                source,
                projection_proof=(
                    original.evidence_index.identity,
                    hashlib.sha256(source.content.encode()).hexdigest(),
                    hashlib.sha256(dependency.encode()).hexdigest(),
                ),
            )
        if source != original or not source.cacheable:
            variable.append(replace(source, cacheable=False))
        else:
            stable.append(source)
    return tuple(stable) + tuple(variable)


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
            source,
            content=json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            cacheable=False,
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
    first_group_scope: str | None = None,
    prepare_first_only: bool = False,
    early: EarlyCaseReviews | None = None,
    reviewer: AIRequest | None = None,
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
    read_design = case_design_index()
    scenarios_by_requirement: dict[str, set[str]] = {}
    for scenario_id in scenario_ids:
        requirement_id, _, _ = scenario_id.partition("-SC-")
        scenarios_by_requirement.setdefault(requirement_id, set()).add(scenario_id)

    completed = 0

    async def expand(
        owners: tuple[str, ...], expected: set[str], first: bool
    ) -> AIResult:
        """Draft a bounded batch and keep every case under its own story."""
        nonlocal completed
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
            assigned = replace(
                request,
                messages=(*request.messages, AIMessage("user", instruction)),
                sources=(
                    sources
                    if len(active_owners) == len(owners)
                    else _case_sources(
                        inputs,
                        set(active_owners),
                        assigned=remaining,
                        read_design=read_design,
                    )
                ),
                recovery=request.recovery or remaining != expected,
            )
            assigned = scoped_evidence_request(
                request, assigned, remaining, reason="stage_projection"
            )
            # Single-owner batches already fit _routine_draft()'s size cap and
            # retry at full thinking level on any validation failure.
            routine = len(active_owners) == 1 and len(expected) <= 12
            key = None
            if first and first_group_scope and storage and remaining == expected:
                # Include unprojected inputs and the exact scoped writer contract:
                # compact batches may omit approved decisions or unrelated rows.
                base = request_digest(request, provider, scope=first_group_scope)
                digest = request_digest(
                    _routine_draft(assigned) if routine else assigned,
                    provider,
                    base=base,
                    scenarios=sorted(scenario_ids),
                )
                key = f"baseline-chunks/{digest}.preview.json"
                saved = await read_draft(storage, key, assigned, validate)
                if saved is None and not prepare_first_only:
                    from core.v1.services.agents.runtime.review_work import (
                        join_review_draft,
                    )

                    architecture = next(
                        (
                            s
                            for s in request.sources
                            if s.category == "architecture_design"
                        ),
                        None,
                    )
                    if architecture is not None and await join_review_draft(
                        "test_cases", str(architecture.artifact_id)
                    ):
                        saved = await read_draft(storage, key, assigned, validate)
                if saved is not None:
                    if not prepare_first_only:
                        from core.v1.services.telemetry.observations import (
                            record_preparation_reuse,
                        )

                        record_preparation_reuse("test_cases")
                    return saved
            draft = await generate_chunk(
                provider,
                assigned,
                routine=routine,
                fallback_sources=request.sources,
                validate=validate,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
                attempts=1 if prepare_first_only else _CHUNK_ATTEMPTS,
            )
            if prepare_first_only and key is not None:
                await save_draft(storage, key, draft.output)
            return draft

        sources = _case_sources(
            inputs,
            set(owners),
            assigned=None if request.recovery else expected,
            read_design=read_design,
        )
        group_started = perf_counter()
        result = await draft_missing()
        if prepare_first_only:
            # The normal writer fills any missing scenarios after approval.
            return result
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
        completed += len(expected)
        report_progress(
            progress,
            stage="test_cases",
            step="drafting_cases",
            chunks_completed=completed,
            chunks_total=len(scenario_ids),
            message=(
                f"Prepared tests for {completed} of {len(scenario_ids)} "
                f"{'scenario' if len(scenario_ids) == 1 else 'scenarios'}"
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
    assignments = _case_assignments(
        batches,
        scenarios_by_requirement,
        inputs,
        0 if request.recovery else gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
    )
    if prepare_first_only:
        return await expand(*assignments[0], first=True)
    finished: dict[int, AIResult] = {}
    width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    approved = next(
        (s.content for s in inputs if s.category == "requirement_baseline"), None
    )
    ordered_owners = sorted(requirement_ids)

    def numbered(results: Iterable[AIResult]) -> list[TestCaseOutput]:
        """Number merged rows in requirement order before binding review evidence."""
        cases = sorted(
            (case for result in results for case in result.output.cases),
            key=lambda case: case.requirement_ids[0],
        )
        return [
            case.model_copy(update={"case_id": f"TC-{i:03d}"})
            for i, case in enumerate(cases, 1)
        ]

    async def write(
        index: int, owners: tuple[str, ...], expected: set[str]
    ) -> AIResult:
        """Draft one assignment and use spare capacity to review settled owners."""
        result = await expand(owners, expected, first=index == 0)
        if early is None or reviewer is None or not isinstance(approved, str):
            return result
        finished[index] = result
        pending = [i for i in range(len(assignments)) if i not in finished]
        capacity = min(width, getattr(provider, "concurrency_limit", width))
        slots = (
            capacity - len(pending) - sum(not t.done() for _, t in early.jobs.values())
        )
        if slots <= 0:
            return result
        # Until the last writer finishes, an earlier owner can still move
        # subsequent TC IDs. After that, review the remaining settled owners
        # while the merged baseline runs its instruction and policy checks.
        first_unsettled = min(
            (owner for i in pending for owner in assignments[i][0]), default=None
        )
        rows = numbered(finished[i] for i in sorted(finished))
        for owner in ordered_owners:
            if slots <= 0 or (first_unsettled and owner >= first_unsettled):
                break
            if owner in early.jobs:
                continue
            checklist = scenarios_by_requirement[owner]
            positions = {i for i, c in enumerate(rows) if c.requirement_ids[0] == owner}
            if not positions:
                continue
            group = TestCaseBaselineOutput(cases=[rows[i] for i in sorted(positions)])
            if case_instruction_issues(group):
                continue
            covered = {k for c in group.cases for k in c.scenario_ids}
            if not checklist <= covered:
                continue
            try:
                group = enforce_case_policy(group, approved, checklist)
            except ProviderUnavailableError:
                continue  # The normal local repair owns this draft.
            # Numbered rows are contiguous. Keep the leading positions for
            # absolute citations, masking them with review_rows in the prompt.
            prefix = TestCaseBaselineOutput(
                cases=[*rows[: min(positions)], *group.cases]
            )
            early.start(
                owner,
                _case_review_key(reviewer, prefix, checklist, positions),
                _check_case_owner(
                    provider,
                    reviewer,
                    prefix,
                    owner,
                    checklist,
                    positions,
                    storage,
                    read_design,
                ),
            )
            slots -= 1
        return result

    results = await run_independent(
        partial(write, index, *job) for index, job in enumerate(assignments)
    )
    output = TestCaseBaselineOutput(cases=numbered(results))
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
            thinking_level="low",
            response_schema=ReloadPatch,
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
            r"\b(?:REQ|TC)-\d+\b", case.model_dump_json(exclude={"case_id"})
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
    return _affected_case_review(after, scenarios, changed, reached)


def owner_case_review_scope(
    before: TestCaseBaselineOutput,
    after: TestCaseBaselineOutput,
    target: str,
    scenarios: set[str],
) -> tuple[set[str], str]:
    """Only reuse verified siblings for an isolated case edit with stable coverage."""
    current = {case.case_id: case for case in after.cases}
    if (
        before.retirements != after.retirements
        or list(current) != [case.case_id for case in before.cases]
        or len(current) != len(after.cases)
    ):
        return scenarios, ""
    changed = [case for case in before.cases if case != current[case.case_id]]
    if len(changed) != 1 or changed[0].case_id != target:
        return scenarios, ""
    old = changed[0]
    revised = current[target]
    if any(
        getattr(old, key) != getattr(revised, key)
        for key in (
            "requirement_ids",
            "scenario_ids",
            "expected_result",
            "audience",
            "mandatory",
            "category",
            "business_workflow",
        )
    ):
        return scenarios, ""
    reached = _linked_cases([*before.cases, *after.cases], {target})
    return _affected_case_review(after, scenarios, {target}, reached)


def _affected_case_review(
    after: TestCaseBaselineOutput,
    scenarios: set[str],
    changed: set[str],
    reached: set[str],
) -> tuple[set[str], str]:
    """Select review rows reached by this edit and their approved scenarios."""
    owners = {key.partition("-SC-")[0] for key in scenarios}
    current = {case.case_id for case in after.cases}
    if not reached <= current | owners:
        return scenarios, ""
    affected = {key for key in scenarios if key.partition("-SC-")[0] in reached}
    if not affected or affected == scenarios:
        return scenarios, ""
    return affected, _patch_guidance(after, changed, reached)


def _patch_guidance(
    after: TestCaseBaselineOutput, changed: set[str], reached: set[str]
) -> str:
    """Keep out-of-scope cases available for comparison without citing them."""
    return render_prompt(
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


def case_patch_feedback(
    before: TestCaseBaselineOutput,
    after: TestCaseBaselineOutput,
    failure: QualityReviewError,
    checklist: set[str],
) -> dict[str, list[str]]:
    """Partition only fully anchored prior findings across independent owners."""
    if (
        not failure.item_reviews
        or failure.unresolved.decision_checks
        or not independent_case_owners(after, checklist)
        or not independent_case_owners(before, checklist)
        or any(len(case.requirement_ids) != 1 for case in after.cases)
        or [c.case_id for c in before.cases] != [c.case_id for c in after.cases]
    ):
        return {}
    owners = {key.partition("-SC-")[0] for key in checklist}
    by_id = {case.case_id: case.requirement_ids[0] for case in after.cases}
    by_id.update({owner: owner for owner in owners})
    by_id.update({key: key.partition("-SC-")[0] for key in checklist})
    reviews = {
        key: ScopedRepairReview(coverage=[], findings=[], decision_checks=[])
        for key in owners
    }

    def resolve(row: BaseModel, location: str, anchor: str | None) -> str | None:
        """Require a single owner for the location, anchor and all cited cases."""
        path = re.fullmatch(r"/cases/(\d{1,6})(?:/[^ ]+)?", location)
        if path:
            index = int(path[1])
            if index >= len(after.cases):
                return None
            location = after.cases[index].case_id
        owner = by_id.get(location)
        if owner not in owners or (anchor and by_id.get(anchor) != owner):
            return None
        payload = row.model_dump_json()
        for index in re.findall(r"/cases/(\d{1,6})(?=/|\b)", payload):
            if (
                int(index) >= len(after.cases)
                or by_id[after.cases[int(index)].case_id] != owner
            ):
                return None
        refs = re.findall(r"\b(?:REQ|TC)-\d+(?:-SC-\d+)?\b", payload)
        if any(by_id.get(ref) != owner for ref in refs):
            return None
        return owner

    for finding in failure.review.findings:
        owner = resolve(finding, finding.location, finding.item_key)
        if not owner:
            return {}
        reviews[owner].findings.append(finding)
    for row in failure.unresolved.coverage:
        owner = resolve(row, row.candidate_location, row.evidence)
        if not owner:
            return {}
        reviews[owner].coverage.append(row)
    feedback = {}
    for owner, review in reviews.items():
        visible = {
            case.case_id for case in after.cases if case.requirement_ids == [owner]
        }
        changed = {
            case.case_id
            for old, case in zip(before.cases, after.cases, strict=True)
            if case != old and case.case_id in visible
        }
        if not changed:
            return {}
        feedback[owner] = [
            render_prompt(
                "requirements/generation_service_messages",
                "verify_these_prior_findings_against_the_current",
                exc_detail=review.model_dump_json(),
            ),
            _patch_guidance(after, changed, visible),
        ]
    return feedback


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
            system_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            ),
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
        thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL,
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


async def _verify_unchanged_case(
    provider: AIProvider,
    request: AIRequest,
    candidate: TestCaseBaselineOutput,
    review: ScopedRepairReview,
    storage: ArtifactStorage | None,
) -> AIResult:
    """Require independent, step-bound evidence before retaining a disputed case."""
    case = candidate.cases[0]
    steps = {"EXECUTION": {f"/cases/0/steps/{i}" for i in range(len(case.steps))}}
    if case.business_uat:
        steps["WALKTHROUGH"] = {
            f"/cases/0/business_uat/steps/{i}"
            for i in range(len(case.business_uat.steps))
        }
    return await review_artifact(
        provider,
        replace(
            request,
            prompt_version=request.prompt_version + "-disputed-case",
            sources=_case_sources(request.sources, set(case.requirement_ids)),
        ),
        candidate,
        include_generation_contract=False,
        enforce_source_inventory=False,
        require_candidate_quotes=True,
        required_coverage_ids=set(steps),
        field_index=ReviewFieldIndex({}, steps),
        review_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt(
            "test_cases/story_case_messages",
            "verify_unchanged_case",
            findings=review.model_dump_json(),
        ),
        storage=storage,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )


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
    started = perf_counter()
    full_request = request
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
    policy_repair = isinstance(review, CasePolicyReview)
    disputed = (
        not policy_repair
        and isinstance(review, ScopedRepairReview)
        and len(original) == 1
        and original.keys() == findings.keys()
        and bool(review.findings)
        and not review.decision_checks
        and not review.coverage
        and all(
            item.item_key in original
            and item.location == item.item_key
            and item.severity == "material"
            for item in review.findings
        )
    )

    def validate(output: BaseModel) -> None:
        """Keep changed cases and scenario links within the assigned ownership."""
        patch = TestCaseBaselineOutput.model_validate(output)
        if instructions_only:
            # Accept a valid business_uat fix first, then insert any missing browser
            # reload via _repair_reloads instead of resetting business_uat to null.
            require_instruction_patch(original, patch, require_reload=False)
        ids = {case.case_id for case in patch.cases}
        # Some replies echo the current case alongside an addition. Keep the
        # original row and validate only actual edits, without hiding duplicate
        # IDs, out-of-scope cases or retirements. An unchanged disputed row
        # must pass a separate evidence check, including on checkpoint hits.
        edits = [case for case in patch.cases if case != original.get(case.case_id)]
        if (
            (not edits and not (disputed and patch.cases == affected))
            or (policy_repair and ids != original.keys())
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

    # A disputed case can reappear after a worker restart or after a reviewer
    # rephrases its instruction. Record only the writer's unchanged decision.
    # It cannot serve as proof that the disputed action exists.
    disputed_key = None
    if disputed and storage is not None and checkpoint_scope:
        digest = request_digest(
            full_request,
            provider,
            scope=checkpoint_scope,
            case=affected[0].model_dump(mode="json"),
            anchors=review.defect_anchors(),
        )
        disputed_key = f"baseline-chunks/{digest}.disputed.json"
        previous = await read_draft(
            storage,
            disputed_key,
            replace(request, response_schema=TestCaseBaselineOutput),
        )
        if (
            previous is not None
            and previous.output.cases == affected
            and not previous.output.retirements
        ):
            return await _verify_disputed_patch(
                provider, full_request, previous, review, storage, started
            )
    result = await generate_chunk(
        provider,
        replace(
            request,
            recovery=True,
            sources=sources,
            messages=(
                *(message for message in request.messages if message.role == "user"),
                AIMessage(
                    "user",
                    render_prompt(
                        "requirements/story_generation_messages",
                        "case_repair_scope",
                        next_number=max(
                            int(case.case_id[3:]) for case in baseline.cases
                        )
                        + 1,
                    )
                    + "\n\n"
                    + render_prompt(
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
    if instructions_only:
        remaining = case_instruction_issues(result.output)
        if remaining:
            reload_cases = [
                case for case in result.output.cases if case.case_id in remaining
            ]
            reloaded = await _repair_reloads(
                provider,
                request,
                reload_cases,
                storage=storage,
                checkpoint_scope=checkpoint_scope,
            )
            by_id = {case.case_id: case for case in reloaded.output.cases}
            merged = result.output.model_copy(
                update={
                    "cases": [
                        by_id.get(case.case_id, case) for case in result.output.cases
                    ]
                }
            )
            require_instruction_patch(original, merged)
            return _combine([result, reloaded], merged, started)
        return result
    if disputed and result.output.cases == affected:
        if disputed_key and storage is not None:
            await save_draft(storage, disputed_key, result.output)
        return await _verify_disputed_patch(
            provider, full_request, result, review, storage, started
        )
    return result


async def _verify_disputed_patch(
    provider: AIProvider,
    request: AIRequest,
    result: AIResult,
    review: ScopedRepairReview,
    storage: ArtifactStorage | None,
    started: float,
) -> AIResult:
    """An independently rejected unchanged case needs new evidence to proceed."""
    try:
        checked = await _verify_unchanged_case(
            provider, request, result.output, review, storage
        )
    except QualityReviewError as error:
        error.retry_stopped = True
        raise
    return _combine([result, checked], result.output, started)


class StoryFieldEdit(StructuredOutput):
    """Replace one explicitly assigned text field."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    location: str = Field(min_length=1)
    text: str = Field(min_length=1)


class StoryDetailPatch(StructuredOutput):
    """A single correction across the affected requirements."""

    edits: list[StoryFieldEdit] = Field(min_length=1)


class ScenarioAddition(StructuredOutput):
    """One missing acceptance example. The host owns its ID and coverage status."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    finding_number: int = Field(strict=True, ge=1)
    scenario_type: RequirementScenarioType
    coverage_rationale: str = Field(min_length=1)
    title: str = Field(min_length=1)
    given: str = Field(min_length=1)
    when: str = Field(min_length=1)
    then: str = Field(min_length=1)


class StoryAppendPatch(StoryDetailPatch):
    """Keep field changes and new examples in the same atomic correction."""

    edits: list[StoryFieldEdit]
    append_scenarios: list[ScenarioAddition] = Field(min_length=1)


def _editable_rows(
    baseline: RequirementsBaselineOutput,
) -> dict[str, tuple[str, BaseModel, str]]:
    """Index only existing, specified text fields. Never resolve arbitrary pointers."""
    rows: dict[str, tuple[str, BaseModel, str]] = {}
    for index, story in enumerate(baseline.requirements):
        owner = story.requirement_id
        for i, detail in enumerate(story.implementation_details):
            if detail.status == "specified":
                path = f"/requirements/{index}/implementation_details/{i}/detail"
                rows[path] = (owner, detail, "detail")
        for i, scenario in enumerate(story.acceptance_scenarios):
            if (
                scenario.coverage_status == "specified"
                and scenario.scenario_id.startswith(owner + "-SC-")
            ):
                for field in ("given", "when", "then", "coverage_rationale"):
                    path = f"/requirements/{index}/acceptance_scenarios/{i}/{field}"
                    rows[path] = (owner, scenario, field)
    return rows


def _repair_pointer(path: str) -> str:
    """Normalize escaped JSON pointers, including collection-level findings."""
    return candidate_pointer(
        path.replace(r"\/", "/"), RequirementsBaselineOutput.__name__
    )


def _finding_paths(
    finding: ReviewFinding, collection: str | None = None
) -> tuple[str, ...]:
    """Bind a finding to its exact primary and related correction pointers."""
    related = re.findall(
        r"(?<![\w/])/?requirements/[\w/-]*", finding.correction.replace(r"\/", "/")
    )
    primary = _repair_pointer(finding.location)
    if collection and primary == finding.item_key:
        primary = collection
    return (primary, *map(_repair_pointer, related))


def _worksheet_cases(sources: tuple[AISource, ...]) -> dict[str, str]:
    """Use the original worksheet row and its generated cell labels as one case."""
    inventory = source_need_inventory(sources)
    cases = {}
    for source in sources:
        if source.category != "context_package" or not isinstance(source.content, str):
            continue
        for line in source.content.splitlines():
            if not case_fields(line):
                continue
            case = line.removeprefix("- **Supported:** ").partition(": ")[0]
            labels = (case, *_case_labels(line))
            if inventory.get(case) != line or any(label in cases for label in labels):
                return {}
            cases.update(dict.fromkeys(labels, case))
    return cases


def _worksheet_case(finding: ReviewFinding, cases: dict[str, str]) -> str | None:
    """Resolve the claim using its exact case, row or cell evidence key."""
    subject = COVERAGE_ID.match(finding.evidence)
    return cases.get(subject[1]) if subject else None


def _scenario_additions(
    review: ScopedRepairReview, rows: dict[str, tuple[str, BaseModel, str]]
) -> ScopedRepairReview:
    """Bind the edit to the scenario collection while preserving the cited rule."""
    findings = []
    moved = {}
    for finding in review.findings:
        target = scenario_addition_target(finding, review.coverage)
        path = finding.location.removesuffix("/detail") + "/detail"
        if target and path in rows and rows[path][0] == finding.item_key:
            moved[finding.location, finding.evidence] = target
            finding = finding.model_copy(
                update={
                    "location": target,
                    "correction": re.sub(
                        r"^extend [^ ]+ or ", "", finding.correction, flags=re.I
                    ),
                }
            )
        findings.append(finding)
    if not moved:
        return review
    coverage = []
    for check in review.coverage:
        target = moved.get((check.candidate_location, check.evidence))
        if target and check.status == "missing":
            check = check.model_copy(update={"candidate_location": target})
        coverage.append(check)
    return review.model_copy(update={"findings": findings, "coverage": coverage})


def detail_patch_targets(
    baseline: RequirementsBaselineOutput,
    findings: dict[str, BaseModel],
    *,
    sources: tuple[AISource, ...] = (),
) -> dict[str, str]:
    """Batch fully bound owners. Keep structural changes with the affected story."""
    owners = {
        r.requirement_id: f"/requirements/{i}"
        for i, r in enumerate(baseline.requirements)
    }
    if len(owners) != len(baseline.requirements):
        return {}
    rows = _editable_rows(baseline)
    row_owners = {
        path.rpartition("/")[0]: owner for path, (owner, _, _) in rows.items()
    }
    cases = _worksheet_cases(sources)
    targets = {}
    for key, review in findings.items():
        if isinstance(review, StoryOwnershipConflict):
            continue
        if (
            key not in owners
            or not isinstance(review, ScopedRepairReview)
            or not review.findings
            or any(check.status != "consistent" for check in review.decision_checks)
            or any(f.item_key not in {None, key} for f in review.findings)
        ):
            return {}
        if any(f.item_key is None for f in review.findings):
            # A location-only finding can be routed to its story, but lacks
            # the independent owner confirmation needed for a field edit.
            continue
        review = _scenario_additions(review, rows)
        # Worksheet reviewers can cite the owner when the entire example is
        # absent. Require a bound case and an explicit request for a scenario.
        collection = f"{owners[key]}/acceptance_scenarios"
        owner_gaps = [f for f in review.findings if _repair_pointer(f.location) == key]
        if any(
            not _worksheet_case(f, cases)
            or not re.search(
                r"\b(?:add|append|create)\b[^.\n]*\bscenario\b", f.correction, re.I
            )
            for f in owner_gaps
        ):
            continue
        locations = {collection, key} if owner_gaps else {collection}
        verdicts = [
            check
            for check in review.coverage
            if _repair_pointer(check.candidate_location) in locations
        ]
        gaps = [f for f in review.findings if _repair_pointer(f.location) in locations]
        append = (
            bool(gaps)
            and all(check.status == "missing" for check in verdicts)
            and {check.evidence for check in verdicts} == {f.evidence for f in gaps}
        )
        # A title change or an unlocated defect still needs broader repair.
        if any(
            not (path := _finding_paths(f, collection)[0]).startswith("/requirements/")
            or (
                path.rpartition("/")[0] == owners.get(key)
                and path.rpartition("/")[2] in RequirementOutput.model_fields
                and not (append and path == collection)
            )
            for f in review.findings
        ):
            continue
        # Reject the entire batch on malformed or cross-owner pointers.
        paths = dict.fromkeys(
            (
                path
                for finding in review.findings
                for path in _finding_paths(finding, collection)
            ),
            key,
        )
        collections = {
            f"{owners[key]}/{name}"
            for name in ("implementation_details", "acceptance_scenarios")
        }
        # A whole existing row or a description needs the story writer.
        # Broaden only that owner and still reject invalid or foreign paths.
        description = f"{owners[key]}/description"
        whole_rows = {path for path in paths if row_owners.get(path) == key}
        if any(
            path not in rows or rows[path][0] != key
            for path in paths.keys() - collections - {description} - whole_rows
        ):
            return {}
        if whole_rows or description in paths:
            continue
        if paths.keys() & collections and (
            not append or f"{owners[key]}/implementation_details" in paths
        ):
            continue
        targets.update(paths)
        if any(
            check.status != "covered"
            and not (append and _repair_pointer(check.candidate_location) == key)
            and targets.get(_repair_pointer(check.candidate_location)) != key
            for check in review.coverage
        ):
            return {}
    return targets


def _append_scenarios(
    candidate: RequirementsBaselineOutput, additions: list[ScenarioAddition]
) -> None:
    """Allocate IDs in finding order and reject duplicate executable examples."""
    stories = {row.requirement_id: row for row in candidate.requirements}
    for addition in sorted(additions, key=lambda row: row.finding_number):
        story = stories[addition.requirement_id]
        scenarios = story.acceptance_scenarios
        number = max(int(s.scenario_id.rsplit("-", 1)[1]) for s in scenarios) + 1
        scenario = RequirementScenarioOutput(
            scenario_id=f"{story.requirement_id}-SC-{number:02d}",
            coverage_status="specified",
            **addition.model_dump(exclude={"requirement_id", "finding_number"}),
        )
        if any(_example_steps(scenario) == _example_steps(row) for row in scenarios):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = (
                "Add a distinct executable example for each missing scenario."
            )
            raise error
        scenarios.append(scenario)


def _example_steps(row: RequirementScenarioOutput) -> tuple[str, ...]:
    """Compare executable steps independently of generated titles and spacing."""
    return tuple(
        " ".join(text.casefold().split()) for text in (row.given, row.when, row.then)
    )


async def _repair_detail_fields(
    provider: AIProvider,
    request: AIRequest,
    baseline: RequirementsBaselineOutput,
    findings: dict[str, BaseModel],
    targets: dict[str, str],
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
    review_sources: tuple[AISource, ...],
) -> AIResult:
    """Repair all assigned fields together against the complete original evidence."""
    rows = _editable_rows(baseline)
    stories = {story.requirement_id: story for story in baseline.requirements}
    # Several corrections can address the same scenario. Send its complete
    # setup and outcome once with the exact list of editable field paths.
    fields = {}
    for path, owner in targets.items():
        if path not in rows:
            story = stories[owner]
            fields[path] = {
                "requirement_id": owner,
                "locations": [path],
                "story": story.title,
                "existing_scenarios": [
                    [row.scenario_id, row.title] for row in story.acceptance_scenarios
                ],
            }
            continue
        parent = path.rpartition("/")[0]
        if parent not in fields:
            fields[parent] = {
                "requirement_id": owner,
                "row": rows[path][1].model_dump(),
                "locations": [],
            }
        fields[parent]["locations"].append(path)
    # A narrower Given can make an unchanged Then correct. It cannot resolve
    # a separate finding or an occurrence on another row.
    obligations: dict[tuple[int, str], set[str]] = {}
    issues = {
        f.model_dump_json(): f
        for review in findings.values()
        for f in _scenario_additions(review, rows).findings
    }
    for review in findings.values():
        for finding in review.findings:
            target = scenario_addition_target(finding, review.coverage)
            path = finding.location.removesuffix("/detail") + "/detail"
            if target in fields and path in rows and rows[path][0] == finding.item_key:
                rule = rows[path][1]
                fields[target].setdefault("rules", []).append(rule.model_dump())
    cases = _worksheet_cases(review_sources or request.sources)
    collections = {owner: path for path, owner in targets.items() if path not in rows}
    feedback = {}
    for i, finding in enumerate(issues.values(), start=1):
        paths = _finding_paths(finding, collections.get(finding.item_key))
        primary = paths[0]
        if case := _worksheet_case(finding, cases):
            group = feedback.setdefault(
                (primary, case),
                {
                    "item_key": targets[primary],
                    "location": primary,
                    "worksheet_case": case,
                    "findings": [],
                },
            )
            group["findings"].append(
                finding.model_dump(include={"evidence", "issue", "correction"})
            )
        else:
            feedback[i] = {**finding.model_dump(), "location": primary}
        for path in paths:
            if path in rows:
                obligations.setdefault((i, path.rpartition("/")[0]), set()).add(path)

    feedback_rows = list(feedback.values())
    append_targets = {
        i: row["item_key"]
        for i, row in enumerate(feedback_rows, start=1)
        if row["location"] not in rows
    }
    assigned_cases = {
        i: row["worksheet_case"]
        for i, row in enumerate(feedback_rows, start=1)
        if i in append_targets and "worksheet_case" in row
    }
    output = None

    def validate(patch: BaseModel) -> None:
        """Apply to a private snapshot only after all assigned changes are present."""
        nonlocal output
        additions = (
            patch.append_scenarios if isinstance(patch, StoryAppendPatch) else []
        )
        if (
            isinstance(patch, StoryDetailPatch)
            and len(additions) == len(append_targets)
            and {a.finding_number: a.requirement_id for a in additions}
            == append_targets
            and all(
                a.finding_number not in assigned_cases
                or re.search(
                    rf"(?<![\w-]){re.escape(assigned_cases[a.finding_number])}(?![\w-])",
                    a.model_dump_json(),
                )
                for a in additions
            )
            and len({edit.location for edit in patch.edits}) == len(patch.edits)
            and all(
                e.location in rows and targets.get(e.location) == e.requirement_id
                for e in patch.edits
            )
        ):
            changed = {
                edit.location
                for edit in patch.edits
                for _, row, field in (rows[edit.location],)
                if edit.text.split() != getattr(row, field).split()
            }
            if (obligations or append_targets) and all(
                changed & paths for paths in obligations.values()
            ):
                candidate = baseline.model_copy(deep=True)
                editable = _editable_rows(candidate)
                for edit in patch.edits:
                    _, row, field = editable[edit.location]
                    setattr(row, field, edit.text)
                _append_scenarios(candidate, additions)
                output = candidate
                return
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = (
            "Use only assigned locations, once each with the original owner. "
            "Correct every finding in every affected row."
        )
        raise error

    instruction = render_prompt(
        "requirements/story_generation_messages",
        "repair_detail_fields",
        fields=json.dumps(
            list(fields.values()), ensure_ascii=False, separators=(",", ":")
        ),
        findings=json.dumps(feedback_rows, ensure_ascii=False, separators=(",", ":")),
    )
    if append_targets:
        instruction += "\n" + render_prompt(
            "requirements/story_generation_messages",
            "append_missing_scenarios",
            assignments=json.dumps(append_targets),
            revision=hashlib.sha256(baseline.model_dump_json().encode()).hexdigest(),
        )
    # The patch instruction and schema fix every editable location. Keep the
    # evidence contract, without asking the editor to plan a new baseline.
    full_sources = request.sources
    if request.system_instruction == load_agent_prompt(AgentPromptName.REQUIREMENTS):
        request = replace(
            request,
            system_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            ),
            sources=compact_sources(full_sources),
        )
    result = await generate_chunk(
        provider,
        replace(
            request,
            recovery=True,
            messages=(*request.messages, AIMessage("user", instruction)),
            response_schema=StoryAppendPatch if append_targets else StoryDetailPatch,
        ),
        validate=validate,
        fallback_sources=full_sources,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )
    assert output is not None
    return replace(result, output=output)


class OwnerRule(StructuredOutput):
    """A missing rule on one of the disputed stories."""

    requirement_id: str
    rule: RequirementImplementationDetailOutput


class OwnerCorrection(StructuredOutput):
    """Change only the disputed evidence, without copying whole stories."""

    edits: list[StoryFieldEdit]
    additions: list[RequirementScenarioOutput]
    new_rules: list[OwnerRule] = Field(default_factory=list)

    def apply(
        self, baseline: RequirementsBaselineOutput, owners: set[str], request: AIRequest
    ) -> StoryRevision:
        """Require an editable field or a new, unique example on an allowed owner."""
        candidate = baseline.model_copy(deep=True)
        fields = _editable_rows(candidate)
        for i, story in enumerate(candidate.requirements):
            fields[f"/requirements/{i}/description"] = (
                story.requirement_id,
                story,
                "description",
            )
        changed = set()
        seen = set()
        for edit in self.edits:
            if edit.location in seen or edit.location not in fields:
                raise ProviderUnavailableError("provider_invalid_response")
            owner, row, field = fields[edit.location]
            if owner not in owners or owner != edit.requirement_id:
                raise ProviderUnavailableError("provider_invalid_response")
            if getattr(row, field).split() == edit.text.split():
                raise ProviderUnavailableError("provider_invalid_response")
            setattr(row, field, edit.text)
            changed.add(owner)
            seen.add(edit.location)
        stories = {s.requirement_id: s for s in candidate.requirements}
        for addition in self.new_rules:
            owner = addition.requirement_id
            rule = addition.rule
            if (
                owner not in owners
                or rule.status != "specified"
                or not rule.detail.strip()
            ):
                raise ProviderUnavailableError("provider_invalid_response")
            rules = stories[owner].implementation_details
            if any(r.detail.split() == rule.detail.split() for r in rules):
                raise ProviderUnavailableError("provider_invalid_response")
            rules.append(rule)
            changed.add(owner)
        for example in self.additions:
            owner = example.scenario_id.partition("-SC-")[0]
            if owner not in owners or example.coverage_status != "specified":
                raise ProviderUnavailableError("provider_invalid_response")
            scenarios = stories[owner].acceptance_scenarios
            if any(
                row.scenario_id == example.scenario_id
                or _example_steps(row) == _example_steps(example)
                for row in scenarios
            ):
                raise ProviderUnavailableError("provider_invalid_response")
            scenarios.append(example)
            changed.add(owner)
        if not changed:
            raise ProviderUnavailableError("provider_invalid_response")
        revised = [s for s in candidate.requirements if s.requirement_id in changed]
        for story in revised:
            check_story(story, request)
        return StoryRevision(requirements=revised)


async def _reconcile_story_owners(
    provider: AIProvider,
    request: AIRequest,
    baseline: RequirementsBaselineOutput,
    conflict: StoryOwnershipConflict,
    storage: ArtifactStorage | None,
    checkpoint_scope: str | None,
) -> AIResult:
    """Review competing owners together and restrict edits to their original IDs."""
    candidates = {
        row.requirement_id: row
        for row in baseline.requirements
        if row.requirement_id in conflict.owners
    }
    feedback = conflict.model_dump()
    feedback["coverage"] = [
        row for row in feedback["coverage"] if row["status"] != "covered"
    ]
    names = {
        path: f"{row.scenario_id}.{field}"
        for path, (_, row, field) in _editable_rows(baseline).items()
        if isinstance(row, RequirementScenarioOutput)
    }
    for kind, key in (
        ("findings", "location"),
        ("coverage", "candidate_location"),
        ("decision_checks", "candidate_location"),
    ):
        for row in feedback[kind]:
            row[key] = names.get(row[key], row[key])
    # The model still resolves competing owners together. For conflicts
    # confined to existing text or missing examples, lock all other fields.
    editable = _editable_rows(baseline)
    paths = {path for finding in conflict.findings for path in _finding_paths(finding)}
    collections = set()
    for i, story in enumerate(baseline.requirements):
        if story.requirement_id not in candidates:
            continue
        root = f"/requirements/{i}"
        collections.update(
            {
                f"{root}/description",
                f"{root}/implementation_details",
                f"{root}/acceptance_scenarios",
            }
        )
        collections.update(
            f"{root}/implementation_details/{j}"
            for j, row in enumerate(story.implementation_details)
            if row.status == "specified"
        )
        collections.update(
            f"{root}/acceptance_scenarios/{j}"
            for j, row in enumerate(story.acceptance_scenarios)
            if row.coverage_status == "specified"
        )
    scoped = bool(paths) and all(
        path in collections or (path in editable and editable[path][0] in candidates)
        for path in paths
    )
    instruction = render_prompt(
        "requirements/story_generation_messages",
        "reconcile_story_owners",
        stories=json.dumps(
            [row.model_dump() for row in candidates.values()],
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        findings=_compact_feedback(feedback),
        output=render_prompt(
            "requirements/story_generation_messages",
            "owner_correction" if scoped else "owner_replacement",
            positions=json.dumps(
                {
                    i: row.requirement_id
                    for i, row in enumerate(baseline.requirements)
                    if row.requirement_id in candidates
                }
            ),
        ),
    )
    if scoped:
        result = await generate_chunk(
            provider,
            replace(
                request,
                recovery=True,
                response_schema=OwnerCorrection,
                messages=(*request.messages, AIMessage("user", instruction)),
            ),
            validate=lambda patch: patch.apply(baseline, set(candidates), request),
            storage=storage,
            checkpoint_scope=checkpoint_scope,
        )
        return replace(
            result, output=result.output.apply(baseline, set(candidates), request)
        )

    def validate(output: BaseModel) -> None:
        """Reject unrelated changes and missing or duplicate story identities."""
        edit = StoryRevision.model_validate(output)
        ids = {row.requirement_id for row in edit.requirements}
        if (
            not ids
            or len(ids) != len(edit.requirements)
            or not ids <= candidates.keys()
            or edit.remove_requirement_ids
            or edit.assumptions is not None
            or edit.open_questions is not None
            or all(row == candidates[row.requirement_id] for row in edit.requirements)
        ):
            error = ProviderUnavailableError("provider_invalid_response")
            error.detail = "Return only changed stories from the supplied owners."
            raise error
        for row in edit.requirements:
            check_story(row, request)
            existing = {
                sc.scenario_id
                for sc in candidates[row.requirement_id].acceptance_scenarios
            }
            if not existing <= {sc.scenario_id for sc in row.acceptance_scenarios}:
                error = ProviderUnavailableError("provider_invalid_response")
                error.detail = "Keep each existing scenario ID on its original story."
                raise error

    return await generate_chunk(
        provider,
        replace(
            request,
            recovery=True,
            response_schema=StoryRevision,
            messages=(*request.messages, AIMessage("user", instruction)),
        ),
        validate=validate,
        storage=storage,
        checkpoint_scope=checkpoint_scope,
    )


def _scenario_repair_groups(
    baseline: RequirementsBaselineOutput,
    targets: dict[str, str],
    findings: dict[str, BaseModel],
    sources: tuple[AISource, ...],
) -> list[dict[str, str]]:
    """Separate independent example edits. Keep shared cases and rule changes atomic."""
    owners = set(targets.values())
    if (
        len(owners) < 2
        or len(owners) > 3
        or len(owners) > gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
        or any("/acceptance_scenarios/" not in path for path in targets)
    ):
        return [targets]
    rows = _editable_rows(baseline)
    cases = _worksheet_cases(sources)
    references: set[str] = set()
    for owner in sorted(owners):
        review = findings[owner]
        if not isinstance(review, ScopedRepairReview):
            return [targets]
        text = review.model_dump_json()
        if any(peer in text for peer in owners - {owner}):
            return [targets]
        links = set(_CLAIM_ID.findall(text))
        for path, key in targets.items():
            if key == owner:
                links.update(_CLAIM_ID.findall(rows[path][1].model_dump_json()))
        links.update(cases.get(link, link) for link in tuple(links))
        if references & links:
            return [targets]
        references.update(links)
    return [
        {path: key for path, key in targets.items() if key == owner}
        for owner in sorted(owners)
    ]


async def repair_baseline(
    provider: AIProvider,
    request: AIRequest,
    prior: AIResult,
    findings: dict[str, BaseModel],
    *,
    storage: ArtifactStorage | None = None,
    checkpoint_scope: str | None = None,
    supplemental_ids: frozenset[str] = frozenset(),
    detail_targets: dict[str, str] | None = None,
    review_sources: tuple[AISource, ...] = (),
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
                                    review_model_dump_json=(
                                        _compact_feedback(review.model_dump())
                                        if isinstance(review, ScopedRepairReview)
                                        else review.model_dump_json()
                                    ),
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

            # A single ambiguous location must not force unrelated owners to
            # rewrite their stories. Both paths work on the same snapshot.
            field_owners = set((detail_targets or {}).values())
            original_items = items.copy()
            jobs = [
                partial(
                    _reconcile_story_owners,
                    provider,
                    request,
                    baseline,
                    review,
                    storage,
                    checkpoint_scope,
                )
                if isinstance(review, StoryOwnershipConflict)
                else partial(repair_story, key, review)
                for key, review in findings.items()
                if key not in field_owners
            ]
            if detail_targets:
                groups = _scenario_repair_groups(
                    baseline, detail_targets, findings, review_sources or full_sources
                )
                jobs.extend(
                    partial(
                        _repair_detail_fields,
                        provider,
                        replace(request, sources=full_sources),
                        baseline,
                        {
                            key: review
                            for key, review in findings.items()
                            if key in group.values()
                        },
                        group,
                        storage,
                        checkpoint_scope,
                        review_sources,
                    )
                    for group in groups
                )
            patches = await run_independent(jobs)
            for patch in patches:
                if isinstance(patch.output, StoryRevision):
                    items.update(
                        (story.requirement_id, story)
                        for story in patch.output.requirements
                    )
                elif isinstance(patch.output, RequirementsBaselineOutput):
                    items.update(
                        (story.requirement_id, story)
                        for story in patch.output.requirements
                        if story.requirement_id in field_owners
                        and story != original_items[story.requirement_id]
                    )
                else:
                    items[patch.output.requirement_id] = patch.output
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
    # Patches change content inside existing IDs. Keep the original routing
    # hints for the next review, including after a pre-review dependency fix.
    return replace(
        result,
        latency_ms=result.latency_ms + prior.latency_ms,
        rule_owners=prior.rule_owners,
    )
