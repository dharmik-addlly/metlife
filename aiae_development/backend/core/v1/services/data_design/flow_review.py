"""Review the full Data Flow design and its scenario paths against approved evidence.

Keep validated scenario verdicts for unchanged routes and require a consistency
review of the complete graph before returning a result.
"""

import hashlib
import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from functools import partial
from time import perf_counter

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    request_digest,
    source_identity,
)
from core.v1.services.agents.runtime.evidence_scope import repair_sources
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    COVERAGE_ID,
    ArtifactQualityReview,
    QualityReviewError,
    ReviewFieldIndex,
    ReviewFinding,
    candidate_pointer,
    review_artifact,
)
from core.v1.services.agents.runtime.recovery import progress as repair_progress
from core.v1.services.data_design.complexity import routine_flow
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    compact_review_mapping,
    flow_mapping_evidence,
    flow_prompt_sources,
    flow_table_prompt,
    indexed_flow_prompt,
    scope_flow_baseline,
)
from core.v1.services.data_design.flow_views import (
    INLINE_SCENARIOS,
    GraphAndRouteError,
    RoutePlanError,
    scenario_regions,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    WorkflowValidationError,
)
from core.v1.services.data_design.schemas import DataFlowDesign, DataFlowStep
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json


class ScenarioReviewError(QualityReviewError):
    """Scenario checks blocked this draft without a known global defect."""


def required_route_ids(graph: DataFlowDesign, error: Exception) -> frozenset[str]:
    """Require a complete plan patch only when every owner is unambiguous."""
    if isinstance(error, (RoutePlanError, GraphAndRouteError)):
        return error.path_ids
    if not isinstance(error, QualityReviewError):
        return frozenset()
    findings = error.review.findings
    known = {path.scenario_id for path in graph.scenario_paths}
    if not isinstance(error, ScenarioReviewError):
        # A shared defect can accompany explicit route omissions. A numbered
        # position alone may refer to a review excerpt, never the full graph.
        required = set()
        for row in findings:
            if (
                row.item_key not in known
                or row.severity == "minor"
                or row.confidence == "low"
            ):
                continue
            if row.location.strip("/").split("/")[:2] == [
                "scenario_paths",
                row.item_key,
            ]:
                required.add(row.item_key)
        return frozenset(required)
    if not any("scenario_paths" in row.location for row in findings):
        return frozenset()
    # Review locations may use positions local to a batch. Only trust stable IDs.
    if any(row.item_key not in known for row in findings):
        return frozenset()
    return frozenset(row.item_key for row in findings if row.item_key)


_BATCH_SIZE = 16
LARGE_FLOW_EDIT_STEPS = 48


def _scenario_groups(pending: list[str]) -> Iterator[set[str]]:
    """Keep sibling cases together without adding calls or exceeding the limit."""
    start = 0
    while start < len(pending):
        end = min(start + _BATCH_SIZE, len(pending))
        if end < len(pending):
            # Shift a split back only as far as later batches have spare slots.
            spare = (end - len(pending)) % _BATCH_SIZE
            for i in range(end, end - spare - 1, -1):
                if (
                    pending[i - 1].partition("-SC-")[0]
                    != pending[i].partition("-SC-")[0]
                ):
                    end = i
                    break
        yield set(pending[start:end])
        start = end


def _route_groups(
    pending: list[str], groups: list[set[str]], routes: dict[str, set[str]]
) -> list[set[str]]:
    """Co-locate similar paths only if no step or parent needs more copies."""
    if len(groups) < 2:
        return groups
    owners = {key: key.partition("-SC-")[0] for key in pending}
    shared = {}
    for key, owner in owners.items():
        shared.setdefault(owner, set()).update(routes.get(key, ()))
    order = {owner: sorted(steps) for owner, steps in shared.items()}
    # Keep each story together, then cluster paths within oversized stories.
    ordered = sorted(
        pending,
        key=lambda k: (order[owners[k]], owners[k], sorted(routes.get(k, ()))),
    )
    clustered = list(_scenario_groups(ordered))

    def copies(batches: list[set[str]]) -> Counter[str]:
        """Count how often each story and graph step appears across batches."""
        counts = Counter()
        for batch in batches:
            counts.update({owners[k] for k in batch})
            counts.update({step for k in batch for step in routes.get(k, ())})
        return counts

    return clustered if copies(clustered) < copies(groups) else groups


def _step_at(graph: DataFlowDesign, location: str) -> DataFlowStep | None:
    """Resolve an explicit step or field, never a step mentioned only in prose."""
    path = candidate_pointer(location, "DataFlowDesign")
    match = re.fullmatch(
        r"(?:/steps/([0-9]{1,6})|(STEP-[0-9]{3}))"
        r"(?:/([a-z_]+)(?:/([0-9]{1,6})(?:/([a-z_]+))?)?)?",
        path,
    )
    if not match:
        return None
    index, key, field, subscript, member = match.groups()
    if index is not None:
        if int(index) >= len(graph.steps):
            return None
        step = graph.steps[int(index)]
    else:
        step = next((s for s in graph.steps if s.step_id == key), None)
    if not step or (field and field not in DataFlowStep.model_fields):
        return None
    if subscript is not None:
        values = getattr(step, field)
        if not isinstance(values, list) or int(subscript) >= len(values):
            return None
        if member and member not in getattr(
            type(values[int(subscript)]), "model_fields", {}
        ):
            return None
    return step


def _explicit_findings(review: ArtifactQualityReview) -> list[ReviewFinding]:
    """The repair payload already includes the rejected checks verbatim."""
    inferred = {
        (row.candidate_location, row.explanation, row.evidence, row.coverage_correction)
        for row in review.coverage
        if row.status != "covered"
    }
    inferred.update(
        (
            row.candidate_location,
            row.explanation,
            row.pending_decision,
            row.decision_correction,
        )
        for row in review.decision_checks
        if row.status != "consistent"
    )
    return [
        f
        for f in review.findings
        if (f.location, f.issue, f.evidence, f.correction) not in inferred
    ]


def _unassigned_locations(
    graph: DataFlowDesign, review: ArtifactQualityReview
) -> list[str] | None:
    """Bind generated coverage findings only to exact, current step references."""
    locations = []
    fields = None
    for finding in review.findings:
        if finding.item_key:
            continue
        if finding.location != "ref":
            locations.append(finding.location)
            continue
        matches = [
            row
            for row in review.coverage
            if row.status != "covered"
            and row.candidate_location == finding.location
            and row.explanation == finding.issue
            and row.evidence == finding.evidence
            and row.coverage_correction == finding.correction
        ]
        if len(matches) != 1:
            return None
        row = matches[0]
        subject = COVERAGE_ID.match(row.evidence)
        if not subject or not row.candidate_reference:
            return None
        fields = fields or flow_fields(graph, for_prompt=False)
        pointer = fields.references.get(row.candidate_reference)
        if not pointer or pointer not in fields.eligible.get(subject[1], ()):
            return None
        locations.append(pointer)
    return locations


