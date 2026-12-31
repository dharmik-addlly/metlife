"""Generate a shared Data Flow graph and select the workflows that users can open.

Validate paths against approved scenario landmarks and reuse completed selections
when a run resumes or repairs another part of the graph.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import suppress
from dataclasses import replace
from functools import partial
from itertools import batched
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from pydantic import Field, ValidationError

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
    reported_total,
    request_digest,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    compact_review_mapping,
    flow_prompt_sources,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    WorkflowValidationError,
)
from core.v1.services.data_design.schemas import (
    DataFlowBranchReference,
    DataFlowCitation,
    DataFlowDesign,
    DataFlowRevision,
    DataFlowStep,
    DataFlowTransition,
    DataFlowWorkflow,
    FlowGraph,
    FlowTitle,
    FlowViewTarget,
    RecordWrite,
    ScenarioPath,
    ScenarioRun,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.errors import DomainError, ProviderUnavailableError

logger = logging.getLogger(__name__)
# A small baseline fits a single call. Larger ones share the same graph prefix.
INLINE_SCENARIOS = 8
_BATCH_SIZE = 16


class RoutePlanError(WorkflowValidationError):
    """Identify existing scenario plans which cannot reach their results."""

    def __init__(
        self, issues: list[str], *, path_ids: frozenset[str] | None = None
    ) -> None:
        """Retain failing path IDs for a scoped correction."""
        self.path_ids = path_ids or frozenset(
            issue.partition(":")[0] for issue in issues
        )
        super().__init__("\n".join(issues))


class GraphAndRouteError(DataDesignValidationError):
    """Keep named path repairs mandatory while retaining shared graph evidence."""

    def __init__(
        self, graph: DataDesignValidationError, routes: RoutePlanError
    ) -> None:
        """Combine both diagnostics without treating graph text as scenario IDs."""
        self.path_ids = routes.path_ids
        super().__init__(f"{graph.detail}\n{routes.detail}")


class FlowSelection(StructuredOutput):
    """Describe one model-selected path through the numbered graph branches."""

    label: FlowTitle
    entry_step_id: str
    branch_ids: list[int]
    end_step_ids: list[str] | None = Field(default=None, min_length=1)
    handoff_step_ids: list[str] = Field(default_factory=list)


class FlowSelections(StructuredOutput):
    """Collect a batch of selections and any gaps the graph cannot represent."""

    views: list[FlowSelection]
    gaps: list[str]


class FlowStepEdit(StructuredOutput):
    """Change selected fields on one existing step. Lists replace that field."""

    step_id: str
    name: str | None = None
    description: str | None = None
    input_ids: list[str] | None = None
    output_ids: list[str] | None = None
    record_writes: list[RecordWrite] | None = None
    rules: list[str] | None = None
    failure_handling: list[str] | None = None
    transitions: list[DataFlowTransition] | None = None
    requirement_ids: list[str] | None = None
    evidence: list[DataFlowCitation] | None = None


class FlowViewRevision(DataFlowRevision):
    """Update individual named views without replacing the rest of the list."""

    remove_workflow_labels: list[str] = Field(default_factory=list)
    step_edits: list[FlowStepEdit] = Field(default_factory=list)

    def expanded(self, draft: DataFlowDesign) -> list[DataFlowStep]:
        """Resolve sparse updates before checking affected workflow branches."""
        original = {step.step_id: step for step in draft.steps}
        result = list(self.steps)
        for edit in self.step_edits:
            step = original.get(edit.step_id)
            if step is None:
                raise DataDesignValidationError("Edit only existing step IDs.")
            fields = edit.model_dump(exclude_none=True)
            result.append(DataFlowStep.model_validate(step.model_dump() | fields))
        return result


class FlowViewAddition(StructuredOutput):
    """Extend an existing overview using the current graph's branch numbers."""

    label: FlowTitle
    branch_ids: list[int] = Field(min_length=1)
    required_step_ids: list[str]


class FlowViewAdditions(StructuredOutput):
    """Select missing branches without regenerating steps, paths or whole views."""

    views: list[FlowViewAddition] = Field(min_length=1)

    def expand(self, draft: DataFlowDesign) -> FlowViewRevision:
        """Resolve IDs in the unchanged draft and update both sides of each view."""
        targets = {t.label: t for t in draft.required_views}
        named = {v.label: v for v in draft.workflows or () if not v.scenario_ids}
        steps = {s.step_id for s in draft.steps}
        edges = [(s.step_id, e) for s in draft.steps for e in s.transitions]
        changes = FlowViewRevision(
            steps=[], remove_step_ids=[], workflows=[], required_views=[]
        )
        for edit in self.views:
            view = named.pop(edit.label, None)
            target = targets.get(edit.label)
            if (
                view is None
                or target is None
                or not set(edit.required_step_ids) <= steps
            ):
                raise DataDesignValidationError(
                    "Use each existing overview once and only known steps."
                )
            branches = list(view.branches)
            required = list(target.required_branches)
            for number in edit.branch_ids:
                if not 1 <= number <= len(edges):
                    raise DataDesignValidationError(f"Unknown branch ID {number}.")
                source, edge = edges[number - 1]
                ref = DataFlowBranchReference(
                    from_step_id=source, condition=edge.condition
                )
                if ref not in branches:
                    branches.append(ref)
                if source == view.entry_step_id and ref not in required:
                    required.append(ref)
            changes.workflows.append(view.model_copy(update={"branches": branches}))
            changes.required_views.append(
                target.model_copy(
                    update={
                        "required_branches": required,
                        "required_step_ids": list(
                            dict.fromkeys(
                                [*target.required_step_ids, *edit.required_step_ids]
                            )
                        ),
                    }
                )
            )
        return changes


