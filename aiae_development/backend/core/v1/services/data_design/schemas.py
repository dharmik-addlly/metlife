"""Typed provider outputs for the four Data Design deliverables.

These schemas retain machine readable source, mapping, feasibility, flow and entity
relationships so the frontend can visualize approved designs without parsing prose.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field

from core.v1.services.agents.runtime.schemas import StructuredOutput


class SourceField(StructuredOutput):
    """Describe one field stated or observed in a candidate data source."""

    name: str = Field(min_length=1, max_length=120)
    business_meaning: str = Field(min_length=1, max_length=500)
    data_type: str = Field(min_length=1, max_length=80)
    availability: Literal["verified", "described", "unknown"]
    source_references: list[str] = Field(min_length=1)


class DataSource(StructuredOutput):
    """Describe one required or available source with access evidence."""

    source_id: str = Field(pattern=r"^SRC-[0-9]{3}$")
    origin: Literal["existing", "application_created"] = "existing"
    creation_authority: str | None = Field(default=None, min_length=20, max_length=1000)
    name: str = Field(min_length=1, max_length=160)
    source_type: Literal["database", "api", "file", "event_stream", "other"]
    system_name: str = Field(min_length=1, max_length=160)
    object_name: str | None = Field(default=None, max_length=160)
    direction: Literal["inbound", "outbound", "reference"]
    owner: str | None = Field(default=None, max_length=160)
    existence: Literal["verified", "described", "unknown", "missing"]
    access: Literal["available", "pending", "missing", "unknown"]
    sample_data: Literal["available", "missing", "unknown", "not_applicable"]
    fields: list[SourceField]
    gaps: list[str]
    source_references: list[str] = Field(min_length=1)


class NonDataRequirement(StructuredOutput):
    """Explain why one approved requirement has no operational data dependency."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    reason: str = Field(min_length=1, max_length=500)


class DataSourceCatalog(StructuredOutput):
    """Return the complete reviewed source inventory and unresolved questions."""

    sources: list[DataSource]
    non_data_requirements: list[NonDataRequirement] = Field(default_factory=list)
    unresolved_questions: list[str]


class DataSourceInventoryDraft(StructuredOutput):
    """Source facts extracted from one document or a merge of document inventories."""

    sources: list[DataSource]
    unresolved_questions: list[str]


class TargetField(StructuredOutput):
    """Define one proposed canonical field used by later Data Design steps."""

    name: str = Field(min_length=1, max_length=120)
    business_meaning: str = Field(min_length=1, max_length=500)
    data_type: str = Field(min_length=1, max_length=80)
    required: bool


WorkflowStateRole = Literal[
    "instance",
    "checkpoint",
    "review",
    "timer",
    "inbound_event",
    "outbox",
    "receipt",
    "handoff",
    "other",
]


class TargetEntity(StructuredOutput):
    """Define one proposed canonical entity before the final ER diagram."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    name: str = Field(min_length=1, max_length=120)
    purpose: str = Field(min_length=1, max_length=500)
    fields: list[TargetField] = Field(min_length=1)
    state_role: WorkflowStateRole | None = Field(
        default=None,
        description="Durable workflow responsibility, when required for recovery.",
    )


class FieldMapping(StructuredOutput):
    """Connect one source field to a target field with explicit handling rules."""

    mapping_id: str = Field(pattern=r"^MAP-[0-9]{3}$")
    source_id: str = Field(pattern=r"^SRC-[0-9]{3}$")
    source_field: str = Field(min_length=1, max_length=120)
    target_entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    target_field: str = Field(min_length=1, max_length=120)
    transformation: str = Field(min_length=1, max_length=500)
    null_handling: str = Field(min_length=1, max_length=500)
    status: Literal["confirmed", "suggested", "conflict", "missing"]
    requirement_ids: list[str]
    source_references: list[str] = Field(min_length=1)


class FeatureFeasibility(StructuredOutput):
    """State how much of one approved requirement current data can support."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    feature: str = Field(min_length=1, max_length=200)
    data_dependency: Literal["required", "none", "unknown"] = "required"
    data_dependency_rationale: str = ""
    status: Literal[
        "fully_feasible", "partially_feasible", "not_feasible", "needs_information"
    ]
    feasible_scope: str = Field(min_length=1, max_length=800)
    limitations: list[str]
    additional_data_needed: list[str]
    mapping_ids: list[str]


class UnmappedSourceField(StructuredOutput):
    """Account for an observed field that is not part of the proposed mapping."""

    source_id: str
    source_field: str
    reason: str = Field(min_length=1)


