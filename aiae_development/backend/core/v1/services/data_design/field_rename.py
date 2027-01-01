"""Carry a single mapped field rename through the normal Data Design reviews.

Preserves approved lineage, mapping contracts, and review gates without
mutating prior snapshots.
"""

from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScope
from core.v1.services.data_design.evidence import DataDesignEvidence
from core.v1.services.data_design.schemas import (
    DataFlowDesign,
    EntityRelationshipDesign,
    MappingFeasibilityDesign,
)
from core.v1.services.data_design.specs import (
    FLOW_SPEC,
    MAPPING_SPEC,
    MODEL_SPEC,
    DataDesignSpec,
)
from core.v1.services.lifecycle.evidence_queries import approved_input
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.lifecycle.reopening import reopen_artifact_for_qa
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.data_design import DataDesignStep, ReviseDataDesignAction
from model.database.v1 import AuditEvent, Execution, Message
from utils.v1.errors import ConflictError
from utils.v1.section_access import require_section_editor


class FieldRenameEntry(BaseModel):
    """Describe one entity field rename while preserving referencing FK names."""

    entity_id: str
    old: str
    new: str


class FieldRename(BaseModel):
    """Pin one or more entities and every prior version to the user's request."""

    entity_id: str
    old: str
    new: str
    prior: dict[str, UUID]
    entries: list[FieldRenameEntry] | None = None

    def _pairs(self) -> list[FieldRenameEntry]:
        """Return normalized rename pairs keeping legacy single-field events valid."""
        if self.entries:
            return self.entries
        return [FieldRenameEntry(entity_id=self.entity_id, old=self.old, new=self.new)]

    def apply(self, design: BaseModel, *, mapping_id: UUID | None = None) -> None:
        """Apply approved field rename(s) while preserving referencing FK names."""
        pairs = self._pairs()
        by_entity = {entry.entity_id: entry for entry in pairs}

        def renamed(entity_id: str, field: str) -> str:
            """Replace the original field name when it matches the entity target."""
            entry = by_entity.get(entity_id)
            return entry.new if entry and field == entry.old else field

        if isinstance(design, DataFlowDesign):
            for step in design.steps:
                for citation in step.evidence:
                    if (
                        mapping_id
                        and citation.artifact_id == self.prior[MAPPING_SPEC.kind]
                    ):
                        citation.artifact_id = mapping_id
                for write in step.record_writes:
                    if write.entity_id in by_entity:
                        write.fields = [
                            renamed(write.entity_id, field) for field in write.fields
                        ]
            return

        if isinstance(design, MappingFeasibilityDesign):
            entities = design.target_entities
            for mapping in design.mappings:
                if mapping.target_entity_id in by_entity:
                    mapping.target_field = renamed(
                        mapping.target_entity_id, mapping.target_field
                    )
        elif isinstance(design, EntityRelationshipDesign):
            entities = design.entities
            for relation in design.relationships:
                if relation.from_entity_id in by_entity:
                    relation.from_field = renamed(
                        relation.from_entity_id, relation.from_field
                    )
                if relation.to_entity_id in by_entity:
                    relation.to_field = renamed(
                        relation.to_entity_id, relation.to_field
                    )
            for record in design.recovery_records:
                if record.entity_id in by_entity:
                    record.identity_fields = [
                        renamed(record.entity_id, field)
                        for field in record.identity_fields
                    ]
        else:
            raise ConflictError("This design does not support a field rename.")

        entities_by_id = {item.entity_id: item for item in entities}
        for entry in pairs:
            entity = entities_by_id.get(entry.entity_id)
            if entity is None or not any(
                field.name == entry.old for field in entity.fields
            ):
                raise ConflictError(
                    "The original field is missing from the current design."
                )
            if any(
                field.name.casefold() == entry.new.casefold()
                and field.name != entry.old
                for field in entity.fields
            ):
                raise ConflictError(
                    f"{entity.name} already has a field named {entry.new}."
                )
            for field in entity.fields:
                if field.name == entry.old:
                    field.name = entry.new
            if isinstance(design, EntityRelationshipDesign):
                for rule in entity.unique_rules:
                    rule.fields = [
                        entry.new if field == entry.old else field
                        for field in rule.fields
                    ]


