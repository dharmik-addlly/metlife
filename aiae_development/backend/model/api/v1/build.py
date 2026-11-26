"""Commands for the approved-plan application Build stage without Git."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsDecisionRequest
from utils.v1.constant import MAX_MESSAGE_BODY_LENGTH


class StartBuildAction(StrictRequest):
    """Build a current approved plan and prototype in a fresh project folder."""

    action: Literal["start_build"]
    conversation_id: UUID | None = None
    view_key: str = Field(default="build", min_length=1, max_length=80)
    comment: str | None = Field(
        default=None, min_length=1, max_length=MAX_MESSAGE_BODY_LENGTH
    )


class DecideBuildAction(RequirementsDecisionRequest):
    """Review an exact candidate and its actual execution evidence."""

    action: Literal["decide_build"]
    conversation_id: UUID


class ReviseBuildAction(StrictRequest):
    """Regenerate after reviewer feedback, preserving previous evidence."""

    action: Literal["revise_build"]
    conversation_id: UUID
    comment: str | None = Field(
        default=None, min_length=1, max_length=MAX_MESSAGE_BODY_LENGTH
    )
