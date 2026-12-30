"""Contracts for model-generated projects and independently authored verification.

Models select the business implementation and file structure. These contracts constrain
file access and preserve task, requirement and test identities without using Git.
"""

import hashlib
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
    content: str = Field(max_length=500_000)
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
    files: list[ProjectFile] = Field(min_length=1)
    tasks: list[TaskImplementation] = Field(min_length=1)
    limitations: list[str]


class VerificationCase(BuildModel):
    """Bind an original baseline test to a discoverable independent assertion."""

    test_id: str
    requirement_ids: list[str] = Field(min_length=1)
    test_name: str = Field(min_length=1, max_length=240)


class PlatformVerificationCase(BuildModel):
    """Reserve an operational case for a provisioned controller capability."""

    test_id: str
    requirement_ids: list[str] = Field(min_length=1)
    capability: Literal[
        "git.source_policy",
        "git.development_only",
        "git.tests_required",
        "delivery.handover",
    ]
    rationale: str = Field(min_length=1)


class VerificationSuite(BuildModel):
    """Freeze independent tests before the coding model sees any failures."""

    contract: str = Field(min_length=1)
    files: list[ProjectFile] = Field(min_length=1, max_length=200)
    cases: list[VerificationCase] = Field(min_length=1)
    platform_cases: list[PlatformVerificationCase] = Field(default_factory=list)


class VerificationRevision(BuildModel):
    """Record an independently reviewed QA correction without changing its baseline."""

    previous_sha256: str
    revised_sha256: str
    changed_paths: list[str] = Field(min_length=1)
    explanation: str = Field(min_length=1)
    previous_artifact_id: str | None = None
    task_id: str | None = None


class VerificationEdit(BuildModel):
    """Replace a unique literal in a diagnosed test fixture."""

    path: str = Field(min_length=1, max_length=180)
    old_text: str = Field(min_length=1, max_length=100_000)
    new_text: str = Field(max_length=100_000)


class VerificationFileRepair(BuildModel):
    """Return only diagnosed test-file corrections; metadata is host-owned."""

    files: list[ProjectFile] = Field(default_factory=list, max_length=8)
    edits: list[VerificationEdit] = Field(default_factory=list, max_length=80)
    explanation: str = Field(min_length=1)

    def expanded(self, original: dict[str, ProjectFile]) -> VerificationFileRepair:
        """Resolve every edit against the same frozen file before validation."""
        if bool(self.files) == bool(self.edits):
            raise ValueError("Supply either exact edits or corrected files.")
        if self.files:
            return self
        changes: dict[str, list[tuple[int, int, str]]] = {}
        for edit in self.edits:
            if edit.path not in original:
                raise ValueError(f"Unauthorized fixture path: {edit.path}")
            text = original[edit.path].content
            offset = text.find(edit.old_text)
            if offset < 0 or offset != text.rfind(edit.old_text):
                raise ValueError(f"Use a unique original excerpt in {edit.path}.")
            if edit.new_text == edit.old_text:
                raise ValueError(f"Unchanged edit in {edit.path}.")
            changes.setdefault(edit.path, []).append(
                (offset, offset + len(edit.old_text), edit.new_text)
            )
        files = []
        for path, replacements in changes.items():
            source = original[path]
            cursor = 0
            parts = []
            for start, end, replacement in sorted(replacements):
                if start < cursor:
                    raise ValueError(f"Overlapping edits in {path}.")
                parts.extend((source.content[cursor:start], replacement))
                cursor = end
            parts.append(source.content[cursor:])
            files.append(
                ProjectFile(
                    path=path, content="".join(parts), executable=source.executable
                )
            )
        return VerificationFileRepair(files=files, explanation=self.explanation)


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
    phase_timings_ms: dict[str, int] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )
    runtime_id: str = Field(min_length=1)
    runtime_sha256: str | None = None
    acceptance_boundary: Literal["in_process", "isolated_http"] = "in_process"
    test_reports: dict[str, str] = Field(default_factory=dict)
    failed_test_names: list[str] = Field(default_factory=list)
    executor_sha256: str | None = None
    purpose: Literal["baseline", "negative_control"] = "baseline"
    executed_test_ids: list[str] | None = None

    @property
    def passed(self) -> bool:
        """Zero tests, skipped tests and execution failures cannot pass."""
        return (
            self.purpose == "baseline"
            and self.exit_code == 0
            and not self.timed_out
            and self.tests_run > 0
            and self.failures == self.errors == self.skipped == 0
            and (
                self.runtime_id not in {"python-browser", "react-fastapi"}
                or self.acceptance_boundary == "isolated_http"
            )
        )