def _repair_owners(
    graph: DataFlowDesign, review: ArtifactQualityReview, owners: set[str]
) -> set[str]:
    """A saved decision can be localized only to a concrete, owned step."""
    affected = set()
    locations = _unassigned_locations(graph, review)
    if locations is None:
        return set()
    checks = [c for c in review.decision_checks if c.status != "consistent"]
    for location in [
        *(c.candidate_location for c in checks),
        *locations,
    ]:
        # One decision may be enforced in several steps. Only scope the
        # repair when every location resolves to an owned field.
        for pointer in location.split(","):
            step = _step_at(graph, pointer.strip())
            if not step or not step.requirement_ids:
                return set()
            affected.update(step.requirement_ids)
    for finding in review.findings:
        if finding.item_key:
            affected.add(finding.item_key.partition("-SC-")[0])
    return affected if affected <= owners else set()


def _parent_repair(
    graph: DataFlowDesign,
    sources: tuple[AISource, ...],
    review: ArtifactQualityReview,
    baseline: AISource,
) -> tuple[set[str], tuple[AISource, ...]]:
    """Keep shared evidence and all cases belonging to affected requirements."""
    owners = set(re.findall(r"^## (REQ-\d+)\b", baseline.content, re.M))
    findings = review.findings
    affected = _repair_owners(graph, review, owners)
    if not findings or not affected:
        return set(), sources
    detail = " ".join(
        [
            *(f.model_dump_json() for f in findings),
            *(
                c.model_dump_json()
                for c in review.decision_checks
                if c.status != "consistent"
            ),
            *(c.model_dump_json() for c in review.coverage if c.status != "covered"),
        ]
    )
    affected.update(re.findall(r"\bREQ-\d+\b", detail))
    touched = set(re.findall(r"\bSTEP-\d+\b", detail))
    for index in re.findall(r"/steps/([0-9]{1,6})\b", detail):
        if int(index) >= len(graph.steps):
            return set(), sources
        touched.add(graph.steps[int(index)].step_id)
    if not touched.issubset(step.step_id for step in graph.steps):
        return set(), sources
    for step in graph.steps:
        if step.step_id in touched:
            affected.update(step.requirement_ids)
    if not affected or not affected <= owners:
        return set(), sources
    keys = {
        k
        for k in re.findall(r"^### (REQ-\d+-SC-\d+)\b", baseline.content, re.M)
        if k.partition("-SC-")[0] in affected
    }
    keys.update(k for k, steps, _ in _routes(graph) if steps & touched)
    # An unknown source dependency keeps every original document. Even a
    # bounded correction must pass a final review against all approved inputs.
    wanted = {ref for f in findings for ref in f.repair_source_ids or ()}
    if (
        all(f.repair_source_ids is not None for f in findings)
        and all(c.status == "covered" for c in review.coverage)
        and all(c.status == "consistent" for c in review.decision_checks)
    ):
        sources = repair_sources(sources, wanted)
    return keys, tuple(
        replace(
            s,
            content=FLOW_SCENARIO_SECTIONS.sub(
                lambda m: m[0] if m[1] in keys else "", s.content
            ),
            cacheable=False,
        )
        if s is baseline
        else s
        for s in sources
    )


def _permission_sections(sources: tuple[AISource, ...]) -> tuple[AISource, ...]:
    """Keep each approved grant with the qualifiers and denials in its section."""
    result = []
    for source in sources:
        if source.category != "context_package" or not isinstance(source.content, str):
            continue
        sections = re.split(r"(?m)(?=^## )", source.content)
        text = "".join(
            section
            for section in sections
            if re.search(r"(?m)^- \*\*[^*\n]+:\*\* Permission · ", section)
        )
        if text:
            result.append(replace(source, content=text, cacheable=False))
    return tuple(result)


def flow_repair_context(
    graph: DataFlowDesign,
    sources: tuple[AISource, ...],
    error: Exception,
) -> tuple[DataFlowDesign, tuple[AISource, ...]]:
    """Scope a correction only when its approved cases are identifiable."""
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if len(baselines) != 1 or not isinstance(baselines[0].content, str):
        return graph, sources
    source = baselines[0]
    local_scenario = isinstance(error, ScenarioReviewError) and all(
        f.item_key
        and "-SC-" in f.item_key
        and set(f.repair_source_ids or ()) <= {str(source.artifact_id)}
        for f in error.review.findings
    )
    if isinstance(error, WorkflowValidationError) or local_scenario:
        detail = (
            error.repair_detail
            if isinstance(error, ScenarioReviewError)
            else error.detail
        )
        keys = set(re.findall(r"\bREQ-\d+-SC-\d+\b", detail))
        if isinstance(error, ScenarioReviewError) and (
            any(row.item_key not in keys for row in error.review.findings)
            or any(row.status != "consistent" for row in error.review.decision_checks)
        ):
            return graph, sources
        scoped = scope_flow_baseline(source.content, keys)
        if (
            not keys
            or set(re.findall(r"^### (REQ-\d+-SC-\d+)\b", scoped, re.M)) != keys
        ):
            return graph, sources
        repair_sources = (replace(source, content=scoped, cacheable=False),)
        if local_scenario:
            repair_sources += _permission_sections(sources)
    elif isinstance(error, QualityReviewError):
        keys, repair_sources = _parent_repair(graph, sources, error.review, source)
        if not keys:
            return graph, sources
        if keys >= {p.scenario_id for p in graph.scenario_paths}:
            # A shared fix can still omit explicitly unnecessary documents.
            return graph, repair_sources if len(repair_sources) < len(
                sources
            ) else sources
    else:
        return graph, sources
    # Keep the graph intact so repairs can connect paths across owners, use
    # existing step IDs and see the consequences of changing a shared branch.
    excerpt = graph.model_copy(
        update={
            "workflows": [
                v
                for v in graph.workflows or ()
                if not v.scenario_ids or keys.intersection(v.scenario_ids)
            ],
            "scenario_paths": [
                p for p in graph.scenario_paths if p.scenario_id in keys
            ],
        }
    )
    return excerpt, repair_sources


