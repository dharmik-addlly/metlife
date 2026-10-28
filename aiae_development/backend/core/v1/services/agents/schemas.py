"""Strict structured outputs returned by AI providers."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from utils.v1.enum import QuestionAnswerMode


class StructuredOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ClarificationQuestionOutput(StructuredOutput):
    topic: str = Field(min_length=1)
    question: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    required: bool
    source_references: list[str] = Field(default_factory=list)
    answer_mode: QuestionAnswerMode
    suggested_answers: list[str] = Field(default_factory=list, max_length=7)


class ClarificationBatchOutput(StructuredOutput):
    questions: list[ClarificationQuestionOutput] = Field(default_factory=list)


class GroundedChatOutput(StructuredOutput):
    answer: str = Field(min_length=1)
    evidence_basis: Literal["documents", "formal_records", "mixed", "none"]
    source_references: list[str] = Field(default_factory=list)


class UnderstandingStatementOutput(StructuredOutput):
    text: str = Field(min_length=1)
    classification: Literal["supported", "assumption", "conflict", "gap"]
    source_references: list[str] = Field(default_factory=list)


class UnderstandingSectionOutput(StructuredOutput):
    heading: str = Field(min_length=1)
    statements: list[UnderstandingStatementOutput] = Field(min_length=1)


class UnderstandingOutput(StructuredOutput):
    sections: list[UnderstandingSectionOutput] = Field(min_length=1)


class ContextPackageStatementOutput(StructuredOutput):
    text: str = Field(min_length=1)
    classification: Literal["supported", "assumption", "open_item"]
    source_references: list[str] = Field(default_factory=list)


class ContextPackageSectionOutput(StructuredOutput):
    heading: str = Field(min_length=1)
    statements: list[ContextPackageStatementOutput] = Field(min_length=1)


class ContextPackageOutput(StructuredOutput):
    sections: list[ContextPackageSectionOutput] = Field(min_length=1)


class RequirementOutput(StructuredOutput):
    requirement_id: str = Field(pattern=r"^REQ-[0-9]{3,}$")
    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    requirement_type: Literal["business", "functional", "non_functional", "control"]
    priority: Literal["must", "should", "could"]
    acceptance_criteria: list[str] = Field(min_length=1)
    exclusions: list[str] = Field(default_factory=list)
    source_references: list[str] = Field(min_length=1)


class RequirementsBaselineOutput(StructuredOutput):
    requirements: list[RequirementOutput] = Field(min_length=1)
    assumptions: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class TestCaseOutput(StructuredOutput):
    case_id: str = Field(pattern=r"^TC-[0-9]{3,}$")
    requirement_ids: list[str] = Field(min_length=1)
    title: str = Field(min_length=1)
    category: Literal[
        "positive",
        "negative",
        "boundary",
        "failure",
        "consent",
        "permission",
        "recovery",
    ]
    preconditions: list[str] = Field(default_factory=list)
    steps: list[str] = Field(min_length=1)
    expected_result: str = Field(min_length=1)
    mandatory: bool


class TestCaseBaselineOutput(StructuredOutput):
    cases: list[TestCaseOutput] = Field(min_length=1)
