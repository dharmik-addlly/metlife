"""Durable architecture and synthetic-data commands use exact-version decisions."""

from typing import Literal
from uuid import UUID

from model.api.v1.conversation import StrictRequest
from model.api.v1.requirements import RequirementsDecisionRequest


class StartArchitectureAction(StrictRequest):
    """Generate architecture from the current approved requirements and ER model."""

    action: Literal["start_architecture"]
    conversation_id: UUID | None = None
    view_key: str | None = None


class ReviseArchitectureAction(StrictRequest):
    """Revise architecture using recorded human feedback."""

    action: Literal["revise_architecture"]
    conversation_id: UUID


class DecideArchitectureAction(RequirementsDecisionRequest):
    """Review the exact current architecture and input fingerprint."""

    action: Literal["decide_architecture"]
    conversation_id: UUID


class StartSyntheticDataAction(StrictRequest):
    """Generate a dataset from approved ER, cases and interactive prototype."""

    action: Literal["start_synthetic_data"]
    conversation_id: UUID | None = None
    view_key: str | None = None


class ReviseSyntheticDataAction(StrictRequest):
    """Revise an unapproved dataset using recorded review feedback."""

    action: Literal["revise_synthetic_data"]
    conversation_id: UUID


class DecideSyntheticDataAction(RequirementsDecisionRequest):
    """Accept or request changes to the exact validated dataset."""

    action: Literal["decide_synthetic_data"]
    conversation_id: UUID


class StartFinalTestsAction(StrictRequest):
    """Execute the complete frozen test baseline on the current merged candidate."""

    action: Literal["start_final_tests"]
    conversation_id: UUID | None = None
    view_key: str | None = None


class DecideFinalTestsAction(RequirementsDecisionRequest):
    """Approve exact passing final evidence or request a new regression."""

    action: Literal["decide_final_tests"]
    conversation_id: UUID


class DecideUnderstandingAction(RequirementsDecisionRequest):
    """Approve or request changes to source-bound Understanding."""

    action: Literal["decide_understanding"]
    conversation_id: UUID


class ReviseUnderstandingAction(StrictRequest):
    """Regenerate Understanding using recorded feedback and current answers."""

    action: Literal["revise_understanding"]
    conversation_id: UUID
