"""Describe model-derived implementation tasks and their approved evidence.

Task counts, dependencies and UI intent belong to the model. The contracts preserve
many-to-many requirement links without prescribing application domains or screen sets.
"""

import posixpath
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema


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
    # The independent prerequisite audit owns placement, including on repairs.
    test_ids: SkipJsonSchema[list[str]] = Field(default_factory=list)
    data_references: list[str]
    shared_writes: list[str] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description=(
            "Shared files, interfaces or migration streams this task modifies. "
            "Use the same identifier across tasks."
        ),
    )
    ui_impact: Literal["screens", "no_ui", "blocked"]
    ui_intent: str = Field(min_length=1)
    open_decisions: list[str]
    readiness: Literal["ready", "blocked", "proposed"] = "proposed"
    blockers: list[str] = Field(default_factory=list)
    source_criteria: list[TaskCriterion] = Field(default_factory=list)

    @property
    def write_keys(self) -> frozenset[str]:
        """Trim logical names and keep file identifiers case sensitive."""
        keys = set()
        for value in self.shared_writes:
            key = value.strip().removeprefix("file:").strip().replace("\\", "/")
            if "/" in key or "." in key:
                key = posixpath.normpath(key)
            if "/" not in key and "." not in key:
                key = key.casefold()
            keys.add(key)
        return frozenset(keys)


class PlanningObligations(PlanModel):
    """Capture source-first model-derived outcomes before task decomposition."""

    criteria: list[TaskCriterion] = Field(min_length=1)


class CriterionReplacement(PlanModel):
    """Address a quoted obligation in the supplied draft."""

    index: int = Field(ge=0)
    criterion: TaskCriterion


class ObligationRevision(PlanModel):
    """Revise only the affected criteria of a planning ledger."""

    replacements: list[CriterionReplacement] = Field(default_factory=list)
    additions: list[TaskCriterion] = Field(default_factory=list)
    remove_indices: list[int] = Field(default_factory=list)


class TaskCoverage(PlanModel):
    """Map every requirement to one or more implementation tasks."""

    requirement_id: str
    task_ids: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1)


def task_coverage(tasks: list[ImplementationTask]) -> list[TaskCoverage]:
    """Index the task owners without asking the planner for a second mapping."""
    owners: dict[str, list[ImplementationTask]] = {}
    for task in tasks:
        for requirement in dict.fromkeys(task.requirement_ids):
            owners.setdefault(requirement, []).append(task)
    return [
        TaskCoverage(
            requirement_id=key,
            task_ids=[task.task_id for task in linked],
            rationale=" / ".join(task.title for task in linked),
        )
        for key, linked in sorted(owners.items())
    ]


class TaskPlan(PlanModel):
    """Return a project-specific task breakdown before prototype generation."""

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    tasks: list[ImplementationTask] = Field(min_length=1)
    coverage: SkipJsonSchema[list[TaskCoverage]] = Field(
        default_factory=lambda data: task_coverage(data["tasks"]), min_length=1
    )
    open_decisions: list[str]


class SetupControl(PlanModel):
    """Describe an isolated setup step without rewriting its owning task."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    test_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    setup: str = Field(min_length=1)


class SetupRevision(PlanModel):
    """Supply only the missing controls or identify an unresolved dependency."""

    controls: list[SetupControl]
    open_decisions: list[str] = Field(default_factory=list)


class TaskCriterionAddition(PlanModel):
    """Extend one assigned outcome with another check under the same source quote."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    criterion_index: int = Field(ge=0)
    criterion: str = Field(min_length=1)


class TaskPlanRevision(PlanModel):
    """Replace only affected tasks and their dependent plan references."""

    tasks: list[ImplementationTask]
    remove_task_ids: list[str]
    criterion_additions: list[TaskCriterionAddition] = Field(default_factory=list)
    title: str | None = None
    coverage: SkipJsonSchema[list[TaskCoverage] | None] = None
    open_decisions: list[str] | None = None
    summary: str | None = None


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
