"""Structured model outputs for project-specific screen design and HTML.

The model chooses screens, fields, journeys and visual design from approved evidence.
These contracts describe the saved result without prescribing a business screen set.
"""

import re
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

from core.v1.services.agents.runtime.structured_response import OutputRule

JourneyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _normalize_local_route(value: object) -> object:
    """Undo an extra JSON slash escape only for valid local paths."""
    if not isinstance(value, str):
        return value
    path = value.strip().replace("\\/", "/")
    if re.fullmatch(r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*", path):
        return "/" + path
    return (
        path.removeprefix(".")
        if re.fullmatch(r"\.?/(?!/)[a-zA-Z0-9/_-]*", path)
        else value
    )


LocalRoute = Annotated[str, BeforeValidator(_normalize_local_route)]


class PrototypeModel(BaseModel):
    """Reject undeclared fields in generated and persisted prototypes."""

    model_config = ConfigDict(extra="forbid")


class PrototypeInteraction(PrototypeModel):
    """Describe an evidenced screen action or an explicitly unresolved choice."""

    label: str = Field(min_length=1)
    behavior: str = Field(min_length=1)
    target_screen_id: str | None = None
    flow_step_ids: list[str] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="Approved role actions implemented by this control.",
    )
    shared_navigation: bool = Field(
        default=False,
        exclude_if=lambda value: not value,
        description="True for shared sections without record or form context.",
    )


class PrototypeField(PrototypeModel):
    """Bind a visible field to its data-design source and validation notes."""

    name: str = Field(min_length=1)
    label: str = Field(min_length=1)
    data_reference: str = Field(min_length=1)
    validation: str = Field(min_length=1)


class PrototypeScreenSpec(PrototypeModel):
    """Describe one role-specific screen and its required interaction states."""

    screen_id: str = Field(pattern=r"^SCR-[0-9]{3,}$")
    title: str = Field(min_length=1)
    # Keep incorrectly formatted paths editable until inventory validation.
    route: LocalRoute = Field(
        description="Unique local path like /items/detail. No parameters."
    )
    purpose: str = Field(min_length=1)
    system_status: bool = Field(
        default=False,
        exclude_if=lambda enabled: not enabled,
        description="Only for system health, availability or incident monitoring.",
    )
    roles: list[str] = Field(min_length=1)
    requirement_ids: list[str] = Field(min_length=1)
    task_ids: list[str] = Field(default_factory=list)
    fields: list[PrototypeField]
    interactions: list[PrototypeInteraction]
    states: list[
        Literal["normal", "empty", "loading", "invalid", "success", "error", "denied"]
    ] = Field(
        min_length=1,
        max_length=7,
        description="Unique applicable product states, including normal. Do not "
        "invent loading, permission or error flows for an offline-only task.",
    )
    open_decisions: list[str]


class PrototypeCoverage(PrototypeModel):
    """Account for each requirement, including rules with no user interface."""

    requirement_id: str
    disposition: Literal["screens", "no_ui", "blocked"]
    # The host inverts screen.requirement_ids before validation and review.
    # Retain historical values on read, but never ask the provider to copy them.
    screen_ids: SkipJsonSchema[list[str]] = Field(default_factory=list)
    rationale: str = Field(min_length=1)


class PrototypeCriterion(PrototypeModel):
    """Account for an exact implementation-plan obligation in the UI handoff."""

    requirement_id: str
    criterion_id: str | None = Field(default=None, pattern=r"^CRIT-[0-9a-f]{16}$")
    source_quote: SkipJsonSchema[str] = ""
    acceptance_criterion: SkipJsonSchema[str] = ""
    task_ids: SkipJsonSchema[list[str]] = Field(default_factory=list)
    disposition: Literal["screens", "no_ui", "blocked"]
    screen_ids: list[str]
    rationale: str = Field(min_length=1)

    @field_validator("source_quote")
    @classmethod
    def normalize_quote(cls, value: str) -> str:
        """Preserve planning citation identity across harmless line wrapping."""
        return " ".join(value.split())


class PrototypeJourney(PrototypeModel):
    """Describe how a user reaches an observable outcome through planned screens."""

    actor: JourneyText
    goal: JourneyText
    entry_condition: JourneyText
    screen_ids: list[str] = Field(min_length=1)
    success_signal: JourneyText
    recovery: JourneyText | None = None


class PrototypeBrowserStep(PrototypeModel):
    """Operate a visible control or assert an observable result using CSS."""

    action: Literal[
        "click",
        "fill",
        "select",
        "check",
        "text",
        "item_text",
        "count",
        "visible",
        "value",
        "idle_seconds",
        "reload",
    ] = Field(description=OutputRule.browser_argument.value)
    selector: str = Field(min_length=1, max_length=160)
    value: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_action_value(self) -> Self:
        """Require only the argument that the selected browser operation accepts."""
        if not self.selector.strip() or ">>" in self.selector:
            raise OutputRule.browser_selector.error()
        if (self.value is not None) != (
            self.action
            in {"fill", "select", "text", "item_text", "count", "value", "idle_seconds"}
        ):
            raise OutputRule.browser_argument.error()
        if self.action == "idle_seconds" and (
            not re.fullmatch(r"[1-9][0-9]{0,4}", self.value) or int(self.value) > 86400
        ):
            raise OutputRule.browser_idle.error()
        if self.action == "count" and (
            not self.value.isascii()
            or not self.value.isdecimal()
            or len(self.value) > 5
        ):
            raise OutputRule.browser_count.error()
        if self.action in {"text", "item_text", "select"} and not self.value.strip():
            raise OutputRule.browser_text.error()
        return self


