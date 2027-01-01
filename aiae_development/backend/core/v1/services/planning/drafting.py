"""Generate reviewed implementation tasks from the exact approved project evidence.

The existing bounded model review and cache handle revisions. Python validates source
links and dependency integrity while the Markdown prompt owns task decomposition.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from math import ceil
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, ValidationError

from config.v1.agent_run_config import agent_run_config
from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.concurrency import gather_ordered, run_independent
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
from core.v1.services.agents.runtime.draft_groups import read_draft, save_draft
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.data_design.evidence import design_prompt_sources
from core.v1.services.delivery_stages.architecture_profile import (
    acceptance_environment,
    architecture_profile_id,
)
from core.v1.services.delivery_stages.schemas import CaseFixture, SyntheticDataset
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.feedback import CONTROL_FEEDBACK, TASK_LINK_FEEDBACK
from core.v1.services.planning.preflight import require_named_fixtures
from core.v1.services.planning.schemas import (
    PlanModel,
    PlanningBundle,
    PlanningInput,
    PlanningObligations,
    TaskCriterion,
    TaskPlan,
    TestPrerequisite,
    TestPrerequisites,
)
from core.v1.services.planning.task_reviews import (
    finish_review,
    group_review_jobs,
    review_capacity,
)
from core.v1.services.planning.test_dependencies import (
    AUDIT_BATCH_SIZE,
    TEST_PLACEMENT_FEEDBACK,
    UNMAPPED_TEST_NOTE,
    affected_test_dependencies,
    audit_test_dependencies,
    case_sections,
    connect_test_prerequisites,
    generated_test_gaps,
    include_destination_screens,
    placement_independent_plan,
    repair_test_placement,
    require_testable_delivery_units,
    review_prerequisite,
    validate_prerequisites,
    validate_test_placement,
)
from core.v1.services.planning.validation import (
    requirement_sections,
    validate_obligations,
    validate_task_plan,
)
from core.v1.services.prototype.draft_cache import (
    _first_implementation_pass,
    reviewed_draft,
)
from core.v1.services.prototype.schemas import PrototypeBundle, PrototypeScreenSpec
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.baseline_contract import executable_cases
from core.v1.services.requirements.case_baseline import (
    deferred_tests,
    execution_controls,
)
from core.v1.services.requirements.story_revision import rendered_stories
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.errors import ProviderUnavailableError


class _RejectedTasks(PlanModel):
    """Preserve the raw speculative draft and its local validation finding."""

    input_key: str
    plan: TaskPlan
    diagnostic: str = Field(min_length=1)


async def _read_rejected_tasks(
    storage: ArtifactStorage, key: str, request: AIRequest
) -> TaskPlan | None:
    """Return only an intact draft bound to the same planning inputs."""
    saved = await read_draft(
        storage,
        key.removesuffix(".json") + ".rejected.json",
        replace(request, response_schema=_RejectedTasks),
    )
    if saved is not None and saved.output.input_key == key:
        return saved.output.plan
    return None


def _planning_sources(
    sources: tuple[AISource, ...], *, screens: list[PrototypeScreenSpec] | None = None
) -> tuple[AISource, ...]:
    """Plan against reviewed screen contracts, never the generated preview code."""
    result = []
    for source in sources:
        if source.category == "html_prototype":
            try:
                bundle = PrototypeBundle.model_validate_json(source.content)
            except ValidationError:
                pass  # Legacy previews may contain the only available UI evidence.
            else:
                if bundle.plan.screens and bundle.plan.journeys:
                    if screens is not None:
                        screens.extend(bundle.plan.screens)
                    source = replace(
                        source,
                        # Keep the full behavior contract. The immutable input
                        # manifest and generator version stay in storage.
                        content=bundle.model_dump_json(
                            include={"plan"}, exclude_defaults=True
                        ),
                    )
        result.append(source)
    from core.v1.services.data_design.flow_scope import pack_scenario_routes

    return tuple(
        pack_scenario_routes(source) for source in design_prompt_sources(tuple(result))
    )


def _ledger_review_subjects(value: PlanningObligations) -> dict[str, tuple[str, str]]:
    """Index every quoted criterion once under its requirement."""
    grouped: dict[str, list[str]] = {}
    for i, criterion in enumerate(value.criteria):
        grouped.setdefault(criterion.requirement_id, []).append(f"criteria[{i}]")
    return {
        key: (f"planning_obligations[{key}]", ", ".join(paths))
        for key, paths in grouped.items()
    }


def _outcomes(obligations: PlanningObligations) -> dict[str, tuple[str, str, str]]:
    """Share a stable reference between the planner and the independent review."""
    unique = dict.fromkeys(
        (criterion.requirement_id, criterion.source_quote, outcome)
        for criterion in obligations.criteria
        for outcome in criterion.acceptance_criteria
    )
    return {f"OBL-{i:03}": key for i, key in enumerate(unique, 1)}


def _expand_outcomes(plan: TaskPlan, outcomes: dict[str, tuple[str, str, str]]) -> None:
    """Resolve references before validation, keeping explicit extra criteria intact."""
    unique = {}
    for link in outcomes.values():
        text = link[2]
        unique[text] = link if text not in unique else None
    for task in plan.tasks:
        existing = {
            (link.requirement_id, link.source_quote, criterion)
            for link in task.source_criteria
            for criterion in link.acceptance_criteria
        }
        linked = {text for _, _, text in existing}
        links = {}
        criteria = []
        for item in task.acceptance_criteria:
            link = outcomes.get(item)
            if link is None:
                if re.fullmatch(r"OBL-\d+", item):
                    invalid(f"{task.task_id} references unknown outcome {item}.")
                # Exact copied outcomes have the same provenance as an explicit
                # ledger ID only if there is one source and no competing link.
                match = unique.get(item)
                if match and item not in linked and match[0] in task.requirement_ids:
                    link = match
            if link:
                owner, quote, item = link
                if link not in existing:
                    links.setdefault((owner, quote), []).append(item)
                    existing.add(link)
            criteria.append(item)
        if criteria != task.acceptance_criteria:
            task.acceptance_criteria = list(dict.fromkeys(criteria))
        if links:
            task.source_criteria.extend(
                TaskCriterion(
                    requirement_id=owner, source_quote=quote, acceptance_criteria=items
                )
                for (owner, quote), items in links.items()
            )


def _ledger_text(outcomes: dict[str, tuple[str, str, str]]) -> str:
    """Send each source quote once even when it supports several outcomes."""
    groups = {}
    for ref, (owner, quote, outcome) in outcomes.items():
        groups.setdefault((owner, quote), {})[ref] = outcome
    return json.dumps(
        [
            dict(requirement_id=owner, source_quote=quote, outcomes=items)
            for (owner, quote), items in groups.items()
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _plan_review_subjects(
    value: TaskPlan, obligations: PlanningObligations, cases: list[TestPrerequisite]
) -> dict[str, tuple[str, str]]:
    """Index exact validated outcomes in ledger order, including all shared owners."""
    owners: dict[tuple[str, str, str], list[str]] = {}
    for i, task in enumerate(value.tasks):
        index_by_text: dict[str, int] = {}
        for idx, text in enumerate(task.acceptance_criteria):
            index_by_text.setdefault(text, idx)
        for j, criterion in enumerate(task.source_criteria):
            indexed = bool(criterion.acceptance_criteria) and all(
                item in index_by_text for item in criterion.acceptance_criteria
            )
            field = "criterion_indexes" if indexed else "acceptance_criteria"
            for k, outcome in enumerate(criterion.acceptance_criteria):
                key = (criterion.requirement_id, criterion.source_quote, outcome)
                owners.setdefault(key, []).append(
                    f"tasks[{i}].source_criteria[{j}].{field}[{k}]"
                )
    return {
        **{
            ref: (", ".join(owners[key]), key[0])
            for ref, key in _outcomes(obligations).items()
        },
        **{
            case.test_id: (
                f"test_dependencies[{case.test_id}]",
                f"test-prerequisites.json[{i}]",
            )
            for i, case in enumerate(cases)
        },
    }


def prerequisite_targets(
    plan: TaskPlan, review: ArtifactQualityReview, test_ids: set[str]
) -> set[str]:
    """Route a disputed assignment and its derived gap to the audit together."""
    locations = {f"test_dependencies[{key}]": key for key in test_ids}
    targets = {
        locations[f.location] for f in review.findings if f.location in locations
    }
    if not targets:
        return set()
    gaps = generated_test_gaps(plan)
    for finding in review.findings:
        if finding.location in locations:
            continue
        if finding.location not in gaps:
            return set()
        cited = set(
            re.findall(r"\bTC-\d{3,}\b", finding.issue + " " + finding.correction)
        )
        if not cited or not cited <= targets:
            return set()
    return targets


def _placement_review_subset(
    subjects: dict,
    before: TaskPlan,
    after: TaskPlan,
    review: ArtifactQualityReview,
    targets: set[str],
) -> dict:
    """Reuse exact passing outcomes only after a pure placement correction."""
    if not targets or any(d.status != "consistent" for d in review.decision_checks):
        return subjects
    if placement_independent_plan(before, targets) != placement_independent_plan(
        after, targets
    ):
        return subjects
    changed = set(targets)
    for index, (old, new) in enumerate(zip(before.tasks, after.tasks, strict=True)):
        if old == new:
            continue
        changed.update(old.test_ids)
        changed.update(new.test_ids)
        changed.update(
            key
            for key, (location, _) in subjects.items()
            if f"tasks[{index}]." in location
        )
    covered = set()
    for row in review.coverage:
        match = COVERAGE_ID.match(row.evidence)
        if not match or match[1] not in subjects or match[1] in covered:
            return subjects
        covered.add(match[1])
        if row.status != "covered":
            changed.add(match[1])
    if covered != subjects.keys() or not changed <= covered:
        return subjects
    return {key: value for key, value in subjects.items() if key in changed}


def _recheck_plan_rejection(detail: str) -> bool:
    """Identify rejections confined to test placement or evidence citations."""
    if detail.endswith(TEST_PLACEMENT_FEEDBACK):
        return True
    try:
        review = ArtifactQualityReview.model_validate_json(detail)
    except ValidationError:
        return False
    locations = {finding.location or "" for finding in review.findings}
    return bool(locations) and all(
        location.endswith((".source_quote", ".test_ids"))
        or location.startswith("test_dependencies[")
        for location in locations
    )


def _fixture_index(source: AISource, dataset: SyntheticDataset) -> AISource:
    """Expose validated assignments and counts without duplicating stored values."""
    index = dataset.model_dump(mode="json", exclude={"tables": {"__all__": {"rows"}}})
    for table, raw in zip(index["tables"], dataset.tables, strict=True):
        table["row_count"] = len(raw.rows)
    index["dataset_sha256"] = hashlib.sha256(source.content.encode()).hexdigest()
    content = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    return replace(
        source,
        category="planning_fixture_index",
        display_name="validated-fixture-assignments.json",
        content=content,
    )


def _planning_fixtures(
    sources: tuple[AISource, ...],
    cases: dict[str, str],
    holds: dict[str, str] | None = None,
) -> tuple[tuple[AISource, ...], tuple[AISource, ...]]:
    """Validate against full rows once. Keep raw evidence for unresolved setups."""
    from core.v1.services.delivery_stages.validation import validate_fixture_coverage

    datasets = [s for s in sources if s.category == "synthetic_dataset"]
    if len(datasets) != 1 or not isinstance(datasets[0].content, str):
        return sources, ()
    source = datasets[0]
    try:
        dataset = SyntheticDataset.model_validate_json(source.content)
    except ValidationError:
        return sources, ()
    uploaded = dataset.origin == "uploaded"
    if uploaded and not re.fullmatch(r"[0-9a-f]{64}", dataset.source_sha256 or ""):
        return sources, ()
    if any(not isinstance(item, CaseFixture) for item in dataset.scenario_coverage):
        return sources, ()
    if len({t.entity_id for t in dataset.tables}) != len(dataset.tables) or any(
        len(set(t.columns)) != len(t.columns)
        or any(len(row) != len(t.columns) for row in t.rows)
        for t in dataset.tables
    ):
        return sources, ()
    # The fixture generator appends held cases after validating the active suite.
    # Only project those holds if the IDs and reasons match the approved baseline.
    holds = holds or {}
    blocked = [
        item for item in dataset.scenario_coverage if item.disposition == "blocked"
    ]
    if (
        len(blocked) != len(holds)
        or {item.test_id: item.reason for item in blocked} != holds
        or not holds.keys() <= cases.keys()
        or any(
            item.rows
            or item.execution_input is not None
            or item.count_checks
            or item.read_scope
            for item in blocked
        )
    ):
        return sources, ()
    active = {key: body for key, body in cases.items() if key not in holds}
    if not active:
        return sources, ()
    executable = dataset
    if blocked:
        assignments = [
            item for item in dataset.scenario_coverage if item.disposition != "blocked"
        ]
        executable = dataset.model_copy(update={"scenario_coverage": assignments})
    try:
        validate_fixture_coverage(executable, active, uploaded=uploaded)
    except ProviderUnavailableError as error:
        content = error.detail
        return sources, (
            AISource(
                uuid5(NAMESPACE_URL, content),
                "approved-fixture-checks.txt",
                "planning_fixture_checks",
                "text/plain",
                content,
            ),
        )
    return tuple(_fixture_index(s, dataset) if s is source else s for s in sources), ()


LIGHT_REVIEW_REQUIREMENT_LIMIT = 5


def _fixture_sensitive_budget(requirements: int, cases: int) -> bool:
    """Can fixture checks change the reasoning budget for these outcomes?"""
    return (
        gemini_config.GEMINI_THINKING_LEVEL == "medium"
        and gemini_config.GEMINI_REVIEW_THINKING_LEVEL == "high"
        and requirements <= LIGHT_REVIEW_REQUIREMENT_LIMIT
        and 0 < cases <= 32
    )


def can_prepare_outcomes(baseline: str, cases: int) -> bool:
    """Prepare substantial settled work only when the review budget is known."""
    requirements = len(requirement_sections(baseline))
    if not requirements or _fixture_sensitive_budget(requirements, cases):
        return False
    return cases > AUDIT_BATCH_SIZE or requirements > LIGHT_REVIEW_REQUIREMENT_LIMIT


def _approved_scenario_outcomes(
    evidence: ApprovedEvidence,
) -> PlanningObligations | None:
    """Seed the independent outcome review with settled, round-tripped requirements."""
    stories = rendered_stories(str(evidence.source.content), evidence)
    if stories is None or stories.open_questions or stories.assumptions:
        return None
    criteria = []
    for story in stories.requirements:
        if (
            story.priority == "decision_required"
            or any(row.status != "specified" for row in story.implementation_details)
            or any(
                row.coverage_status != "specified" for row in story.acceptance_scenarios
            )
        ):
            return None
        clauses = [(story.description, story.description)]
        clauses.extend((row.detail, row.detail) for row in story.implementation_details)
        clauses.extend((item, "Dependency: " + item) for item in story.dependencies)
        clauses.extend((item, "Exclude: " + item) for item in story.exclusions)
        for case in story.acceptance_scenarios:
            outcome = (
                f"{case.scenario_id} · Given {case.given} "
                f"When {case.when} Then {case.then}"
            )
            clauses.append((case.then, outcome))
        criteria.extend(
            TaskCriterion(
                requirement_id=story.requirement_id,
                source_quote=quote,
                acceptance_criteria=[outcome],
            )
            for quote, outcome in clauses
        )
    return PlanningObligations(criteria=criteria)


async def draft_planning_outcomes(
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage | None,
    source_documents: tuple[AISource, ...],
    usage: list[AIResult],
    *,
    progress: ProgressReporter | None = None,
    small: bool = False,
    on_checked: Callable[[PlanningObligations], None] | None = None,
) -> PlanningObligations:
    """Extract and review quoted outcomes without assigning tasks or IDs."""
    requirement_ids = set(requirement_sections(str(evidence.source.content)))
    if not requirement_ids:
        invalid("The approved baseline contains no requirement IDs.")
    request = AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.PLANNING_OBLIGATIONS),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "implementation_plan/drafting_messages",
                    "extract_the_required_observable_outcomes_from_the",
                ),
            ),
            # Current plan edits belong to the task writer and reviewer. Reuse
            # the approved evidence ledger while its sources and decisions match.
            *evidence.decision_messages,
        ),
        sources=(evidence.source, *source_documents),
        response_schema=PlanningObligations,
        model=gemini_config.GEMINI_MODEL,
        prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION
        + "-obligations",
        thinking_level="medium"
        if small
        else gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
    )
    obligations = await reviewed_draft(
        provider,
        request,
        lambda value: validate_obligations(
            value.criteria, requirement_ids, str(evidence.source.content)
        ),
        load_agent_prompt(AgentPromptName.PLANNING_OBLIGATIONS_REVIEW),
        usage,
        progress,
        storage,
        stage="planning",
        initial_candidate=_approved_scenario_outcomes(evidence),
        max_attempts=5,
        coverage_subjects=_ledger_review_subjects,
        light_first_review=small,
        on_checked=on_checked,
    )
    return obligations


async def draft_implementation_plan(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None = None,
    *,
    storage: ArtifactStorage | None = None,
    source_documents: tuple[AISource, ...] = (),
) -> AIResult:
    """Return a reviewed many-to-many task plan bound to approved input identities."""
    result = await _draft_tasks(
        provider, evidence, progress, storage=storage, source_documents=source_documents
    )
    assert result is not None
    return result


async def prepare_planning_tasks(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
    source_documents: tuple[AISource, ...],
    usage: list[AIResult],
    outcomes: PlanningObligations,
) -> None:
    """Checkpoint a draft and prerequisite audit before final plan review."""
    await _draft_tasks(
        provider,
        evidence,
        None,
        storage=storage,
        source_documents=source_documents,
        preparation_usage=usage,
        prepared_outcomes=outcomes,
    )


def _prior_bundle(
    evidence: ApprovedEvidence, inputs: list[PlanningInput]
) -> PlanningBundle | None:
    """Use a predecessor only on the exact input manifest that produced it."""
    prior = evidence.prior
    if prior is None or evidence.revalidate_prior:
        return None
    raw = prior.source.content
    checksum = hashlib.sha256(raw.encode() if isinstance(raw, str) else raw).hexdigest()
    if checksum != prior.checksum_sha256:
        return None
    try:
        bundle = PlanningBundle.model_validate_json(raw)
    except ValidationError:
        return None
    return bundle if bundle.inputs == inputs else None


def _prior_audit(
    bundle: PlanningBundle | None,
    obligations: PlanningObligations,
    requirement_text: str,
    test_text: str,
    prompt_version: str,
) -> tuple[TaskPlan | None, list[TestPrerequisite]]:
    """Seed comparison only. The final plan still gets a new independent review."""
    if (
        bundle is None
        or bundle.prompt_version != prompt_version
        or bundle.obligations != obligations.criteria
        or not bundle.test_dependencies
    ):
        return None, []
    plan = bundle.plan
    audit = TestPrerequisites(cases=bundle.test_dependencies)
    try:
        validate_task_plan(
            plan,
            set(requirement_sections(requirement_text)),
            set(case_sections(test_text)),
            requirement_text=requirement_text,
            obligations=obligations.criteria,
        )
        validate_prerequisites(audit, plan, test_text, require_outcome_quote=True)
        validate_test_placement(plan, audit.cases, allow_unmapped=True)
    except ProviderUnavailableError, ValueError:
        return None, []
    return plan, audit.cases


def _audit_review_slots(
    provider: AIProvider,
    test_text: str,
    scope: set[str] | None,
    test_ids: set[str] | list[str],
) -> int:
    """Reserve concurrent prerequisite-audit slots matching _audit_parts caps."""
    target_sections = case_sections(test_text)
    active_keys = scope or test_ids
    structured = bool(active_keys) and all(
        k in target_sections
        and "- **Expected result:**" in target_sections[k]
        and "- **Requirements:**" in target_sections[k]
        for k in active_keys
    )
    audit_slots = ceil(len(active_keys) / AUDIT_BATCH_SIZE)
    if structured:
        audit_slots = min(4, audit_slots)
    return review_capacity(provider) - audit_slots


async def _draft_tasks(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    progress: ProgressReporter | None,
    *,
    storage: ArtifactStorage | None,
    source_documents: tuple[AISource, ...],
    preparation_usage: list[AIResult] | None = None,
    prepared_outcomes: PlanningObligations | None = None,
) -> AIResult | None:
    """Draft tasks and check prerequisites against approved inputs."""
    started = perf_counter()
    sources = (evidence.source, *(item.source for item in evidence.additional))
    requirement_ids = set(requirement_sections(str(evidence.source.content)))
    tests = next(s for s in sources if s.category == "test_case_baseline")
    test_text = str(tests.content)
    cases = case_sections(test_text)
    test_ids = set(cases)
    holds = deferred_tests(test_text)
    fixture = next((s for s in sources if s.category == "synthetic_dataset"), None)
    require_named_fixtures(test_text, str(fixture.content) if fixture else "")
    sources, fixture_checks = _planning_fixtures(sources, cases, holds)
    if not requirement_ids:
        invalid("The approved baseline contains no requirement IDs.")
    # Limit the lower reasoning budget to small first passes. Revisions and
    # unresolved fixture conflicts need the configured review budget.
    small = (
        _fixture_sensitive_budget(len(requirement_ids), len(test_ids))
        and not fixture_checks
        and not holds
        and len(test_text) <= 64_000
        and len(evidence.source.content) + sum(len(s.content) for s in source_documents)
        <= 64_000
    )
    usage = preparation_usage if preparation_usage is not None else []
    controls = execution_controls(cases) - holds.keys()
    control_messages = ()
    if controls:
        control_messages = (
            AIMessage(
                "user",
                render_prompt(
                    "implementation_plan/drafting_messages",
                    "execution_controls",
                    cases=", ".join(sorted(controls)),
                ),
            ),
        )
    screens: list[PrototypeScreenSpec] = []
    approved = _planning_sources(sources, screens=screens)
    architecture = next(
        (str(s.content) for s in sources if s.category == "architecture_design"), ""
    )
    acceptance_context = acceptance_environment(
        BuildConfig().AIAE_BUILD_PROFILES,
        pinned_id=architecture_profile_id(architecture),
    )
    environment = render_prompt(
        "implementation_plan/drafting_messages",
        "configured_acceptance_environment",
        acceptance_context=acceptance_context,
    )
    inputs = [
        PlanningInput(
            artifact_id=item.artifact_id,
            object_id=item.object_id,
            kind=item.source.category,
            checksum_sha256=item.checksum_sha256,
        )
        for item in (evidence, *evidence.additional)
    ]
    prior_bundle = _prior_bundle(evidence, inputs)
    selected_task = single_revision_target(evidence.review_messages)
    if not prior_bundle or selected_task not in {
        task.task_id for task in prior_bundle.plan.tasks
    }:
        selected_task = None

    def task_request(ledger: str) -> AIRequest:
        """Bind the task draft to the outcome ledger and acceptance environment."""
        writer = AIRequest(
            model=gemini_config.GEMINI_MODEL,
            system_instruction=(
                load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN)
                + "\n\n"
                + environment
            ),
            messages=(
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "implementation_plan/drafting_messages",
                        "derive_the_complete_implementation_task_breakdown_from",
                    ),
                ),
                *evidence.generation_messages,
                *control_messages,
            ),
            sources=(
                *(executable_cases(s) for s in approved),
                *source_documents,
                *fixture_checks,
                *((evidence.prior.source,) if evidence.prior else ()),
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, ledger),
                    display_name="source-first-planning-obligations.json",
                    category="planning_obligations",
                    media_type="application/json",
                    content=ledger,
                ),
            ),
            response_schema=TaskPlan,
            owner_patch_target=selected_task,
            prompt_version=gemini_config.GEMINI_IMPLEMENTATION_PLAN_PROMPT_VERSION,
            thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
        )

        governed = (
            evidence.source,
            *(item.source for item in evidence.additional),
            *((evidence.prior.source,) if evidence.prior else ()),
            *source_documents,
        )
        return bind_evidence_selection(
            writer,
            governed,
            targets=requirement_ids,
            reason="stage_projection",
            decisions=evidence.decision_messages,
            version=evidence.system_version_id,
        )

    def provisional_key(candidate: AIRequest) -> str | None:
        """Bind private work to the screen contract, full fixture hash and inputs."""
        if (
            storage is None
            or not screens
            or fixture_checks
            or evidence.prior
            or evidence.review_messages
            or not any(s.category == "planning_fixture_index" for s in approved)
        ):
            return None
        # These two unpublished inputs receive their artifact IDs after approval.
        provisional_sources = tuple(
            replace(s, artifact_id=uuid5(NAMESPACE_URL, s.content))
            if s.category in {"html_prototype", "planning_fixture_index"}
            else s
            for s in candidate.sources
        )
        key = request_digest(
            replace(candidate, sources=provisional_sources, evidence_selection=None),
            provider,
            version=str(evidence.system_version_id),
            small=small,
        )
        return f"prototype-cache/{key}.tasks.json"

    split_reviews = (
        len(test_ids) > 12
        and not fixture_checks
        and agent_run_config.AIAE_AGENT_TOKEN_LIMIT is None
        and evidence.system_version_id
        not in agent_run_config.AIAE_SMALL_BUDGET_VERSION_IDS
        and review_capacity(provider) >= 2
    )
    parallel = split_reviews and preparation_usage is None and evidence.prior is None
    speculation: asyncio.Task | None = None
    frozen = {}

    async def draft_or_resume(candidate: AIRequest) -> AIResult | None:
        """Avoid dispatching another writer while the outcome review runs."""
        key = provisional_key(candidate)
        if key and storage is not None:
            saved = await read_draft(storage, key, candidate)
            if saved is not None:
                return saved
            if await _read_rejected_tasks(storage, key, candidate) is not None:
                # Recheck a rejected graph only after its ledger is approved.
                return None
        return await provider.generate(
            _first_implementation_pass(candidate, source_documents, sources)
        )

    def speculate(value: PlanningObligations) -> None:
        """Start one unpublished draft after exact citation checks, before review."""
        nonlocal speculation, frozen
        if speculation is None and review_capacity(provider) >= 2:
            frozen = _outcomes(value)
            pending = task_request(_ledger_text(frozen))
            speculation = asyncio.create_task(draft_or_resume(pending))

    first_plan = None
    changed_owners = set()
    try:
        report_progress(
            progress,
            stage="planning",
            step="obligations",
            message="Extracting requirement outcomes before task decomposition",
        )
        obligations = prepared_outcomes or await draft_planning_outcomes(
            evidence,
            provider,
            storage,
            source_documents,
            usage,
            progress=progress,
            small=small,
            on_checked=speculate if parallel else None,
        )
        report_progress(
            progress,
            stage="planning",
            step="obligations",
            status="completed",
            message="Requirement outcomes checked"
            if usage
            else "Reused reviewed requirement outcomes",
        )
        small = (
            small
            and evidence.prior is None
            and sum(len(c.acceptance_criteria) for c in obligations.criteria) <= 64
        )
        outcomes = _outcomes(obligations)
        request = task_request(_ledger_text(outcomes))
        if speculation is not None and not speculation.done() and frozen != outcomes:
            # A changed ledger makes the outstanding prompt obsolete. Reuse
            # completed drafts via the scoped repair below, but never wait for
            # an obsolete writer when the approved request is already ready.
            speculation.cancel()
            await asyncio.gather(speculation, return_exceptions=True)
            speculation = None
        if speculation is not None and (result := await speculation) is not None:
            if result.provider != "saved-draft":
                usage.append(result)
            first_plan = TaskPlan.model_validate(result.output)
            changed_owners = {
                item[0] for item in set(frozen.values()) ^ set(outcomes.values())
            }
    finally:
        if speculation is not None and not speculation.done():
            speculation.cancel()
            await asyncio.gather(speculation, return_exceptions=True)
        elif speculation is not None and not speculation.cancelled():
            speculation.exception()
    report_progress(
        progress,
        stage="planning",
        step="tasks",
        message="Deriving requirement-linked implementation tasks",
    )
    audited_plan, test_dependencies = _prior_audit(
        prior_bundle if not fixture_checks else None,
        obligations,
        str(evidence.source.content),
        test_text,
        request.prompt_version,
    )
    repaired_audit: TestPrerequisites | None = None
    attempted_controls: set[str] = set()
    placement_review = None
    last_full_review: tuple[TaskPlan, ArtifactQualityReview] | None = None
    prerequisite_repair_counts: dict[str, int] = {}
    task_reviews = []
    reviewed_tasks = None
    group_context = replace(request, sources=approved)

    draft_key = provisional_key(request)

    def _plan_audit_key(value: TaskPlan) -> str:
        return json.dumps(
            [
                task.model_dump(
                    mode="json",
                    exclude={"test_ids", "blockers", "open_decisions", "readiness"},
                )
                for task in value.tasks
            ],
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    def review_subset(value: TaskPlan, subjects: dict) -> dict:
        """Consume a placement review once for the very next merged candidate."""
        nonlocal placement_review
        prior, placement_review = placement_review, None
        if prior is None or prior[0] is not value:
            return subjects
        _, before, review, targets = prior
        effective_review = review
        if last_full_review is not None and not any(
            d.status != "consistent" for d in review.decision_checks
        ):
            base_plan, base_review = last_full_review
            seen = {
                match[1]
                for row in review.coverage
                if (match := COVERAGE_ID.match(row.evidence))
            }
            if (
                seen != subjects.keys()
                and placement_independent_plan(base_plan, test_ids)
                == placement_independent_plan(before, test_ids)
            ):
                by_id = {}
                for row in (*base_review.coverage, *review.coverage):
                    match = COVERAGE_ID.match(row.evidence)
                    if match and match[1] in subjects:
                        by_id[match[1]] = row
                if by_id.keys() == subjects.keys():
                    effective_review = review.model_copy(
                        update={"coverage": list(by_id.values())}
                    )
        return _placement_review_subset(
            subjects, before, value, effective_review, targets
        )

    def merge_prerequisites(patch: TestPrerequisites) -> TestPrerequisites:
        """Merge independently reviewed test prerequisites into the plan."""
        revisions = {case.test_id: case for case in patch.cases}
        return TestPrerequisites(
            cases=[revisions.get(case.test_id, case) for case in test_dependencies]
        )

    def validate_structure(value: TaskPlan) -> None:
        """Check the task graph against its ledger before auditing test placement."""
        # Resolve speculative references against the exact draft that issued
        # them. Every subsequent patch uses the reviewed ledger exclusively.
        _expand_outcomes(value, frozen if value is first_plan else outcomes)
        if changed_owners:
            allowed = set(outcomes.values())
            obsolete = {
                t.task_id
                for t in value.tasks
                for c in t.source_criteria
                for outcome in c.acceptance_criteria
                if c.requirement_id in changed_owners
                and (c.requirement_id, c.source_quote, outcome) not in allowed
            }
            if obsolete:
                invalid(
                    TASK_LINK_FEEDBACK
                    + "\nThe reviewed outcomes changed. Replace only "
                    "obsolete source links and criteria in "
                    + ", ".join(sorted(obsolete))
                    + ". Preserve unaffected task IDs, scope and dependencies."
                )
        # Placement is owned by the prerequisite audit, not the task writer.
        for task in value.tasks:
            task.test_ids = []
        validate_task_plan(
            value,
            requirement_ids,
            test_ids,
            requirement_text=str(evidence.source.content),
            obligations=obligations.criteria,
        )

    async def validate_plan(
        value: TaskPlan, *, checkpoint: TaskPlan | None = None, cache_only: bool = False
    ) -> None:
        """Check executable prerequisites before accepting candidate test links."""
        nonlocal test_dependencies, repaired_audit, audited_plan
        nonlocal task_reviews, reviewed_tasks
        try:
            validate_structure(value)
        except ProviderUnavailableError as error:
            if (
                checkpoint is not None
                and storage is not None
                and draft_key
                and error.error_code == "provider_invalid_response"
            ):
                await save_draft(
                    storage,
                    draft_key.removesuffix(".json") + ".rejected.json",
                    _RejectedTasks(
                        input_key=draft_key, plan=checkpoint, diagnostic=error.detail
                    ),
                )
            raise
        # The prerequisite audit can be cancelled when the prototype finishes.
        # Keep the original references, before placement mutates the private copy.
        # A resumed draft still goes through validation, placement and review.
        if checkpoint is not None and storage is not None and draft_key:
            await save_draft(storage, draft_key, checkpoint)
        report_progress(
            progress,
            stage="planning",
            step="test_prerequisites",
            message="Checking which tasks each test needs",
        )
        scope = (
            affected_test_dependencies(
                audited_plan,
                value,
                test_dependencies,
                controls=attempted_controls,
                baseline=test_text,
            )
            if audited_plan is not None
            else None
        )
        if scope == test_ids:
            scope = None
        if repaired_audit is not None:
            audited = repaired_audit
            validate_prerequisites(
                audited, value, test_text, require_outcome_quote=True
            )
        elif scope == set():
            audited = TestPrerequisites(cases=test_dependencies)
            validate_prerequisites(
                audited, value, test_text, require_outcome_quote=True
            )
        else:
            audit = audit_test_dependencies(
                provider,
                request,
                value,
                usage,
                storage,
                review_with_plan=True,
                case_ids=scope,
                light_first_pass=small and len(value.tasks) <= 8,
            )
            # A scoped audit can also split when its evidence fits the budget.
            # Match test_dependencies._audit_parts, which caps structured batches at 4.
            review_slots = _audit_review_slots(provider, test_text, scope, test_ids)
            if (
                split_reviews
                and preparation_usage is None
                and not cache_only
                and len(value.tasks) >= 4
                and review_slots > 0
            ):
                reviewed_tasks = value.model_copy(deep=True)
                jobs = group_review_jobs(
                    provider,
                    group_context,
                    reviewed_tasks,
                    _plan_review_subjects(reviewed_tasks, obligations, []),
                    usage,
                    storage,
                )
                patch, task_reviews = await gather_ordered(
                    [audit, run_independent(jobs, limit=review_slots)]
                )
            else:
                patch = await audit
            audited = patch if scope is None else merge_prerequisites(patch)
            if storage is not None and scope is not None:
                audited = await audit_test_dependencies(
                    provider,
                    request,
                    value,
                    usage,
                    storage,
                    review_with_plan=True,
                    merged=audited,
                    light_first_pass=small and len(value.tasks) <= 8,
                )
            else:
                validate_prerequisites(
                    audited, value, test_text, require_outcome_quote=True
                )
        current_input = value.model_copy(deep=True)
        # Placement can still reject the task boundaries. Keep the verified
        # prerequisite rows against the exact, pre-placement task outcomes.
        audited_plan = current_input
        test_dependencies = audited.cases
        include_destination_screens(value, audited.cases, cases, screens, set(holds))
        repaired_audit = None
        # Only the independent audit can declare a control mapped. On retry
        # keep any remaining gap visible instead of entering another repair loop.
        missing = {
            case.test_id
            for case in audited.cases
            if case.status == "unmapped"
            and case.test_id in controls
            and case.test_id not in attempted_controls
            and not any(
                note.startswith(case.test_id + UNMAPPED_TEST_NOTE)
                for note in value.open_decisions
            )
        }
        connected = connect_test_prerequisites(value, audited.cases, set(holds))
        if connected:
            deps_by_id = {task.task_id: list(task.depends_on) for task in value.tasks}
            audited_plan = audited_plan.model_copy(
                update={
                    "tasks": [
                        task.model_copy(
                            update={
                                "depends_on": deps_by_id.get(
                                    task.task_id, task.depends_on
                                )
                            }
                        )
                        for task in audited_plan.tasks
                    ]
                }
            )
        repaired = repair_test_placement(value, audited.cases, optional_holds=holds)
        validate_test_placement(value, audited.cases, allow_unmapped=True)
        if connected or repaired:
            report_progress(
                progress,
                stage="planning",
                step="test_placement",
                message="Updated acceptance test assignments",
                status="completed",
            )
        if missing:
            attempted_controls.update(missing)
            invalid(
                CONTROL_FEEDBACK
                + "\n"
                + render_prompt(
                    "implementation_plan/drafting_messages",
                    "repair_execution_controls",
                    findings="\n".join(
                        f"{c.test_id}: {c.reason}"
                        for c in audited.cases
                        if c.test_id in missing
                    ),
                )
            )

        # A missing control may supply the very test that proves this boundary.
        # Check the remaining delivery gaps after its targeted repair.
        require_testable_delivery_units(value, audited.cases, set(holds))

    async def repair_prerequisites(value: TaskPlan, error: QualityReviewError) -> bool:
        """Repair prerequisite tasks without replacing unrelated implementation work."""
        nonlocal repaired_audit, placement_review, last_full_review
        review = ArtifactQualityReview.model_validate_json(error.detail)
        targets = prerequisite_targets(value, review, test_ids)
        if not targets:
            return False
        audit_key = _plan_audit_key(value)
        if prerequisite_repair_counts.get(audit_key, 0) >= 2:
            return False
        prerequisite_repair_counts[audit_key] = (
            prerequisite_repair_counts.get(audit_key, 0) + 1
        )
        full_subjects = _plan_review_subjects(value, obligations, test_dependencies)
        covered_ids = {
            match[1]
            for row in review.coverage
            if (match := COVERAGE_ID.match(row.evidence))
        }
        if covered_ids == full_subjects.keys() and all(
            d.status == "consistent" for d in review.decision_checks
        ):
            last_full_review = (value.model_copy(deep=True), review)
        report_progress(
            progress,
            stage="planning",
            step="test_prerequisites",
            message="Correcting test prerequisites without redrafting tasks",
        )
        scope = targets if test_dependencies else None
        patch = await audit_test_dependencies(
            provider,
            request,
            value,
            usage,
            storage,
            review_with_plan=True,
            case_ids=scope,
            light_first_pass=small and len(value.tasks) <= 8,
            refresh_feedback=json.dumps(
                {
                    "previous_mapping": [
                        case.model_dump()
                        for case in test_dependencies
                        if scope is None or case.test_id in scope
                    ],
                    "findings": [
                        {
                            k: v
                            for k, v in finding.model_dump().items()
                            if k
                            in {
                                "item_key",
                                "location",
                                "issue",
                                "evidence",
                                "correction",
                            }
                        }
                        for finding in review.findings
                    ],
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
        )
        merged = merge_prerequisites(patch) if scope is not None else patch
        def _audit_signature(rows: list[TestPrerequisite]) -> tuple:
            return tuple(
                sorted(
                    (
                        case.test_id,
                        case.status,
                        tuple(case.required_task_ids),
                        case.reason,
                        case.test_quote,
                    )
                    for case in rows
                )
            )
        if test_dependencies and _audit_signature(merged.cases) == _audit_signature(
            test_dependencies
        ):
            return False
        repaired_audit = merged
        if scope is not None:
            placement_review = (value, value.model_copy(deep=True), review, scope)
        return True

    def prerequisite_source() -> tuple[AISource, ...]:
        """Provide the precise evidence needed to check implementation prerequisites."""
        content = json.dumps(
            [
                review_prerequisite(case, cases[case.test_id])
                for case in test_dependencies
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        checked = (
            "Host validation checked each source_quote against its requirement section "
            "after collapsing whitespace. A contiguous span may cross Markdown "
            "line breaks. Read the current candidate when checking the meaning of each "
            "clause and task outcome.\n"
            "Read assignments from tasks[].test_ids and check the prerequisite "
            "audit against each original case. In test-prerequisites.json, "
            "@expected refers to the full Expected result of that same TC ID.\n"
            "required_task_ids lists prerequisites needed before running a test, not "
            "tasks that must each repeat the test in test_ids. Assigning a mapped test "
            "to one task whose transitive dependency scope covers all "
            "required_task_ids (typically the latest prerequisite task) satisfies "
            "placement."
        )
        return (
            AISource(
                uuid5(NAMESPACE_URL, checked),
                "checked-plan-links.txt",
                "planning_checked_links",
                "text/plain",
                checked,
            ),
            AISource(
                uuid5(NAMESPACE_URL, content),
                "test-prerequisites.json",
                "planning_test_prerequisites",
                "application/json",
                content,
                cacheable=False,
            ),
        )

    async def review_plan(value: TaskPlan, subjects: dict, shared: Callable) -> None:
        """Use only task reviews that match the final capability definitions."""
        nonlocal task_reviews, reviewed_tasks
        current = value.model_copy(deep=True)
        for task in current.tasks:
            task.test_ids = []
        pending = []
        if (
            reviewed_tasks != current
            or not task_reviews
            or not outcomes.keys() <= subjects.keys()
        ):
            task_reviews, reviewed_tasks = [], None
        if len(current.tasks) >= 4 and reviewed_tasks is None:
            # Placement can change dependencies or blockers. Refresh group
            # evidence alongside the graph check on the final candidate.
            pending = group_review_jobs(
                provider, group_context, current, subjects, usage, storage
            )
            # A scoped correction cannot stand in for all task obligations.
            if outcomes.keys() <= subjects.keys():
                reviewed_tasks = current
        await finish_review(
            task_reviews,
            shared,
            subjects,
            usage,
            pending=pending,
            capacity=max(1, review_capacity(provider)),
        )

    if draft_key and storage is not None and first_plan is None:
        saved = await read_draft(storage, draft_key, request)
        first_plan = (
            TaskPlan.model_validate(saved.output)
            if saved is not None
            else await _read_rejected_tasks(storage, draft_key, request)
        )
        frozen = outcomes
        if preparation_usage is not None:
            if first_plan is None:
                draft = await provider.generate(
                    _first_implementation_pass(request, source_documents, sources)
                )
                usage.append(draft)
                first_plan = TaskPlan.model_validate(draft.output)
            await validate_plan(
                first_plan.model_copy(deep=True),
                checkpoint=first_plan if saved is None else None,
            )
        elif first_plan is not None:
            report_progress(
                progress,
                stage="planning",
                step="tasks",
                message="Rechecking prepared tasks against approved inputs",
            )
    if preparation_usage is not None:
        return None

    def checkpoint_audit() -> dict:
        """Persist verified pre-placement prerequisites across task-revision crashes."""
        if audited_plan is None or not test_dependencies:
            return {}
        return {
            "audited_plan": audited_plan.model_dump(mode="json"),
            "test_dependencies": [
                row.model_dump(mode="json") for row in test_dependencies
            ],
        }

    def restore_audit(saved: dict) -> None:
        """Restore pre-placement prerequisites only after full validation passes."""
        nonlocal audited_plan, test_dependencies
        if audited_plan is not None or "audited_plan" not in saved:
            return
        try:
            restored_plan = TaskPlan.model_validate(saved["audited_plan"])
            restored_audit = TestPrerequisites(cases=saved["test_dependencies"])
            validate_task_plan(
                restored_plan,
                requirement_ids,
                test_ids,
                requirement_text=str(evidence.source.content),
                obligations=obligations.criteria,
            )
            validate_prerequisites(
                restored_audit,
                restored_plan,
                test_text,
                require_outcome_quote=True,
            )
        except (
            KeyError,
            TypeError,
            ValidationError,
            ValueError,
            ProviderUnavailableError,
        ):
            return
        audited_plan = restored_plan
        test_dependencies = restored_audit.cases

    plan = await reviewed_draft(
        provider,
        request,
        validate_plan,
        load_agent_prompt(AgentPromptName.IMPLEMENTATION_PLAN_REVIEW),
        usage,
        progress,
        storage,
        stage="planning",
        planning_inputs=sources,
        review_messages=evidence.review_messages,
        initial_candidate=first_plan,
        max_attempts=5,
        recheck_rejected=_recheck_plan_rejection,
        review_sources=prerequisite_source,
        original_documents=source_documents,
        coverage_subjects=lambda value: _plan_review_subjects(
            value, obligations, test_dependencies
        ),
        # Validation has already matched every ledger tuple to its exact
        # source_criteria entry. Keep originals and the configured runtime.
        review_request=replace(
            request,
            system_instruction=artifact_review_prompt("TaskPlan"),
            messages=(
                AIMessage(role="user", text=environment),
                *evidence.generation_messages,
                *control_messages,
            ),
            sources=(
                *(
                    fixture if fixture and s.category == "planning_fixture_index" else s
                    for s in approved
                ),
                *source_documents,
                *fixture_checks,
                *((evidence.prior.source,) if evidence.prior else ()),
            ),
        ),
        light_first_review=small,
        repair_review_evidence=repair_prerequisites,
        review_subset=review_subset,
        review_plan=review_plan if split_reviews else None,
        cache_check=partial(validate_plan, cache_only=True) if split_reviews else None,
        repair_checkpoint=checkpoint_audit,
        restore_repair=restore_audit,
    )
    bundle = PlanningBundle(
        prompt_version=request.prompt_version,
        inputs=inputs,
        plan=plan,
        obligations=obligations.criteria,
        test_dependencies=test_dependencies,
    )
    return AIResult(
        output=bundle,
        provider=usage[0].provider if usage else "reviewed-cache",
        model=request.model,
        input_token_count=reported_total(i.input_token_count for i in usage),
        output_token_count=reported_total(i.output_token_count for i in usage),
        cached_input_token_count=reported_total(
            i.cached_input_token_count for i in usage
        ),
        latency_ms=round((perf_counter() - started) * 1000),
        response_hash=hashlib.sha256(bundle.to_storage_json().encode()).hexdigest(),
    )