class BuildReview(BuildModel):
    """Bind independent code review findings to the candidate actually checked."""

    attempt: int
    project_sha256: str
    assessment: CodeReviewAssessment
    revision_contract_sha256: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    correction_checks: list[dict] = Field(default_factory=list)
    evidence_sha256: str | None = Field(default=None, exclude_if=lambda v: v is None)
    visual_sha256: str | None = Field(default=None, exclude_if=lambda v: v is None)
    outcome_basis: dict[str, str] = Field(
        default_factory=dict, exclude_if=lambda v: not v
    )
    reused_outcome_ids: list[str] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )


class VerificationControlEvidence(BuildModel):
    """Quote unchanged source that makes a proposed fault ineffective."""

    path: str
    quote: str = Field(min_length=1, max_length=3000)


class VerificationControlReview(BuildModel):
    """Separate ineffective mutations from genuine gaps in acceptance coverage."""

    case_quotes: dict[str, str] = Field(
        default_factory=dict, exclude_if=lambda v: not v
    )
    verdict: Literal["equivalent", "coverage_gap", "unknown"]
    explanation: str = Field(min_length=1, max_length=3000)
    evidence: list[VerificationControlEvidence] = Field(
        default_factory=list, max_length=6
    )


class VerificationExperiment(BuildModel):
    """Retain an actual negative-control run separately from application checks."""

    title: str
    expected_test_ids: list[str]
    mutant: BuildProject
    check: BuildCheck
    detected: bool
    verification_files: list[str] = Field(default_factory=list)
    trials: list[BuildCheck] = Field(default_factory=list)
    control_reviews: list[VerificationControlReview] = Field(default_factory=list)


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
    cached_input_tokens: int | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    error_code: str | None = None
    request_trace: dict[str, int | str] = Field(
        default_factory=dict, exclude_if=lambda value: not value
    )


class GenerationFeedback(BuildModel):
    """Measure a checked revision without treating revision count as accuracy."""

    schema_name: str
    case_ids: list[str] = Field(default_factory=list)
    attempt: int
    candidate_sha256: str | None = None
    accepted: bool
    blocking_findings: int | None = None
    detail: str = ""
    improved_from_previous: bool | None = None


class ReadinessDecision(BuildModel):
    """Explain a note's effect on implementation, with approved source evidence."""

    decision_id: str
    canonical_decision_id: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    inferred_task_ids: list[str] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    disposition: Literal[
        "blocking",
        "engineering_choice",
        "review_assumption",
        "stakeholder_answer",
        "out_of_scope",
        "deferred",
    ]
    rationale: str = Field(min_length=1)
    implementation_choice: str = ""
    evidence_id: str | None = None
    owner_reply_id: str | None = None
    source_artifact_id: str = ""
    source_quote: str = ""


class ReadinessAssessment(BuildModel):
    """Keep engineering choices visible without silently approving business policy."""

    decisions: list[ReadinessDecision] = Field(min_length=1)


