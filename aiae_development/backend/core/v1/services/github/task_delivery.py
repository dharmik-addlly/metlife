"""Qualify task delivery using exact source and cumulative test evidence.

Validate predecessor receipts before advancing the feature chain.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.build.reader import BuildReader
from core.v1.services.build.schemas import (
    BuildBundle,
    TaskBuildExecution,
    TaskBuildResult,
)
from core.v1.services.build.validation import deferred_acceptance_cases, files_hash
from core.v1.services.github.access import access
from core.v1.services.lifecycle.evidence_queries import (
    approved_input,
    deliverable_inputs,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.case_baseline import post_deployment_cases
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject, Execution, GitHubDelivery
from model.database.v1.github import GitHubConnection
from utils.v1.enum import ArtifactStorageStatus, LifecycleStage
from utils.v1.errors import ConflictError


class TaskBuildReader(BuildReader):
    """Reuse authenticated artifact readers without mixing partial and final builds."""

    artifact_kind = "task_build_candidate"


def delivery_receipt(data: dict) -> dict:
    """Hide legacy failure messages on successful deliveries without rewriting them."""
    result = dict(data)
    if result.get("status") == "merged":
        result.pop("message", None)
    return result


def _matches_merged_source(
    row: GitHubDelivery, merge_sha: str | None, source_sha256: str
) -> bool:
    """Older receipts carry the source digest only on their delivery row."""
    data = row.receipt
    return (
        bool(merge_sha)
        and data.get("status") == "merged"
        and data.get("merge_sha") == merge_sha
        and row.source_sha256 == source_sha256
        and data.get("source_sha256", row.source_sha256) == source_sha256
    )


async def task_bundle_under_lock(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> BuildBundle:
    """Read a predecessor without committing and releasing the delivery lock."""
    obj = await session.scalar(
        select(ArtifactObject)
        .join(Artifact, Artifact.id == ArtifactObject.artifact_id)
        .where(
            Artifact.id == artifact_id,
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == version_id,
            Artifact.kind == "task_build_candidate",
            ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
        )
        .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
        .limit(1)
    )
    if obj is None:
        raise ConflictError("Task predecessor is outside the current version.")
    return TaskBuildReader.schema.model_validate_json(
        await ArtifactEvidenceService.read_verified(storage, obj)
    )


async def _require_merged_predecessor(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    task: TaskBuildExecution,
    completed: set[str],
    *,
    candidate: BuildBundle | None = None,
) -> None:
    """Bind the delivery base to a merged receipt through the saved task history."""
    anchor = task.delivery_base_artifact_id
    task_parent = anchor or task.previous_artifact_id
    if not task_parent:
        raise ConflictError("Task delivery predecessor is missing.")
    visited = {str(artifact_id)}
    unchanged_sources: set[str] = set()
    crossed_failed_review = False
    while task_parent and task_parent not in visited:
        visited.add(task_parent)
        parent_id = UUID(task_parent)
        previous = await task_bundle_under_lock(
            session, system_id, version_id, parent_id, storage
        )
        preceding_task = previous.task_execution
        if preceding_task is None:
            raise ConflictError("The preceding task has not merged.")
        receipt = await session.scalar(
            select(GitHubDelivery)
            .join(GitHubConnection, GitHubConnection.id == GitHubDelivery.connection_id)
            .where(
                GitHubDelivery.system_id == system_id,
                GitHubDelivery.artifact_id == parent_id,
                GitHubConnection.system_id == system_id,
                GitHubConnection.repository_id == GitHubDelivery.repository_id,
                GitHubConnection.base_branch == "development",
                GitHubConnection.status == "connected",
            )
        )
        if receipt is not None and receipt.receipt.get("status") == "merged":
            if (
                not _matches_merged_source(
                    receipt, task.base_sha, files_hash(previous.project.files)
                )
                or set(preceding_task.completed_task_ids) | {preceding_task.task_id}
                != completed
                or unchanged_sources - {receipt.source_sha256}
                or (anchor or crossed_failed_review)
                and (
                    receipt.receipt.get("base_branch") != "development"
                    or receipt.receipt.get("tests_gate_passed") is not True
                    or receipt.receipt.get("tests_gate_source_sha256")
                    != receipt.source_sha256
                )
                or anchor
                and (
                    task.mode != "revision"
                    or candidate is None
                    or previous.inputs != candidate.inputs
                    or previous.status != "checks_passed"
                    or not previous.checks[-1].passed
                    or previous.checks[-1].project_sha256 != receipt.source_sha256
                    or previous.checks[-1].verification_sha256
                    != files_hash(previous.verification.files)
                    or set(previous.checks[-1].executed_test_ids or ())
                    != set(preceding_task.active_test_ids)
                    & {case.test_id for case in previous.verification.cases}
                )
            ):
                raise ConflictError(
                    "Preceding tasks must merge before the next task is delivered."
                )
            return
        if anchor:
            raise ConflictError(
                "The recorded development base has no matching merged task receipt."
            )
        # A saved failure adds an artifact to history without advancing the Git
        # head. Its independent sibling still needs the last actual merge below.
        if (
            receipt is None
            and task.mode == preceding_task.mode == "implementation"
            and previous.status == "checks_failed"
            and preceding_task.task_id not in completed
            and preceding_task.completed_task_ids == task.completed_task_ids
            and preceding_task.base_sha == task.base_sha
        ):
            task_parent = preceding_task.previous_artifact_id
            continue
        if preceding_task.task_id != task.task_id:
            source = files_hash(previous.project.files)
            if (
                task.mode != "revision"
                or preceding_task.mode != "revision"
                or preceding_task.base_sha != task.base_sha
                or set(preceding_task.completed_task_ids) != completed
                or not previous.checks
                or (
                    previous.status == "checks_failed"
                    and (
                        receipt is not None
                        or not preceding_task.revision_baseline_sha256
                        or previous.checks[-1].verification_sha256
                        != files_hash(previous.verification.files)
                        or set(previous.checks[-1].executed_test_ids or ())
                        != {case.test_id for case in previous.verification.cases}
                    )
                )
                or not previous.checks[-1].passed
                or previous.checks[-1].project_sha256 != source
            ):
                raise ConflictError("The preceding task has not merged.")
            # A review may fail after the native checks pass on already-merged
            # bytes. The matching Git receipt below alone proves that source.
            unchanged_sources.add(source)
            if previous.status == "checks_failed":
                crossed_failed_review = True
        task_parent = preceding_task.previous_artifact_id
    raise ConflictError("Task predecessor chain is incomplete.")


async def qualified_task_build(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    artifact_id: UUID,
    storage: ArtifactStorage,
    *,
    write: bool = True,
) -> BuildBundle:
    """Allow automatic task delivery only within an approved, unchanged Build scope."""
    bundle = await TaskBuildReader.bundle(
        session, principal, system_id, artifact_id, storage
    )
    scope = await access(session, principal, system_id, write=write)
    version_id = scope.system.working_version_id
    await session.commit()
    await SystemVersionLockService.lock_exact(session, system_id, version_id)
    scope = await access(session, principal, system_id, write=write, lock=True)
    await session.refresh(scope.system)
    from core.v1.services.lifecycle.decision_records import latest_artifact

    latest = await latest_artifact(
        session, system_id, version_id, "task_build_candidate"
    )
    task = bundle.task_execution
    check = bundle.checks[-1]
    if (
        scope.system.working_version_id != version_id
        or scope.system.current_stage != LifecycleStage.BUILD
        or latest is None
        or latest.id != artifact_id
        or task is None
        or bundle.status != "checks_passed"
        or not check.passed
        or check.project_sha256 != files_hash(bundle.project.files)
        or check.verification_sha256 != files_hash(bundle.verification.files)
        or set(check.executed_test_ids or [])
        != set(task.active_test_ids) & {c.test_id for c in bundle.verification.cases}
        or not bundle.reviews
        or bundle.reviews[-1].project_sha256 != check.project_sha256
        or bundle.reviews[-1].assessment.verdict != "ready"
        or any(
            f.severity in {"medium", "high"}
            for f in bundle.reviews[-1].assessment.findings
        )
        or any(not e.detected for e in bundle.verification_experiments)
    ):
        raise ConflictError("Only the latest fully checked task may be delivered.")
    execution = await session.scalar(
        select(Execution).where(
            Execution.system_id == system_id,
            Execution.output_artifact_id == artifact_id,
        )
    )
    if execution is None:
        raise ConflictError("Task execution identity is missing.")
    fingerprint = await ArtifactEvidenceService.current_fingerprint(
        session,
        system_id,
        version_id,
        UUID(execution.thread_id),
        "requirement_baseline",
        deliverable_inputs("task_build_candidate"),
    )
    if task.mode == "revision" and task.revision_fingerprint != execution.input_hash:
        raise ConflictError("Task revision feedback differs from its execution.")
    if fingerprint != execution.input_hash:
        raise ConflictError("Task inputs changed; regenerate and retest.")
    _, plan_obj = await approved_input(
        session, system_id, version_id, "implementation_plan"
    )
    raw = await ArtifactEvidenceService.read_verified(storage, plan_obj)
    plan = PlanningBundle.model_validate_json(raw)
    _, baseline_obj = await approved_input(
        session, system_id, version_id, "test_case_baseline"
    )
    baseline = (
        await ArtifactEvidenceService.read_verified(storage, baseline_obj)
    ).decode("utf-8")
    post_deployment = set(post_deployment_cases(baseline))
    if post_deployment:
        recorded = [
            case for case in bundle.deferred_cases if case.test_id in post_deployment
        ]
        if recorded != deferred_acceptance_cases(baseline, post_deployment):
            raise ConflictError("Task evidence omits approved post-deployment checks.")
    tasks = {t.task_id: t for t in plan.plan.tasks}
    approved = tasks.get(task.task_id)
    completed = set(task.completed_task_ids)
    if (
        approved is None
        or set(approved.requirement_ids) != set(task.requirement_ids)
        or not completed <= tasks.keys()
        or (task.task_id in completed and task.mode != "revision")
        or (task.mode == "revision" and completed != tasks.keys())
        or not set(approved.depends_on) <= completed
        or {t.task_id for t in bundle.project.tasks} != completed | {task.task_id}
        or set(task.active_test_ids)
        != {
            case
            for t in plan.plan.tasks
            if t.task_id in completed | {task.task_id}
            for case in t.test_ids
            if case not in post_deployment
        }
    ):
        raise ConflictError("Task execution differs from the approved task graph.")
    if completed:
        await _require_merged_predecessor(
            session,
            system_id,
            version_id,
            artifact_id,
            storage,
            task,
            completed,
            candidate=bundle,
        )
    return bundle


async def merged_revision_history(
    session: AsyncSession,
    system_id: UUID,
    version_id: UUID,
    bound: GitHubConnection,
    approved: BuildBundle,
    storage: ArtifactStorage,
) -> tuple[BuildBundle, list[TaskBuildResult]]:
    """Restore checked task PRs merged after the last complete approved Build."""
    anchor = approved.task_results[-1]
    if (
        anchor.status != "merged"
        or not anchor.merge_sha
        or anchor.merge_sha == bound.base_sha
    ):
        return approved, []
    if (
        bound.base_branch != "development"
        or bound.repository_id not in bound.authorized_repository_ids
    ):
        raise ConflictError("The approved development destination has changed.")
    cursor = bound.base_sha
    seen = set()
    additions = []
    latest = None
    while cursor != anchor.merge_sha:
        if not cursor or cursor in seen:
            raise ConflictError(
                "Development is outside the approved task delivery chain."
            )
        seen.add(cursor)
        rows = (
            await session.scalars(
                select(GitHubDelivery)
                .join(Artifact, Artifact.id == GitHubDelivery.artifact_id)
                .where(
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "task_build_candidate",
                    GitHubDelivery.system_id == system_id,
                    GitHubDelivery.connection_id == bound.id,
                    GitHubDelivery.repository_id == bound.repository_id,
                    GitHubDelivery.receipt["merge_sha"].as_string() == cursor,
                )
            )
        ).all()
        if len(rows) != 1:
            raise ConflictError(
                "The current development head needs a verified task delivery receipt."
            )
        row = rows[0]
        data = row.receipt
        bundle = await task_bundle_under_lock(
            session, system_id, version_id, row.artifact_id, storage
        )
        execution, check = bundle.task_execution, bundle.checks[-1]
        digest = files_hash(bundle.project.files)
        if (
            bundle.inputs != approved.inputs
            or bundle.status != "checks_passed"
            or not execution
            or execution.mode != "revision"
            or set(execution.completed_task_ids)
            != {t.task_id for t in approved.project.tasks}
            or not check.passed
            or check.project_sha256 != digest
            or check.verification_sha256 != files_hash(bundle.verification.files)
            or not _matches_merged_source(row, cursor, digest)
            or data.get("base_branch") != bound.base_branch
            or data.get("base_sha") != execution.base_sha
            or data.get("tests_gate_passed") is not True
            or data.get("tests_gate_source_sha256") != digest
            or "source_sha256" not in data
        ):
            raise ConflictError(
                "The delivery receipt does not match the approved source and checks."
            )
        original = next(
            (t for t in approved.task_results if t.task_id == execution.task_id), None
        )
        if original is None:
            raise ConflictError(
                "The development receipt refers to a task outside the approved plan."
            )
        additions.append(
            original.model_copy(
                update={
                    "artifact_id": str(row.artifact_id),
                    "source_sha256": digest,
                    "status": "merged",
                    "merge_sha": cursor,
                    "pull_request_url": data.get("pull_request_url"),
                }
            )
        )
        if latest is None:
            latest = bundle
        cursor = data.get("base_sha")
    assert latest is not None
    return latest, list(reversed(additions))


async def aggregate_task_receipts(
    session: AsyncSession, system_id: UUID, repository_id: int, bundle: BuildBundle
) -> dict:
    """Use actual task receipts for final handover without publishing a combined PR."""
    receipts = []
    ids = []
    artifact_ids = [UUID(item.artifact_id) for item in bundle.task_results]
    deliveries = {}
    if artifact_ids:
        for row in await session.scalars(
            select(GitHubDelivery).where(
                GitHubDelivery.system_id == system_id,
                GitHubDelivery.artifact_id.in_(artifact_ids),
                GitHubDelivery.repository_id == repository_id,
            )
        ):
            deliveries.setdefault(row.artifact_id, row)
    for item in bundle.task_results:
        row = deliveries.get(UUID(item.artifact_id))
        if (
            row is None
            or item.status != "merged"
            or not _matches_merged_source(row, item.merge_sha, item.source_sha256)
        ):
            raise ConflictError("A task delivery receipt is missing or mismatched.")
        if receipts and row.receipt.get("base_sha") != receipts[-1].get("merge_sha"):
            raise ConflictError(
                "Task deliveries are not a continuous development chain."
            )
        receipts.append(delivery_receipt(row.receipt))
        ids.append(item.task_id)
    if len(bundle.task_results) != len(
        {item.artifact_id for item in bundle.task_results}
    ) or set(ids) != {task.task_id for task in bundle.project.tasks}:
        raise ConflictError("Final delivery requires every implemented task receipt.")
    if not receipts or receipts[-1].get("source_sha256") != files_hash(
        bundle.project.files
    ):
        raise ConflictError("Final source differs from the last tested task delivery.")
    last = receipts[-1]
    return {
        **last,
        "delivery_mode": "taskwise",
        "task_receipts": receipts,
        "tests_gate_passed": all(
            x.get("tests_gate_passed") is True
            and x.get("source_sha256") is not None
            and x.get("tests_gate_source_sha256") == x.get("source_sha256")
            for x in receipts
        ),
        "source_policy_passed": all(
            x.get("source_policy_passed") is True for x in receipts
        ),
        "other_refs_unchanged": all(
            x.get("other_refs_unchanged") is True for x in receipts
        ),
    }
