"""Save exact snapshots atomically so interrupted work can resume.

Checkpoints preserve generated source and execution outcomes; they never replace
governed artifacts or authorize lifecycle approval.
"""

import hashlib
import json
import re
import shutil
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from time import time
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    BuildReview,
    GenerationFeedback,
    ModelCall,
    ReadinessAssessment,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.validation import files_hash
from model.api.v1.code_change import CodeReviewAssessment
from utils.v1.atomic_files import write_bytes_atomic, write_text_atomic


def _resume_keys(root: Path) -> set[str]:
    """Collect active workspace IDs before deleting any completed scratch."""
    keys = set()
    for checkpoint in (root / "resume").glob("*.json"):
        if checkpoint.is_symlink():
            raise ValueError("Unexpected symlink in the resume directory.")
        try:
            state = json.loads(checkpoint.read_text())
        except FileNotFoundError:
            continue
        if not isinstance(state, dict) or not isinstance(
            state.get("workspace_key"), str
        ):
            raise ValueError("Unrecognized Build resume snapshot.")
        keys.add(state["workspace_key"])
    return keys


def discard_completed_workspace(root: Path, bundle: BuildBundle) -> bool:
    """Remove exact completed scratch only after its immutable artifact is persisted.

    Unknown, changed, symlinked and resumable folders are retained. Cleanup failure
    must not invalidate a successfully saved build.
    """
    if not re.fullmatch(r"[0-9a-f]{32}", bundle.workspace_key):
        return False
    # Earlier source revisions may exist only in attempt folders. Keep that evidence.
    if len({check.project_sha256 for check in bundle.checks}) > 1:
        return False
    workspace = root.resolve() / bundle.workspace_key
    saved = workspace / "build.json"
    try:
        if workspace.is_symlink() or saved.is_symlink() or not saved.is_file():
            return False
        if BuildBundle.model_validate_json(saved.read_text()) != bundle:
            return False
        if bundle.workspace_key in _resume_keys(root):
            return False
        shutil.rmtree(workspace)
        return True
    except OSError, ValueError:
        return False


def mark_persisted_workspace(root: Path, bundle: BuildBundle) -> None:
    """Mark the exact snapshot after its matching immutable artifact commits."""
    if not re.fullmatch(r"[0-9a-f]{32}", bundle.workspace_key):
        return
    workspace = root.resolve() / bundle.workspace_key
    saved = workspace / "build.json"
    if workspace.is_symlink() or saved.is_symlink():
        return
    try:
        raw = saved.read_bytes()
        if BuildBundle.model_validate_json(raw) == bundle:
            write_text_atomic(workspace / ".persisted", hashlib.sha256(raw).hexdigest())
    except OSError, ValueError:
        return


def retire_workspace(root: Path, bundle: BuildBundle) -> None:
    """Dispose of reproducible scratch or mark retained attempts after commit."""
    if not discard_completed_workspace(root, bundle):
        mark_persisted_workspace(root, bundle)


def expire_persisted_workspaces(
    root: Path, days: int, *, now: float | None = None
) -> int:
    """Expire a bounded batch of explicitly persisted, nonresumable scratch."""
    root = root.resolve()
    cutoff = (time() if now is None else now) - days * 86400
    removed = 0
    try:
        active = _resume_keys(root)
        for marker in root.glob("*/.persisted"):
            workspace = marker.parent
            saved = workspace / "build.json"
            if (
                workspace.is_symlink()
                or marker.is_symlink()
                or saved.is_symlink()
                or workspace.name in active
                or not re.fullmatch(r"[0-9a-f]{32}", workspace.name)
            ):
                continue
            try:
                if marker.stat().st_mtime > cutoff:
                    continue
                with saved.open("rb") as snapshot:
                    digest = hashlib.file_digest(snapshot, "sha256").hexdigest()
                if digest != marker.read_text():
                    continue
                shutil.rmtree(workspace)
                removed += 1
                if removed == 16:
                    break
            except OSError, ValueError:
                continue
    except OSError, ValueError:
        return removed
    return removed


def save_snapshot(path: Path, value: BaseModel, *, mirror: Path | None = None) -> None:
    """Serialize once and atomically publish each copy in recovery order."""
    payload = value.model_dump_json().encode("utf-8")
    write_bytes_atomic(path, payload)
    if mirror is not None:
        write_bytes_atomic(mirror, payload)


