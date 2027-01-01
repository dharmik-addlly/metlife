"""Describe model-derived implementation tasks and their approved evidence.

Task counts, dependencies and UI intent belong to the model. The contracts preserve
many-to-many requirement links without prescribing application domains or screen sets.
"""

import json
import posixpath
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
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


def _criterion_key(row: dict[str, Any]) -> tuple[str, str, tuple[str, ...]]:
    """Build a canonical matching key for exact obligation deduplication."""
    return (
        str(row["requirement_id"]),
        str(row["source_quote"]),
        tuple(str(item) for item in row["acceptance_criteria"]),
    )


def compact_plan_payload(plan: dict[str, Any]) -> dict[str, Any]:
    """Replace duplicated source_criteria strings with indexes into task criteria."""
    raw_tasks = plan.get("tasks")
    if not isinstance(raw_tasks, list):
        return plan
    tasks = []
    for task in raw_tasks:
        if not isinstance(task, dict):
            tasks.append(task)
            continue
        criteria = task.get("acceptance_criteria", ())
        if not isinstance(criteria, list):
            tasks.append(task)
            continue
        index_by_text: dict[str, int] = {}
        for idx, text in enumerate(criteria):
            index_by_text.setdefault(text, idx)
        compacted_sources = []
        changed = False
        for row in task.get("source_criteria", ()):
            if not isinstance(row, dict):
                compacted_sources.append(row)
                continue
            items = row.get("acceptance_criteria")
            if (
                isinstance(items, list)
                and items
                and all(item in index_by_text for item in items)
            ):
                compacted_sources.append(
                    {
                        "requirement_id": row["requirement_id"],
                        "source_quote": row["source_quote"],
                        "criterion_indexes": [index_by_text[item] for item in items],
                    }
                )
                changed = True
            else:
                compacted_sources.append(row)
        tasks.append(
            {**task, "source_criteria": compacted_sources} if changed else task
        )
    return {**plan, "tasks": tasks}


def expand_plan_payload(plan: dict[str, Any]) -> dict[str, Any]:
    """Restore full source_criteria acceptance_criteria arrays from v2 indexes."""
    raw_tasks = plan.get("tasks")
    if not isinstance(raw_tasks, list):
        raise ValueError("Invalid tasks list in TaskPlan v2.")
    tasks = []
    for task in raw_tasks:
        if not isinstance(task, dict):
            raise ValueError("Invalid task entry in TaskPlan v2.")
        criteria = task.get("acceptance_criteria")
        raw_sources = task.get("source_criteria", ())
        if not isinstance(raw_sources, list):
            raise ValueError("Invalid source_criteria list in TaskPlan v2.")
        expanded_sources = []
        changed = False
        for row in raw_sources:
            if isinstance(row, dict) and "criterion_indexes" in row:
                if set(row) != {
                    "requirement_id",
                    "source_quote",
                    "criterion_indexes",
                }:
                    raise ValueError(
                        "Invalid keys in TaskPlan v2 source_criteria entry."
                    )
                indexes = row["criterion_indexes"]
                if (
                    not isinstance(criteria, list)
                    or not isinstance(indexes, list)
                    or not indexes
                    or not all(
                        isinstance(i, int)
                        and not isinstance(i, bool)
                        and 0 <= i < len(criteria)
                        for i in indexes
                    )
                ):
                    raise ValueError("Invalid criterion_indexes in TaskPlan v2.")
                expanded_sources.append(
                    {
                        "requirement_id": row["requirement_id"],
                        "source_quote": row["source_quote"],
                        "acceptance_criteria": [criteria[i] for i in indexes],
                    }
                )
                changed = True
            else:
                expanded_sources.append(row)
        tasks.append(
            {**task, "source_criteria": expanded_sources} if changed else task
        )
    return {**plan, "tasks": tasks}


def compact_bundle_payload(
    data: dict[str, Any], *, include_obligations: bool = True
) -> dict[str, Any]:
    """Serialize a PlanningBundle using schema_version 2 without losing meaning."""
    plan = data["plan"]
    obligations = data.get("obligations", ()) if include_obligations else ()
    lookup: dict[tuple[str, str, tuple[str, ...]], list[int]] = {}
    for task_idx, task in enumerate(plan.get("tasks", ())):
        for sc_idx, row in enumerate(task.get("source_criteria", ())):
            lookup.setdefault(_criterion_key(row), [task_idx, sc_idx])
    payload = {
        **data,
        "schema_version": 2,
        "plan": compact_plan_payload(plan),
    }
    if not include_obligations:
        payload["obligations"] = []
        payload.pop("obligation_refs", None)
    elif obligations and all(_criterion_key(row) in lookup for row in obligations):
        payload["obligations"] = []
        payload["obligation_refs"] = [
            lookup[_criterion_key(row)] for row in obligations
        ]
    else:
        payload.pop("obligation_refs", None)
    return payload


def expand_bundle_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Hydrate schema_version 2 bundles into canonical in-memory v1 shape."""
    version = data.get("schema_version", 1)
    if version == 1:
        return data
    if version != 2:
        raise ValueError(f"Unsupported PlanningBundle schema_version: {version!r}")
    expanded = dict(data)
    expanded["schema_version"] = 1
    if isinstance(expanded.get("plan"), dict):
        expanded["plan"] = expand_plan_payload(expanded["plan"])
    refs = expanded.pop("obligation_refs", None)
    if refs is not None:
        if expanded.get("obligations"):
            raise ValueError(
                "PlanningBundle v2 cannot specify both obligations and obligation_refs."
            )
        tasks = expanded.get("plan", {}).get("tasks", ())
        hydrated = []
        for ref in refs:
            if (
                not isinstance(ref, list)
                or len(ref) != 2
                or not all(isinstance(i, int) and not isinstance(i, bool) for i in ref)
            ):
                raise ValueError("Invalid obligation_refs entry in PlanningBundle v2.")
            task_idx, sc_idx = ref
            if not (0 <= task_idx < len(tasks)):
                raise ValueError("obligation_refs task index out of range.")
            sources = tasks[task_idx].get("source_criteria", ())
            if not (0 <= sc_idx < len(sources)):
                raise ValueError("obligation_refs source_criteria index out of range.")
            hydrated.append(dict(sources[sc_idx]))
        expanded["obligations"] = hydrated
    return expanded


class PlanningBundle(PlanModel):
    """Persist a reviewed plan and its exact source manifest together."""

    schema_version: Literal[1, 2] = Field(
        default=1, exclude_if=lambda value: value == 1
    )
    prompt_version: str
    inputs: list[PlanningInput]
    plan: TaskPlan
    obligations: list[TaskCriterion] = Field(default_factory=list)
    test_dependencies: list[TestPrerequisite] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def _hydrate_schema_version(cls, value: Any) -> Any:
        """Accept both legacy v1 and deduplicated v2 serialized bundles."""
        if isinstance(value, dict):
            return expand_bundle_payload(value)
        return value

    def to_storage_json(self, *, include_obligations: bool = True) -> str:
        """Serialize in compact schema_version 2 while keeping model dumps canonical."""
        payload = compact_bundle_payload(
            self.model_dump(mode="json"),
            include_obligations=include_obligations,
        )
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