class RoutePlanRevision(FlowViewRevision):
    """Return the corrected landmarks, even when a shared edge was the fix."""

    scenario_paths: list[ScenarioPath] = Field(min_length=1)

    def require_routes(
        self, expected: frozenset[str], *, allow_related: bool = False
    ) -> None:
        """Mixed graph repairs may also update routes affected by a shared edit."""
        ids = [path.scenario_id for path in self.scenario_paths]
        actual = set(ids)
        if (
            len(ids) != len(actual)
            or not expected <= actual
            or (not allow_related and actual != expected)
        ):
            raise DataDesignValidationError(
                f"Return one scenario_paths row for each of {sorted(expected)}."
            )


async def _save(storage: ArtifactStorage | None, key: str | None, value: dict) -> None:
    """Write an optional checkpoint so interrupted selection can resume."""
    if storage and key:
        try:
            await save_json(storage, key, value)
        except DomainError, OSError:
            logger.warning("Could not save a Data Flow checkpoint.")


async def draft_graph(
    provider: AIProvider,
    request: AIRequest,
    storage: ArtifactStorage | None,
    scope: str | None,
) -> AIResult:
    """Do not ask the model to repeat shared paths in the graph response."""
    instruction = request.system_instruction
    if instruction == load_agent_prompt(AgentPromptName.DATA_FLOW):
        instruction = instruction.partition("\n## Select workflow views\n")[0].rstrip()
    graph_request = replace(
        request,
        system_instruction=instruction,
        response_schema=FlowGraph,
        sources=tuple(
            map(compact_review_mapping, flow_prompt_sources(request.sources))
        ),
        messages=(
            *request.messages,
            AIMessage(
                "user", render_prompt("data_design/generation_messages", "flow_graph")
            ),
        ),
    )
    key = None
    if storage and scope:
        key = (
            "evidence/flow/"
            + request_digest(graph_request, provider, scope=scope)
            + ".json"
        )
        saved = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
        if saved:
            try:
                graph = DataFlowDesign.model_validate(saved)
                return AIResult(
                    graph,
                    "saved-draft",
                    request.model,
                    0,
                    0,
                    0,
                    "",
                )
            except ValidationError:
                pass
    try:
        result = await provider.generate(graph_request)
    except ProviderUnavailableError as error:
        if error.error_code != "provider_output_truncated":
            raise
        result = await provider.generate(
            replace(
                graph_request,
                recovery=True,
                # Reasoning and the complete graph share the output ceiling.
                thinking_level="medium"
                if graph_request.thinking_level == "high"
                else graph_request.thinking_level,
                messages=(
                    *graph_request.messages,
                    AIMessage(
                        "user",
                        render_prompt(
                            "data_design/generation_messages", "compact_graph"
                        ),
                    ),
                ),
            )
        )
    graph = (
        result.output.expand()
        if isinstance(result.output, FlowGraph)
        else DataFlowDesign.model_validate(
            result.output.model_dump(exclude={"workflows"})
        )
    )
    await _save(storage, key, graph.model_dump(mode="json", exclude={"workflows"}))
    return replace(result, output=graph)


def _workflow(
    selection: FlowSelection, edges: dict, graph: DataFlowDesign
) -> DataFlowWorkflow:
    """Resolve model-selected edges against this graph, never guess a route."""
    if unknown := set(selection.branch_ids) - edges.keys():
        raise WorkflowValidationError(f"Unknown branch IDs {sorted(unknown)}.")
    branches = [edges[i] for i in selection.branch_ids]
    sources = {source for source, _ in branches}
    ends = {
        selection.entry_step_id,
        *(edge.to_step_id for _, edge in branches),
    } - sources
    if not ends or (
        selection.end_step_ids is not None and ends != set(selection.end_step_ids)
    ):
        raise WorkflowValidationError(
            f"Selected branches end at {sorted(ends)}. "
            "Connect the path to the intended outcomes."
        )
    view = DataFlowWorkflow(
        label=selection.label,
        entry_step_id=selection.entry_step_id,
        branches=[
            DataFlowBranchReference(from_step_id=s, condition=e.condition)
            for s, e in branches
        ],
        handoff_step_ids=selection.handoff_step_ids,
    )
    _validate_view(graph, view)
    return view


