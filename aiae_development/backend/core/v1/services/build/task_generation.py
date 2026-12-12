"""Execute approved feature tasks in dependency order.

Persist real checks before delivery and resume only matching source and feedback.
"""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import replace
from time import perf_counter
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.github.client import GitHubClient
from core.v1.services.agents.runtime.contracts import AIProvider, AIResult, AISource
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.build.checkpoint import retire_workspace
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.parallel_tasks import IndependentTasks
from core.v1.services.build.schemas import BuildBundle, TaskBuildResult
from core.v1.services.build.task_revision import revision_selection
from core.v1.services.build.task_scope import TaskBuildScope
from core.v1.services.build.validation import (
    files_hash,
    input_manifest,
    open_build_decisions,
    previous_build,
    source_contract,
    task_is_runnable,
)
from core.v1.services.github.delivery import deliver_build, delivery_status
from core.v1.services.github.source_snapshot import bound_source
from core.v1.services.lifecycle.deliverable import RenderedDeliverable
from core.v1.services.lifecycle.evidence_queries import latest_artifact_object
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    ArtifactEvidenceService,
    PriorEvidence,
)
from core.v1.services.lifecycle.execution_service import (
    ExecutionHandle,
    ExecutionService,
)
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.lifecycle.generation_failures import (
    fail_provider,
    fail_staging,
    record_provider_failure,
)
from core.v1.services.lifecycle.persistence import ArtifactPersistence
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import GitHubConnection
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import (
    BuildChecksFailedError,
    ConflictError,
    DomainError,
    ProviderUnavailableError,
)


def _task_response_error(error: BaseException) -> bool:
    """Recognize local validation failures, including parallel review partitions."""
    if isinstance(error, ExceptionGroup):
        return all(_task_response_error(item) for item in error.exceptions)
    return isinstance(error, ProviderUnavailableError) and error.error_code in {
        "provider_invalid_response",
        "provider_output_truncated",
    }


async def task_prior(
    session: AsyncSession,
    system_id: UUID,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
) -> tuple[PriorEvidence | None, BuildBundle | None]:
    """Load the actual latest task artifact for optimistic persistence and recovery."""
    row = await latest_artifact_object(
        session, system_id, evidence.system_version_id, "task_build_candidate"
    )
    if row is None:
        return None, None
    artifact, obj = row
    content = (await ArtifactEvidenceService.read_verified(storage, obj)).decode()
    prior = PriorEvidence(
        artifact_id=artifact.id,
        object_id=obj.id,
        checksum_sha256=obj.checksum_sha256,
        classification=ArtifactClassification(artifact.classification),
        source=AISource(
            artifact_id=artifact.id,
            display_name=artifact.original_filename,
            category="prior_task_build_candidate",
            media_type="application/json",
            content=content,
        ),
    )
    bundle = BuildBundle.model_validate_json(content)
    return prior, bundle if bundle.inputs == input_manifest(evidence) else None


async def persist_task(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
    correlation_id: UUID,
    result: AIResult[BuildBundle],
    handle: ExecutionHandle,
) -> RequirementsArtifactResponse:
    """Persist checked or failed task evidence before any remote mutation."""
    task = result.output.task_execution
    assert task is not None
    try:
        staged = await GeneratedArtifactService.stage_json(
            storage, result.output.model_dump_json(), session=session, handle=handle
        )
    except BaseException:
        await fail_staging(session, handle)
        raise
    return await ArtifactPersistence.persist(
        session,
        principal,
        system_id,
        conversation_id,
        evidence,
        RenderedDeliverable(
            markdown=result.output.model_dump_json(),
            work_items=(),
            message_body=task.task_id + ": " + result.output.status,
        ),
        staged,
        storage,
        handle,
        artifact_kind="task_build_candidate",
        filename=task.task_id.lower() + "-build.json",
        gate_key="task_build",
        approval_roles=(),
        event_type="build.task_created",
        correlation_id=correlation_id,
        result=result,
        media_type="application/json",
        file_extension=".json",
    )


