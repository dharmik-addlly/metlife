"""Pydantic contracts for exact-version conversations and messages.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from model.api.v1 import Page
from utils.v1.constant import (
    MAX_CONVERSATION_VIEW_KEY_LENGTH,
    MAX_MESSAGE_BODY_LENGTH,
)
from utils.v1.enum import (
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
)


class StrictRequest(BaseModel):
    """Validate the API input used for strict request."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class StrictResponse(BaseModel):
    """Describe the API response returned for strict response."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)


class ConversationCreateRequest(StrictRequest):
    """Validate the API input for conversation create."""

    stage_key: LifecycleStage
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class ConversationStatusUpdateRequest(StrictRequest):
    """Validate the API input for conversation status update."""

    status: ConversationStatus
    resolution_summary: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )

    @model_validator(mode="after")
    def validate_resolution_summary(self) -> ConversationStatusUpdateRequest:
        """Validate resolution summary."""
        if self.status == ConversationStatus.RESOLVED and not self.resolution_summary:
            raise ValueError("Resolving a conversation requires a summary.")
        if (
            self.status == ConversationStatus.OPEN
            and self.resolution_summary is not None
        ):
            raise ValueError("Reopening a conversation cannot include a summary.")
        return self


class ConversationResponse(StrictResponse):
    """Return conversation data through the API."""

    id: UUID
    system_id: UUID
    created_by_id: UUID
    system_version_id: UUID
    created_at: datetime
    stage_key: LifecycleStage
    view_key: str | None
    status: ConversationStatus
    resolution_summary: str | None
    resolved_at: datetime | None


class MessageCreateRequest(StrictRequest):
    """Validate the API input for message create."""

    body: str = Field(min_length=1)
    artifact_ids: list[UUID] = Field(default_factory=list)


class SelectedChangeProposal(StrictResponse):
    """Keep an owner's exact selection on a proposal through confirmation."""

    target_id: str | None = Field(default=None, exclude_if=lambda v: v is None)
    revision_mode: Literal["appearance_only"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    def selection(self) -> dict:
        """Return the saved revision target and any requested appearance change."""
        return self.model_dump(
            include={"target_id", "revision_mode"}, exclude_none=True
        )


class RequirementChangeProposal(SelectedChangeProposal):
    """A chat suggestion bound to a specific saved requirements version."""

    artifact_id: UUID
    revision: int
    requirement_id: str
    title: str
    change: str
    affected_kinds: list[str] = Field(default_factory=list)


class StageChangeProposal(SelectedChangeProposal):
    """A proposed change bound to an exact saved stage version."""

    artifact_id: UUID
    kind: str
    change: str
    requires_mapping_refresh: bool = False
    pk_rename_target: str | None = None


class MessageOutput(StrictResponse):
    """Identify the exact saved artifact produced by a conversation message."""

    artifact_id: UUID
    kind: str
    revision: int


class MessageResponse(StrictResponse):
    """Return message data through the API."""

    id: UUID
    conversation_id: UUID
    sender_id: UUID | None
    reply_to_message_id: UUID | None
    generated_by_execution_id: UUID | None
    sender_type: MessageSenderType
    sequence_no: int
    body: str
    message_kind: MessageKind
    question_batch_id: UUID | None
    question_topic: str | None
    question_reason: str | None
    question_answer_mode: QuestionAnswerMode | None
    question_source_references_text: str | None
    suggested_answers_text: str | None
    recommended_answer: str | None = None
    is_required: bool | None
    artifact_ids: list[UUID] = Field(default_factory=list)
    output: MessageOutput | None = None
    requirement_change: RequirementChangeProposal | None = None
    stage_change: StageChangeProposal | None = None
    change_run_id: UUID | None = None
    updated_display_artifact_id: UUID | None = None
    created_at: datetime


class ConversationDetailResponse(ConversationResponse):
    """Return conversation detail data through the API."""

    messages: Page[MessageResponse]
