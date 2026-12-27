"""Provider contracts; project evidence determines technology and domain content.

These provider-neutral contracts carry connected diagrams, requirement coverage
and real table rows. Project evidence determines all domain and technology
choices.
"""

import operator
import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints

from core.v1.services.agents.runtime.schemas import StructuredOutput

ArchitectureStatus = Literal["approved", "proposed", "unresolved"]
MAX_DATASET_ROWS_PER_TABLE = 500
# Fixture payloads may deliberately include padding or whitespace-only input.
FixtureText = Annotated[str, StringConstraints(strip_whitespace=False)]
FixtureValue = FixtureText | int | float | bool | None


class ArchitectureEvidence(StructuredOutput):
    """Tie an architecture claim to an approved requirement or artifact."""

    reference_id: str = Field(min_length=1, max_length=80)
    quote: str | None = Field(default=None, min_length=1, max_length=500)


_REQUIREMENT_ID = r"^REQ-[0-9]{3,76}$"


def expand_requirement_reference(value: object) -> object:
    """Restore only a bare requirement ID. Artifact references still need quotes."""
    if isinstance(value, str) and re.fullmatch(_REQUIREMENT_ID, value):
        return ArchitectureEvidence(reference_id=value)
    return value


_EdgeEvidence = Annotated[
    ArchitectureEvidence,
    BeforeValidator(
        expand_requirement_reference,
        json_schema_input_type=Annotated[str, Field(pattern=_REQUIREMENT_ID)]
        | ArchitectureEvidence,
    ),
]


class ArchitectureNode(StructuredOutput):
    """One evidence-derived component, agent, service or infrastructure resource."""

    node_id: str
    label: str
    responsibility: str
    technology: str
    status: ArchitectureStatus | None = None
    evidence: list[str | ArchitectureEvidence] = Field(min_length=1)


class ArchitectureEdge(StructuredOutput):
    """An explicit labeled connection within an architecture view."""

    source: str
    target: str
    label: str
    protocol: str
    status: ArchitectureStatus | None = None
    evidence: list[_EdgeEvidence] = Field(default_factory=list)


class ArchitectureOmission(StructuredOutput):
    """Explain with evidence why the application has no runtime AI diagram."""

    reason: str = Field(min_length=1, max_length=500)
    evidence: list[ArchitectureEvidence] = Field(min_length=1)


class ArchitectureView(StructuredOutput):
    """A connected diagram or an evidence-backed no-AI explanation."""

    kind: Literal["infrastructure", "ai"]
    title: str
    nodes: list[ArchitectureNode]
    edges: list[ArchitectureEdge]
    controls: list[str]
    assumptions: list[str]
    not_applicable: ArchitectureOmission | None = None
    runtime_model: str | None = Field(default=None, min_length=1, max_length=120)


class ArchitectureCoverage(StructuredOutput):
    """Trace a requirement to components or explain why it needs none."""

    requirement_id: str
    node_ids: list[str]
    rationale: str = Field(min_length=1)
    representation: Literal["diagram", "design_note"] = "diagram"


class ArchitectureStackItem(StructuredOutput):
    """A design-time dependency or a proposed post-handover hosting service."""

    layer: Literal["frontend", "backend", "azure", "deployment"]
    name: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    component_ids: list[str] = Field(min_length=1)


class ArchitectureDesign(StructuredOutput):
    """Reviewed views, deployment decisions and requirement traceability."""

    title: str
    views: list[ArchitectureView] = Field(min_length=2, max_length=2)
    technology_stack: list[ArchitectureStackItem] = Field(default_factory=list)
    deployment_override: ArchitectureEvidence | None = None
    build_profile_id: str | None = None
    coverage: list[ArchitectureCoverage] = Field(min_length=1)
    decisions: list[str]
    unresolved_inputs: list[str]


class ArchitectureReferenceIssues(StructuredOutput):
    """Stable repair coordinates for invalid edges and requirement coverage."""

    edges: dict[str, list[Annotated[int, Field(ge=0, strict=True)]]]
    requirements: list[str]


class ArchitectureViewPatch(StructuredOutput):
    """Change only listed components and connections in one existing view."""

    kind: Literal["infrastructure", "ai"]
    nodes: list[ArchitectureNode] = Field(default_factory=list)
    remove_node_ids: list[str] = Field(default_factory=list)
    remove_edge_indices: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list)
    add_edges: list[ArchitectureEdge] = Field(default_factory=list)
    runtime_model: str | None = Field(default=None, min_length=1, max_length=120)
    controls: list[str] | None = None
    assumptions: list[str] | None = None
    title: str | None = None


class ArchitectureEvidenceEdit(StructuredOutput):
    """Repair attribution and fill a missing status without rewriting the graph."""

    location: str
    evidence: list[ArchitectureEvidence] = Field(min_length=1)
    status: ArchitectureStatus