def _validate_view(graph: DataFlowDesign, view: DataFlowWorkflow) -> None:
    """Check a selected workflow against the graph and its approved landmarks."""
    # Journey selection operates on runs. Restore the case identity expected
    # by the renderer without including independent runs for other tasks.
    paths: dict[str, ScenarioPath] = {}
    for execution in graph.journey_paths().get(view.label, []):
        key = execution.scenario_id
        if key not in paths:
            paths[key] = execution.model_copy(update={"additional_runs": []})
        else:
            paths[key].additional_runs.append(
                ScenarioRun(
                    trigger_step_id=execution.trigger_step_id,
                    required_step_ids=execution.required_step_ids,
                    result_step_ids=execution.result_step_ids,
                )
            )
    DataDesignRenderer._validate_workflows(
        graph.model_copy(
            update={
                "workflows": [view],
                "non_flow_scenarios": [],
                "required_views": [
                    t for t in graph.required_views if t.label == view.label
                ],
                "scenario_paths": list(paths.values()),
            }
        ),
        set(paths),
    )


def retain_valid_views(graph: DataFlowDesign) -> None:
    """Reuse named workflows whose branches still match the corrected graph."""
    targets = {target.label for target in graph.required_views}
    retained = []
    for view in graph.workflows or ():
        if view.scenario_ids:
            continue
        if view.label in targets:
            try:
                _validate_view(graph, view)
            except WorkflowValidationError:
                continue
        retained.append(view)
    if graph.workflows:
        graph.workflows = retained


def scenario_regions(
    graph: DataFlowDesign,
    *,
    stop_at_menu_entry: bool = False,
) -> Iterator[tuple[ScenarioPath, set[str], set[str]]]:
    """Find possible evidence between trigger and results, without choosing a path."""
    # A broken edge is reported by graph validation. Check the remaining
    # reachable paths in the same pass without following the missing node.
    known = {step.step_id for step in graph.steps}
    outgoing = {
        s.step_id: [e.to_step_id for e in s.transitions if e.to_step_id in known]
        for s in graph.steps
    }
    incoming = {key: [] for key in outgoing}
    menus = {
        s.step_id
        for s in graph.steps
        if s.kind == "router" and not (s.input_ids or s.output_ids or s.record_writes)
    }
    for source, targets in outgoing.items():
        for target in targets:
            incoming[target].append(source)
    for path in graph.scenario_runs():
        exits = set(path.result_step_ids)
        if path.trigger_step_id not in known or not exits <= known:
            yield path, set(), set()
            continue
        forward = DataDesignRenderer._reachable(
            [path.trigger_step_id], outgoing | {key: [] for key in exits}
        )
        entry = path.trigger_step_id
        # In a local review, leaving the menu and returning to the same
        # starting point is a separate action. Preserve declared round trips,
        # every alternative path to an outcome and full graph validation.
        if stop_at_menu_entry and menus:
            required = {entry, *path.required_step_ids}
            # A neutral router represents separate actions. Narrow only a
            # choice explicitly identified by a mandatory next step. Preserve
            # direct exits and never select branches of a decision for review.
            choices = {}
            for menu in required & menus:
                targets = required.intersection(outgoing[menu]) - {entry}
                if len(targets) == 1:
                    choices[menu] = [
                        key for key in outgoing[menu] if key in targets or key in exits
                    ]
            if choices:
                local = DataDesignRenderer._reachable(
                    [entry], outgoing | choices | {key: [] for key in exits}
                )
                if required | exits <= local:
                    forward = local
            if entry in menus or (
                len(outgoing[entry]) == 1 and outgoing[entry][0] in menus
            ):
                direct = DataDesignRenderer._reachable(
                    list(exits), incoming | {entry: []}
                )
                if required <= direct:
                    yield path, forward, direct
                    continue
        yield path, forward, DataDesignRenderer._reachable(list(exits), incoming)


def complete_required_decisions(graph: DataFlowDesign) -> DataFlowDesign:
    """Carry an unavoidable inserted decision into every affected run.

    Only expand A -> B when the sole incoming step of B is a decision
    whose sole incoming step is A. Never select a branch or change an edge.
    """
    incoming = {s.step_id: set() for s in graph.steps}
    decisions = {s.step_id for s in graph.steps if s.kind == "decision"}
    for step in graph.steps:
        for edge in step.transitions:
            incoming.setdefault(edge.to_step_id, set()).add(step.step_id)
    gates = {
        dest: next(iter(parents))
        for dest, parents in incoming.items()
        if len(parents) == 1 and parents <= decisions
    }
    changes = []
    for index, path in enumerate(graph.scenario_paths):
        for run_index, run in enumerate((path, *path.additional_runs)):
            previous = run.trigger_step_id
            if set(run.required_step_ids) & set(run.result_step_ids):
                continue  # Leave invalid overlap to route validation.
            known = {previous, *run.required_step_ids, *run.result_step_ids}
            required = []
            for target in run.required_step_ids + (
                run.result_step_ids if len(run.result_step_ids) == 1 else []
            ):
                gate = gates.get(target)
                if gate and gate not in known and incoming[gate] == {previous}:
                    required.append(gate)
                    known.add(gate)
                if target not in run.result_step_ids:
                    required.append(target)
                previous = target
            if len(required) > len(run.required_step_ids):
                changes.append((index, run_index, required))
    if not changes:
        return graph
    updated = graph.model_copy(deep=True)
    for index, run_index, required in changes:
        path = updated.scenario_paths[index]
        run = path.additional_runs[run_index - 1] if run_index else path
        run.required_step_ids = required
    return updated


