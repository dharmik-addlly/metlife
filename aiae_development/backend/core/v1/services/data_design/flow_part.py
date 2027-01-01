"""Complete section details and a lossless provider encoding for large flows.

Reconstruct full step and scenario details from a section response using the supplied
source reference index.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field

from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.flow_outline import CaseReference, StepNumber
from core.v1.services.data_design.rendering import DataDesignValidationError
from core.v1.services.data_design.schemas import (
    DataFlowCitation,
    RecordWrite,
    ScenarioPath,
    ScenarioRun,
)


class StepDetails(StructuredOutput):
    """Describe how one planned step handles data, rules and failures."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    actor: str | None = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=800)
    input_ids: list[str]
    output_ids: list[str]
    record_writes: list[RecordWrite] = Field(default_factory=list)
    rules: list[str]
    failure_handling: list[str]
    evidence: list[DataFlowCitation] = Field(min_length=1)


class ScenarioLink(StructuredOutput):
    """A writer's explicit attribution of its case to a shared operation."""

    scenario_id: str
    step_id: str


class FlowPart(StructuredOutput):
    """Collect a section's step details, scenario paths and open questions."""

    steps: list[StepDetails]
    scenario_paths: list[ScenarioPath]
    unresolved_questions: list[str]
    scenario_links: list[ScenarioLink] = Field(
        default_factory=list, exclude_if=lambda links: not links
    )


class IndexedCitation(StructuredOutput):
    """Reference an entry in this writer's evidence table."""

    source: int = Field(ge=1, strict=True)
    locator: str = Field(alias="at", min_length=1, max_length=240)


class _Write(RecordWrite):
    """Encode a record mutation using its original entity and operation."""
    entity_id: str = Field(alias="entity", pattern=r"^ENT-[0-9]{3}$")
    operation: Literal["create", "update", "delete"] = Field(alias="op")


class _Step(StepDetails):
    """Encode step details with the shared evidence reference table."""
    step_id: StepNumber = Field(alias="id")
    input_ids: list[str] = Field(alias="inputs")
    output_ids: list[str] = Field(alias="outputs")
    record_writes: list[_Write] = Field(alias="writes", default_factory=list)
    failure_handling: list[str] = Field(alias="failures")
    evidence: list[IndexedCitation] = Field(min_length=1)


class _Run(ScenarioRun):
    """Record the ordered trigger, intermediate and outcome step references."""
    trigger_step_id: StepNumber = Field(alias="start")
    required_step_ids: list[StepNumber] = Field(alias="via", default_factory=list)
    result_step_ids: list[StepNumber] = Field(alias="ends", min_length=1)


class _Path(_Run):
    """Associate a scenario with its primary and additional execution paths."""
    scenario_id: CaseReference = Field(alias="case")
    additional_runs: list[_Run] = Field(alias="runs", default_factory=list)


class _Link(ScenarioLink):
    """Associate one evidence-backed scenario with its step."""
    scenario_id: CaseReference = Field(alias="case")
    step_id: StepNumber = Field(alias="step")


class CompactFlowPart(StructuredOutput):
    """Decode numeric references before validating or caching a section."""

    steps: list[_Step]
    scenario_paths: list[_Path] = Field(alias="paths")
    unresolved_questions: list[str] = Field(alias="questions")
    scenario_links: list[_Link] = Field(alias="links", default_factory=list)

    def expand(self, sources: tuple[UUID, ...]) -> FlowPart:
        """Resolve only this request's source indices and preserve each locator."""
        data = self.model_dump()
        for step in data["steps"]:
            for citation in step["evidence"]:
                index = citation.pop("source")
                if index > len(sources):
                    raise DataDesignValidationError(
                        "Cite an artifact supplied to this section using its exact ID."
                    )
                citation["artifact_id"] = sources[index - 1]
        return FlowPart.model_validate(data)
