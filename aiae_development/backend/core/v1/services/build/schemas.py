"""Contracts for model-generated projects and independently authored verification.

Models select the business implementation and file structure. These contracts constrain
file access and preserve task, requirement and test identities without using Git.
"""

import re
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.v1.services.prototype.schemas import PrototypeInput
from model.api.v1.build_runtime import BuildRuntimeProfile
from model.api.v1.code_change import CodeReviewAssessment


class BuildModel(BaseModel):
    """Reject unexpected fields at the model boundary."""

    model_config = ConfigDict(extra="forbid")


class ProjectFile(BuildModel):
    """Carry one bounded text file under a generated project root."""

    path: str = Field(min_length=1, max_length=180)
    content: str = Field(max_length=100_000)
    executable: bool = False

    @field_validator("path")
    @classmethod
    def safe_path(cls, value: str) -> str:
        """Allow stack-specific text sources while rejecting secrets and traversal."""
        path = PurePosixPath(value)
        if (
            not re.fullmatch(r"[A-Za-z0-9_@+./-]+", value)
            or path.is_absolute()
            or not path.name
            or str(path) != value
            or "\\" in value
            or any(
                p
                in {
                    ".",
                    "..",
                    "verification",
                    "__pycache__",
                    "node_modules",
                    "venv",
                    ".git",
                    ".hg",
                    ".svn",
                    ".venv",
                    ".ssh",
                    ".aws",
                    ".azure",
                    ".netrc",
                    ".DS_Store",
                }
                for p in path.parts
            )
            or any(
                p.startswith(".env")
                and p not in {".env.example", ".env.sample", ".env.template"}
                for p in path.parts
            )
        ):
            raise ValueError("Generated file path is not permitted.")
        return value


class TaskImplementation(BuildModel):
    """Link actual source files to an approved task and its requirements."""

    task_id: str
    requirement_ids: list[str] = Field(min_length=1)
    paths: list[str] = Field(min_length=1)
    explanation: str = Field(min_length=1)


class BuildProject(BuildModel):
    """Return an application, generated developer tests and setup instructions."""

    title: str = Field(min_length=1)
    runtime_id: str = Field(min_length=1)
    files: list[ProjectFile] = Field(min_length=1, max_length=80)
    tasks: list[TaskImplementation] = Field(min_length=1)
    limitations: list[str]


class VerificationCase(BuildModel):
    """Bind an original baseline test to a discoverable independent assertion."""

    test_id: str
    requirement_ids: list[str] = Field(min_length=1)
    test_name: str = Field(min_length=1, max_length=240)


class VerificationSuite(BuildModel):
    """Freeze independent tests before the coding model sees any failures."""

    contract: str = Field(min_length=1)
    files: list[ProjectFile] = Field(min_length=1, max_length=20)
    cases: list[VerificationCase] = Field(min_length=1)


class BuildCheck(BuildModel):
    """Record actual container execution without model-written pass flags."""

    attempt: int
    project_sha256: str
    verification_sha256: str
    image_id: str
    exit_code: int
    timed_out: bool
    tests_run: int = Field(ge=0)
    failures: int = Field(ge=0)
    errors: int = Field(ge=0)
    skipped: int = Field(ge=0)
    log: str
    latency_ms: int = Field(ge=0)
    runtime_id: str = Field(min_length=1)
    runtime_sha256: str | None = None
    test_reports: dict[str, str] = Field(default_factory=dict)
    failed_test_names: list[str] = Field(default_factory=list)
    executor_sha256: str | None = None
    purpose: Literal["baseline", "negative_control"] = "baseline"

    @property
    def passed(self) -> bool:
        """Zero tests, skipped tests and execution failures cannot pass."""
        return (
            self.purpose == "baseline"
            and self.exit_code == 0
            and not self.timed_out
            and self.tests_run > 0
            and self.failures == self.errors == self.skipped == 0
        )


class BuildReview(BuildModel):
    """Bind independent code review findings to the candidate actually checked."""

    attempt: int
    project_sha256: str
    assessment: CodeReviewAssessment


class VerificationExperiment(BuildModel):
    """Retain an actual negative-control run separately from application checks."""

    title: str
    expected_test_ids: list[str]
    mutant: BuildProject
    check: BuildCheck
    detected: bool
    verification_files: list[str] = Field(default_factory=list)
    trials: list[BuildCheck] = Field(default_factory=list)


class BuildDiagnosis(BuildModel):
    """Keep an evidence-based model diagnosis separate from permission to edit code."""

    category: Literal[
        "application", "verification", "environment", "transient", "unknown"
    ]
    explanation: str = Field(min_length=1, max_length=3000)
    evidence: str = Field(min_length=1, max_length=3000)
    affected_paths: list[str] = Field(default_factory=list, max_length=20)


class ModelCall(BuildModel):
    """Count returned and failed logical requests, excluding hidden SDK retries."""

    schema_name: str
    model: str
    prompt_version: str
    status: Literal["returned", "failed"]
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    error_code: str | None = None


class BuildBundle(BuildModel):
    """Save the source, protected checks and complete repair history together."""

    prompt_version: str
    inputs: list[PrototypeInput]
    status: Literal["checks_passed", "checks_failed"]
    project: BuildProject
    verification: VerificationSuite
    checks: list[BuildCheck] = Field(min_length=1)
    reviews: list[BuildReview] = Field(default_factory=list)
    model_calls: int
    latency_ms: int = Field(ge=0)
    workspace_key: str
    runtime: BuildRuntimeProfile | None = None
    diagnoses: list[BuildDiagnosis] = Field(default_factory=list)
    blocking_reason: str | None = None
    model_requests: list[ModelCall] = Field(default_factory=list)
    stage_timings_ms: dict[str, int] = Field(default_factory=dict)
    verification_experiments: list[VerificationExperiment] = Field(default_factory=list)
    resumed: bool = False
    invocation_latency_ms: int | None = None
