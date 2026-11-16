"""Commands for versioned HTML plannings and their exact-version review.

These transport models follow the existing agent command contract and keep planning
generation, revision and approval on the same durable workflow boundary.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field

from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.constant import MAX_CONVERSATION_VIEW_KEY_LENGTH


class StartPlanningAction(StrictRequest):
    """Generate a planning for the current approved design baseline."""

    action: Literal["start_planning"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default="planning", min_length=1, max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH
    )


class DecidePlanningAction(RequirementsDecisionRequest):
    """Approve or request changes to the exact pending planning artifact."""

    action: Literal["decide_planning"]
    conversation_id: UUID


class RevisePlanningAction(StrictRequest):
    """Regenerate a planning using its previous version and review feedback."""

    action: Literal["revise_planning"]
    conversation_id: UUID
