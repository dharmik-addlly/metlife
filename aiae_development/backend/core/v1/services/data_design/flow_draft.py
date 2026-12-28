"""Draft workflow steps against a shared graph.

Keep case IDs and dependencies fixed when independent writers return step details.
"""

import hashlib
import json
from dataclasses import replace
from functools import partial
from typing import Literal

from pydantic import Field, ValidationError

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.evidence import (
    compact_review_mapping,
    flow_mapping_evidence,
    flow_prompt_sources,
    pack_rows,
    scope_flow_baseline,
)
from core.v1.services.data_design.flow_views import _save, draft_graph
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowBranchReference,
    DataFlowCitation,
    DataFlowDesign,
    DataFlowScenarioExclusion,
    DataFlowStep,
    DataFlowTransition,
    FlowViewTarget,
    NonDataRequirement,
    RecordWrite,
    ScenarioPath,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES


class RouteEditRequired(DataDesignValidationError):
    """An existing branch must change while the declared permission stays fixed."""


class RouteEdit(StructuredOutput):
    """Replace the outgoing branches of one existing step."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    kind: Literal["router", "action", "decision", "outcome"]
    transitions: list[DataFlowTransition]


class JourneySelection(StructuredOutput):
    """Bind an ambiguous journey to branches from the corrected outline."""

    label: str
    required_branches: list[DataFlowBranchReference] = Field(min_length=1)


class OutlineRepair(StructuredOutput):
    """Repair graph connectivity without rewriting the plan or permissions."""

    edits: list[RouteEdit]
    selections: list[JourneySelection] = Field(default_factory=list)


class PlannedStep(StructuredOutput):
    """Fix a step's identity, requirements and outgoing transitions."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    name: str
    kind: Literal["router", "action", "decision", "outcome"]
    requirement_ids: list[str]
    transitions: list[DataFlowTransition]


class FlowSection(StructuredOutput):
    """Assign a set of steps and scenarios to one writer."""

    step_ids: list[str] = Field(min_length=1)
    scenario_ids: list[str]


class WriteGuard(StructuredOutput):
    """Every route to a protected write must cross an explicit grant."""

    decision_step_id: str
    allowed_condition: str
    other_allowed_conditions: list[str] = Field(default_factory=list)
    write_step_id: str


class FlowOutline(StructuredOutput):
    """Define the shared workflow graph, write guards and section assignments."""

    start_step_id: str
    steps: list[PlannedStep]
    sections: list[FlowSection]
    write_guards: list[WriteGuard] = Field(default_factory=list)
    required_views: list[FlowViewTarget]
    non_flow_scenarios: list[DataFlowScenarioExclusion]
    non_data_requirements: list[NonDataRequirement]
    unresolved_questions: list[str]


class StepDetails(StructuredOutput):
    """Describe how one planned step handles data, rules and failures."""

    step_id: str
    actor: str | None
    description: str
    input_ids: list[str]
    output_ids: list[str]
    record_writes: list[RecordWrite] = Field(default_factory=list)
    rules: list[str]
    failure_handling: list[str]
    evidence: list[DataFlowCitation]


class FlowPart(StructuredOutput):
    """Collect a section's step details, scenario paths and open questions."""

    steps: list[StepDetails]
    scenario_paths: list[ScenarioPath]
    unresolved_questions: list[str]


def _check_guards(outline: FlowOutline) -> None:
    """Reject a direct or resumed route that bypasses the permitted branch."""
    by_id = {step.step_id: step for step in outline.steps}
    issues = []
    for guard in outline.write_guards:
        decision = by_id.get(guard.decision_step_id)
        if (
            not decision
            or decision.kind != "decision"
            or guard.write_step_id not in by_id
        ):
            raise DataDesignValidationError(
                "Use a declared scope decision and protected write."
            )
        grants = [guard.allowed_condition, *guard.other_allowed_conditions]
        allowed = set(grants)
        conditions = [edge.condition for edge in decision.transitions]
        if len(allowed) != len(grants) or any(not key.strip() for key in grants):
            raise DataDesignValidationError("Name each permitted branch exactly once.")
        if (
            any(conditions.count(key) != 1 for key in allowed)
            or not set(conditions) - allowed
        ):
            issues.append(
                f"{decision.step_id}: include each permitted label {grants!r} "
                f"exactly once for {guard.write_step_id} and a separate denial."
            )
            continue
        outgoing = {
            step.step_id: [
                edge.to_step_id
                for edge in step.transitions
                if step.step_id != decision.step_id or edge.condition not in allowed
            ]
            for step in outline.steps
        }
        bypass = DataDesignRenderer._reachable([outline.start_step_id], outgoing)
        if guard.write_step_id in bypass:
            issues.append(
                f"Check scope on every route to {guard.write_step_id}. "
                f"Require {guard.decision_step_id} via one of {grants!r}."
            )
    if issues:
        raise RouteEditRequired("\n".join(issues))


