"""Select approved design evidence for a test case group before table packing.

Scope only linked, structured designs. Keep shared rules, boundary checks, keys
and recovery data. The original artifacts remain available for full review.
"""

import json
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from functools import cache

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.evidence import entity_projection
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.lifecycle.evidence_index import ProjectReferences
from core.v1.services.requirements.baseline_contract import scenario_conditions


def _linked_rows[T](
    rows: list[T],
    project: ProjectReferences | None,
    kind: str,
    group: str,
    owners: set[str],
    owner_of: Callable[[T], str],
) -> list[T]:
    """Treat index positions as hints, preserving exact ownership and source order."""
    if project is not None:
        positions = project.positions(kind, group, owners)
        # A partial index must never hide another path for the same requirement.
        if (
            positions
            and max(positions) < len(rows)
            and all(
                i in positions for i, row in enumerate(rows) if owner_of(row) in owners
            )
        ):
            rows = [rows[i] for i in sorted(positions)]
    return [row for row in rows if owner_of(row) in owners]


def _flow_scope(
    graph: DataFlowDesign,
    owners: set[str],
    project: ProjectReferences | None,
    required_scenarios: set[str] | None,
) -> tuple[DataFlowDesign, set[str]]:
    """Keep assigned paths, shared rules and their immediate boundary conditions."""
    paths = _linked_rows(
        graph.scenario_paths,
        project,
        "data_flow_design",
        "scenario_paths",
        owners,
        lambda path: path.scenario_id.partition("-SC-")[0],
    )
    excluded_owners = {
        e.scenario_id.partition("-SC-")[0] for e in graph.non_flow_scenarios
    }
    if (
        {p.scenario_id.partition("-SC-")[0] for p in paths} | excluded_owners
    ) < owners:
        raise ValueError("Missing scenario paths")
    if required_scenarios:
        dispositions = [p.scenario_id for p in paths] + [
            e.scenario_id for e in graph.non_flow_scenarios
        ]
        counts = Counter(dispositions)
        if any(counts[key] != 1 for key in required_scenarios):
            raise ValueError("Missing or ambiguous scenario disposition")
    steps = {
        key
        for path in paths
        for p in path.runs()
        for key in (p.trigger_step_id, *p.required_step_ids, *p.result_step_ids)
    }
    if not steps <= {s.step_id for s in graph.steps}:
        raise ValueError("Unknown scenario step")
    selected = steps | {
        s.step_id
        for s in graph.steps
        if not s.requirement_ids or owners.intersection(s.requirement_ids)
    }
    if graph.start_step_id:
        selected.add(graph.start_step_id)
    known = {s.step_id for s in graph.steps}
    if any(t.to_step_id not in known for s in graph.steps for t in s.transitions):
        raise ValueError("Unknown transition")
    # Retain every transition of the selected steps, plus incoming dependencies.
    boundary = {
        t.to_step_id
        for s in graph.steps
        if s.step_id in selected
        for t in s.transitions
    } | {
        s.step_id
        for s in graph.steps
        if any(t.to_step_id in selected for t in s.transitions)
    }
    visible = selected | boundary
    bindings = {
        key
        for s in graph.steps
        if s.step_id in visible
        for key in (*s.input_ids, *s.output_ids)
    }
    bindings.update(
        write.entity_id
        for s in graph.steps
        if s.step_id in visible
        for write in s.record_writes
    )
    subset = [
        s
        if s.step_id in selected
        else s.model_copy(
            update={
                "transitions": [t for t in s.transitions if t.to_step_id in visible]
            }
        )
        for s in graph.steps
        if s.step_id in visible
    ]
    # Diagram selections duplicate transitions. Keep shared views and an explicit
    # owner view only when every referenced branch remains visible.
    edges = {(s.step_id, t.condition) for s in subset for t in s.transitions}
    workflows = [
        v
        for v in graph.workflows
        if v.entry_step_id in visible
        and set(v.handoff_step_ids) <= visible
        and all((b.from_step_id, b.condition) in edges for b in v.branches)
    ]
    views = [
        v
        for v in graph.required_views
        if set(v.required_step_ids) <= visible
        and all((b.from_step_id, b.condition) in edges for b in v.required_branches)
    ]
    return graph.model_copy(
        update={
            "steps": subset,
            "scenario_paths": paths,
            "workflows": workflows,
            "required_views": views,
        }
    ), bindings


def _mapping_scope(
    design: MappingFeasibilityDesign,
    owners: set[str],
    bindings: set[str],
    project: ProjectReferences | None = None,
) -> tuple[MappingFeasibilityDesign, set[str]]:
    """Include shared, unsettled and explicitly referenced mappings."""
    features = _linked_rows(
        design.feature_feasibility,
        project,
        "data_mapping_feasibility",
        "feature_feasibility",
        owners,
        lambda feature: feature.requirement_id,
    )
    if len(features) != len(owners) or {f.requirement_id for f in features} != owners:
        raise ValueError("Ambiguous feasibility")
    required = {key for f in features for key in f.mapping_ids} | {
        key for key in bindings if key.startswith("MAP-")
    }
    rows = [
        row
        for row in design.mappings
        if row.mapping_id in required
        or row.target_entity_id in bindings
        or not row.requirement_ids
        or owners.intersection(row.requirement_ids)
        or row.status != "confirmed"
    ]
    if not required <= {row.mapping_id for row in rows}:
        raise ValueError("Missing mapped field")
    entities = {row.target_entity_id for row in rows} | {
        key for key in bindings if key.startswith("ENT-")
    }
    targets = [
        entity
        for entity in design.target_entities
        if entity.entity_id in entities or entity.state_role
    ]
    if not entities or not entities <= {e.entity_id for e in targets}:
        raise ValueError("Missing target entity")
    return design.model_copy(
        update={
            "feature_feasibility": features,
            "mappings": rows,
            "target_entities": targets,
        }
    ), entities


