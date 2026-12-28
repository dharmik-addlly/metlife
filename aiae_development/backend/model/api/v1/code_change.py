"""Strict contracts for the first governed local code-change slice.

This module validates HTTP inputs, delegates work to services and converts service
results into versioned API responses.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from config.v1.code_change_config import CodeChangeConfig
from model.api.v1.code_edit import CodeEdit as CodeEdit
from model.api.v1.code_edit import CodeEditProposal as CodeEditProposal


class FileOperation(BaseModel):
    """Reserve a specific structural change for explicit plan approval."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["create", "delete", "rename"]
    path: str = Field(min_length=1, max_length=500)
    destination: str | None = Field(default=None, min_length=1, max_length=500)

    @model_validator(mode="after")
    def rename_target(self) -> FileOperation:
        """Keep rename targets distinct from creates and removals."""
        if (self.kind == "rename") != bool(self.destination):
            raise ValueError("Only a rename requires a destination.")
        return self


class CodeRunCreate(BaseModel):
    """Define the data and behavior for code run create."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    system_version_id: UUID
    context_package_id: UUID
    repository: str = Field(min_length=1, max_length=300)
    intent: str = Field(min_length=10, max_length=8000)
    allowed_paths: list[str] = Field(default_factory=list, max_length=30)
    operations: list[FileOperation] = Field(default_factory=list, max_length=12)
    diagnostics: list[str] = Field(default_factory=list, max_length=8)
    discover_paths: bool = Field(default=False, strict=True)
    check_commands: list[list[str]] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def unique_paths(self) -> CodeRunCreate:
        """Validate unique paths before accepting the model."""
        if (self.discover_paths and self.allowed_paths) or not (
            self.discover_paths or self.allowed_paths or self.operations
        ):
            raise ValueError(
                "Specify exact allowed paths or explicitly request path discovery."
            )
        if len(self.allowed_paths) != len(set(self.allowed_paths)):
            raise ValueError("Allowed paths must be unique.")
        permitted = {
            tuple(profile.argv)
            for profile in CodeChangeConfig().AIAE_CODE_CHECK_PROFILES.values()
        }
        if any(tuple(command) not in permitted for command in self.check_commands):
            raise ValueError(
                "Check commands must match an operator-provisioned profile."
            )
        return self


class CodePlan(BaseModel):
    """Define the data and behavior for code plan."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=10, max_length=4000)
    steps: list[str] = Field(min_length=1, max_length=12)
    files: list[str] = Field(min_length=1, max_length=30)
    operations: list[FileOperation] = Field(default_factory=list, max_length=12)
    mcp_tools: dict[str, str] = Field(default_factory=dict)
    docker_contexts: list[str] = Field(default_factory=list, max_length=16)
    check_image: str = Field(default="", max_length=300)
    checks: list[str] = Field(default_factory=list, max_length=12)
    risks: list[str] = Field(default_factory=list, max_length=12)
    verification_profile_ids: list[str] = Field(default_factory=list, max_length=8)


class CodeBuildAssessment(BaseModel):
    """Define the data and behavior for code build assessment."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    likely_cause: str | None = Field(default=None, max_length=2000)
    suggested_next_step: str | None = Field(default=None, max_length=2000)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class CodeReviewFinding(BaseModel):
    """Define the data and behavior for code review finding."""

    model_config = ConfigDict(extra="forbid")

    severity: Literal["high", "medium", "low"]
    path: str
    evidence: str = Field(min_length=1, max_length=1200)
    recommendation: str = Field(min_length=1, max_length=1200)


class BuildOutcomeCheck(BaseModel):
    """Bind one implementation outcome to the exact candidate source under review."""

    model_config = ConfigDict(extra="forbid")

    outcome_id: str
    status: Literal["supported", "missing", "unsupported"]
    path: str | None = None
    quote: str | None = Field(default=None, max_length=1200)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    rationale: str = Field(min_length=1, max_length=1200)


class CodeReviewAssessment(BaseModel):
    """Define the data and behavior for code review assessment."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=2000)
    verdict: Literal["ready", "needs_attention"]
    findings: list[CodeReviewFinding] = Field(default_factory=list, max_length=12)
    limitations: list[str] = Field(default_factory=list, max_length=10)
    outcome_checks: list[BuildOutcomeCheck] = Field(default_factory=list)

    @model_validator(mode="after")
    def reconcile_verdict(self) -> CodeReviewAssessment:
        """Prevent a ready verdict from contradicting a material review finding."""
        if any(
            finding.severity in {"high", "medium"} for finding in self.findings
        ) or any(check.status != "supported" for check in self.outcome_checks):
            self.verdict = "needs_attention"
        return self


class CodeReviewDecision(BaseModel):
    """Define the data and behavior for code review decision."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "request_changes", "reject"]
    diff_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    comment: str | None = Field(default=None, max_length=2000)


class CodeDecision(BaseModel):
    """Define the data and behavior for code decision."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    decision: Literal["approve", "request_changes", "reject"]
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    comment: str | None = Field(default=None, max_length=2000)


class CodeRunResponse(BaseModel):
    """Describe the API response returned for code run response."""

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
    """Describe the API response returned for code event response."""

    sequence: int
    event_type: str
    payload: dict
    actor_id: UUID | None
    correlation_id: UUID
    created_at: datetime


class CodeReviewResponse(BaseModel):
    """Describe the API response returned for code review response."""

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