def _outline_steps(
    candidate: DataFlowDesign,
    graph: DataFlowDesign,
    detail: str,
    *,
    reachable: set[str] | None = None,
) -> set[str]:
    """Show unrelated steps only by identity and routing in a local patch."""
    if candidate is graph:
        return set()
    keys = {p.scenario_id for p in candidate.scenario_paths}
    selected = (
        reachable.copy()
        if reachable is not None
        else {step for key, route, _ in _routes(graph) if key in keys for step in route}
    )
    selected.update(re.findall(r"\bSTEP-\d+\b", detail))
    for index in re.findall(r"/steps/([0-9]{1,6})\b", detail):
        if int(index) >= len(graph.steps):
            return set()
        selected.add(graph.steps[int(index)].step_id)
    if not selected or not selected.issubset(s.step_id for s in graph.steps):
        return set()
    # Preserve both sides of dependencies, including shortcuts into a guard.
    nearby = selected.copy()
    for step in graph.steps:
        for edge in step.transitions:
            if step.step_id in selected or edge.to_step_id in selected:
                nearby.update((step.step_id, edge.to_step_id))
    return {step.step_id for step in graph.steps} - nearby


def flow_patch_prompt(
    candidate: DataFlowDesign, read_only: set[str], *, route_plan: bool = False
) -> str:
    """Keep positions and branch IDs stable for citations in the correction."""
    text = candidate.prompt_json()
    if not read_only:
        # Use the same ordered tables as large reviews. Leave source UUIDs
        # literal for edits.
        return (
            flow_table_prompt(text)
            if len(candidate.steps) >= LARGE_FLOW_EDIT_STEPS
            else text
        )
    data = json.loads(text)
    fields = (
        "description",
        "rules",
        "failure_handling",
        "evidence",
        "actor",
        "input_ids",
        "output_ids",
        "record_writes",
    )
    if route_plan:
        # Preserve every condition, destination, branch number and view.
        # Nulls in locked rows are omissions, never proposed field values.
        for step in data["steps"]:
            step["read_only"] = step["step_id"] in read_only
            if step["read_only"]:
                step.update(dict.fromkeys(fields))
        return flow_table_prompt(
            json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        )
    for step in data["steps"]:
        if step["step_id"] in read_only:
            for key in fields:
                step.pop(key, None)
            step["read_only"] = True
    # Preserve original branch numbers and positional citations. Keep the
    # topology of unrelated steps without resending their descriptions.
    if len(read_only) > 16:
        for step in data["steps"]:
            if step["step_id"] in read_only:
                step.pop("requirement_ids", None)
                for edge in step["transitions"]:
                    if edge["to_step_id"] in read_only and "branch_id" in edge:
                        edge.pop("condition", None)
        if "branch_key" in data:
            touched = {
                edge["branch_id"]
                for step in data["steps"]
                for edge in step["transitions"]
                if step["step_id"] not in read_only
                or edge["to_step_id"] not in read_only
            }
            data["workflows"] = [
                view
                for view in data["workflows"]
                if touched.intersection(view["branch_ids"])
            ]
            labels = {v["label"] for v in data["workflows"]}
            data["required_views"] = [
                view for view in data["required_views"] if view["label"] in labels
            ]
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _routine_batch(graph: DataFlowDesign, batch: DataFlowDesign) -> bool:
    """Reserve deeper reasoning for complex paths and shared gate operations."""
    if not routine_flow(batch):
        return False
    selected = {step.step_id for step in batch.steps}
    critical = {
        v.label
        for v in graph.required_views
        if v.kind in {"agents", "approvals", "recovery"}
    }
    for view in graph.required_views:
        if view.label in critical and selected.intersection(view.required_step_ids):
            return False
    return not any(
        view.label in critical
        and (
            view.entry_step_id in selected
            or selected.intersection(view.handoff_step_ids)
            or any(edge.from_step_id in selected for edge in view.branches)
        )
        for view in graph.workflows or ()
    )


def _remaining_defects(graph: DataFlowDesign, review: ArtifactQualityReview) -> int:
    """Measure progress without counting rejected checks again as findings."""
    findings = {
        (f.item_key, *defect_key(graph, f))
        for f in _explicit_findings(review)
        if f.severity != "minor" and f.confidence != "low"
    }
    return max(
        len(findings),
        sum(c.status != "covered" for c in review.coverage),
        sum(c.status != "consistent" for c in review.decision_checks),
    )


class FlowRepairBudget:
    """Use the reserved final edit for a bounded, improving correction only."""

    def __init__(self) -> None:
        """Start a draft with no prior defect count or reserved retry."""
        self.read_only: set[str] = set()
        self.previous_count: int | None = None
        self.previous_defects: set[str] | None = None
        self.allow_last = False
        self.routine = False

    def validation_context(
        self,
        graph: DataFlowDesign,
        sources: tuple[AISource, ...],
        error: Exception,
    ) -> tuple[DataFlowDesign, tuple[AISource, ...]]:
        """Keep the entire reachable continuation when a declared exit is wrong."""
        candidate, evidence = flow_repair_context(graph, sources, error)
        if (
            isinstance(error, RoutePlanError)
            and candidate is not graph
            and len(graph.steps) >= LARGE_FLOW_EDIT_STEPS
            and error.path_ids == {p.scenario_id for p in candidate.scenario_paths}
        ):
            paths = list(candidate.scenario_runs())
            owners = {p.scenario_id.partition("-SC-")[0] for p in paths}
            outgoing = {
                s.step_id: [e.to_step_id for e in s.transitions] for s in graph.steps
            }
            required = {
                key
                for p in paths
                for key in (p.trigger_step_id, *p.required_step_ids, *p.result_step_ids)
            }
            if (
                required <= outgoing.keys()
                and len(outgoing) == len(graph.steps)
                and all(
                    dest in outgoing for edges in outgoing.values() for dest in edges
                )
            ):
                related = DataDesignRenderer._reachable(
                    [p.trigger_step_id for p in paths], outgoing
                )
                related.update(
                    s.step_id
                    for s in graph.steps
                    if owners.intersection(s.requirement_ids)
                )
                # Keep existing locks if an invalid patch is retried. Only
                # applying a validated revision clears them.
                self.read_only.update(
                    _outline_steps(
                        candidate, graph, error.detail, reachable=required | related
                    )
                )
        return candidate, evidence

    def plan(
        self,
        graph: DataFlowDesign,
        sources: tuple[AISource, ...],
        error: QualityReviewError,
        originals: tuple[AISource, ...] = (),
    ) -> tuple[DataFlowDesign, tuple[AISource, ...]]:
        """Select repair evidence and assess whether progress warrants a final edit."""
        candidate, evidence = flow_repair_context(graph, sources, error)
        detail = flow_repair_detail(error)
        self.read_only = _outline_steps(candidate, graph, detail)
        if self.read_only:
            dependencies = set(re.findall(r"\b(?:REQ|ENT|SRC|MAP)-\d+\b", detail))
            for step in graph.steps:
                if step.step_id not in self.read_only:
                    dependencies.update(
                        step.requirement_ids, step.input_ids, step.output_ids
                    )
            dependencies.update(
                p.scenario_id.partition("-SC-")[0] for p in candidate.scenario_paths
            )
            evidence = flow_mapping_evidence(evidence, originals, dependencies)
        local = candidate is not graph
        review = error.review
        count = _remaining_defects(graph, review)
        defects = (
            {f"coverage/{c.evidence}" for c in review.coverage if c.status != "covered"}
            | {
                f"decision/{d.pending_decision}"
                for d in review.decision_checks
                if d.status != "consistent"
            }
            | {
                f"finding/{f.item_key}/{defect_key(graph, f)}"
                for f in _explicit_findings(review)
                if f.severity != "minor" and f.confidence != "low"
            }
        )
        trend = repair_progress(self.previous_defects, defects)
        self.previous_defects = defects
        improving = (
            self.previous_count is not None
            and 0 < count < self.previous_count
            and trend != "regressed"
        )
        self.previous_count = count
        bounded = 0 < count <= 8 and all(
            f.severity != "blocker" for f in review.findings
        )
        owners = {key for step in graph.steps for key in step.requirement_ids}
        targets = _repair_owners(graph, review, owners)
        self.allow_last = bounded and (
            (local and isinstance(error, ScenarioReviewError) and trend == "first")
            or (improving and 0 < len(targets) <= 3)
        )
        self.routine = (
            local
            and bounded
            and isinstance(error, ScenarioReviewError)
            and len(candidate.scenario_paths) <= INLINE_SCENARIOS
            and _routine_batch(
                graph,
                _excerpt(graph, {p.scenario_id for p in candidate.scenario_paths})[0],
            )
        )
        return candidate, evidence


