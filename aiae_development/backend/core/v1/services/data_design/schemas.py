"""Typed provider outputs for the four Data Design deliverables.

These schemas retain machine readable source, mapping, feasibility, flow and entity
relationships so the frontend can visualize approved designs without parsing prose.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, model_validator
from pydantic.json_schema import SkipJsonSchema

from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.agents.runtime.structured_response import OutputRule

if TYPE_CHECKING:
    from core.v1.services.data_design.field_identity import FieldReferenceIndex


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

    def field_references(self) -> FieldReferenceIndex:
        """Return references for the exact field names in this catalog."""
        from core.v1.services.data_design.field_identity import field_references

        return field_references(self)


class SourceNameUpdate(StructuredOutput):
    """Correct one origin label and record any new evidence gaps."""

    source_id: str = Field(pattern=r"^SRC-[0-9]{3}$")
    system_name: str = Field(min_length=1, max_length=160)
    gaps: list[str]


class SourceNameRevision(StructuredOutput):
    """Return only changed source names, without regenerating field definitions."""

    updates: list[SourceNameUpdate] = Field(min_length=1)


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
    mapping_not_applicable_reason: str | None = Field(
        default=None,
        description=(
            "Set when no uploaded dataset or documented external source schema exists, "
            "explaining why source-to-target mapping is not applicable."
        ),
    )
    unmapped_fields: list[UnmappedSourceField] = Field(default_factory=list)
    feature_feasibility: list[FeatureFeasibility] = Field(min_length=1)
    unresolved_questions: list[str]

    def field_references(
        self, catalog: DataSourceCatalog | None = None
    ) -> FieldReferenceIndex:
        """Resolve exact field and rule identities against the pinned source catalog."""
        from core.v1.services.data_design.field_identity import field_references

        return field_references(self, catalog)


class DataFlowTransition(StructuredOutput):
    """Label one possible next step with the condition that selects it."""

    to_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    condition: str = Field(min_length=1, max_length=500)


class DataFlowCitation(StructuredOutput):
    """Locate supporting evidence inside one of the supplied artifacts."""

    artifact_id: UUID
    locator: str = Field(min_length=1, max_length=240)


class RecordWrite(StructuredOutput):
    """Identify a record mutation and the fields it sets."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    operation: Literal["create", "update", "delete"]
    fields: list[str] = Field(default_factory=list)


class _StepFields(StructuredOutput):
    """Describe one ordered operation in the end to end data flow."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    kind: Literal["router", "action", "decision", "outcome"]
    actor: str | None = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=800)
    input_ids: list[str]
    output_ids: list[str]
    record_writes: list[RecordWrite] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    rules: list[str]
    failure_handling: list[str]
    transitions: list[DataFlowTransition]
    requirement_ids: list[str]


class DataFlowStep(_StepFields):
    """Bind one workflow step to its supporting evidence."""

    evidence: list[DataFlowCitation] = Field(min_length=1)


class IndexedStep(_StepFields):
    """One-based positions in the graph's shared citation list."""

    evidence: list[Annotated[int, Field(strict=True, ge=1)]] = Field(min_length=1)


class DataFlowBranchReference(StructuredOutput):
    """Select an existing transition by its source step and exact condition."""

    from_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    condition: str = Field(min_length=1, max_length=500)


def _menu_title(value: str, limit: int = 90) -> str:
    """Shorten display text only, leaving step names and conditions intact."""
    if len(value) <= limit:
        return value
    prefix = value[: limit - 1].rstrip()
    return (prefix.rpartition(" ")[0] or prefix) + "…"


FlowTitle = Annotated[str, Field(min_length=1), AfterValidator(_menu_title)]


class DataFlowWorkflow(StructuredOutput):
    """Show a named business workflow using the complete flow's transitions."""

    label: Annotated[
        str, Field(min_length=1), AfterValidator(lambda s: _menu_title(s, 120))
    ]
    entry_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    branches: list[DataFlowBranchReference]
    # Read old saved views without requesting them in new model responses.
    scenario_ids: SkipJsonSchema[list[str]] = Field(default_factory=list)
    handoff_step_ids: list[str] = Field(
        default_factory=list, exclude_if=lambda ids: not ids
    )


class DataFlowScenarioExclusion(StructuredOutput):
    """Explain why an approved acceptance scenario has no application path."""

    scenario_id: str
    reason: str = Field(min_length=1, max_length=500)


class FlowViewTarget(StructuredOutput):
    """Name a required overview and the graph elements that distinguish it."""

    label: FlowTitle
    kind: Literal[
        "journey", "authentication", "agents", "approvals", "recovery", "operation"
    ]
    required_step_ids: list[str] = Field(min_length=1)
    required_branches: list[DataFlowBranchReference] = Field(default_factory=list)