async def _load_task_history(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
) -> tuple[PriorEvidence | None, dict[str, tuple[UUID, BuildBundle]]]:
    """Reconstruct the latest task per ID from the exact approved artifact chain."""
    from core.v1.services.github.task_delivery import TaskBuildReader

    prior, cursor = await task_prior(session, system_id, evidence, storage)
    if prior is None:
        return None, {}
    cursor_id = prior.artifact_id
    records: dict[str, tuple[UUID, BuildBundle]] = {}
    visited: set[UUID] = set()
    while cursor is not None and (execution := cursor.task_execution) is not None:
        if cursor_id in visited:
            raise ConflictError("Task artifact history contains a cycle.")
        visited.add(cursor_id)
        records.setdefault(execution.task_id, (cursor_id, cursor))
        parent = execution.previous_artifact_id
        if parent is None:
            break
        cursor_id = UUID(parent)
        cursor = await TaskBuildReader.bundle(
            session, principal, system_id, cursor_id, storage
        )
        if cursor.inputs != input_manifest(evidence):
            raise ConflictError(
                "Task predecessor belongs to a different approved baseline."
            )
    return prior, records


def _can_retry_source_failure(bundle: BuildBundle) -> bool:
    """Retry an application defect revealed by changed source or reviewed tests."""
    return (
        len(bundle.checks) >= 2
        and not bundle.checks[-1].passed
        and (
            bundle.checks[-1].project_sha256 != bundle.checks[-2].project_sha256
            or any(
                revision.previous_sha256 == bundle.checks[-2].verification_sha256
                and revision.revised_sha256 == bundle.checks[-1].verification_sha256
                and revision.previous_sha256 != revision.revised_sha256
                for revision in bundle.verification_revisions
            )
        )
        and bool(bundle.diagnoses)
        and bundle.diagnoses[-1].category == "application"
    )