def check_route_plan(graph: DataFlowDesign, scenario_ids: set[str]) -> None:
    """Validate route landmarks before spending calls on individual paths."""
    if not graph.steps:
        return
    included = scenario_ids - {s.scenario_id for s in graph.non_flow_scenarios}
    planned = {p.scenario_id for p in graph.scenario_paths}
    invalid = []
    if not graph.required_views:
        invalid.append(
            "Declare required_views for the evidenced journeys and operations."
        )
    if included != planned:
        invalid.append(
            f"Correct scenario_paths. Missing {sorted(included - planned)}. "
            f"Unexpected {sorted(planned - included)}."
        )
    requirements = {step.step_id: step.requirement_ids for step in graph.steps}
    for path, visible, reaches_result in scenario_regions(graph):
        trigger = path.trigger_step_id
        results = set(path.result_step_ids)
        required = {trigger, *path.required_step_ids}
        if missing := (required | results) - requirements.keys():
            invalid.append(
                f"{path.scenario_id}: references unknown steps {sorted(missing)}."
            )
            continue
        # Views stop at their result steps. Traversing through one to reach
        # another would give the selector an impossible set of exits.
        if overlap := required & results:
            invalid.append(
                f"{path.scenario_id}: {sorted(overlap)} cannot be both "
                "intermediate steps and exits."
            )
        if missing := (required | results) - visible:
            invalid.append(
                f"{path.scenario_id}: {trigger} cannot reach {sorted(missing)} "
                f"when stopping at {sorted(results)}. "
                "Move intermediate steps to required_step_ids."
            )
        if stranded := required - reaches_result:
            invalid.append(
                f"{path.scenario_id}: {sorted(stranded)} cannot reach any result."
            )
        owner = path.scenario_id.partition("-SC-")[0]
        if not any(owner in requirements[k] for k in visible & reaches_result):
            invalid.append(f"{path.scenario_id}: cite {owner} on its path.")
    if invalid:
        if all(issue.partition(":")[0] in planned for issue in invalid):
            raise RoutePlanError(invalid)
        raise WorkflowValidationError("\n".join(invalid))


def _include_alternatives(graph: DataFlowDesign) -> None:
    """Expose missed branches once, without inventing paths or extending handoffs."""
    views = [v for v in graph.workflows or () if not v.scenario_ids]
    shown = {(b.from_step_id, b.condition) for v in views for b in v.branches}
    terminals = {s.step_id for s in graph.steps if not s.transitions}
    destinations = {
        (s.step_id, e.condition): e.to_step_id
        for s in graph.steps
        for e in s.transitions
    }
    # Prefer the narrowest view already showing this choice and destination.
    # Never introduce a new continuing step or change a handoff into a choice.
    for view in sorted(views, key=lambda v: len(v.branches)):
        sources = {b.from_step_id for b in view.branches}
        visible = {
            destinations.get((b.from_step_id, b.condition)) for b in view.branches
        }
        additions = [
            DataFlowBranchReference(from_step_id=key, condition=label)
            for (key, label), dest in destinations.items()
            if key in sources
            and (key, label) not in shown
            and (dest in visible or dest in terminals)
        ]
        if not additions:
            continue
        updated = view.model_copy(update={"branches": [*view.branches, *additions]})
        try:
            _validate_view(graph, updated)
        except WorkflowValidationError:
            continue
        view.branches = updated.branches
        shown.update((b.from_step_id, b.condition) for b in additions)


def _explicit_view(
    graph: DataFlowDesign, target: FlowViewTarget, steps: dict[str, DataFlowStep]
) -> DataFlowWorkflow | None:
    """Reuse a complete, rooted branch selection with no implied handoffs."""
    required = set(target.required_step_ids)
    if not target.required_branches or not required <= steps.keys():
        return None
    selected = {(b.from_step_id, b.condition) for b in target.required_branches}
    edges = [
        (step_id, edge.to_step_id)
        for step_id in required
        for edge in steps[step_id].transitions
        if (step_id, edge.condition) in selected
    ]
    sources = {source for source, _ in edges}
    ends = {dest for _, dest in edges}
    roots = sources - ends
    if (
        len(roots) != 1
        or sources | ends != required
        or not ends - sources
        or any(steps[key].transitions for key in ends - sources)
    ):
        return None
    view = DataFlowWorkflow(
        label=target.label,
        entry_step_id=next(iter(roots)),
        branches=target.required_branches.copy(),
    )
    try:
        _validate_view(graph, view)
    except WorkflowValidationError:
        return None
    return view