class ScenarioRun(StructuredOutput):
    """One independent execution with its own trigger and outcomes."""

    trigger_step_id: str
    required_step_ids: list[str] = Field(
        default_factory=list, exclude_if=lambda ids: not ids
    )
    result_step_ids: list[str] = Field(min_length=1)


class ScenarioPath(StructuredOutput):
    """Keep one case identity even when the case specifies several runs."""

    # Preserve the original field order for saved route signatures.
    scenario_id: str
    trigger_step_id: str
    required_step_ids: list[str] = Field(
        default_factory=list, exclude_if=lambda ids: not ids
    )
    result_step_ids: list[str] = Field(min_length=1)
    additional_runs: list[ScenarioRun] = Field(
        default_factory=list,
        exclude_if=lambda runs: not runs,
        description="Only for independent starts or runs in the same approved case.",
    )

    def runs(self) -> tuple[ScenarioPath, ...]:
        """Bind each independent run to the same approved case for validation."""
        if not self.additional_runs:
            return (self,)
        return (
            self.model_copy(update={"additional_runs": []}),
            *(
                ScenarioPath(scenario_id=self.scenario_id, **run.model_dump())
                for run in self.additional_runs
            ),
        )


class _GraphFields[Step: _StepFields](StructuredOutput):
    """Define operations and transitions before selecting views of them."""

    start_step_id: str | None = Field(pattern=r"^STEP-[0-9]{3}$")
    steps: list[Step]
    non_flow_scenarios: list[DataFlowScenarioExclusion] = Field(default_factory=list)
    non_data_requirements: list[NonDataRequirement] = Field(default_factory=list)
    unresolved_questions: list[str]
    required_views: list[FlowViewTarget] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    scenario_paths: list[ScenarioPath] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )


class FlowGraph(_GraphFields[IndexedStep]):
    """Provider response with a shared citation list for all steps."""

    citations: list[DataFlowCitation] = Field(
        description=OutputRule.flow_citations.value
    )

    @model_validator(mode="after")
    def check_citations(self) -> FlowGraph:
        """Require every indexed citation to be used and every index to exist."""
        used = {ref for step in self.steps for ref in step.evidence}
        if used != set(range(1, len(self.citations) + 1)):
            raise OutputRule.flow_citations.error()
        return self

    def expand(self) -> DataFlowDesign:
        """Restore each step's ordered evidence before validation or persistence."""
        data = self.model_dump(exclude={"citations"})
        for step in data["steps"]:
            step["evidence"] = [
                self.citations[i - 1].model_copy() for i in step["evidence"]
            ]
        return DataFlowDesign.model_validate(data)


class DataFlowDesign(_GraphFields[DataFlowStep]):
    """Persist the complete graph and the selectable views of that graph."""

    workflows: list[DataFlowWorkflow] | None = None

    def journey_paths(self) -> dict[str, list[ScenarioPath]]:
        """Bind paths to a journey only when its trigger identifies that journey."""
        by_step: dict[str, set[str]] = {}
        journeys = {
            target.label for target in self.required_views if target.kind == "journey"
        }
        for target in self.required_views:
            for step_id in target.required_step_ids:
                by_step.setdefault(step_id, set()).add(target.label)
        # Shared menus and session checks may start several different tasks.
        routers = {s.step_id for s in self.steps if s.kind == "router"}
        paths: dict[str, list[ScenarioPath]] = {}
        for path in self.scenario_runs():
            labels = by_step.get(path.trigger_step_id, set())
            candidates = labels & journeys
            if len(candidates) != 1 or path.trigger_step_id in routers:
                continue
            # A session check can belong to both sign-in and a business task.
            # Require a task-specific landmark before binding that shared start.
            if len(labels) > 1 and not any(
                by_step.get(step_id) == candidates
                for step_id in (*path.required_step_ids, *path.result_step_ids)
            ):
                continue
            paths.setdefault(next(iter(candidates)), []).append(path)
        return paths

    def scenario_runs(self) -> list[ScenarioPath]:
        """Enumerate actual executions without introducing extra case IDs."""
        return [run for path in self.scenario_paths for run in path.runs()]

    def business_flow(self) -> DataFlowDesign:
        """Omit legacy case diagrams when revising or comparing a saved flow."""
        if not self.workflows or not any(v.scenario_ids for v in self.workflows):
            return self
        return self.model_copy(
            update={"workflows": [v for v in self.workflows if not v.scenario_ids]}
        )

    def prompt_json(self) -> str:
        """Send branch IDs in prompts only. Keep saved branches intact."""
        original = self.model_dump_json()
        if not self.workflows:
            return original
        data = json.loads(original)
        ids = {}
        for step in data["steps"]:
            for transition in step["transitions"]:
                key = (step["step_id"], transition["condition"])
                if key in ids:
                    return original
                transition["branch_id"] = ids[key] = len(ids) + 1
        for view in data["workflows"]:
            try:
                view["branch_ids"] = [
                    ids[item["from_step_id"], item["condition"]]
                    for item in view.pop("branches")
                ]
            except KeyError:
                # Structural repair must see invalid references exactly as returned.
                return original
        for target in data.get("required_views", ()):
            if target["required_branches"]:
                try:
                    target["required_branch_ids"] = [
                        ids[item["from_step_id"], item["condition"]]
                        for item in target.pop("required_branches")
                    ]
                except KeyError:
                    return original
        data["branch_key"] = (
            "Match each workflow's branch_ids and each target's required_branch_ids "
            "to transition branch_id in this input only. Cite step fields."
        )
        packed = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        return packed if len(packed) < len(original) else original


