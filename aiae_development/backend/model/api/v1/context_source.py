"""Shared source-selection contracts for Context actions.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from uuid import UUID

from pydantic import Field

from model.api.v1.conversation import StrictRequest, StrictResponse
from utils.v1.constant import MAX_QUESTION_SUGGESTED_ANSWERS
from utils.v1.enum import QuestionAnswerMode


class SourceUseResponse(StrictResponse):
    """Return source use data through the API."""

    artifact_id: UUID
    filename: str
    reason: str | None = None


class SourceSelectionRequest(StrictRequest):
    """Validate the API input for source selection."""

    artifact_ids: list[UUID] | None = None


class ContextResponseGenerateRequest(SourceSelectionRequest):
    """Validate the API input for context response generate."""


class ClarificationGenerateRequest(SourceSelectionRequest):
    """Validate the API input for clarification generate."""


class ClarificationQuestionResponse(StrictResponse):
    """Return clarification question data through the API."""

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
    recommended_answer: str | None = None
    is_required: bool
