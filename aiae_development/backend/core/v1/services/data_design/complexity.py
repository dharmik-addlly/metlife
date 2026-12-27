"""Select generation and review budgets from the approved design.

Architecture, prototypes and test cases share checks for small workflows,
confirmed mappings and resolved data models. Unknown inputs keep the larger budget.
"""

from pydantic import ValidationError

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.decision_evidence import (
    answered_question_keys,
    question_key,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign


def routine_flow(graph: DataFlowDesign, *, architecture_draft: bool = False) -> bool:
    """Allow one outstanding decision for local checks under independent review."""
    return (
        len(graph.scenario_paths) + len(graph.non_flow_scenarios)
        <= (64 if architecture_draft else 32)
        and len(graph.steps) <= (80 if architecture_draft else 48)
        and len({key for step in graph.steps for key in step.requirement_ids})
        <= (12 if architecture_draft else 6)
        and len(graph.unresolved_questions) <= 1
        and not any(
            view.kind in {"agents", "approvals", "recovery"}
            for view in graph.required_views
        )
    )


def _answered_mapping(
    mapping: MappingFeasibilityDesign,
    er: EntityRelationshipDesign,
    answered: set[str],
) -> bool:
    """Check for owner replies and exact field bindings in the later ER model."""
    if not mapping.unresolved_questions or any(
        question_key(question) not in answered
        for question in mapping.unresolved_questions
    ):
        return False
    fields = [
        (entity.entity_id, field) for entity in er.entities for field in entity.fields
    ]
    if (
        len(fields) > 32
        or any(
            field.evidence_status == "unresolved"
            or (field.evidence_status == "proposed" and not field.generated_by)
            for _, field in fields
        )
        or any(
            link.status != "supported" or link.cardinality == "unknown"
            for link in er.relationships
        )
    ):
        return False
    bindings = {
        (key, entity_id, field.name)
        for entity_id, field in fields
        if field.evidence_status in {"approved", "observed"}
        for key in field.mapping_ids
    }
    return all(
        row.status in {"confirmed", "suggested"}
        and (row.mapping_id, row.target_entity_id, row.target_field) in bindings
        for row in mapping.mappings
    ) and all(
        feature.status in {"fully_feasible", "partially_feasible"}
        and feature.data_dependency != "unknown"
        for feature in mapping.feature_feasibility
    )


def simple_design(
    sources: tuple[AISource, ...],
    requirements: set[str],
    *,
    candidate: EntityRelationshipDesign | None = None,
    answered: set[str] | None = None,
    architecture_draft: bool = False,
) -> bool:
    """Recognize small, resolved designs from approved structured inputs only."""
    if not 0 < len(requirements) <= (12 if architecture_draft else 6):
        return False
    inputs = {}
    for source in sources:
        if source.category.startswith("prior_"):
            return False
        if source.category in {
            "data_flow_design",
            "data_mapping_feasibility",
            "entity_relationship_design",
        }:
            if source.category in inputs:
                return False
            inputs[source.category] = source.content
    try:
        graph = DataFlowDesign.model_validate_json(inputs["data_flow_design"])
        mapping = MappingFeasibilityDesign.model_validate_json(
            inputs["data_mapping_feasibility"]
        )
        if candidate is not None and (
            "entity_relationship_design" in inputs
            or sum(len(e.fields) for e in candidate.entities) > 32
            or any(
                field.evidence_status not in {"observed", "approved"}
                for entity in candidate.entities
                for field in entity.fields
            )
            or any(
                link.status != "supported" or link.cardinality == "unknown"
                for link in candidate.relationships
            )
        ):
            return False
        er = candidate or EntityRelationshipDesign.model_validate_json(
            inputs["entity_relationship_design"]
        )
    except KeyError, ValidationError:
        return False
    return bool(
        graph.steps
        and graph.required_views
        and routine_flow(graph, architecture_draft=architecture_draft)
        and all(
            question_key(question) in (answered or set())
            for question in graph.unresolved_questions
        )
        and 0 < len(er.entities) <= 6
        and not (er.recovery_records or er.mapping_blockers)
        and (
            not er.unresolved_questions
            or (
                architecture_draft
                and len(er.unresolved_questions) == 1
                and question_key(er.unresolved_questions[0]) in (answered or set())
                and er.unresolved_questions == mapping.unresolved_questions
                and er.unresolved_questions == graph.unresolved_questions
            )
        )
        and not mapping.unmapped_fields
        and not any(t.state_role for t in mapping.target_entities)
        and 0 < len(mapping.mappings) <= (48 if architecture_draft else 32)
        and {f.requirement_id for f in mapping.feature_feasibility} == requirements
        and (
            (
                not mapping.unresolved_questions
                and all(m.status == "confirmed" for m in mapping.mappings)
                and all(
                    f.status == "fully_feasible" for f in mapping.feature_feasibility
                )
            )
            or (
                answered
                and candidate is None
                and _answered_mapping(mapping, er, answered)
            )
        )
    )


def simple_application_design(request: AIRequest, owners: set[str]) -> bool:
    """Use smaller budgets only when the approved design excludes runtime AI."""
    sources = request.sources
    if not simple_design(
        sources, owners, answered=answered_question_keys(request.messages)
    ):
        return False
    designs = [s for s in sources if s.category == "architecture_design"]
    if len(designs) != 1:
        return False
    try:
        design = ArchitectureDesign.model_validate_json(designs[0].content)
    except ValidationError:
        return False
    return any(
        view.kind == "ai"
        and view.not_applicable is not None
        and not view.nodes
        and not view.edges
        and not view.runtime_model
        for view in design.views
    )
