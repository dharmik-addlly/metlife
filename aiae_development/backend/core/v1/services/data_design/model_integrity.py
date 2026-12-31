"""Check ER field writes and deletion rules against the approved flow.

Report missing creation values and group dependent records by the parent being deleted.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import Self

from pydantic import BaseModel, ConfigDict

from core.v1.services.data_design.rendering import (
    ModelValidationError,
    field_contract_changes,
)
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    Entity,
    EntityField,
    EntityRelationshipDesign,
    MappingBlocker,
    MappingFeasibilityDesign,
    UniqueRule,
)
from utils.v1.errors import ConflictError


class GeneratedCreationField(BaseModel):
    """One required application value missing from an existing create."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    step_id: str
    entity_id: str
    field: str
    source_id: str


@dataclass(frozen=True, slots=True)
class VerifiedERWrite:
    """A generated field from the ER checkpoint that established an approved write."""

    change: GeneratedCreationField
    definition: EntityField
    keys: dict[str, tuple[bool, bool, tuple[str, ...]]]
    rules: tuple[UniqueRule, ...]
    original_flow_id: str
    current_flow_id: str

    checkpoint: str = ""
    model_sha256: str = ""
    writer_sha256: str = ""
    er_comment_sha256: str = ""

    @classmethod
    def from_entity(
        cls,
        change: GeneratedCreationField,
        entity: Entity,
        original_flow_id: str,
        current_flow_id: str,
        checkpoint: str = "",
        model_sha256: str = "",
        writer_sha256: str = "",
    ) -> Self:
        """Keep only the field and key constraints needed for reconciliation."""
        return cls(
            change,
            next(f for f in entity.fields if f.name == change.field),
            {
                f.name: (f.primary_key, f.unique, tuple(f.mapping_ids))
                for f in entity.fields
            },
            tuple(
                r
                for r in entity.unique_rules
                if change.field in r.fields or len(r.fields) == 1
            ),
            original_flow_id,
            current_flow_id,
            checkpoint,
            model_sha256,
            writer_sha256,
        )

    @staticmethod
    def writer_hash(graph: DataFlowDesign, change: GeneratedCreationField) -> str:
        """Bind all declared writers for the entity, including their behavior."""
        steps = [
            step.model_dump_json()
            for step in graph.steps
            if any(w.entity_id == change.entity_id for w in step.record_writes)
        ]
        return hashlib.sha256("\n".join(steps).encode()).hexdigest()

    def restore(self, model: EntityRelationshipDesign) -> EntityRelationshipDesign:
        """Restore the proven field and its key constraints on the current candidate."""
        target = next(
            (e for e in model.entities if e.entity_id == self.change.entity_id), None
        )
        if target is None:
            return model
        definition = self.definition
        restored = definition.model_copy(
            update={
                "source_references": [
                    self.current_flow_id if ref == self.original_flow_id else ref
                    for ref in definition.source_references
                ]
            }
        )
        existing = next((f for f in target.fields if f.name == restored.name), None)
        if existing is not None and (
            existing.generated_by != restored.generated_by
            or existing.mapping_ids != restored.mapping_ids
            or existing.data_type != restored.data_type
            or existing.required != restored.required
        ):
            # An incompatible declaration needs semantic review.
            return model
        fields = []
        displaced = set()
        for field in target.fields:
            if field.name == restored.name:
                fields.append(
                    field.model_copy(
                        update={
                            "primary_key": restored.primary_key,
                            "unique": restored.unique,
                        }
                    )
                )
                continue
            old = self.keys.get(field.name)
            if restored.primary_key and field.primary_key and old is None:
                raise ModelValidationError(
                    f"Reconcile {target.entity_id}.{field.name} with the "
                    f"approved writer's primary key {restored.name}.",
                    {target.entity_id},
                )
            # Only displace a different key on the same verified mapped field.
            # This also covers an unconditional unique rule without a PK flag.
            if restored.primary_key and old and tuple(field.mapping_ids) == old[2]:
                primary, unique, _ = old
                if not primary and not unique:
                    displaced.add(field.name)
                if (field.primary_key and not primary) or (field.unique and not unique):
                    field = field.model_copy(
                        update={
                            "primary_key": field.primary_key and primary,
                            "unique": field.unique and unique,
                        }
                    )
            fields.append(field)
        rules = [
            rule
            for rule in target.unique_rules
            if not (
                rule.condition is None
                and len(rule.fields) == 1
                and rule.fields[0] in displaced
                and rule not in self.rules
            )
        ]
        rules.extend(
            r for r in self.rules if restored.name in r.fields and r not in rules
        )
        if existing is None:
            fields.append(restored)
        if fields == target.fields and rules == target.unique_rules:
            return model
        updated = target.model_copy(update={"fields": fields, "unique_rules": rules})
        return model.model_copy(
            update={"entities": [updated if e is target else e for e in model.entities]}
        )


