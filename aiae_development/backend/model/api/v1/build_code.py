"""Agent-stream commands for governed code-run transitions.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from typing import Literal
from uuid import UUID

from model.api.v1.code_change import CodeDecision, CodeReviewDecision, CodeRunCreate
from model.api.v1.conversation import StrictRequest


class StartCodeAction(CodeRunCreate):
    """Select the start code workflow action."""

    action: Literal["start_code"]


class BuildCodeAction(StrictRequest):
    """Select the build code workflow action."""

    action: Literal["build_code"]
    run_id: UUID


class DecideCodePlanAction(CodeDecision):
    """Select the decide code plan workflow action."""

    action: Literal["decide_code_plan"]
    run_id: UUID


class DecideCodeReviewAction(CodeReviewDecision):
    """Select the decide code review workflow action."""

    action: Literal["decide_code_review"]
    run_id: UUID


class CodeRunControlAction(StrictRequest):
    """Select the code run control workflow action."""

    action: Literal["pause_code", "resume_code", "cancel_code"]
    run_id: UUID