async def queue_field_rename(
    session: AsyncSession,
    principal: CurrentPrincipal,
    scope: ConversationScope,
    storage: ArtifactStorage,
    turn: Message,
    model_id: UUID,
    names: tuple[str, str],
) -> tuple[UUID, str]:
    """Validate a linked edit and enqueue it atomically with the assistant reply."""
    from core.v1.services.agents.jobs.service import AgentRunService

    system_id = scope.system.id
    version_id = scope.system.working_version_id
    prior = {}
    designs = {}
    for spec in (MODEL_SPEC, MAPPING_SPEC, FLOW_SPEC):
        require_section_editor(scope, principal, spec.kind)
        artifact, obj = await approved_input(session, system_id, version_id, spec.kind)
        prior[spec.kind] = artifact.id
        designs[spec.kind] = spec.schema.model_validate_json(
            await ArtifactEvidenceService.read_verified(storage, obj)
        )
    if prior[MODEL_SPEC.kind] != model_id:
        raise ConflictError("Open the latest ER diagram before renaming a field.")
    target, new = names
    qualifier, _, old = target.rpartition(".")
    matches = [
        entity
        for entity in designs[MODEL_SPEC.kind].entities
        if (
            not qualifier
            or qualifier.casefold()
            in {entity.name.casefold(), entity.entity_id.casefold()}
        )
        and any(field.name == old for field in entity.fields)
    ]
    if not matches:
        raise ConflictError(f"I couldn’t find {target} in the approved ER diagram.")
    if len(matches) > 1:
        raise ConflictError(
            "Which field should I rename? Choose "
            + " or ".join(f"{entity.name}.{old}" for entity in matches)
            + "."
        )
    if old == new:
        raise ConflictError(f"The field is already named {new}.")
    entity = matches[0]
    change = FieldRename(entity_id=entity.entity_id, old=old, new=new, prior=prior)
    for design in designs.values():
        change.apply(design)
    description = f"Rename {entity.name}.{old} to {new}."
    correlation = uuid4()
    reopened = await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        model_id,
        description,
        correlation,
        artifact_kind=MODEL_SPEC.kind,
        field_rename=change.model_dump(mode="json"),
    )
    # Submission refreshes the system under lock. Persist the stage change first
    # even when the worker session has autoflush disabled.
    await session.flush()
    run = await AgentRunService.submit(
        session,
        principal,
        system_id,
        ReviseDataDesignAction(
            action="revise_data_design",
            step=DataDesignStep.MAPPING,
            conversation_id=UUID(reopened["conversation_id"]),
        ),
        correlation,
        idempotency_key=f"chat-change-{turn.id}",
        commit=False,
    )
    return run.id, description


