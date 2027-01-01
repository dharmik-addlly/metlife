"""Strict structured outputs returned by AI providers.

These Pydantic models validate clarification, Context, requirements and test-case
responses before persistence. Extra fields are rejected so malformed or unexpected model
output cannot silently enter the lifecycle.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from core.v1.services.agents.runtime.structured_response import OutputRule
from utils.v1.constant import MAX_WORK_ITEM_TITLE_LENGTH
from utils.v1.enum import QuestionAnswerMode


class StructuredOutput(BaseModel):
    """Validate the model output for structured."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ClarificationQuestionOutput(StructuredOutput):
    """Validate the model output for clarification question."""

    topic: str = Field(min_length=1)
    question: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    required: bool
    source_references: list[str] = Field(default_factory=list)
    answer_mode: QuestionAnswerMode
    suggested_answers: list[str] = Field(default_factory=list, max_length=7)
    role_column: str | None = Field(
        default=None,
        max_length=120,
        description="Exact role column heading for a role-selection question.",
    )
    recommended_answer: str | None = Field(default=None, max_length=2000)


class ClarificationDecisionOutput(StructuredOutput):
    """Tie a submitted decision to its supporting evidence or remaining question."""

    question_id: str = Field(min_length=1)
    status: Literal["resolved", "partial", "unknown", "conflicting"]
    resolution_evidence_ids: list[str] = Field(default_factory=list)
    follow_up_number: int | None = Field(default=None, ge=1)


class ClarificationBatchOutput(StructuredOutput):
    """Return the ordered questions and reviews of submitted decisions."""

    questions: list[ClarificationQuestionOutput] = Field(default_factory=list)
    decision_reviews: list[ClarificationDecisionOutput] = Field(default_factory=list)


class RequirementChangeProposalOutput(StructuredOutput):
    """A new requirement or an amendment to one saved requirement."""

    requirement_id: str = Field(pattern=r"^(REQ-[0-9]{3,}|NEW)$")
    change: str = Field(min_length=1, max_length=1500)


class StageChangeOutput(StructuredOutput):
    """Identify one supported lifecycle deliverable and a concrete amendment."""

    kind: Literal[
        "context_package",
        "data_mapping_feasibility",
        "data_flow_design",
        "entity_relationship_design",
        "architecture_design",
        "test_case_baseline",
        "html_prototype",
        "synthetic_dataset",
        "implementation_plan",
        "build_candidate",
        "final_test_report",
    ]
    change: str = Field(min_length=1, max_length=1500)
    requires_mapping_refresh: bool = Field(
        default=False,
        description="True if an ER change adds, splits, or removes entities/tables.",
    )
    pk_rename_target: str | None = Field(
        default=None,
        max_length=64,
        pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$",
        description="New column name when renaming every table's single primary key.",
    )


class ReviewAnswerOutput(StructuredOutput):
    """Trace a concrete decision to the user or the recommendation they accepted."""

    source: Literal["user", "recommendation"]
    text: str = Field(min_length=1, max_length=4000)
    question_ref: int | None = Field(default=None, ge=1)


class GroundedChatOutput(StructuredOutput):
    """Validate the model output for grounded chat."""

    evidence_basis: Literal[
        "documents", "formal_records", "mixed", "conversation", "none", "out_of_scope"
    ]
    answer: str = Field(min_length=1)
    source_references: list[str] = Field(default_factory=list)
    review_answer: ReviewAnswerOutput | None = None
    requirement_change: RequirementChangeProposalOutput | None = None
    stage_change: StageChangeOutput | None = None
    change_intent: Literal["apply", "advisory", "confirm_previous"] = "advisory"
    change_blocked: bool = Field(
        default=False,
        description="True for a scope conflict or missing upstream approval.",
    )


class ReviewSuggestion(StructuredOutput):
    """One editable recommendation, with no fields for saving or changing work."""

    evidence_basis: Literal["conversation", "documents", "formal_records", "mixed"]
    proposed_answer: str = Field(min_length=1, max_length=2000)
    reason: str = Field(min_length=1, max_length=600)
    source_references: list[str] = Field(default_factory=list)


class SavedAnswerAssessment(GroundedChatOutput):
    """Separate an answer's actual effect from ordinary conversational intent."""

    effect: Literal["update", "already_reflected", "deferred", "conflict"]
    related_changes: list[StageChangeOutput] = Field(
        default_factory=list, max_length=12
    )


