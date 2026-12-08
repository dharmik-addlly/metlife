"""Provider contracts; project evidence determines technology and domain content.

These provider-neutral contracts carry connected diagrams, requirement coverage
and real table rows. Project evidence determines all domain and technology
choices.
"""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from core.v1.services.agents.runtime.schemas import StructuredOutput

ArchitectureStatus = Literal["approved", "proposed", "unresolved"]
MAX_DATASET_ROWS_PER_TABLE = 500
# Fixture payloads may deliberately include padding or whitespace-only input.
FixtureText = Annotated[str, StringConstraints(strip_whitespace=False)]


class ArchitectureEvidence(StructuredOutput):
    """Tie an architecture claim to an approved requirement or artifact."""

    reference_id: str = Field(min_length=1, max_length=80)
    quote: str | None = Field(default=None, min_length=1, max_length=500)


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
    evidence: list[ArchitectureEvidence] = Field(default_factory=list)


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


class ArchitectureCoverage(StructuredOutput):
    """Trace a requirement to components or explain why it needs none."""

    requirement_id: str
    node_ids: list[str]
    rationale: str = Field(min_length=1)
    representation: Literal["diagram", "design_note"] = "diagram"


class ArchitectureDesign(StructuredOutput):
    """Reviewed architecture, with no hardcoded cloud, model or agent inventory."""

    title: str
    views: list[ArchitectureView] = Field(min_length=2, max_length=2)
    coverage: list[ArchitectureCoverage] = Field(min_length=1)
    decisions: list[str]
    unresolved_inputs: list[str]


class SyntheticTable(StructuredOutput):
    """Actual model-generated rows for one exact ER entity."""

    entity_id: str
    columns: list[str] = Field(min_length=1)
    rows: list[list[FixtureText | int | float | bool | None]] = Field(
        max_length=MAX_DATASET_ROWS_PER_TABLE
    )
    record_count_rationale: str


class FixtureRow(StructuredOutput):
    """Point to a one-based row in this immutable dataset revision."""

    entity_id: str
    row: int = Field(ge=1)


class CaseFixture(StructuredOutput):
    """Distinguish stored records from inputs supplied during execution."""

    test_id: str = Field(pattern=r"^TC-\d{3,}$")
    rows: list[FixtureRow]
    execution_input: FixtureText | None = None
    disposition: Literal["fixture", "blocked", "no_data"] = "fixture"
    reason: str | None = None


class SyntheticDataset(StructuredOutput):
    """Synthetic or uploaded data retains exact schema identities and row values."""

    title: str
    origin: Literal["generated", "uploaded"] = "generated"
    source_sha256: str | None = None
    tables: list[SyntheticTable]
    scenario_coverage: list[CaseFixture | str]
    limitations: list[str]