@dataclass(frozen=True, slots=True)
class CreationGap:
    """Keep a precise generated field only when the declared writer is unambiguous."""

    message: str
    generated_write: GeneratedCreationField | None = None


class FlowRevisionRequired(ConflictError):
    """A required field is missing from an approved creation path."""

    generated_write_reference: dict | None = None

    @classmethod
    def from_gaps(cls, gaps: list[CreationGap]) -> FlowRevisionRequired:
        """Keep the same diagnostic across the ER and Flow sides of the handoff."""
        return cls(
            "Correct and approve the creation steps. "
            + " ".join(g.message for g in gaps)
        )

    @property
    def diagnosis(self) -> str:
        """Identify the exact ER failure recorded by the graph."""
        return hashlib.sha256(self.message.encode()).hexdigest()


def apply_generated_write(
    flow: DataFlowDesign, change: GeneratedCreationField
) -> DataFlowDesign | None:
    """Append exactly one field to a unique declared create on a private copy."""
    proposal = flow.model_copy(deep=True)
    steps = [step for step in proposal.steps if step.step_id == change.step_id]
    if len(steps) != 1:
        return None
    writes = [w for w in steps[0].record_writes if w.entity_id == change.entity_id]
    if (
        len(writes) != 1
        or writes[0].operation != "create"
        or change.field in writes[0].fields
    ):
        return None
    writes[0].fields.append(change.field)
    return proposal


def prepare_model_review(
    model: EntityRelationshipDesign,
    mapping: MappingFeasibilityDesign,
    flow: DataFlowDesign,
) -> tuple[EntityRelationshipDesign, list[CreationGap], list[str]]:
    """Reconcile an ER draft with approved writes before rendering and review."""
    if model.mapping_blockers:
        return model, [], []
    gaps = creation_issues(
        model,
        flow,
        {e.entity_id: {f.name for f in e.fields} for e in mapping.target_entities},
        require_model_fields=True,
    )
    questions = deletion_gaps(model, flow)
    if questions:
        pending = list(dict.fromkeys([*model.unresolved_questions, *questions]))
        if pending != model.unresolved_questions:
            model = model.model_copy(update={"unresolved_questions": pending})
    elif not gaps and (blocker := parent_mapping_blocker(model, mapping, flow)):
        model = model.model_copy(update={"mapping_blockers": [blocker]})
    return model, gaps, questions


