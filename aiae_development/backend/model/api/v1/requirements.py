"""Contracts for the governed Requirements stage.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from model.api.v1.conversation import MessageResponse, StrictRequest, StrictResponse
from model.api.v1.revision_scope import RevisionSelection
from utils.v1.constant import MAX_CONVERSATION_VIEW_KEY_LENGTH, MAX_MESSAGE_BODY_LENGTH
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)


class ArtifactQAReopenRequest(StrictRequest):
    """Require concrete QA feedback before reopening an approved artifact."""

    comment: str = Field(min_length=10, max_length=4000)


class ChangeRequestCreate(RevisionSelection):
    """Submit feedback against the saved revision the stakeholder reviewed."""

    id: UUID
    comment: str = Field(min_length=1, max_length=4000)
    start_revision: bool = False


class ChangeRequestResponse(StrictResponse):
    """Return saved feedback and the associated draft run when available."""

    id: UUID
    comment: str
    created_at: datetime
    revision_scope: dict | None = None
    draft_run_id: UUID | None = None
    draft_run_status: str | None = None
    conversation_id: UUID | None = None
    message_id: UUID | None = None


class RequirementsArtifactResponse(StrictResponse):
    """Return requirements artifact data through the API."""

    message: MessageResponse
    artifact_id: UUID
    approval_ids: list[UUID]


class RequirementTitlesResponse(StrictResponse):
    """Report title edits saved against the current baseline without a review run."""

    artifact_id: UUID
    renamed: list[str]


class RequirementsDecisionRequest(RevisionSelection):
    """Validate the API input for requirements decision."""

    artifact_id: UUID
    decision: ContextDecision
    revise_after_request: bool = False
    comment: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )

    @model_validator(mode="after")
    def require_change_comment(self) -> RequirementsDecisionRequest:
        """Validate require change comment before accepting the model."""
        if self.decision is ContextDecision.REQUEST_CHANGES and not self.comment:
            raise ValueError("Requesting changes requires a comment.")
        if (
            self.revise_after_request
            and self.decision is not ContextDecision.REQUEST_CHANGES
        ):
            raise ValueError("Only a request for changes can start a revision.")
        return self


class RequirementsDecisionResponse(StrictResponse):
    """Return requirements decision data through the API."""

    approval_id: UUID
    status: ApprovalStatus
    remaining_roles: list[RoleKey]
    current_stage: LifecycleStage
    conversation_status: ConversationStatus
    data_design_source_ids: list[UUID] | None = None


class StartRequirementsAction(StrictRequest):
    """Select the start requirements workflow action."""

    action: Literal["start_requirements"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class SubmitWorkingDraft(StrictRequest):
    """Bind an explicit submission to the changes shown to the user."""

    change_ids: list[UUID]


class StartTestCasesAction(StrictRequest):
    """Generate test cases after the current architecture is approved."""

    action: Literal["start_test_cases"]
    conversation_id: UUID | None = None
    view_key: str | None = None


class DecideRequirementsAction(RequirementsDecisionRequest):
    """Select the decide requirements workflow action."""

    action: Literal["decide_requirements"]
    conversation_id: UUID


class DecideTestCasesAction(RequirementsDecisionRequest):
    """Select the decide test cases workflow action."""

    action: Literal["decide_test_cases"]
    conversation_id: UUID


class ReviseRequirementsAction(StrictRequest):
    """Select the revise requirements workflow action."""

    action: Literal["revise_requirements"]
    conversation_id: UUID


class ReviseTestCasesAction(StrictRequest):
    """Select the revise test cases workflow action."""

    action: Literal["revise_test_cases"]
    conversation_id: UUID