def _shared_groups(graph: DataFlowDesign) -> list[list[str]]:
    """Group scenarios that share the same entry and selected branches."""
    groups = {}
    for view in graph.workflows or ():
        if view.scenario_ids:
            key = (
                view.entry_step_id,
                frozenset(
                    (edge.from_step_id, edge.condition) for edge in view.branches
                ),
            )
            groups.setdefault(key, []).extend(view.scenario_ids)
    return [sorted(ids) for ids in groups.values() if len(ids) > 1]


def shared_route_focus(graph: DataFlowDesign) -> str:
    """Ask the reviewer to distinguish valid reuse from missing business paths."""
    shared = _shared_groups(graph)
    if not shared:
        return ""
    return "\n\n" + render_prompt(
        "data_design/generation_messages",
        "shared_flow_routes",
        groups=json.dumps(sorted(shared)),
    )


def _routes(
    graph: DataFlowDesign,
) -> Iterator[tuple[str, set[str], set[tuple[str, str]]]]:
    """Limit review evidence to the shared graph between trigger and outcomes."""
    if not any(v.scenario_ids for v in graph.workflows or ()):
        steps_by_id = {s.step_id: s for s in graph.steps}
        routes: dict[str, tuple[set[str], set[tuple[str, str]]]] = {}
        for path, forward, backward in scenario_regions(graph, stop_at_menu_entry=True):
            steps = forward & backward
            branches = {
                (key, edge.condition)
                for key in steps - set(path.result_step_ids)
                for edge in steps_by_id[key].transitions
                if edge.to_step_id in steps
            }
            # Combine only after finding each run's directed region. A cross
            # link between two runs is not evidence for either one.
            nodes, edges = routes.setdefault(path.scenario_id, (set(), set()))
            nodes.update(steps)
            edges.update(branches)
        for key, (nodes, edges) in routes.items():
            yield key, nodes, edges
        return
    # Older artifacts supplied a specific branch selection for each case.
    destinations = {
        (s.step_id, t.condition): t.to_step_id
        for s in graph.steps
        for t in s.transitions
    }
    for view in graph.workflows or ():
        if view.scenario_ids:
            branches = {(b.from_step_id, b.condition) for b in view.branches}
            steps = {view.entry_step_id, *(destinations[b] for b in branches)}
            for key in view.scenario_ids:
                yield key, steps, branches


def _step_digest(step: DataFlowStep, *, behavior_only: bool = False) -> str:
    """Hash the evidence itself. Eligibility for each owner is checked separately."""
    excluded = {"requirement_ids"}
    if behavior_only:
        excluded.update({"evidence", "name"})
    # A menu redirect affects the old and new destinations through incoming
    # edges. Preserve every condition and its order on all sibling paths.
    if behavior_only and step.kind == "router":
        body = step.model_dump_json(exclude=excluded | {"transitions"})
        body += json.dumps([edge.condition for edge in step.transitions])
    else:
        body = step.model_dump_json(exclude=excluded)
    return hashlib.sha256(body.encode()).hexdigest()


def flow_fields(
    graph: DataFlowDesign, *, for_prompt: bool = True, scenario: bool = False
) -> ReviewFieldIndex:
    """Use stable step identity and content, never a guessed array offset."""
    refs = {}
    eligible = {}
    fields = {}
    for i, step in enumerate(graph.steps):
        digest = _step_digest(step, behavior_only=scenario)[:10]
        paths = {"description": None}
        for name in ("rules", "failure_handling"):
            paths.update({f"{name}/{j}": None for j in range(len(getattr(step, name)))})
        paths.update(
            {
                f"transitions/{j}/condition": edge.condition
                for j, edge in enumerate(step.transitions)
            }
        )
        fields[step.step_id] = {}
        for suffix, condition in paths.items():
            pointer = f"/steps/{i}/{suffix}"
            refs[f"{step.step_id}/{suffix}@{digest}"] = pointer
            fields[step.step_id][pointer] = condition
            for key in step.requirement_ids:
                eligible.setdefault(key, set()).add(pointer)
    for case, steps, branches in _routes(graph):
        owner = eligible.get(case.partition("-SC-")[0], set())
        eligible[case] = {
            path
            for step in steps
            for path, condition in fields[step].items()
            if path in owner and (condition is None or (step, condition) in branches)
        }
    for name, items in (
        ("non_flow_scenarios", graph.non_flow_scenarios),
        ("non_data_requirements", graph.non_data_requirements),
    ):
        for i, item in enumerate(items):
            key = (
                item.scenario_id
                if name == "non_flow_scenarios"
                else item.requirement_id
            )
            path = f"/{name}/{i}/reason"
            digest = hashlib.sha256(item.reason.encode()).hexdigest()[:10]
            refs[f"{key}/reason@{digest}"] = path
            eligible[key] = {path}
    return ReviewFieldIndex(refs, eligible, graph.prompt_json() if for_prompt else None)


