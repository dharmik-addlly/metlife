"""Contracts for Data Design generation and its review gates.

The source inventory advances automatically. Decisions govern the exact Mapping,
Flow, and ER artifact revisions.
"""

from enum import StrEnum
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


class DataDesignStep(StrEnum):
    """Identify the four ordered Data Design deliverables."""

    SOURCES = "sources"
    MAPPING = "mapping"
    FLOW = "flow"
    MODEL = "model"


class DataDesignArtifactResponse(StrictResponse):
    """Return one generated Data Design artifact and its review requests."""

    message: MessageResponse
    artifact_id: UUID
    approval_ids: list[UUID]
    step: DataDesignStep


class DataDesignDecisionRequest(RevisionSelection):
    """Validate a decision for one exact Data Design stage artifact."""

    artifact_id: UUID
    step: DataDesignStep
    decision: ContextDecision
    revise_after_request: bool = False
    comment: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def require_change_comment(self) -> DataDesignDecisionRequest:
        """Require actionable feedback whenever a reviewer requests changes."""
        if self.decision is ContextDecision.REQUEST_CHANGES and not self.comment:
            raise ValueError("Requesting changes requires a comment.")
        if len(self.comment or "") > MAX_MESSAGE_BODY_LENGTH and not (
            self.step is DataDesignStep.FLOW and self.revise_after_request
        ):
            raise ValueError(
                f"Comment cannot exceed {MAX_MESSAGE_BODY_LENGTH} characters."
            )
        if (
            self.revise_after_request
            and self.decision is not ContextDecision.REQUEST_CHANGES
        ):
            raise ValueError("Only a change request may start a revision.")
        return self


class DataDesignDecisionResponse(StrictResponse):
    """Return the recorded decision and remaining lifecycle state."""

    approval_id: UUID
    status: ApprovalStatus
    remaining_roles: list[RoleKey]
    current_stage: LifecycleStage
    conversation_status: ConversationStatus
    step: DataDesignStep


class StartDataDesignAction(StrictRequest):
    """Start the ordered Data Design workflow for the current version."""

    action: Literal["start_data_design"]
    conversation_id: UUID | None = None
    source_artifact_ids: list[UUID] | None = Field(default=None, min_length=1)
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class DecideDataDesignAction(DataDesignDecisionRequest):
    """Resume the current Data Design approval gate with one decision."""

    action: Literal["decide_data_design"]
    conversation_id: UUID


class ReviseDataDesignAction(StrictRequest):
    """Regenerate the stage whose reviewers requested changes."""

    action: Literal["revise_data_design"]
    conversation_id: UUID
    step: DataDesignStep


__all__ = [
    "DataDesignArtifactResponse",
    "DataDesignDecisionRequest",
    "DataDesignDecisionResponse",
    "DataDesignStep",
    "DecideDataDesignAction",
    "ReviseDataDesignAction",
    "StartDataDesignAction",
]
