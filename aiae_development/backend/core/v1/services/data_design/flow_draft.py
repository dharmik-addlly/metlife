"""Draft workflow steps against a shared graph.

Keep case IDs and dependencies fixed when independent writers return step details.
"""

import hashlib
import json
import re
from dataclasses import replace
from functools import partial
from typing import Literal

from pydantic import Field, ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    FirstFrameRetry,
    request_digest,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.agents.runtime.structured_response import schema_error
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    compact_review_mapping,
    flow_prompt_sources,
    pack_rows,
    scope_flow_baseline,
    scope_flow_baselines,
)
from core.v1.services.data_design.flow_outline import (
    AuthorityCheck as AuthorityCheck,
)
from core.v1.services.data_design.flow_outline import (
    CompactFlowOutline,
    FlowOutline,
    FlowSection,
    PlannedStep,
)
from core.v1.services.data_design.flow_outline import (
    PlannedCreation as PlannedCreation,
)
from core.v1.services.data_design.flow_outline import (
    WriteGuard as WriteGuard,
)
from core.v1.services.data_design.flow_outline_sources import compact_outline_sources
from core.v1.services.data_design.flow_part import (
    CompactFlowPart,
    FlowPart,
    ScenarioLink,
)
from core.v1.services.data_design.flow_part import StepDetails as StepDetails
from core.v1.services.data_design.flow_scope import (
    compact_section_evidence,
    flow_section_evidence,
)
from core.v1.services.data_design.flow_views import _save, draft_graph, scenario_regions
from core.v1.services.data_design.group_receipts import GroupReceipt
from core.v1.services.data_design.model_inventory import MappingInventory
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowBranchReference,
    DataFlowDesign,
    DataFlowStep,
    DataFlowTransition,
    RecordWrite,
    ScenarioPath,
)
from core.v1.services.requirements.baseline_contract import pack_review_scenarios
from core.v1.services.requirements.scenario_evidence import authority_index
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import ConflictError, ProviderUnavailableError


class RouteEditRequired(DataDesignValidationError):
    """An existing branch must change while the declared permission stays fixed."""


