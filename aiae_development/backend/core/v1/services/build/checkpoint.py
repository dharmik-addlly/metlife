"""Save exact snapshots atomically so interrupted work can resume.

Checkpoints preserve generated source and execution outcomes; they never replace
governed artifacts or authorize lifecycle approval.
"""

import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field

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
        for checkpoint in (root / "resume").glob("*.json"):
            state = json.loads(checkpoint.read_text())
            if (
                not isinstance(state, dict)
                or state.get("workspace_key") == bundle.workspace_key
            ):
                return False
        shutil.rmtree(workspace)
        return True
    except OSError, ValueError:
        return False


def save_snapshot(path: Path, value: BaseModel) -> None:
    """Publish one complete JSON snapshot and remove temporary files on failure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix("." + uuid4().hex + ".tmp")
    try:
        temporary.write_text(value.model_dump_json())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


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
    if previous_executor is None and source_reference is not None:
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
        state.verification_revisions = []
    state.phase = "coding"
    state.feedback += (
        "\nCoding instructions or trusted executor changed. "
        "Retain source and diagnostics, "
        "but rerun current developer and independent acceptance checks."
    )
    return state
