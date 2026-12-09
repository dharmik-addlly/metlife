"""Describe model-derived implementation tasks and their approved evidence.

Task counts, dependencies and UI intent belong to the model. The contracts preserve
many-to-many requirement links without prescribing application domains or screen sets.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PlanModel(BaseModel):
    """Reject undeclared fields in generated implementation plans."""

    model_config = ConfigDict(extra="forbid")


class TaskCriterion(PlanModel):
    """Bind an observable task outcome to an exact requirement-source quotation."""

    requirement_id: str
    source_quote: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=1)

    @field_validator("source_quote")
    @classmethod
    def normalize_quote(cls, value: str) -> str:
        """Ignore presentation whitespace while retaining exact quoted words."""
        return " ".join(value.split())


class ImplementationTask(PlanModel):
    """Describe one actionable task with evidence, prerequisites and UI intent."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    title: str = Field(min_length=1, max_length=240)
    commit_type: Literal["feat", "fix", "refactor", "test", "docs", "chore"] = "feat"
    requirement_ids: list[str] = Field(min_length=1)
    description: str = Field(min_length=1)
    acceptance_criteria: list[str] = Field(min_length=1)
    depends_on: list[str]
    test_ids: list[str]
    data_references: list[str]
    ui_impact: Literal["screens", "no_ui", "blocked"]
    ui_intent: str = Field(min_length=1)
    open_decisions: list[str]
    readiness: Literal["ready", "blocked", "proposed"] = "proposed"
    blockers: list[str] = Field(default_factory=list)
    source_criteria: list[TaskCriterion] = Field(default_factory=list)


class PlanningObligations(PlanModel):
    """Capture source-first model-derived outcomes before task decomposition."""

    criteria: list[TaskCriterion] = Field(min_length=1)


class TaskCoverage(PlanModel):
    """Map every requirement to one or more implementation tasks."""

    requirement_id: str
    task_ids: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1)


class TaskPlan(PlanModel):
    """Return a project-specific task breakdown before prototype generation."""

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    tasks: list[ImplementationTask] = Field(min_length=1)
    coverage: list[TaskCoverage] = Field(min_length=1)
    open_decisions: list[str]


class PlanningInput(PlanModel):
    """Identify the immutable source artifact used by a plan revision."""

    artifact_id: UUID
    object_id: UUID
    kind: str
    checksum_sha256: str


class TestPrerequisite(PlanModel):
    """Identify capabilities needed to execute one original acceptance case."""

    test_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    test_quote: str = Field(min_length=1)
    required_task_ids: list[str]
    reason: str = Field(min_length=1)
    status: Literal["mapped", "unmapped"] = "mapped"


class TestPrerequisites(PlanModel):
    """Audit test prerequisites independently of the planner's test assignments."""

    cases: list[TestPrerequisite]


class PlanningBundle(PlanModel):
    """Persist a reviewed plan and its exact source manifest together."""

    prompt_version: str
    inputs: list[PlanningInput]
    plan: TaskPlan
    obligations: list[TaskCriterion] = Field(default_factory=list)
    test_dependencies: list[TestPrerequisite] = Field(default_factory=list)