def _schedule_siblings(outline: FlowOutline, scenarios: set[str]) -> None:
    """Complete unambiguous work assignments without changing the graph."""
    assigned = {x.scenario_id for x in outline.non_flow_scenarios}
    owners: dict[str, set[int]] = {}
    step_owners: dict[str, set[int]] = {}
    planned = {s.step_id: s for s in outline.steps}
    scheduled = set()
    for index, section in enumerate(outline.sections):
        section.step_ids = list(dict.fromkeys(section.step_ids))
        section.scenario_ids = list(dict.fromkeys(section.scenario_ids))
        scheduled.update(section.step_ids)
        for key in section.step_ids:
            if step := planned.get(key):
                for parent in step.requirement_ids:
                    step_owners.setdefault(parent, set()).add(index)
        assigned.update(section.scenario_ids)
        for case in section.scenario_ids:
            if case in scenarios:
                owners.setdefault(case.partition("-SC-")[0], set()).add(index)
    for key in sorted(planned.keys() - scheduled):
        parents = planned[key].requirement_ids
        if not parents or not all(p in step_owners for p in parents):
            continue
        writers = set().union(*(step_owners[p] for p in parents))
        if len(writers) == 1:
            outline.sections[next(iter(writers))].step_ids.append(key)
    for case in sorted(scenarios - assigned):
        parent, separator, _ = case.partition("-SC-")
        matches = owners.get(parent) or step_owners.get(parent)
        if separator and matches and len(matches) == 1:
            outline.sections[next(iter(matches))].scenario_ids.append(case)


def _check_outline(outline: FlowOutline, scenarios: set[str]) -> None:
    """One writer per step and case. Every transition has a declared destination."""
    known = {s.step_id for s in outline.steps}
    assigned = [key for group in outline.sections for key in group.step_ids]
    cases = [key for group in outline.sections for key in group.scenario_ids]
    cases.extend(x.scenario_id for x in outline.non_flow_scenarios)
    if (
        len(outline.sections) < 2
        or len(outline.sections) > 8
        or len(known) != len(outline.steps)
        or known != set(assigned)
        or len(assigned) != len(known)
        or outline.start_step_id not in known
        or len(cases) != len(scenarios)
        or set(cases) != scenarios
        or not outline.required_views
    ):
        raise DataDesignValidationError("Assign each step and case exactly once.")
    if any(not set(view.required_step_ids) <= known for view in outline.required_views):
        raise DataDesignValidationError("Use declared steps in each workflow.")
    if any(e.to_step_id not in known for s in outline.steps for e in s.transitions):
        # flow_topology identifies the exact dangling edges for a route-only edit.
        raise RouteEditRequired("Use only declared transition destinations.")
    _check_guards(outline)


