"""Execute approved feature tasks in dependency order.

Persist real checks before delivery and resume only matching source and feedback.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from time import perf_counter
from typing import Literal
from uuid import UUID
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.build_config import BuildConfig
from config.v1.github_config import GitHubConfig
from config.v1.metiq_config import gemini_config
from core.v1.integrations.github.client import GitHubClient
from core.v1.services.agents.runtime.contracts import AIProvider, AIResult, AISource
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.recovery import blocked_dependants
from core.v1.services.agents.runtime.recovery import progress as repair_progress
from core.v1.services.agents.runtime.transitions import current_step
from core.v1.services.build.checkpoint import retire_workspace
from core.v1.services.build.drafting import can_repair_saved_verification, draft_build
from core.v1.services.build.parallel_tasks import IndependentTasks
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    RevisionReviewScope,
    TaskBuildResult,
)
from core.v1.services.build.structured_generation import reported_total
from core.v1.services.build.task_handoff import retire_task_handoff
from core.v1.services.build.task_revision import (
    retains_reviewed_qa,
    reviewed_head_qa,
    revision_baseline_digest,
    revision_draft_seed,
    revision_selection,
)
from core.v1.services.build.task_scope import (
    PreparedCodingContract,
    RequestedSourceChange,
    TaskBuildScope,
    coding_contract,
)
from core.v1.services.build.validation import (
    TaskInputBlocked,
    files_hash,
    input_manifest,
    open_build_decisions,
    previous_build,
    source_contract,
    task_is_runnable,
)
from core.v1.services.build.verification_strength import surviving_controls
from core.v1.services.github.delivery import deliver_build, delivery_status
from core.v1.services.github.source_snapshot import (
    bound_source,
    require_development_head,
)
from core.v1.services.github.task_delivery import merged_revision_history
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
from core.v1.services.planning.schemas import ImplementationTask, PlanningBundle
from core.v1.storage.artifact_storage import ArtifactStorage, StoredArtifactObject
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.requirements import RequirementsArtifactResponse
from model.database.v1 import ArtifactObject, GitHubConnection
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import ArtifactClassification, ArtifactStorageStatus
from utils.v1.errors import (
    BuildChecksFailedError,
    BuildDecisionRequired,
    ConflictError,
    DomainError,
    ProviderUnavailableError,
)


def _task_hold(error: BaseException) -> bool:
    """Continue independent work around a task-owned approval or input conflict."""
    if isinstance(error, ExceptionGroup):
        return all(_task_hold(item) for item in error.exceptions)
    return isinstance(error, BuildDecisionRequired | TaskInputBlocked)


def _task_response_error(error: BaseException) -> bool:
    """Recognize local validation failures, including parallel review partitions."""
    if isinstance(error, ExceptionGroup):
        return all(_task_response_error(item) for item in error.exceptions)
    return isinstance(error, ProviderUnavailableError) and error.error_code in {
        "provider_invalid_response",
        "provider_output_truncated",
    }


@dataclass(slots=True)
class _TaskArtifactCache:
    """Keep one candidate per Build run while its stored identity still matches."""

    head: tuple[UUID, StoredArtifactObject, str, BuildBundle] | None = None

    async def read(
        self, artifact_id: UUID, obj: ArtifactObject, storage: ArtifactStorage
    ) -> tuple[str, BuildBundle]:
        """Read and verify a candidate once for each stored identity."""
        stored = StoredArtifactObject(
            container_name=obj.container_name,
            object_key=obj.object_key,
            blob_version_id=obj.blob_version_id,
            checksum_sha256=obj.checksum_sha256,
            content_type=obj.content_type,
            size_bytes=obj.size_bytes,
        )
        if (
            obj.storage_status == ArtifactStorageStatus.AVAILABLE
            and self.head is not None
            and self.head[:2] == (artifact_id, stored)
        ):
            return self.head[2], self.head[3]
        content = (await ArtifactEvidenceService.read_verified(storage, obj)).decode()
        bundle = BuildBundle.model_validate_json(content)
        self.head = (artifact_id, stored, content, bundle)
        return content, bundle

    def remember_saved(
        self,
        artifact_id: UUID,
        stored: StoredArtifactObject,
        content: str,
        bundle: BuildBundle,
    ) -> None:
        """Remember the bytes from a committed save when its receipt matches."""
        data = content.encode("utf-8")
        if (
            len(data) == stored.size_bytes <= DEFAULT_MAX_ARTIFACT_SIZE_BYTES
            and hashlib.sha256(data).hexdigest() == stored.checksum_sha256
        ):
            self.head = (artifact_id, stored, content, bundle)
        else:
            self.head = None


async def task_prior(
    session: AsyncSession,
    system_id: UUID,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
    cache: _TaskArtifactCache,
) -> tuple[PriorEvidence | None, BuildBundle | None]:
    """Load the actual latest task artifact for optimistic persistence and recovery."""
    row = await latest_artifact_object(
        session, system_id, evidence.system_version_id, "task_build_candidate"
    )
    if row is None:
        cache.head = None
        return None, None
    artifact, obj = row
    content, bundle = await cache.read(artifact.id, obj, storage)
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
    *,
    cache: _TaskArtifactCache,
) -> RequirementsArtifactResponse:
    """Persist checked or failed task evidence before any remote mutation."""
    task = result.output.task_execution
    assert task is not None
    try:
        content = result.output.model_dump_json()
        staged = await GeneratedArtifactService.stage_json(
            storage, content, session=session, handle=handle
        )
    except BaseException:
        await fail_staging(session, handle)
        raise
    response = await ArtifactPersistence.persist(
        session,
        principal,
        system_id,
        conversation_id,
        evidence,
        RenderedDeliverable(
            markdown=content,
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
    cache.remember_saved(
        response.artifact_id, staged.stored_object, content, result.output
    )
    return response


async def _load_task_history(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    evidence: ApprovedEvidence,
    storage: ArtifactStorage,
    revision_head: str | None = None,
    *,
    cache: _TaskArtifactCache,
) -> tuple[
    PriorEvidence | None,
    dict[str, tuple[UUID, BuildBundle]],
    list[tuple[UUID, BuildBundle]],
]:
    """Reconstruct the latest task per ID from the exact approved artifact chain."""
    from core.v1.services.github.task_delivery import TaskBuildReader

    prior, cursor = await task_prior(session, system_id, evidence, storage, cache)
    if prior is None:
        return None, {}, []
    cursor_id = prior.artifact_id
    records: dict[str, tuple[UUID, BuildBundle]] = {}
    at_head = []
    visited: set[UUID] = set()
    manifest = input_manifest(evidence)
    while cursor is not None and (execution := cursor.task_execution) is not None:
        if cursor_id in visited:
            raise ConflictError("Task artifact history contains a cycle.")
        visited.add(cursor_id)
        records.setdefault(execution.task_id, (cursor_id, cursor))
        if revision_head and execution.base_sha == revision_head:
            if execution.revision_baseline_sha256 and cursor.checks[-1].passed:
                at_head.append((cursor_id, cursor))
        else:
            revision_head = None
        parent = execution.previous_artifact_id
        if parent is None:
            break
        cursor_id = UUID(parent)
        cursor = await TaskBuildReader.bundle(
            session, principal, system_id, cursor_id, storage
        )
        if cursor.inputs != manifest:
            raise ConflictError(
                "Task predecessor belongs to a different approved baseline."
            )
    return prior, records, at_head


async def _checkpoint_task(task_id: str, artifact_id: UUID) -> None:
    """Keep durable task receipts separate from speculative source changes."""
    step = current_step.get()
    if step and (budget := getattr(step.context, "budget", None)):
        await budget.checkpoint(task_id, str(artifact_id))


def _blocked_build(
    scheduled: list[ImplementationTask],
    deferred: dict[str, tuple[int, DomainError]],
    delivered: list[str],
    previous_id: str | None,
    *,
    dependencies: dict[str, list[str]] | None = None,
) -> DomainError:
    """Report an exhausted dependency frontier without approving a reduced build."""
    failure = next(
        (e for _, e in deferred.values() if isinstance(e, BuildDecisionRequired)),
        next(iter(deferred.values()))[1],
    )
    graph = dependencies or {task.task_id: task.depends_on for task in scheduled}
    pending = {task.task_id for task in scheduled} - set(delivered)
    dependants = pending.intersection(blocked_dependants(graph, set(deferred)))
    failure.build_gaps = {
        "outcome": "blocked",
        "checked_tasks": list(delivered),
        "failed_tasks": sorted(deferred),
        "blocked_tasks": sorted(dependants),
        "last_checked_artifact_id": previous_id if delivered else None,
    }
    return failure


def _failed_statements(check: BuildCheck) -> dict[str, tuple[str, int]]:
    """Read exact test call sites from complete isolated pytest evidence."""
    if (
        check.purpose != "baseline"
        or check.acceptance_boundary != "isolated_http"
        or check.exit_code != 1
        or check.timed_out
        or check.errors
        or check.skipped
        or not check.executed_test_ids
        or check.tests_run < len(check.executed_test_ids)
        or check.failures != len(check.failed_test_names)
    ):
        return {}
    sites = {}
    for path, raw in check.test_reports.items():
        if not path.startswith("acceptance/"):
            continue
        for case in fromstring(raw).iter("testcase"):
            for failure in case.findall("failure"):
                name = case.get("name", "")
                match = re.fullmatch(
                    r"([\w./-]+\.py):([1-9]\d{0,6}): in (test_\w+)",
                    (failure.text or "").partition("\n")[0],
                )
                if not match or match[3] != name or name in sites:
                    return {}
                sites[name] = (match[1], int(match[2]))
    return sites if sites.keys() == set(check.failed_test_names) else {}


def _passed_assertion(source: str, name: str, first: int, later: int) -> bool:
    """Only a later statement in the same straight-line test block counts."""
    if first >= later:
        return False
    functions = [
        node
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    ]
    if len(functions) != 1:
        return False
    body = functions[0].body
    while True:
        prior = next(
            (s for s in body if s.lineno <= first <= (s.end_lineno or s.lineno)), None
        )
        if isinstance(prior, (ast.With, ast.AsyncWith, ast.Try)):
            body = prior.body
            continue
        return (
            isinstance(prior, ast.Assert)
            and prior.lineno == first
            and any(stmt.lineno == later for stmt in body)
        )


def _same_cases_advanced(bundle: BuildBundle) -> bool:
    """Require proof that every unchanged failing case passed its old assertion."""
    before, after = bundle.checks[-2:]
    if (
        not before.runtime_sha256
        or not before.executor_sha256
        or before.image_id != after.image_id
        or before.runtime_id != after.runtime_id
        or before.runtime_sha256 != after.runtime_sha256
        or before.executor_sha256 != after.executor_sha256
        or before.executed_test_ids != after.executed_test_ids
    ):
        return False
    try:
        old, new = _failed_statements(before), _failed_statements(after)
        if not old or old.keys() != new.keys():
            return False
        executed = {
            case.test_name
            for case in bundle.verification.cases
            if case.test_id in (after.executed_test_ids or ())
        }
        if not old.keys() <= executed:
            return False
        files = bundle.verification.files
        sources = {file.path: file.content for file in files}
        return files_hash(files) == after.verification_sha256 and all(
            path == new[name][0]
            and _passed_assertion(sources.get(path, ""), name, line, new[name][1])
            for name, (path, line) in old.items()
        )
    except ParseError, DefusedXmlException, SyntaxError, ValueError, RecursionError:
        return False


def _can_retry_source_failure(bundle: BuildBundle) -> bool:
    """Retry an application defect revealed by changed source or reviewed tests."""
    if len(bundle.checks) < 2:
        return False
    before, after = bundle.checks[-2:]
    if (
        before.verification_sha256 == after.verification_sha256
        and before.failed_test_names
    ):
        progress = repair_progress(
            set(before.failed_test_names), set(after.failed_test_names)
        )
        # Missing assertions and new failures invalidate apparent progress.
        if (
            not after.failed_test_names
            or progress == "regressed"
            or after.tests_run < before.tests_run
            or after.skipped > before.skipped
            or after.errors > before.errors
            or set(before.executed_test_ids or ()) - set(after.executed_test_ids or ())
            or (progress == "stalled" and not _same_cases_advanced(bundle))
        ):
            return False
    return (
        not bundle.checks[-1].passed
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


def saved_build_failure(
    task_id: str | None, artifact_id: UUID, bundle: BuildBundle, settings: BuildConfig
) -> BuildChecksFailedError:
    """Identify a source-bound repair and stable evidence for worker backoff."""
    failure = BuildChecksFailedError(
        "Build is paused for technical review. Your work is saved.",
        task_id=task_id,
        artifact_id=str(artifact_id),
    )
    check = bundle.checks[-1]
    if (
        bundle.status != "checks_failed"
        or check.purpose != "baseline"
        or check.project_sha256 != files_hash(bundle.project.files)
        or check.verification_sha256 != files_hash(bundle.verification.files)
    ):
        return failure
    diagnosis = bundle.diagnoses[-1] if bundle.diagnoses else None
    if not check.passed and diagnosis and diagnosis.category == "transient":
        # Recheck a temporary runner failure on the same isolated source. This
        # consumes no application edit and remains eligible when edits are disabled.
        category = "transient"
        targets = {check.runtime_id}
    elif check.timed_out or not settings.AIAE_BUILD_REPAIRS:
        return failure
    elif can_repair_saved_verification(bundle, settings):
        category = "verification"
        targets = set(check.failed_test_names) | set(
            bundle.diagnoses[-1].affected_paths
        )
    elif (
        settings.AIAE_BUILD_VERIFICATION_PROBES
        and settings.AIAE_BUILD_QA_REPAIR_ENABLED
        and settings.AIAE_BUILD_QA_REPAIR_LIMIT
        and (controls := surviving_controls(bundle))
    ):
        category = "verification_control"
        targets = {key for item in controls for key in item.expected_test_ids}
    elif check.passed:
        review = bundle.reviews[-1] if bundle.reviews else None
        if (
            review is None
            or review.project_sha256 != check.project_sha256
            or review.attempt != check.attempt
            or review.assessment.verdict != "needs_attention"
        ):
            return failure
        category = "review"
        targets = (
            {
                item["criterion_id"]
                for item in review.correction_checks
                if item.get("status") == "open"
                and isinstance(item.get("criterion_id"), str)
            }
            | {
                item.outcome_id
                for item in review.assessment.outcome_checks
                if item.status != "supported"
            }
            | {
                item.path
                for item in review.assessment.findings
                if item.severity in {"high", "medium"}
            }
        )
    else:
        if diagnosis is None or diagnosis.category != "application":
            return failure
        category = diagnosis.category
        targets = set(check.failed_test_names) | set(diagnosis.affected_paths)
    if not targets:
        return failure
    # Exclude provider wording, attempt and artifact IDs so replay or a new
    # description cannot bypass backoff for the same defect.
    repair_key = hashlib.sha256(
        json.dumps([task_id, category, sorted(targets)]).encode()
    ).hexdigest()
    candidate_key = hashlib.sha256(
        f"{task_id}:{check.project_sha256}:{check.verification_sha256}".encode()
    ).hexdigest()
    failure.repair_key = repair_key
    failure.candidate_key = candidate_key
    return failure


def _first_review_repair(bundle: BuildBundle, failure: BuildChecksFailedError) -> bool:
    """Allow one bound review repair when tests passed after earlier failures."""
    # saved_build_failure validates the hashes, attempt, enabled repair policy
    # and actionable targets. A repeated review stays subject to worker backoff.
    return (
        failure.repair_key is not None
        and bundle.checks[-1].passed
        and len(bundle.reviews) == 1
        and bundle.reviews[0].assessment.verdict == "needs_attention"
        and any(
            check.purpose == "baseline" and not check.passed
            for check in bundle.checks[:-1]
        )
    )


def _reviewed_revision(bundle: BuildBundle, scope: RevisionReviewScope) -> bool:
    """Require assigned results on the current checked source before delivery."""
    check = bundle.checks[-1]
    if (
        not check.passed
        or check.project_sha256 != files_hash(bundle.project.files)
        or check.verification_sha256 != files_hash(bundle.verification.files)
    ):
        return False
    if not scope.owners:
        return True
    return bool(
        bundle.reviews
        and bundle.reviews[-1].assessment.verdict == "ready"
        and bundle.reviews[-1].assessment.outcome_checks
        and not any(
            item.severity in {"medium", "high"}
            for item in bundle.reviews[-1].assessment.findings
        )
        and bundle.reviews[-1].project_sha256 == check.project_sha256
        and bundle.reviews[-1].attempt == check.attempt
        and bundle.reviews[-1].revision_contract_sha256
        == scope.receipt_identity(check.verification_sha256)
        and scope.covers(bundle.reviews[-1].correction_checks)
    )


@asynccontextmanager
async def _active_executions(
    session: AsyncSession,
) -> AsyncIterator[dict[str, ExecutionHandle]]:
    """Close unpublished sibling receipts after their workers have stopped."""
    handles: dict[str, ExecutionHandle] = {}
    try:
        yield handles
    finally:
        for handle in handles.values():
            await ExecutionService.fail(
                session,
                handle,
                error_code="execution_blocked",
                result_summary="Build stopped before this task could be integrated.",
            )


def _approved_task_plan(evidence: ApprovedEvidence) -> PlanningBundle:
    """Require unambiguous task ownership before scheduling or revising work."""
    plan, _ = source_contract(
        evidence, open_build_decisions(evidence), active_task_ids=set()
    )
    if len({task.task_id for task in plan.plan.tasks}) != len(plan.plan.tasks):
        raise ConflictError("Approved task IDs must be unique.")
    return plan


def _prepare_next_contract(
    bundle: BuildBundle, successor: ImplementationTask
) -> PreparedCodingContract | None:
    """Precompute only the approved case context, without touching Git or the DB."""
    execution = bundle.task_execution
    if not execution:
        return None
    suite = bundle.verification
    active = (set(execution.active_test_ids) | set(successor.test_ids)) & {
        case.test_id for case in suite.cases
    }
    try:
        return PreparedCodingContract(
            PreparedCodingContract.digest(suite),
            frozenset(active),
            coding_contract(suite, active),
        )
    except ValueError, SyntaxError, RecursionError, KeyError:
        # The normal generation path will validate the actual merged inputs.
        return None


def _replacement_seed(
    previous: BuildBundle | None,
    records: dict[str, tuple[UUID, BuildBundle]],
    base_sha: str,
) -> BuildBundle | None:
    """Reuse the newest replacement built against the exact approved commit."""
    for candidate in (previous, *(item[1] for item in reversed(records.values()))):
        if candidate is None:
            continue
        baseline = candidate.repository_baseline
        if (
            baseline
            and baseline.get("mode") == "approved_replacement"
            and baseline.get("base_sha") == base_sha
        ):
            return candidate
    return None


def _report_replacement(
    bundle: BuildBundle,
    tasks: list[ImplementationTask],
    progress: ProgressReporter | None,
) -> None:
    """Mark all planned tasks complete only after replacement checks pass."""
    if bundle.status != "checks_passed":
        return
    for planned in tasks:
        report_progress(
            progress,
            stage="build",
            step="task_completed",
            message=planned.task_id + ": verified in the complete replacement",
            status="completed",
            task_id=planned.task_id,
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
    agent_run_id: UUID | None = None,
) -> AIResult[BuildBundle] | None:
    """Integrate checked tasks and resume independent work around failed checks."""
    started = perf_counter()
    import httpx

    plan = _approved_task_plan(evidence)
    git_settings = GitHubConfig()
    bound = await session.scalar(
        select(GitHubConnection).where(
            GitHubConnection.system_id == system_id,
            GitHubConnection.status == "connected",
        )
    )
    if bound is not None and system_id in settings.AIAE_BUILD_LOCAL_SYSTEM_IDS:
        raise ConflictError("Local-only builds require a disconnected repository.")
    use_git = git_settings.GITHUB_AUTO_DELIVERY and bound is not None
    if settings.requires_delivery(system_id) and not use_git:
        raise ConflictError(
            "Task-wise PR delivery requires a connected development repository "
            "and GITHUB_AUTO_DELIVERY=true. For explicit Git-free evaluation set "
            "AIAE_BUILD_TASK_DELIVERY_REQUIRED=false."
        )
    artifact_cache = _TaskArtifactCache()
    prior, records, head_attempts = await _load_task_history(
        session,
        principal,
        system_id,
        evidence,
        storage,
        bound.base_sha if use_git and evidence.review_messages else None,
        cache=artifact_cache,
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
        seed = _replacement_seed(full_prior, records, bound.base_sha)
        result = await draft_build(
            provider,
            evidence,
            settings,
            progress,
            replacement_base_sha=bound.base_sha,
            replacement_seed=seed,
        )
        _report_replacement(result.output, plan.plan.tasks, progress)
        return result
    revision_history = records
    rejected_sha = None
    source_changes = {}
    if full_prior and evidence.review_messages and full_prior.task_results:
        revision = True
        routing = await revision_selection(
            provider, evidence, full_prior, plan, settings.AIAE_BUILD_ROOT
        )
        if routing is None:
            return None
        selection, catalog = routing
        catalog_sha = catalog.digest()
        owners = {
            cid: target.task_id
            for target in selection.targets
            for cid in target.correction_ids
        }
        owners.update(dict.fromkeys(selection.integrated_correction_ids))
        rejected_sha = files_hash(full_prior.project.files)
        source_changes = {
            target.task_id: RequestedSourceChange(rejected_sha, target.feedback_quote)
            for target in selection.targets
            if target.kind == "application_source"
        }
        scheduled = [
            task for task in plan.plan.tasks if task.task_id in selection.task_ids
        ]
        report_progress(
            progress,
            stage="build",
            step="task_revision_scope",
            message="Selected tasks for revision: " + ", ".join(selection.task_ids),
            revision_task_ids=selection.task_ids,
        )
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

    async def start_tasks(tasks: list[ImplementationTask]) -> None:
        """Record every sibling before dispatch, using the controller session only."""
        fresh = [t for t in tasks if t.task_id not in handles]
        if not fresh:
            return
        handles.update(
            await ExecutionService.start_tasks(
                session,
                system_id=system_id,
                system_version_id=evidence.system_version_id,
                run_type="task_build_candidate",
                agent_key="build_agent",
                task_ids=[t.task_id for t in fresh],
                input_hash=evidence.fingerprint,
                thread_id=str(conversation_id),
                model_name=gemini_config.GEMINI_BUILD_MODEL
                or gemini_config.GEMINI_MODEL,
                prompt_version="build-v13-tools-taskwise",
                correlation_id=correlation_id,
            )
        )
        for task in fresh:
            report_progress(
                progress,
                stage="build",
                step="task_implementation",
                message=task.task_id + ": " + task.title,
                task_id=task.task_id,
            )

    bundles, delivered = [], []
    prepared_contract = None
    retried: set[str] = set()
    failed_artifacts: set[str] = set()
    deferred: dict[str, tuple[int, DomainError]] = {}
    previous_id = str(prior.artifact_id) if prior else None
    async with (
        httpx.AsyncClient(timeout=git_settings.GITHUB_HTTP_TIMEOUT_SECONDS) as http,
        _active_executions(session) as handles,
        IndependentTasks(
            settings.AIAE_BUILD_PARALLEL_TASKS
            or gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
            draft_build,
            plan=scheduled,
        ) as independent,
    ):
        client = GitHubClient(git_settings, http)
        restored_head = None
        head_qa = None
        if revision and use_git and previous and summaries:
            previous, merged = await merged_revision_history(
                session, system_id, evidence.system_version_id, bound, previous, storage
            )
            if merged:
                restored_head = merged[-1].merge_sha
                await require_development_head(client, bound, restored_head)
                summaries.extend(merged)
            anchor = summaries[-1]
            if (
                head_attempts
                and anchor.status == "merged"
                and anchor.merge_sha == bound.base_sha
                and anchor.source_sha256 == files_hash(previous.project.files)
            ):
                head_qa = reviewed_head_qa(
                    evidence,
                    bound,
                    previous,
                    anchor.artifact_id,
                    head_attempts,
                    initial_baseline_id=str(evidence.prior.artifact_id)
                    if not merged and evidence.prior
                    else None,
                )
                if head_qa and not restored_head:
                    await require_development_head(client, bound, anchor.merge_sha)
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
                task_id=scheduled[0].task_id if len(scheduled) == 1 else None,
                message="Reading the pinned development source before making changes",
            )
            baseline_files = tuple(await bound_source(client, bound))
        task_deps = {task.task_id: task.depends_on for task in plan.plan.tasks}
        while len(delivered) < len(scheduled):
            # On a revision, completed includes earlier approved versions. An
            # unanswered decision on a revised dependency still blocks its callers.
            decisions = {
                key for key, (_, cause) in deferred.items() if _task_hold(cause)
            }
            held = blocked_dependants(task_deps, decisions) if decisions else set()
            runnable = [
                task
                for task in scheduled
                if task.task_id not in delivered
                and task.task_id not in held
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
                ready = independent.next_ready(available, provider)
            if ready is None and deferred:
                ready = next(
                    (
                        task
                        for task in runnable
                        if task.task_id in deferred
                        and task.task_id not in decisions
                        and deferred[task.task_id][0] < len(delivered)
                    ),
                    None,
                )
                if ready is None:
                    raise _blocked_build(
                        scheduled,
                        deferred,
                        delivered,
                        previous_id,
                        dependencies=task_deps,
                    )
                del deferred[ready.task_id]
            if ready is None:
                blocked = {
                    task.task_id: (
                        len(delivered),
                        ConflictError(
                            f"{task.task_id} is blocked in the approved plan. "
                            + " ".join(task.blockers or task.open_decisions)
                        ),
                    )
                    for task in scheduled
                    if task.task_id not in delivered and not task_is_runnable(task)
                }
                if blocked:
                    raise _blocked_build(
                        scheduled,
                        blocked,
                        delivered,
                        previous_id,
                        dependencies=task_deps,
                    )
                raise ConflictError("No dependency-ready approved task is available.")
            if bound is not None:
                await session.refresh(bound)
            if (restored_head or head_qa) and bound.base_sha != summaries[-1].merge_sha:
                raise ConflictError("Development changed during the Build revision.")
            existing = records.get(ready.task_id)
            source_change = source_changes.get(ready.task_id)
            revision_review = (
                RevisionReviewScope(
                    catalog_sha256=catalog_sha,
                    owners=owners,
                    pending_task_ids=[
                        t.task_id
                        for t in scheduled
                        if t.task_id != ready.task_id and t.task_id not in delivered
                    ],
                )
                if revision
                else None
            )
            protect_source = source_change is not None or any(
                key in source_changes for key in delivered
            )
            expected_qa = head_qa[1] if head_qa and not delivered else previous
            stale_pass = (
                existing is not None
                and existing[1].status == "checks_passed"
                and (
                    (
                        restored_head
                        and previous
                        and existing[1].task_execution.base_sha != bound.base_sha
                        and files_hash(existing[1].project.files)
                        != files_hash(previous.project.files)
                    )
                    or (
                        head_qa
                        and expected_qa
                        and not retains_reviewed_qa(existing[1], expected_qa)
                    )
                    or (
                        protect_source
                        and files_hash(existing[1].project.files) == rejected_sha
                    )
                    or (
                        revision_review
                        and (
                            existing[1].task_execution.revision_review
                            != revision_review
                            or not _reviewed_revision(existing[1], revision_review)
                        )
                    )
                )
            )
            if existing and existing[1].status == "checks_passed" and not stale_pass:
                artifact_id, bundle = existing
                retire_task: asyncio.Task[None] | None = None
                assert bundle.task_execution is not None
                if bundle.task_execution.completed_task_ids != completed:
                    raise ConflictError(
                        "Saved task differs from the current dependency chain."
                    )
            else:
                prior, latest = await task_prior(
                    session, system_id, evidence, storage, artifact_cache
                )
                # Each retry owns its saved candidate. The last delivered bundle
                # remains the common ancestor for integrating sibling changes.
                saved_retries = {
                    key: candidate
                    for key, (_, candidate) in records.items()
                    if candidate.status == "checks_failed"
                    and (metadata := candidate.task_execution) is not None
                    and metadata.completed_task_ids == completed
                    and (bound is None or metadata.base_sha == bound.base_sha)
                }
                baseline_digest = None
                seed = None
                if revision and evidence.prior and previous:
                    ancestor = (
                        previous_id
                        if delivered
                        else summaries[-1].artifact_id
                        if restored_head
                        else str(evidence.prior.artifact_id)
                    )
                    assert ancestor is not None
                    baseline_digest = revision_baseline_digest(
                        evidence,
                        previous,
                        ancestor,
                        bound if use_git else None,
                        ready.task_id,
                    )
                    if ready.task_id in saved_retries:
                        # A same-feedback legacy retry may continue as before; its
                        # original branch and integrated baseline remain unknown.
                        metadata = saved_retries[ready.task_id].task_execution
                        assert metadata is not None
                        if (
                            metadata.revision_baseline_sha256 is None
                            and not restored_head
                        ):
                            baseline_digest = None
                        elif metadata.revision_baseline_sha256 != baseline_digest:
                            del saved_retries[ready.task_id]
                    if existing is None:
                        record = revision_history.get(ready.task_id)
                        unpublished = False
                        if (
                            use_git
                            and record
                            and record[1].status == "checks_passed"
                            and (
                                record[1].project.files != previous.project.files
                                and record[1].task_execution.revision_baseline_sha256
                                == baseline_digest
                            )
                        ):
                            receipt = await delivery_status(
                                session, principal, system_id, record[0]
                            )
                            unpublished = receipt.get("status") == "not_started"
                        seed = revision_draft_seed(
                            record,
                            baseline_digest,
                            evidence.fingerprint,
                            ready.task_id,
                            previous,
                            unpublished=unpublished,
                        )
                rationale = selection.rationale if revision else None
                if revision_review and catalog.criteria:
                    assigned = [
                        item.obligation
                        for item in catalog.criteria
                        if owners[item.criterion_id] == ready.task_id
                    ]
                    if assigned:
                        rationale += (
                            "\nCorrections assigned to this task:\n"
                            + "\n".join(assigned)
                        )
                qa_seed = (
                    existing
                    if (
                        stale_pass
                        and previous is not None
                        and existing[1].project.files == previous.project.files
                        and (
                            not head_qa
                            or (
                                expected_qa
                                and retains_reviewed_qa(existing[1], expected_qa)
                            )
                        )
                    )
                    else None
                )
                if (
                    head_qa
                    and not delivered
                    and (
                        not qa_seed
                        or qa_seed[1].verification == head_qa[1].verification
                    )
                ):
                    qa_seed = head_qa
                scope = TaskBuildScope(
                    task=ready,
                    prepared_contract=prepared_contract,
                    completed_task_ids=tuple(completed),
                    previous=previous,
                    previous_artifact_id=str(prior.artifact_id)
                    if latest and prior
                    else previous_id,
                    base_sha=bound.base_sha if bound is not None else None,
                    revision_fingerprint=evidence.fingerprint if revision else None,
                    revision_rationale=rationale,
                    requested_source_change=source_change,
                    revision_review=revision_review,
                    revision_baseline_sha256=baseline_digest,
                    revision_seed=seed,
                    requalify_integrated_source=bool(
                        (restored_head or head_qa) and (not delivered or stale_pass)
                    ),
                    agent_run_id=agent_run_id,
                    verification_seed=qa_seed[1] if qa_seed else None,
                    verification_seed_artifact_id=str(qa_seed[0]) if qa_seed else None,
                    delivery_base_artifact_id=summaries[-1].artifact_id
                    if revision
                    and use_git
                    and summaries
                    and previous
                    and summaries[-1].status == "merged"
                    and summaries[-1].merge_sha == bound.base_sha
                    and summaries[-1].source_sha256
                    == files_hash(previous.project.files)
                    else None,
                    baseline_files=baseline_files if not completed else (),
                    delivered_artifact_id=previous_id
                    if delivered and not revision
                    else None,
                )
                # Only fresh work on a common verified baseline can change order.
                # Receipt replay, corrections and saved retries retain their owner.
                eligible = (
                    []
                    if revision or stale_pass
                    else [
                        t
                        for t in runnable
                        if (t.task_id not in records or t.task_id in saved_retries)
                        and t.task_id not in deferred
                    ]
                )
                if ready in eligible:
                    await independent.launch(
                        eligible,
                        scope,
                        provider,
                        evidence,
                        settings,
                        progress,
                        saved_retries=saved_retries,
                        before_start=start_tasks,
                    )
                    if ready.task_id not in records:
                        ready = await independent.first_finished(
                            ready, [t for t in eligible if t.task_id not in records]
                        )
                        scope = replace(scope, task=ready)
                if ready.task_id not in handles:
                    await start_tasks([ready])
                handle = handles.pop(ready.task_id)
                try:
                    result = await independent.consume(
                        scope,
                        provider,
                        evidence,
                        settings,
                        progress,
                        retry=saved_retries.get(ready.task_id),
                        prior_is_failed_sibling=scope.previous_artifact_id
                        in failed_artifacts,
                    )
                    if (
                        protect_source
                        and result.output.status == "checks_passed"
                        and files_hash(result.output.project.files) == rejected_sha
                    ):
                        raise BuildChecksFailedError(
                            "Source correction left the rejected application unchanged."
                        )
                    if (
                        revision_review
                        and result.output.status == "checks_passed"
                        and not _reviewed_revision(result.output, revision_review)
                    ):
                        raise BuildChecksFailedError(
                            "The revision is missing its assigned correction review.",
                            task_id=ready.task_id,
                            repair_key=hashlib.sha256(
                                f"{ready.task_id}:{revision_review.catalog_sha256}:review".encode()
                            ).hexdigest(),
                            candidate_key=hashlib.sha256(
                                f"{ready.task_id}:{files_hash(result.output.project.files)}:{files_hash(result.output.verification.files)}".encode()
                            ).hexdigest(),
                        )
                except BaseException as error:
                    if not _task_hold(error) and (
                        revision or not _task_response_error(error)
                    ):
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
                        message="Waiting for a decision. Continuing independent tasks."
                        if isinstance(failure_reason, BuildDecisionRequired)
                        else "Review saved. Checking for other ready tasks.",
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
                    cache=artifact_cache,
                )
                artifact_id, bundle = response.artifact_id, result.output
                retire_task = await _retire_now_or_later(
                    settings.AIAE_BUILD_ROOT, bundle, use_git=use_git
                )
            try:
                if bundle.status != "checks_passed" or not bundle.checks[-1].passed:
                    failed_artifacts.add(str(artifact_id))
                    failure = saved_build_failure(
                        ready.task_id, artifact_id, bundle, settings
                    )
                    review_repair = not revision and _first_review_repair(
                        bundle, failure
                    )
                    if ready.task_id not in retried and (
                        review_repair
                        or (failure.repair_key and _can_retry_source_failure(bundle))
                    ):
                        retried.add(ready.task_id)
                        records[ready.task_id] = (artifact_id, bundle)
                        report_progress(
                            progress,
                            stage="build",
                            step="task_retry",
                            message="Addressing the first source review findings"
                            if review_repair
                            else "Applying the saved failure diagnosis",
                            task_id=ready.task_id,
                        )
                        continue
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
                    await require_development_head(
                        client, bound, last_delivery.merge_sha
                    )
                    delivered.append(ready.task_id)
                    await _checkpoint_task(ready.task_id, artifact_id)
                    bundles.append(bundle)
                    previous, previous_id = bundle, str(artifact_id)
                    report_progress(
                        progress,
                        stage="build",
                        step="task_completed",
                        message=ready.task_id
                        + ": verified on the already merged source",
                        status="completed",
                        task_id=ready.task_id,
                    )
                    continue
                receipt = {"status": "not_requested"}
                delivery: Literal["merged", "not_requested"] = "not_requested"
                already_delivered = False
                prepared_contract = None
                if use_git:
                    receipt = await delivery_status(
                        session, principal, system_id, artifact_id
                    )
                    already_delivered = receipt.get("status") == "merged"
                    if not already_delivered:
                        report_progress(
                            progress,
                            stage="build",
                            step="task_delivery",
                            message="Delivering checked source to development",
                            task_id=ready.task_id,
                        )
                        delivery_job = deliver_build(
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
                        successor = (
                            next(
                                (
                                    t
                                    for t in scheduled
                                    if ready.task_id in t.depends_on
                                    and set(t.depends_on) <= {*completed, ready.task_id}
                                    and t.task_id not in records
                                    and task_is_runnable(t)
                                ),
                                None,
                            )
                            if not revision
                            else None
                        )
                        if successor is None:
                            receipt = await delivery_job
                        else:
                            receipt, prepared_contract = await asyncio.gather(
                                delivery_job,
                                asyncio.to_thread(
                                    _prepare_next_contract, bundle, successor
                                ),
                            )
                    if receipt.get("status") != "merged":
                        raise ConflictError(
                            ready.task_id + " passed checks but its PR did not merge; "
                            "later tasks remain pending. " + receipt.get("message", "")
                        )
                    delivery = "merged"
            finally:
                await _drain_retire(retire_task)
            delivered.append(ready.task_id)
            await _checkpoint_task(ready.task_id, artifact_id)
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
                message=(
                    ready.task_id + ": resumed from the saved merge"
                    if already_delivered
                    else ready.task_id + ": tested and merged into development"
                    if use_git
                    else ready.task_id + ": tested; Git delivery not requested"
                ),
                status="completed",
                task_id=ready.task_id,
            )
    assert previous is not None
    return _task_series_result(previous, summaries, bundles, started)


def _start_retire_task(
    build_root: Path, bundle: BuildBundle, *, use_git: bool
) -> asyncio.Task[None] | None:
    """Retire handoff and workspace sequentially; overlap with passed Git delivery."""

    def _retire() -> None:
        """Retire task handoff metadata before removing the build workspace."""
        retire_task_handoff(build_root, bundle)
        retire_workspace(build_root, bundle)

    if use_git and bundle.status == "checks_passed" and bundle.checks[-1].passed:
        return asyncio.create_task(asyncio.to_thread(_retire))
    return None


async def _retire_now_or_later(
    build_root: Path, bundle: BuildBundle, *, use_git: bool
) -> asyncio.Task[None] | None:
    """Start background retirement on passed Git deliveries, else retire inline."""
    task = _start_retire_task(build_root, bundle, use_git=use_git)
    if task is None:
        await asyncio.to_thread(retire_task_handoff, build_root, bundle)
        await asyncio.to_thread(retire_workspace, build_root, bundle)
    return task


async def _drain_retire(task: asyncio.Task[None] | None) -> None:
    """Wait for an in-flight workspace retirement task to complete."""
    if task is not None:
        await task


def _task_series_result(
    previous: BuildBundle,
    summaries: list[TaskBuildResult],
    bundles: list[BuildBundle],
    started: float,
) -> AIResult[BuildBundle]:
    """Confirm final acceptance coverage and combine per-task results and usage."""
    native = {case.test_id for case in previous.verification.cases}
    if set(previous.checks[-1].executed_test_ids or []) != native:
        raise ConflictError(
            "Final task did not execute the complete native acceptance baseline."
        )
    timings: dict[str, int] = {}
    for bundle in bundles:
        for key, value in bundle.stage_timings_ms.items():
            timings[key] = timings.get(key, 0) + value
    elapsed_ms = int((perf_counter() - started) * 1000)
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
            "invocation_latency_ms": elapsed_ms,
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
        input_token_count=reported_total(
            call.input_tokens for call in final.model_requests
        ),
        output_token_count=reported_total(
            call.output_tokens for call in final.model_requests
        ),
        cached_input_token_count=reported_total(
            call.cached_input_tokens for call in final.model_requests
        ),
        latency_ms=elapsed_ms,
        response_hash=hashlib.sha256(final.model_dump_json().encode()).hexdigest(),
    )
