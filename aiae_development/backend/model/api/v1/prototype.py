"""Commands for versioned HTML prototypes and their exact-version review.

These transport models follow the existing agent command contract and keep prototype
generation, revision and approval on the same durable workflow boundary.
"""

from typing import Literal
from uuid import UUID

from pydantic import Field

from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.constant import MAX_CONVERSATION_VIEW_KEY_LENGTH


class StartPrototypeAction(StrictRequest):
    """Generate a prototype for the current approved design baseline."""

    action: Literal["start_prototype"]
    conversation_id: UUID | None = None
    view_key: str | None = Field(
        default="prototype", min_length=1, max_length=MAX_CONVERSATION_VIEW_KEY_LENGTH
    )


class DecidePrototypeAction(RequirementsDecisionRequest):
    """Approve or request changes to the exact pending prototype artifact."""

    action: Literal["decide_prototype"]
    conversation_id: UUID


class RevisePrototypeAction(StrictRequest):
    """Regenerate a prototype using its previous version and review feedback."""

    action: Literal["revise_prototype"]
    conversation_id: UUID
