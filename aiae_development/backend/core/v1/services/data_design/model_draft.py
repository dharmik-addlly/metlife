"""Ask for ER decisions once, then join them to the approved mapping by name.

Use compact field decisions for large new diagrams. Keep full models for
resumed drafts and corrections so existing choices survive a retry.
"""

import hashlib
import json
from collections import defaultdict
from dataclasses import replace
from typing import Annotated

from pydantic import Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.flow_scope import (
    approved_paths,
    pack_request_routes,
    scoped_path_baseline,
)
from core.v1.services.data_design.rendering import ModelValidationError
from core.v1.services.data_design.schemas import (
    Entity,
    EntityField,
    EntityRelationshipDesign,
    EntityRules,
    FieldDecision,
    MappingFeasibilityDesign,
    ModelDetails,
    TargetEntity,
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


class EntityCorrections(StructuredOutput):
    """Replace only the rejected compact entity decisions."""

    entities: list[EntityDecisions] = Field(min_length=1)


class LocalDecisionError(ModelValidationError):
    """Keep the original graph when only a minority of entity decisions failed."""

    def __init__(self, draft: ModelDecisions, issues: dict[str, str]) -> None:
        """Collect all affected tables before the next normal repair attempt."""
        super().__init__(" ".join(issues.values()), set(issues))
        self.draft = draft

    async def correct(
        self,
        provider: AIProvider,
        request: AIRequest,
        mapping: MappingFeasibilityDesign,
    ) -> AIResult:
        """Retain every untouched choice and verify the combined model from scratch."""
        affected = self.entities
        context = self.draft.model_copy(
            update={
                "entities": [e for e in self.draft.entities if e.entity_id in affected],
                "relationships": [
                    r
                    for r in self.draft.relationships
                    if r.from_entity_id in affected or r.to_entity_id in affected
                ],
            }
        )
        prompt = render_prompt(
            "data_design/generation_messages",
            "correct_entity_decisions",
            ids=json.dumps(sorted(affected)),
            issues=self.detail,
            draft=context.model_dump_json(),
        )
        result = await provider.generate(
            replace(
                pack_request_routes(request),
                response_schema=EntityCorrections,
                messages=(*request.messages, AIMessage("user", prompt)),
                recovery=True,
            )
        )
        changes = {e.entity_id: e for e in result.output.entities}
        if changes.keys() != affected or len(result.output.entities) != len(changes):
            raise ModelValidationError(
                "Replace each requested table exactly once and no others.", affected
            )
        # A missing table has no position in the draft. Keep the existing
        # order and append only those missing tables in approved mapping order.
        existing = {e.entity_id for e in self.draft.entities}
        entities = [changes.get(e.entity_id, e) for e in self.draft.entities]
        entities.extend(
            changes[target.entity_id]
            for target in mapping.target_entities
            if target.entity_id in changes and target.entity_id not in existing
        )
        merged = self.draft.model_copy(update={"entities": entities})
        return _expanded_result(result, merged, mapping)


def _expand_entity(
    item: EntityDecisions,
    target: TargetEntity,
    bindings: dict[tuple[str, str], list[str]],
) -> Entity:
    """Join only decisions that agree with the approved target contract."""
    key = item.entity_id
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
        decision = choice.model_dump(exclude={"name", "rationale", "same_decision_for"})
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
    if len(fields) != len(approved) or {f.name for f in fields} != approved.keys():
        raise ModelValidationError(
            f"{key}: name each mapped field exactly once across all decisions.",
            {key},
        )
    if not fields or any(f.name in approved for f in item.additional_fields):
        raise ModelValidationError(
            f"List mapped {key} fields once, outside additional_fields.",
            {key},
        )
    return Entity(
        **item.model_dump(exclude={"fields", "additional_fields"}),
        name=target.name,
        purpose=target.purpose,
        fields=fields + item.additional_fields,
    )


def expand_model(
    draft: ModelDecisions, mapping: MappingFeasibilityDesign
) -> EntityRelationshipDesign:
    """Never infer keys, evidence, classifications or new fields from names."""
    targets = {e.entity_id: e for e in mapping.target_entities}
    bindings = defaultdict(list)
    for row in mapping.mappings:
        bindings[row.target_entity_id, row.target_field].append(row.mapping_id)
    entities = []
    issues = {}
    received = set()
    for item in draft.entities:
        key = item.entity_id
        target = targets.get(key)
        if not target:
            raise ModelValidationError(f"{key} is not an approved entity.", {key})
        if key in received:
            raise ModelValidationError(f"{key} has duplicate decisions.", {key})
        received.add(key)
        try:
            entities.append(_expand_entity(item, target, bindings))
        except ModelValidationError as error:
            issues[key] = error.detail
    for key in targets.keys() - received:
        issues[key] = f"{key}: supply the missing approved entity decisions."
    if issues:
        # Ambiguous identity or broad damage needs the full recovery path.
        if (
            not draft.mapping_blockers
            and len(targets) == len(mapping.target_entities)
            and 2 * sum(len(targets[key].fields) for key in issues)
            <= sum(len(t.fields) for t in targets.values())
        ):
            raise LocalDecisionError(draft, issues)
        raise ModelValidationError(" ".join(issues.values()), set(issues))
    return EntityRelationshipDesign(
        **draft.model_dump(exclude={"entities"}), entities=entities
    )


def _model_sources(
    request: AIRequest, mapping: MappingFeasibilityDesign
) -> tuple[AISource, ...]:
    """Use approved workflow paths for a fresh model. Review uses the full baseline."""
    sources = request.sources
    flows = [s for s in sources if s.category == "data_flow_design"]
    baselines = [s for s in sources if s.category == "requirement_baseline"]
    if (
        len(flows) != 1
        or len(baselines) != 1
        or mapping.unresolved_questions
        or any(s.category.startswith("prior_") for s in sources)
    ):
        return sources
    required = {item.requirement_id for item in mapping.feature_feasibility}
    if len(required) != len(mapping.feature_feasibility):
        return sources
    try:
        paths = approved_paths(flows[0], require_outcomes=True)
        scoped = scoped_path_baseline(baselines[0], required, paths)
    except KeyError, TypeError, IndexError, ValueError, RecursionError, AttributeError:
        return sources
    return tuple(scoped if s is baselines[0] else s for s in sources)


def _mapped_field_decisions(mapping: MappingFeasibilityDesign) -> bool:
    """Inherit small contracts too when every approved field has a confirmed binding."""
    targets = [(e.entity_id, f.name) for e in mapping.target_entities for f in e.fields]
    if not targets or any(not e.fields for e in mapping.target_entities):
        return False
    if len(targets) > 32:
        return True
    return (
        not mapping.unresolved_questions
        and len(set(targets)) == len(targets)
        and all(row.status == "confirmed" for row in mapping.mappings)
        and set(targets)
        == {(r.target_entity_id, r.target_field) for r in mapping.mappings}
    )


def model_draft_request(
    request: AIRequest, mapping: MappingFeasibilityDesign | None
) -> AIRequest:
    """Scope approved paths before encoding routes for the ER writer."""
    if request.response_schema is not EntityRelationshipDesign:
        return request
    if (
        mapping is not None
        and not request.recovery
        and _mapped_field_decisions(mapping)
    ):
        request = replace(
            request,
            sources=_model_sources(request, mapping),
            response_schema=ModelDecisions,
            system_instruction=request.system_instruction
            + "\n\n"
            + render_prompt(
                "data_design/generation_messages", "mapped_field_decisions"
            ),
        )
    return pack_request_routes(request)


async def generate_design(
    provider: AIProvider, request: AIRequest, mapping: MappingFeasibilityDesign | None
) -> AIResult:
    """Expand field decisions only when the compact request was actually used."""
    draft = model_draft_request(request, mapping)
    result = await provider.generate(draft)
    if mapping is None or draft.response_schema is not ModelDecisions:
        return result
    return _expanded_result(result, result.output, mapping)


def _expanded_result(
    result: AIResult, decisions: ModelDecisions, mapping: MappingFeasibilityDesign
) -> AIResult:
    """Hash the complete validated expansion, including retained decisions."""
    model = expand_model(decisions, mapping)
    return replace(
        result,
        output=model,
        response_hash=hashlib.sha256(model.model_dump_json().encode()).hexdigest(),
    )
