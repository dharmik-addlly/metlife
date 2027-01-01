"""Speculate independent tasks from one immutable baseline; serialize verified
integration.

Candidates use a common tested baseline in separate workspaces. Integration is
serialized and rechecked; overlapping edits trigger regeneration rather than
silent overwrite.
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import replace
from graphlib import TopologicalSorter

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIProvider, AIResult
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.build.checkpoint import extends_reviewed_qa
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.schemas import BuildBundle, BuildProject
from core.v1.services.build.structured_generation import reported_total
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import files_hash
from core.v1.services.build.verification_generation import build_capacity
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import ImplementationTask
from utils.v1.errors import ConflictError, ProviderUnavailableError


def _shared_write(left: set[str] | frozenset[str], right: frozenset[str]) -> bool:
    """A declared directory also owns edits to every path below it."""
    return any(
        a == b or a == "." or b == "." or a.startswith(b + "/") or b.startswith(a + "/")
        for a in left
        for b in right
    )


class IndependentTasks:
    """Run dependency-ready candidates and cancel unpublished work on stop."""

    def __init__(
        self,
        limit: int | None,
        builder: Callable[..., Coroutine[object, object, AIResult[BuildBundle]]] = (
            draft_build
        ),
        *,
        plan: list[ImplementationTask] | None = None,
    ) -> None:
        """Keep a per-run candidate pool; no shared SQLAlchemy session is used."""
        self.limit = limit
        self.builder = builder
        # Estimate the longest downstream chain in the validated plan once.
        deps = {task.task_id: task.depends_on for task in plan or ()}
        self.depth = dict.fromkeys(deps, 0)
        for child in reversed(list(TopologicalSorter(deps).static_order())):
            for parent in deps.get(child, ()):
                self.depth[parent] = max(
                    self.depth.get(parent, 0), self.depth[child] + 1
                )
        self.pending_writes: dict[str, set[str]] = {}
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

    def next_ready(
        self, available: list[ImplementationTask], provider: AIProvider | None = None
    ) -> ImplementationTask | None:
        """Integrate in-flight writes before a new task editing the same files."""
        if not available:
            return None
        first = available[0]
        if first.task_id in self.pending:
            return first
        # A new dependency may become ready while an older wave is still full.
        # Never let a direct consume() run an extra worker outside that limit.
        limit = build_capacity(provider, self.limit)
        if limit is not None and len(self.pending) >= limit:
            return next(task for task in available if task.task_id in self.pending)
        if not first.write_keys:
            return first
        return next(
            (
                task
                for task in available
                if _shared_write(
                    self.pending_writes.get(task.task_id, set()), first.write_keys
                )
            ),
            first,
        )

    def launchable(
        self,
        eligible: list[ImplementationTask],
        scope: TaskBuildScope,
        provider: AIProvider | None = None,
    ) -> list[ImplementationTask]:
        """Reserve capacity and shared writes before starting any execution."""
        limit = build_capacity(provider, self.limit)
        if (
            limit == 1
            or scope.previous is None
            or {t.task_id for t in scope.previous.project.tasks}
            != set(scope.completed_task_ids)
        ):
            return []
        claimed = set().union(*self.pending_writes.values())
        wave = []
        # Keep the integration owner first. Spend spare slots on tasks that
        # unblock longer chains, preserving plan order for equal priorities.
        candidates = eligible
        if limit and len(eligible) + len(self.pending) > limit and self.depth:
            candidates = eligible[:1] + sorted(
                eligible[1:], key=lambda task: -self.depth.get(task.task_id, 0)
            )
        for task in candidates:
            if limit is not None and len(self.pending) + len(wave) >= limit:
                break
            if task.task_id in self.pending or _shared_write(claimed, task.write_keys):
                continue
            wave.append(task)
            claimed.update(task.write_keys)
        return wave

    async def first_finished(
        self, preferred: ImplementationTask, eligible: list[ImplementationTask]
    ) -> ImplementationTask:
        """Consume a finished sibling without blocking on a slower plan entry."""
        if preferred.task_id not in self.pending:
            return preferred
        candidates = [task for task in eligible if task.task_id in self.pending]
        if len(candidates) < 2:
            return preferred
        done, _ = await asyncio.wait(
            [self.pending[t.task_id][0] for t in candidates],
            return_when=asyncio.FIRST_COMPLETED,
        )
        # Plan order breaks ties. consume() owns exceptions and recovery.
        return next(t for t in candidates if self.pending[t.task_id][0] in done)

    async def launch(
        self,
        eligible: list[ImplementationTask],
        scope: TaskBuildScope,
        provider: AIProvider,
        evidence: ApprovedEvidence,
        settings: BuildConfig,
        progress: ProgressReporter | None,
        *,
        saved_retries: dict[str, BuildBundle] | None = None,
        before_start: Callable[[list[ImplementationTask]], Awaitable[None]]
        | None = None,
    ) -> None:
        """Start a wave only after a common tested scaffold and frozen QA exist."""
        wave = self.launchable(eligible, scope, provider)
        if wave and before_start:
            await before_start(wave)
        for task in wave:
            self.pending_writes[task.task_id] = set(task.write_keys)
            previous = (saved_retries or {}).get(task.task_id, scope.previous)
            candidate_scope = replace(scope, task=task, previous=previous)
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
        *,
        retry: BuildBundle | None = None,
        prior_is_failed_sibling: bool = False,
    ) -> AIResult[BuildBundle]:
        """Requalify merged bytes, or regenerate against the new head on a conflict."""
        self.pending_writes.pop(scope.task.task_id, None)
        entry = self.pending.pop(scope.task.task_id, None)
        if entry is None:
            return await self.builder(
                provider,
                evidence,
                settings,
                progress,
                task_scope=replace(scope, previous=retry)
                if retry is not None
                else scope,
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
            base is current
            and branch.task_execution is not None
            and branch.task_execution.task_id == scope.task.task_id
            and branch.task_execution.revision_fingerprint == scope.revision_fingerprint
            and (
                branch.task_execution.previous_artifact_id == scope.previous_artifact_id
                or prior_is_failed_sibling
            )
            and branch.task_execution.completed_task_ids
            == list(scope.completed_task_ids)
            and branch.task_execution.base_sha == scope.base_sha
        ):
            if (
                current is not None
                and branch.task_execution.previous_artifact_id
                != scope.previous_artifact_id
            ):
                # Another failed sibling was recorded on the same checked head.
                # Only the artifact audit link advances; source, QA and scope match.
                metadata = branch.task_execution.model_copy(
                    update={"previous_artifact_id": scope.previous_artifact_id}
                )
                output = branch.model_copy(update={"task_execution": metadata})
                return replace(
                    result,
                    output=output,
                    response_hash=hashlib.sha256(
                        output.model_dump_json().encode()
                    ).hexdigest(),
                )
            return result
        # Existing draft recovery enters checks for this already-generated task.
        checked = await self.builder(
            provider,
            evidence,
            settings,
            progress,
            task_scope=_integration_scope(scope, base, current, branch),
        )
        timings = dict(branch.stage_timings_ms)
        for stage, elapsed in checked.output.stage_timings_ms.items():
            timings[stage] = timings.get(stage, 0) + elapsed
        output = checked.output.model_copy(
            update={
                "model_requests": [
                    *branch.model_requests,
                    *checked.output.model_requests,
                ],
                "model_calls": branch.model_calls + checked.output.model_calls,
                "stage_timings_ms": timings,
                "generation_feedback": [
                    *branch.generation_feedback,
                    *checked.output.generation_feedback,
                ],
                "coding_observations": [
                    *branch.coding_observations,
                    *checked.output.coding_observations,
                ],
                "latency_ms": branch.latency_ms + checked.output.latency_ms,
            }
        )
        return replace(
            checked,
            output=output,
            latency_ms=result.latency_ms + checked.latency_ms,
            input_token_count=reported_total(
                (result.input_token_count, checked.input_token_count)
            ),
            output_token_count=reported_total(
                (result.output_token_count, checked.output_token_count)
            ),
            cached_input_token_count=reported_total(
                (result.cached_input_token_count, checked.cached_input_token_count)
            ),
            response_hash=hashlib.sha256(output.model_dump_json().encode()).hexdigest(),
        )


def _integration_scope(
    scope: TaskBuildScope, base: BuildBundle, current: BuildBundle, branch: BuildBundle
) -> TaskBuildScope:
    """Reconcile provisional work for independent validation on the delivered head."""
    if base.verification != current.verification and branch.verification not in (
        base.verification,
        current.verification,
    ):
        return scope
    try:
        project = merge_project(
            base.project, current.project, branch.project, scope.task.task_id
        )
    except ConflictError:
        # Keep independently repaired QA when only the application source conflicts.
        if (
            base.verification == current.verification
            and extends_reviewed_qa(
                branch, current.verification, current.verification_revisions
            )
            and files_hash(branch.verification.files)
            == branch.checks[-1].verification_sha256
        ):
            qa_seed = branch
            if not branch.checks[-1].passed:
                # A failed app check cannot approve QA or diagnose the new head.
                # Keep only its traceable edits for independent current-policy review.
                qa_seed = branch.model_copy(
                    update={"verification_policy_sha256": None, "diagnoses": []}
                )
            scope = replace(scope, verification_seed=qa_seed)
        return scope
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
            "project_memory": current.project_memory,
            "task_execution": metadata,
            "status": "checks_failed",
            "reviews": [],
            "diagnoses": [],
            "verification_experiments": [],
            "blocking_reason": None,
        }
    )
    if current.verification != base.verification:
        # The branch inherited the old suite or already matches the new one.
        # Execute the delivered head's independent QA on the combined source.
        integrated = integrated.model_copy(
            update={
                "verification": current.verification,
                "verification_policy_sha256": current.verification_policy_sha256,
                "verification_revisions": current.verification_revisions,
            }
        )
    return replace(scope, previous=integrated)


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
