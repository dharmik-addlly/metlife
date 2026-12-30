"""Check ER field writes and deletion rules against the approved flow.

Report missing creation values and group dependent records by the parent being deleted.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from core.v1.services.data_design.rendering import ModelValidationError
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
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
class CreationGap:
    """Keep a precise generated field only when the declared writer is unambiguous."""

    message: str
    generated_write: GeneratedCreationField | None = None


class FlowRevisionRequired(ConflictError):
    """A required field is missing from an approved creation path."""

    generated_write_reference: dict | None = None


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


def deletion_gaps(model: EntityRelationshipDesign, flow: DataFlowDesign) -> list[str]:
    """Group unresolved dependent records by deleted parent, including legacy flows."""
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
                gaps.append(
                    CreationGap(
                        f"{step.step_id} cites unknown {entity} fields "
                        f"{sorted(unknown)}."
                    )
                )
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