class RevisionReviewScope(BuildModel):
    """Keep ownership and outstanding work tied to the complete revision catalog."""

    catalog_sha256: str
    owners: dict[str, str | None]
    pending_task_ids: list[str]

    def pending(self, criterion_id: str) -> bool:
        """Defer integrated coverage until all selected changes are present."""
        owner = self.owners[criterion_id]
        return bool(self.pending_task_ids) and (
            owner is None or owner in self.pending_task_ids
        )

    def receipt_identity(self, verification_sha256: str) -> str:
        """Bind the review to this inventory, ownership, schedule and frozen checks."""
        return hashlib.sha256(
            (self.model_dump_json() + verification_sha256).encode()
        ).hexdigest()

    def covers(self, checks: list[dict]) -> bool:
        """Require one accountable result per correction on this task's source."""
        if len(checks) != len(self.owners):
            return False
        actual = {
            row.get("criterion_id"): (row.get("owner_task_id"), row.get("status"))
            for row in checks
            if "owner_task_id" in row
        }
        return actual == {
            key: (owner, "pending" if self.pending(key) else "resolved")
            for key, owner in self.owners.items()
        }


class TaskBuildExecution(BuildModel):
    """Host-owned scope for one independently tested implementation task."""

    task_id: str = Field(pattern=r"^TASK-[0-9]{3,}$")
    title: str
    requirement_ids: list[str]
    mode: Literal["implementation", "revision"] = "implementation"
    revision_fingerprint: str | None = None
    revision_review: RevisionReviewScope | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    revision_baseline_sha256: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    revision_seed_artifact_id: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    verification_seed_artifact_id: str | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    completed_task_ids: list[str]
    active_test_ids: list[str]
    pending_test_ids: list[str]
    previous_artifact_id: str | None = None
    base_sha: str | None = None
    delivery_base_artifact_id: str | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    commit_type: Literal["feat", "fix", "refactor", "test", "docs", "chore"] = "feat"


class TaskBuildResult(BuildModel):
    """Map one approved task to its tested source and actual delivery outcome."""

    task_id: str
    title: str
    requirement_ids: list[str]
    test_ids: list[str]
    artifact_id: str
    source_sha256: str
    status: Literal["merged", "not_requested"]
    merge_sha: str | None = None
    pull_request_url: str | None = None


class DeferredAcceptanceCase(BuildModel):
    """Keep an approved optional hold distinct from an executed check."""

    test_id: str
    requirement_ids: list[str]
    reason: str


class TaskKnowledge(BuildModel):
    """A short handoff bound to the exact files of an integrated task."""

    task_id: str
    summary: str = Field(max_length=600)
    paths: list[str] = Field(min_length=1)
    source_sha256: str
    corrected_commands: list[int] = Field(default_factory=list)


class BuildBundle(BuildModel):
    """Save the source, protected checks and complete repair history together."""

    prompt_version: str
    inputs: list[PrototypeInput]
    status: Literal["checks_passed", "checks_failed"]
    project: BuildProject
    verification: VerificationSuite
    deferred_cases: list[DeferredAcceptanceCase] = Field(default_factory=list)
    verification_policy_sha256: str | None = None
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
    generation_feedback: list[GenerationFeedback] = Field(default_factory=list)
    readiness_assessment: ReadinessAssessment | None = None
    verification_revisions: list[VerificationRevision] = Field(default_factory=list)
    task_execution: TaskBuildExecution | None = None
    task_results: list[TaskBuildResult] = Field(default_factory=list)
    coding_observations: list[dict[str, str | int | None]] = Field(default_factory=list)
    project_memory: list[TaskKnowledge] = Field(
        default_factory=list, exclude_if=lambda v: not v
    )
    repository_baseline: dict[str, str] | None = None


class BuildRuntimeDetails(BuildRuntimeProfile):
    """Display known runtime settings from artifacts saved by newer workers."""

    model_config = ConfigDict(extra="ignore")


class BuildDetails(BuildBundle):
    """Read-only build evidence with forward-compatible runtime metadata."""

    runtime: BuildRuntimeDetails | None = None
