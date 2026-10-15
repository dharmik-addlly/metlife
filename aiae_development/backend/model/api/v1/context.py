"""Pydantic contracts for governed Context-stage generation and decisions."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, model_validator

from model.api.v1.conversation import MessageResponse, StrictRequest, StrictResponse
from utils.v1.constant import (
    MAX_MESSAGE_BODY_LENGTH,
    MAX_QUESTION_SUGGESTED_ANSWERS,
)
from utils.v1.enum import (
    ApprovalStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    QuestionAnswerMode,
)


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


class ContextLifecycleStreamRequest(SourceSelectionRequest):
    operation: Literal["lifecycle"]


class ContextAnswersStreamRequest(ClarificationAnswersRequest):
    operation: Literal["answers"]


class ContextDecisionStreamRequest(ContextPackageDecisionRequest):
    operation: Literal["decision"]


class ContextRevisionStreamRequest(SourceSelectionRequest):
    operation: Literal["revision"]


ContextAgentStreamRequest = Annotated[
    ContextLifecycleStreamRequest
    | ContextAnswersStreamRequest
    | ContextDecisionStreamRequest
    | ContextRevisionStreamRequest,
    Field(discriminator="operation"),
]


class StartContextAction(SourceSelectionRequest):
    action: Literal["start_context"]


class SubmitAnswersAction(ClarificationAnswersRequest):
    action: Literal["submit_answers"]


class DecideContextPackageAction(ContextPackageDecisionRequest):
    action: Literal["decide_context_package"]


class ReviseContextPackageAction(SourceSelectionRequest):
    action: Literal["revise_context_package"]


class RetryCurrentStepAction(StrictRequest):
    action: Literal["retry_current_step"]


AgentStreamRequest = Annotated[
    StartContextAction
    | SubmitAnswersAction
    | DecideContextPackageAction
    | ReviseContextPackageAction
    | RetryCurrentStepAction,
    Field(discriminator="action"),
]
