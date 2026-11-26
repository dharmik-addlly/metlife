"""Contracts for durable asynchronous Context and Requirements agent commands.

The submission union deliberately excludes the separate code-change pilot while run
and event responses expose enough state for polling, SSE replay, and recovery screens.
"""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import Field

from model.api.v1.build import (
    DecideBuildAction,
    ReviseBuildAction,
    StartBuildAction,
)
from model.api.v1.context import (
    ChatAction,
    DecideContextPackageAction,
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
    DecideUnderstandingAction,
    ReviseArchitectureAction,
    ReviseSyntheticDataAction,
    ReviseUnderstandingAction,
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

DurableAgentRequest = Annotated[
    StartArchitectureAction
    | ReviseArchitectureAction
    | DecideArchitectureAction
    | StartSyntheticDataAction
    | ReviseSyntheticDataAction
    | DecideSyntheticDataAction
    | StartFinalTestsAction
    | DecideFinalTestsAction
    | DecideUnderstandingAction
    | ReviseUnderstandingAction
    | StartContextAction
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