PermissionAction = Annotated[
    str, Field(min_length=1, max_length=80, pattern=r"^[^·\r\n]+$")
]
PermissionScope = Annotated[
    str, Field(min_length=1, max_length=240, pattern=r"^[^·\r\n]+$")
]


class ContextPermission(StructuredOutput):
    """A single authority claim. Use the words in the cited evidence."""

    role: str = Field(min_length=1, max_length=100, pattern=r"^[^·\r\n]+$")
    action: PermissionAction
    scope: PermissionScope
    rule_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=240,
        pattern=r"^[^·\r\n]+$",
        exclude_if=lambda value: value is None,
        description="Exact source requirement ID governing this grant, if identified.",
    )

    def as_text(self) -> str:
        """Render the canonical role, action and scope for a permission row."""
        grant = f"Permission · {self.role} · {self.action} · {self.scope}"
        return f"{grant} · {self.rule_id}" if self.rule_id else grant


class ContextPackageStatementOutput(StructuredOutput):
    """Validate the model output for context package statement."""

    text: str = Field(
        min_length=1,
        description='Statement prose, or "Permission" for a structured grant.',
    )
    classification: Literal["supported", "assumption", "open_item"] = Field(
        description=OutputRule.permission_evidence.value
    )
    source_references: list[str] = Field(default_factory=list)
    permission: ContextPermission | None = Field(
        default=None,
        exclude_if=lambda v: v is None,
    )

    @model_validator(mode="after")
    def bind_permission(self) -> ContextPackageStatementOutput:
        """Use one canonical row for review, display and later revision."""
        serialized = self.text.startswith("Permission · ")
        if self.permission is None and serialized:
            parts = self.text.split(" · ")
            if len(parts) not in (4, 5):
                raise OutputRule.permission_format.error()
            self.permission = ContextPermission(
                role=parts[1],
                action=parts[2],
                scope=parts[3],
                rule_id=parts[4] if len(parts) == 5 else None,
            )
        if self.permission is not None:
            if self.classification != "supported" or not self.source_references:
                raise OutputRule.permission_evidence.error()
            # The structured grant owns the display label. A second serialized
            # grant must still agree with it, including scope and rule ID.
            canonical = self.permission.as_text()
            if serialized and self.text != canonical:
                raise OutputRule.permission_conflict.error()
            self.text = canonical
        return self


class ContextPackageSectionOutput(StructuredOutput):
    """Validate the model output for context package section."""

    heading: str = Field(min_length=1, max_length=120)
    statements: list[ContextPackageStatementOutput] = Field(default_factory=list)


class SourceInventoryItem(StructuredOutput):
    """An independently named source obligation with its original evidence."""

    model_config = ConfigDict(frozen=True)

    source_reference: str = Field(min_length=1)
    kind: Literal["need", "case"]
    identifier: str = Field(min_length=1, max_length=240)
    quote: str = Field(min_length=1, max_length=2000)


class ContextPackageOutput(StructuredOutput):
    """Validate the model output for context package."""

    sections: list[ContextPackageSectionOutput] = Field(min_length=1)
    source_inventory: list[SourceInventoryItem] = Field(
        default_factory=list, exclude_if=lambda items: not items
    )

    def statement_json(self) -> str:
        """Send canonical statement anchors once. Keep source quotes in evidence."""
        return self.model_dump_json(
            exclude={
                "source_inventory": True,
                "sections": {"__all__": {"statements": {"__all__": {"permission"}}}},
            }
        )


class RequirementImplementationDetailOutput(StructuredOutput):
    """Describe one implementation concern without hiding unresolved decisions."""

    area: Literal[
        "user_experience",
        "business_rule",
        "integration",
        "identity_security",
        "data",
        "observability",
        "operations",
        "other",
    ]
    detail: str = Field(min_length=1)
    status: Literal["specified", "decision_required"]


type RequirementScenarioType = Literal[
    "positive",
    "negative",
    "boundary",
    "edge",
    "failure",
    "consent",
    "permission",
    "recovery",
]


class RequirementScenarioOutput(StructuredOutput):
    """Describe one observable scenario belonging to a requirement story."""

    scenario_id: str = Field(pattern=r"^REQ-[0-9]{3,}-SC-[0-9]{2,}$")
    scenario_type: RequirementScenarioType
    coverage_status: Literal["specified", "decision_required"]
    coverage_rationale: str = Field(min_length=1)
    title: str = Field(min_length=1)
    given: str = Field(min_length=1)
    when: str = Field(min_length=1)
    then: str = Field(min_length=1)


