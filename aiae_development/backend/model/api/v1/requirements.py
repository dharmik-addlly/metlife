"""Contracts for the governed Requirements stage."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from model.api.v1.conversation import MessageResponse, StrictRequest, StrictResponse
from utils.v1.constant import MAX_CONVERSATION_VIEW_KEY_LENGTH, MAX_MESSAGE_BODY_LENGTH
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)


class RequirementsArtifactResponse(StrictResponse):
    message: MessageResponse
    artifact_id: UUID
    approval_ids: list[UUID]


class RequirementsDecisionRequest(StrictRequest):
    artifact_id: UUID
    decision: ContextDecision
    comment: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )

    @model_validator(mode="after")
    def require_change_comment(self) -> RequirementsDecisionRequest:
        if self.decision is ContextDecision.REQUEST_CHANGES and not self.comment:
            raise ValueError("Requesting changes requires a comment.")
        return self


class RequirementsDecisionResponse(StrictResponse):
    approval_id: UUID
    status: ApprovalStatus
    remaining_roles: list[RoleKey]
    current_stage: LifecycleStage
    conversation_status: ConversationStatus


class StartRequirementsAction(StrictRequest):
    action: Literal["start_requirements"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class DecideRequirementsAction(RequirementsDecisionRequest):
    action: Literal["decide_requirements"]
    conversation_id: UUID


class DecideTestCasesAction(RequirementsDecisionRequest):
    action: Literal["decide_test_cases"]
    conversation_id: UUID


class ReviseRequirementsAction(StrictRequest):
    action: Literal["revise_requirements"]
    conversation_id: UUID


class ReviseTestCasesAction(StrictRequest):
    action: Literal["revise_test_cases"]
    conversation_id: UUID
