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