def _scenario_fields(
    excerpt: DataFlowDesign, *, tables: bool = False
) -> ReviewFieldIndex:
    """Keep source citations in the independent graph review."""
    if excerpt.workflows:
        return flow_fields(excerpt)
    content = excerpt.model_dump_json(exclude={"steps": {"__all__": {"evidence"}}})
    return replace(
        flow_fields(excerpt, for_prompt=False, scenario=True),
        prompt_content=flow_table_prompt(content) if tables else content,
    )


def _route_index(graph: DataFlowDesign) -> dict[str, set[str]]:
    """Traverse the graph once for all excerpts in a review."""
    routes = {}
    for case, steps, _ in _routes(graph):
        routes.setdefault(case, set()).update(steps)
    return routes


def _excerpt(
    graph: DataFlowDesign, keys: set[str], routes: dict[str, set[str]] | None = None
) -> tuple[DataFlowDesign, dict[str, str]]:
    """Keep selected paths and map their local citations to the complete graph."""
    if routes is None:
        routes = _route_index(graph)
    selected = {step for case in keys for step in routes.get(case, ())}
    owners = {key.partition("-SC-")[0] for key in keys}
    # Keep the canonical step contents, including alternative edges. Only the
    # branches present in each view can establish its visible behavior.
    updates = {"required_views": [], "start_step_id": None}
    pointers = {}
    for name, include in (
        ("steps", lambda row: row.step_id in selected),
        ("workflows", lambda row: keys.intersection(row.scenario_ids)),
        ("scenario_paths", lambda row: row.scenario_id in keys),
        ("non_flow_scenarios", lambda row: row.scenario_id in keys),
        ("non_data_requirements", lambda row: row.requirement_id in owners),
    ):
        rows = []
        for i, item in enumerate(getattr(graph, name) or ()):
            if include(item):
                pointers[f"/{name}/{len(rows)}"] = f"/{name}/{i}"
                rows.append(item)
        updates[name] = rows
    return graph.model_copy(update=updates), pointers


def _restore_locations(review: ArtifactQualityReview, pointers: dict[str, str]) -> None:
    """Never give the repair agent a batch-local position in the full graph."""

    def restore(location: str) -> str:
        """Translate an excerpt citation into the original graph location."""
        return re.sub(
            r"^/[^/]+/\d+(?=/|$)",
            lambda m: pointers.get(m[0], m[0]),
            candidate_pointer(location, "DataFlowDesign"),
        )

    for check in [*review.coverage, *review.decision_checks]:
        check.candidate_location = restore(check.candidate_location)
    for finding in review.findings:
        finding.location = restore(finding.location)


def defect_key(graph: DataFlowDesign, finding: ReviewFinding) -> tuple[str, str]:
    """Compare the same business issue across reordered steps and views."""
    location = candidate_pointer(finding.location, "DataFlowDesign")
    if match := re.match(r"^/(steps|workflows|scenario_paths)/(\d+)\b", location):
        rows = getattr(graph, match[1]) or []
        if int(match[2]) < len(rows):
            row = rows[int(match[2])]
            if match[1] == "steps":
                location = row.step_id
            elif match[1] == "workflows":
                location = next(iter(row.scenario_ids), row.label)
            else:
                location = row.scenario_id
    return location, " ".join(finding.issue.casefold().split()).rstrip(".")


def flow_repair_detail(error: QualityReviewError) -> str:
    """Present one fix per repeated instruction, keeping each supporting report."""
    raw = error.repair_detail
    detail = json.loads(raw)
    detail["findings"] = [
        f.model_dump(mode="json") for f in _explicit_findings(error.review)
    ]
    groups = {}
    for finding in detail["findings"]:
        key = tuple(finding[k].strip() for k in ("issue", "correction"))
        groups.setdefault(key, []).append(finding)
    if len(groups) == len(error.review.findings):
        return raw
    detail["findings"] = [
        rows[0]
        if len(rows) == 1
        else {
            "issue": rows[0]["issue"],
            "correction": rows[0]["correction"],
            "reports": [
                {k: v for k, v in row.items() if k not in ("issue", "correction")}
                for row in rows
            ],
        }
        for rows in groups.values()
    ]
    return json.dumps(detail, ensure_ascii=False, separators=(",", ":"))


def _checksum(snapshot: dict) -> str:
    """Reject incomplete or modified checkpoints before reusing any verdict."""
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()


def _case_signatures(
    graph: DataFlowDesign, cases: set[str], *, legacy: bool = False
) -> dict[str, str]:
    """Bind each verdict to its route, plan, shared steps and exclusion evidence."""
    # Step IDs and contents identify the route. Rebind positions on reuse.
    # A new entry into an existing route may bypass a prerequisite even when
    # every step between the original trigger and result is unchanged.
    incoming = {step.step_id: [] for step in graph.steps}
    for step in graph.steps:
        for edge in step.transitions:
            incoming[edge.to_step_id].append((step.step_id, edge.condition))
    # A new owner on a shared step changes that owner's evidence, but does
    # not change another case's behavior. The full review still sees all IDs.
    owners = {step.step_id: set(step.requirement_ids) for step in graph.steps}
    # The scenario reviewer never sees source locators on modern paths.
    # The independent consistency check still validates every citation.
    behavior_only = not legacy and not any(
        v.scenario_ids for v in graph.workflows or ()
    )
    steps = {
        step.step_id: (
            _step_digest(step, behavior_only=behavior_only),
            sorted(incoming[step.step_id]),
        )
        for step in graph.steps
    }
    plans = {p.scenario_id: p.model_dump_json() for p in graph.scenario_paths}
    views = {
        k: v.model_dump_json(exclude={"branches"})
        for v in graph.workflows or ()
        for k in v.scenario_ids
    }
    peers = {k: group for group in _shared_groups(graph) for k in group}
    routes = {
        k: (
            sorted((steps[s], k.partition("-SC-")[0] in owners[s]) for s in selected),
            sorted(branches),
        )
        for k, selected, branches in _routes(graph)
    }
    excluded = {
        e.scenario_id: (i, e.reason) for i, e in enumerate(graph.non_flow_scenarios)
    }
    return {
        k: hashlib.sha256(
            json.dumps(
                (
                    plans.get(k),
                    views.get(k),
                    routes.get(k),
                    excluded.get(k),
                    peers.get(k),
                )
            ).encode()
        ).hexdigest()
        for k in cases
        if k in excluded or k in routes
    }