async def draft_task_series(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    provider: AIProvider,
    storage: ArtifactStorage,
    correlation_id: UUID,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    progress: ProgressReporter | None = None,
    *,
    after_plan_approval: bool = False,
) -> AIResult[BuildBundle]:
    """Integrate checked tasks and resume independent work around failed checks."""
    started = perf_counter()
    import httpx

    plan, _ = source_contract(evidence, open_build_decisions(evidence))
    tasks = {task.task_id: task for task in plan.plan.tasks}
    if len(tasks) != len(plan.plan.tasks):
        raise ConflictError("Approved task IDs must be unique.")
    git_settings = GitHubConfig()
    bound = await session.scalar(
        select(GitHubConnection).where(
            GitHubConnection.system_id == system_id,
            GitHubConnection.status == "connected",
        )
    )
    use_git = git_settings.GITHUB_AUTO_DELIVERY and bound is not None
    if settings.AIAE_BUILD_TASK_DELIVERY_REQUIRED and not use_git:
        raise ConflictError(
            "Task-wise PR delivery requires a connected development repository "
            "and GITHUB_AUTO_DELIVERY=true. For explicit Git-free evaluation set "
            "AIAE_BUILD_TASK_DELIVERY_REQUIRED=false."
        )
    prior, records = await _load_task_history(
        session, principal, system_id, evidence, storage
    )
    replace_base = bool(
        use_git
        and bound.base_sha
        and getattr(git_settings, "GITHUB_REPLACE_DEVELOPMENT_BASES", {}).get(
            f"{system_id}/{bound.repository_full_name}"
        )
        == bound.base_sha
    )
    full_prior = previous_build(evidence)
    if replace_base:
        prior_candidates = [
            full_prior,
            *(value[1] for value in reversed(records.values())),
        ]
        seed = next(
            (
                candidate
                for candidate in prior_candidates
                if candidate is not None
                and (baseline := candidate.repository_baseline)
                and baseline.get("mode") == "approved_replacement"
                and baseline.get("base_sha") == bound.base_sha
            ),
            None,
        )
        result = await draft_build(
            provider,
            evidence,
            settings,
            progress,
            replacement_base_sha=bound.base_sha,
            replacement_seed=seed,
        )
        if result.output.status == "checks_passed":
            for planned in plan.plan.tasks:
                report_progress(
                    progress,
                    stage="build",
                    step="task_completed",
                    message=planned.task_id + ": verified in the complete replacement",
                    status="completed",
                    task_id=planned.task_id,
                )
        return result
    if full_prior and evidence.review_messages and full_prior.task_results:
        revision = True
        selection = await revision_selection(
            provider, evidence, full_prior, plan, settings.AIAE_BUILD_ROOT
        )
        scheduled = [
            task for task in plan.plan.tasks if task.task_id in selection.task_ids
        ]
        records = {
            key: value
            for key, value in records.items()
            if (execution := value[1].task_execution) is not None
            and execution.mode == "revision"
            and execution.revision_fingerprint == evidence.fingerprint
        }
        completed = [task.task_id for task in plan.plan.tasks]
        summaries = list(full_prior.task_results)
        previous = full_prior
    else:
        revision = False
        scheduled = plan.plan.tasks
        completed = []
        summaries = []
        previous = None
    bundles, delivered = [], []
    retried: set[str] = set()
    deferred: dict[str, tuple[int, DomainError]] = {}
    previous_id = str(prior.artifact_id) if prior else None
    async with (
        httpx.AsyncClient(timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS) as http,
        IndependentTasks(
            settings.AIAE_BUILD_PARALLEL_TASKS, draft_build
        ) as independent,
    ):
        client = GitHubClient(git_settings, http)
        baseline_files = ()
        first_record = records.get(scheduled[0].task_id) if scheduled else None
        if (
            use_git
            and previous is None
            and (first_record is None or first_record[1].status != "checks_passed")
        ):
            report_progress(
                progress,
                stage="build",
                step="repository_context",
                message="Reading the pinned development source before making changes",
            )
            baseline_files = tuple(await bound_source(client, bound))
        while len(delivered) < len(scheduled):
            runnable = [
                task
                for task in scheduled
                if task.task_id not in delivered
                and task_is_runnable(task)
                and set(task.depends_on) <= set(completed)
            ]
            available = [task for task in runnable if task.task_id not in deferred]
            # Replay successful receipts in their recorded integration order.
            # A sibling may have merged while an earlier planned task needed repair.
            ready = next(
                (
                    task
                    for task in available
                    if not revision
                    and (saved := records.get(task.task_id)) is not None
                    and saved[1].status == "checks_passed"
                    and saved[1].task_execution is not None
                    and saved[1].task_execution.completed_task_ids == completed
                ),
                None,
            )
            if ready is None:
                ready = next(iter(available), None)
            if ready is None and deferred:
                ready = next(
                    (
                        task
                        for task in runnable
                        if deferred[task.task_id][0] < len(delivered)
                    ),
                    None,
                )
                if ready is None:
                    raise next(iter(deferred.values()))[1]
                del deferred[ready.task_id]
            if ready is None:
                raise ConflictError("No dependency-ready approved task is available.")
            if bound is not None:
                await session.refresh(bound)
            existing = records.get(ready.task_id)
            if existing and existing[1].status == "checks_passed":
                artifact_id, bundle = existing
                assert bundle.task_execution is not None
                if bundle.task_execution.completed_task_ids != completed:
                    raise ConflictError(
                        "Saved task differs from the current dependency chain."
                    )
            else:
                prior, latest = await task_prior(session, system_id, evidence, storage)
                retry = previous
                if existing:
                    candidate = existing[1]
                    metadata = candidate.task_execution
                    if (
                        metadata
                        and metadata.completed_task_ids == completed
                        and (bound is None or metadata.base_sha == bound.base_sha)
                    ):
                        retry = candidate
                scope = TaskBuildScope(
                    task=ready,
                    completed_task_ids=tuple(completed),
                    previous=retry,
                    previous_artifact_id=str(prior.artifact_id)
                    if latest and prior
                    else previous_id,
                    base_sha=bound.base_sha if bound is not None else None,
                    revision_fingerprint=evidence.fingerprint if revision else None,
                    baseline_files=baseline_files if not completed else (),
                )
                report_progress(
                    progress,
                    stage="build",
                    step="task_implementation",
                    message=ready.task_id + ": " + ready.title,
                    status="running",
                    task_id=ready.task_id,
                )
                handle = await ExecutionService.start(
                    session,
                    system_id=system_id,
                    system_version_id=evidence.system_version_id,
                    run_type="task_build_candidate",
                    agent_key="build_agent",
                    step_key=ready.task_id,
                    input_hash=evidence.fingerprint,
                    source_selection_text=ready.task_id,
                    thread_id=str(conversation_id),
                    model_name=gemini_config.GEMINI_BUILD_MODEL
                    or gemini_config.GEMINI_MODEL,
                    prompt_version="build-v13-tools-taskwise",
                    correlation_id=correlation_id,
                )
                try:
                    if not revision:
                        eligible = [
                            t
                            for t in scheduled
                            if t.task_id not in delivered
                            and t.task_id not in records
                            and t.task_id not in deferred
                            and task_is_runnable(t)
                            and set(t.depends_on) <= set(completed)
                        ]
                        independent.launch(
                            eligible, scope, provider, evidence, settings, progress
                        )
                    result = await independent.consume(
                        scope, provider, evidence, settings, progress
                    )
                except BaseException as error:
                    if revision or not _task_response_error(error):
                        await fail_provider(session, handle, error)
                    failure_reason = await record_provider_failure(
                        session, handle, error
                    )
                    if not isinstance(failure_reason, DomainError):
                        raise failure_reason from None
                    deferred[ready.task_id] = (len(delivered), failure_reason)
                    report_progress(
                        progress,
                        stage="build",
                        step="task_needs_repair",
                        message="Review saved. Checking for other ready tasks.",
                        task_id=ready.task_id,
                    )
                    continue
                response = await persist_task(
                    session,
                    principal,
                    system_id,
                    conversation_id,
                    replace(evidence, prior=prior),
                    storage,
                    correlation_id,
                    result,
                    handle,
                )
                artifact_id, bundle = response.artifact_id, result.output
                await asyncio.to_thread(
                    retire_workspace, settings.AIAE_BUILD_ROOT, bundle
                )
            if bundle.status != "checks_passed" or not bundle.checks[-1].passed:
                if ready.task_id not in retried and _can_retry_source_failure(bundle):
                    retried.add(ready.task_id)
                    records[ready.task_id] = (artifact_id, bundle)
                    report_progress(
                        progress,
                        stage="build",
                        step="task_retry",
                        message=(
                            "Rechecking the remaining defect using the saved repair"
                        ),
                        task_id=ready.task_id,
                    )
                    continue
                failure = BuildChecksFailedError(
                    ready.task_id
                    + " did not pass its checks or review. Inspect /build-tasks/"
                    + str(artifact_id)
                )
                if revision:
                    raise failure
                records[ready.task_id] = (artifact_id, bundle)
                deferred[ready.task_id] = (len(delivered), failure)
                report_progress(
                    progress,
                    stage="build",
                    step="task_needs_repair",
                    message="Checks need repair. Source and results saved.",
                    task_id=ready.task_id,
                )
                continue
            last_delivery = summaries[-1] if revision and summaries else None
            if (
                use_git
                and bound is not None
                and last_delivery is not None
                and last_delivery.status == "merged"
                and last_delivery.merge_sha == bound.base_sha
                and last_delivery.source_sha256 == files_hash(bundle.project.files)
            ):
                # The checked source already has a delivery receipt on this head.
                delivered.append(ready.task_id)
                bundles.append(bundle)
                previous, previous_id = bundle, str(artifact_id)
                report_progress(
                    progress,
                    stage="build",
                    step="task_completed",
                    message=ready.task_id + ": verified on the already merged source",
                    status="completed",
                    task_id=ready.task_id,
                )
                continue
            receipt = {"status": "not_requested"}
            delivery: Literal["merged", "not_requested"] = "not_requested"
            if use_git:
                report_progress(
                    progress,
                    stage="build",
                    step="task_delivery",
                    message="Checking delivery to the development repository",
                    task_id=ready.task_id,
                )
                receipt = await delivery_status(
                    session, principal, system_id, artifact_id
                )
                if receipt.get("status") != "merged":
                    receipt = await deliver_build(
                        session,
                        principal,
                        system_id,
                        artifact_id,
                        storage,
                        client,
                        correlation_id,
                        task=True,
                        automated_delivery=after_plan_approval,
                    )
                if receipt.get("status") != "merged":
                    raise ConflictError(
                        ready.task_id + " passed checks but its PR did not merge; "
                        "later tasks remain pending. " + receipt.get("message", "")
                    )
                delivery = "merged"
            delivered.append(ready.task_id)
            if ready.task_id not in completed:
                completed.append(ready.task_id)
            summaries.append(
                TaskBuildResult(
                    task_id=ready.task_id,
                    title=ready.title,
                    requirement_ids=ready.requirement_ids,
                    test_ids=ready.test_ids,
                    artifact_id=str(artifact_id),
                    source_sha256=files_hash(bundle.project.files),
                    status=delivery,
                    merge_sha=receipt.get("merge_sha"),
                    pull_request_url=receipt.get("pull_request_url"),
                )
            )
            bundles.append(bundle)
            previous, previous_id = bundle, str(artifact_id)
            report_progress(
                progress,
                stage="build",
                step="task_completed",
                message=ready.task_id
                + ": tested"
                + (
                    " and merged into development"
                    if use_git
                    else "; Git delivery not requested"
                ),
                status="completed",
                task_id=ready.task_id,
            )
    assert previous is not None
    native = {case.test_id for case in previous.verification.cases}
    if set(previous.checks[-1].executed_test_ids or []) != native:
        raise ConflictError(
            "Final task did not execute the complete native acceptance baseline."
        )
    timings: dict[str, int] = {}
    for bundle in bundles:
        for key, value in bundle.stage_timings_ms.items():
            timings[key] = timings.get(key, 0) + value
    final = previous.model_copy(
        update={
            "task_execution": None,
            "task_results": summaries,
            "model_calls": sum(bundle.model_calls for bundle in bundles),
            "model_requests": [
                call for bundle in bundles for call in bundle.model_requests
            ],
            "generation_feedback": [
                row for bundle in bundles for row in bundle.generation_feedback
            ],
            "latency_ms": sum(bundle.latency_ms for bundle in bundles),
            "invocation_latency_ms": int((perf_counter() - started) * 1000),
            "stage_timings_ms": timings,
            "coding_observations": [
                row | {"task_id": execution.task_id}
                for bundle in bundles
                if (execution := bundle.task_execution) is not None
                for row in bundle.coding_observations
            ],
        }
    )
    return AIResult(
        output=final,
        provider="task-series",
        model=gemini_config.GEMINI_MODEL,
        input_token_count=sum(call.input_tokens or 0 for call in final.model_requests),
        output_token_count=sum(
            call.output_tokens or 0 for call in final.model_requests
        ),
        latency_ms=final.latency_ms,
        response_hash=hashlib.sha256(final.model_dump_json().encode()).hexdigest(),
    )