class NativeReceiptOrigin(BaseModel):
    """Name the immutable checkpoint selected by the approved source scope."""

    checkpoint_name: str = Field(pattern=r"^[0-9a-f]{64}\.json$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class BuildCheckpoint(BaseModel):
    """Retain an interrupted attempt without treating it as an approved deliverable."""

    workspace_key: str = Field(pattern=r"^[0-9a-f]{32}$")
    agent_run_id: UUID | None = None
    attempt: int = 0
    phase: Literal["coding", "checks", "assessment"] = "coding"
    project: BuildProject | None = None
    checks: list[BuildCheck] = Field(default_factory=list)
    reviews: list[BuildReview] = Field(default_factory=list)
    diagnoses: list[BuildDiagnosis] = Field(default_factory=list)
    verification: VerificationSuite | None = None
    verification_policy_sha256: str | None = None
    verification_revisions: list[VerificationRevision] = Field(default_factory=list)
    feedback: str = ""
    requires_fresh_check: bool = False
    pending_review_sha256: str | None = None
    native_receipt_origin: NativeReceiptOrigin | None = None
    transient_retries: int = 0
    model_requests: list[ModelCall] = Field(default_factory=list)
    generation_feedback: list[GenerationFeedback] = Field(default_factory=list)
    elapsed_ms: int = Field(default=0, ge=0)
    stage_timings_ms: dict[str, int] = Field(default_factory=dict)
    coding_observations: list[dict[str, str | int | None]] = Field(default_factory=list)


class SourceCheckpointReference(BaseModel):
    """Locate an unapproved source draft for one exact immutable input scope."""

    checkpoint_name: str = Field(pattern=r"^[0-9a-f]{64}\.json$")
    scope_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def source_reference_path(root: Path, identity: dict[str, object]) -> Path:
    """Separate reusable source lineage from changing prompts/checker versions."""
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return root / "source-resume" / (digest + ".json")


def build_source_references(
    root: Path, identity: dict[str, object], readiness: ReadinessAssessment | None
) -> tuple[Path, Path]:
    """Select the source pointer to publish and the compatible pointer to read."""
    if readiness is None:
        reference = source_reference_path(root, identity)
        return reference, reference
    decisions = [
        item.model_dump(mode="json", exclude={"rationale"})
        for item in sorted(readiness.decisions, key=lambda item: item.decision_id)
    ]
    reference = source_reference_path(
        root, {**identity, "readiness": {"decisions": decisions}}
    )
    if reference.is_file():
        return reference, reference
    # Older pointers included the reviewer's wording. An exact historical
    # digest still proves lineage until the next checkpoint publishes the new key.
    legacy = source_reference_path(
        root, {**identity, "readiness": readiness.model_dump(mode="json")}
    )
    return reference, legacy


def save_source_reference(reference: Path, checkpoint: Path) -> None:
    """Publish a pointer only after its complete checkpoint has been saved."""
    save_snapshot(
        reference,
        SourceCheckpointReference(
            checkpoint_name=checkpoint.name,
            scope_digest=reference.stem,
        ),
    )


def extends_reviewed_qa(
    state: BuildCheckpoint | BuildBundle,
    baseline: VerificationSuite,
    history: list[VerificationRevision],
) -> bool:
    """Require an unbroken, scoped revision chain from the selected frozen suite."""
    saved = state.verification
    if saved is None or saved.model_dump(exclude={"files"}) != baseline.model_dump(
        exclude={"files"}
    ):
        return False
    revisions = state.verification_revisions
    if revisions[: len(history)] != history or len(revisions) <= len(history):
        return False
    original = {f.path: f for f in baseline.files}
    candidate = {f.path: f for f in saved.files}
    if original.keys() != candidate.keys():
        return False
    changed = {path for path in original if original[path] != candidate[path]}
    authorized = set()
    digest = files_hash(baseline.files)
    for revision in revisions[len(history) :]:
        if revision.previous_sha256 != digest or revision.revised_sha256 == digest:
            return False
        authorized.update(revision.changed_paths)
        digest = revision.revised_sha256
    return (
        bool(changed)
        and changed <= authorized <= original.keys()
        and digest == files_hash(saved.files)
    )


def _pending_review_advisories(
    reviews: list[BuildReview],
) -> tuple[list[BuildReview], str]:
    """Retain negative obligations while discarding all superseded review proofs."""
    pending = []
    for review in reviews:
        if review.assessment.verdict == "ready":
            pending.clear()
            continue
        findings = [
            finding.model_copy(deep=True)
            for finding in review.assessment.findings
            if finding.severity in {"medium", "high"}
        ]
        if findings:
            pending.append(
                BuildReview(
                    attempt=-1,
                    project_sha256=review.project_sha256,
                    assessment=CodeReviewAssessment(
                        verdict="needs_attention",
                        summary="Unresolved source findings require revalidation.",
                        findings=findings,
                    ),
                )
            )
    feedback = (
        "\nUnapproved prior source findings. Verify these against current inputs "
        "before repairing the source:\n"
        + json.dumps(
            [
                finding.model_dump()
                for review in pending
                for finding in review.assessment.findings
            ],
            ensure_ascii=False,
        )
        if pending
        else ""
    )
    return pending, feedback


def _verify_assessment_receipt(state: BuildCheckpoint) -> BuildCheckpoint:
    """Require a saved passing result to match the restored files before review."""
    if state.phase != "assessment" or not state.checks or not state.checks[-1].passed:
        return state
    check = state.checks[-1]
    if (
        state.project
        and state.verification
        and check.project_sha256 == files_hash(state.project.files)
        and check.verification_sha256 == files_hash(state.verification.files)
    ):
        return state
    state.reviews, advisory = _pending_review_advisories(state.reviews)
    state.feedback += advisory
    state.checks = []
    state.diagnoses = []
    state.requires_fresh_check = True
    state.native_receipt_origin = None
    state.pending_review_sha256 = None
    state.phase = "checks" if state.project and state.verification else "coding"
    return state


def recover_checkpoint(
    current: Path,
    previous_executor: Path | None,
    source_reference: Path | None = None,
    *,
    reviewed_qa: tuple[VerificationSuite, list[VerificationRevision]] | None = None,
    current_qa_policy: Callable[[VerificationSuite], str] | None = None,
    pending_review_matches: Callable[[BuildCheckpoint], bool] | None = None,
    source_command_id: UUID | None = None,
) -> BuildCheckpoint | None:
    """Keep exact-input source across executor upgrades; require new execution."""
    try:
        current_state = BuildCheckpoint.model_validate_json(current.read_bytes())
    except FileNotFoundError:
        pass
    else:
        return (
            _verify_assessment_receipt(current_state)
            if source_command_id is None
            or current_state.agent_run_id == source_command_id
            else None
        )

    if previous_executor is not None and source_command_id is None:
        try:
            state = BuildCheckpoint.model_validate_json(previous_executor.read_bytes())
        except FileNotFoundError:
            pass
        else:
            state.reviews, advisory_feedback = _pending_review_advisories(state.reviews)
            state.checks = []
            state.requires_fresh_check = True
            state.native_receipt_origin = None
            state.pending_review_sha256 = None
            state.phase = "coding"
            state.feedback += (
                render_prompt(
                    "build/checkpoint_messages", "rerun_checks_after_instruction_change"
                )
                + advisory_feedback
            )
            return state

    if source_reference is None or source_reference.is_symlink():
        return None
    try:
        pointer = SourceCheckpointReference.model_validate_json(
            source_reference.read_bytes()
        )
        if pointer.scope_digest != source_reference.stem:
            return None
        target = current.parent / pointer.checkpoint_name
        if target.is_symlink():
            return None
        previous_bytes = target.read_bytes()
        state = BuildCheckpoint.model_validate_json(previous_bytes)
    except OSError, ValueError:
        # Optional source hints may already have been retired or become unreadable.
        return None
    if state.project is None:
        # The old coding journal belongs to its exact workspace and instruction.
        return None
    retain_qa = reviewed_qa is not None and extends_reviewed_qa(state, *reviewed_qa)
    compatible_qa = reviewed_qa is not None and (
        retain_qa or (state.verification, state.verification_revisions) == reviewed_qa
    )
    check = state.checks[-1] if state.checks else None
    if source_command_id is not None:
        if (
            state.agent_run_id != source_command_id
            or not compatible_qa
            or state.verification is None
            or check is None
            or not check.passed
            or check.project_sha256 != files_hash(state.project.files)
            or check.verification_sha256 != files_hash(state.verification.files)
        ):
            return None
    elif pending_review_matches is not None and pending_review_matches(state):
        # Both replacement files must be durable before retiring the old identity.
        with suppress(OSError):
            save_snapshot(current, state)
            save_source_reference(source_reference, current)
            if target != current:
                target.unlink(missing_ok=True)
        return state

    # The old workspace's tools, diagnoses and review verdicts cannot follow
    # source-only recovery. A command-bound reclaim always needs new checks.
    native_origin = (
        NativeReceiptOrigin(
            checkpoint_name=target.name,
            sha256=hashlib.sha256(previous_bytes).hexdigest(),
        )
        if source_command_id is None
        and compatible_qa
        and check is not None
        and check.passed
        and not state.requires_fresh_check
        and state.reviews
        and state.reviews[-1].assessment.verdict == "needs_attention"
        else None
    )
    # A corrected fixture may already have passed review before the interruption.
    # Reuse only the exact reviewed suite and evidence, never its runtime verdict.
    keep_policy = (
        retain_qa
        and state.verification is not None
        and state.verification_policy_sha256
        and current_qa_policy is not None
        and current_qa_policy(state.verification) == state.verification_policy_sha256
    )
    advisories, advisory_feedback = _pending_review_advisories(state.reviews)
    return BuildCheckpoint(
        workspace_key=uuid4().hex,
        agent_run_id=source_command_id,
        project=state.project,
        reviews=advisories,
        phase="checks" if source_command_id is not None else "coding",
        requires_fresh_check=source_command_id is not None,
        native_receipt_origin=native_origin,
        verification=state.verification if retain_qa else None,
        verification_policy_sha256=state.verification_policy_sha256
        if keep_policy
        else None,
        verification_revisions=state.verification_revisions if retain_qa else [],
        model_requests=state.model_requests,
        elapsed_ms=state.elapsed_ms,
        stage_timings_ms=state.stage_timings_ms,
        feedback=(
            ""
            if source_command_id is not None
            else render_prompt(
                "build/checkpoint_messages", "rerun_checks_after_instruction_change"
            )
        )
        + advisory_feedback,
    )