def _closed_view(
    graph: DataFlowDesign,
    target: FlowViewTarget,
    paths: list[ScenarioPath],
    steps: dict[str, DataFlowStep],
) -> DataFlowWorkflow | None:
    """Materialize an explicitly anchored journey only if all choices stay local."""
    if explicit := _explicit_view(graph, target, steps):
        return explicit
    triggers = {p.trigger_step_id for p in paths}
    if target.kind != "journey" or not target.required_branches or len(triggers) != 1:
        return None
    entry = next(iter(triggers))
    included = set(target.required_step_ids)
    for path in paths:
        included.update(path.required_step_ids)
        included.update(path.result_step_ids)
    if not included <= steps.keys() or entry not in included:
        return None
    branches = []
    for step_id in sorted(included):
        step = steps[step_id]
        if step.kind == "router":
            return None
        for edge in step.transitions:
            if edge.to_step_id not in included:
                return None
            branches.append(
                DataFlowBranchReference(from_step_id=step_id, condition=edge.condition)
            )
    if not branches or not any(not steps[s].transitions for s in included):
        return None
    view = DataFlowWorkflow(label=target.label, entry_step_id=entry, branches=branches)
    try:
        _validate_view(graph, view)
    except WorkflowValidationError:
        return None
    return view


def _router_view(
    graph: DataFlowDesign,
    target: FlowViewTarget,
    steps: dict[str, DataFlowStep],
    shown: set[tuple[str, str]],
) -> DataFlowWorkflow | None:
    """Follow explicit entry choices. Never guess a handoff or hide an unseen exit."""
    if not graph.start_step_id:
        return None
    router = steps.get(graph.start_step_id)
    if not router or router.kind != "router":
        return None
    entries = {
        b.condition
        for b in target.required_branches
        if b.from_step_id == router.step_id
    }
    included = set(target.required_step_ids) - {router.step_id}
    if (
        not entries
        or not included <= steps.keys()
        or not any(not steps[key].transitions for key in included)
    ):
        return None
    branches = []
    for key in [router.step_id, *sorted(included)]:
        for edge in steps[key].transitions:
            if key == router.step_id and edge.condition not in entries:
                continue
            if edge.to_step_id not in included:
                if (
                    key != router.step_id
                    and edge.to_step_id in steps
                    and (key, edge.condition) in shown
                ):
                    continue
                return None
            branches.append(
                DataFlowBranchReference(from_step_id=key, condition=edge.condition)
            )
    view = DataFlowWorkflow(
        label=target.label, entry_step_id=router.step_id, branches=branches
    )
    try:
        _validate_view(graph, view)
    except WorkflowValidationError:
        return None
    return view


def _router_regions(
    router: DataFlowStep, steps: dict[str, DataFlowStep]
) -> dict[str, set[str]]:
    """Find steps reachable from each entry without returning to the menu."""
    outgoing = {
        key: [e.to_step_id for e in step.transitions] for key, step in steps.items()
    }
    if any(dest not in outgoing for row in outgoing.values() for dest in row):
        return {}
    regions = {
        e.condition: DataDesignRenderer._reachable([e.to_step_id], outgoing)
        for e in router.transitions
    }
    if len(regions) != len(router.transitions) or any(
        router.step_id in r for r in regions.values()
    ):
        return {}
    return regions


def complete_router_journey(graph: DataFlowDesign) -> DataFlowDesign:
    """Bind only menu choices that every route to a required landmark needs."""
    missing = [
        v
        for v in graph.required_views
        if v.kind == "journey" and not v.required_branches
    ]
    if graph.workflows or len(missing) != 1:
        return graph
    target = missing[0]
    steps = {step.step_id: step for step in graph.steps}
    router = steps.get(graph.start_step_id)
    if (
        not router
        or router.kind != "router"
        or router.step_id not in target.required_step_ids
        or len(steps) != len(graph.steps)
    ):
        return graph
    regions = _router_regions(router, steps)
    required = set(target.required_step_ids) - {router.step_id}
    counts = Counter(key for nodes in regions.values() for key in nodes & required)
    # A shared landmark alone cannot justify picking one entry over another.
    # It may already be covered by an entry forced by a different landmark.
    forced = [
        label
        for label, nodes in regions.items()
        if any(counts[key] == 1 for key in nodes & required)
    ]
    if not forced or not required <= set().union(*(regions[key] for key in forced)):
        return graph
    branches = [
        DataFlowBranchReference(from_step_id=router.step_id, condition=label)
        for label in forced
    ]
    views = [
        v.model_copy(update={"required_branches": branches}) if v is target else v
        for v in graph.required_views
    ]
    if DataDesignRenderer.ambiguous_journeys(views):
        return graph
    return graph.model_copy(update={"required_views": views})