def parent_mapping_blocker(
    model: EntityRelationshipDesign,
    mapping: MappingFeasibilityDesign,
    flow: DataFlowDesign,
) -> MappingBlocker | None:
    """Send a proposed nullable parent link to independent review with its writer."""
    approved = {
        (entity.entity_id, field.name): (field.data_type, field.required)
        for entity in mapping.target_entities
        for field in entity.fields
    }
    changes = field_contract_changes(model, approved)
    # A blocker suspends the contract check for the whole draft. Never use one
    # to hide a second discrepancy or an unsupported change of type.
    if len(changes) != 1:
        return None
    child, field = changes[0]
    data_type, required = approved[child, field.name]
    if (
        not required
        or field.required is not False
        or field.evidence_status != "proposed"
        or field.generated_by
        or field.primary_key
        or field.mapping_ids
        or any(
            m.target_entity_id == child and m.target_field == field.name
            for m in mapping.mappings
        )
        or data_type.casefold() != field.data_type.casefold()
    ):
        return None
    links = [
        r
        for r in model.relationships
        if r.to_entity_id == child and r.to_field == field.name
    ]
    if len(links) != 1:
        return None
    link = links[0]
    parent = link.from_entity_id
    if (
        parent == child
        or link.status != "supported"
        or link.cardinality not in {"one_to_many", "one_to_one"}
        or link.from_minimum != 0
    ):
        return None
    inputs = {parent} | {
        m.mapping_id
        for m in mapping.mappings
        if m.target_entity_id == parent and m.target_field == link.from_field
    }
    parent_writers, key_writers, child_writers = set(), set(), set()
    for step in flow.steps:
        for write in step.record_writes:
            if write.operation != "create":
                continue
            if write.entity_id == parent:
                parent_writers.add(step.step_id)
                if link.from_field in write.fields:
                    key_writers.add(step.step_id)
            elif (
                write.entity_id == child
                and field.name in write.fields
                and not inputs.intersection(step.input_ids)
            ):
                child_writers.add(step.step_id)
    # Required landmarks precede a sole result. Their order relative to each
    # other cannot be inferred from the list or from step numbers.
    for run in flow.scenario_runs():
        if len(run.result_step_ids) != 1 or not re.fullmatch(
            r"REQ-\d{3,6}-SC-\d{2,6}", run.scenario_id
        ):
            continue
        outcome = run.result_step_ids[0]
        earlier = [run.trigger_step_id, *run.required_step_ids]
        if outcome not in key_writers or parent_writers.intersection(earlier):
            continue
        for writer in earlier:
            if writer in child_writers:
                return MappingBlocker(
                    flow_step_id=writer,
                    reason=(
                        f"Field Mapping requires {child}.{field.name}. "
                        f"{run.scenario_id} creates {child} at {writer} before "
                        f"{parent} creation at {outcome}. Review allowing null "
                        f"until the parent is linked under {link.relationship_id}."
                    ),
                )
    return None


def _deleted_entities(flow: DataFlowDesign) -> set[str]:
    """Return the actual targets of permanent deletion, including legacy steps."""
    deleted = {
        write.entity_id
        for step in flow.steps
        for write in step.record_writes
        if write.operation == "delete"
    }
    for step in flow.steps:
        if not step.record_writes and re.search(
            r"\b(?:permanently delete|permanent deletion|hard delete|purge)\b",
            step.name,
            re.I,
        ):
            deleted.update(step.output_ids)
    return deleted


_DELETE_QUESTION = re.compile(
    r"\b(?:delet(?:e[ds]?|ing|ions?)|purge[ds]?|on_delete|cascade|"
    r"retain_parent|retain_identifier)\b",
    re.I,
)


def needs_deletion_question_review(
    questions: list[str], required: list[str], flow: DataFlowDesign
) -> bool:
    """Send speculative deletion questions to independent evidence review."""
    unverified = [
        q for q in questions if q not in required and _DELETE_QUESTION.search(q)
    ]
    if not unverified:
        return False
    deleted = _deleted_entities(flow)
    # The renderer supplies canonical, named questions for required child links.
    # A child mentioned in a hypothetical must not stand in for a deleted
    # parent. Ambiguous or source-only policies go through evidence review.
    for question in unverified:
        ids = set(re.findall(r"\bENT-\d+\b", question))
        if len(ids) != 1 or not ids <= deleted:
            return True
    return False


def deletion_gaps(model: EntityRelationshipDesign, flow: DataFlowDesign) -> list[str]:
    """Group unresolved dependent records by deleted parent, including legacy flows."""
    deleted = _deleted_entities(flow)
    entities = {entity.entity_id: entity for entity in model.entities}
    questions = {}
    for link in model.relationships:
        if link.from_entity_id not in deleted:
            continue
        child = entities.get(link.to_entity_id)
        field = (
            next((f for f in child.fields if f.name == link.to_field), None)
            if child
            else None
        )
        if field is None or link.from_entity_id not in entities:
            raise ModelValidationError(
                f"{link.relationship_id}: check its entity and field endpoints.",
                {link.from_entity_id, link.to_entity_id},
            )
        if link.on_delete == "set_null" and (field.required or link.from_minimum == 1):
            raise ModelValidationError(
                f"{link.relationship_id}: a required link cannot be cleared.",
                {link.from_entity_id, link.to_entity_id},
            )
        if link.on_delete == "retain_identifier" and link.from_minimum == 1:
            raise ModelValidationError(
                f"{link.relationship_id}: retained IDs need an optional parent.",
                {link.from_entity_id, link.to_entity_id},
            )
        # A required foreign key explains the link, not permission to erase
        # dependent records. Independent review checks the cited authority.
        unsupported_cascade = link.on_delete == "cascade" and not any(
            ref.strip() for ref in link.source_references
        )
        if unsupported_cascade or (
            (field.required or link.from_minimum == 1) and link.on_delete is None
        ):
            questions.setdefault(link.from_entity_id, []).append(
                f"{child.name} ({link.relationship_id})"
            )
    return [
        f"When {entities[parent].name} is permanently deleted, how should "
        f"{', '.join(children)} be handled? Specify which records are deleted, "
        "retained by ID, linked to a minimal parent, or prevent deletion."
        for parent, children in questions.items()
    ]


