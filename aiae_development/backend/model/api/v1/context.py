"""Pydantic contracts for governed Context-stage generation and decisions."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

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
from model.api.v1.requirements import (
    DecideRequirementsAction,
    DecideTestCasesAction,
    ReviseRequirementsAction,
    ReviseTestCasesAction,
    StartRequirementsAction,
)
from utils.v1.constant import (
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
    question_batch_id: UUID
    questions: list[ClarificationQuestionResponse]
    sources_used: list[SourceUseResponse] = Field(default_factory=list)
    sources_skipped: list[SourceUseResponse] = Field(default_factory=list)


class ClarificationAnswerItem(StrictRequest):
    question_id: UUID
    selected_answers: list[str] = Field(
        default_factory=list,
        max_length=MAX_QUESTION_SUGGESTED_ANSWERS,
    )
    custom_answer: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )
    not_sure: bool = False
    artifact_ids: list[UUID] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_one_answer_mechanism(self) -> ClarificationAnswerItem:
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
        return self


class ClarificationAnswersRequest(StrictRequest):
    question_batch_id: UUID
    answers: list[ClarificationAnswerItem]


class ClarificationAnswerBatchResponse(StrictResponse):
    question_batch_id: UUID
    answers: list[MessageResponse]


class UnderstandingGenerateRequest(SourceSelectionRequest):
    pass


class GeneratedDocumentResponse(StrictResponse):
    message: MessageResponse
    artifact_id: UUID
    sources_used: list[SourceUseResponse] = Field(default_factory=list)
    sources_skipped: list[SourceUseResponse] = Field(default_factory=list)


class ContextPackageGenerateRequest(SourceSelectionRequest):
    pass


class ContextRevisionRequest(SourceSelectionRequest):
    pass


class ContextPackageResponse(GeneratedDocumentResponse):
    approval_id: UUID


class ContextPackageDecisionRequest(StrictRequest):
    package_artifact_id: UUID
    decision: ContextDecision
    comment: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_MESSAGE_BODY_LENGTH,
    )

    @model_validator(mode="after")
    def require_change_comment(self) -> ContextPackageDecisionRequest:
        if self.decision == ContextDecision.REQUEST_CHANGES and not self.comment:
            raise ValueError("Requesting changes requires a comment.")
        return self


class ContextDecisionResponse(StrictResponse):
    approval_id: UUID
    status: ApprovalStatus
    current_stage: LifecycleStage
    conversation_status: ConversationStatus


class StartContextAction(SourceSelectionRequest):
    action: Literal["start_context"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )


class SubmitAnswersAction(ClarificationAnswersRequest):
    action: Literal["submit_answers"]
    conversation_id: UUID


class DecideContextPackageAction(ContextPackageDecisionRequest):
    action: Literal["decide_context_package"]
    conversation_id: UUID


class ReviseContextPackageAction(SourceSelectionRequest):
    action: Literal["revise_context_package"]
    conversation_id: UUID


class RetryCurrentStepAction(StrictRequest):
    action: Literal["retry_current_step"]
    conversation_id: UUID


class ChatAction(SourceSelectionRequest):
    action: Literal["chat"]
    conversation_id: UUID | None = None
    stage_key: LifecycleStage | None = None
    view_key: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH,
    )
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_BODY_LENGTH)


AgentStreamRequest = Annotated[
    StartContextAction
    | SubmitAnswersAction
    | DecideContextPackageAction
    | ReviseContextPackageAction
    | RetryCurrentStepAction
    | ChatAction
    | StartRequirementsAction
    | DecideRequirementsAction
    | DecideTestCasesAction
    | ReviseRequirementsAction
    | ReviseTestCasesAction
    | StartCodeAction
    | BuildCodeAction
    | DecideCodePlanAction
    | DecideCodeReviewAction
    | CodeRunControlAction,
    Field(discriminator="action"),
]