class ApplicationWrite(StructuredOutput):
    """Bind a new application-owned value to its existing store and flow."""

    source_id: str = Field(pattern=r"^SRC-[0-9]{3}$")
    step_ids: list[Annotated[str, Field(pattern=r"^STEP-[0-9]{3}$")]] = Field(
        min_length=1
    )


class FieldDecision(StructuredOutput):
    """ER decisions that cannot be copied from a mapping row."""

    name: str = Field(min_length=1, max_length=120)
    primary_key: bool
    unique: bool
    data_classification: Literal[
        "public", "internal", "confidential", "restricted", "unknown"
    ]
    evidence_status: Literal["observed", "approved", "proposed", "unresolved"]
    source_references: list[str] = Field(default_factory=list)


class EntityField(FieldDecision):
    """Define one field in the final logical entity model."""

    data_type: str = Field(min_length=1, max_length=80)
    required: bool | None
    mapping_ids: list[str]
    generated_by: ApplicationWrite | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    rationale: str = Field(min_length=1, max_length=500)


class UniqueRule(StructuredOutput):
    """The named fields together identify one record within an optional scope."""

    fields: list[str] = Field(min_length=1)
    condition: str | None = Field(default=None, min_length=1, max_length=240)


class EntityRules(StructuredOutput):
    """Identify an entity and its composite or conditional uniqueness rules."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    entity_kind: Literal["record", "request", "export"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    unique_rules: list[UniqueRule] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )


class Entity(EntityRules):
    """Define one final logical entity and its governed fields."""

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
    required: SkipJsonSchema[bool | None] = Field(
        default=None, description="Legacy relationship flag without endpoint detail."
    )
    on_delete: (
        Literal["cascade", "restrict", "retain_parent", "retain_identifier", "set_null"]
        | None
    ) = Field(default=None, exclude_if=lambda v: v is None)


class MappingBlocker(StructuredOutput):
    """Identify a flow step that needs a correction to approved mapping."""

    flow_step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    reason: str = Field(min_length=1, max_length=350)


class RecoveryRecord(StructuredOutput):
    """Describe how the runtime uses a logical record across interruptions."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    identity_fields: list[str] = Field(min_length=1)
    resume_trigger: str = Field(min_length=1, max_length=400)
    recovery_rule: str = Field(min_length=1, max_length=700)


class ModelDetails(StructuredOutput):
    """Return the final logical entity model and unresolved design decisions."""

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


class EntityRelationshipDesign(ModelDetails):
    """Describe the logical entities, relationships, controls and open decisions."""

    entities: list[Entity]


class DataFlowRevision(StructuredOutput):
    """Revise the steps affected by a review finding."""

    steps: list[DataFlowStep]
    remove_step_ids: list[str]
    start_step_id: str | None = None
    workflows: list[DataFlowWorkflow] | None = None
    required_views: list[FlowViewTarget] | None = None
    scenario_paths: list[ScenarioPath] | None = None
    non_flow_scenarios: list[DataFlowScenarioExclusion] | None = None
    non_data_requirements: list[NonDataRequirement] | None = None
    unresolved_questions: list[str] | None = None


class EntityFieldEdit(StructuredOutput):
    """Insert or correct one field by stable entity ID and field name."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    field: EntityField


class UniqueRuleEdit(StructuredOutput):
    """Replace uniqueness rules on one entity without rewriting fields."""

    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")
    unique_rules: list[UniqueRule]


class DataModelRevision(StructuredOutput):
    """Revise the entities and relationships affected by a review finding."""

    entities: list[Entity]
    relationships: list[Relationship]
    remove_ids: list[str]
    field_edits: list[EntityFieldEdit] = Field(default_factory=list)
    rule_edits: list[UniqueRuleEdit] = Field(default_factory=list)
    design_rationale: str | None = None
    data_controls: list[str] | None = None
    unresolved_questions: list[str] | None = None
    recovery_records: list[RecoveryRecord] | None = None
    mapping_blockers: list[MappingBlocker] | None = None


__all__ = [
    "DataFlowDesign",
    "DataSourceCatalog",
    "EntityRelationshipDesign",
    "MappingFeasibilityDesign",
]
