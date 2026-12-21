"""Structured model outputs for project-specific screen design and HTML.

The model chooses screens, fields, journeys and visual design from approved evidence.
These contracts describe the saved result without prescribing a business screen set.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

JourneyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class PrototypeModel(BaseModel):
    """Reject undeclared fields in generated and persisted prototypes."""

    model_config = ConfigDict(extra="forbid")


class PrototypeInteraction(PrototypeModel):
    """Describe an evidenced screen action or an explicitly unresolved choice."""

    label: str = Field(min_length=1)
    behavior: str = Field(min_length=1)
    target_screen_id: str | None = None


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
    route: str = Field(pattern=r"^/[a-zA-Z0-9/_-]*$")
    purpose: str = Field(min_length=1)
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
    screen_ids: list[str] = Field(default_factory=list)
    rationale: str = Field(min_length=1)


class PrototypeCriterion(PrototypeModel):
    """Account for an exact implementation-plan obligation in the UI handoff."""

    requirement_id: str
    criterion_id: str | None = Field(default=None, pattern=r"^CRIT-[0-9a-f]{16}$")
    source_quote: str = ""
    acceptance_criterion: str = ""
    task_ids: list[str] = Field(default_factory=list)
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

    action: Literal["click", "fill", "select", "check", "text", "count", "visible"]
    selector: str = Field(min_length=1, max_length=160)
    value: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def check_action_value(self) -> Self:
        """Require only the argument that the selected browser operation accepts."""
        if not self.selector.strip() or ">>" in self.selector:
            raise ValueError("Use a nonempty CSS selector without automation syntax.")
        if (self.value is not None) != (
            self.action in {"fill", "select", "text", "count"}
        ):
            raise ValueError("Only fill, select, text, and count require a value.")
        if self.action == "count" and (
            not self.value.isascii()
            or not self.value.isdecimal()
            or len(self.value) > 5
        ):
            raise ValueError("A count must be a non-negative integer as text.")
        if self.action in {"text", "select"} and not self.value.strip():
            raise ValueError("Supply the visible text or option label to match.")
        return self


class PrototypeBrowserCheck(PrototypeModel):
    """Name one business action and the outcome a reviewer can observe."""

    title: JourneyText = Field(max_length=120)
    steps: list[PrototypeBrowserStep] = Field(min_length=2, max_length=24)

    @model_validator(mode="after")
    def check_sequence(self) -> Self:
        """Require a control action followed by an observable assertion."""
        assertions = {"text", "count", "visible"}
        if self.steps[-1].action not in assertions or all(
            step.action in assertions for step in self.steps
        ):
            raise ValueError("Exercise a control and finish by asserting the result.")
        return self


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
    browser_checks: list[PrototypeBrowserCheck] = Field(
        default_factory=list, max_length=3
    )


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
