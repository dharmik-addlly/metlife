"""Review the full Data Flow design and its scenario paths against approved evidence.

Keep validated scenario verdicts for unchanged routes and require a consistency
review of the complete graph before returning a result.
"""

import asyncio
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Collection, Iterator
from contextlib import suppress
from dataclasses import dataclass, replace
from functools import cached_property, partial
from time import perf_counter
from uuid import UUID

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
    _schema_contract,
    reported_total,
    request_digest,
    source_identity,
)
from core.v1.services.agents.runtime.evidence_scope import (
    bind_evidence_selection,
    repair_sources,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    ARTIFACT_REVIEW_VERSION,
    COVERAGE_ID,
    ArtifactQualityReview,
    CoverageCheck,
    QualityReviewError,
    ReviewFieldIndex,
    ReviewFinding,
    _candidate_locations,
    candidate_pointer,
    review_artifact,
)
from core.v1.services.agents.runtime.recovery import progress as repair_progress
from core.v1.services.data_design.complexity import routine_flow
from core.v1.services.data_design.evidence import (
    FLOW_SCENARIO_SECTIONS,
    DataDesignEvidence,
    compact_review_mapping,
    flow_prompt_sources,
    flow_table_prompt,
    indexed_flow_prompt,
    scope_flow_baseline,
    scope_flow_baselines,
    verified_flow_baseline,
)
from core.v1.services.data_design.flow_scope import flow_section_evidence
from core.v1.services.data_design.flow_views import (
    INLINE_SCENARIOS,
    FlowViewRevision,
    GraphAndRouteError,
    RoutePlanError,
    scenario_regions,
)
from core.v1.services.data_design.model_integrity import (
    GeneratedCreationField,
    apply_generated_write,
)
from core.v1.services.data_design.rendering import (
    DataDesignRenderer,
    DataDesignValidationError,
    WorkflowValidationError,
)
from core.v1.services.data_design.schemas import DataFlowDesign, DataFlowStep
from core.v1.services.requirements.baseline_contract import (
    pack_review_scenarios as _global_baseline,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from core.v1.storage.json_cache import read_json, save_json
from utils.v1.errors import DomainError, ProviderUnavailableError


class ScenarioReviewError(QualityReviewError):
    """Scenario checks blocked this draft without a known global defect."""


def unresolved_flow_items(error: QualityReviewError) -> list[dict]:
    """Expose remedies once per issue, omitting source quotes and private prompts."""
    review = error.review
    explicit = [
        f
        for f in _explicit_findings(review)
        if f.severity != "minor" and f.confidence != "low"
    ]
    locations = {(row.item_key, row.location) for row in explicit}
    explicit_ids = {id(row) for row in explicit}
    items = {}
    for row in review.findings:
        if row.severity == "minor" or row.confidence == "low":
            continue
        if (row.item_key, row.location) in locations and id(row) not in explicit_ids:
            continue
        key = (row.item_key, row.location, row.issue, row.correction)
        items[key] = {
            "item_key": row.item_key[:128] if row.item_key else None,
            "location": row.location[:256],
            "issue": row.issue[:2000],
            "correction": row.correction[:2000],
        }
    return list(items.values())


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
_MAX_SHARED_CASES = 24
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


def _shared_path_groups(
    graph: DataFlowDesign,
    pending: list[str],
    groups: list[set[str]],
    routes: dict[str, set[str]],
) -> list[set[str]]:
    """Fit short, overlapping routes under the existing peak review workload."""
    runs = {p.scenario_id: 1 + len(p.additional_runs) for p in graph.scenario_paths}
    owners = {key: key.partition("-SC-")[0] for key in pending}
    owner_limit = max(len({owners[k] for k in group}) for group in groups)
    limit = max(
        len({s for k in group for s in routes.get(k, ())})
        + len({owners[k] for k in group})
        + sum(runs.get(k, 1) for k in group)
        for group in groups
    )
    # For each prefix, minimize calls first, then peak and total rows. Bound
    # the search and the number of required citations even for identical paths.
    costs = [(0, 0, 0, 0)]
    for end in range(1, len(pending) + 1):
        steps, stories = set(), set()
        executions = 0
        candidates = []
        for start in range(end - 1, max(-1, end - _MAX_SHARED_CASES - 1), -1):
            key = pending[start]
            steps.update(routes.get(key, ()))
            stories.add(owners[key])
            executions += runs.get(key, 1)
            rows = len(steps) + len(stories) + executions
            if rows > limit or len(stories) > owner_limit:
                break
            calls, peak, total, _ = costs[start]
            candidates.append((calls + 1, max(peak, rows), total + rows, start))
        costs.append(min(candidates))
    if costs[-1][0] >= len(groups):
        return []
    packed = []
    end = len(pending)
    while end:
        start = costs[end][3]
        packed.append(set(pending[start:end]))
        end = start
    return packed[::-1]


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


_STEP_SEPARATOR = re.compile(r"\s*,\s*|\s+/\s+")


def _compound_step_location(location: str) -> bool:
    """Distinguish typed lists and review references from free-form owner labels."""
    path = candidate_pointer(location.strip(), "DataFlowDesign")
    return bool(
        re.match(r"(?:STEP-[0-9]{3}\b|/steps/[0-9]+\b)", path)
        and ("@" in path or _STEP_SEPARATOR.search(path))
    )


def _located_steps(graph: DataFlowDesign, location: str) -> list[DataFlowStep]:
    """Accept a complete list of current locations. A spaced slash separates IDs."""
    steps = []
    for pointer in _STEP_SEPARATOR.split(location.strip()):
        step = _step_at(graph, pointer)
        if step is None:
            return []
        steps.append(step)
    return steps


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


def _coverage_gap(
    review: ArtifactQualityReview, finding: ReviewFinding
) -> CoverageCheck | None:
    """Match only the unique coverage row which produced this blocking finding."""
    matches = [
        row
        for row in review.coverage
        if row.status != "covered"
        and row.candidate_location == finding.location
        and row.evidence == finding.evidence
        and row.explanation == finding.issue
        and row.coverage_correction == finding.correction
    ]
    return matches[0] if len(matches) == 1 else None


def _unassigned_locations(
    graph: DataFlowDesign, review: ArtifactQualityReview
) -> list[str] | None:
    """Bind generated coverage findings only to exact, current step references."""
    locations = []
    fields = None
    for finding in review.findings:
        if finding.item_key:
            continue
        row = _coverage_gap(review, finding)
        if finding.location != "ref" and not (row and row.candidate_reference):
            locations.append(finding.location)
            continue
        if not row or not row.candidate_reference:
            return None
        fields = fields or flow_fields(graph, for_prompt=False)
        pointer = fields.references.get(row.candidate_reference)
        if not pointer:
            return None
        if finding.location == "ref":
            subject = COVERAGE_ID.match(row.evidence)
            if not subject or pointer not in fields.eligible.get(subject[1], ()):
                return None
        elif finding.location != pointer:
            return None
        locations.append(pointer)
    return locations


def _bind_dimension_findings(
    review: ArtifactQualityReview, index: ReviewFieldIndex, candidate: DataFlowDesign
) -> None:
    """Bind a global coverage gap to a reference offered to that independent check."""
    locations = None
    for finding in review.findings:
        if finding.location != "ref":
            # Grouped reviewer prompts identify step rows as STEP-id@digest.
            # Normalize only a group or field actually offered in this index.
            location, sep, digest = finding.location.partition("@")
            if sep:
                field = location if "/" in location else f"{location}/description"
                pointer = index.references.get(f"{field}@{digest}", "")
                owner = finding.item_key or ""
                if pointer.startswith("/steps/") and (
                    not owner.startswith("REQ-")
                    or pointer in index.eligible.get(owner, ())
                ):
                    row = _coverage_gap(review, finding)
                    if row:
                        row.candidate_location = location
                    finding.location = location
            continue
        if finding.item_key:
            continue
        row = _coverage_gap(review, finding)
        if row is None:
            continue
        # Step digests can coincide across scoped indexes. Only accept a
        # supplied global reference, and keep the digest for the repair check.
        reference = row.candidate_reference
        pointer = index.references.get(reference or "")
        subject = COVERAGE_ID.match(row.evidence)
        if not reference or not pointer or not pointer.startswith("/steps/"):
            continue
        if (
            subject
            and subject[1].startswith("REQ-")
            and pointer not in index.eligible.get(subject[1], ())
        ):
            continue
        if row.candidate_quote:
            if locations is None:
                locations = _candidate_locations(candidate.model_dump(mode="json"))
            value = locations.get(pointer)
            if not isinstance(value, str) or row.candidate_quote not in value:
                continue
        row.candidate_location = finding.location = pointer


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
        steps = _located_steps(graph, location)
        if not steps or any(not step.requirement_ids for step in steps):
            return set()
        for step in steps:
            affected.update(step.requirement_ids)
    for finding in review.findings:
        key = finding.item_key
        if not key:
            continue
        # A global review can name a step alongside a scenario finding.
        # Trust its owners only if the field points to that same current step.
        if key.startswith("STEP-"):
            steps = _located_steps(graph, finding.location)
            if key not in {s.step_id for s in steps} or any(
                not step.requirement_ids for step in steps
            ):
                return set()
            affected.update(owner for step in steps for owner in step.requirement_ids)
        else:
            owner = key.partition("-SC-")[0]
            if _compound_step_location(finding.location) and not any(
                owner in s.requirement_ids
                for s in _located_steps(graph, finding.location)
            ):
                return set()
            affected.add(owner)
    return affected if affected <= owners else set()


def _review_targets(
    graph: DataFlowDesign, review: ArtifactQualityReview
) -> tuple[set[str], set[str]] | None:
    """Identify editable steps and paths only when every defect has an exact target."""
    steps, cases = set(), set()
    paths = {p.scenario_id for p in graph.scenario_paths}
    for f in review.findings:
        located = _located_steps(graph, f.location)
        if located:
            steps.update(s.step_id for s in located)
        elif f.item_key in paths and f.location.strip("/").split("/") == [
            "scenario_paths",
            f.item_key,
        ]:
            cases.add(f.item_key)
        else:
            return None
    for check in review.decision_checks:
        if check.status != "consistent":
            located = _located_steps(graph, check.candidate_location)
            if not located:
                return None
            steps.update(s.step_id for s in located)
    return steps, cases


def _parent_repair(
    graph: DataFlowDesign,
    sources: tuple[AISource, ...],
    review: ArtifactQualityReview,
    baseline: AISource,
    editable_steps: set[str] | None,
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
    # A cited step may be a common entry point, not an edit to every
    # requirement that uses it. Keep every route crossing a cited step
    # below. Expand to all sibling cases for actual repair targets only
    # when every finding has an exact, current location.
    targets = _review_targets(graph, review)
    if targets is None and any(_compound_step_location(f.location) for f in findings):
        # A precise global location cannot vouch for a second, unlocated issue.
        return set(), sources
    owner_steps = targets[0] if targets is not None else touched
    for step in graph.steps:
        if step.step_id in owner_steps:
            affected.update(step.requirement_ids)
    if not affected or not affected <= owners:
        return set(), sources
    keys = {
        k
        for k in re.findall(r"^### (REQ-\d+-SC-\d+)\b", baseline.content, re.M)
        if k.partition("-SC-")[0] in affected
    }
    # Keep all affected cases as evidence. Only explicitly targeted steps
    # and case routes need to be editable when every finding resolved.
    anchored_cases = set()
    if editable_steps is not None and targets and targets[0]:
        editable_steps.update(targets[0])
        anchored_cases = targets[1]
    for key, route, _ in _routes(graph):
        if route & touched:
            keys.add(key)
        if editable_steps is not None and key in anchored_cases:
            editable_steps.update(route)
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
    *,
    editable_steps: set[str] | None = None,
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
        # A linked requirement or shared control can legitimately introduce
        # more evidence rows. Keep them in the prompt without turning them
        # into editable paths. Ambiguous or unrecognized input stays global.
        scoped = verified_flow_baseline(source.content, keys)
        if scoped is None or not keys <= set(FLOW_SCENARIO_SECTIONS.findall(scoped)):
            return graph, sources
        repair_sources = (
            replace(source, content=scoped, cacheable=False, evidence_index=None),
        )
        if local_scenario:
            repair_sources += _permission_sections(sources)
    elif isinstance(error, QualityReviewError):
        keys, repair_sources = _parent_repair(
            graph, sources, error.review, source, editable_steps
        )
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
    if candidate is graph and reachable is None:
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


def owner_route_locks(graph: DataFlowDesign, target: str) -> set[str]:
    """Keep the selected path and its incoming and outgoing neighbours editable."""
    selected = [p for p in graph.scenario_paths if p.scenario_id == target]
    if not selected:
        return set()
    return _outline_steps(
        graph.model_copy(update={"scenario_paths": selected}), graph, ""
    )


def require_editable_flow_rows(
    graph: DataFlowDesign, edit: FlowViewRevision, read_only: set[str]
) -> None:
    """Protect locked steps and existing scenario paths wholly outside the edit."""
    touched = set(edit.remove_step_ids) | {step.step_id for step in edit.steps}
    touched.update(row.step_id for row in edit.step_edits)
    if outside := read_only & touched:
        raise DataDesignValidationError(
            f"Keep read-only steps unchanged: {sorted(outside)}."
        )
    if not (edit.scenario_paths or edit.non_flow_scenarios):
        return
    original = {row.scenario_id: row for row in graph.scenario_paths}
    changed = {
        p.scenario_id
        for p in edit.scenario_paths or ()
        if p != original.get(p.scenario_id)
    }
    changed.update(row.scenario_id for row in edit.non_flow_scenarios or ())
    outside = {
        case
        for case, steps, _ in _routes(graph)
        if case in changed and steps and steps <= read_only
    }
    if outside:
        raise DataDesignValidationError(
            f"Keep read-only scenario paths unchanged: {sorted(outside)}."
        )


def flow_patch_prompt(
    candidate: DataFlowDesign, read_only: set[str], *, route_plan: bool = False
) -> str:
    """Keep positions and branch IDs stable for citations in the correction."""
    if not read_only:
        # Only index the full graph. A scoped edit must not reveal a source
        # referenced solely by a locked step.
        return (
            indexed_flow_prompt(candidate, tables=True, editing=True)
            if len(candidate.steps) >= LARGE_FLOW_EDIT_STEPS
            or len(candidate.scenario_paths) > _BATCH_SIZE
            else candidate.prompt_json()
        )
    data = json.loads(candidate.prompt_json())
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
    if route_plan or len(candidate.steps) >= LARGE_FLOW_EDIT_STEPS:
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
        editable: set[str] = set()
        candidate, evidence = flow_repair_context(
            graph, sources, error, editable_steps=editable
        )
        detail = flow_repair_detail(error)
        review = error.review
        self.read_only = _outline_steps(
            candidate, graph, detail, reachable=editable or None
        )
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
            contexts = {
                s.artifact_id for s in evidence if s.category == "context_package"
            }
            evidence = flow_section_evidence(
                evidence,
                originals,
                dependencies,
                references={
                    ref.locator
                    for step in graph.steps
                    if step.step_id not in self.read_only
                    for ref in step.evidence
                    if ref.artifact_id in contexts
                },
            )
        local = candidate is not graph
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


type _Route = tuple[str, set[str], set[tuple[str, str]]]


def _routes(graph: DataFlowDesign) -> Iterator[_Route]:
    """Limit review evidence to the shared graph between trigger and outcomes."""
    if not any(v.scenario_ids for v in graph.workflows or ()):
        if not graph.scenario_paths:
            return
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
    graph: DataFlowDesign,
    *,
    for_prompt: bool = True,
    scenario: bool = False,
    routes: tuple[_Route, ...] | None = None,
    generated_write: GeneratedCreationField | None = None,
) -> ReviewFieldIndex:
    """Use stable step identity and content, never a guessed array offset."""
    refs = {}
    eligible = {}
    fields = {}
    for i, step in enumerate(graph.steps):
        digest = _step_digest(step, behavior_only=scenario)[:10]
        paths = {"description": None}
        if generated_write and generated_write.step_id == step.step_id:
            for wi, write in enumerate(step.record_writes):
                if (
                    write.entity_id == generated_write.entity_id
                    and write.operation == "create"
                ):
                    for fi, field in enumerate(write.fields):
                        if field == generated_write.field:
                            paths[f"record_writes/{wi}/fields/{fi}"] = None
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
    for case, steps, branches in routes if routes is not None else _routes(graph):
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
    return ReviewFieldIndex(
        refs,
        eligible,
        graph.prompt_json() if for_prompt else None,
        frozenset(key for key in eligible if "-SC-" in key)
        if graph.non_flow_scenarios and graph.scenario_paths
        else None,
    )


def _scenario_fields(
    excerpt: DataFlowDesign,
    *,
    tables: bool = False,
    generated_write: GeneratedCreationField | None = None,
) -> ReviewFieldIndex:
    """Keep source citations in the independent graph review."""
    if excerpt.workflows:
        return flow_fields(excerpt, generated_write=generated_write)
    content = excerpt.model_dump_json(exclude={"steps": {"__all__": {"evidence"}}})
    return replace(
        flow_fields(
            excerpt, for_prompt=False, scenario=True, generated_write=generated_write
        ),
        prompt_content=flow_table_prompt(content) if tables else content,
    )


def _route_index(
    graph: DataFlowDesign, paths: tuple[_Route, ...] | None = None
) -> dict[str, set[str]]:
    """Traverse the graph once for all excerpts in a review."""
    routes = {}
    for case, steps, _ in paths if paths is not None else _routes(graph):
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
    graph: DataFlowDesign,
    cases: set[str],
    *,
    legacy: bool = False,
    paths: tuple[_Route, ...] | None = None,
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
        for k, selected, branches in (paths if paths is not None else _routes(graph))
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


def _passing_flow_key(
    scope: str, graph: DataFlowDesign, artifact_id: UUID | None = None
) -> str:
    """Key the passing verdict to this exact flow and its review scope."""
    digest = hashlib.sha256(graph.model_dump_json().encode()).hexdigest()
    if artifact_id is not None:
        scope = f"{scope}/{artifact_id}"
    return f"review-cache/passed-flow/{scope}/{digest}.json"


def _write_consumers(graph: DataFlowDesign, change: GeneratedCreationField) -> set[str]:
    """Trace explicit step dependencies across scenarios, including field users."""
    affected = {change.step_id}
    dependents: dict[str, set[str]] = {}
    field = re.compile(
        r"(?<!\w)"
        + r"[\W_]+".join(re.escape(part) for part in re.split(r"[\W_]+", change.field))
        + r"(?!\w)",
        re.I,
    )
    for step in graph.steps:
        for item in step.input_ids:
            dependents.setdefault(item, set()).add(step.step_id)
        uses_record = {change.entity_id, change.source_id}.intersection(
            (*step.input_ids, *step.output_ids)
        )
        writes_field = any(
            w.entity_id == change.entity_id and change.field in w.fields
            for w in step.record_writes
        )
        if writes_field or (
            uses_record
            and any(
                field.search(text)
                for text in (
                    step.name,
                    step.description,
                    *step.rules,
                    *step.failure_handling,
                    *(edge.condition for edge in step.transitions),
                )
            )
        ):
            affected.add(step.step_id)
    pending = list(affected)
    while pending:
        new = dependents.get(pending.pop(), set()) - affected
        affected.update(new)
        pending.extend(new)
    return affected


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
    force_review: frozenset[str] = frozenset(),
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
    current.difference_update(force_review)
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


def _split_checks(cases: set[str], required_ids: set[str]) -> bool:
    """Separate graph, state and permission checks for large multi-story flows."""
    return len(cases) > 32 and len(required_ids - cases) > 1


def _referenced_cases(baseline: AISource, selected: set[str]) -> AISource:
    """Keep every story, exclusion and shared rule alongside the requested cases."""
    return replace(
        baseline,
        content=FLOW_SCENARIO_SECTIONS.sub(
            lambda m: m[0] if m[1] in selected else "", baseline.content
        ),
    )


def _external_focus(graph: DataFlowDesign) -> str:
    """Include the exact scenario inventory for independent external claims."""
    if not graph.non_flow_scenarios:
        return ""
    return "\n\n" + render_prompt(
        "data_design/generation_messages",
        "flow_external_cases",
        cases=", ".join(row.scenario_id for row in graph.non_flow_scenarios),
    )


def _consistency_request(
    request: AIRequest,
    baseline: AISource,
    pack_tables: bool,
    graph: DataFlowDesign | None,
    cases: set[str],
) -> AIRequest:
    """Retain the approved evidence for questions and external classifications."""
    selected = {row.scenario_id for row in graph.non_flow_scenarios} if graph else set()
    for question in graph.unresolved_questions if graph else ():
        ids = set(re.findall(r"\bREQ-\d+(?:-SC-\d+)?\b", question))
        if not ids or not ids <= cases:
            # Free-form, story-wide or unknown references cannot safely be scoped.
            selected = cases
            break
        selected.update(ids)
    sources = request.sources
    if selected < cases:
        scoped = _referenced_cases(baseline, selected)
        sources = tuple(scoped if s is baseline else s for s in sources)
    consistency_sources = flow_prompt_sources(sources)
    if pack_tables:
        consistency_sources = tuple(
            _global_baseline(compact_review_mapping(s)) for s in consistency_sources
        )
    return replace(request, sources=consistency_sources)


def _scenario_baseline(
    request: AIRequest, cases: set[str]
) -> tuple[AISource | None, list[str]]:
    """Require one complete, uniquely headed baseline before splitting a review."""
    sources = [
        s
        for s in request.sources
        if s.category == "requirement_baseline" and isinstance(s.content, str)
    ]
    if not cases or len(sources) != 1:
        return None, []
    headings = re.findall(r"^### (REQ-\d+-SC-\d+)\b", sources[0].content, re.M)
    if len(headings) != len(cases) or set(headings) != cases:
        return None, []
    return sources[0], headings


def _write_contract() -> str:
    """Use the same record-writing contract in every independent review."""
    return (
        render_prompt("data_design/generation_messages", "flow_write_contract") + "\n\n"
    )


def _dimension_instructions(contract: str) -> dict[str, str]:
    """Keep review guidance identical during and after view selection."""
    return {
        "permissions": contract
        + render_prompt("data_design/generation_messages", "flow_permission_review"),
        "state": contract
        + render_prompt("data_design/generation_messages", "flow_state_review")
        + "\n\n"
        + render_prompt("data_design/generation_messages", "flow_state_evidence"),
    }


def _graph_fields(
    graph: DataFlowDesign,
    baseline: AISource,
    sources: tuple[AISource, ...],
    *,
    tables: bool,
    generated_write: GeneratedCreationField | None,
    cases: set[str] | None = None,
) -> ReviewFieldIndex:
    """Share external case rechecks across consistency, state and permissions."""

    def grouped_sources(keys: set[str]) -> tuple[AISource, ...]:
        """Keep the approved cases, linked controls and decisions for rechecking."""
        scoped = replace(
            baseline,
            content=scope_flow_baseline(baseline.content, keys),
            cacheable=False,
            evidence_index=None,
        )
        return (
            *(s for s in sources if s.category == "context_package"),
            _global_baseline(scoped),
        )

    return replace(
        flow_fields(graph, for_prompt=False, generated_write=generated_write),
        prompt_content=indexed_flow_prompt(graph, tables=tables),
        flow_case_ids=frozenset(cases) if cases and graph.non_flow_scenarios else None,
        grouped_case_sources=grouped_sources if graph.non_flow_scenarios else None,
    )


@dataclass(frozen=True)
class _GraphChecks:
    """Bind both checks to the exact graph and evidence outside workflow views."""

    provider: AIProvider
    request: AIRequest
    baseline: AISource
    permissions: bool
    candidate: DataFlowDesign
    storage: ArtifactStorage | None
    options: dict
    instructions: dict[str, str]
    generated_write: GeneratedCreationField | None = None

    @cached_property
    def index(self) -> ReviewFieldIndex:
        """Share the immutable graph projection between state and permission checks."""
        return _graph_fields(
            self.candidate,
            self.baseline,
            self.request.sources,
            tables=True,
            generated_write=self.generated_write,
        )

    async def check(self, name: str) -> AIResult | QualityReviewError:
        """Return blocking findings to the same merge as the full graph review."""
        baseline = None
        if name == "permissions" and self.permissions:
            baseline = self.baseline
        elif name == "state":
            # Include every citation in conditions, guards, external reasons and
            # pending decisions. Unknown references require the full baseline.
            refs = set(
                re.findall(r"\bREQ-\d+-SC-\d+\b", self.candidate.model_dump_json())
            )
            known = {
                m[1] for m in FLOW_SCENARIO_SECTIONS.finditer(self.baseline.content)
            }
            baseline = (
                _referenced_cases(self.baseline, refs)
                if refs < known
                else self.baseline
            )
        evidence = tuple(
            sorted(
                (
                    _global_baseline(baseline)
                    if baseline is not None
                    and source.category == "requirement_baseline"
                    else source
                    for source in self.request.sources
                    if source.category
                    in {
                        "context_package",
                        "requirement_baseline",
                        "data_mapping_feasibility",
                    }
                ),
                key=lambda s: s.category == "requirement_baseline",
            )
        )
        try:
            return await review_artifact(
                self.provider,
                replace(self.request, sources=evidence),
                self.candidate,
                required_coverage_ids=set(),
                field_index=self.index,
                storage=self.storage,
                review_instruction=load_agent_prompt(
                    AgentPromptName.SHARED_EVIDENCE_CONTRACT
                ),
                **{
                    **self.options,
                    "focus": (
                        (
                            self.options["focus"] + "\n\n"
                            if self.options.get("focus")
                            else ""
                        )
                        + self.instructions[name]
                    ),
                },
            )
        except QualityReviewError as exc:
            _bind_dimension_findings(exc.review, self.index, self.candidate)
            return exc


def _without_views(graph: DataFlowDesign) -> DataFlowDesign:
    """Omit view selections and case plans owned by separate checks."""
    return graph.model_copy(
        update={
            "scenario_paths": [],
            "workflows": None,
            "required_views": [],
        }
    )


@dataclass(frozen=True)
class _ScenarioBatch:
    """All inputs needed to check one case group and translate its citations."""

    keys: set[str]
    excerpt: DataFlowDesign
    pointers: dict[str, str]
    source_request: AIRequest
    fields: ReviewFieldIndex
    guidance: dict
    size: int

    async def check(
        self, provider: AIProvider, storage: ArtifactStorage | None, options: dict
    ) -> AIResult | QualityReviewError:
        """Keep findings in excerpt coordinates until the reviewed graph is bound."""
        try:
            return await review_artifact(
                provider,
                self.source_request,
                self.excerpt,
                required_coverage_ids=self.keys,
                field_index=self.fields,
                storage=storage,
                **self.guidance,
                **options,
            )
        except QualityReviewError as error:
            return error


@dataclass(frozen=True)
class _ScenarioScope:
    """Frozen evidence and projection rules for a group of case reviewers."""

    graph: DataFlowDesign
    request: AIRequest
    baseline: AISource
    options: dict
    split_checks: bool
    generated_write: GeneratedCreationField | None = None

    @cached_property
    def separate_questions(self) -> bool:
        """Determine whether global checks own cross-scenario questions."""
        return self.split_checks and not any(
            v.scenario_ids for v in self.graph.workflows or ()
        )

    @cached_property
    def candidate(self) -> DataFlowDesign:
        """Project the current flow into the scenario reviewer’s assigned scope."""
        if self.separate_questions:
            return self.graph.model_copy(update={"unresolved_questions": []})
        return self.graph

    @cached_property
    def instructions(self) -> str:
        """Return the review instructions for the current scope and write contract."""
        return _scenario_instructions(_write_contract(), self.separate_questions)

    @cached_property
    def permissions(self) -> tuple[AISource, ...]:
        """Include the relevant approved grants, qualifiers and denials."""
        return _permission_sections(self.request.sources)

    @property
    def pack_tables(self) -> bool:
        """Determine whether this flow needs a compact representation for review."""
        return self.split_checks or len(self.graph.steps) > _BATCH_SIZE


def _merge_global_focus(
    split_checks: bool,
    early_checks: FlowChecks | None,
    consistency_focus: str,
    dimensions_by_name: dict[str, str],
) -> tuple[bool, str]:
    """Fold permissions and state instructions into consistency when opted in."""
    merge_globals = (
        split_checks
        and gemini_config.GEMINI_FLOW_MERGE_GLOBAL_REVIEWS
        and not (early_checks and early_checks.tasks)
    )
    if not merge_globals:
        return False, consistency_focus
    merged = "\n\n".join(
        part
        for part in (
            consistency_focus,
            dimensions_by_name.get("permissions", ""),
            dimensions_by_name.get("state", ""),
        )
        if part
    )
    return True, merged


def _scenario_plan(
    scope: _ScenarioScope,
    pending: list[str],
    paths: tuple[_Route, ...] | None,
    *,
    retrying: bool = False,
    local_retry: bool = False,
    previously_passed: Collection[str] = frozenset(),
    interrupted: bool = False,
) -> tuple[list[_ScenarioBatch], Callable[[set[str], str], _ScenarioBatch]]:
    """Plan the same review batches before and after named view selection."""
    graph = scope.graph
    baseline = scope.baseline.content

    def routine(keys: set[str], excerpt: DataFlowDesign) -> bool:
        """Check whether this batch and its retry history allow routine reasoning."""
        return (
            "thinking_level" not in scope.options
            and (not retrying or local_retry or keys <= previously_passed)
            and _routine_batch(graph, excerpt)
        )

    groups = list(_scenario_groups(pending))
    routes = _route_index(graph, paths) if pending else None
    keep_review_level = set()
    if len(groups) > 1 and not any(v.scenario_ids for v in graph.workflows or ()):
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

    def scenario_inputs(
        keys: set[str], scoped: str
    ) -> tuple[DataFlowDesign, dict[str, str], AISource, ReviewFieldIndex]:
        """Give each reviewer only the evidence for its current group."""
        excerpt, pointers = _excerpt(scope.candidate, keys, routes)
        fields = _scenario_fields(
            excerpt, tables=scope.pack_tables, generated_write=scope.generated_write
        )
        source = replace(scope.baseline, content=scoped, cacheable=False)
        return (
            excerpt,
            pointers,
            _global_baseline(source) if scope.pack_tables else source,
            fields,
        )

    def batch(
        keys: set[str],
        excerpt: DataFlowDesign,
        pointers: dict[str, str],
        source: AISource,
        fields: ReviewFieldIndex,
        size: int,
        use_routine: bool,
        *,
        child: bool = False,
    ) -> _ScenarioBatch:
        """Assemble a verified review group with its assigned reasoning budget."""
        guidance = dict(
            review_instruction=scope.instructions,
            focus=shared_route_focus(excerpt) or None,
            split_on_truncation=len(keys) > _BATCH_SIZE
            and scope.options.get("retry_invalid_response", True),
        )
        if use_routine:
            guidance["thinking_level"] = gemini_config.GEMINI_THINKING_LEVEL
        return _ScenarioBatch(
            keys,
            excerpt,
            pointers,
            replace(
                scope.request,
                sources=(*scope.permissions, source),
                recovery=scope.request.recovery or child,
            ),
            fields,
            guidance,
            size,
        )

    def split_batch(keys: set[str], text: str) -> _ScenarioBatch:
        """Retain the original evidence contract when dividing an oversized batch."""
        return batch(keys, *scenario_inputs(keys, text), 0, False, child=True)

    jobs = []
    sizes = []
    packed = (
        _shared_path_groups(graph, pending, groups, routes)
        if scope.separate_questions and len(groups) > 1 and not interrupted
        else []
    )
    plans = groups + packed
    scopes = scope_flow_baselines(baseline, plans)
    complex_cases = keep_review_level.copy()
    deep = []
    for keys, scoped in zip(plans, scopes, strict=True):
        excerpt, pointers, source, fields = scenario_inputs(keys, scoped)
        if packed:
            deep.append(
                not keys.isdisjoint(complex_cases) or not routine(keys, excerpt)
            )
            if len(deep) <= len(groups) and deep[-1]:
                complex_cases.update(keys)
        sizes.append(len(source.content.encode()) + fields.batch_bytes(excerpt, keys))
        jobs.append((keys, excerpt, pointers, source, fields))
    if packed:
        # Text length is independent of route count. Keep the smaller plan
        # only when the actual prompts fit and no deep check is downgraded.
        n = len(groups)
        if (
            max(sizes[n:]) <= max(sizes[:n])
            and sum(sizes[n:]) < sum(sizes[:n])
            and sum(deep[n:]) <= sum(deep[:n])
        ):
            groups = packed
            sizes, jobs = sizes[n:], jobs[n:]
            keep_review_level.update(complex_cases)
        else:
            sizes, jobs = sizes[:n], jobs[:n]
    batches = []
    for size, (keys, excerpt, pointers, source, fields) in zip(
        sizes, jobs, strict=True
    ):
        routine_reasoning = keys.isdisjoint(keep_review_level) and routine(
            keys, excerpt
        )
        batches.append(
            batch(keys, excerpt, pointers, source, fields, size, routine_reasoning)
        )
    return batches, split_batch


def _scenario_checkpoint_scope(
    scope: _ScenarioScope, evidence: DataDesignEvidence | None
) -> _ScenarioScope:
    """Keep interrupted case checks when the saved draft becomes the edit base."""
    request = scope.request
    selection = request.evidence_selection
    if (
        not scope.separate_questions
        or not selection
        or not evidence
        or not evidence.prior
        or evidence.prior_reviewed
        or evidence.review_messages
        or evidence.flow_repair_messages
        or evidence.generated_write
    ):
        return scope
    prior = evidence.prior.source
    if not any(
        row.artifact_id == str(prior.artifact_id)
        and row.kind == "data_flow_design"
        and row.state == "excluded"
        and row.reason == "outside_assignment"
        for row in selection.selected
    ):
        return scope

    def project(originals: tuple[AISource, ...]) -> AIRequest:
        """Reproduce the stage's inventory before applying the review projection."""
        bound = bind_evidence_selection(
            replace(request, sources=originals, evidence_selection=None),
            originals,
            decisions=evidence.decision_messages,
            version=evidence.system_version_id,
        )
        return replace(bound, sources=request.sources)

    # Reconstruct the complete receipt first. Unrecognized projections,
    # authorities or extra omissions must retain their original identity.
    inputs = tuple(item.source for item in evidence.inputs)
    raw = request.sources[len(inputs) :]
    if project((*inputs, prior, *raw)).evidence_selection != selection:
        return scope
    approved = project((*inputs, *raw))
    return replace(scope, request=approved) if approved.evidence_selection else scope


def _scenario_checkpoint(
    scope: _ScenarioScope,
    provider: AIProvider,
    required_coverage_ids: set[str],
    review_evidence: DataDesignEvidence | None,
    write_scope: dict | None = None,
) -> tuple[str, dict]:
    """Use the same evidence and policy scope when looking up prior case checks."""
    # Older scopes could hide story exclusions whenever the last case
    # was outside a batch. Only unaffected baselines can reuse them.
    contract = (
        "flow-scenarios-v10"
        if "- **Exclusions:**" in scope.baseline.content
        else "flow-scenarios-v9"
    )
    scenario_sources = (scope.baseline, *scope.permissions)
    if scope.separate_questions:
        # Mapping and catalog evidence belong to the global checks. Keep
        # the full request in draft_id to bind failures to exact inputs.
        contract = "flow-scenarios-v11"
        scenario_sources = tuple(
            source
            for source in scope.request.sources
            if source.category
            not in {"data_source_catalog", "data_mapping_feasibility"}
        )
    case_contract = dict(
        contract=contract,
        scenario_thinking=gemini_config.GEMINI_THINKING_LEVEL,
        model=gemini_config.GEMINI_REVIEW_MODEL,
        thinking=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        instruction=scope.instructions,
        options=scope.options,
        ids=sorted(required_coverage_ids),
        review_schema=_schema_contract(ArtifactQualityReview),
        shared=scope.candidate.model_dump(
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
    if review_evidence is not None:
        objects = list(review_evidence.inputs)
        if review_evidence.raw_context is not None:
            objects.extend(review_evidence.raw_context.object_identities)
        case_contract.update(
            system_version=str(review_evidence.system_version_id),
            approved_objects=sorted(
                (str(i.artifact_id), str(i.object_id), i.checksum_sha256)
                for i in objects
            ),
            recorded_answers=review_evidence.catalog_answers,
            review_policy=(
                ARTIFACT_REVIEW_VERSION,
                artifact_review_prompt(DataFlowDesign.__name__),
                render_prompt("shared/quality_review_messages", "candidate_locations"),
                render_prompt(
                    "shared/quality_review_messages", "resolve_candidate_sources"
                ),
            ),
        )
    digest = request_digest(
        replace(scope.request, sources=scenario_sources),
        provider,
        **case_contract,
        **(write_scope or {}),
    )
    checkpoint = f"review-cache/flow-{digest}.json"
    return checkpoint, case_contract


def _scenario_instructions(write_contract: str, separate_questions: bool) -> str:
    """Keep the case reviewer contract identical across selection."""
    instructions = (
        load_agent_prompt(AgentPromptName.SHARED_EVIDENCE_CONTRACT)
        + "\n\n"
        + write_contract
        + render_prompt("data_design/generation_messages", "flow_scenario_review")
    )

    if separate_questions:
        instructions += "\n\n" + render_prompt(
            "data_design/generation_messages", "flow_scenario_decisions"
        )
    return instructions


class FlowChecks:
    """Own independent reviews started during a real named-view selection."""

    def __init__(self) -> None:
        """Keep tasks and results private to a single generation attempt."""
        self.tasks: dict[str, asyncio.Task] = {}
        self.scenarios: dict[frozenset[str], tuple[_ScenarioBatch, asyncio.Task]] = {}
        self.preparing: asyncio.Task | None = None
        self.scenario_scope: str | None = None
        self.inputs: _GraphChecks | None = None
        self.request: AIRequest | None = None

    def start(
        self,
        provider: AIProvider,
        request: AIRequest,
        graph: DataFlowDesign,
        storage: ArtifactStorage,
        selector_capacity: asyncio.Semaphore | None = None,
        *,
        review_evidence: DataDesignEvidence | None = None,
        required_coverage_ids: set[str],
        **options: bool,
    ) -> None:
        """Only an actual selector call can start these checks. Retries share them."""
        if self.tasks:
            return
        cases = {key for key in required_coverage_ids if "-SC-" in key}
        if not _split_checks(cases, required_coverage_ids):
            return
        source, headings = _scenario_baseline(request, cases)
        if source is None:
            return
        self.request = request
        change = review_evidence.generated_write if review_evidence else None
        self.inputs = _GraphChecks(
            provider,
            _consistency_request(request, source, True, graph, cases),
            source,
            bool(_permission_sections(request.sources)),
            _without_views(graph).model_copy(deep=True),
            storage,
            options,
            _dimension_instructions(_write_contract()),
            change,
        )
        for name in self.inputs.instructions:
            self.tasks[name] = asyncio.create_task(self.inputs.check(name))

        if (
            selector_capacity is not None
            and options.get("require_candidate_quotes")
            and graph.scenario_paths
            and not any(v.scenario_ids for v in graph.workflows or ())
        ):
            # Freeze all candidate fields before the selector can mutate its views.
            self.preparing = asyncio.create_task(
                self._start_scenarios(
                    _ScenarioScope(
                        graph.model_copy(deep=True),
                        request,
                        source,
                        options,
                        split_checks=True,
                        generated_write=change,
                    ),
                    provider,
                    headings,
                    required_coverage_ids,
                    storage,
                    selector_capacity,
                    review_evidence,
                )
            )

    async def _start_scenarios(
        self,
        scope: _ScenarioScope,
        provider: AIProvider,
        headings: list[str],
        required_ids: set[str],
        storage: ArtifactStorage,
        selector_capacity: asyncio.Semaphore,
        review_evidence: DataDesignEvidence | None,
    ) -> None:
        """Start eligible batches in spare selector slots, largest first."""
        checkpoint, _ = _scenario_checkpoint(
            scope, provider, required_ids, review_evidence
        )
        width = min(
            gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
            getattr(
                provider,
                "concurrency_limit",
                gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
            ),
        )
        if (
            await read_json(storage, checkpoint, 5_000_000)
            or selector_capacity.locked()
            or width < 4
        ):
            # Leave saved verdicts and capacity-constrained work to final review.
            return
        batches, _ = _scenario_plan(scope, headings, None)
        self.scenario_scope = checkpoint
        # Reserve two graph checks and at least one selector. Never queue extra
        # speculative work ahead of other selectors or a split selection.
        for batch in sorted(batches, key=lambda b: b.size, reverse=True)[: width - 3]:
            if selector_capacity.locked():
                break
            await selector_capacity.acquire()
            task = asyncio.create_task(batch.check(provider, storage, scope.options))
            # A cancellation before the task starts must also return its permit.
            task.add_done_callback(lambda _: selector_capacity.release())
            self.scenarios[frozenset(batch.keys)] = (batch, task)

    async def bind_scenarios(
        self, batches: list[_ScenarioBatch], checkpoint: str | None
    ) -> None:
        """Only exact final requests may join speculative per-batch work."""
        if self.preparing:
            # The normal plan is ready. A slow lookup must not delay it.
            if not self.preparing.done():
                self.preparing.cancel()
            await asyncio.gather(self.preparing, return_exceptions=True)
        if not self.scenarios:
            return
        actual = {frozenset(batch.keys): batch for batch in batches}
        stale = []
        for key, (early, task) in list(self.scenarios.items()):
            final = actual.get(key)
            if (
                self.scenario_scope != checkpoint
                or final is None
                or final != early
                or final.source_request.work_key() != early.source_request.work_key()
            ):
                del self.scenarios[key]
                task.cancel()
                stale.append(task)
        if stale:
            await asyncio.gather(*stale, return_exceptions=True)

    def prepared_request(
        self, request: AIRequest, graph: DataFlowDesign
    ) -> AIRequest | None:
        """Reuse the immutable evidence projection only for the exact same inputs."""
        if (
            self.inputs
            and self.request
            and self.inputs.candidate.unresolved_questions == graph.unresolved_questions
            and self.inputs.candidate.non_flow_scenarios == graph.non_flow_scenarios
            and request.work_key() == self.request.work_key()
        ):
            return self.inputs.request
        return None

    async def close(self) -> None:
        """Drain every task before propagating a failure or retrying."""
        if self.preparing:
            self.preparing.cancel()
            await asyncio.gather(self.preparing, return_exceptions=True)
            self.preparing = None
        jobs = [*self.tasks.values(), *(task for _, task in self.scenarios.values())]
        for job in jobs:
            job.cancel()
        if jobs:
            await asyncio.gather(*jobs, return_exceptions=True)
        self.tasks.clear()
        self.scenarios.clear()
        self.scenario_scope = None
        self.inputs = None
        self.request = None


def _start_if_spare(
    provider: AIProvider, checks: int, start: Callable[[], None]
) -> None:
    """Reserve a slot for every mandatory check after reconciling retained batches."""
    width = gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY
    capacity = min(width, getattr(provider, "concurrency_limit", width))
    if capacity >= 4 and 0 < checks < capacity:
        start()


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
    early_checks: FlowChecks | None = None,
    write_focus: str = "",
    decision_messages: tuple[AIMessage, ...] | None = None,
    review_evidence: DataDesignEvidence | None = None,
    reviewed_parent: DataFlowDesign | None = None,
    selected_scenario: str | None = None,
    on_spare_slot: Callable[[], None] | None = None,
    **options: bool,
) -> AIResult:
    """Require a full evidence pass before accepting any draft."""
    started = perf_counter()
    write_contract = _write_contract()
    if write_focus:
        write_focus = "\n\n" + write_focus
    cases = {k for k in required_coverage_ids if "-SC-" in k}
    change = review_evidence.generated_write if review_evidence else None
    baseline_source, headings = _scenario_baseline(request, cases)
    if early_checks and (
        baseline_source is None
        or not _split_checks(cases, required_coverage_ids)
        or any(v.scenario_ids for v in graph.workflows or ())
    ):
        await early_checks.close()
    if baseline_source is None:
        # An unfamiliar baseline must still get the original complete review.
        return await review_artifact(
            provider,
            request,
            graph,
            focus=write_contract + focus + write_focus,
            required_coverage_ids=required_coverage_ids,
            field_index=flow_fields(graph, generated_write=change),
            storage=storage,
            **options,
        )

    baseline = baseline_source.content
    completed = 0
    # The case batches own executable plans. Keep external classifications
    # visible to prevent false omissions in the complete design review.
    consistency_focus = render_prompt(
        "data_design/generation_messages", "flow_consistency_review"
    )
    split_checks = _split_checks(cases, required_coverage_ids)
    consistency_graph = graph.model_copy(
        update={
            "scenario_paths": [],
            "non_flow_scenarios": graph.non_flow_scenarios if split_checks else [],
        }
    )
    scope = _ScenarioScope(
        graph, request, baseline_source, options, split_checks, change
    )
    pack_tables = scope.pack_tables
    dimensions_by_name = {}
    prepared = (
        early_checks.prepared_request(request, graph)
        if early_checks and split_checks
        else None
    )
    consistency_request = prepared or _consistency_request(
        request, baseline_source, pack_tables, graph if split_checks else None, cases
    )
    consistency_sources = consistency_request.sources
    if split_checks:
        consistency_focus = render_prompt(
            "data_design/generation_messages", "flow_links_review"
        )
        dimensions_by_name = _dimension_instructions(write_contract)
    consistency_focus += _external_focus(consistency_graph)
    if scope.separate_questions and graph.unresolved_questions:
        consistency_focus += "\n\n" + render_prompt(
            "data_design/generation_messages", "flow_pending_decisions"
        )
    consistency_focus = write_contract + consistency_focus + write_focus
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
    interrupted = False
    paths = None
    proof_scope = None
    force_review = frozenset()
    if storage is not None and options.get("require_candidate_quotes"):
        write_scope = {}
        exact_write = False
        if review_evidence and change is not None:
            exact_write = (
                reviewed_parent is not None
                and review_evidence.prior_reviewed
                and review_evidence.prior is not None
                and apply_generated_write(reviewed_parent, change) == graph
            )
            write_scope["er_write"] = (
                str(review_evidence.prior.artifact_id)
                if review_evidence.prior
                else None,
                change.model_dump(),
                exact_write,
                "field-reference-v1",
            )
        # Only per-case checkpoints can cross the draft handoff. The global
        # reviews, failure records and published proofs keep the exact request.
        checkpoint_scope = _scenario_checkpoint_scope(scope, review_evidence)
        checkpoint, case_contract = _scenario_checkpoint(
            checkpoint_scope,
            provider,
            required_coverage_ids,
            review_evidence,
            write_scope,
        )
        saved = await read_json(storage, checkpoint, 5_000_000)
        if saved is None and checkpoint_scope is not scope:
            # Resume checkpoints written before draft handoff was supported.
            legacy, _ = _scenario_checkpoint(
                scope, provider, required_coverage_ids, review_evidence, write_scope
            )
            saved = await read_json(storage, legacy, 5_000_000)
        if saved and saved.pop("checksum", None) != _checksum(saved):
            saved = None
        if decision_messages is not None and split_checks:
            # A completed parent's route checks may be reused across owner
            # comments. Bind evidence (including catalog and mapping), decisions,
            # reviewer contract, configuration and the actual saved graph.
            proof_scope = request_digest(
                replace(request, messages=decision_messages),
                provider,
                proof_contract="published-flow-proof-v2",
                # Write focus is derived from the exact graph and approved mapping.
                # Global reviewers always receive the current candidate's version.
                consistency_prompt=consistency_focus.removesuffix(write_focus),
                dimensions=dimensions_by_name,
                **case_contract,
            )
            if not saved and reviewed_parent is not None:
                if selected_scenario in cases:
                    force_review = frozenset({selected_scenario})
                elif exact_write:
                    affected = _write_consumers(graph, change)
                    paths = tuple(_routes(graph))
                    force_review = frozenset(
                        case for case, steps, _ in paths if steps & affected
                    )
            if force_review:
                prior_id = (
                    review_evidence.prior.artifact_id
                    if review_evidence and review_evidence.prior
                    else None
                )
                key = _passing_flow_key(proof_scope, reviewed_parent, prior_id)
                proof = None
                with suppress(DomainError, OSError):
                    proof = await read_json(storage, key, 5_000_000)
                if (
                    proof
                    and proof.pop("checksum", None) == _checksum(proof)
                    and proof.get("passing_key") == key
                ):
                    saved = proof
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
        # Reachability depends only on this candidate. Reuse the same routes
        # for signatures, coverage validation and the scenario batch plan.
        if paths is None:
            paths = tuple(_routes(graph))
        signatures = _case_signatures(graph, cases, paths=paths)
        shared = graph.model_copy(
            update={
                "scenario_paths": [],
                "workflows": [v for v in graph.workflows or () if not v.scenario_ids],
            }
        )
        shared_id = hashlib.sha256(shared.model_dump_json().encode()).hexdigest()
        if saved:
            interrupted = saved.get("interrupted_draft") == draft_id
            retrying = retrying or bool(saved.get("failed_draft"))
            reused, retained = _passed_cases(
                saved,
                signatures
                if saved.get("behavior_signatures")
                else _case_signatures(graph, cases, legacy=True, paths=paths),
                flow_fields(
                    graph,
                    for_prompt=False,
                    routes=paths,
                    scenario=bool(saved.get("scenario_references"))
                    and not any(w.scenario_ids for w in graph.workflows or ()),
                    generated_write=change,
                ),
                step_ids,
                force_review,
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
        **guidance: str | bool,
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

    pending = [key for key in headings if key not in reused]
    completed_batches = {}
    consistency_complete = False

    async def check_scenarios(
        batch: _ScenarioBatch,
    ) -> list[tuple[set[str], AIResult[ArtifactQualityReview] | QualityReviewError]]:
        """Review each batch once and restore its citations on the final graph."""
        nonlocal completed
        keys = batch.keys
        try:
            task = early_checks.scenarios.get(frozenset(keys)) if early_checks else None
            result = (
                await task[1] if task else await batch.check(provider, storage, options)
            )
        except ProviderUnavailableError as exc:
            if (
                not batch.guidance["split_on_truncation"]
                or exc.retry_stopped
                or exc.error_code != "provider_output_truncated"
            ):
                raise
            # Stay within this worker slot. Each half is under the original
            # batch limit and goes through all citation and decision checks.
            ordered = [key for key in pending if key in keys]
            mid = len(ordered) // 2
            halves = [set(ordered[:mid]), set(ordered[mid:])]
            split_results = await asyncio.gather(
                *(
                    check_scenarios(split_batch(half, text))
                    for half, text in zip(
                        halves, scope_flow_baselines(baseline, halves), strict=True
                    )
                )
            )
            return [item for group in split_results for item in group]
        review = (
            result.review if isinstance(result, QualityReviewError) else result.output
        )
        _restore_locations(review, batch.pointers)
        if checkpoint:
            completed_batches[frozenset(keys)] = result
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
        return [(keys, result)]

    async def check_consistency() -> (
        AIResult[ArtifactQualityReview] | QualityReviewError
    ):
        """Review consistency across workflows and mark that review complete."""
        nonlocal consistency_complete
        # The typed graph has already passed schema validation. Give the
        # reviewer the identical instructions without an extra schema copy.
        instruction = (
            artifact_review_prompt(DataFlowDesign.__name__)
            if split_checks and options.get("include_generation_contract") is False
            else None
        )
        result = await audit(
            consistency_request,
            consistency_graph,
            required_coverage_ids - cases,
            _graph_fields(
                consistency_graph,
                baseline_source,
                consistency_sources,
                tables=pack_tables,
                generated_write=change,
                cases=cases,
            ),
            review_instruction=instruction,
            focus=consistency_focus,
        )
        consistency_complete = True
        return result

    merge_globals, consistency_focus = _merge_global_focus(
        split_checks, early_checks, consistency_focus, dimensions_by_name
    )
    separate_dimensions = split_checks and not merge_globals
    if separate_dimensions:
        graph_checks = _GraphChecks(
            provider,
            consistency_request,
            baseline_source,
            bool(scope.permissions),
            _without_views(graph),
            storage,
            options,
            dimensions_by_name,
            change,
        )
        # A changed graph, prompt or evidence cannot inherit a pending verdict.
        if (
            early_checks
            and early_checks.tasks
            and (
                prepared is None or early_checks.inputs != graph_checks or defer_global
            )
        ):
            await early_checks.close()

    async def check_dimension(name: str) -> AIResult | QualityReviewError:
        """Join the matching early check in its normal place in the review order."""
        if early_checks and name in early_checks.tasks:
            return await early_checks.tasks[name]
        return await graph_checks.check(name)

    checks = [] if defer_global else [check_consistency]
    if separate_dimensions and not defer_global:
        checks.extend(
            [partial(check_dimension, "permissions"), partial(check_dimension, "state")]
        )
    # Keep global checks first. If batches must wait, start the largest
    # excerpts early so smaller checks can fill the remaining slots.
    batches, split_batch = _scenario_plan(
        scope,
        pending,
        paths,
        retrying=retrying,
        local_retry=local_retry,
        previously_passed=previously_passed,
        interrupted=interrupted,
    )
    if early_checks:
        await early_checks.bind_scenarios(batches, checkpoint)
    groups = [batch.keys for batch in batches]
    order = list(range(len(batches)))
    if len(checks) + len(groups) > gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY:
        order.sort(key=lambda i: batches[i].size, reverse=True)
    if early_checks and early_checks.scenarios:
        # Count in-flight jobs as occupied slots even if the size order changed.
        order.sort(key=lambda i: frozenset(groups[i]) not in early_checks.scenarios)
    checks.extend(partial(check_scenarios, batches[i]) for i in order)
    if on_spare_slot:
        _start_if_spare(provider, len(checks), on_spare_slot)
    previous = [retained] if retained is not None else []
    snapshot = {
        "shared_id": shared_id,
        "signatures": signatures,
        "behavior_signatures": True,
        "scenario_references": True,
        "step_ids": step_ids,
    }
    try:
        scenarios = await run_independent(checks)
    except Exception, asyncio.CancelledError:
        # The per-request cache already handles exact retries. Retain the
        # completed routes too, so a changed batch boundary can reuse them.
        # A partial checkpoint can never stand in for the global verdict.
        if interrupted or any(len(group) > _BATCH_SIZE for group in groups):
            # After an interrupted wider review, resume pending rows in the
            # original smaller batches without discarding completed verdicts.
            snapshot["interrupted_draft"] = draft_id
        if (
            checkpoint
            and storage is not None
            and (completed_batches or "interrupted_draft" in snapshot)
        ):
            positions = {key: i for i, group in enumerate(groups) for key in group}
            partial_groups = sorted(
                completed_batches, key=lambda batch: (positions[min(batch)], min(batch))
            )
            partial_results = [completed_batches[group] for group in partial_groups]
            snapshot["review"] = _checkpoint_reviews(
                graph, previous, partial_groups, partial_results, cases
            )
            snapshot["checksum"] = _checksum(snapshot)
            with suppress(DomainError, OSError):
                await save_json(storage, checkpoint, snapshot)
        raise
    final = None if defer_global else scenarios.pop(0)
    dimensions = (
        [scenarios.pop(0), scenarios.pop(0)]
        if separate_dimensions and not defer_global
        else []
    )
    # Checkpoints and the merged verdict follow the original group order.
    batches = [
        pair
        for _, parts in sorted(zip(order, scenarios, strict=True))
        for pair in parts
    ]
    groups = [keys for keys, _ in batches]
    scenarios = [result for _, result in batches]
    if final is None and not any(isinstance(r, QualityReviewError) for r in scenarios):
        if separate_dimensions:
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
    blocked = [r.review for r in results if isinstance(r, QualityReviewError)]
    reviews = blocked or previous + [r.output for r in results]
    merged = _merge_reviews(graph, reviews)
    global_failed = any(isinstance(r, QualityReviewError) for r in [final, *dimensions])
    if checkpoint and storage is not None and (scenarios or global_failed):
        # The full verdict blocks approval. Independent case reviews can still
        # be reused when their evidence and paths match a revised draft.
        snapshot["review"] = _checkpoint_reviews(
            graph, previous, groups, scenarios, cases
        )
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
    if proof_scope and storage is not None:
        key = _passing_flow_key(
            proof_scope,
            graph,
            review_evidence.output_artifact_id if review_evidence else None,
        )
        proof = {
            "passing_key": key,
            "signatures": signatures,
            "behavior_signatures": True,
            "scenario_references": True,
            "step_ids": step_ids,
            "review": snapshot.get("review")
            or _checkpoint_reviews(graph, previous, groups, scenarios, cases),
        }
        if proof["review"]:
            proof["checksum"] = _checksum(proof)
            # An unavailable optional reuse cache must not block publication.
            with suppress(DomainError, OSError):
                await save_json(storage, key, proof)
    assert final is not None
    return replace(
        final,
        output=merged,
        input_token_count=reported_total(r.input_token_count for r in results),
        output_token_count=reported_total(r.output_token_count for r in results),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in results
        ),
        latency_ms=round((perf_counter() - started) * 1000),
    )