class MappingFeasibilityDesign(StructuredOutput):
    """Return canonical targets, field mappings and per feature feasibility."""

    target_entities: list[TargetEntity]
    design_rationale: str = Field(
        min_length=1,
        description=(
            "Explain the evidence-backed design, including "
            "why entities may be unnecessary."
        ),
    )
    mappings: list[FieldMapping]
    unmapped_fields: list[UnmappedSourceField] = Field(default_factory=list)
    feature_feasibility: list[FeatureFeasibility] = Field(min_length=1)
    unresolved_questions: list[str]


class DataFlowTransition(StructuredOutput):
    """Label one possible next step with the condition that selects it."""

    to_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    condition: str = Field(min_length=1, max_length=500)


class DataFlowCitation(StructuredOutput):
    """Locate supporting evidence inside one of the supplied artifacts."""

    artifact_id: UUID
    locator: str = Field(min_length=1, max_length=240)


class DataFlowStep(StructuredOutput):
    """Describe one ordered operation in the end to end data flow."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    kind: Literal["router", "action", "decision", "outcome"]
    actor: str | None = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=800)
    input_ids: list[str]
    output_ids: list[str]
    rules: list[str]
    failure_handling: list[str]
    transitions: list[DataFlowTransition]
    requirement_ids: list[str]
    evidence: list[DataFlowCitation] = Field(min_length=1)


class DataFlowDesign(StructuredOutput):
    """Return a connected start to finish flow with operating gaps."""

    start_step_id: str | None = Field(pattern=r"^STEP-[0-9]{3}$")
    steps: list[DataFlowStep]
    non_data_requirements: list[NonDataRequirement] = Field(default_factory=list)
    unresolved_questions: list[str]


class EntityField(StructuredOutput):
    """Define one field in the final logical entity model."""

    name: str = Field(min_length=1, max_length=120)
    data_type: str = Field(min_length=1, max_length=80)
    required: bool | None
    primary_key: bool
    unique: bool
    mapping_ids: list[str]
    data_classification: Literal[
        "public", "internal", "confidential", "restricted", "unknown"
    ]
    evidence_status: Literal["observed", "approved", "proposed", "unresolved"]
    rationale: str = Field(min_length=1, max_length=500)
    source_references: list[str] = Field(default_factory=list)


class Entity(StructuredOutput):
    """Define one final logical entity and its governed fields."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    name: str = Field(min_length=1, max_length=120)
    purpose: str = Field(min_length=1, max_length=500)
    fields: list[EntityField] = Field(min_length=1)


class Relationship(StructuredOutput):
    """Connect two entities with explicit fields and cardinality."""

    relationship_id: str = Field(pattern=r"^REL-[0-9]{3}$")
    status: Literal["supported", "proposed"] = "supported"
    rationale: str = ""
    source_references: list[str] = Field(default_factory=list)
    from_entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    from_field: str = Field(min_length=1, max_length=120)
    to_entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    to_field: str = Field(min_length=1, max_length=120)
    cardinality: Literal["one_to_one", "one_to_many", "many_to_many", "unknown"]
    from_minimum: int | None = Field(
        default=None,
        ge=0,
        le=1,
        strict=True,
        description="Minimum from-side records per to-side record.",
    )
    to_minimum: int | None = Field(
        default=None,
        ge=0,
        le=1,
        strict=True,
        description="Minimum to-side records per from-side record.",
    )
    required: bool | None = Field(
        default=None, description="Legacy relationship flag without endpoint detail."
    )


class MappingBlocker(StructuredOutput):
    """Identify a flow step whose required entity is absent from approved mapping."""

    flow_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    reason: str = Field(min_length=1, max_length=350)


class RecoveryRecord(StructuredOutput):
    """Describe how the runtime uses a logical record across interruptions."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    identity_fields: list[str] = Field(min_length=1)
    resume_trigger: str = Field(min_length=1, max_length=400)
    recovery_rule: str = Field(min_length=1, max_length=700)


class EntityRelationshipDesign(StructuredOutput):
    """Return the final logical entity model and unresolved design decisions."""

    entities: list[Entity]
    design_rationale: str = Field(
        min_length=1,
        description=(
            "Explain the evidence-backed design, including "
            "why entities may be unnecessary."
        ),
    )
    relationships: list[Relationship]
    data_controls: list[str]
    unresolved_questions: list[str]
    recovery_records: list[RecoveryRecord] = Field(default_factory=list)
    mapping_blockers: list[MappingBlocker] = Field(default_factory=list)


__all__ = [
    "DataFlowDesign",
    "DataSourceCatalog",
    "EntityRelationshipDesign",
    "MappingFeasibilityDesign",
]