class RouteEdit(StructuredOutput):
    """Replace the outgoing branches of one existing step."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    kind: Literal["router", "action", "decision", "outcome"]
    transitions: list[DataFlowTransition]


class JourneySelection(StructuredOutput):
    """Bind a missing or ambiguous selection to branches in the outline."""

    label: str
    required_branches: list[DataFlowBranchReference] = Field(min_length=1)


class OutlineRepair(StructuredOutput):
    """Repair graph connectivity without rewriting the plan or permissions."""

    edits: list[RouteEdit]
    selections: list[JourneySelection] = Field(default_factory=list)


class ScenarioLinks(StructuredOutput):
    """Only explicit shared action citations, never a new operation or grant."""

    scenario_links: list[ScenarioLink]


def _check_authority(
    outline: FlowOutline, candidates: dict[str, tuple[int, ...]]
) -> None:
    """Validate each supplied comparison before scheduling any section work."""
    checks = {row.scenario_id: row for row in outline.authority_checks}
    if (
        len(checks) != len(outline.authority_checks)
        or checks.keys() != candidates.keys()
    ):
        raise DataDesignValidationError(
            f"Compare each flagged scenario once. Expected {sorted(candidates)}."
        )
    for key, row in checks.items():
        if (row.grant is not None or row.resolution == "approved_role") and (
            row.grant not in candidates[key]
        ):
            raise DataDesignValidationError(
                f"Select a supplied grant for {key} or report an unresolved conflict."
            )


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
    labels = {view.label.casefold() for view in outline.required_views}
    if len(labels) != len(outline.required_views):
        raise DataDesignValidationError("Give each required overview a distinct title.")
    if any(e.to_step_id not in known for s in outline.steps for e in s.transitions):
        # flow_topology identifies the exact dangling edges for a route-only edit.
        raise RouteEditRequired("Use only declared transition destinations.")
    _check_guards(outline)
    by_id = {step.step_id: step for step in outline.steps}
    seen = set()
    for item in outline.creations:
        pair = (item.step_id, item.entity_id)
        if (
            item.step_id not in by_id
            or by_id[item.step_id].kind == "router"
            or pair in seen
        ):
            raise DataDesignValidationError("Use one creation per step and entity.")
        seen.add(pair)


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
    selections_only = not (
        guard_issue
        or issues
        or DataDesignRenderer.ambiguous_journeys(outline.required_views)
    )
    issues.extend(_journey_issues(outline).values())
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
    apply = partial(
        _apply_routes, outline, scenarios=scenarios, selections_only=selections_only
    )
    try:
        return apply(patch)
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
        return apply(revised)


def _journey_issues(outline: FlowOutline) -> dict[str, str]:
    """Identify only the selections that need repair before drafting details."""
    issues = {
        label: f"Give {label} a distinct journey selection branch."
        for label in sorted(
            DataDesignRenderer.ambiguous_journeys(outline.required_views)
        )
    }
    edges = {(s.step_id, e.condition) for s in outline.steps for e in s.transitions}
    for view in outline.required_views:
        for branch in view.required_branches:
            if (branch.from_step_id, branch.condition) not in edges:
                issues[view.label] = (
                    f"{view.label} needs an exact branch at {branch.from_step_id}. "
                    "Select an existing condition."
                )
    return issues


def _apply_routes(
    outline: FlowOutline,
    patch: OutlineRepair,
    scenarios: set[str],
    *,
    selections_only: bool = False,
) -> FlowOutline:
    """Apply one complete proposal, then recheck all guard and graph invariants."""
    if selections_only and patch.edits:
        raise DataDesignValidationError(
            "Keep existing transitions. Correct only the invalid branch selections."
        )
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
        or selections.keys() - _journey_issues(outline).keys()
    ):
        raise DataDesignValidationError(
            "Select branches only for missing or ambiguous selections, once per view."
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
    remaining.extend(_journey_issues(revised).values())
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


def _link_scenarios(
    graph: DataFlowDesign,
    outline: FlowOutline,
    parts: list[FlowPart],
    repairs: list[ScenarioLink] | None = None,
) -> dict[str, list[list[str]]]:
    """Apply only explicit, reachable attributions before normal graph review."""
    proposals: dict[str, set[str]] = {}
    planned = {step.step_id: step for step in outline.steps}
    visible = {}
    for section, part in zip(outline.sections, parts, strict=True):
        cases = set(section.scenario_ids)
        owners = {case.partition("-SC-")[0] for case in cases}
        shown = _section_steps(planned, set(section.step_ids), owners)
        available = {s["step_id"] for s in shown if s["kind"] in {"action", "decision"}}
        visible.update({case: available for case in cases})
        for link in part.scenario_links:
            if link.scenario_id in cases and link.step_id in available:
                proposals.setdefault(link.scenario_id, set()).add(link.step_id)
    for link in repairs or ():
        proposals.setdefault(link.scenario_id, set()).add(link.step_id)

    # A shared step can satisfy several runs. Never let one writer's link
    # silently cover another missing case, or guess between conflicting links.
    steps = {step.step_id: step for step in graph.steps}
    pending: dict[str, set[str]] = {}
    missing: dict[str, list[list[str]]] = {}
    ineligible = {item.requirement_id for item in graph.non_data_requirements}
    blocked = ineligible.copy()
    for run, forward, backward in scenario_regions(graph):
        owner, _, case = run.scenario_id.partition("-SC-")
        region = forward & backward
        if not case or any(owner in steps[key].requirement_ids for key in region):
            continue
        mandatory = {run.trigger_step_id, *run.required_step_ids}
        choices = region & mandatory & visible[run.scenario_id]
        links = proposals.get(run.scenario_id, set()) & choices
        if len(links) != 1:
            blocked.add(owner)
            if choices and not proposals.get(run.scenario_id):
                missing.setdefault(run.scenario_id, []).append(sorted(choices))
            else:
                ineligible.add(owner)
        else:
            pending.setdefault(owner, set()).update(links)
    for owner, keys in pending.items():
        if owner not in blocked:
            for key in keys:
                steps[key].requirement_ids.append(owner)
    return {
        case: runs
        for case, runs in missing.items()
        if case.partition("-SC-")[0] not in ineligible
    }


async def _repair_links(
    provider: AIProvider,
    request: AIRequest,
    graph: DataFlowDesign,
    outline: FlowOutline,
    parts: list[FlowPart],
    storage: ArtifactStorage | None,
    scope: str | None,
) -> None:
    """Ask only for missing attributions before a full route correction."""
    missing = _link_scenarios(graph, outline, parts)
    if not missing:
        return
    baselines = [
        source
        for source in request.sources
        if source.category == "requirement_baseline"
    ]
    if len(baselines) != 1 or not isinstance(baselines[0].content, str):
        return
    baseline = baselines[0]
    if not baseline.content.startswith("# Requirement Story Baseline\n"):
        return
    scoped = scope_flow_baseline(baseline.content, set(missing))
    headings = FLOW_SCENARIO_SECTIONS.findall(scoped)
    if len(headings) != len(missing) or set(headings) != missing.keys():
        return
    steps = {key for runs in missing.values() for choices in runs for key in choices}
    prompt = render_prompt(
        "data_design/generation_messages",
        "flow_scenario_links",
        choices=json.dumps(missing, separators=(",", ":")),
        steps=json.dumps(
            pack_rows(
                [
                    s.model_dump(mode="json", exclude={"evidence"})
                    for s in graph.steps
                    if s.step_id in steps
                ]
            ),
            ensure_ascii=False,
            separators=(",", ":"),
        ),
    )
    correction = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
        sources=tuple(
            replace(s, content=scoped, cacheable=False) if s is baseline else s
            for s in request.sources
            if s.category in {"context_package", "requirement_baseline"}
        ),
        messages=(*request.messages, AIMessage("user", prompt)),
        response_schema=ScenarioLinks,
        recovery=True,
        prompt_version=request.prompt_version + "-links",
    )
    key = None
    saved = None
    if storage and scope:
        digest = request_digest(
            correction, provider, scope=scope, graph=graph.model_dump(mode="json")
        )
        key = f"evidence/flow/{digest}.json"
        saved = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
    try:
        raw = (
            saved if saved is not None else (await provider.generate(correction)).output
        )
        response = ScenarioLinks.model_validate(raw)
    except ValidationError:
        return
    except ProviderUnavailableError as exc:
        if exc.retry_stopped or exc.error_code != "provider_invalid_response":
            raise
        return
    selected: dict[str, set[str]] = {}
    for link in response.scenario_links:
        selected.setdefault(link.scenario_id, set()).add(link.step_id)
    if (
        selected.keys() != missing.keys()
        or any(
            len(selected[case] & set(run)) != 1
            for case, runs in missing.items()
            for run in runs
        )
        or any(selected[case] - set().union(*runs) for case, runs in missing.items())
    ):
        return
    _link_scenarios(graph, outline, parts, response.scenario_links)
    if key and saved is None:
        await _save(storage, key, response.model_dump(mode="json"))


def _merge(outline: FlowOutline, parts: list[FlowPart]) -> DataFlowDesign:
    """Join step details in graph order and deduplicate open questions."""
    details = {s.step_id: s for part in parts for s in part.steps}
    terminal = {
        s.step_id for s in outline.steps if s.kind == "outcome" and not s.transitions
    }
    graph = DataFlowDesign(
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
    return graph


def _section_sources(
    outline: FlowOutline,
    steps: dict[str, PlannedStep],
    sources: tuple[AISource, ...],
) -> list[tuple[set[str], tuple[AISource, ...]]]:
    """Partition the baseline once and retain shared evidence on every retry."""
    owners = [
        {owner for key in part.step_ids for owner in steps[key].requirement_ids}
        | {case.partition("-SC-")[0] for case in part.scenario_ids}
        for part in outline.sections
    ]
    groups = [
        keys.union(part.scenario_ids)
        for keys, part in zip(owners, outline.sections, strict=True)
    ]
    scoped = {
        i: scope_flow_baselines(source.content, groups)
        for i, source in enumerate(sources)
        if source.category == "requirement_baseline" and isinstance(source.content, str)
    }
    return [
        (
            keys,
            tuple(
                replace(s, content=scoped[i][j], cacheable=False)
                if i in scoped and keys
                else s
                for i, s in enumerate(sources)
            ),
        )
        for j, keys in enumerate(owners)
    ]


class PathCorrections(StructuredOutput):
    """Replace only paths with invalid landmarks in a validated section."""

    scenario_paths: list[ScenarioPath]


def _check_section_paths(
    part: FlowPart, steps: dict[str, PlannedStep]
) -> dict[str, str]:
    """Catch unreachable results in their owning section before caching it."""
    outgoing = {
        key: [edge.to_step_id for edge in step.transitions]
        for key, step in steps.items()
    }
    incoming: dict[str, list[str]] = {key: [] for key in steps}
    for key, targets in outgoing.items():
        for target in targets:
            incoming[target].append(key)
    issues = {}
    for path in part.scenario_paths:
        for run in path.runs():
            if gaps := DataDesignRenderer._missing_landmarks(run, outgoing, incoming):
                issues[path.scenario_id] = f"unreachable or missing {sorted(gaps)}"
            elif all(steps[key].kind == "router" for key in run.result_step_ids):
                issues[path.scenario_id] = "ends at routing without a result"
    return issues


async def _repair_paths(
    provider: AIProvider,
    request: AIRequest,
    part: FlowPart,
    steps: dict[str, PlannedStep],
) -> FlowPart:
    """Keep verified steps and other paths when just a few landmarks are wrong."""
    issues = _check_section_paths(part, steps)
    if not issues:
        return part
    detail = "\n".join(f"{key} {issue}" for key, issue in issues.items())
    if len(part.scenario_paths) < 8 or len(issues) * 2 > len(part.scenario_paths):
        raise DataDesignValidationError(detail)
    sources = tuple(
        replace(s, content=scope_flow_baseline(s.content, set(issues)), cacheable=False)
        for s in request.sources
        if s.category == "requirement_baseline" and isinstance(s.content, str)
    )
    if (
        len(sources) != 1
        or set(FLOW_SCENARIO_SECTIONS.findall(sources[0].content)) != issues.keys()
    ):
        raise DataDesignValidationError(detail)
    prompt = render_prompt(
        "data_design/generation_messages",
        "flow_path_correction",
        issues=detail,
        steps=json.dumps(
            pack_rows([s.model_dump() for s in steps.values()]), ensure_ascii=False
        ),
        paths=json.dumps(
            [p.model_dump() for p in part.scenario_paths if p.scenario_id in issues]
        ),
    )
    correction = replace(
        request,
        response_schema=PathCorrections,
        system_instruction=load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT),
        messages=(*request.messages, AIMessage("user", prompt)),
        sources=sources,
        recovery=True,
        prompt_version=request.prompt_version + "-paths",
    )
    patch = PathCorrections.model_validate((await provider.generate(correction)).output)
    edits = {p.scenario_id: p for p in patch.scenario_paths}
    if edits.keys() != issues.keys() or len(edits) != len(patch.scenario_paths):
        raise DataDesignValidationError(detail)
    fixed = part.model_copy(
        update={
            "scenario_paths": [edits.get(p.scenario_id, p) for p in part.scenario_paths]
        }
    )
    if _check_section_paths(fixed, steps):
        raise DataDesignValidationError(detail)
    return fixed


class WriteCorrection(StructuredOutput):
    """Add only missing write declarations to one existing step."""

    step_id: str
    record_writes: list[RecordWrite]


class WriteCorrections(StructuredOutput):
    """Bind each corrected write declaration to its original flow step."""

    edits: list[WriteCorrection]


async def _complete_creations(
    provider: AIProvider,
    request: AIRequest,
    part: FlowPart,
    required: dict[str, set[str]],
    inventory: MappingInventory,
    *,
    cached: bool,
) -> FlowPart:
    """Repair omitted declarations without guessing fields or changing routes."""
    targets = {}
    for step in part.steps:
        planned = required.get(step.step_id, set())
        created = {
            write.entity_id
            for write in step.record_writes
            if write.operation == "create"
        }
        if missing := planned - created:
            if cached or any(w.entity_id in missing for w in step.record_writes):
                raise DataDesignValidationError(
                    f"{step.step_id}: reconcile planned creations {sorted(missing)} "
                    "with the step and its existing writes."
                )
            targets[step.step_id] = sorted(missing)
    if not targets:
        return part
    affected = {step.step_id: step for step in part.steps if step.step_id in targets}
    prompt = render_prompt(
        "data_design/generation_messages",
        "missing_creations",
        targets=json.dumps(targets),
        steps=json.dumps([s.model_dump(mode="json") for s in affected.values()]),
        fields=json.dumps(
            {
                entity: inventory.fields[entity]
                for entities in targets.values()
                for entity in entities
            }
        ),
    )
    correction = replace(
        request,
        response_schema=WriteCorrections,
        recovery=True,
        messages=(*request.messages, AIMessage("user", prompt)),
        prompt_version=request.prompt_version + "-writes",
    )
    result = WriteCorrections.model_validate(
        (await provider.generate(correction)).output
    )
    edits = {edit.step_id: edit.record_writes for edit in result.edits}
    if edits.keys() != targets.keys() or len(edits) != len(result.edits):
        raise DataDesignValidationError("Return only the affected write declarations.")
    for key, writes in edits.items():
        if (
            len(writes) != len(targets[key])
            or {w.entity_id for w in writes} != set(targets[key])
            or any(w.operation != "create" for w in writes)
        ):
            raise DataDesignValidationError(
                "Supply each missing creation exactly once."
            )
        affected[key].record_writes.extend(writes)
        for write in writes:
            if write.entity_id not in affected[key].output_ids:
                affected[key].output_ids.append(write.entity_id)
    return part


def _flow_contract(request: AIRequest, *, outline: bool) -> str:
    """Use only the applicable phase of the standard flow instructions."""
    if request.system_instruction != load_agent_prompt(AgentPromptName.DATA_FLOW):
        return request.system_instruction
    return (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt(
            "data_design/generation_messages",
            "outline_contract" if outline else "section_contract",
        )
    )


def _outline_request(planner: AIRequest) -> AIRequest:
    """Use the lighter first pass, keeping the original planner for corrections."""
    instruction = _flow_contract(planner, outline=True)
    if (
        planner.recovery
        or planner.timeout_seconds is not None
        or planner.revision_binding
    ):
        return replace(planner, system_instruction=instruction)
    sources = compact_outline_sources(planner.sources)
    if planner.thinking_level == "high" and instruction != planner.system_instruction:
        # A stalled outline reduces capacity for the entire section-writing wave.
        # A semantic correction still inherits the original high-effort request.
        return replace(
            planner,
            system_instruction=instruction,
            sources=sources,
            thinking_level="medium",
        )
    current = replace(planner, system_instruction=instruction)
    level = "medium" if planner.thinking_level == "high" else planner.thinking_level
    if sources == planner.sources and level == planner.thinking_level:
        return current
    return replace(current, first_frame_retry=FirstFrameRetry(sources, level))


def _compact_flow(request: AIRequest, scenarios: set[str]) -> bool:
    """Limit indexed references to large, fresh workflows with encodable IDs."""
    count = len(scenarios)
    if count <= 32 or request.recovery or request.revision_binding:
        return False
    # A large source set is repeated across section writers even before the
    # case count alone warrants the compact wire format.
    if count < 64 and (
        any(source.category.startswith("prior_") for source in request.sources)
        or payload_components(request)["source_bytes"]
        < gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES
    ):
        return False
    return all(re.fullmatch(r"REQ-[0-9]{3,}-SC-[0-9]{2,}", key) for key in scenarios)


async def _generate_outline(
    provider: AIProvider, planner: AIRequest, scenarios: set[str]
) -> FlowOutline:
    """Use shorter references for the first draft of a large, indexed workflow."""
    current = _outline_request(planner)
    if not _compact_flow(planner, scenarios):
        return FlowOutline.model_validate((await provider.generate(current)).output)
    current = replace(
        current,
        response_schema=CompactFlowOutline,
        prompt_version=current.prompt_version + "-compact-v1",
        messages=(
            *current.messages,
            AIMessage(
                "user",
                render_prompt("data_design/generation_messages", "compact_outline"),
            ),
        ),
    )
    try:
        response = await provider.generate(current)
    except ProviderUnavailableError as error:
        if error.retry_stopped or error.error_code not in {
            "provider_invalid_response",
            "provider_output_truncated",
        }:
            raise
        # The existing outline correction slot uses the canonical wire format.
        # Preserve timeout/cancellation policy and never expose a partial plan.
        raise DataDesignValidationError(
            "Return the plan using the full outline schema."
        ) from error
    return FlowOutline.model_validate(response.output.model_dump())


async def _generate_part(provider: AIProvider, request: AIRequest) -> FlowPart:
    """Use a short, request-local reference for each supplied citation source."""
    sources = tuple(
        dict.fromkeys(
            s.artifact_id for s in request.sources if s.category != "data_flow_design"
        )
    )
    legend = json.dumps(
        {i: str(source) for i, source in enumerate(sources, start=1)},
        separators=(",", ":"),
    )
    response = await provider.generate(
        replace(
            request,
            response_schema=CompactFlowPart,
            prompt_version=request.prompt_version + "-compact-v1",
            messages=(
                *request.messages,
                AIMessage(
                    "user",
                    render_prompt(
                        "data_design/generation_messages",
                        "compact_part",
                        sources=legend,
                    ),
                ),
            ),
        )
    )
    return CompactFlowPart.model_validate(response.output).expand(sources)


async def draft_sections(
    provider: AIProvider,
    request: AIRequest,
    scenarios: set[str],
    storage: ArtifactStorage | None,
    scope: str | None,
    *,
    originals: tuple[AISource, ...] | None = None,
    group_history: list[dict] | None = None,
    approved_sources: tuple[AISource, ...] = (),
    inventory: MappingInventory | None = None,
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
    index = authority_index(approved_sources or request.sources)
    candidates = index.candidates(scenarios)
    plan_prompt = render_prompt("data_design/generation_messages", "flow_outline")
    if candidates:
        plan_prompt += "\n" + render_prompt(
            "data_design/generation_messages",
            "flow_authority",
            evidence=index.evidence(candidates),
        )
    planner = replace(
        request,
        sources=(*map(compact_review_mapping, sources), *rules),
        response_schema=FlowOutline,
        messages=(*request.messages, AIMessage("user", plan_prompt)),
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

    def check_plan(plan: FlowOutline) -> None:
        """Reject unknown write targets before any section starts."""
        _check_authority(plan, candidates)
        for item in plan.creations:
            if inventory is None or item.entity_id not in inventory.fields:
                raise DataDesignValidationError(
                    f"{item.step_id}: use an approved entity for {item.entity_id}."
                )

    outline = None
    try:
        if saved:
            outline = FlowOutline.model_validate(saved.get("pending_routes", saved))
        else:
            outline = await _generate_outline(provider, planner, scenarios)
        check_plan(outline)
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
        check_plan(outline)
        if (
            not candidates
            and len(outline.sections) == 1
            and not outline.write_guards
            and not outline.creations
        ):
            return await draft_graph(provider, request, storage, scope)
        _schedule_siblings(outline, scenarios)
        outline = await _repair_topology(provider, retry, outline, scenarios)
    except ProviderUnavailableError as error:
        if outline is None and error.first_frame_timeout and error.retry_stopped:
            error.message = (
                "The Data Flow planner timed out waiting for an outline. "
                "Retry Data Flow to continue from the approved mapping."
            )
            error.args = (error.message,)
        # Keep a completed planner response if the route editor lost its
        # connection. Every resume must still validate the graph and grants
        # before any writer can run. Never persist an approval here.
        if key and not saved and outline is not None and error.recoverable:
            await _save(
                storage, key, {"pending_routes": outline.model_dump(mode="json")}
            )
        raise
    blocked = [
        check.scenario_id
        for check in outline.authority_checks
        if check.resolution == "conflict"
    ]
    if blocked:
        issue = (
            "Resolve the conflict between approved permissions and the required "
            "actor in Business Requirements before creating Data Flow. Check "
            + ", ".join(blocked[:8])
            + "."
        )
        raise ConflictError(issue)
    steps = {s.step_id: s for s in outline.steps}
    creations: dict[str, set[str]] = {}
    for item in outline.creations:
        creations.setdefault(item.step_id, set()).add(item.entity_id)
    if key and (checked := outline.model_dump(mode="json")) != saved:
        await _save(storage, key, checked)
    # The graph is fixed. Section writers and local path and citation repairs
    # share the design budget, including on a resumed plan.
    request = replace(
        request, thinking_level=gemini_config.GEMINI_DESIGN_THINKING_LEVEL
    )
    evidence_groups = _section_sources(outline, steps, sources)
    compact_parts = _compact_flow(planner, scenarios) and not any(
        s.category.startswith("prior_") for s in request.sources
    )

    async def write(position: int, section: FlowSection) -> tuple[int, FlowPart]:
        """Load or draft one section and verify its assignments and references."""
        owned = set(section.step_ids)
        cases = set(section.scenario_ids)
        case_owners = {key.partition("-SC-")[0] for key in cases}
        related = _section_steps(steps, owned, case_owners)
        owners, evidence = evidence_groups[position]
        # Scope from the approved design before sharing identical mapping fields.
        dependencies = owners | {
            key for step in related for key in step["requirement_ids"]
        }
        dependencies.update(
            entity for step in related for entity in creations.get(step["step_id"], ())
        )
        if not request.recovery and not any(
            source.category.startswith("prior_") for source in request.sources
        ):
            evidence = flow_section_evidence(
                evidence,
                originals or request.sources,
                dependencies,
                references=set(),
            )
            evidence = compact_section_evidence(evidence)
        prompt = render_prompt(
            "data_design/generation_messages",
            "flow_part",
            steps=json.dumps(section.step_ids),
            cases=json.dumps(section.scenario_ids),
            graph=json.dumps(
                pack_rows(related), ensure_ascii=False, separators=(",", ":")
            ),
        )
        if local := index.candidates(cases):
            prompt += "\n" + render_prompt(
                "data_design/generation_messages",
                "flow_section_authority",
                evidence=index.evidence(local),
                comparisons=json.dumps(
                    [
                        row.model_dump()
                        for row in outline.authority_checks
                        if row.scenario_id in local
                    ],
                    separators=(",", ":"),
                ),
            )
        part_request = replace(
            request,
            sources=tuple(
                pack_review_scenarios(compact_review_mapping(s)) for s in evidence
            ),
            response_schema=FlowPart,
            messages=(*request.messages, AIMessage("user", prompt)),
            prompt_version=request.prompt_version + "-part",
        )
        planned = {
            key: sorted(creations[key]) for key in sorted(owned) if key in creations
        }
        if planned:
            part_request = replace(
                part_request,
                messages=(
                    *part_request.messages,
                    AIMessage(
                        "user",
                        render_prompt(
                            "data_design/generation_messages",
                            "flow_planned_creations",
                            planned=json.dumps(planned),
                        ),
                    ),
                ),
            )
        original_request = part_request
        part_request = replace(
            part_request,
            system_instruction=_flow_contract(part_request, outline=False),
        )
        owners = sorted(set(owned) | set(cases))
        receipt = (
            GroupReceipt.for_request(part_request, provider, owners)
            if storage
            else None
        )
        part_key = None
        cached = None
        if storage and scope:
            digest = request_digest(part_request, provider, scope=scope)
            part_key = f"evidence/flow/{digest}.json"
            cached = await read_json(storage, part_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
            if cached is None and original_request != part_request:
                # Revalidate sections saved under the complete Data Flow prompt.
                digest = request_digest(original_request, provider, scope=scope)
                previous_key = f"evidence/flow/{digest}.json"
                cached = await read_json(
                    storage, previous_key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES
                )
        if receipt and cached is None:
            cached = await receipt.load(storage)
        for attempt in range(2):
            try:
                if cached:
                    part = FlowPart.model_validate(cached)
                elif compact_parts and len(owned) > 1 and not attempt:
                    # A source legend pays for itself across a multi-step section.
                    part = await _generate_part(provider, part_request)
                else:
                    part = FlowPart.model_validate(
                        (await provider.generate(part_request)).output
                    )
                if (
                    len(part.steps) != len(owned)
                    or {s.step_id for s in part.steps} != owned
                    or len(part.scenario_paths) != len(cases)
                    or {p.scenario_id for p in part.scenario_paths} != cases
                ):
                    raise DataDesignValidationError(
                        "Return each assigned step and scenario exactly once."
                    )
                if planned and inventory is not None:
                    part = await _complete_creations(
                        provider,
                        part_request,
                        part,
                        creations,
                        inventory,
                        cached=bool(cached),
                    )
                # The flow citation checker needs typed steps with their planned IDs.
                assigned = [
                    DataFlowStep.model_validate(
                        steps[step.step_id].model_dump() | step.model_dump()
                    )
                    for step in part.steps
                ]
                fragment = DataFlowDesign(
                    start_step_id=outline.start_step_id,
                    steps=assigned,
                    unresolved_questions=[],
                )
                DataDesignRenderer.reference_ids(fragment, request.sources)
                if inventory:
                    issues = DataDesignRenderer.flow_access_issues(
                        assigned, inventory.data_ids, set(steps)
                    )
                    if issues:
                        raise DataDesignValidationError("\n".join(issues))
                    inventory.check_required(fragment)
                if not cached and attempt == 0:
                    part = await _repair_paths(provider, request, part, steps)
                elif invalid := _check_section_paths(part, steps):
                    raise DataDesignValidationError(str(invalid))
                if part_key and not cached:
                    await _save(storage, part_key, part.model_dump(mode="json"))
                if receipt and not attempt:
                    if not cached:
                        await receipt.save(
                            storage, part.model_dump(mode="json"), owners
                        )
                    receipt.note(owners, bool(cached), group_history)
                return position, part
            except (ValidationError, ProviderUnavailableError) as error:
                failure = (
                    schema_error(FlowPart, error, None, "section_validation")
                    if isinstance(error, ValidationError)
                    else error
                )
                if failure.retry_stopped or failure.error_code not in {
                    "provider_invalid_response",
                    "provider_output_truncated",
                }:
                    raise
                if attempt:
                    # A section fault cannot justify replaying the entire outline.
                    failure.retry_stopped = True
                    if failure is error:
                        raise
                    raise failure from error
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
                                issue=getattr(failure, "detail", failure.error_code),
                            ),
                        ),
                    ),
                )
        raise AssertionError("Unreachable workflow retry")

    # Start the largest assignments first when writers compete for provider slots.
    dispatch = sorted(
        enumerate(outline.sections),
        key=lambda item: len(item[1].step_ids) + len(item[1].scenario_ids),
        reverse=True,
    )
    completed = await run_independent(
        partial(write, i, section) for i, section in dispatch
    )
    parts = [part for _, part in sorted(completed, key=lambda item: item[0])]
    graph = _merge(outline, parts)
    await _repair_links(provider, request, graph, outline, parts, storage, scope)
    return AIResult(
        graph,
        "parallel-flow",
        request.model,
        0,
        0,
        0,
        hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),
    )
