"""Save exact snapshots atomically so interrupted work can resume.

Checkpoints preserve generated source and execution outcomes; they never replace
governed artifacts or authorize lifecycle approval.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path
from time import time
from typing import Literal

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
    VerificationRevision,
    VerificationSuite,
)
from utils.v1.atomic_files import write_text_atomic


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


def save_snapshot(path: Path, value: BaseModel) -> None:
    """Publish one complete JSON snapshot and remove temporary files on failure."""
    write_text_atomic(path, value.model_dump_json())


class BuildCheckpoint(BaseModel):
    """Retain an interrupted attempt without treating it as an approved deliverable."""

    workspace_key: str = Field(pattern=r"^[0-9a-f]{32}$")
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


def save_source_reference(reference: Path, checkpoint: Path) -> None:
    """Publish a pointer only after its complete checkpoint has been saved."""
    save_snapshot(
        reference,
        SourceCheckpointReference(
            checkpoint_name=checkpoint.name,
            scope_digest=reference.stem,
        ),
    )


def recover_checkpoint(
    current: Path,
    previous_executor: Path | None,
    source_reference: Path | None = None,
) -> BuildCheckpoint | None:
    """Keep exact-input source across executor upgrades; require new execution."""
    if current.is_file():
        return BuildCheckpoint.model_validate_json(current.read_text())
    source_fallback = False
    if source_reference is not None and (
        previous_executor is None or not previous_executor.is_file()
    ):
        try:
            if source_reference.is_symlink():
                return None
            pointer = SourceCheckpointReference.model_validate_json(
                source_reference.read_text()
            )
            if pointer.scope_digest != source_reference.stem:
                return None
            previous_executor = current.parent / pointer.checkpoint_name
            if previous_executor.is_symlink():
                return None
            source_fallback = True
        except OSError, ValueError:
            return None
    if previous_executor is None or not previous_executor.is_file():
        return None
    state = BuildCheckpoint.model_validate_json(previous_executor.read_text())
    if source_fallback:
        # Keep current selected QA; an older draft must not restore superseded tests.
        state.verification = None
        state.verification_policy_sha256 = None
        state.verification_revisions = []
    state.phase = "coding"
    state.feedback += render_prompt(
        "build/checkpoint_messages", "rerun_checks_after_instruction_change"
    )
    return state