def _project_router_views(graph: DataFlowDesign) -> list[DataFlowWorkflow] | None:
    """Project complete router branches when each entry has a declared owner."""
    steps = {step.step_id: step for step in graph.steps}
    router = steps.get(graph.start_step_id)
    if not router or router.kind != "router" or len(graph.required_views) < 2:
        return None
    if any(v.scenario_ids for v in graph.workflows or ()):
        return None
    regions = _router_regions(router, steps)
    if not regions:
        return None
    entries = {
        target.label: {
            b.condition
            for b in target.required_branches
            if b.from_step_id == router.step_id
        }
        for target in graph.required_views
    }
    if (
        not all(entries.values())
        or set().union(*entries.values()) != regions.keys()
        or sum(map(len, entries.values())) != len(regions)
    ):
        return None
    views = []
    for target in graph.required_views:
        selected = entries[target.label]
        visible = set().union(*(regions[key] for key in selected))
        # A shared landing or denial may require another entry. Add one
        # only when the missing landmark has a unique supplying branch.
        for step_id in target.required_step_ids:
            if step_id == router.step_id or step_id in visible:
                continue
            choices = [key for key, nodes in regions.items() if step_id in nodes]
            if len(choices) > 1:
                # A shared terminal can be reached from multiple journeys. Use
                # the unique smallest complete addition, never an arbitrary tie.
                if steps[step_id].transitions:
                    return None
                smallest = min(len(regions[key] - visible) for key in choices)
                choices = [
                    key for key in choices if len(regions[key] - visible) == smallest
                ]
            if len(choices) != 1:
                return None
            selected.add(choices[0])
            visible.update(regions[choices[0]])
        branches = [
            DataFlowBranchReference(from_step_id=step.step_id, condition=edge.condition)
            for step in graph.steps
            for edge in step.transitions
            if step.step_id in visible
            or (step.step_id == router.step_id and edge.condition in selected)
        ]
        view = DataFlowWorkflow(
            label=target.label, entry_step_id=router.step_id, branches=branches
        )
        try:
            _validate_view(graph, view)
        except WorkflowValidationError:
            return None
        views.append(view)
    if {b.from_step_id for v in views for b in v.branches} != {
        key for key, step in steps.items() if step.transitions
    }:
        return None
    return views


def _numbered_graph(
    graph: DataFlowDesign,
) -> tuple[
    AISource, dict[int, tuple[str, DataFlowTransition]], dict[tuple[str, str], int]
]:
    """Index each transition once for compact path requests and exact validation."""
    edges = {}
    branch_ids = {}
    index = []
    for step in graph.steps:
        row = step.model_dump(
            include={
                "step_id",
                "kind",
                "actor",
                "name",
                "description",
                "requirement_ids",
            },
            exclude_none=True,
        )
        if step.rules:
            row["rules"] = step.rules
        if step.failure_handling:
            row["failure_handling"] = step.failure_handling
        # Agent and gate IDs can appear only in evidence locators.
        row["locators"] = [item.locator for item in step.evidence]
        row["branches"] = {}
        for edge in step.transitions:
            number = len(edges) + 1
            edges[number] = (step.step_id, edge)
            branch_ids[step.step_id, edge.condition] = number
            row["branches"][number] = [edge.condition, edge.to_step_id]
        index.append(row)
    content = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    source = AISource(
        uuid5(NAMESPACE_URL, content),
        "flow-graph.json",
        "flow_graph",
        "application/json",
        content,
    )
    return source, edges, branch_ids


def _selection_targets(
    keys: tuple[str, ...],
    plans: dict[str, FlowViewTarget],
    branch_ids: dict[tuple[str, str], int],
    journeys: dict[str, list[ScenarioPath]],
    corrections: dict[str, list[str]] | None,
) -> list[dict]:
    """Represent each journey once while preserving every scenario owner."""
    targets = [plans[k].model_dump(exclude={"required_branches"}) for k in keys]
    # A selection-only repair can have the same graph and endpoints.
    # Bind review feedback to the affected request and its cache key.
    for key, target in zip(keys, targets, strict=True):
        required = plans[key].required_branches
        refs = [branch_ids.get((b.from_step_id, b.condition)) for b in required]
        if None in refs:
            # Never discard an unresolved landmark or invent its replacement.
            target["required_branches"] = [b.model_dump() for b in required]
        elif refs:
            target["required_branch_ids"] = refs
        if key in journeys:
            # Include each distinct route once, without another copy of the stories.
            grouped = {}
            for path in journeys[key]:
                shape = (
                    path.trigger_step_id,
                    tuple(path.required_step_ids),
                    tuple(path.result_step_ids),
                )
                grouped.setdefault(shape, set()).add(path.scenario_id)
            target["routes"] = [
                (*shape, sorted(ids)) for shape, ids in sorted(grouped.items())
            ]
        if corrections and key in corrections:
            target["review_corrections"] = corrections[key]
    return targets


def _selection_baseline(
    source: AISource,
    keys: tuple[str, ...],
    journeys: dict[str, list[ScenarioPath]],
    feedback: str,
) -> AISource:
    """Scope a selector retry only for fully identified journey groups."""
    source = replace(source, cacheable=False)
    if not isinstance(source.content, str) or not all(journeys.get(k) for k in keys):
        return source
    owners = {path.scenario_id for k in keys for path in journeys[k]}
    if not set(re.findall(r"\bREQ-\d+-SC-\d+\b", feedback)) <= owners:
        return source
    # Keep every story, rule and shared gate. Only omit unrelated case bodies.
    scoped = FLOW_SCENARIO_SECTIONS.sub(
        lambda match: match[0] if match[1] in owners else "", source.content
    )
    if set(FLOW_SCENARIO_SECTIONS.findall(scoped)) != owners:
        return source
    return replace(source, content=scoped)