async def _repair_topology(
    provider: AIProvider,
    planner: AIRequest,
    outline: FlowOutline,
    scenarios: set[str],
    *,
    can_replan: bool = False,
) -> FlowOutline:
    """Patch invalid edges before any section can rely on them."""
    # Apply the same shape correction as the merged flow before requesting edits.
    # Keep every branch and recheck its labels, destinations and authorization.
    if any(s.kind == "action" and len(s.transitions) > 1 for s in outline.steps):
        steps = [
            s.model_copy(update={"kind": "decision"})
            if s.kind == "action" and len(s.transitions) > 1
            else s
            for s in outline.steps
        ]
        outline = outline.model_copy(update={"steps": steps})
    try:
        _check_outline(outline, scenarios)
    except RouteEditRequired as error:
        guard_issue = error.detail
    else:
        guard_issue = None
    issues = DataDesignRenderer.flow_topology(outline.steps, outline.start_step_id)
    issues.extend(_journey_issues(outline))
    if guard_issue and can_replan and not issues:
        # Edge-only edits freeze the guard and its protected operation. If every
        # path to a decision already crossed the write, revisit the assignment
        # while the single outline retry is still available.
        edges = {
            step.step_id: [e.to_step_id for e in step.transitions]
            for step in outline.steps
        }
        for guard in outline.write_guards:
            before_write = DataDesignRenderer._reachable(
                [outline.start_step_id], edges | {guard.write_step_id: []}
            )
            if guard.decision_step_id not in before_write:
                raise DataDesignValidationError(
                    f"Every path to {guard.decision_step_id} first crosses its "
                    f"protected step {guard.write_step_id}. Guard the actual write "
                    "before it happens. Separate it from shared downstream checks. "
                    "Preserve every mandatory decision and denial.\n" + guard_issue
                )
    if guard_issue:
        issues.append(guard_issue)
    if not issues:
        return outline
    # Retain the approved rules and decisions. The outline already supplies
    # the step IDs, so the repair needs no field-level data catalogs.
    prompt = render_prompt(
        "data_design/generation_messages",
        "repair_outline_routes",
        issues="\n".join(issues),
        outline=json.dumps(
            pack_rows(outline.model_dump(mode="json", exclude={"sections"})),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    )
    request = replace(
        planner,
        sources=tuple(
            s
            for s in planner.sources
            if s.category not in {"data_source_catalog", "data_mapping_feasibility"}
        ),
        messages=(*planner.messages[:-1], AIMessage("user", prompt)),
        response_schema=OutlineRepair,
        recovery=True,
        prompt_version=planner.prompt_version + "-routes",
    )
    patch = OutlineRepair.model_validate((await provider.generate(request)).output)
    try:
        return _apply_routes(outline, patch, scenarios)
    except DataDesignValidationError as error:
        if planner.recovery:
            raise
        # Retry only the incorrect edges on the original outline. The first
        # proposal never becomes input to section writers or an approved graph.
        correction = render_prompt(
            "data_design/generation_messages",
            "correct_route_edit",
            rejected=patch.model_dump_json(),
            issue=error.detail,
        )
        retry = replace(
            request, messages=(*request.messages, AIMessage("user", correction))
        )
        revised = OutlineRepair.model_validate((await provider.generate(retry)).output)
        return _apply_routes(outline, revised, scenarios)


def _journey_issues(outline: FlowOutline) -> list[str]:
    """Catch indistinguishable journeys before freezing writer assignments."""
    return [
        f"Give {label} a distinct journey selection branch."
        for label in sorted(
            DataDesignRenderer.ambiguous_journeys(outline.required_views)
        )
    ]


def _apply_routes(
    outline: FlowOutline, patch: OutlineRepair, scenarios: set[str]
) -> FlowOutline:
    """Apply one complete proposal, then recheck all guard and graph invariants."""
    edits = {item.step_id: item for item in patch.edits}
    if len(edits) != len(patch.edits) or edits.keys() - {
        s.step_id for s in outline.steps
    }:
        raise DataDesignValidationError("Edit each existing step at most once.")
    steps = [
        step.model_copy(update={"kind": edit.kind, "transitions": edit.transitions})
        if (edit := edits.get(step.step_id))
        else step
        for step in outline.steps
    ]
    selections = {s.label: s.required_branches for s in patch.selections}
    if (
        (not edits and not selections)
        or len(selections) != len(patch.selections)
        or selections.keys()
        - DataDesignRenderer.ambiguous_journeys(outline.required_views)
    ):
        raise DataDesignValidationError(
            "Correct edges or select branches once per ambiguous journey only."
        )
    views = [
        view.model_copy(update={"required_branches": selections[view.label]})
        if view.label in selections
        else view
        for view in outline.required_views
    ]
    revised = outline.model_copy(update={"steps": steps, "required_views": views})
    guarded = {guard.decision_step_id for guard in outline.write_guards}
    for step in outline.steps:
        if step.step_id not in guarded or not (edit := edits.get(step.step_id)):
            continue
        if {edge.condition for edge in step.transitions} - {
            edge.condition for edge in edit.transitions
        }:
            raise DataDesignValidationError(
                "Preserve all decision branches. Declare every authorized "
                "alternative in other_allowed_conditions."
            )
    _check_outline(revised, scenarios)
    remaining = DataDesignRenderer.flow_topology(steps, revised.start_step_id)
    remaining.extend(_journey_issues(revised))
    edges = {(s.step_id, e.condition) for s in steps for e in s.transitions}
    for view in views:
        for branch in view.required_branches:
            if (branch.from_step_id, branch.condition) not in edges:
                remaining.append(
                    f"{view.label} needs an exact branch at {branch.from_step_id}."
                )
    if remaining:
        raise DataDesignValidationError("\n".join(remaining))
    return revised


def _section_steps(
    steps: dict[str, PlannedStep], owned: set[str], case_owners: set[str]
) -> list[dict]:
    """Include other entry points governed by the same acceptance scenarios."""
    relevant = owned | {
        key
        for key, step in steps.items()
        if case_owners.intersection(step.requirement_ids)
    }
    adjacent = {e.to_step_id for key in relevant for e in steps[key].transitions}
    adjacent.update(
        s.step_id
        for s in steps.values()
        if any(e.to_step_id in relevant for e in s.transitions)
    )
    visible = relevant | adjacent
    return [step.model_dump() for key, step in steps.items() if key in visible]


def _distinct_exits(path: ScenarioPath, terminal: set[str]) -> ScenarioPath:
    """Keep a sole terminal exit once, without guessing where a route ends."""
    path = path.model_copy(deep=True)
    for run in (path, *path.additional_runs):
        if len(run.result_step_ids) != 1:
            continue
        exit_id = run.result_step_ids[0]
        if (
            exit_id in terminal
            and exit_id != run.trigger_step_id
            and run.required_step_ids[-1:] == [exit_id]
        ):
            run.required_step_ids.pop()
    return path


def _merge(outline: FlowOutline, parts: list[FlowPart]) -> DataFlowDesign:
    """Join step details in graph order and deduplicate open questions."""
    details = {s.step_id: s for part in parts for s in part.steps}
    terminal = {
        s.step_id for s in outline.steps if s.kind == "outcome" and not s.transitions
    }
    return DataFlowDesign(
        start_step_id=outline.start_step_id,
        steps=[
            DataFlowStep.model_validate(
                s.model_dump() | details[s.step_id].model_dump()
            )
            for s in outline.steps
        ],
        required_views=outline.required_views,
        non_flow_scenarios=outline.non_flow_scenarios,
        non_data_requirements=outline.non_data_requirements,
        scenario_paths=[
            _distinct_exits(p, terminal) for part in parts for p in part.scenario_paths
        ],
        unresolved_questions=list(
            dict.fromkeys(
                [
                    *outline.unresolved_questions,
                    *(q for part in parts for q in part.unresolved_questions),
                ]
            )
        ),
    )


async def draft_sections(
    provider: AIProvider,
    request: AIRequest,
    scenarios: set[str],
    storage: ArtifactStorage | None,
    scope: str | None,
    *,
    originals: tuple[AISource, ...] | None = None,
) -> AIResult:
    """Reuse validated working copies after an interrupted parallel draft."""
    sources = flow_prompt_sources(request.sources)
    # Freeze authority and route choices against a small rules document once.
    # Section writers keep their scoped evidence. Review sees every original.
    rules = tuple(
        doc
        for doc in originals or ()
        if doc.category == "business_rules"
        and not any(s.artifact_id == doc.artifact_id for s in sources)
    )
    if (
        not all(isinstance(doc.content, str) for doc in rules)
        or sum(len(doc.content.encode()) for doc in rules) > 24_576
    ):
        rules = ()
    planner = replace(
        request,
        sources=(*map(compact_review_mapping, sources), *rules),
        response_schema=FlowOutline,
        messages=(
            *request.messages,
            AIMessage(
                "user", render_prompt("data_design/generation_messages", "flow_outline")
            ),
        ),
        prompt_version=request.prompt_version + "-outline",
    )
    key = None
    if storage and scope:
        key = (
            "evidence/flow/"
            + request_digest(planner, provider, scope=scope, cases=sorted(scenarios))
            + ".json"
        )
    saved = (
        await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
        if storage and key
        else None
    )
    try:
        if saved:
            outline = FlowOutline.model_validate(saved)
        else:
            outline = FlowOutline.model_validate(
                (await provider.generate(planner)).output
            )
        _schedule_siblings(outline, scenarios)
        outline = await _repair_topology(
            provider, planner, outline, scenarios, can_replan=True
        )
    except (ValidationError, DataDesignValidationError) as error:
        correction = render_prompt(
            "data_design/generation_messages",
            "flow_outline_retry",
            issue=getattr(error, "detail", str(error)[:400]),
        )
        retry = replace(
            planner,
            recovery=True,
            messages=(*planner.messages, AIMessage("user", correction)),
        )
        try:
            outline = FlowOutline.model_validate(
                (await provider.generate(retry)).output
            )
        except ValidationError as invalid:
            raise DataDesignValidationError(
                "Return a valid shared workflow outline."
            ) from invalid
        if len(outline.sections) == 1 and not outline.write_guards:
            return await draft_graph(provider, request, storage, scope)
        _schedule_siblings(outline, scenarios)
        outline = await _repair_topology(provider, retry, outline, scenarios)
    await _save(storage, key, outline.model_dump(mode="json"))
    steps = {s.step_id: s for s in outline.steps}

    async def write(section: FlowSection) -> FlowPart:
        """Load or draft one section and verify its assignments and references."""
        owned = set(section.step_ids)
        cases = set(section.scenario_ids)
        case_owners = {key.partition("-SC-")[0] for key in cases}
        related = _section_steps(steps, owned, case_owners)
        owners = {key for step in owned for key in steps[step].requirement_ids}
        owners.update(case_owners)
        evidence = tuple(
            replace(
                s,
                content=scope_flow_baseline(s.content, cases | owners),
                cacheable=False,
            )
            if s.category == "requirement_baseline" and owners
            else s
            for s in sources
        )
        # Scope from the approved design before sharing identical mapping fields.
        evidence = flow_mapping_evidence(evidence, originals or request.sources, owners)
        prompt = render_prompt(
            "data_design/generation_messages",
            "flow_part",
            steps=json.dumps(section.step_ids),
            cases=json.dumps(section.scenario_ids),
            graph=json.dumps(
                pack_rows(related), ensure_ascii=False, separators=(",", ":")
            ),
        )
        part_request = replace(
            request,
            sources=tuple(map(compact_review_mapping, evidence)),
            response_schema=FlowPart,
            messages=(*request.messages, AIMessage("user", prompt)),
            prompt_version=request.prompt_version + "-part",
        )
        part_key = None
        if storage and scope:
            part_key = (
                "evidence/flow/"
                + request_digest(part_request, provider, scope=scope)
                + ".json"
            )
        cached = (
            await read_json(storage, part_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
            if storage and part_key
            else None
        )
        for attempt in range(2):
            try:
                raw = (
                    cached if cached else (await provider.generate(part_request)).output
                )
                part = FlowPart.model_validate(raw)
                if (
                    len(part.steps) != len(owned)
                    or {s.step_id for s in part.steps} != owned
                    or len(part.scenario_paths) != len(cases)
                    or {p.scenario_id for p in part.scenario_paths} != cases
                ):
                    raise DataDesignValidationError(
                        "Return each assigned step and scenario exactly once."
                    )
                for step in part.steps:
                    DataFlowStep.model_validate(
                        steps[step.step_id].model_dump() | step.model_dump()
                    )
                DataDesignRenderer.reference_ids(part, request.sources)
                await _save(storage, part_key, part.model_dump(mode="json"))
                return part
            except (ValidationError, DataDesignValidationError) as error:
                if attempt:
                    raise DataDesignValidationError(
                        "Correct the assigned workflow details."
                    ) from error
                cached = None
                part_request = replace(
                    part_request,
                    recovery=True,
                    messages=(
                        *part_request.messages,
                        AIMessage(
                            "user",
                            render_prompt(
                                "data_design/generation_messages",
                                "flow_part_retry",
                                issue=getattr(error, "detail", str(error)[:400]),
                            ),
                        ),
                    ),
                )
        raise AssertionError("Unreachable workflow retry")

    parts = await run_independent(
        partial(write, section) for section in outline.sections
    )
    graph = _merge(outline, parts)
    return AIResult(
        graph,
        "parallel-flow",
        request.model,
        0,
        0,
        0,
        hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),
    )
