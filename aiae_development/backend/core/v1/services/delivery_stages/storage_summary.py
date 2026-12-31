"""Build the Architecture writer's storage contract from the approved ER and mapping.

Retain keys, exceptions and controls while referencing exact field definitions
already supplied to the writer.
"""

import json
from collections import defaultdict
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.evidence import design_prompt_sources, pack_rows
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)


def has_storage_constraints(sources: tuple[AISource, ...]) -> bool:
    """Omit local database guidance only for an explicitly empty storage design."""
    kinds = {
        "entity_relationship_design",
        "data_mapping_feasibility",
        "data_flow_design",
    }
    selected = [source for source in sources if source.category in kinds]
    if len(selected) != len(kinds):
        return True
    documents = {source.category: source.content for source in selected}
    try:
        model = EntityRelationshipDesign.model_validate_json(
            documents["entity_relationship_design"]
        )
        mapping = MappingFeasibilityDesign.model_validate_json(
            documents["data_mapping_feasibility"]
        )
        flow = DataFlowDesign.model_validate_json(documents["data_flow_design"])
    except KeyError, TypeError, ValueError, RecursionError:
        return True
    return bool(
        model.entities
        or model.data_controls
        or model.recovery_records
        or model.relationships
        or model.mapping_blockers
        or model.unresolved_questions
        or mapping.target_entities
        or mapping.mappings
        or mapping.unresolved_questions
        or flow.unresolved_questions
        or any(step.record_writes for step in flow.steps)
    )


def storage_summary(
    original: tuple[AISource, ...], prepared: tuple[AISource, ...]
) -> tuple[AISource, ...]:
    """Share field definitions already in Mapping. Keep every exception in full."""
    mapping_kind = "data_mapping_feasibility"
    er_kind = "entity_relationship_design"
    selected = [s for s in original if s.category in {er_kind, mapping_kind}]
    documents = {s.category: s for s in selected}
    if len(selected) != 2 or documents.keys() != {er_kind, mapping_kind}:
        return prepared
    try:
        raw = json.loads(documents[er_kind].content)
        model = EntityRelationshipDesign.model_validate(raw)
        mapping = MappingFeasibilityDesign.model_validate_json(
            documents[mapping_kind].content
        )
    except TypeError, ValueError, RecursionError:
        return prepared
    if (
        raw != model.model_dump(mode="json")
        or model.unresolved_questions
        or model.mapping_blockers
        or mapping.unresolved_questions
    ):
        return prepared
    authority = documents[mapping_kind]
    supplied = [source for source in prepared if source.category == mapping_kind]
    # Item-scoped requests can retain the artifact ID but omit part of its content.
    # Inherit only from the exact approval or its lossless, full-table encoding.
    if (
        len(supplied) != 1
        or supplied[0].artifact_id != authority.artifact_id
        or (
            supplied[0].content != authority.content
            and supplied[0].content != design_prompt_sources((authority,))[0].content
        )
    ):
        return prepared
    targets = {
        (e.entity_id, f.name): f for e in mapping.target_entities for f in e.fields
    }
    bindings = defaultdict(list)
    for row in mapping.mappings:
        bindings[row.target_entity_id, row.target_field].append(row.mapping_id)
    if len(targets) != sum(len(e.fields) for e in mapping.target_entities):
        return prepared
    entities = []
    for entity in model.entities:
        summary = entity.model_dump(mode="json", exclude={"fields"})
        inherited = defaultdict(list)
        explicit = []
        for f in entity.fields:
            key = entity.entity_id, f.name
            target = targets.get(key)
            # Each inherited value has a unique, exact source in the Mapping
            # sent alongside this summary. Keys and independent controls stay explicit.
            if (
                target
                and not (
                    f.primary_key or f.unique or f.generated_by or f.source_references
                )
                and f.evidence_status == "approved"
                and f.data_type == target.data_type
                and f.required == target.required
                and f.rationale == target.business_meaning
                and f.mapping_ids == bindings[key]
                and f.mapping_ids
            ):
                inherited[f.data_classification].append(f.name)
            else:
                explicit.append(f.model_dump(mode="json"))
        entities.append(
            dict(
                summary,
                mapped_fields_by_classification=dict(inherited),
                fields=explicit,
            )
        )
    summary = model.model_dump(mode="json", exclude={"entities"})
    summary["entities"] = entities
    summary["field_mapping_artifact_id"] = str(documents[mapping_kind].artifact_id)
    summary["mapped_fields_contract"] = (
        "For each mapped_fields_by_classification entry, read the type, required flag, "
        "meaning and mapping IDs from approved Field mapping for the entity ID "
        "and field. These approved fields have no individual unique or primary key "
        "or additional source references. Apply entity constraints and data controls."
    )
    content = json.dumps(pack_rows(summary), ensure_ascii=False, separators=(",", ":"))
    return tuple(
        replace(s, content=content, evidence_index=None)
        if s.category == er_kind
        and s.artifact_id == documents[er_kind].artifact_id
        and isinstance(s.content, str)
        and len(content.encode()) < len(s.content.encode())
        else s
        for s in prepared
    )