async def select_views(
    provider: AIProvider,
    request: AIRequest,
    result: AIResult[DataFlowDesign],
    progress: ProgressReporter | None,
    storage: ArtifactStorage | None,
    scope: str | None,
    rejected: dict[str, str] | None = None,
    corrections: dict[str, list[str]] | None = None,
    *,
    on_selection: Callable[[asyncio.Semaphore | None], None] | None = None,
) -> AIResult:
    """Keep valid paths across patches and review the final merged design."""
    graph = result.output
    started = perf_counter()
    if rejected is None:
        rejected = {}
    if not graph.steps:
        return result
    if not corrections and not graph.workflows:
        projected = _project_router_views(graph)
        if projected:
            graph.workflows = projected
            return replace(
                result,
                response_hash=hashlib.sha256(
                    graph.model_dump_json().encode()
                ).hexdigest(),
            )
    named = {v.label: v for v in graph.workflows or () if not v.scenario_ids}
    existing_count = len(named)
    plans = {v.label: v for v in graph.required_views}
    journeys = graph.journey_paths()
    steps = {s.step_id: s for s in graph.steps}
    for label, target in plans.items():
        if label in named or label in (corrections or {}):
            continue
        if view := _closed_view(graph, target, journeys.get(label, []), steps):
            named[label] = view
    # First resolve self-contained views. A second pass can reuse exits already
    # covered in another workflow, independent of the requested display order.
    for shared in (False, True):
        shown = (
            {
                (b.from_step_id, b.condition)
                for view in named.values()
                for b in view.branches
            }
            if shared
            else set()
        )
        if shared and not shown:
            break
        for label, target in plans.items():
            if label in named or label in (corrections or {}):
                continue
            if view := _router_view(graph, target, steps, shown):
                named[label] = view
    groups = list(
        batched((k for k in plans if k not in named), _BATCH_SIZE, strict=False)
    )
    if not groups:
        if len(named) != existing_count:
            graph.workflows = [named[k] for k in dict.fromkeys([*plans, *named])]
        _include_alternatives(graph)
        return replace(
            result,
            response_hash=hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),
        )

    source, edges, branch_ids = _numbered_graph(graph)
    instructions = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + render_prompt("data_design/generation_messages", "select_flow_views")
    )
    # Leave two slots for independent state and permission checks, including
    # when a truncated selection has to split into smaller concurrent calls.
    width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    if on_selection:
        width = min(width, getattr(provider, "concurrency_limit", width))
        if width < 4:
            on_selection = None
    limit = asyncio.Semaphore(width - 2 if on_selection else width)
    # Scenario batches may borrow unused selector slots. Split selectors regain
    # capacity as each check completes.
    spare = limit if len(groups) < width - 2 else None
    calls = []
    validated = 0
    failed = 0

    async def group(
        keys: tuple[str, ...],
        issues: list[str],
        feedback: str = "",
        attempt: int = 0,
    ) -> list[DataFlowWorkflow]:
        """Select and validate a batch, retrying only the missing paths."""
        targets = _selection_targets(keys, plans, branch_ids, journeys, corrections)
        # Selection projects an existing graph. The separate semantic review
        # checks it against the approved stories. Restore those stories for
        # ambiguous landmarks, retries and reviewer-directed changes.
        sources = (source,)
        if feedback or any(
            "review_corrections" in t or "required_branches" in t for t in targets
        ):
            sources += tuple(
                _selection_baseline(s, keys, {} if corrections else journeys, feedback)
                for s in request.sources
                if s.category == "requirement_baseline"
            )
        current = replace(
            request,
            system_instruction=instructions,
            sources=sources,
            response_schema=FlowSelections,
            thinking_level=(
                gemini_config.GEMINI_FLOW_ARCHITECTURE_THINKING_LEVEL
                if feedback or attempt > 0
                else gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            ),
            prompt_version=request.prompt_version + "-views-v4",
            messages=(
                *request.messages,
                AIMessage(
                    "user",
                    render_prompt(
                        "data_design/generation_messages",
                        "flow_view_request",
                        targets=json.dumps(
                            targets, ensure_ascii=False, separators=(",", ":")
                        ),
                        feedback=feedback,
                    ),
                ),
            ),
            recovery=attempt > 0 or request.recovery,
        )
        digest = request_digest(current, provider, scope=scope)
        if digest in rejected:
            issues.append(rejected[digest])
            return []
        key = None
        output = None
        if storage and scope:
            key = f"evidence/flow/{digest}.json"
            saved = await read_json(storage, key, DEFAULT_MAX_ARTIFACT_SIZE_BYTES)
            if saved == {"split": True} and len(keys) > 1:
                return await split_group(keys, issues, attempt)
            if saved:
                with suppress(ValidationError):
                    output = FlowSelections.model_validate(saved)
        cache_hit = output is not None
        if output is None:
            try:
                async with limit:
                    if on_selection:
                        on_selection(spare)
                    reply = await provider.generate(current)
                calls.append(reply)
                output = reply.output
            except ProviderUnavailableError as error:
                if error.error_code not in {
                    "provider_output_truncated",
                    "provider_invalid_response",
                }:
                    raise
                detail = (
                    error.detail
                    if isinstance(error, StructuredResponseError)
                    else "Use integer branch IDs and exact step IDs."
                )
                if len(keys) > 1 and error.error_code == "provider_output_truncated":
                    # Persist the split decision, never a passing verdict.
                    await _save(storage, key, {"split": True})
                    return await split_group(keys, issues, attempt)
                rejected[digest] = f"{keys}: {detail}"
                if attempt < 2 and detail != feedback:
                    return await group(keys, issues, detail, attempt + 1)
                issues.append(f"{keys}: {detail}")
                return []

        counts = Counter(v.label for v in output.views)
        problems = []
        valid = {}
        for item in output.views:
            case = item.label
            if case not in keys or counts[case] != 1:
                continue
            try:
                valid[case] = _workflow(item, edges, graph)
            except WorkflowValidationError as error:
                problems.append(f"{case}: {error.detail}")
        missing = tuple(k for k in keys if k not in valid)
        if missing:
            problems.append(f"Missing or invalid paths: {list(missing)}.")
        if output.gaps:
            rejected[digest] = "\n".join(output.gaps)
            issues.extend(output.gaps)
            issues.extend(problems)
            # A selectable partial view can still be missing a required outcome.
            # Never carry the disputed view forward as a successful selection.
            if not missing:
                named_gaps = set(re.findall(r"\bREQ-\d+-SC-\d+\b", rejected[digest]))
                affected = {
                    label
                    for label in keys
                    if any(p.scenario_id in named_gaps for p in journeys.get(label, ()))
                }
                for label in affected or keys:
                    valid.pop(label, None)
        elif missing:
            detail = "\n".join(problems)
            # A partial batch is a checkpoint only. Revalidate the selections
            # on resume and retry the same missing subset with its feedback.
            if valid and key and not cache_hit:
                await _save(storage, key, output.model_dump(mode="json"))
            if attempt >= 2 or (detail == feedback and missing == keys):
                rejected[digest] = detail
                issues.append(detail)
            else:
                repaired = await group(missing, issues, detail, attempt + 1)
                return [*valid.values(), *repaired]
        elif key and not cache_hit:
            await _save(storage, key, output.model_dump(mode="json"))
        return list(valid.values())

    async def split_group(
        keys: tuple[str, ...], issues: list[str], attempt: int
    ) -> list[DataFlowWorkflow]:
        """Retry smaller requests under the same provider limit and keep plan order."""
        detail = "Use integer branch IDs and exact step IDs."
        half = len(keys) // 2
        halves = (keys[:half], keys[half:])
        findings = ([], [])
        results = await asyncio.gather(
            *(
                group(part, notes, detail, attempt)
                for part, notes in zip(halves, findings, strict=True)
            ),
            return_exceptions=True,
        )
        selected = []
        for paths, notes in zip(results, findings, strict=True):
            if isinstance(paths, BaseException):
                raise paths from None
            selected.extend(paths)
            issues.extend(notes)
        return selected

    async def run(keys: tuple[str, ...]) -> tuple[list[DataFlowWorkflow], list[str]]:
        """Report group progress and return its paths and unresolved issues."""
        nonlocal validated, failed
        problems = []
        batch = await group(keys, problems)
        if problems:
            failed += 1
        else:
            validated += 1
        message = f"Validated {validated} of {len(groups)} workflow groups"
        if failed:
            message += f". {failed} need correction"
        report_progress(
            progress,
            stage="data_flow",
            step="selecting_paths",
            message=message,
            chunks_completed=validated,
            chunks_total=len(groups),
        )
        return batch, problems

    results = await run_independent(partial(run, keys) for keys in groups)
    issues = []
    for batch, problems in results:
        issues.extend(problems)
        named.update((view.label, view) for view in batch)
    graph.workflows = [named[k] for k in dict.fromkeys([*plans, *named]) if k in named]
    if issues:
        # Only a failed journey can nominate its own plans. An operation,
        # unrelated ID or free-form graph issue must not widen a route patch.
        assigned = {
            path.scenario_id
            for label, paths in journeys.items()
            if label not in named
            for path in paths
        }
        detail = "\n".join(issues)
        mentioned = frozenset(re.findall(r"\bREQ-\d+-SC-\d+\b", detail))
        if mentioned and mentioned <= assigned:
            raise RoutePlanError(issues, path_ids=mentioned)
        raise WorkflowValidationError(detail)
    _include_alternatives(graph)
    return replace(
        result,
        input_token_count=reported_total(r.input_token_count for r in (result, *calls)),
        output_token_count=reported_total(
            r.output_token_count for r in (result, *calls)
        ),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in (result, *calls)
        ),
        latency_ms=result.latency_ms + round(1000 * (perf_counter() - started)),
        response_hash=hashlib.sha256(graph.model_dump_json().encode()).hexdigest(),
    )