async def queue_bulk_pk_rename(
    session: AsyncSession,
    principal: CurrentPrincipal,
    scope: ConversationScope,
    storage: ArtifactStorage,
    turn: Message,
    model_id: UUID,
    new_name: str,
) -> tuple[UUID, str] | None:
    """Rename single-column PKs to new_name, preserving referencing FK names."""
    from core.v1.services.agents.jobs.service import AgentRunService

    system_id = scope.system.id
    version_id = scope.system.working_version_id
    prior = {}
    designs = {}
    for spec in (MODEL_SPEC, MAPPING_SPEC, FLOW_SPEC):
        require_section_editor(scope, principal, spec.kind)
        artifact, obj = await approved_input(session, system_id, version_id, spec.kind)
        prior[spec.kind] = artifact.id
        designs[spec.kind] = spec.schema.model_validate_json(
            await ArtifactEvidenceService.read_verified(storage, obj)
        )
    if prior[MODEL_SPEC.kind] != model_id:
        raise ConflictError("Open the latest ER diagram before renaming primary keys.")
    entries: list[FieldRenameEntry] = []
    skipped_composite: list[str] = []
    pk_found = 0
    for entity in designs[MODEL_SPEC.kind].entities:
        primary_fields = [field for field in entity.fields if field.primary_key]
        if len(primary_fields) == 0:
            continue
        pk_found += 1
        if len(primary_fields) > 1:
            skipped_composite.append(entity.name)
            continue
        pk = primary_fields[0]
        if pk.name == new_name:
            continue
        entries.append(
            FieldRenameEntry(entity_id=entity.entity_id, old=pk.name, new=new_name)
        )
    if not entries:
        if pk_found == 0:
            return None
        if skipped_composite:
            raise ConflictError(
                f"Only composite primary keys remain ({', '.join(skipped_composite)}). "
                "Specify individual column renames."
            )
        raise ConflictError(
            f"Every single-column primary key is already named {new_name}."
        )
    first = entries[0]
    change = FieldRename(
        entity_id=first.entity_id,
        old=first.old,
        new=first.new,
        prior=prior,
        entries=entries,
    )
    for design in designs.values():
        change.apply(design)
    names_summary = ", ".join(f"{e.old}->{e.new}" for e in entries[:5])
    if len(entries) > 5:
        names_summary += f" (+{len(entries) - 5} more)"
    description = (
        f"Rename primary key on {len(entries)} table(s) to {new_name} "
        f"({names_summary}) while keeping foreign key names unchanged."
    )
    correlation = uuid4()
    reopened = await reopen_artifact_for_qa(
        session,
        principal,
        system_id,
        model_id,
        description,
        correlation,
        artifact_kind=MODEL_SPEC.kind,
        field_rename=change.model_dump(mode="json"),
    )
    await session.flush()
    run = await AgentRunService.submit(
        session,
        principal,
        system_id,
        ReviseDataDesignAction(
            action="revise_data_design",
            step=DataDesignStep.MAPPING,
            conversation_id=UUID(reopened["conversation_id"]),
        ),
        correlation,
        idempotency_key=f"chat-change-{turn.id}",
        commit=False,
    )
    return run.id, description


async def rename_candidate(
    session: AsyncSession,
    system_id: UUID,
    conversation_id: UUID,
    correlation_id: UUID,
    spec: DataDesignSpec,
    evidence: DataDesignEvidence,
) -> BaseModel | None:
    """Follow the exact mapping execution through its approved downstream inputs."""
    if not evidence.prior or spec not in (MAPPING_SPEC, FLOW_SPEC, MODEL_SPEC):
        return None
    query = select(AuditEvent).where(
        AuditEvent.system_id == system_id,
        AuditEvent.event_type == "data_model.field_rename",
    )
    mapping_id = None
    if spec == MAPPING_SPEC:
        query = query.where(AuditEvent.correlation_id == correlation_id)
    else:
        mapping = next(
            item
            for item in evidence.inputs
            if item.source.category == MAPPING_SPEC.kind
        )
        mapping_id = mapping.artifact_id
        query = query.join(
            Execution, Execution.correlation_id == AuditEvent.correlation_id
        ).where(
            Execution.system_id == system_id,
            Execution.thread_id == str(conversation_id),
            Execution.output_artifact_id == mapping.artifact_id,
            Execution.run_type == MAPPING_SPEC.kind,
            Execution.status == "succeeded",
        )
    event = await session.scalar(query)
    if event is None:
        return None
    change = FieldRename.model_validate(event.details)
    if evidence.prior.artifact_id != change.prior[spec.kind]:
        if spec == MAPPING_SPEC:
            raise ConflictError("The mapping changed before the rename could start.")
        return None
    if spec != MAPPING_SPEC and await session.scalar(
        select(Message.id)
        .where(
            Message.conversation_id == conversation_id,
            Message.body.startswith(f"[data_design:{spec.step.value}] "),
            Message.created_at > event.occurred_at,
        )
        .limit(1)
    ):
        return None
    candidate = spec.schema.model_validate_json(evidence.prior.source.content)
    change.apply(candidate, mapping_id=mapping_id)
    return candidate