def _checkpoint_reviews(
    graph: DataFlowDesign,
    previous: list[ArtifactQualityReview],
    groups: list[set[str]],
    results: list[AIResult[ArtifactQualityReview] | QualityReviewError],
    cases: set[str],
) -> dict | None:
    """Quarantine ambiguous batches without losing independent verdicts."""
    audits = previous.copy()
    owners = {k.partition("-SC-")[0] for k in cases}
    retry = set()
    for group, result in zip(groups, results, strict=True):
        review = (
            result.review if isinstance(result, QualityReviewError) else result.output
        )
        unassigned = isinstance(result, QualityReviewError) and any(
            f.item_key not in cases and f.item_key not in owners
            for f in review.findings
        )
        if unassigned or any(c.status != "consistent" for c in review.decision_checks):
            retry.update(group)
            # A shared finding may explicitly name affected cases outside its batch.
            retry.update(re.findall(r"\bREQ-\d+-SC-\d+\b", review.model_dump_json()))
            for f in review.findings:
                if f.item_key in owners:
                    retry.update(
                        k for k in cases if k.partition("-SC-")[0] == f.item_key
                    )
            continue
        audits.append(review)
    if not audits:
        return None
    merged = _merge_reviews(graph, audits)
    if retry:
        merged.coverage = [
            row
            for row in merged.coverage
            if not ((match := COVERAGE_ID.match(row.evidence)) and match[1] in retry)
        ]
    return merged.model_dump(mode="json") if merged.coverage else None


def _passed_cases(
    saved: dict,
    signatures: dict[str, str],
    fields: ReviewFieldIndex,
    step_ids: list[str],
) -> tuple[set[str], ArtifactQualityReview | None]:
    """Reuse all the evidence for a case or none of it, including multi-row verdicts."""
    try:
        prior = ArtifactQualityReview.model_validate(saved["review"])
        previous = saved["signatures"]
        if not isinstance(previous, dict):
            return set(), None
    except KeyError, ValidationError:
        return set(), None
    if any(c.status != "consistent" for c in prior.decision_checks):
        return set(), None
    old_ids = saved.get("step_ids")
    if not isinstance(old_ids, list) or not all(isinstance(k, str) for k in old_ids):
        return set(), None
    if old_ids != step_ids:
        pointers = {key: f"/steps/{i}" for i, key in enumerate(step_ids)}
        _restore_locations(
            prior,
            {
                f"/steps/{i}": pointers.get(key, "/removed")
                for i, key in enumerate(old_ids)
            },
        )
        # The independent global pass will refresh cross-case decision checks.
        prior.decision_checks = []
    current = {k for k, digest in signatures.items() if previous.get(k) == digest}
    for finding in prior.findings:
        if finding.item_key not in signatures:
            # A batch may report a defect against its parent requirement.
            affected = {
                k for k in signatures if k.partition("-SC-")[0] == finding.item_key
            }
            if not affected:
                # Only nonblocking notes from a passing batch can be unassigned.
                if finding.severity == "minor" or finding.confidence == "low":
                    continue
                return set(), None
            current.difference_update(affected)
        if finding.severity != "minor" or finding.location.startswith("/"):
            # A single issue may name more than one affected scenario.
            current.difference_update(
                re.findall(r"\bREQ-\d+-SC-\d+\b", finding.model_dump_json())
            )
            current.discard(finding.item_key)
    rows = {}
    for row in prior.coverage:
        subject = COVERAGE_ID.match(row.evidence)
        if not subject or (key := subject[1]) not in signatures:
            return set(), None
        if (
            row.status != "covered"
            or not row.candidate_quote
            or row.candidate_location not in fields.eligible.get(key, ())
            or (
                row.candidate_reference
                and fields.references.get(row.candidate_reference)
                != row.candidate_location
            )
        ):
            current.discard(key)
        rows.setdefault(key, []).append(row)
    current.intersection_update(rows)
    if not current:
        return set(), None
    # Batch decision checks may span multiple routes. After a patch the independent
    # full-design pass checks those decisions against the new graph.
    return current, ArtifactQualityReview(
        coverage=[row for k, checks in rows.items() if k in current for row in checks],
        decision_checks=prior.decision_checks if current == signatures.keys() else [],
        findings=[f for f in prior.findings if f.item_key in current],
    )


def _merge_reviews(
    graph: DataFlowDesign, reviews: list[ArtifactQualityReview]
) -> ArtifactQualityReview:
    """Collect coverage and decisions while deduplicating identical findings."""
    findings = {}
    for review in reviews:
        for finding in review.findings:
            # Preserve distinct evidence and remedies at shared steps.
            key = (
                finding.item_key,
                defect_key(graph, finding),
                finding.location,
                finding.evidence,
                finding.correction,
                finding.severity,
                finding.confidence,
                None
                if finding.repair_source_ids is None
                else tuple(finding.repair_source_ids),
            )
            findings.setdefault(key, finding)
    return ArtifactQualityReview(
        coverage=[row for review in reviews for row in review.coverage],
        decision_checks=[row for review in reviews for row in review.decision_checks],
        findings=list(findings.values()),
    )


