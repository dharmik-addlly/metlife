"""Speculate independent tasks from one immutable baseline; serialize verified
integration.

Candidates use a common tested baseline in separate workspaces. Integration is
serialized and rechecked; overlapping edits trigger regeneration rather than
silent overwrite.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable, Coroutine
from dataclasses import replace

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIProvider, AIResult
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.schemas import BuildBundle, BuildProject
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import files_hash
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import ImplementationTask
from utils.v1.errors import ConflictError, ProviderUnavailableError


class IndependentTasks:
    """Run dependency-ready candidates and cancel unpublished work on stop."""

    def __init__(
        self,
        limit: int | None,
        builder: Callable[..., Coroutine[object, object, AIResult[BuildBundle]]] = (
            draft_build
        ),
    ) -> None:
        """Keep a per-run candidate pool; no shared SQLAlchemy session is used."""
        self.limit = limit
        self.builder = builder
        self.pending: dict[
            str, tuple[asyncio.Future[AIResult[BuildBundle]], BuildBundle]
        ] = {}

    async def __aenter__(self) -> IndependentTasks:
        """Return the request-local pool."""
        return self

    async def __aexit__(self, *_args: object) -> None:
        """Always stop unpublished speculation, including cancelled/blocked merges."""
        tasks = [row[0] for row in self.pending.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def launch(
        self,
        eligible: list[ImplementationTask],
        scope: TaskBuildScope,
        provider: AIProvider,
        evidence: ApprovedEvidence,
        settings: BuildConfig,
        progress: ProgressReporter | None,
    ) -> None:
        """Start a wave only after a common tested scaffold and frozen QA exist."""
        if (
            self.limit == 1
            or scope.previous is None
            or {t.task_id for t in scope.previous.project.tasks}
            != set(scope.completed_task_ids)
        ):
            return
        for task in eligible:
            if self.limit is not None and len(self.pending) >= self.limit:
                break
            if task.task_id in self.pending:
                continue
            candidate_scope = replace(scope, task=task)
            self.pending[task.task_id] = (
                asyncio.create_task(
                    self.builder(
                        provider,
                        evidence,
                        settings,
                        progress,
                        task_scope=candidate_scope,
                    )
                ),
                scope.previous,
            )

    async def consume(
        self,
        scope: TaskBuildScope,
        provider: AIProvider,
        evidence: ApprovedEvidence,
        settings: BuildConfig,
        progress: ProgressReporter | None,
    ) -> AIResult[BuildBundle]:
        """Requalify merged bytes, or regenerate against the new head on a conflict."""
        entry = self.pending.pop(scope.task.task_id, None)
        if entry is None:
            return await self.builder(
                provider, evidence, settings, progress, task_scope=scope
            )
        work, base = entry
        current = scope.previous
        try:
            result = await work
        except ProviderUnavailableError:
            if current is None or base.project == current.project:
                raise
            # A provisional candidate may fail against an outdated source or QA
            # snapshot. Give the task one normal attempt on the delivered baseline.
            return await self.builder(
                provider, evidence, settings, progress, task_scope=scope
            )
        branch = result.output
        if current is None or (
            base.project == current.project
            and branch.task_execution is not None
            and branch.task_execution.previous_artifact_id == scope.previous_artifact_id
            and branch.task_execution.completed_task_ids
            == list(scope.completed_task_ids)
            and branch.task_execution.base_sha == scope.base_sha
        ):
            return result
        if branch.status != "checks_passed" or (
            base.verification != current.verification
            and branch.verification != current.verification
        ):
            return await self.builder(
                provider, evidence, settings, progress, task_scope=scope
            )
        try:
            project = merge_project(
                base.project, current.project, branch.project, scope.task.task_id
            )
        except ConflictError:
            # Keep independently repaired QA when only the application source conflicts.
            if (
                base.verification == current.verification
                and branch.verification != current.verification
                and branch.verification_revisions[: len(current.verification_revisions)]
                == current.verification_revisions
                and len(branch.verification_revisions)
                > len(current.verification_revisions)
                and branch.verification_revisions[
                    len(current.verification_revisions)
                ].previous_sha256
                == files_hash(current.verification.files)
                and branch.checks[-1].passed
                and files_hash(branch.verification.files)
                == branch.checks[-1].verification_sha256
                == branch.verification_revisions[-1].revised_sha256
            ):
                scope = replace(scope, verification_seed=branch)
            return await self.builder(
                provider, evidence, settings, progress, task_scope=scope
            )
        assert branch.task_execution is not None
        metadata = branch.task_execution.model_copy(
            update={
                "completed_task_ids": list(scope.completed_task_ids),
                "previous_artifact_id": scope.previous_artifact_id,
                "base_sha": scope.base_sha,
            }
        )
        integrated = branch.model_copy(
            update={
                "project": project,
                "task_execution": metadata,
                "status": "checks_failed",
                "reviews": [],
                "verification_experiments": [],
                "blocking_reason": None,
            }
        )
        # Existing draft recovery enters checks for this already-generated task.
        checked = await self.builder(
            provider,
            evidence,
            settings,
            progress,
            task_scope=replace(scope, previous=integrated),
        )
        output = checked.output.model_copy(
            update={
                "model_requests": [
                    *branch.model_requests,
                    *checked.output.model_requests,
                ],
                "model_calls": branch.model_calls + checked.output.model_calls,
                "latency_ms": branch.latency_ms + checked.output.latency_ms,
            }
        )
        return replace(
            checked,
            output=output,
            latency_ms=result.latency_ms + checked.latency_ms,
            input_token_count=(result.input_token_count or 0)
            + (checked.input_token_count or 0),
            output_token_count=(result.output_token_count or 0)
            + (checked.output_token_count or 0),
            response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
        )


def merge_project(
    base: BuildProject, current: BuildProject, branch: BuildProject, task_id: str
) -> BuildProject:
    """Apply only disjoint/identical deltas; never silently choose a conflicting
    edit.
    """
    before = {f.path: f for f in base.files}
    head = {f.path: f for f in current.files}
    proposed = {f.path: f for f in branch.files}
    for path in before.keys() | proposed.keys():
        old, new = before.get(path), proposed.get(path)
        if old == new:
            continue
        if head.get(path) != old and head.get(path) != new:
            raise ConflictError("Independent tasks changed the same source: " + path)
        if new is None:
            head.pop(path, None)
        else:
            head[path] = new
    tasks = {t.task_id: t for t in current.tasks}
    addition = next((t for t in branch.tasks if t.task_id == task_id), None)
    if addition is None:
        raise ConflictError("Parallel candidate omitted its task mapping.")
    tasks[task_id] = addition
    return current.model_copy(
        update={"files": list(head.values()), "tasks": list(tasks.values())}
    )
