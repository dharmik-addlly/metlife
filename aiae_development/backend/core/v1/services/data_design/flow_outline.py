"""Canonical workflow plans and a compact provider response for large plans.

Validate the step inventory, planned writes, shared routes and scenario assignments
before drafting sections.
"""

from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, model_validator

from core.v1.services.agents.runtime.schemas import StructuredOutput
from core.v1.services.data_design.schemas import (
    DataFlowBranchReference,
    DataFlowScenarioExclusion,
    DataFlowTransition,
    FlowViewTarget,
    NonDataRequirement,
)


class PlannedStep(StructuredOutput):
    """Fix a step's identity, requirements and outgoing transitions."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    name: str
    kind: Literal["router", "action", "decision", "outcome"]
    requirement_ids: list[str]
    transitions: list[DataFlowTransition]


class FlowSection(StructuredOutput):
    """Assign a set of steps and scenarios to one writer."""

    step_ids: list[str] = Field(min_length=1)
    scenario_ids: list[str]


class WriteGuard(StructuredOutput):
    """Every route to a protected write must cross an explicit grant."""

    decision_step_id: str
    allowed_condition: str
    other_allowed_conditions: list[str] = Field(default_factory=list)
    write_step_id: str


class AuthorityCheck(StructuredOutput):
    """Record a comparison, never a new grant, for one flagged case."""

    scenario_id: str
    resolution: Literal["approved_role", "denial", "different_operation", "conflict"]
    grant: int | None = None


class PlannedCreation(StructuredOutput):
    """Bind a new record to the step where it must be created."""

    step_id: str = Field(pattern=r"^STEP-[0-9]{3}$")
    entity_id: str = Field(pattern=r"^ENT-[0-9]{3}$")


class FlowOutline(StructuredOutput):
    """Define the shared workflow graph, write guards and section assignments."""

    start_step_id: str
    steps: list[PlannedStep]
    sections: list[FlowSection]
    write_guards: list[WriteGuard] = Field(default_factory=list)
    creations: list[PlannedCreation] = Field(default_factory=list)
    authority_checks: list[AuthorityCheck] = Field(default_factory=list)
    required_views: list[FlowViewTarget]
    non_flow_scenarios: list[DataFlowScenarioExclusion]
    non_data_requirements: list[NonDataRequirement]
    unresolved_questions: list[str]


def _numbered_step(number: object) -> str:
    """Expand a numeric step suffix only within the canonical ID range."""
    if type(number) is not int or not 0 <= number <= 999:
        raise ValueError("Use the integer suffix of a STEP ID.")
    return f"STEP-{number:03d}"


def _case_id(value: object) -> str:
    """Preserve both digit strings, including leading zeroes, in a case ID."""
    if not isinstance(value, str):
        raise ValueError("Use the requirement and case suffixes separated by a dot.")
    requirement, _, case = value.partition(".")
    return f"REQ-{requirement}-SC-{case}"


StepNumber = Annotated[
    str,
    BeforeValidator(
        _numbered_step, json_schema_input_type=Annotated[int, Field(ge=0, le=999)]
    ),
]
CaseReference = Annotated[
    str,
    Field(pattern=r"^REQ-[0-9]{3,}-SC-[0-9]{2,}$"),
    BeforeValidator(
        _case_id,
        json_schema_input_type=Annotated[str, Field(pattern=r"^[0-9]{3,}\.[0-9]{2,}$")],
    ),
]


def _edge_ref(value: object) -> object:
    """Keep condition text intact; integer indices expand at outline level."""
    return value


EdgeCondition = Annotated[
    str,
    Field(min_length=1, max_length=500),
    BeforeValidator(_edge_ref, json_schema_input_type=str | int),
]


class _Edge(DataFlowTransition):
    """Serialize an outgoing transition with its abbreviated destination key."""

    to_step_id: StepNumber = Field(alias="to")
    condition: str = Field(alias="when", min_length=1, max_length=500)


class _Step(PlannedStep):
    """Serialize the planned node identity and outgoing transitions."""

    step_id: StepNumber = Field(alias="id")
    requirement_ids: list[str] = Field(alias="owners")
    transitions: list[_Edge] = Field(alias="edges")


class _Section(FlowSection):
    """Assign planned steps and scenarios to a compact drafting section."""

    step_ids: list[StepNumber] = Field(alias="steps", min_length=1)
    scenario_ids: list[CaseReference] = Field(alias="cases")


class _Guard(WriteGuard):
    """Encode the step that needs an authorized record write."""

    decision_step_id: StepNumber = Field(alias="decision")
    allowed_condition: EdgeCondition = Field(alias="allow")
    other_allowed_conditions: list[EdgeCondition] = Field(
        alias="also", default_factory=list
    )
    write_step_id: StepNumber = Field(alias="write")


class _Creation(PlannedCreation):
    """Identify planned record creation and its required guards."""

    step_id: StepNumber = Field(alias="step")
    entity_id: str = Field(alias="entity", pattern=r"^ENT-[0-9]{3}$")


class _Authority(AuthorityCheck):
    """Represent a scenario authority check using compact scenario references."""

    scenario_id: CaseReference = Field(alias="case")


class _Branch(DataFlowBranchReference):
    """Reference a directed branch using the compact step encoding."""

    from_step_id: StepNumber = Field(alias="step")
    condition: EdgeCondition = Field(alias="when")


class _View(FlowViewTarget):
    """Describe a requested diagram view using indexed steps and branches."""

    required_step_ids: list[StepNumber] = Field(alias="steps", min_length=1)
    required_branches: list[_Branch] = Field(alias="branches", default_factory=list)


class _Exclusion(DataFlowScenarioExclusion):
    """Tie an external scenario exclusion to its compact scenario reference."""

    scenario_id: CaseReference = Field(alias="case")


class CompactFlowOutline(FlowOutline):
    """Decode short provider keys and references before graph validation or storage."""

    start_step_id: StepNumber = Field(alias="start")
    steps: list[_Step]
    sections: list[_Section]
    write_guards: list[_Guard] = Field(alias="guards", default_factory=list)
    creations: list[_Creation] = Field(default_factory=list)
    authority_checks: list[_Authority] = Field(alias="authority", default_factory=list)
    required_views: list[_View] = Field(alias="views")
    non_flow_scenarios: list[_Exclusion] = Field(alias="excluded")

    @model_validator(mode="before")
    @classmethod
    def _expand_edge_indices(cls, data: object) -> object:
        """Expand integer edge indices in guards and views to exact edge conditions."""
        if not isinstance(data, dict):
            return data
        edges_by_step: dict[int, list[str]] = {}
        for step in data.get("steps") or ():
            if not isinstance(step, dict) or not isinstance(step.get("id"), int):
                continue
            edges = step.get("edges") or ()
            if all(
                isinstance(e, dict) and isinstance(e.get("when"), str) for e in edges
            ):
                edges_by_step[step["id"]] = [e["when"] for e in edges]

        def resolve(step_id: object, value: object) -> object:
            """Map an integer edge index to its step condition string when valid."""
            if type(value) is int and isinstance(step_id, int):
                conds = edges_by_step.get(step_id, ())
                if 0 <= value < len(conds):
                    return conds[value]
            return value

        copied = dict(data)
        if isinstance(data.get("guards"), list):
            copied["guards"] = [
                {
                    **g,
                    "allow": resolve(g.get("decision"), g.get("allow")),
                    "also": [
                        resolve(g.get("decision"), item)
                        for item in (g.get("also") or ())
                    ],
                }
                if isinstance(g, dict)
                else g
                for g in data["guards"]
            ]
        if isinstance(data.get("views"), list):
            copied["views"] = [
                {
                    **v,
                    "branches": [
                        {**b, "when": resolve(b.get("step"), b.get("when"))}
                        if isinstance(b, dict)
                        else b
                        for b in (v.get("branches") or ())
                    ],
                }
                if isinstance(v, dict)
                else v
                for v in data["views"]
            ]
        return copied