async def review_flow(
    provider: AIProvider,
    request: AIRequest,
    graph: DataFlowDesign,
    *,
    required_coverage_ids: set[str],
    focus: str,
    storage: ArtifactStorage | None,
    progress: ProgressReporter | None = None,
    retrying: bool = False,
    **options: bool,
) -> AIResult:
    """Require a full evidence pass before accepting any draft."""
    started = perf_counter()
    write_contract = (
        render_prompt("data_design/generation_messages", "flow_write_contract") + "\n\n"
    )
    cases = {k for k in required_coverage_ids if "-SC-" in k}
    baselines = [
        s
        for s in request.sources
        if s.category == "requirement_baseline" and isinstance(s.content, str)
    ]
    baseline = baselines[0].content if len(baselines) == 1 else ""
    headings = re.findall(r"^### (REQ-\d+-SC-\d+)\b", baseline, re.M)
    if not cases or len(headings) != len(cases) or set(headings) != cases:
        # An unfamiliar baseline must still get the original complete review.
        return await review_artifact(
            provider,
            request,
            graph,
            focus=write_contract + focus,
            required_coverage_ids=required_coverage_ids,
            field_index=flow_fields(graph),
            storage=storage,
            **options,
        )

    completed = 0
    permissions = _permission_sections(request.sources)
    instructions = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + write_contract
        + render_prompt("data_design/generation_messages", "flow_scenario_review")
    )

    # The case batches own the scenario plans and external classifications.
    # The full review sees the actual graph and selectable branches.
    consistency_focus = render_prompt(
        "data_design/generation_messages", "flow_consistency_review"
    )
    consistency_sources = flow_prompt_sources(
        tuple(
            replace(source, content=FLOW_SCENARIO_SECTIONS.sub("", baseline))
            if source is baselines[0]
            else source
            for source in request.sources
        )
    )
    consistency_graph = graph.model_copy(
        update={"scenario_paths": [], "non_flow_scenarios": []}
    )
    split_checks = len(cases) > 32 and len(required_coverage_ids - cases) > 1
    # A long graph can have few scenarios. Pack the same evidence without
    # changing the number or scope of independent reviews.
    pack_tables = split_checks or len(graph.steps) > _BATCH_SIZE
    dimensions_by_name = {}
    if pack_tables:
        consistency_sources = tuple(map(compact_review_mapping, consistency_sources))
    if split_checks:
        consistency_focus = render_prompt(
            "data_design/generation_messages", "flow_links_review"
        )
        dimensions_by_name = {
            "permissions": render_prompt(
                "data_design/generation_messages", "flow_permission_review"
            ),
            "state": render_prompt(
                "data_design/generation_messages", "flow_state_review"
            ),
        }
    consistency_focus = write_contract + consistency_focus
    dimensions_by_name = {
        name: write_contract + text for name, text in dimensions_by_name.items()
    }
    consistency_request = replace(request, sources=consistency_sources)
    defer_global = False
    local_retry = False
    previously_passed: set[str] = set()
    shared_id = None
    reused = set()
    retained = None
    checkpoint = None
    signatures = {}
    step_ids = [s.step_id for s in graph.steps]
    draft_id = None
    if storage is not None and options.get("require_candidate_quotes"):
        # Permission changes invalidate case verdicts even when the scenario
        # wording and graph have not changed.
        scope = request_digest(
            replace(request, sources=(baselines[0], *permissions)),
            provider,
            contract="flow-scenarios-v9",
            scenario_thinking=gemini_config.GEMINI_THINKING_LEVEL,
            model=gemini_config.GEMINI_REVIEW_MODEL,
            thinking=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            instruction=instructions,
            options=options,
            ids=sorted(required_coverage_ids),
            review_schema=ArtifactQualityReview.model_json_schema(),
            shared=graph.model_dump(
                mode="json",
                exclude={
                    "steps",
                    "scenario_paths",
                    "non_flow_scenarios",
                    "workflows",
                    "required_views",
                },
            ),
        )
        checkpoint = f"review-cache/flow-{scope}.json"
        signatures = _case_signatures(graph, cases)
        saved = await read_json(storage, checkpoint, 5_000_000)
        if saved and saved.pop("checksum", None) != _checksum(saved):
            saved = None
        draft_id = request_digest(
            request,
            provider,
            focus=consistency_focus,
            dimensions=dimensions_by_name,
            mapping=[
                source_identity(s)
                for s in consistency_sources
                if s.category == "data_mapping_feasibility"
            ],
            graph=graph.model_dump(mode="json"),
        )
        if saved and saved.get("failed_draft") == draft_id:
            # Resume the pending correction directly after interruption.
            try:
                failure = ArtifactQualityReview.model_validate(saved["failure"])
            except KeyError, ValidationError:
                saved = None
            else:
                error = (
                    QualityReviewError
                    if saved.get("global_failed")
                    else ScenarioReviewError
                )
                raise error(failure)
        shared = graph.model_copy(
            update={
                "scenario_paths": [],
                "workflows": [v for v in graph.workflows or () if not v.scenario_ids],
            }
        )
        shared_id = hashlib.sha256(shared.model_dump_json().encode()).hexdigest()
        if saved:
            retrying = retrying or bool(saved.get("failed_draft"))
            reused, retained = _passed_cases(
                saved,
                signatures
                if saved.get("behavior_signatures")
                else _case_signatures(graph, cases, legacy=True),
                flow_fields(
                    graph,
                    for_prompt=False,
                    scenario=bool(saved.get("scenario_references"))
                    and not any(w.scenario_ids for w in graph.workflows or ()),
                ),
                step_ids,
            )
            # Recheck a failed global verdict alongside route fixes so that
            # both sets of defects can be addressed in the same next edit.
            previously_passed = set(saved.get("passed_batches", ()))
            pending_count = len(cases - reused)
            # A partial repair can change the shared graph. Check its new
            # behavior alongside the affected paths when all jobs fit, so
            # global defects reach the same repair without delaying paths.
            path_slots = (
                gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
                - 1
                - len(dimensions_by_name)
            )
            overlap = (
                bool(reused)
                and saved.get("shared_id") not in (None, shared_id)
                and pending_count <= path_slots * _BATCH_SIZE
            )
            defer_global = saved.get("global_failed") is False and (
                (
                    saved.get("failed_batch_count", 0) > 1
                    and pending_count > _BATCH_SIZE
                    and not overlap
                )
                or (
                    saved.get("shared_id") == shared_id and 0 < len(reused) < len(cases)
                )
            )
            local_retry = (
                bool(reused)
                and len(cases - reused) <= INLINE_SCENARIOS
                and saved.get("local_failure") is True
            )
            completed = len(reused)
            if completed:
                report_progress(
                    progress,
                    stage="data_flow",
                    step="reviewing_scenarios",
                    message=f"Reused {completed} unchanged scenario reviews",
                    chunks_completed=completed,
                    chunks_total=len(cases),
                )

    async def audit(
        review_request: AIRequest,
        candidate: DataFlowDesign,
        keys: set[str],
        field_index: ReviewFieldIndex,
        **guidance: str,
    ) -> AIResult[ArtifactQualityReview] | QualityReviewError:
        """Run a review under the shared limit and return findings for the merge."""
        try:
            return await review_artifact(
                provider,
                review_request,
                candidate,
                required_coverage_ids=keys,
                field_index=field_index,
                storage=storage,
                **guidance,
                **options,
            )
        except QualityReviewError as exc:
            return exc

    def routine(keys: set[str], excerpt: DataFlowDesign) -> bool:
        """Check whether this batch and its retry history allow routine reasoning."""
        return (
            "thinking_level" not in options
            and (not retrying or local_retry or keys <= previously_passed)
            and _routine_batch(graph, excerpt)
        )

    consistency_complete = False
    pending = [k for k in headings if k not in reused]
    groups = list(_scenario_groups(pending))
    routes = None
    keep_review_level = set()
    if len(groups) > 1 and not any(v.scenario_ids for v in graph.workflows or ()):
        routes = _route_index(graph)
        clustered = _route_groups(pending, groups, routes)
        if clustered != groups:
            # Preserve the original budget for complex cases. Avoid a regrouping
            # that would spread those cases over more high-budget requests.
            complex_groups = [
                group
                for group in groups
                if not routine(group, _excerpt(graph, group, routes)[0])
            ]
            keep_review_level = set().union(*complex_groups)
            if sum(
                not group.isdisjoint(keep_review_level)
                or not routine(group, _excerpt(graph, group, routes)[0])
                for group in clustered
            ) <= len(complex_groups):
                groups = clustered

    async def check_scenarios(
        keys: set[str],
    ) -> AIResult[ArtifactQualityReview] | QualityReviewError:
        """Review a batch against its approved cases and restore graph citations."""
        nonlocal completed
        excerpt, pointers = _excerpt(graph, keys, routes)
        # Shared routers can link every requirement. Parent stories provide the
        # case contract. The independent full review checks cross-story rules.
        scoped = scope_flow_baseline(baseline, keys)
        source = replace(baselines[0], content=scoped, cacheable=False)
        guidance = {}
        if not keys.intersection(keep_review_level) and routine(keys, excerpt):
            guidance["thinking_level"] = gemini_config.GEMINI_THINKING_LEVEL
        result = await audit(
            replace(request, sources=(source, *permissions)),
            excerpt,
            keys,
            _scenario_fields(excerpt, tables=pack_tables),
            review_instruction=instructions + shared_route_focus(excerpt),
            **guidance,
        )
        review = (
            result.review if isinstance(result, QualityReviewError) else result.output
        )
        _restore_locations(review, pointers)
        completed += len(keys)
        report_progress(
            progress,
            stage="data_flow",
            step="reviewing_scenarios",
            message=f"Reviewed {completed} of {len(cases)} scenario paths",
            chunks_completed=completed,
            chunks_total=len(cases),
        )
        if completed == len(cases) and not consistency_complete:
            report_progress(
                progress,
                stage="data_flow",
                step="checking_workflows",
                message="Checking consistency across all workflows",
            )
        return result

    async def check_consistency() -> (
        AIResult[ArtifactQualityReview] | QualityReviewError
    ):
        """Review consistency across workflows and mark that review complete."""
        nonlocal consistency_complete
        result = await audit(
            consistency_request,
            consistency_graph,
            required_coverage_ids - cases,
            replace(
                flow_fields(consistency_graph, for_prompt=False),
                prompt_content=indexed_flow_prompt(
                    consistency_graph, tables=pack_tables
                ),
            ),
            focus=consistency_focus,
        )
        consistency_complete = True
        return result

    async def check_dimension(name: str) -> AIResult | QualityReviewError:
        """Share the graph, but keep the full source bundle on the global check."""
        focus = dimensions_by_name[name]
        evidence = tuple(
            baselines[0]
            if name == "permissions"
            and permissions
            and source.category == "requirement_baseline"
            else source
            for source in consistency_request.sources
            if source.category
            in {"context_package", "requirement_baseline", "data_mapping_feasibility"}
        )
        candidate = consistency_graph.model_copy(
            update={"workflows": None, "required_views": []}
        )
        index = replace(
            flow_fields(candidate, for_prompt=False),
            prompt_content=indexed_flow_prompt(candidate, tables=True),
        )
        return await audit(
            replace(consistency_request, sources=evidence),
            candidate,
            set(),
            index,
            review_instruction=load_agent_prompt(
                AgentPromptName.SHARED_EVIDENCE_CONTRACT
            )
            + "\n\n"
            + focus,
        )

    checks = [] if defer_global else [check_consistency]
    if split_checks and not defer_global:
        checks.extend(
            [partial(check_dimension, "permissions"), partial(check_dimension, "state")]
        )
    checks.extend(partial(check_scenarios, group) for group in groups)
    scenarios = await run_independent(checks)
    final = None if defer_global else scenarios.pop(0)
    dimensions = (
        [scenarios.pop(0), scenarios.pop(0)]
        if split_checks and not defer_global
        else []
    )
    if final is None and not any(isinstance(r, QualityReviewError) for r in scenarios):
        if split_checks:
            final, *dimensions = await run_independent(
                [
                    check_consistency,
                    partial(check_dimension, "permissions"),
                    partial(check_dimension, "state"),
                ]
            )
        else:
            final = await check_consistency()
    results = [*scenarios, *dimensions, final] if final is not None else scenarios
    previous = [retained] if retained is not None else []
    blocked = [r.review for r in results if isinstance(r, QualityReviewError)]
    reviews = blocked or previous + [r.output for r in results]
    merged = _merge_reviews(graph, reviews)
    global_failed = any(isinstance(r, QualityReviewError) for r in [final, *dimensions])
    if checkpoint and storage is not None and (scenarios or global_failed):
        # The full verdict blocks approval. Independent case reviews can still
        # be reused when their evidence and paths match a revised draft.
        snapshot = {
            "shared_id": shared_id,
            "signatures": signatures,
            "behavior_signatures": True,
            "scenario_references": True,
            "step_ids": step_ids,
            "review": _checkpoint_reviews(graph, previous, groups, scenarios, cases),
        }
        if blocked:
            snapshot["failed_batch_count"] = sum(
                isinstance(result, QualityReviewError) for result in scenarios
            )
            snapshot["passed_batches"] = sorted(
                reused
                | {
                    key
                    for group, result in zip(groups, scenarios, strict=True)
                    if not isinstance(result, QualityReviewError)
                    for key in group
                }
            )
            snapshot["failed_draft"] = draft_id
            snapshot["failure"] = merged.model_dump(mode="json")
            snapshot["global_failed"] = global_failed
            snapshot["local_failure"] = (
                not global_failed
                and all(
                    f.severity != "blocker" and f.item_key in cases
                    for f in merged.findings
                )
                and all(c.status == "consistent" for c in merged.decision_checks)
            )
        snapshot["checksum"] = _checksum(snapshot)
        await save_json(storage, checkpoint, snapshot)
    if blocked:
        error = QualityReviewError if global_failed else ScenarioReviewError
        raise error(merged)
    assert final is not None
    return replace(
        final,
        output=merged,
        input_token_count=sum(r.input_token_count or 0 for r in results),
        output_token_count=sum(r.output_token_count or 0 for r in results),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in results),
        latency_ms=round((perf_counter() - started) * 1000),
    )
