"""Prepare compact cross-stage contracts for first-draft Implementation plans.

The planner receives all requirements, operations, interfaces and deployment
controls. Shared fields and citations can inherit exact definitions only from
the approved evidence that is visible in the same request.
"""

import json
from collections import defaultdict
from dataclasses import replace

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.data_design.evidence import (
    design_prompt_sources,
    pack_rows,
    packed_evidence,
)
from core.v1.services.data_design.flow_scope import pack_scenario_routes
from core.v1.services.data_design.schemas import (
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.planning.validation import requirement_sections
from utils.v1.errors import DomainError


def _architecture(
    original: AISource,
    current: AISource,
    sources: tuple[AISource, ...],
    owners: set[str],
) -> AISource:
    """Pack repeated verified citations without dropping edges or shared controls."""
    from core.v1.services.delivery_stages.validation import validate_architecture

    if current.artifact_id != original.artifact_id or not isinstance(
        current.content, str
    ):
        return current
    try:
        raw = json.loads(original.content)
        design = ArchitectureDesign.model_validate(raw)
        if (
            raw != design.model_dump(mode="json", exclude_unset=True)
            or design.unresolved_inputs
        ):
            return current
        texts = {
            str(s.artifact_id): s.content
            for s in sources
            if isinstance(s.content, str) and s.artifact_id != original.artifact_id
        }
        validate_architecture(design, owners, texts, require_deployment=True)
    except ValueError, TypeError, DomainError, RecursionError:
        return current
    shared = {}
    for view in raw["views"]:
        for item in (*view["nodes"], *view["edges"]):
            if not item.get("evidence"):
                continue
            refs = []
            for ref in item["evidence"]:
                if isinstance(ref, dict):
                    # A Requirement entry has no quote; all other quotes survive
                    # in the exact, ordered record read by every dependent node.
                    if ref.get("reference_id") in owners and ref.get("quote") is None:
                        ref = ref["reference_id"]
                    else:
                        key = json.dumps(ref, sort_keys=True, separators=(",", ":"))
                        if key not in shared:
                            shared[key] = len(shared) + 1
                        ref = shared[key]
                refs.append(ref)
            item["evidence"] = refs
    if shared:
        raw["evidence_by_number"] = [json.loads(key) for key in shared]
    content = json.dumps(
        {
            "format": (
                "Read rows under their columns. Text in evidence is a reference ID. "
                "Integers are 1-based entries in evidence_by_number."
            ),
            "evidence": pack_rows(raw),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return (
        replace(current, content=content, evidence_index=None)
        if len(content.encode()) < len(current.content.encode())
        else current
    )


def plan_design_sources(
    approved: tuple[AISource, ...], prepared: tuple[AISource, ...]
) -> tuple[AISource, ...]:
    """Use only unambiguous, same-artifact evidence in a verified planning request."""
    needed = {
        "data_mapping_feasibility",
        "entity_relationship_design",
        "data_flow_design",
        "architecture_design",
        "requirement_baseline",
        "planning_fixture_index",
    }
    raw = {s.category: s for s in approved if s.category in needed}
    current = {s.category: s for s in prepared if s.category in needed}
    if (
        raw.keys() != needed
        or current.keys() != needed
        or len([s for s in approved if s.category in needed]) != len(needed)
        or len([s for s in prepared if s.category in needed]) != len(needed)
        or any(
            not isinstance(s.content, str) for s in (*raw.values(), *current.values())
        )
        or any(raw[k].artifact_id != current[k].artifact_id for k in needed)
        or raw["planning_fixture_index"].content
        != current["planning_fixture_index"].content
        or any(
            s.category in {"synthetic_dataset", "planning_fixture_checks"}
            for s in prepared
        )
    ):
        return prepared
    baseline = current["requirement_baseline"].content
    if not isinstance(baseline, str) or not (
        owners := set(requirement_sections(baseline))
    ):
        return prepared
    mapping = raw["data_mapping_feasibility"]
    (packed,) = design_prompt_sources((mapping,))
    arch = current["architecture_design"]
    flow = current["data_flow_design"]
    replacements = {
        flow.category: pack_scenario_routes(flow),
        arch.category: _architecture(
            raw[arch.category], arch, (*prepared, *approved), owners
        ),
    }
    if len(packed.content) <= len(current[mapping.category].content):
        replacements[mapping.category] = packed
    visible = replacements.get(mapping.category, current[mapping.category])
    if visible.content in (packed.content, mapping.content):
        er = current["entity_relationship_design"]
        replacements[er.category] = _storage(raw[er.category], er, mapping)
    return tuple(replacements.get(s.category, s) for s in prepared)


def _storage(original: AISource, current: AISource, mapping: AISource) -> AISource:
    """Inherit mapped properties after comparing every field against its exact owner."""
    try:
        raw = json.loads(original.content)
        model = EntityRelationshipDesign.model_validate(raw)
        definitions = MappingFeasibilityDesign.model_validate_json(mapping.content)
    except ValueError, TypeError, RecursionError:
        return current
    if (
        raw != model.model_dump(mode="json", exclude_unset=True)
        or model.mapping_blockers
        or model.unresolved_questions
        or definitions.unresolved_questions
    ):
        return current
    targets = {
        (e.entity_id, f.name): f for e in definitions.target_entities for f in e.fields
    }
    if len(targets) != sum(len(e.fields) for e in definitions.target_entities):
        return current
    if (
        len({row.mapping_id for row in definitions.mappings})
        != len(definitions.mappings)
        or len({entity.entity_id for entity in definitions.target_entities})
        != len(definitions.target_entities)
        or len({entity.entity_id for entity in model.entities}) != len(model.entities)
        or any(
            len({field.name for field in entity.fields}) != len(entity.fields)
            for entity in model.entities
        )
    ):
        return current
    bindings = defaultdict(list)
    for row in definitions.mappings:
        bindings[row.target_entity_id, row.target_field].append(row.mapping_id)
    for entity in raw["entities"]:
        inherited = []
        overrides = {}
        for field in entity["fields"]:
            key = entity["entity_id"], field["name"]
            if (
                key not in targets
                or not bindings[key]
                or field.get("data_type") != targets[key].data_type
                or field.get("required") != targets[key].required
                or field.get("mapping_ids") != bindings[key]
            ):
                overrides[field["name"]] = {
                    prop: field[prop]
                    for prop in ("data_type", "required", "mapping_ids")
                    if prop in field
                }
                continue
            inherited.append(field["name"])
        if inherited:
            entity["mapped_field_contracts"] = True
            if overrides:
                entity["field_contract_overrides"] = overrides
            for field in entity["fields"]:
                for prop in ("data_type", "required", "mapping_ids"):
                    field.pop(prop, None)
    raw["mapped_field_contract"] = (
        "When mapped_field_contracts is true, use field_contract_overrides by "
        "field name where listed. For every other field, read data_type and "
        "required from the approved Field mapping target by entity_id and name. "
        "Mapping IDs are its binding IDs in order."
    )
    (projected,) = design_prompt_sources(
        (replace(current, content=packed_evidence(raw), evidence_index=None),)
    )
    return (
        projected
        if len(projected.content.encode()) < len(current.content.encode())
        else current
    )
