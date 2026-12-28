"""Ask for ER decisions once, then join them to the approved mapping by name.

Use compact field decisions for large new diagrams. Keep full models for
resumed drafts and corrections so existing choices survive a retry.
"""

import hashlib
from collections import defaultdict
from dataclasses import replace
from typing import Annotated

from pydantic import Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.data_design.rendering import ModelValidationError
from core.v1.services.data_design.schemas import (
    Entity,
    EntityField,
    EntityRelationshipDesign,
    EntityRules,
    FieldDecision,
    MappingFeasibilityDesign,
    ModelDetails,
)


class QuestionDraft(AIResult[EntityRelationshipDesign]):
    """A structurally valid question draft awaiting independent review."""


class MappedField(FieldDecision):
    """Record design decisions for a field defined by the approved mapping."""

    rationale: str | None = Field(default=None, min_length=1, max_length=500)
    same_decision_for: list[Annotated[str, Field(min_length=1, max_length=120)]] = (
        Field(default_factory=list, exclude_if=lambda names: not names)
    )


class EntityDecisions(EntityRules):
    """Separate mapped field decisions from fully specified additional fields."""

    fields: list[MappedField]
    additional_fields: list[EntityField] = Field(default_factory=list)


class ModelDecisions(ModelDetails):
    """Collect entity decisions for expansion against the approved mapping."""

    entities: list[EntityDecisions]


def expand_model(
    draft: ModelDecisions, mapping: MappingFeasibilityDesign
) -> EntityRelationshipDesign:
    """Never infer keys, evidence, classifications or new fields from names."""
    targets = {e.entity_id: e for e in mapping.target_entities}
    bindings = defaultdict(list)
    for row in mapping.mappings:
        bindings[row.target_entity_id, row.target_field].append(row.mapping_id)
    entities = []
    for item in draft.entities:
        key = item.entity_id
        target = targets.get(key)
        if not target:
            raise ModelValidationError(f"{key} is not an approved entity.", {key})
        approved = {f.name: f for f in target.fields}
        fields = []
        for choice in item.fields:
            names = [choice.name, *choice.same_decision_for]
            if choice.same_decision_for and (
                choice.primary_key
                or choice.unique
                or choice.evidence_status != "approved"
                or choice.source_references
                or choice.rationale is not None
                or any(not bindings.get((key, name)) for name in names)
            ):
                raise ModelValidationError(
                    f"{key}.{choice.name}: supply separate decisions for keys, "
                    "unmapped fields, overrides and independent evidence.",
                    {key},
                )
            decision = choice.model_dump(
                exclude={"name", "rationale", "same_decision_for"}
            )
            for name in names:
                field = approved.get(name)
                if not field:
                    raise ModelValidationError(
                        f"{key}.{name} is not mapped. Supply new fields in full.",
                        {key},
                    )
                fields.append(
                    EntityField(
                        **decision,
                        name=name,
                        data_type=field.data_type,
                        required=field.required,
                        mapping_ids=bindings[key, name],
                        rationale=choice.rationale or field.business_meaning,
                    )
                )
        if any(choice.same_decision_for for choice in item.fields) and (
            len(fields) != len(approved) or {f.name for f in fields} != approved.keys()
        ):
            raise ModelValidationError(
                f"{key}: name each mapped field exactly once across all decisions.",
                {key},
            )
        if not fields or any(f.name in approved for f in item.additional_fields):
            raise ModelValidationError(
                f"List mapped {key} fields once, outside additional_fields.",
                {key},
            )
        entities.append(
            Entity(
                **item.model_dump(exclude={"fields", "additional_fields"}),
                name=target.name,
                purpose=target.purpose,
                fields=fields + item.additional_fields,
            )
        )
    return EntityRelationshipDesign(
        **draft.model_dump(exclude={"entities"}), entities=entities
    )


async def generate_design(
    provider: AIProvider, request: AIRequest, mapping: MappingFeasibilityDesign | None
) -> AIResult:
    """Only compact fresh large models. Checkpoints and revisions use full models."""
    if (
        mapping is None
        or request.recovery
        or sum(len(t.fields) for t in mapping.target_entities) <= 32
        or any(not t.fields for t in mapping.target_entities)
    ):
        return await provider.generate(request)
    compact = replace(
        request,
        response_schema=ModelDecisions,
        system_instruction=request.system_instruction
        + "\n\n"
        + render_prompt("data_design/generation_messages", "mapped_field_decisions"),
    )
    result = await provider.generate(compact)
    model = expand_model(result.output, mapping)
    return replace(
        result,
        output=model,
        response_hash=hashlib.sha256(model.model_dump_json().encode()).hexdigest(),
    )
