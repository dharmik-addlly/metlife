"""Model-selected tools and source-bound observations for provisioned stacks.

Describe paged reads, literal searches, anchored edits and configured commands without
prescribing a language, application structure or business implementation.
"""

from typing import ClassVar, Literal

from pydantic import Field, field_validator, model_validator

from core.v1.services.agents.runtime.structured_response import OutputRule
from core.v1.services.build.editing import ProjectRepair
from core.v1.services.build.schemas import BuildModel, BuildProject
from model.api.v1.build_runtime import RuntimeCommand


class SourceRead(BuildModel):
    """Page through an authoritative source file instead of resending the project."""

    path: str
    start_line: int = Field(default=1, ge=1)
    line_count: int = Field(default=100, ge=1, le=200)


class SourceSearch(BuildModel):
    """Search literal text in selected source paths; omitted paths mean all source."""

    text: str = Field(min_length=1, max_length=300)
    paths: list[str] = Field(default_factory=list, max_length=80)


class EvidenceRead(BuildModel):
    """Read a page from an approved artifact listed in the coding context."""

    artifact_id: str
    section: str | None = None
    offset: int = Field(default=0, ge=0)


class SourceLineEdit(BuildModel):
    """Replace inclusive numbered lines from a specific source snapshot."""

    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    replacement: str = Field(max_length=100_000)


class CodingStep(BuildModel):
    """Describe a small unit of work whose progress can be observed locally."""

    objective: str = Field(min_length=1, max_length=160)
    action: Literal["inspect", "edit", "check"]
    paths: list[str] = Field(default_factory=list, max_length=8)
    commands: list[int] = Field(default_factory=list, max_length=12)


class CodingTurn(BuildModel):
    """Choose useful inspections, edits and provisioned checks in one model turn."""

    provider_bounds: ClassVar[tuple[str, ...]] = ("handoff", "evidence_reads")
    decision: Literal["continue", "finish", "blocked"] = Field(
        description=f"{OutputRule.blocked_actions.value} {OutputRule.mixed_edits.value}"
    )
    rationale: str = Field(
        default="", max_length=3000, description="Required only for blocked decisions."
    )
    memory: str = Field(default="", max_length=6000)
    plan: list[CodingStep] = Field(default_factory=list, max_length=8)
    handoff: str = Field(
        default="", max_length=600, description="On finish only. Use one short summary."
    )
    reads: list[SourceRead] = Field(default_factory=list, max_length=12)
    searches: list[SourceSearch] = Field(default_factory=list, max_length=4)
    evidence_reads: list[EvidenceRead] = Field(default_factory=list, max_length=4)
    draft: BuildProject | None = None
    patch: ProjectRepair | None = None
    line_edits: list[SourceLineEdit] = Field(default_factory=list, max_length=80)
    commands: list[int] = Field(default_factory=list, max_length=20)
    diagnostics: list[RuntimeCommand] = Field(default_factory=list, max_length=4)
    next_step_complex: bool | None = Field(
        default=None,
        description=(
            "For a continuing turn, indicate whether the next action needs deeper "
            "reasoning based on the work remaining. Omit when uncertain."
        ),
        exclude_if=lambda value: value is None,
    )

    @field_validator("plan", mode="before")
    @classmethod
    def split_long_steps(cls, plan: object) -> object:
        """Preserve every planned path and validate the resulting steps normally."""
        if not isinstance(plan, list) or len(plan) > 8:
            return plan
        steps = []
        for step in plan:
            paths = step.get("paths") if isinstance(step, dict) else None
            if not isinstance(paths, list) or len(paths) <= 8:
                steps.append(step)
                continue
            if len(paths) > 64:
                return plan
            steps.extend(
                {**step, "paths": paths[start : start + 8]}
                for start in range(0, len(paths), 8)
            )
        return steps

    @model_validator(mode="after")
    def unambiguous_action(self) -> CodingTurn:
        """A turn cannot both replace a project and incrementally patch it."""
        if self.draft is not None and (self.patch is not None or self.line_edits):
            raise OutputRule.mixed_edits.error()
        if self.decision == "blocked" and not self.rationale.strip():
            raise OutputRule.missing_blocker.error()
        if self.decision == "blocked" and (
            self.draft
            or self.patch
            or self.line_edits
            or self.commands
            or self.diagnostics
            or self.reads
            or self.searches
            or self.evidence_reads
        ):
            raise OutputRule.blocked_actions.error()
        return self


class CodingObservation(BuildModel):
    """Record actual tool results without treating model claims as executed evidence."""

    sequence: int
    source_sha256: str | None
    decision: str
    observations_json: str
    latency_ms: int = Field(ge=0)
    model_latency_ms: int = Field(default=0, ge=0)
    rationale: str = ""
    progress_sha256: str | None = None
    executor_sha256: str | None = None
    next_step_complex: bool | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class PendingSourceWrite(BuildModel):
    """Bind a turn to its intended project, including task ownership and file modes."""

    sequence: int
    action: Literal["draft", "patch"]
    project_sha256: str


class CodingSession(BuildModel):
    """Keep compact task memory and a bounded resumable tool journal."""

    memory: str = ""
    plan: list[CodingStep] = Field(default_factory=list)
    inspected: dict[str, str] = Field(default_factory=dict)
    edited: dict[str, str] = Field(default_factory=dict)
    pending_write: PendingSourceWrite | None = None
    progress_epoch_sha256: str | None = None
    progress_epoch_start: int = Field(default=0, ge=0)
    observations: list[CodingObservation] = Field(default_factory=list)