class PrototypeBrowserCheck(PrototypeModel):
    """Name one business action and the outcome a reviewer can observe."""

    # Keep overlong checks editable until plan validation, as for screen routes.
    title: JourneyText = Field(
        description="Unique check title, at most 120 characters."
    )
    steps: list[PrototypeBrowserStep] = Field(
        min_length=2,
        description=(
            f"2 to 24 steps. {OutputRule.browser_sequence.value} "
            "End with text, item_text, count, visible or value."
        ),
    )

    test_ids: list[str] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="Approved test cases exercised by this browser journey.",
    )
    screen_ids: list[str] = Field(
        default_factory=list,
        exclude_if=lambda value: not value,
        description="Screen IDs exercised by this browser journey.",
    )

    design_reason: str | None = Field(
        default=None,
        min_length=1,
        max_length=240,
        exclude_if=lambda value: value is None,
        description="Approved UI rule exercised by a design-only check.",
    )

    def limit_issues(self) -> list[str]:
        """Collect violations of the prototype size and structure limits."""
        issues = []
        if len(self.title) > 120:
            issues.append(f"title has {len(self.title)} characters (maximum 120)")
        if len(self.steps) > 24:
            issues.append(f"has {len(self.steps)} steps (maximum 24)")
        return issues

    @model_validator(mode="after")
    def check_sequence(self) -> Self:
        """Require a control action followed by an observable assertion."""
        assertions = {"text", "item_text", "count", "visible", "value"}
        if self.steps[-1].action not in assertions or all(
            step.action in assertions for step in self.steps
        ):
            raise OutputRule.browser_sequence.error()
        return self


# Allow distinct starting roles without increasing the former 8 x 24 action budget.
_BROWSER_STEP_BUDGET = 192
BrowserChecks = Annotated[list[PrototypeBrowserCheck], Field(max_length=16)]


class PrototypePlan(PrototypeModel):
    """Return the full screen inventory before individual HTML generation."""

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    design_guidance: str = Field(min_length=1)
    screens: list[PrototypeScreenSpec]
    journeys: list[PrototypeJourney] = Field(
        default_factory=list,
        description="Ordered user journeys. Put the primary preview journey first.",
    )
    coverage: list[PrototypeCoverage] = Field(min_length=1)
    open_decisions: list[str]
    criterion_coverage: list[PrototypeCriterion] = Field(default_factory=list)
    browser_checks: BrowserChecks = Field(default_factory=list)
    independent_screens: bool = Field(
        default=False,
        description="True only for independent local interactions connected by "
        "unconditional shared navigation with no shared state or access gates.",
    )

    def browser_check_issues(self) -> list[str]:
        """Collect per-check defects, duplicate journeys and total execution cost."""
        issues = []
        titles = set()
        sequences = {}
        total = 0
        for index, check in enumerate(self.browser_checks):
            key = check.title.strip().casefold()
            signature = tuple((s.action, s.selector, s.value) for s in check.steps)
            total += len(signature)
            prefix = f"browser_checks[{index}]"
            issues.extend(f"{prefix} {issue}." for issue in check.limit_issues())
            if key in titles:
                issues.append(f"{prefix} needs a unique title.")
            if len(check.test_ids) != len(set(check.test_ids)) or len(
                check.screen_ids
            ) != len(set(check.screen_ids)):
                issues.append(f"{prefix} repeats a test or screen ID.")
            if set(check.screen_ids) - {s.screen_id for s in self.screens}:
                issues.append(f"{prefix} references an unknown screen ID.")
            titles.add(key)
            first = sequences.setdefault(signature, index)
            if first != index:
                issues.append(f"{prefix} duplicates browser_checks[{first}].")
        if total > _BROWSER_STEP_BUDGET:
            issues.append(f"{total} total steps (maximum {_BROWSER_STEP_BUDGET}).")
        return issues

    def invalid_routes(self) -> list[str]:
        """Report all broken paths in one repair before review or persistence."""
        return [
            screen.screen_id
            for screen in self.screens
            if not re.fullmatch(r"/(?!/)[a-zA-Z0-9/_-]*", screen.route)
        ]


class PrototypeScreen(PrototypeModel):
    """Return a complete self-contained document for one planned screen."""

    screen_id: str
    html: str = Field(min_length=100)


class PrototypeApplication(PrototypeModel):
    """Return one connected application with shared design, navigation and state."""

    html: str = Field(min_length=100)


class PrototypeInput(PrototypeModel):
    """Identify an immutable input used to generate this prototype revision."""

    artifact_id: UUID
    object_id: UUID
    kind: str
    checksum_sha256: str


class PrototypeBundle(PrototypeModel):
    """Persist the manifest and all generated documents as one immutable artifact."""

    prompt_version: str
    inputs: list[PrototypeInput]
    plan: PrototypePlan
    screens: list[PrototypeScreen] = Field(default_factory=list)
    application: PrototypeApplication | None = None

    @field_validator("plan")
    @classmethod
    def require_local_paths(cls, plan: PrototypePlan) -> PrototypePlan:
        """Prevent unvalidated route drafts from entering a saved bundle."""
        if plan.invalid_routes():
            raise ValueError("Each screen needs a local path.")
        if issues := plan.browser_check_issues():
            raise ValueError(" ".join(issues))
        return plan
