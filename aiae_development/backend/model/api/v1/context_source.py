"""Shared source-selection contracts for Context actions."""

from uuid import UUID

from pydantic import Field

from model.api.v1.conversation import StrictRequest, StrictResponse
from utils.v1.constant import MAX_QUESTION_SUGGESTED_ANSWERS
from utils.v1.enum import QuestionAnswerMode


class SourceUseResponse(StrictResponse):
    artifact_id: UUID
    filename: str
    reason: str | None = None


class SourceSelectionRequest(StrictRequest):
    artifact_ids: list[UUID] | None = None


class ContextResponseGenerateRequest(SourceSelectionRequest):
    pass


class ClarificationGenerateRequest(SourceSelectionRequest):
    pass


class ClarificationQuestionResponse(StrictResponse):
    id: UUID
    question: str
    topic: str
    reason: str
    answer_mode: QuestionAnswerMode
    source_references: list[str] = Field(default_factory=list)
    suggested_answers: list[str] = Field(
        default_factory=list,
        max_length=MAX_QUESTION_SUGGESTED_ANSWERS,
    )
    is_required: bool
