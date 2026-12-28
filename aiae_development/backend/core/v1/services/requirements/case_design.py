"""Select approved design evidence for a test case group before table packing.

Scope only linked, structured designs. Keep shared rules, boundary checks, keys
and recovery data. The original artifacts remain available for full review.
"""

import json
from dataclasses import replace

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign


def _flow_scope(
    graph: DataFlowDesign, owners: set[str]
) -> tuple[DataFlowDesign, set[str]]:
    """Keep assigned paths, shared rules and their immediate boundary conditions."""
    paths = [
        p for p in graph.scenario_paths if p.scenario_id.partition("-SC-")[0] in owners
    ]
    if {p.scenario_id.partition("-SC-")[0] for p in paths} != owners:
        raise ValueError("Missing scenario paths")
    steps = {
        key
        for path in paths
        for p in path.runs()
        for key in (p.trigger_step_id, *p.required_step_ids, *p.result_step_ids)
    }
    if not steps <= {s.step_id for s in graph.steps}:
        raise ValueError("Unknown scenario step")
    bindings = {
        key
        for s in graph.steps
        if s.step_id in steps
        or not s.requirement_ids
        or owners.intersection(s.requirement_ids)
        for key in (*s.input_ids, *s.output_ids)
    }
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
    design: MappingFeasibilityDesign, owners: set[str], bindings: set[str]
) -> tuple[MappingFeasibilityDesign, set[str]]:
    """Include shared, unsettled and explicitly referenced mappings."""
    features = [f for f in design.feature_feasibility if f.requirement_id in owners]
    if len(features) != len(owners) or {f.requirement_id for f in features} != owners:
        raise ValueError("Ambiguous feasibility")
    required = {key for f in features for key in f.mapping_ids} | {
        key for key in bindings if key.startswith("MAP-")
    }
    rows = [
        row
        for row in design.mappings
        if row.mapping_id in required
        or row.source_id in bindings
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


def _entity_scope(
    model: EntityRelationshipDesign, entities: set[str]
) -> EntityRelationshipDesign:
    """Retain every relationship endpoint and every uniqueness and recovery key."""
    if not entities <= {e.entity_id for e in model.entities}:
        raise ValueError("Unknown entity")
    keys = {(r.from_entity_id, r.from_field) for r in model.relationships}
    keys.update((r.to_entity_id, r.to_field) for r in model.relationships)
    full = entities | {r.entity_id for r in model.recovery_records}
    selected = []
    for entity in model.entities:
        if entity.entity_id in full or entity.unique_rules:
            selected.append(entity)
            continue
        fields = [
            f
            for f in entity.fields
            if f.primary_key
            or f.unique
            or (entity.entity_id, f.name) in keys
            or f.evidence_status == "unresolved"
        ]
        selected.append(
            entity.model_copy(update={"fields": fields}) if fields else entity
        )
    return model.model_copy(update={"entities": selected})


def _read_design[T: BaseModel](schema: type[T], content: str) -> T:
    """Avoid silently rewriting legacy fields or filling in missing defaults."""
    value = schema.model_validate_json(content)
    if value.model_dump(mode="json") != json.loads(content):
        raise ValueError("Design cannot be represented without changes")
    return value


def _architecture_scope(source: AISource, owners: set[str]) -> AISource:
    """Keep relevant components and neighbors alongside all shared controls."""
    if source.media_type != "application/json" or not isinstance(source.content, str):
        return source
    design = _read_design(ArchitectureDesign, source.content)
    coverage = [row for row in design.coverage if row.requirement_id in owners]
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


def case_design_sources(
    sources: tuple[AISource, ...], owners: set[str]
) -> tuple[AISource, ...]:
    """Fall back as a unit when any linked design cannot be safely interpreted."""
    kinds = {
        "data_flow_design",
        "data_mapping_feasibility",
        "entity_relationship_design",
    }
    designs = [s for s in sources if s.category in kinds]
    if (
        not owners
        or len(designs) != len(kinds)
        or any(
            s.media_type != "application/json" or not isinstance(s.content, str)
            for s in designs
        )
    ):
        return sources
    data = {s.category: s.content for s in designs}
    try:
        graph, bindings = _flow_scope(
            _read_design(DataFlowDesign, data["data_flow_design"]), owners
        )
        mapping, entities = _mapping_scope(
            _read_design(MappingFeasibilityDesign, data["data_mapping_feasibility"]),
            owners,
            bindings,
        )
        model = _entity_scope(
            _read_design(EntityRelationshipDesign, data["entity_relationship_design"]),
            entities,
        )
        sources = tuple(
            _architecture_scope(s, owners) if s.category == "architecture_design" else s
            for s in sources
        )
    except KeyError, ValueError, RecursionError:
        return sources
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