type DeliveryPriority = Literal["must", "should", "could"]
type PriorityRecommendation = Annotated[
    str, Field(min_length=1, max_length=240, pattern=r"^[^\r\n]+$")
]


class RequirementOutput(StructuredOutput):
    """Validate the model output for requirement."""

    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    title: str = Field(min_length=1, max_length=MAX_WORK_ITEM_TITLE_LENGTH)
    description: str = Field(min_length=1)
    requirement_type: Literal["business", "functional", "non_functional", "control"]
    priority: Literal["must", "should", "could", "decision_required"]
    priority_recommendation: PriorityRecommendation | None = None
    implementation_details: list[RequirementImplementationDetailOutput] = Field(
        min_length=1
    )
    dependencies: list[str] = Field(default_factory=list)
    acceptance_scenarios: list[RequirementScenarioOutput] = Field(min_length=1)
    exclusions: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(min_length=1)


class RequirementsBaselineOutput(StructuredOutput):
    """Validate the model output for requirements baseline."""

    requirements: list[RequirementOutput] = Field(min_length=1)
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class BusinessUATView(StructuredOutput):
    """A business tester's view of an original acceptance case."""

    scenario: str = Field(min_length=1)
    steps: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_nonblank_projection(self) -> BusinessUATView:
        """Reject acceptance rows lacking executable steps or observable results."""
        if not all(
            value.strip()
            for value in (self.scenario, *self.steps, self.expected_result)
        ):
            raise OutputRule.business_steps.error()
        return self


class TestCaseOutput(StructuredOutput):
    """Validate the model output for test case."""

    case_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    requirement_ids: list[str] = Field(min_length=1)
    scenario_ids: list[str] = Field(min_length=1)
    title: str = Field(min_length=1)
    category: Literal[
        "positive",
        "negative",
        "boundary",
        "edge",
        "failure",
        "consent",
        "permission",
        "recovery",
    ]
    preconditions: list[str] = Field(default_factory=list)
    prerequisite_records: list[str] = Field(
        default_factory=list,
        description=(
            "Exact pre-existing record IDs or emails that must be seeded before "
            "this case runs. Omit field/column names, table names, clock "
            "constants (e.g. T_NOW), enum statuses, and session labels."
        ),
    )
    steps: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    mandatory: bool
    audience: Literal["business", "technical"]
    business_workflow: str | None = Field(
        description=(
            f"{OutputRule.business_workflow.value} "
            f"{OutputRule.technical_workflow.value}"
        )
    )
    business_uat: BusinessUATView | None = None
    reuse_business_steps: bool = Field(
        default=False, exclude=True, description=OutputRule.shared_steps.value
    )

    @model_validator(mode="after")
    def validate_business_workflow(self) -> TestCaseOutput:
        """Keep dedicated technical checks outside business workflow groups."""
        if self.reuse_business_steps:
            if self.audience != "business" or self.business_uat is not None:
                raise OutputRule.shared_steps.error()
            self.business_uat = BusinessUATView(
                scenario=self.title,
                steps=self.steps.copy(),
                expected_result=self.expected_result,
            )
            self.reuse_business_steps = False
        if self.audience == "business" and not self.business_workflow:
            raise OutputRule.business_workflow.error()
        if self.audience == "technical" and (
            self.business_workflow is not None or self.business_uat is not None
        ):
            raise OutputRule.technical_workflow.error()
        return self


class TestCaseRetirement(StructuredOutput):
    """Explain where a removed proof went during a baseline revision."""

    prior_case_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    replacement_case_id: str | None = Field(default=None, pattern=r"^TC-[0-9]{3,}$")
    reason: str = Field(min_length=1)


class TestCaseBaselineOutput(StructuredOutput):
    """Validate the model output for test case baseline."""

    cases: list[TestCaseOutput] = Field(min_length=1)
    retirements: list[TestCaseRetirement] = Field(default_factory=list)


class TestCaseRevisionOutput(StructuredOutput):
    """Carry changed and new cases, plus explicitly retired IDs."""

    cases: list[TestCaseOutput]
    retirements: list[TestCaseRetirement]
