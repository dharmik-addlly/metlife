"""Pydantic contracts for governed Context-stage generation and decisions.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import Field, model_validator

from model.api.v1.build import (
    DecideBuildAction,
    ReviseBuildAction,
    StartBuildAction,
)
from model.api.v1.build_code import (
    BuildCodeAction,
    CodeRunControlAction,
    DecideCodePlanAction,
    DecideCodeReviewAction,
    StartCodeAction,
)
from model.api.v1.context_source import (
    ClarificationGenerateRequest as ClarificationGenerateRequest,
)
from model.api.v1.context_source import (
    ClarificationQuestionResponse as ClarificationQuestionResponse,
)
from model.api.v1.context_source import (
    ContextResponseGenerateRequest as ContextResponseGenerateRequest,
)
from model.api.v1.context_source import (
    SourceSelectionRequest,
    SourceUseResponse,
)
from model.api.v1.conversation import MessageResponse, StrictRequest, StrictResponse
from model.api.v1.data_design import (
    DecideDataDesignAction,
    ReviseDataDesignAction,
    StartDataDesignAction,
)
from model.api.v1.delivery_stage import (
    DecideArchitectureAction,
    DecideFinalTestsAction,
    DecideSyntheticDataAction,
    ReviseArchitectureAction,
    ReviseSyntheticDataAction,
    StartArchitectureAction,
    StartFinalTestsAction,
    StartSyntheticDataAction,
)
from model.api.v1.planning import (
    DecidePlanningAction,
    RevisePlanningAction,
    StartPlanningAction,
)
from model.api.v1.prototype import (
    DecidePrototypeAction,
    RevisePrototypeAction,
    StartPrototypeAction,
)
from model.api.v1.requirements import (
    DecideRequirementsAction,
    DecideTestCasesAction,
    ReviseRequirementsAction,
    ReviseTestCasesAction,
    StartRequirementsAction,
    StartTestCasesAction,
)
from model.api.v1.revision_scope import RevisionSelection
from utils.v1.constant import (
    MAX_CONVERSATION_SECTION_KIND_LENGTH,
    MAX_CONVERSATION_VIEW_KEY_LENGTH,
    MAX_MESSAGE_BODY_LENGTH,
    MAX_QUESTION_SUGGESTED_ANSWERS,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
)


class ClarificationBatchResponse(StrictResponse):
    """Return clarification batch data through the API."""

    question_batch_id: UUID
    questions: list[ClarificationQuestionResponse]
    sources_used: list[SourceUseResponse] = Field(default_factory=list)
    sources_skipped: list[SourceUseResponse] = Field(default_factory=list)


class ClarificationAnswerItem(StrictRequest):
    """Define the data and behavior for clarification answer item."""

    question_id: UUID
    selected_answers: list[str] = Field(
        default_factory=list,
        max_length=MAX_QUESTION_SUGGESTED_ANSWERS,
    )
    selection_condition: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
        exclude_if=lambda value: value is None,
    )
    custom_answer: str | None = Field(
        default=None,
        min_length=1,
        max_length=2000,
    )
    not_sure: bool = False
    artifact_ids: list[UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_one_answer_mechanism(self) -> ClarificationAnswerItem:
        """Validate require one answer mechanism before accepting the model."""
        mechanism_count = sum(
            (
                bool(self.selected_answers),
                self.custom_answer is not None,
                self.not_sure,
                bool(self.artifact_ids),
            )
        )
        if mechanism_count != 1:
            raise ValueError("Exactly one answer mechanism must be supplied.")
        if self.selection_condition and not self.selected_answers:
            raise ValueError("A selection condition requires a listed answer.")
        return self

    @property
    def exact_selection(self) -> bool:
        """An unqualified set of listed choices can be validated locally."""
        return bool(self.selected_answers) and self.selection_condition is None


class ClarificationAnswersRequest(StrictRequest):
    """Validate the API input for clarification answers."""

    question_batch_id: UUID
    answers: list[ClarificationAnswerItem]
    replaces_package_id: UUID | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


class ClarificationAnswerBatchResponse(StrictResponse):
    """Return clarification answer batch data through the API."""

    question_batch_id: UUID
    answers: list[MessageResponse]


class GeneratedDocumentResponse(StrictResponse):
    """Return generated document data through the API."""

    message: MessageResponse
    artifact_id: UUID
    sources_used: list[SourceUseResponse] = Field(default_factory=list)
    sources_skipped: list[SourceUseResponse] = Field(default_factory=list)


class ContextPackageGenerateRequest(SourceSelectionRequest):
    """Validate the API input for context package generate."""


class ContextPackageResponse(GeneratedDocumentResponse):
    """Return context package data through the API."""

    approval_id: UUID
    changed: bool = True


class ContextPackageDecisionRequest(StrictRequest):
    """Validate the API input for context package decision."""

    package_artifact_id: UUID
    decision: ContextDecision
    revise_after_request: bool = False
    comment: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )

    @model_validator(mode="after")
    def require_change_comment(self) -> ContextPackageDecisionRequest:
        """Validate require change comment before accepting the model."""
        if self.decision == ContextDecision.REQUEST_CHANGES and not self.comment:
            raise ValueError("Requesting changes requires a comment.")
        if (
            self.revise_after_request
            and self.decision != ContextDecision.REQUEST_CHANGES
        ):
            raise ValueError("Only a request for changes can start a revision.")
        return self


class ContextDecisionResponse(StrictResponse):
    """Return context decision data through the API."""

    approval_id: UUID
    status: ApprovalStatus
    current_stage: LifecycleStage
    conversation_status: ConversationStatus


class StartContextAction(SourceSelectionRequest):
    """Select the start context workflow action."""

    action: Literal["start_context"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class RefreshContextAction(StrictRequest):
    """Reassess the current Context with a saved change or a new upload."""

    action: Literal["refresh_context"]
    conversation_id: UUID | None = None
    base_artifact_id: UUID | None = None
    feedback_id: UUID | None = None
    source_artifact_id: UUID | None = None
    replaces_artifact_id: UUID | None = None
    removes_artifact_id: UUID | None = None

    @model_validator(mode="after")
    def require_one_change(self) -> RefreshContextAction:
        """Reject ambiguous requests that combine an upload with reviewer feedback."""
        if self.replaces_artifact_id is not None and self.source_artifact_id in (
            None,
            self.replaces_artifact_id,
        ):
            raise ValueError("Select a different uploaded source as the replacement.")
        if self.removes_artifact_id is not None:
            if not any(
                (self.source_artifact_id, self.base_artifact_id, self.feedback_id)
            ):
                return self
        elif self.source_artifact_id is not None:
            if self.base_artifact_id is None and self.feedback_id is None:
                return self
        elif self.base_artifact_id is not None and self.feedback_id is not None:
            return self
        raise ValueError(
            "Choose one uploaded document or one change to an exact Context version."
        )


class SubmitAnswersAction(ClarificationAnswersRequest):
    """Select the submit answers workflow action."""

    action: Literal["submit_answers"]
    conversation_id: UUID


class DecideContextPackageAction(ContextPackageDecisionRequest):
    """Select the decide context package workflow action."""

    action: Literal["decide_context_package"]
    conversation_id: UUID


class ReviseContextPackageAction(SourceSelectionRequest):
    """Select the revise context package workflow action."""

    action: Literal["revise_context_package"]
    conversation_id: UUID


class RetryCurrentStepAction(StrictRequest):
    """Select the retry current step workflow action."""

    action: Literal["retry_current_step"]
    conversation_id: UUID


class ChatAction(SourceSelectionRequest, RevisionSelection):
    """Select the chat workflow action."""

    action: Literal["chat"]
    conversation_id: UUID | None = None
    section_kind: str | None = Field(
        default=None, max_length=MAX_CONVERSATION_SECTION_KIND_LENGTH
    )
    stage_key: LifecycleStage | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )
    message: str = Field(min_length=1)
    review_intent: Literal["answer", "suggest"] | None = None
    review_artifact_id: UUID | None = None
    change_artifact_id: UUID | None = Field(
        default=None, exclude_if=lambda v: v is None
    )

    @model_validator(mode="after")
    def bind_change_selection(self) -> Self:
        """Bind a selected change to the exact saved artifact and section."""
        if bool(self.target_id) != bool(self.change_artifact_id):
            raise ValueError("A selected change requires its saved artifact and item.")
        if self.target_id and (
            not self.section_kind
            or self.review_intent
            or self.review_artifact_id
            or self.artifact_ids
        ):
            raise ValueError("Select one item on a saved deliverable for this change.")
        return self


AgentStreamRequest = Annotated[
    StartArchitectureAction
    | ReviseArchitectureAction
    | DecideArchitectureAction
    | StartSyntheticDataAction
    | ReviseSyntheticDataAction
    | DecideSyntheticDataAction
    | StartFinalTestsAction
    | DecideFinalTestsAction
    | StartContextAction
    | RefreshContextAction
    | SubmitAnswersAction
    | DecideContextPackageAction
    | ReviseContextPackageAction
    | RetryCurrentStepAction
    | ChatAction
    | StartTestCasesAction
    | StartRequirementsAction
    | DecideRequirementsAction
    | DecideTestCasesAction
    | ReviseRequirementsAction
    | ReviseTestCasesAction
    | StartDataDesignAction
    | DecideDataDesignAction
    | ReviseDataDesignAction
    | StartBuildAction
    | DecideBuildAction
    | ReviseBuildAction
    | StartPlanningAction
    | DecidePlanningAction
    | RevisePlanningAction
    | StartPrototypeAction
    | DecidePrototypeAction
    | RevisePrototypeAction
    | StartCodeAction
    | BuildCodeAction
    | DecideCodePlanAction
    | DecideCodeReviewAction
    | CodeRunControlAction,
    Field(discriminator="action"),
]
