"""Recover unpublished task source on the same verified integration ancestor.

The source survives cancellation between local completion and receipt publication.
Each retry receives an isolated workspace and must independently recheck the result.
"""

import fcntl
import hashlib
import json
import logging
import re
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field

from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    build_source_references,
    extends_reviewed_qa,
)
from core.v1.services.build.schemas import (
    BuildBundle,
    ReadinessAssessment,
    TaskBuildExecution,
    VerificationRevision,
    VerificationSuite,
)
from utils.v1.atomic_files import write_bytes_atomic, write_text_atomic

logger = logging.getLogger(__name__)


class CompletedTaskSource(BaseModel):
    """Keep the source or a retirement marker for its producing workspace."""

    scope: str = Field(pattern=r"^[0-9a-f]{64}$")
    workspace_key: str = Field(pattern=r"^[0-9a-f]{32}$")
    bundle_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


def _contents(path: Path) -> bytes:
    """Read one atomically published slot, using empty bytes for a new slot."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return b""


@dataclass(frozen=True)
class TaskSourceHandoff:
    """Replace only the snapshot observed by this command when it started."""

    path: Path
    observed: bytes
    record: CompletedTaskSource | None

    @classmethod
    def open(
        cls,
        root: Path,
        *,
        source_scope: dict[str, object],
        task: TaskBuildExecution,
        ancestor_receipt: str,
        evidence_fingerprint: str,
        verification_policy: str,
        executor: str,
        revisions: list[VerificationRevision],
        readiness: ReadinessAssessment | None,
    ) -> TaskSourceHandoff | None:
        """Select the slot for a verified ancestor and its exact task inputs."""
        # The optimistic audit predecessor can advance when a sibling fails.
        # Bind to the actual replayed delivery receipt as well as its source and QA.
        scoped, _ = build_source_references(
            root,
            {
                **source_scope,
                "task": task.model_dump(mode="json", exclude={"previous_artifact_id"}),
            },
            readiness,
        )
        identity = {
            "version": "completed-task-source-v1",
            "source_scope": scoped.stem,
            "evidence": evidence_fingerprint,
            "ancestor_receipt": ancestor_receipt,
            "verification_policy": verification_policy,
            "executor": executor,
            "revision_history": [item.model_dump(mode="json") for item in revisions],
        }
        key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        path = root / "task-handoffs" / (key + ".json")
        try:
            slot = cls._read(path)
            if slot.record and slot.record.bundle_sha256 is None:
                return None
            return slot
        except OSError, ValueError:
            logger.warning("Unpublished task source unavailable for scope %s", key)
            return None

    @classmethod
    def _read(cls, path: Path) -> TaskSourceHandoff:
        """Read the snapshot and retain its version for conditional publication."""
        if path.is_symlink() or path.parent.is_symlink():
            raise ValueError("Unexpected link in task handoff storage.")
        raw = _contents(path)
        record = CompletedTaskSource.model_validate_json(raw) if raw else None
        if record and record.scope != path.stem:
            raise ValueError("Task source belongs to a different scope.")
        return cls(path, hashlib.sha256(raw).digest() if raw else b"", record)

    def _object_path(self, record: CompletedTaskSource) -> Path:
        """Address a retained inode by its producing workspace and exact contents."""
        return self.path.with_suffix(
            f".{record.workspace_key}.{record.bundle_sha256}.bundle"
        )

    def _bundle(self) -> BuildBundle | None:
        """Verify the retained bytes before accepting any source from the handoff."""
        ref = self.record
        if ref is None or not ref.bundle_sha256:
            return None
        path = self._object_path(ref)
        try:
            if path.is_symlink():
                return None
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != ref.bundle_sha256:
                return None
            bundle = BuildBundle.model_validate_json(raw)
            return bundle if bundle.workspace_key == ref.workspace_key else None
        except OSError, ValueError:
            return None

    def recover(
        self, verification: VerificationSuite, history: list[VerificationRevision]
    ) -> BuildCheckpoint | None:
        """Issue a new workspace without carrying any execution or review credit."""
        state = self._bundle()
        if state is None:
            return None
        revised = extends_reviewed_qa(state, verification, history)
        if not revised and (
            state.verification != verification
            or state.verification_revisions != history
        ):
            return None
        return BuildCheckpoint(
            workspace_key=uuid4().hex,
            phase="checks",
            requires_fresh_check=True,
            project=state.project,
            verification=state.verification if revised else None,
            verification_revisions=state.verification_revisions if revised else [],
            model_requests=state.model_requests,
        )

    def _replace(self, record: CompletedTaskSource, staged: Path | None = None) -> None:
        """Publish under lock only if the observed version is still current."""
        # Atomic rename protects readers. A separate stable lock prevents a
        # slower concurrent completion from overwriting a newer published draft.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.with_suffix(".lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            raw = _contents(self.path)
            actual = hashlib.sha256(raw).digest() if raw else b""
            if actual != self.observed:
                return
            target = self._object_path(record)
            created = False
            if staged is not None:
                # Keep an immutable link even if an overlapping worker updates
                # or retires the ordinary workspace. Both names share one inode.
                try:
                    target.hardlink_to(staged)
                    created = True
                except FileExistsError as error:
                    if (
                        target.is_symlink()
                        or hashlib.sha256(target.read_bytes()).hexdigest()
                        != record.bundle_sha256
                    ):
                        raise OSError(
                            "Existing task handoff content differs."
                        ) from error
            try:
                write_text_atomic(
                    self.path, record.model_dump_json(exclude_defaults=True)
                )
            except OSError:
                if created:
                    with suppress(OSError):
                        target.unlink()
                raise
            if (
                self.record
                and self.record.bundle_sha256
                and (old := self._object_path(self.record)) != target
            ):
                with suppress(OSError):
                    old.unlink(missing_ok=True)

    def publish(self, root: Path, bundle: BuildBundle) -> None:
        """Make the exact final source durable before declaring local completion."""
        raw = bundle.model_dump_json().encode()
        digest = hashlib.sha256(raw).hexdigest()
        workspace = root / bundle.workspace_key
        staged = workspace / f".handoff-{digest}.json"
        final = workspace / "build.json"
        try:
            write_bytes_atomic(staged, raw)
        except OSError:
            # The standard terminal save remains available when staging fails.
            logger.warning(
                "Task handoff staging unavailable for scope %s", self.path.stem
            )
            write_bytes_atomic(final, raw)
            return
        try:
            write_text_atomic(workspace / ".task-handoff", self.path.stem)
            self._replace(
                CompletedTaskSource(
                    scope=self.path.stem,
                    workspace_key=bundle.workspace_key,
                    bundle_sha256=digest,
                ),
                staged,
            )
        except OSError:
            logger.warning("Task handoff unavailable for scope %s", self.path.stem)
        # Moving the staged name into place leaves the immutable link intact.
        try:
            staged.replace(final)
        except OSError:
            write_bytes_atomic(final, raw)
            with suppress(OSError):
                staged.unlink(missing_ok=True)


def retire_task_handoff(root: Path, bundle: BuildBundle) -> None:
    """Release the matching published draft and preserve newer work."""
    if not re.fullmatch(r"[0-9a-f]{32}", bundle.workspace_key):
        return
    marker = root / bundle.workspace_key / ".task-handoff"
    if marker.is_symlink():
        return
    try:
        key = marker.read_text()
        if not re.fullmatch(r"[0-9a-f]{64}", key):
            return
        path = root / "task-handoffs" / (key + ".json")
        slot = TaskSourceHandoff._read(path)
        record = slot.record
        if record is None or record.workspace_key != bundle.workspace_key:
            return
        saved = slot._bundle()
        if (
            saved
            and saved.project == bundle.project
            and saved.verification == bundle.verification
            and saved.verification_revisions == bundle.verification_revisions
        ):
            slot._replace(
                CompletedTaskSource(scope=key, workspace_key=bundle.workspace_key)
            )
    except OSError, ValueError:
        return
