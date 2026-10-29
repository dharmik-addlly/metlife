"""Agent-stream commands for governed code-run transitions."""

from typing import Literal
from uuid import UUID

from model.api.v1.code_change import CodeDecision, CodeReviewDecision, CodeRunCreate
from model.api.v1.conversation import StrictRequest


class StartCodeAction(CodeRunCreate):
    action: Literal["start_code"]


class BuildCodeAction(StrictRequest):
    action: Literal["build_code"]
    run_id: UUID


class DecideCodePlanAction(CodeDecision):
    action: Literal["decide_code_plan"]
    run_id: UUID


class DecideCodeReviewAction(CodeReviewDecision):
    action: Literal["decide_code_review"]
    run_id: UUID


class CodeRunControlAction(StrictRequest):
    action: Literal["pause_code", "resume_code", "cancel_code"]
    run_id: UUID
