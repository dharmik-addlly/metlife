"""Contracts for durable asynchronous Context and Requirements agent commands.

The submission union deliberately excludes the separate code-change pilot while run
and event responses expose enough state for polling, SSE replay, and recovery screens.
"""

from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, ValidationInfo, field_validator, model_validator

from model.api.v1.build import (
    DecideBuildAction,
    ReviseBuildAction,
    StartBuildAction,
)
from model.api.v1.context import (
    ChatAction,
    DecideContextPackageAction,
    RefreshContextAction,
    RetryCurrentStepAction,
    ReviseContextPackageAction,
    StartContextAction,
    SubmitAnswersAction,
)
from model.api.v1.conversation import StrictResponse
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
from utils.v1.errors import public_build_pause, public_review_message

DurableAgentRequest = Annotated[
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
    | RevisePrototypeAction,
    Field(discriminator="action"),
]


class AgentRunResponse(StrictResponse):
    """Return the durable state of one asynchronous agent command."""

    id: UUID
    system_id: UUID
    system_version_id: UUID
    conversation_id: UUID | None
    action: str
    status: str
    data_design_step: str | None = None
    current_stage: str | None
    current_step: str | None
    current_message: str | None
    event_sequence: int
    attempt_count: int
    error_code: str | None
    cancel_requested_at: datetime | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None

    @field_validator("current_message")
    @classmethod
    def public_message(cls, value: str | None) -> str | None:
        """Keep historical reviewer reports out of polling and run summaries."""
        return public_review_message(value) if value else value

    @model_validator(mode="after")
    def describe_build_stop(self) -> Self:
        """Expose a technical pause only for an actually failed Build."""
        if self.status == "failed" and (
            self.current_stage == "build"
            or self.action in {"start_build", "revise_build"}
            or self.error_code == "build_checks_failed"
        ):
            self.current_message = (
                public_build_pause(self.error_code) or self.current_message
            )
        return self


class AgentRunSubmissionResponse(AgentRunResponse):
    """Return a submitted run and whether an idempotency key reused it."""

    reused: bool


class AgentRunEventResponse(StrictResponse):
    """Return one ordered and replayable asynchronous workflow event."""

    sequence: int
    event_type: str
    payload: dict[str, object]
    correlation_id: UUID
    created_at: datetime

    @field_validator("payload")
    @classmethod
    def public_event(
        cls, value: dict[str, object], info: ValidationInfo
    ) -> dict[str, object]:
        """Apply the same public message during durable event replay."""
        if "draft_checkpoint" in value:
            value = {k: v for k, v in value.items() if k != "draft_checkpoint"}
        code = value.get("error_code")
        if (
            info.data.get("event_type") == "workflow_failed"
            and (
                code == "build_checks_failed"
                or value.get("stage") == "build"
                or (info.context or {}).get("build")
            )
            and isinstance(code, str)
        ) and (safe := public_build_pause(code, earlier=True)):
            return {**value, "message": safe}
        if value.get("error_code") == "provider_invalid_response":
            message = value.get("message")
            if isinstance(message, str):
                return {**value, "message": public_review_message(message)}
        return value