class ArchitectureEvidenceRevision(StructuredOutput):
    """Return only the affected architecture claims."""

    edits: list[ArchitectureEvidenceEdit] = Field(min_length=1)


class ArchitectureRevision(StructuredOutput):
    """Patch a draft, replacing a view only for structural changes."""

    title: str | None = None
    deployment_override: ArchitectureEvidence | None = None
    patches: list[ArchitectureViewPatch] = Field(default_factory=list)
    views: list[ArchitectureView] = Field(default_factory=list)
    coverage_updates: list[ArchitectureCoverage] = Field(default_factory=list)
    technology_stack: list[ArchitectureStackItem] | None = None
    coverage: list[ArchitectureCoverage] | None = None
    decisions: list[str] | None = None
    unresolved_inputs: list[str] | None = None


class ProjectDependency(StructuredOutput):
    """A direct dependency provisioned for application Build."""

    name: str
    version: str
    group: Literal["frontend", "backend", "feature", "frontend_tool", "backend_tool"]
    purpose: str | None = None


class ArchitectureReview(ArchitectureDesign):
    """Include the current configured stack without rewriting a saved revision."""

    component_descriptions: dict[str, str] = Field(default_factory=dict)
    configured_build_profile_id: str | None = None
    configured_application_stack: list[ArchitectureStackItem] = Field(
        default_factory=list
    )
    project_dependencies: list[ProjectDependency] = Field(default_factory=list)


class SyntheticTable(StructuredOutput):
    """Actual model-generated rows for one exact ER entity."""

    entity_id: str
    columns: list[str] = Field(min_length=1)
    rows: list[list[FixtureValue]] = Field(max_length=MAX_DATASET_ROWS_PER_TABLE)
    record_count_rationale: str


class FixtureRow(StructuredOutput):
    """Point to a one-based row in this immutable dataset revision."""

    entity_id: str
    row: int = Field(ge=1)


class FixtureFilter(StructuredOutput):
    """Restrict a fixture row count to records matching one column condition."""

    column: str
    operator: Literal["eq", "ne", "lt", "le", "gt", "ge"]
    value: FixtureValue

    def matches(self, cell: FixtureValue) -> bool:
        """Evaluate one query predicate against a typed fixture cell."""
        value = self.value
        if self.operator in {"eq", "ne"}:
            equal = isinstance(cell, bool) == isinstance(value, bool) and cell == value
            return equal if self.operator == "eq" else not equal
        if cell is None:
            return False
        compare = {
            "lt": operator.lt,
            "le": operator.le,
            "gt": operator.gt,
            "ge": operator.ge,
        }[self.operator]
        if type(cell) in (int, float) and type(value) in (int, float):
            return compare(cell, value)
        if isinstance(cell, str) and isinstance(value, str):
            # Accept explicit ISO dates/timestamps, including unequal UTC offsets.
            return compare(datetime.fromisoformat(cell), datetime.fromisoformat(value))
        raise ValueError(
            "Ordered filters require numbers or ISO dates of the same kind."
        )


class FixtureRead(StructuredOutput):
    """A complete table read or a filtered query used by a shared fixture."""

    entity_id: str
    filters: list[FixtureFilter] = Field(default_factory=list)


class FixtureCount(StructuredOutput):
    """Reproducible precondition count across all rows of a seeded table."""

    evidence_quote: str = Field(min_length=1)
    entity_id: str
    filters: list[FixtureFilter]
    expected: int = Field(ge=0)


class CaseFixture(StructuredOutput):
    """Distinguish stored records from inputs supplied during execution."""

    test_id: str = Field(pattern=r"^TC-\d{3,}$")
    rows: list[FixtureRow]
    seed_mode: Literal["shared", "isolated"] = Field(
        default="shared",
        description=(
            "Shared loads all dataset rows. Isolated resets storage and loads only "
            "this case's referenced rows, including required related records, "
            "before executing the test."
        ),
    )
    execution_input: FixtureText | None = None
    disposition: Literal["fixture", "blocked", "no_data"] = "fixture"
    reason: str | None = None
    count_checks: list[FixtureCount] = Field(default_factory=list)
    read_scope: list[FixtureRead] | None = Field(
        default=None,
        exclude_if=lambda value: value is None,
        description="All queries including joins and visibility. Use an unfiltered "
        "table for unknown predicates. Omit when dependencies are incomplete.",
    )

    @property
    def has_setup(self) -> bool:
        """A runnable fixture has stored rows or nonblank execution input."""
        return bool(self.rows or (self.execution_input or "").strip())


class SyntheticDataset(StructuredOutput):
    """Synthetic or uploaded data retains exact schema identities and row values."""

    title: str
    origin: Literal["generated", "uploaded"] = "generated"
    source_sha256: str | None = None
    tables: list[SyntheticTable]
    scenario_coverage: list[CaseFixture | str]
    limitations: list[str]