def creation_issues(
    model: EntityRelationshipDesign,
    flow: DataFlowDesign,
    approved_fields: dict[str, set[str]],
    *,
    require_model_fields: bool = False,
) -> list[CreationGap]:
    """Require all mandatory values in each declared create, including new fields."""
    required = {
        e.entity_id: {f.name for f in e.fields if f.required} for e in model.entities
    }
    fields = {e.entity_id: {f.name: f for f in e.fields} for e in model.entities}
    gaps = []
    for step in flow.steps:
        for write in step.record_writes:
            if write.operation == "delete":
                continue
            entity = write.entity_id
            if entity not in fields:
                raise ModelValidationError(
                    f"{step.step_id}: unknown write target {entity}.", {entity}
                )
            missing = (
                required[entity] - set(write.fields)
                if write.operation == "create"
                else set()
            )
            if missing:
                generated = None
                if len(missing) == 1:
                    name = next(iter(missing))
                    field = fields[entity][name]
                    if (
                        field.generated_by
                        and field.generated_by.step_ids == [step.step_id]
                        and field.evidence_status == "proposed"
                        and not field.mapping_ids
                        and name not in approved_fields.get(entity, set())
                        and sum(w.entity_id == entity for w in step.record_writes) == 1
                    ):
                        generated = GeneratedCreationField(
                            step_id=step.step_id,
                            entity_id=entity,
                            field=name,
                            source_id=field.generated_by.source_id,
                        )
                gaps.append(
                    CreationGap(
                        f"{step.step_id} creates {entity} without {sorted(missing)}.",
                        generated,
                    )
                )
            if unknown := set(write.fields) - fields[entity].keys():
                detail = (
                    f"{step.step_id} cites unknown {entity} fields {sorted(unknown)}."
                )
                if require_model_fields:
                    raise ModelValidationError(
                        "Restore the fields written by the approved Data Flow "
                        f"in the ER model. {detail}",
                        {entity},
                    )
                gaps.append(CreationGap(detail))
        # Older graphs declare only their output IDs. For a newly mandatory
        # extension, require explicit evidence from the actual creation step.
        if step.record_writes or not re.search(
            r"\b(?:create|creates|creating|creation|new)\b",
            f"{step.name} {step.description}",
            re.I,
        ):
            continue
        for entity in set(step.output_ids) & required.keys():
            added = required[entity] - approved_fields.get(entity, set())
            if not added:
                continue
            evidence = " ".join([step.description, *step.rules])
            missing = {
                name
                for name in added
                if not re.search(rf"\b{re.escape(name)}\b", evidence, re.I)
            }
            if missing:
                checks = [
                    p.step_id
                    for p in flow.steps
                    if entity in p.input_ids
                    and any(t.to_step_id == step.step_id for t in p.transitions)
                ]
                preceding = f"Update checks {', '.join(checks)}. " if checks else ""
                gaps.append(
                    CreationGap(
                        f"{step.step_id} must set {entity}."
                        f"{', '.join(sorted(missing))} on creation. {preceding}"
                        "List creation fields in record_writes."
                    )
                )
    return gaps


def creation_gaps(
    model: EntityRelationshipDesign,
    flow: DataFlowDesign,
    approved_fields: dict[str, set[str]],
) -> list[str]:
    """Describe all creation issues for callers that only display feedback."""
    return [issue.message for issue in creation_issues(model, flow, approved_fields)]
