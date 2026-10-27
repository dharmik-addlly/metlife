"""Strict contracts for the first governed local code-change slice."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CodeRunCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    system_version_id: UUID
    context_package_id: UUID
    repository: str = Field(min_length=1, max_length=300)
    intent: str = Field(min_length=10, max_length=8000)
    allowed_paths: list[str] = Field(min_length=1, max_length=30)
    check_commands: list[list[str]] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def unique_paths(self) -> CodeRunCreate:
        if len(self.allowed_paths) != len(set(self.allowed_paths)):
            raise ValueError("Allowed paths must be unique.")
        permitted = {
            ("git", "diff", "--check"),
            ("python", "-m", "compileall", "-q", "."),
            ("uv", "run", "python", "-m", "unittest", "discover", "-s", "tests"),
            ("npm", "run", "build", "--offline"),
        }
        if any(tuple(command) not in permitted for command in self.check_commands):
            raise ValueError("Check commands must match an approved local profile.")
        return self


class CodePlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=10, max_length=4000)
    steps: list[str] = Field(min_length=1, max_length=12)
    files: list[str] = Field(min_length=1, max_length=30)
    checks: list[str] = Field(default_factory=list, max_length=12)
    risks: list[str] = Field(default_factory=list, max_length=12)


class CodeEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str
    expected_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    old_text: str = Field(min_length=1)
    new_text: str


class CodeEditProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rationale: str = Field(min_length=1, max_length=4000)
    edits: list[CodeEdit] = Field(min_length=1, max_length=12)


class CodeBuildAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    likely_cause: str | None = Field(default=None, max_length=2000)
    suggested_next_step: str | None = Field(default=None, max_length=2000)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class CodeReviewFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    severity: Literal["high", "medium", "low"]
    path: str
    evidence: str = Field(min_length=1, max_length=1200)
    recommendation: str = Field(min_length=1, max_length=1200)


class CodeReviewAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    verdict: Literal["ready", "needs_attention"]
    findings: list[CodeReviewFinding] = Field(default_factory=list, max_length=12)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class CodeReviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "request_changes", "reject"]
    diff_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    comment: str | None = Field(default=None, max_length=2000)


class CodeDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "request_changes", "reject"]
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    comment: str | None = Field(default=None, max_length=2000)


class CodeRunResponse(BaseModel):
    id: UUID
    system_id: UUID
    system_version_id: UUID
    context_package_id: UUID
    state: str
    base_sha: str
    plan: CodePlan
    plan_hash: str
    allowed_paths: list[str]
    check_commands: list[list[str]]
    created_at: datetime
    updated_at: datetime


class CodeEventResponse(BaseModel):
    sequence: int
    event_type: str
    payload: dict
    actor_id: UUID | None
    correlation_id: UUID
    created_at: datetime


class CodeReviewResponse(BaseModel):
    run_id: UUID
    state: str
    base_sha: str
    changed_paths: list[str]
    diff: str
    checks: list[dict]
    build_assessment: CodeBuildAssessment | None = None
    review_assessment: CodeReviewAssessment | None = None
    diff_sha256: str | None = None
    review_decision: str | None = None
    limits: list[str]