def _read_design[T: BaseModel](schema: type[T], content: str) -> T:
    """Avoid silently rewriting legacy fields or filling in missing defaults."""
    value = schema.model_validate_json(content)
    if value.model_dump(mode="json") != json.loads(content):
        raise ValueError("Design cannot be represented without changes")
    return value


def _architecture_scope(
    source: AISource,
    owners: set[str],
    read: Callable = _read_design,
    project: ProjectReferences | None = None,
) -> AISource:
    """Keep relevant components and neighbors alongside all shared controls."""
    if source.media_type != "application/json" or not isinstance(source.content, str):
        return source
    design = read(ArchitectureDesign, source.content)
    coverage = _linked_rows(
        design.coverage,
        project,
        "architecture_design",
        "coverage",
        owners,
        lambda row: row.requirement_id,
    )
    selected = {key for row in coverage for key in row.node_ids}
    known = {node.node_id for view in design.views for node in view.nodes}
    if (
        not selected
        or not selected <= known
        or {r.requirement_id for r in coverage} != owners
    ):
        return source
    views = []
    for view in design.views:
        if any(e.source not in known or e.target not in known for e in view.edges):
            return source
        edges = [e for e in view.edges if e.source in selected or e.target in selected]
        linked = selected | {k for edge in edges for k in (edge.source, edge.target)}
        nodes = [
            node
            for node in view.nodes
            if node.node_id in linked or node.status == "unresolved"
        ]
        views.append(view.model_copy(update={"nodes": nodes, "edges": edges}))
    visible = {node.node_id for view in views for node in view.nodes}
    scoped = design.model_copy(
        update={
            "views": views,
            "coverage": coverage,
            "technology_stack": [
                item
                for item in design.technology_stack
                if visible.intersection(item.component_ids)
            ],
        }
    ).model_dump_json()
    return (
        replace(source, content=scoped, cacheable=False)
        if len(scoped) < len(source.content)
        else source
    )


def owner_scenarios(sources: tuple[AISource, ...], owners: set[str]) -> set[str]:
    """Read scenario assignments from approved acceptance rows."""
    return {
        key
        for source in sources
        if source.category == "requirement_baseline" and isinstance(source.content, str)
        for key, *_ in scenario_conditions(source.content)
        if key.partition("-SC-")[0] in owners
    }


def case_design_sources(
    sources: tuple[AISource, ...],
    owners: set[str],
    *,
    required_scenarios: set[str] | None = None,
    observe: bool = False,
    read: Callable = _read_design,
) -> tuple[AISource, ...]:
    """Keep full evidence when a dependency cannot be verified."""
    kinds = {
        "data_flow_design",
        "data_mapping_feasibility",
        "entity_relationship_design",
    }
    designs = [s for s in sources if s.category in kinds]

    def restore(reason: str) -> tuple[AISource, ...]:
        """Keep original inputs when the dependency chain is incomplete."""
        if not observe:
            return sources
        return tuple(
            replace(s, scope_fallback=reason)
            if s.category in kinds or s.category == "architecture_design"
            else s
            for s in sources
        )

    if (
        not owners
        or len(designs) != len(kinds)
        or any(
            s.media_type != "application/json" or not isinstance(s.content, str)
            for s in designs
        )
    ):
        return restore("incomplete_design")
    data = {s.category: s.content for s in designs}
    indexed = tuple(
        s for s in sources if s.category in kinds or s.category == "architecture_design"
    )
    project = ProjectReferences.bind(indexed)
    if project is None and all(s.evidence_index is not None for s in indexed):
        return restore("incompatible_design_indexes")
    reason = "flow_scope"
    try:
        graph, bindings = _flow_scope(
            read(DataFlowDesign, data["data_flow_design"]),
            owners,
            project,
            required_scenarios,
        )
        reason = "mapping_scope"
        mapping, entities = _mapping_scope(
            read(MappingFeasibilityDesign, data["data_mapping_feasibility"]),
            owners,
            bindings,
            project,
        )
        reason = "entity_scope"
        model = entity_projection(
            read(EntityRelationshipDesign, data["entity_relationship_design"]),
            entities,
        )
        fields = {
            (entity.entity_id, f.name)
            for entity in model.entities
            for f in entity.fields
        }
        if any(
            (write.entity_id, name) not in fields
            for step in graph.steps
            for write in step.record_writes
            for name in write.fields
        ):
            return restore("unmapped_write")
    except KeyError, ValueError, RecursionError:
        return restore(reason)

    # Architecture is a separate projection. A legacy representation can
    # remain complete without expanding the already verified data chain.
    def architecture(source: AISource) -> AISource:
        """Project architecture independently of the verified data design."""
        if source.category != "architecture_design":
            return source
        try:
            return _architecture_scope(source, owners, read, project)
        except KeyError, ValueError, RecursionError:
            return (
                replace(source, scope_fallback="architecture_scope")
                if observe
                else source
            )

    sources = tuple(map(architecture, sources))
    scoped = {
        "data_flow_design": graph.model_dump_json(),
        "data_mapping_feasibility": mapping.model_dump_json(),
        "entity_relationship_design": model.model_dump_json(),
    }
    return tuple(
        replace(s, content=scoped[s.category], cacheable=False)
        if s.category in scoped and len(scoped[s.category]) < len(s.content)
        else s
        for s in sources
    )


def case_design_index() -> Callable:
    """Share validated designs only within one generation or review.

    The cache key includes the schema and exact approved content. Each owner
    gets its own projection. No project data persists in a process-wide cache.
    """
    return cache(_read_design)
