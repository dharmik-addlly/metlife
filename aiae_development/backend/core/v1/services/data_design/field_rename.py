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


class FieldRename(BaseModel):
    """Pin the entity and every prior version to the user's request."""

    entity_id: str
    old: str
    new: str
    prior: dict[str, UUID]

    def apply(self, design: BaseModel, *, mapping_id: UUID | None = None) -> None:
        """Apply the approved field rename across a compatible design artifact."""

        def renamed(field: str) -> str:
            """Replace the original field name when it matches the rename target."""
            return self.new if field == self.old else field

        if isinstance(design, DataFlowDesign):
            for step in design.steps:
                for citation in step.evidence:
                    if (
                        mapping_id
                        and citation.artifact_id == self.prior[MAPPING_SPEC.kind]
                    ):
                        citation.artifact_id = mapping_id
                for write in step.record_writes:
                    if write.entity_id == self.entity_id:
                        write.fields = [renamed(field) for field in write.fields]
            return

        if isinstance(design, MappingFeasibilityDesign):
            entities = design.target_entities
            for mapping in design.mappings:
                if mapping.target_entity_id == self.entity_id:
                    mapping.target_field = renamed(mapping.target_field)
        elif isinstance(design, EntityRelationshipDesign):
            entities = design.entities
            for relation in design.relationships:
                if relation.from_entity_id == self.entity_id:
                    relation.from_field = renamed(relation.from_field)
                if relation.to_entity_id == self.entity_id:
                    relation.to_field = renamed(relation.to_field)
            for record in design.recovery_records:
                if record.entity_id == self.entity_id:
                    record.identity_fields = [
                        renamed(field) for field in record.identity_fields
                    ]
        else:
            raise ConflictError("This design does not support a field rename.")

        entity = next(
            (item for item in entities if item.entity_id == self.entity_id), None
        )
        if entity is None or not any(field.name == self.old for field in entity.fields):
            raise ConflictError(
                "The original field is missing from the current design."
            )
        if any(
            field.name.casefold() == self.new.casefold() and field.name != self.old
            for field in entity.fields
        ):
            raise ConflictError(f"{entity.name} already has a field named {self.new}.")
        for field in entity.fields:
            field.name = renamed(field.name)
        if isinstance(design, EntityRelationshipDesign):
            for rule in entity.unique_rules:
                rule.fields = [renamed(field) for field in rule.fields]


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
