"""Generate, execute and repair a whole application from approved evidence.

The model writes project-specific code and tests. Tests are independently reviewed
before execution. Independent scaffolding may start from the reviewed public
contract. No draft is applied until the first task's reviewed cases are available.
"""

import asyncio
import hashlib
import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack, suppress
from dataclasses import replace
from functools import partial
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import BaseModel

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.concurrency import gather_ordered, run_independent
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    build_source_references,
    extends_reviewed_qa,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
)
from core.v1.services.build.coding_agent import (
    CodingStalled,
    code_with_tools,
    coding_activity,
    rejected_edit_feedback,
    stalled_turns,
)
from core.v1.services.build.coding_journal import CodingJournal
from core.v1.services.build.coding_memory import integrated_memory
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.container_process import _disk_io
from core.v1.services.build.diagnosis import (
    browser_locator_gaps,
    diagnose_failure,
    reject_repeated_source_failure,
    repeated_verification_failure,
    source_gate_failure,
)
from core.v1.services.build.editing import (
    ProjectRepair,
    apply_repair,
    repair_diagnosed_source,
    repair_project,
)
from core.v1.services.build.formatting import (
    FormatAhead,
    FormatterSession,
    format_project,
)
from core.v1.services.build.incremental_checks import affected_cases
from core.v1.services.build.model_generation import (
    BuildProvider,
    check_verification,
    generate_checked,
    review_candidate,
    review_feedback,
    visual_review_sources,
)
from core.v1.services.build.native_contract import (
    acceptance_durations,
    executed_acceptance_names,
    profile_hash,
)
from core.v1.services.build.outcome_review import link_task_edits
from core.v1.services.build.profile_runner import parallel_acceptance
from core.v1.services.build.prompt_context import (
    pack_build_sources,
    prototype_context,
    repair_context,
    source_gate_context,
    stable_build_prefix,
    verification_context,
)
from core.v1.services.build.python_layout import normalize_python_layout
from core.v1.services.build.readiness import assess_readiness, readiness_basis
from core.v1.services.build.request_scope import (
    POLICY,
    check_binding,
    checkpoint_policy,
    targeted_requests,
)
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_seeds import (
    attach_runtime_seeds,
    host_preserved_file,
    project_runtime_seeds,
    prompt_project,
    runtime_seeds,
)
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    same_runtime,
    select_runtime,
)
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    BuildReview,
    DeferredAcceptanceCase,
    ProjectFile,
    ReadinessAssessment,
    RevisionReviewScope,
    TaskBuildExecution,
    TaskImplementation,
    VerificationExperiment,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.structured_generation import reported_total
from core.v1.services.build.task_handoff import TaskSourceHandoff
from core.v1.services.build.task_scope import (
    RequestedSourceChange,
    TaskBuildScope,
    coding_api_operations,
    coding_contract,
    coding_task,
    complex_implementation,
    missing_route_declarations,
    missing_task_operations,
    regression_case_index,
)
from core.v1.services.build.validation import (
    deferred_acceptance_cases,
    executor_identity,
    files_hash,
    generation_policy_identity,
    input_manifest,
    open_build_decisions,
    previous_build,
    reuse_approved_preview,
    source_contract,
    task_is_runnable,
    validate_project,
    validate_suite,
)
from core.v1.services.build.verification_generation import (
    build_capacity,
    draft_verification,
    read_reviewed_suite,
    verification_checkpoint,
    verification_policy,
)
from core.v1.services.build.verification_integrity import validate_case_links
from core.v1.services.build.verification_revision import (
    FixtureCorrectionRequired,
    VerificationRepairDeclined,
    check_inherited_fixtures,
    inherited_test_diagnosis,
    related_click_files,
    revise_verification,
)
from core.v1.services.build.verification_strength import (
    assess_verification,
    control_diagnosis,
    reconcile_developer_example,
    strengthen_developer_test,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.case_baseline import (
    case_sections,
    post_deployment_cases,
)
from core.v1.services.telemetry.observations import record_build_reuse
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.atomic_files import write_bytes_atomic
from utils.v1.errors import (
    BuildChecksFailedError,
    ProviderUnavailableError,
    SavedBuildRepairError,
)


class _UnchangedRevisionSource(ValueError):
    """Identify a repair that still contains exactly the rejected product files."""


def _source_ref_saver(source_reference: Path, resume_path: Path) -> Callable[[], None]:
    """Persist the source reference file at most once per build attempt."""
    saved = False

    def save_once() -> None:
        """Write the source reference mirror once per build attempt."""
        nonlocal saved
        if not saved:
            save_source_reference(source_reference, resume_path)
            saved = True

    return save_once


def _recover_build_attempt(
    request: AIRequest,
    profile: BuildRuntimeProfile | None,
    settings: BuildConfig,
    image_id: str,
    previous: BuildBundle | None,
    source_reference: Path | None,
    reviewed_qa: tuple[VerificationSuite, list[VerificationRevision]] | None,
    active_case_ids: set[str] | None,
    agent_run_id: UUID | None = None,
) -> tuple[Path, BuildCheckpoint | None, str]:
    """Find the exact checkpoint before trying compatible historical identities."""
    executor_sha = executor_identity()
    settings_instruction = (
        request.system_instruction
        + load_agent_prompt(AgentPromptName.BUILD_REPAIR)
        + load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS)
        + load_agent_prompt(AgentPromptName.BUILD_REVIEW)
        + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY)
        + load_agent_prompt(AgentPromptName.BUILD_CODING_TOOLS)
        + str(settings.AIAE_BUILD_AGENT_ENABLED)
        + (POLICY if targeted_requests.get() else "")
    )
    resume_root = settings.AIAE_BUILD_ROOT / "resume"

    def checkpoint_path(suffix: str, *, build_recovery: bool = True) -> Path:
        """Recreate a checkpoint identity using the original instruction bytes."""
        if agent_run_id is not None:
            suffix = f"{agent_run_id}/{suffix}"
        return verification_checkpoint(
            replace(request, system_instruction=settings_instruction + suffix),
            profile,
            resume_root,
            image_id,
            for_build_recovery=build_recovery,
        )

    # Bind all request, frozen QA and executor inputs. A change confined to
    # the downstream correction reviewer cannot invalidate prior native work.
    pending_review_sha = checkpoint_path(
        executor_sha + generation_policy_identity(before_correction_review=True),
        build_recovery=False,
    ).stem

    def pending_review_matches(state: BuildCheckpoint) -> bool:
        """Keep raw execution only when the current assessment has yet to run."""
        if (
            state.pending_review_sha256 != pending_review_sha
            or state.phase != "assessment"
            or state.requires_fresh_check
            or state.project is None
            or state.verification is None
            or not state.checks
            or reviewed_qa is None
            or state.verification != reviewed_qa[0]
            or state.verification_revisions != reviewed_qa[1]
        ):
            return False
        check = state.checks[-1]
        cases = (
            {case.test_id for case in state.verification.cases}
            if active_case_ids is None
            else active_case_ids
        )
        return (
            check.passed
            and check.project_sha256 == files_hash(state.project.files)
            and check.verification_sha256 == files_hash(state.verification.files)
            and check.executor_sha256 == executor_sha
            and check.image_id == image_id
            and check.runtime_sha256 == (profile_hash(profile) if profile else None)
            and check.executed_test_ids == sorted(cases)
            and state.verification_policy_sha256
            == verification_policy(request, state.verification, profile)
            and not any(review.attempt == check.attempt for review in state.reviews)
        )

    resume_path = checkpoint_path(executor_sha)
    previous_executor = previous.checks[-1].executor_sha256 if previous else None
    previous_path = None
    if previous_executor and previous_executor != executor_sha and agent_run_id is None:
        previous_path = checkpoint_path(previous_executor)
    state = recover_checkpoint(
        resume_path,
        previous_path,
        source_reference,
        reviewed_qa=reviewed_qa,
        current_qa_policy=lambda suite: verification_policy(request, suite, profile),
        pending_review_matches=pending_review_matches,
        source_command_id=agent_run_id,
    )
    if state is not None:
        return resume_path, state, pending_review_sha

    # Before budgets were removed from the identity, the configured limits or the
    # previous defaults were included immediately before the executor hash.
    configured = (settings.AIAE_BUILD_AGENT_TURNS, settings.AIAE_BUILD_AGENT_SECONDS)
    for turns, seconds in dict.fromkeys((configured, (16, 600))):
        legacy_path = checkpoint_path(str(turns) + str(seconds) + executor_sha)
        state = recover_checkpoint(legacy_path, None, source_command_id=agent_run_id)
        if state is not None:
            save_snapshot(resume_path, state)
            legacy_path.unlink(missing_ok=True)
            return resume_path, state, pending_review_sha
    return resume_path, None, pending_review_sha


def _saved_application_diagnosis(
    previous: BuildBundle | None, check: BuildCheck | None
) -> BuildDiagnosis | None:
    """Only a failed baseline process can support a saved application repair."""
    if not previous or not previous.diagnoses or check is None:
        return None
    diagnosis = previous.diagnoses[-1]
    if (
        diagnosis.category == "application"
        and check.purpose == "baseline"
        and check.exit_code > 0
        and not check.timed_out
    ):
        return diagnosis
    return None


def _pending_review(
    state: BuildCheckpoint,
    verification: VerificationSuite,
    previous: BuildBundle | None,
) -> BuildReview | None:
    """Only act on independent findings for the exact passing source and tests."""
    if not state.project or not state.checks or state.requires_fresh_check:
        return None
    reviews = state.reviews or (previous.reviews if previous else [])
    if not reviews:
        return None
    review, check = reviews[-1], state.checks[-1]
    if (
        check.passed
        and check.attempt == review.attempt
        and review.project_sha256
        == check.project_sha256
        == files_hash(state.project.files)
        and check.verification_sha256 == files_hash(verification.files)
        and review.assessment.verdict == "needs_attention"
        and review.assessment.model_dump_json() in state.feedback
    ):
        return review
    return None


def _review_patch_fits(project: BuildProject) -> bool:
    """Use paged tools for large repositories, excluding host-managed assets."""
    return (
        sum(len(f.content) for f in project.files if not host_preserved_file(f))
        <= 200_000
    )


def _verification_pause_reason(
    revisions: list[VerificationRevision],
    task_id: str,
    settings: BuildConfig,
    affected_paths: list[str],
) -> str | None:
    """Cap total verification revisions per task attempt across shifting failures."""
    if settings.AIAE_BUILD_QA_REPAIR_ENABLED and settings.AIAE_BUILD_QA_REPAIR_LIMIT:
        cap = settings.AIAE_BUILD_QA_REPAIR_LIMIT
        if sum(1 for row in revisions if row.task_id == task_id) >= cap:
            return f"reached task verification revision cap ({cap})."
    return verification_repair_pause(revisions, task_id, settings, affected_paths)


def _review_edit_paths(
    project: BuildProject, review: BuildReview, protected: frozenset[str]
) -> set[str]:
    """Keep all named fixes together when a material finding requires a repair."""
    findings = review.assessment.findings
    if not any(f.severity in {"high", "medium"} for f in findings):
        return set()
    paths = {f.path for f in findings}
    selected = {
        f.path: len(f.content)
        for f in project.files
        if f.path in paths and f.path not in protected and not host_preserved_file(f)
    }
    if selected.keys() != paths or sum(selected.values()) > 200_000:
        return set()
    return paths


def _local_review_paths(
    project: BuildProject, review: BuildReview, protected: frozenset[str]
) -> set[str]:
    """Prefer existing-file edits when the review fully identifies their scope."""
    paths = _review_edit_paths(project, review, protected)
    if (
        not paths
        or review.correction_checks
        or any(
            row.status != "supported" and row.path not in paths
            for row in review.assessment.outcome_checks
        )
    ):
        return set()
    # Exact edits cannot create a module or change another file. A reviewer
    # may cite the source of a defect and name its destination only in prose.
    # Fall back to the normal project patch without granting any new paths.
    for finding in review.assessment.findings:
        recommendation = getattr(finding, "recommendation", "")
        if re.search(
            r"\b(?:new|separate|another) (?:file|module|service|component)\b",
            recommendation,
            re.I,
        ):
            return set()
        for path in re.findall(r"[\w.-]+(?:/[\w.-]+)+\.\w+\b", recommendation):
            if path.removeprefix("./") not in paths:
                return set()
    return paths


def _review_patch_feedback(review: BuildReview) -> str:
    """Keep every open outcome and finding without replaying accepted citations."""
    assessment = review.assessment
    pending = assessment.model_copy(
        update={
            "outcome_checks": [
                row for row in assessment.outcome_checks if row.status != "supported"
            ]
        }
    )
    return render_prompt(
        "build/drafting_messages",
        "repair_review_findings",
        findings=pending.model_dump_json(exclude_none=True),
    )


async def _prepare_review_patch(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    review: BuildReview,
    allowed_tasks: dict[str, set[str]],
    protected_paths: frozenset[str],
) -> BuildProject | None:
    """Stage a local patch on the frozen snapshot while verification runs."""
    if (
        review.attempt != -1
        or review.assessment.verdict != "needs_attention"
        or review.project_sha256 != files_hash(project.files)
    ):
        return None
    paths = _local_review_paths(project, review, protected_paths)
    if not paths:
        return None
    request = replace(
        _adaptive_repair_request(request),
        messages=(
            *request.messages,
            AIMessage(role="user", text=_review_patch_feedback(review)),
        ),
    )
    try:
        return await repair_diagnosed_source(
            provider,
            request,
            project,
            paths,
            # The caller validates the complete formatted product before use.
            lambda _: None,
            allowed_tasks=allowed_tasks,
            protected_paths=protected_paths,
        )
    except ProviderUnavailableError, ValueError:
        # A rejected proposal leaves the normal checked repair path intact.
        return None


def _focused_paths(
    state: BuildCheckpoint, verification: VerificationSuite, protected: frozenset[str]
) -> set[str]:
    """Patch a concrete application failure only against the exact checked bytes."""
    if not state.project or not state.diagnoses or not state.checks:
        return set()
    check, diagnosis = state.checks[-1], state.diagnoses[-1]
    paths = set(diagnosis.affected_paths)
    if (
        diagnosis.category != "application"
        or diagnosis.model_dump_json() not in state.feedback
        or check.purpose != "baseline"
        or check.timed_out
        or check.exit_code <= 0
        or check.project_sha256 != files_hash(state.project.files)
        or check.verification_sha256 != files_hash(verification.files)
        or not (source_gate_failure(check) or check.failed_test_names)
        or not paths <= {f.path for f in state.project.files} - protected
    ):
        return set()
    return paths


def _failed_repair_cases(
    check: BuildCheck, verification: VerificationSuite
) -> set[str] | None:
    """Narrow a checked edit only when every failure maps to a frozen case."""
    names = {name.partition("[")[0] for name in check.failed_test_names}
    if (
        not names
        or check.timed_out
        or check.errors
        or check.failures != len(check.failed_test_names)
        or check.verification_sha256 != files_hash(verification.files)
    ):
        return None
    matched = [case for case in verification.cases if case.test_name in names]
    if len(matched) != len(names) or {case.test_name for case in matched} != names:
        return None
    return {case.test_id for case in matched}


def _reusable_build_check(
    previous: BuildBundle | None,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile | None,
    image_id: str,
    active_case_ids: set[str] | None,
    *,
    passing_revision: bool = False,
) -> BuildCheck | None:
    """Reuse evidence only for the exact source, QA scope, runtime, and executor."""
    expected_status = "checks_passed" if passing_revision else "checks_failed"
    if previous is None or previous.status != expected_status:
        return None
    check = previous.checks[-1]
    if passing_revision and not check.passed:
        return None
    if (
        check.project_sha256 == files_hash(previous.project.files)
        and check.verification_sha256 == files_hash(verification.files)
        and check.image_id == image_id
        and check.executor_sha256 == executor_identity()
        and (
            active_case_ids is None
            or check.executed_test_ids == sorted(active_case_ids)
            or (
                not passing_revision
                and previous.task_execution is not None
                and set(previous.task_execution.active_test_ids) == active_case_ids
                and _saved_application_diagnosis(previous, check) is not None
            )
        )
        and check.runtime_sha256 == (profile_hash(profile) if profile else None)
    ):
        return check
    return None


def _review_retry_feedback(
    previous: BuildBundle | None, check: BuildCheck | None
) -> str:
    """Resume an exact checked candidate with its unresolved source review."""
    if (
        previous is None
        or previous.status != "checks_failed"
        or check is None
        or not check.passed
        or not previous.reviews
    ):
        return ""
    review = previous.reviews[-1]
    if (
        review.attempt != check.attempt
        or review.project_sha256 != check.project_sha256
        or review.assessment.verdict == "ready"
    ):
        return ""
    return (
        "The saved candidate passed native checks. Address the independent review.\n"
        + review.assessment.model_dump_json()
    )


def _acceptance_history(
    state: BuildCheckpoint, task_scope: TaskBuildScope | None
) -> dict[str, float]:
    """Carry predecessor timings through failed checks that never reached QA."""
    durations = {}
    if task_scope and task_scope.previous:
        for check in task_scope.previous.checks:
            durations.update(acceptance_durations(check.test_reports))
    for check in state.checks:
        durations.update(acceptance_durations(check.test_reports))
    return durations


async def _run_build_checks(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    verification: VerificationSuite,
    workspace: Path,
    active_case_ids: set[str] | None,
    report: Callable[[str, str], None],
    *,
    task_scope: TaskBuildScope | None = None,
    source_review: Callable[[], Awaitable[tuple[BuildReview, bool]]] | None = None,
    case_durations: dict[str, float] | None = None,
) -> BuildReview | None:
    """Run the required regression once on each candidate, including repairs."""
    assert state.project is not None
    if _can_reuse_reviewed_execution(
        state, runner, verification, workspace, active_case_ids
    ):
        record_build_reuse("native_checks", test_execution=True)
        report(
            "checks", "Reusing the passing native run and reassessing its open review"
        )
        return None
    if state.native_receipt_origin:
        inherited = _prior_native_check(
            state, runner, verification, workspace, active_case_ids
        )
        state.native_receipt_origin = None
        if inherited is not None:
            record_build_reuse("native_checks", test_execution=True)
            report(
                "checks",
                "Reusing the measured test results for this source and test suite",
            )
            check, prior_review = inherited
            state.checks.append(check)
            state.reviews.append(prior_review)
            return None
    # An interrupted Docker attempt may already own its directory.
    indices = [
        int(p.name.removeprefix("attempt-"))
        for p in workspace.glob("attempt-*")
        if p.name.removeprefix("attempt-").isdigit()
    ]
    run_index = max([c.attempt for c in state.checks] + indices, default=-1) + 1
    priority_cases = ()
    fixture_batch = False
    developer_receipt = None
    prior = state.checks[-1] if state.checks else None
    if (
        runner.profile
        and runner.profile.id == "react-fastapi"
        and prior
        and prior.purpose == "baseline"
        and prior.failed_test_names
        and (
            prior.project_sha256 != files_hash(state.project.files)
            or prior.verification_sha256 != files_hash(verification.files)
        )
    ):
        # A revised file can affect other cases in the same module. Run the
        # failed names first and finish that group before asking for a fix.
        changed_files = set()
        if getattr(state, "verification_revisions", None):
            revision = state.verification_revisions[-1]
            if (
                revision.previous_sha256 == prior.verification_sha256
                and revision.revised_sha256 == files_hash(verification.files)
            ):
                changed_files.update(
                    path.removeprefix("verification/")
                    for path in revision.changed_paths
                )
        changed_text = [
            file.content for file in verification.files if file.path in changed_files
        ]
        active = [
            case
            for case in verification.cases
            if active_case_ids is None or case.test_id in active_case_ids
        ]
        failed = tuple(
            case.test_name
            for case in active
            if case.test_name in prior.failed_test_names
        )
        # A suite-only correction after several failures often leaves another
        # assertion open. Finish all failed cases and edited test modules first.
        # Shared helpers and ambiguous failures retain the broader task order.
        fixture_repair = (
            len(failed) == len(prior.failed_test_names) == prior.failures
            and not (prior.errors or prior.timed_out or prior.skipped)
            and prior.project_sha256 == files_hash(state.project.files)
            and bool(changed_files)
            and len(changed_text) == len(changed_files)
            and all(
                any(case.test_name in body for case in active) for body in changed_text
            )
        )
        fixture_batch = fixture_repair and len(active) >= 12 and len(failed) > 1
        # Developer evidence depends on unchanged application bytes, not on
        # the size of the priority batch. The runner still validates the
        # receipt and executes every selected acceptance case.
        if fixture_batch or (
            fixture_repair
            and len(failed) == 1
            and any(failed[0] in body for body in changed_text)
        ):
            developer_receipt = prior
        if (
            source_review
            and changed_text
            and prior.project_sha256 == files_hash(state.project.files)
            and (
                len(failed) > 1
                or any(
                    not any(name in body for body in changed_text) for name in failed
                )
            )
        ):
            # A fixture correction can leave an application defect even in
            # the same test module. Speculate only on a single local failure.
            # The ordinary post-pass review still gates approval.
            source_review = None
        priority_cases = failed + tuple(
            case.test_name
            for case in active
            if case.test_name not in failed
            and any(case.test_name in body for body in changed_text)
        )
    message = "Running application and acceptance tests in an isolated container"
    if priority_cases:
        message += ". Previously failed cases run first."
    if (
        runner.profile
        and runner.profile.id == "react-fastapi"
        and active_case_ids
        and task_scope
        and not fixture_batch
    ):
        affected = affected_cases(
            state.project,
            task_scope.previous.project if task_scope.previous else None,
            verification,
            set(task_scope.task.test_ids),
            active_case_ids,
        )
        if affected and not priority_cases:
            message += ". Checking this task and affected requirements first."
        # Keep known failures first, but let the verifier collect the whole
        # affected group before requesting another repair.
        priority_cases = tuple(dict.fromkeys((*priority_cases, *affected)))
    report("checks", message)
    args = (state.project, verification, workspace, run_index)
    if (
        case_durations is None
        and runner.profile
        and runner.profile.id == "react-fastapi"
        and active_case_ids
    ):
        case_durations = _acceptance_history(state, task_scope)
    pending = None

    def start_review() -> None:
        """Launch source review when independent verification starts."""
        nonlocal pending
        assert source_review is not None
        if pending is None:
            pending = asyncio.ensure_future(source_review())

    try:
        result = await runner.check(
            *args,
            **({"developer_receipt": developer_receipt} if developer_receipt else {}),
            **({"case_ids": active_case_ids} if active_case_ids is not None else {}),
            **({"priority_cases": priority_cases} if priority_cases else {}),
            **({"case_durations": case_durations} if case_durations else {}),
            **({"on_verification": start_review} if source_review else {}),
        )
        state.checks.append(result)
        await _disk_io(save_snapshot, workspace / f"check-{run_index}.json", result)
        if pending is None:
            return None
        if not result.passed and not pending.done():
            # A verifier failure invalidates approval. Never hold up diagnosis
            # waiting for a speculative request which has not finished.
            return None
        try:
            review, _ = await pending
        except ProviderUnavailableError:
            # The ordinary review remains mandatory after a passing check.
            return None
        return review
    finally:
        if pending is not None:
            # A failed verifier may exit after the review has already raised.
            # Retrieve that exception too, preserving the verifier's error.
            if not pending.done():
                pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


def _needs_native_captures(runner: DockerBuildRunner, project: BuildProject) -> bool:
    """Require the original capture pair on each viewport used for visual review."""
    return (
        runner.visual_review
        and runner.profile is not None
        and runner.profile.id in {"react-fastapi", "python-browser"}
        and any(file.path == "prototype.html" for file in project.files)
    )


def _matches_native_snapshot(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    suite: VerificationSuite,
    active_case_ids: set[str] | None,
) -> bool:
    """Match the passing source, suite, runtime and actual acceptance cases."""
    if state.requires_fresh_check or not state.checks:
        return False
    check = state.checks[-1]
    if (
        not check.passed
        or state.project is None
        or state.verification != suite
        or check.project_sha256 != files_hash(state.project.files)
        or check.verification_sha256 != files_hash(suite.files)
        or check.image_id != runner.image_id
        or check.executor_sha256 != executor_identity()
        or runner.profile is None
        or check.runtime_id != runner.profile.id
        or check.runtime_sha256 != profile_hash(runner.profile)
    ):
        return False
    selected = {
        case.test_id: case.test_name
        for case in suite.cases
        if active_case_ids is None or case.test_id in active_case_ids
    }
    return (
        bool(selected)
        and (active_case_ids is None or selected.keys() == active_case_ids)
        and check.executed_test_ids == sorted(selected)
        and set(selected.values()) == executed_acceptance_names(check.test_reports)
    )


def _can_reuse_reviewed_execution(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    suite: VerificationSuite,
    workspace: Path,
    active_case_ids: set[str] | None,
) -> bool:
    """Bind an unchanged review retry to its latest actual local native receipt."""
    if not state.checks or not state.reviews:
        return False
    check, review = state.checks[-1], state.reviews[-1]
    if (
        review.attempt != check.attempt
        or review.project_sha256 != check.project_sha256
        or review.assessment.verdict != "needs_attention"
        or not _matches_native_snapshot(state, runner, suite, active_case_ids)
    ):
        return False
    try:
        saved = BuildCheck.model_validate_json(
            (workspace / f"check-{check.attempt}.json").read_bytes()
        )
    except OSError, ValueError:
        return False
    if saved != check:
        return False
    if _needs_native_captures(runner, state.project):
        return bool(
            visual_review_sources(
                workspace / f"attempt-{check.attempt}" / "visual-review.json",
                check.project_sha256,
            )
        )
    return True


def _prior_native_check(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    suite: VerificationSuite,
    workspace: Path,
    active_case_ids: set[str] | None,
) -> tuple[BuildCheck, BuildReview] | None:
    """Stage the scope-selected test receipt and outstanding review findings."""
    origin = state.native_receipt_origin
    if (
        origin is None
        or state.requires_fresh_check
        or state.checks
        or any(
            review.attempt != -1
            or review.assessment.verdict != "needs_attention"
            or review.assessment.outcome_checks
            or review.correction_checks
            or review.evidence_sha256 is not None
            for review in state.reviews
        )
        or not state.project
        or state.verification != suite
    ):
        return None
    root = workspace.parent
    path = root / "resume" / origin.checkpoint_name
    try:
        if path.is_symlink():
            return None
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != origin.sha256:
            return None
        old = BuildCheckpoint.model_validate_json(raw)
        old_workspace = root / old.workspace_key
        if (
            old_workspace.is_symlink()
            or not old.checks
            or files_hash(state.project.files) != old.checks[-1].project_sha256
            or not state.verification_policy_sha256
            or state.verification_policy_sha256 != old.verification_policy_sha256
            or state.verification_revisions != old.verification_revisions
            or not _can_reuse_reviewed_execution(
                old, runner, suite, old_workspace, active_case_ids
            )
        ):
            return None
        check = old.checks[-1]
        capture = Path(f"attempt-{check.attempt}") / "visual-review.json"
        if _needs_native_captures(runner, state.project):
            captured = (old_workspace / capture).read_bytes()
            write_bytes_atomic(workspace / capture, captured)
            if not visual_review_sources(workspace / capture, check.project_sha256):
                return None
        save_snapshot(workspace / f"check-{check.attempt}.json", check)
        prior_review = old.reviews[-1]
        save_snapshot(workspace / f"review-{check.attempt}.json", prior_review)
        return check, prior_review
    except OSError, ValueError:
        return None


def _may_check_inherited(
    previous: BuildBundle | None,
    task: TaskBuildExecution | None,
    task_scope: TaskBuildScope | None,
    active_case_ids: set[str] | None,
) -> bool:
    """Check unchanged source first for newly added tests or a repaired test suite."""
    if (
        not previous
        or not previous.task_execution
        or not task
        or task.mode != "implementation"
    ):
        return False
    if (
        previous.status == "checks_passed"
        and previous.task_execution.task_id != task.task_id
        and active_case_ids
        and active_case_ids.difference(previous.checks[-1].executed_test_ids or ())
    ):
        return True
    return bool(
        task_scope
        and task_scope.failed_on_inherited_source
        and previous.diagnoses
        and previous.diagnoses[-1].category == "verification"
    )


def _unedited_feature_cases(
    state: BuildCheckpoint, previous: BuildBundle | None, added_cases: set[str]
) -> set[str] | None:
    """Preserve first-patch ownership until an edit or a check changes the scope."""
    if (
        added_cases
        and not state.checks
        and previous
        and state.project == previous.project
    ):
        return added_cases
    return None


def _inherited_implementation(
    task: TaskBuildExecution, review: BuildReview
) -> TaskImplementation:
    """Credit inherited source only for paths supported by this task's review."""
    paths = sorted(
        {
            item.path
            for item in review.assessment.outcome_checks
            if item.outcome_id.startswith(task.task_id + "-OUT-")
            and item.status == "supported"
            and item.path
        }
    )
    if not paths:
        raise ValueError("The new task requires citations from inherited source.")
    return TaskImplementation(
        task_id=task.task_id,
        requirement_ids=task.requirement_ids,
        paths=paths,
        explanation=(
            "Verified inherited source with expanded checks and independent review."
        ),
    )


def _task_instruction(
    task_scope: TaskBuildScope | None,
    task_metadata: TaskBuildExecution | None,
    full_plan: PlanningBundle,
) -> str:
    """Render the approved instruction for whole, incremental or correction builds."""
    if task_scope is None:
        return render_prompt("build/drafting_messages", "task_instruction")
    assert task_metadata is not None
    instruction = render_prompt(
        "build/drafting_messages",
        "task_instruction_2"
        if task_metadata.mode == "revision"
        else "task_instruction_3",
        task_id=task_metadata.task_id,
    )
    if task_metadata.mode == "revision":
        return instruction
    completed = {*task_metadata.completed_task_ids, task_metadata.task_id}
    ready = [
        task
        for task in full_plan.plan.tasks
        if task.task_id not in completed
        and task_is_runnable(task)
        and set(task.depends_on) <= completed
    ]
    if len(ready) < 2 or not any(task_metadata.task_id in t.depends_on for t in ready):
        return instruction
    # The coder sees only the cumulative plan. Expose the upcoming split
    # without including future requirements or authorizing premature work.
    return (
        instruction
        + "\n\n"
        + render_prompt("build/drafting_messages", "independent_successors")
    )


def can_repair_verification(
    revisions: list[VerificationRevision],
    task_id: str | None,
    settings: BuildConfig,
    affected_paths: list[str],
) -> bool:
    """Bound the work done on each diagnosed file during one worker cycle."""
    return (
        verification_repair_pause(revisions, task_id, settings, affected_paths) is None
    )


def verification_repair_pause(
    revisions: list[VerificationRevision],
    task_id: str | None,
    settings: BuildConfig,
    affected_paths: list[str],
) -> str | None:
    """Explain why the independently scoped fixture repair cannot run."""
    if (
        not settings.AIAE_BUILD_QA_REPAIR_ENABLED
        or not settings.AIAE_BUILD_QA_REPAIR_LIMIT
    ):
        return "Automatic acceptance-test repair is disabled."
    if not affected_paths:
        return "The diagnosis did not identify a test file for a safe correction."
    uses = Counter(
        path
        for row in revisions
        if task_id is None or row.task_id == task_id
        for path in {name.removeprefix("verification/") for name in row.changed_paths}
    )
    exhausted = [
        path
        for path in affected_paths
        if uses[path.removeprefix("verification/")]
        >= settings.AIAE_BUILD_QA_REPAIR_LIMIT
    ]
    if exhausted:
        return (
            "The automatic acceptance-test repair limit was reached for "
            + ", ".join(exhausted)
            + "."
        )
    return None


VERIFICATION_REPAIR_STALLED = (
    "The acceptance test reported the same failure after two corrections. "
    "AIAE saved the failing check and repair history."
)


def can_repair_saved_verification(bundle: BuildBundle, settings: BuildConfig) -> bool:
    """Reopen a scoped failure only on its saved application and frozen fixture."""
    if not bundle.diagnoses or bundle.status != "checks_failed":
        return False
    diagnosis = bundle.diagnoses[-1]
    paths = {p.removeprefix("verification/") for p in diagnosis.affected_paths}
    check = bundle.checks[-1]
    return (
        diagnosis.category == "verification"
        and bundle.blocking_reason != VERIFICATION_REPAIR_STALLED
        and can_repair_verification([], None, settings, diagnosis.affected_paths)
        and paths <= {file.path for file in bundle.verification.files}
        and check.purpose == "baseline"
        and not check.timed_out
        and check.project_sha256 == files_hash(bundle.project.files)
        and check.verification_sha256 == files_hash(bundle.verification.files)
        and (
            not check.passed
            or (bundle.blocking_reason or "").startswith("verification: ")
        )
    )


async def _reassess_declined_repair(
    provider: AIProvider,
    request: AIRequest,
    failed: BuildBundle,
    decline: VerificationRepairDeclined,
    report: Callable[[str, str], None],
) -> BuildDiagnosis:
    """Reconsider a real failure once. A dispute never authorizes another QA edit."""
    check = failed.checks[-1]
    if not check.passed:
        report("diagnosis", "Keeping the original test and rechecking the failure")
        note = AISource(
            artifact_id=uuid5(NAMESPACE_URL, decline.explanation),
            display_name="disputed-diagnosis.txt",
            category="declined_verification_repair",
            media_type="text/plain",
            content=decline.explanation,
            cacheable=False,
        )
        diagnosis = await diagnose_failure(
            provider,
            replace(request, sources=(*request.sources, note)),
            failed.project,
            check,
            failed.verification,
            focused=True,
        )
        if diagnosis.category == "application":
            return diagnosis
    # An inherited review or a sensitivity check can fail with a passing baseline.
    # Neither that pass nor the refusal proves an application defect.
    return BuildDiagnosis(
        category="unknown",
        explanation=decline.message,
        evidence=decline.explanation,
    )


async def _prepare_verification(
    provider: AIProvider,
    request: AIRequest,
    profile: BuildRuntimeProfile,
    previous: BuildBundle | None,
    settings: BuildConfig,
    image_id: str,
    case_ids: set[str],
    requirements: set[str],
    report: Callable[[str, str], None],
    prior_artifact_id: str | None,
    *,
    task_id: str | None = None,
    task_test_ids: set[str] | None = None,
) -> tuple[VerificationSuite, list[VerificationRevision]]:
    """Freeze or recheck the approved native suite before application changes."""
    report("verification", "Preparing independent acceptance tests")
    cache_root = settings.AIAE_BUILD_ROOT / "verification-cache"
    verification_revisions = list(previous.verification_revisions) if previous else []
    if previous:
        verification = previous.verification
        validate_suite(verification, case_ids, requirements, profile)
        policy = verification_policy(request, verification, profile)
        if previous.verification_policy_sha256 != policy:
            cache_path = verification_checkpoint(request, profile, cache_root, image_id)
            reviewed_path = cache_path.with_suffix(f".inherited-{policy}.json")
            reviewed = read_reviewed_suite(
                reviewed_path, case_ids, requirements, profile
            )
            cached = read_reviewed_suite(cache_path, case_ids, requirements, profile)
            if cached is not None and not previous.verification_revisions:
                if cached != verification:
                    return cached, []
                reviewed = cached
        else:
            reviewed = verification
        if reviewed != verification:
            report(
                "verification_review",
                "Rechecking inherited QA against current review policy",
            )
            feedback = next(
                (s for s in request.sources if s.category == "build_review_feedback"),
                None,
            )
            cited_cases = (
                set(re.findall(r"\bTC-\d+\b", feedback.content.upper())) & case_ids
                if feedback
                else set()
            )
            reviewed_partitions = (
                bool(task_test_ids and previous.verification_policy_sha256)
                and all(file.path.startswith("part-") for file in verification.files)
                and (feedback is None or bool(cited_cases))
                and not any(
                    source.category == "build_decision_answers"
                    for source in request.sources
                )
            )
            try:
                if profile and profile.id in {"react-fastapi", "python-browser"}:
                    check_inherited_fixtures(verification, request, profile)
                await check_verification(
                    provider,
                    request,
                    verification,
                    case_ids,
                    requirements,
                    profile,
                    partitions_reviewed=reviewed_partitions,
                    review_checkpoint=reviewed_path,
                    review_case_ids=task_test_ids | cited_cases
                    if reviewed_partitions and task_test_ids
                    else None,
                )
            except QualityReviewError as error:
                if isinstance(provider, BuildProvider):
                    provider.record_feedback(request, 0, verification, error)
                diagnosis = inherited_test_diagnosis(verification, error)
                if diagnosis:
                    if not can_repair_verification(
                        [],
                        task_id,
                        settings,
                        diagnosis.affected_paths,
                    ):
                        raise
                    report(
                        "verification_revision", "Correcting affected acceptance tests"
                    )
                    try:
                        revised, revision = await revise_verification(
                            provider,
                            request,
                            previous.model_copy(update={"diagnoses": [diagnosis]}),
                            case_ids,
                            requirements,
                            profile,
                            settings.AIAE_BUILD_ROOT / "verification-revisions",
                            require_all_paths=True,
                        )
                    except VerificationRepairDeclined as decline:
                        # Preserve the independent rejection. Redrafting here would
                        # bypass a refusal to change a potentially correct test.
                        raise BuildChecksFailedError(
                            decline.message,
                            task_id=task_id,
                            artifact_id=prior_artifact_id,
                        ) from error
                    except ProviderUnavailableError as repair_error:
                        if repair_error.error_code != "provider_invalid_response":
                            raise
                    else:
                        return revised, [
                            *verification_revisions,
                            revision.model_copy(
                                update={
                                    "previous_artifact_id": prior_artifact_id,
                                    "task_id": task_id,
                                }
                            ),
                        ]
                report(
                    "verification",
                    "Updating acceptance tests to reflect current approved evidence",
                )
                previous = None
            else:
                save_snapshot(reviewed_path, verification)
    if previous is None:
        verification = await draft_verification(
            provider,
            request,
            case_ids,
            requirements,
            profile,
            cache_root=cache_root,
            image_id=image_id,
            on_repair=lambda: report(
                "verification_repair", "Correcting and rechecking acceptance tests"
            ),
        )
        validate_suite(verification, case_ids, requirements, profile)
    if (
        previous
        and previous.status == "checks_failed"
        and previous.diagnoses
        and previous.diagnoses[-1].category == "verification"
        and previous.checks[-1].executor_sha256 in (None, executor_identity())
        and can_repair_saved_verification(previous, settings)
    ):
        report(
            "verification_revision", "Independently correcting a diagnosed QA defect"
        )
        verification, revision = await revise_verification(
            provider,
            request,
            previous,
            case_ids,
            requirements,
            profile,
            settings.AIAE_BUILD_ROOT / "verification-revisions",
        )
        verification_revisions.append(
            revision.model_copy(
                update={"previous_artifact_id": prior_artifact_id, "task_id": task_id}
            )
        )
    return verification, verification_revisions


def _repair_review_history(
    state: BuildCheckpoint, previous: BuildBundle | None
) -> tuple[BuildReview, ...]:
    """Keep unresolved findings in this candidate's lineage across repairs."""
    reviews = [*(previous.reviews if previous else ()), *state.reviews]
    for index in range(len(reviews) - 1, -1, -1):
        if reviews[index].assessment.verdict == "ready":
            return tuple(reviews[index + 1 :])
    return tuple(reviews)


def _retain_source_findings(state: BuildCheckpoint, review: BuildReview | None) -> None:
    """Retain negative early findings even when execution fails independently."""
    if (
        review is not None
        and state.checks
        and not state.checks[-1].passed
        and review.attempt == -1
        and review.assessment.verdict == "needs_attention"
        and state.project is not None
        and review.project_sha256 == files_hash(state.project.files)
        and review not in state.reviews
    ):
        state.reviews.append(review)


async def _review_build_attempt(
    provider: AIProvider,
    request: AIRequest,
    state: BuildCheckpoint,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile,
    review_messages: tuple[AIMessage, ...],
    workspace: Path,
    save: Callable[[], None],
    revision_review: RevisionReviewScope | None = None,
    previous_candidate: BuildBundle | None = None,
    source_review: BuildReview | None = None,
) -> bool:
    """Review the exact latest checked source, reusing only an equivalent pass."""
    result = state.checks[-1]
    assert state.project is not None
    previous = state.reviews[-1] if state.reviews else None
    if previous and (
        previous.attempt != result.attempt
        or previous.project_sha256 != result.project_sha256
        or result.project_sha256 != files_hash(state.project.files)
    ):
        previous = None
    if (
        previous
        and previous.assessment.verdict == "ready"
        and previous.assessment.outcome_checks
        and (
            revision_review is None
            or (
                previous.revision_contract_sha256
                == revision_review.receipt_identity(result.verification_sha256)
                and revision_review.covers(previous.correction_checks)
            )
        )
        and not any(
            f.severity in {"high", "medium"} for f in previous.assessment.findings
        )
    ):
        review, ready = previous, True
    else:
        review, ready = await review_candidate(
            provider,
            request,
            state.project,
            result,
            verification,
            profile,
            review_messages,
            visual_evidence=(
                workspace / f"attempt-{result.attempt}" / "visual-review.json"
            ),
            cache_root=workspace.parent,
            prior_assessment=previous,
            repair_reviews=_repair_review_history(state, previous_candidate),
            **({"source_review": source_review} if source_review else {}),
            **({"previous": previous_candidate} if previous_candidate else {}),
        )
        prior_count = sum(r.attempt == result.attempt for r in state.reviews)
        state.reviews.append(review)
        suffix = f"-assessment-{prior_count + 1}" if prior_count else ""
        await _disk_io(
            save_snapshot, workspace / f"review-{result.attempt}{suffix}.json", review
        )
        await _disk_io(save)
    if not ready:
        state.feedback += (
            "\nIndependent review:\n" + review.assessment.model_dump_json()
        )
    return ready


def _repository_request(
    request: AIRequest, task_scope: TaskBuildScope | None
) -> tuple[AIRequest, BuildProject | None, dict[str, str] | None]:
    """Bind a pinned repository source to the initial Build request."""
    baseline_project = None
    repository_baseline = None
    if task_scope and task_scope.baseline_files:
        baseline_project = BuildProject(
            title="Connected repository application",
            runtime_id="repository-baseline",
            files=list(task_scope.baseline_files),
            tasks=[
                TaskImplementation(
                    task_id=task_scope.task.task_id,
                    requirement_ids=task_scope.task.requirement_ids,
                    paths=[file.path for file in task_scope.baseline_files],
                    explanation="Preserve source while implementing the approved task",
                )
            ],
            limitations=[],
        )
        repository_baseline = {
            "base_sha": task_scope.base_sha or "",
            "source_sha256": files_hash(baseline_project.files),
        }
        request = replace(
            request,
            sources=(
                *request.sources,
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, str(repository_baseline)),
                    display_name="pinned-repository-source.json",
                    category="repository_baseline",
                    media_type="application/json",
                    content=prompt_project(baseline_project),
                ),
            ),
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=(
                        render_prompt(
                            "build/drafting_messages",
                            "the_repository_has_source_inspect_and_adapt",
                        )
                    ),
                ),
            ),
        )
    return request, baseline_project, repository_baseline


async def draft_build(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    progress: ProgressReporter | None = None,
    *,
    task_scope: TaskBuildScope | None = None,
    replacement_base_sha: str | None = None,
    replacement_seed: BuildBundle | None = None,
) -> AIResult[BuildBundle]:
    """Return actual execution evidence and a complete downloadable source bundle."""
    async with AsyncExitStack() as verification_work:
        return await _draft_build(
            provider,
            evidence,
            settings,
            progress,
            verification_work,
            task_scope=task_scope,
            replacement_base_sha=replacement_base_sha,
            replacement_seed=replacement_seed,
        )


async def _stop_verification(task: asyncio.Task) -> None:
    """Cancel and drain unfinished parallel work when the Build cannot continue."""
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


def _probe_suite(
    verification: VerificationSuite, scope: TaskBuildScope | None
) -> VerificationSuite:
    """Prefer cases owned by this task, retaining deferred and surviving controls."""
    if not scope:
        return verification
    assigned = set(scope.task.test_ids)
    cases = [case for case in verification.cases if case.test_id in assigned]
    owners = set(scope.task.requirement_ids)
    # A prerequisite may defer every owned case to a later task. A repair must
    # also keep any earlier surviving control available for its mandatory replay.
    if not scope.previous or scope.previous.status != "checks_failed":
        preferred = [
            case for case in cases if owners.intersection(case.requirement_ids)
        ]
        cases = preferred or cases
    return verification.model_copy(update={"cases": cases})


def _can_overlap_probe(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    suite: VerificationSuite,
    active_case_ids: set[str] | None,
    provisional: BuildReview | None,
) -> bool:
    """Overlap a repair's probe only after fresh source and native checks."""
    if provisional is None:
        return not state.reviews
    # This source-only review came from this iteration's verification callback.
    # A persisted review never authorizes speculation or replaces final review.
    assessment = provisional.assessment
    return (
        provisional.attempt == -1
        and bool(provisional.evidence_sha256)
        and assessment.verdict == "ready"
        and bool(assessment.outcome_checks)
        and all(row.status == "supported" for row in assessment.outcome_checks)
        and not any(f.severity in {"high", "medium"} for f in assessment.findings)
        and _matches_native_snapshot(state, runner, suite, active_case_ids)
        and provisional.project_sha256 == state.checks[-1].project_sha256
        and not any(r.attempt == state.checks[-1].attempt for r in state.reviews)
    )


async def _review_with_probe(
    review: Callable[[], Awaitable[bool]],
    probe: Callable[[], Awaitable[list[VerificationExperiment]]] | None,
    report: Callable[[str, str], None],
) -> tuple[bool, list[VerificationExperiment] | None]:
    """Overlap independent checks of a frozen candidate and drain rejected work."""
    pending = asyncio.ensure_future(probe()) if probe else None
    try:
        if not await review():
            return False, None
        report("code_review_passed", "Code review passed")
        if pending is None:
            return True, None
        if not pending.done():
            report(
                "sensitivity",
                "Checking that acceptance tests detect a model-designed fault",
            )
        return True, await pending
    finally:
        if pending is not None:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


async def _task_plan(
    provider: AIProvider,
    request: AIRequest,
    settings: BuildConfig,
    report: Callable[[str, str], None],
    task_scope: TaskBuildScope,
    plan: PlanningBundle,
    case_ids: set[str],
    baseline_content: str,
) -> tuple[PlanningBundle, TaskBuildExecution]:
    """Bind the approved task to its audited acceptance prerequisites."""
    from config.v1.artifact_storage_config import ArtifactStorageConfig
    from core.v1.services.planning.test_dependencies import (
        audit_test_dependencies,
        validate_test_placement,
    )
    from core.v1.storage.local_artifact_storage import LocalArtifactStorage

    if not plan.test_dependencies and not task_scope.revision_fingerprint:
        report(
            "test_prerequisites",
            "Checking acceptance prerequisites before feature implementation",
        )
        audit = await audit_test_dependencies(
            provider,
            request,
            plan.plan,
            [],
            LocalArtifactStorage(
                ArtifactStorageConfig(
                    ARTIFACT_STORAGE_ROOT=settings.AIAE_BUILD_ROOT / "dependency-audits"
                )
            ),
        )
        plan = plan.model_copy(update={"test_dependencies": audit.cases})
    if not task_scope.revision_fingerprint:
        validate_test_placement(plan.plan, plan.test_dependencies)
    staging = False
    if not task_scope.task.test_ids:
        original = next(
            source.content
            for source in request.sources
            if source.category == "implementation_plan"
        )
        task = next(
            item
            for item in PlanningBundle.model_validate_json(original).plan.tasks
            if item.task_id == task_scope.task.task_id
        )
        staging = (
            bool(task.test_ids)
            and set(task.test_ids) <= post_deployment_cases(baseline_content).keys()
        )
    return task_scope.constrain(plan, case_ids, staging_verification=staging)


def _compatible_seeds(
    task_scope: TaskBuildScope | None,
    task_metadata: TaskBuildExecution | None,
    previous: BuildBundle | None,
    profile: BuildRuntimeProfile,
    readiness: ReadinessAssessment | None,
) -> tuple[BuildBundle | None, BuildBundle | None]:
    """Reuse compatible revision and QA sources and clear rejected seed IDs."""
    revision_seed = (
        task_scope.revision_seed[1] if task_scope and task_scope.revision_seed else None
    )
    if revision_seed and (
        not previous
        or not same_runtime(revision_seed, profile)
        or readiness_basis(revision_seed.readiness_assessment)
        != readiness_basis(readiness)
    ):
        revision_seed = None
        if task_metadata:
            task_metadata.revision_seed_artifact_id = None
    qa_seed = task_scope.verification_seed if task_scope else None
    if qa_seed and not same_runtime(qa_seed, profile):
        qa_seed = None
        if task_metadata:
            task_metadata.verification_seed_artifact_id = None
    if revision_seed and (
        not qa_seed
        or extends_reviewed_qa(
            revision_seed, qa_seed.verification, qa_seed.verification_revisions
        )
    ):
        # Only the authored fixture and its change history cross feedback scopes.
        qa_seed = revision_seed.model_copy(
            update={"verification_policy_sha256": None, "diagnoses": []}
        )
    return revision_seed, qa_seed


def _readiness_request(
    request: AIRequest, readiness: ReadinessAssessment | None
) -> AIRequest:
    """Attach the full assessment and expose only resolved choices as answers."""
    if not readiness:
        return request
    reviewed_choices = {
        decision.decision_id: decision.implementation_choice
        for decision in readiness.decisions
        if decision.disposition in {"stakeholder_answer", "engineering_choice"}
    }
    if reviewed_choices:
        answers = json.dumps(reviewed_choices, sort_keys=True, separators=(",", ":"))
        request = replace(
            request,
            sources=(
                *request.sources,
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, answers),
                    display_name="reviewed-build-decisions.json",
                    category="build_decision_answers",
                    media_type="application/json",
                    content=answers,
                ),
            ),
        )
    compact_decisions = [
        {
            "decision_id": d.decision_id,
            "disposition": d.disposition,
            **(
                {"implementation_choice": d.implementation_choice}
                if d.disposition not in {"stakeholder_answer", "engineering_choice"}
                else {}
            ),
        }
        for d in readiness.decisions
    ]
    compact_readiness = json.dumps(
        {
            "decisions": compact_decisions,
            **(
                {"open_questions": readiness.open_questions}
                if hasattr(readiness, "open_questions") and readiness.open_questions
                else {}
            ),
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return replace(
        request,
        messages=(
            *request.messages,
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "reviewed_engineering_choices_and_scope_dispositions",
                    readiness_model_dump_json=compact_readiness,
                ),
            ),
        ),
    )


def _approved_cases(
    request: AIRequest, case_ids: set[str]
) -> tuple[AIRequest, AISource, list[DeferredAcceptanceCase]]:
    """Limit build evidence to approved cases and retain the original for planning."""
    baseline = next(s for s in request.sources if s.category == "test_case_baseline")
    sections = case_sections(str(baseline.content))
    deferred = deferred_acceptance_cases(
        str(baseline.content), sections.keys() - case_ids
    )
    if deferred:
        request = replace(
            request,
            sources=tuple(
                replace(
                    source,
                    content="\n".join(
                        body for key, body in sections.items() if key in case_ids
                    ),
                )
                if source is baseline
                else source
                for source in request.sources
            ),
        )
    return request, baseline, deferred


def _coding_messages(
    request: AIRequest,
    verification: VerificationSuite,
    active_case_ids: set[str] | None,
    task_scope: TaskBuildScope | None,
    *,
    indexed: dict[str, dict] | None = None,
) -> tuple[AIMessage, ...]:
    """Attach the current frozen verification contract to coding requests."""
    messages = (
        AIMessage(
            role="user",
            text=render_prompt(
                "build/drafting_messages",
                "current_independently_reviewed_verification",
                exclude_files=coding_contract(
                    verification, active_case_ids, indexed=indexed
                ),
            ),
        ),
        *request.messages[1:],
    )
    if task_scope and task_scope.revision_rationale:
        messages += (
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "revision_assignment",
                    task_id=task_scope.task.task_id,
                    rationale=task_scope.revision_rationale,
                ),
            ),
        )
    return messages


def _generation_request(
    request: AIRequest,
    verification: VerificationSuite,
    plan: PlanningBundle,
    scope: TaskBuildExecution,
) -> AIRequest:
    """Only the tool-enabled coder can page earlier public case identities."""
    index = regression_case_index(plan, scope, verification)
    if not index:
        return request
    content = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    if len(content) <= 2000:
        return request
    source = AISource(
        artifact_id=uuid5(NAMESPACE_URL, "build-regression-cases:" + content),
        display_name="completed-verification-cases-by-test-id.json",
        category="build_regression_cases",
        media_type="application/json",
        content=content,
    )
    return replace(
        request,
        sources=(*request.sources, source),
        messages=_coding_messages(
            request, verification, set(scope.active_test_ids), None, indexed=index
        ),
    )


async def _build_environment(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    previous: BuildBundle | None,
    task_scope: TaskBuildScope | None,
    plan: PlanningBundle,
    case_ids: set[str],
    baseline: AISource,
    report: Callable[[str, str], None],
) -> tuple[PlanningBundle, TaskBuildExecution | None, BuildRuntimeProfile, str]:
    """Finish the plan and runtime checks before provisioning any containers."""
    full_plan = plan
    task_metadata = None
    from core.v1.services.delivery_stages.architecture_profile import (
        architecture_profile_id,
    )

    architecture = next(
        (
            row.source.content
            for row in evidence.additional
            if row.source.category == "architecture_design"
        ),
        "",
    )
    profile_id = architecture_profile_id(architecture)

    async def choose_environment() -> BuildRuntimeProfile:
        """Select from provisioned runtimes using only the approved full inputs."""
        report(
            "environment", "Selecting a development environment from the approved plan"
        )
        if profile_id:
            return await select_runtime(
                provider, request, settings, previous, planned_profile_id=profile_id
            )
        return await select_runtime(provider, request, settings, previous)

    if task_scope:
        prepare_task = partial(
            _task_plan,
            provider,
            request,
            settings,
            report,
            task_scope,
            full_plan,
            case_ids,
            str(baseline.content),
        )
        # Only the missing-audit path needs inference. Neither agent touches
        # the workspace or SQL session. Both must pass before provisioning.
        if not (
            full_plan.test_dependencies or task_scope.revision_fingerprint or profile_id
        ):
            (plan, task_metadata), profile = await run_independent(
                (prepare_task, choose_environment)
            )
        else:
            plan, task_metadata = await prepare_task()
            profile = await choose_environment()
    else:
        profile = await choose_environment()
    return plan, task_metadata, profile, architecture


async def _prepare_scaffold(
    provider: AIProvider,
    request: AIRequest,
    profile: BuildRuntimeProfile,
    scope: TaskBuildScope,
    active: set[str],
    public_contract: str,
) -> BuildProject | None:
    """Draft only a first source proposal. The normal coder owns all tool use."""
    # Fixtures and detailed flow mappings are for feature implementation and
    # testing. The shared foundation needs the public boundaries and schema.
    context = verification_context(
        replace(
            request,
            sources=tuple(
                s
                for s in request.sources
                if s.category
                not in {
                    "synthetic_dataset",
                    "data_mapping_feasibility",
                    "data_flow_design",
                }
            ),
        ),
        active,
    )
    proposal = replace(
        pack_build_sources(context),
        system_instruction=runtime_instruction(profile)
        + "\n\n"
        + render_prompt("build/drafting_messages", "initial_scaffold"),
        messages=(
            AIMessage("user", coding_task(scope.task)),
            AIMessage("user", public_contract),
        ),
        response_schema=BuildProject,
        thinking_level=_build_thinking_level(request, [scope.task]),
        prompt_version=request.prompt_version + "-scaffold-v1",
    )
    try:
        seed = (await provider.generate(proposal)).output
    except ProviderUnavailableError as exc:
        if exc.error_code in {"provider_invalid_response", "provider_output_truncated"}:
            return None
        raise
    if (
        not isinstance(seed, BuildProject)
        or seed.runtime_id != profile.id
        or len(seed.tasks) != 1
        or seed.tasks[0].task_id != scope.task.task_id
        or set(seed.tasks[0].requirement_ids) != set(scope.task.requirement_ids)
        or any(
            f.path in profile.managed_files or f.path == "prototype.html"
            for f in seed.files
        )
    ):
        return None
    return seed


async def _initial_verification(
    provider: AIProvider,
    request: AIRequest,
    profile: BuildRuntimeProfile,
    settings: BuildConfig,
    image_id: str,
    case_ids: set[str],
    requirements: set[str],
    report: Callable[[str, str], None],
    prior_artifact_id: str | None,
    cycle_prior: BuildBundle | None,
    task_scope: TaskBuildScope | None,
    task_metadata: TaskBuildExecution | None,
    verification_work: AsyncExitStack,
    *,
    first_build: bool,
    on_contract_ready: Callable[[str], None] | None = None,
) -> tuple[
    VerificationSuite,
    list[VerificationRevision],
    asyncio.Task[VerificationSuite] | None,
    BuildDiagnosis | None,
]:
    """Return reviewed cases while the owner prepares later tests."""
    verification_job = None
    reassessed = None
    if (
        first_build
        and task_metadata
        and task_metadata.pending_test_ids
        and 0 < profile.verification_batch_size < len(case_ids)
    ):
        report("verification", "Preparing acceptance tests for the first task")
        first = asyncio.get_running_loop().create_future()
        verification_job = asyncio.create_task(
            draft_verification(
                provider,
                request,
                case_ids,
                requirements,
                profile,
                cache_root=settings.AIAE_BUILD_ROOT / "verification-cache",
                image_id=image_id,
                priority_cases=frozenset(task_metadata.active_test_ids),
                on_contract_ready=on_contract_ready,
                on_priority_ready=first.set_result,
                on_repair=lambda: report(
                    "verification_repair", "Correcting and rechecking acceptance tests"
                ),
            )
        )
        verification_work.push_async_callback(_stop_verification, verification_job)
        await asyncio.wait(
            (first, verification_job), return_when=asyncio.FIRST_COMPLETED
        )
        if verification_job.done():
            verification = verification_job.result()
            verification_job = None
        else:
            verification = first.result()
        verification_revisions = []
    else:
        try:
            verification, verification_revisions = await _prepare_verification(
                provider,
                request,
                profile,
                cycle_prior,
                settings,
                image_id,
                case_ids,
                requirements,
                report,
                prior_artifact_id,
                task_id=task_metadata.task_id if task_metadata else None,
                task_test_ids=set(task_scope.task.test_ids) if task_scope else None,
            )
        except VerificationRepairDeclined as decline:
            if cycle_prior is None:
                raise
            verification = cycle_prior.verification
            verification_revisions = list(cycle_prior.verification_revisions)
            reassessed = await _reassess_declined_repair(
                provider, request, cycle_prior, decline, report
            )
            if reassessed.category != "application":
                raise
    return verification, verification_revisions, verification_job, reassessed


def _resolve_handoff(
    handoff: TaskSourceHandoff | None,
    recovered_state: BuildCheckpoint | None,
    verification: VerificationSuite,
    verification_revisions: list[VerificationRevision],
) -> tuple[TaskSourceHandoff | None, BuildCheckpoint | None]:
    """Prefer an in-flight checkpoint over an unproven ancestor."""
    if handoff is not None:
        if recovered_state is None:
            recovered_state = handoff.recover(verification, verification_revisions)
            if handoff.observed and recovered_state is None:
                handoff = None
        elif handoff.observed:
            # The in-flight checkpoint wins. Its ancestry from a different
            # completed workspace has not been established.
            handoff = None
    return handoff, recovered_state


def _report_resume(
    report: Callable[[str, str], None],
    state: BuildCheckpoint,
    resumed: bool,
    revision_seed: BuildBundle | None,
    source_retry: str,
    review_retry: str,
    reusable_check: BuildCheck | None,
) -> None:
    """Describe exactly which saved work can be reused in this attempt."""
    if resumed:
        phase_labels = {
            "coding": "code generation",
            "checks": "automated checks",
            "assessment": "review",
            "repair": "repair",
        }
        phase_label = phase_labels.get(state.phase, state.phase.replace("_", " "))
        report("recovery", f"Resuming the saved build at {phase_label}")
    elif revision_seed:
        report("recovery", "Continuing the saved task draft under the updated review")
    elif source_retry:
        report("repair", "Applying the saved failure diagnosis before checking again")
    elif review_retry:
        report("recovery", "Repairing the saved code review findings")
    elif reusable_check and state.phase == "assessment":
        record_build_reuse("native_checks", test_execution=True)
        report("recovery", "Reusing the saved checks for the same code and test scope")


def _record_checkpoint_check_reuse(state: BuildCheckpoint, resumed: bool) -> None:
    """Record verified native work retained after validating the restored source."""
    if (
        resumed
        and state.phase == "assessment"
        and state.checks
        and state.checks[-1].passed
    ):
        record_build_reuse("native_checks", test_execution=True)


def _revalidate_source(
    state: BuildCheckpoint,
    resumed: bool,
    plan: PlanningBundle,
    profile: BuildRuntimeProfile,
    source_change: RequestedSourceChange | None,
    source_guidance: str,
) -> bool:
    """Tell the writer about new validation rules before testing saved source."""
    if state.project is None or not (
        state.phase in {"checks", "assessment"}
        or (resumed and state.phase == "coding" and not state.checks)
    ):
        return False
    try:
        validate_project(state.project, plan, profile)
        if source_change and source_change.outstanding(state.project):
            raise ValueError(source_guidance)
    except ValueError as error:
        state.phase = "coding"
        if str(error) not in state.feedback:
            state.feedback = "\n".join(filter(None, (state.feedback, str(error))))
        return True
    return False


def _untouched_review_files(
    reviewed: BuildProject | None, review: BuildReview | None, product: BuildProject
) -> list[str]:
    """Find outstanding review targets only on their exact reviewed base."""
    if (
        not review
        or not reviewed
        or review.project_sha256 != files_hash(reviewed.files)
    ):
        return []
    paths = {
        f.path for f in review.assessment.findings if f.severity in {"high", "medium"}
    }
    targets = {f.path: f.content for f in reviewed.files if f.path in paths}
    return [f.path for f in product.files if targets.get(f.path) == f.content]


def _finish_validator(
    validate: Callable[[BuildProject], Awaitable[None]],
    profile: BuildRuntimeProfile,
    suite: VerificationSuite,
    active: set[str] | None,
    *,
    reviewed: BuildProject | None = None,
    review: BuildReview | None = None,
) -> Callable[[BuildProject], Awaitable[None]]:
    """Warn once about missed review targets or missing literal routes."""
    scan_routes = profile.id == "react-fastapi" and bool(active)
    if not review and not scan_routes:
        return validate
    warned = False

    async def check(product: BuildProject) -> None:
        """Preserve normal source validation and limit the extra coding turn."""
        nonlocal warned
        await validate(product)
        if warned:
            return
        warnings = []
        if unchanged := _untouched_review_files(reviewed, review, product):
            warnings.append(
                "Review findings cite unchanged files: "
                + ", ".join(unchanged[:12])
                + ". Verify each finding and fix it in the owning code. "
                "If an indirect change resolves it, explain how."
            )
        missing = (
            missing_route_declarations(product, suite, active) if scan_routes else []
        )
        if missing:
            warnings.append(
                "Check the active API contract. The static route scan "
                "did not locate these methods. Register missing routes "
                "or confirm how dynamic registration supplies them. "
                "Then finish with current-source checks. " + ", ".join(missing[:12])
            )
        if warnings:
            warned = True
            raise ValueError("\n".join(warnings))

    return check


def _unchanged_application_failure(
    state: BuildCheckpoint,
    verification: VerificationSuite,
    image_id: str,
    profile: BuildRuntimeProfile,
) -> bool:
    """Avoid another execution of the diagnosed source on the same runner."""
    if not state.project or not state.checks or not state.diagnoses:
        return False
    failed = state.checks[-1]
    return (
        state.diagnoses[-1].category == "application"
        and failed.purpose == "baseline"
        and failed.exit_code > 0
        and not failed.timed_out
        and failed.project_sha256 == files_hash(state.project.files)
        and failed.verification_sha256 == files_hash(verification.files)
        and failed.image_id == image_id
        and failed.executor_sha256 == executor_identity()
        and failed.runtime_sha256 == profile_hash(profile)
    )


def _repair_generated_example(
    state: BuildCheckpoint,
    scope: TaskBuildScope | None,
    plan: PlanningBundle,
    request: AIRequest,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile,
    active_case_ids: set[str] | None,
    protected_paths: frozenset[str],
    *,
    enabled: bool,
    has_feedback: bool,
    pending_verification: bool,
) -> bool:
    """Reconcile a generated test before spending a source repair on the coder."""
    if (
        not enabled
        or has_feedback
        or pending_verification
        or not scope
        or scope.requested_source_change
        or scope.baseline_files
        or (scope.previous and scope.previous.repository_baseline)
        or scope.completed_task_ids
        or scope.revision_fingerprint
        or not state.project
        or not state.checks
        or not state.diagnoses
        or not active_case_ids
    ):
        return False
    corrected = reconcile_developer_example(
        state.project,
        verification,
        state.checks[-1],
        state.diagnoses[-1],
        request,
        profile,
        active_case_ids,
        protected_paths,
    )
    if corrected is None:
        return False
    validate_project(corrected, plan, profile)
    state.project = corrected
    state.phase = "checks"
    return True


def _preload_fixed_profile_assets(
    evidence: ApprovedEvidence, settings: BuildConfig
) -> tuple[str | None, asyncio.Task[tuple[str, list[ProjectFile]]] | None]:
    """Start Docker image/seed lookup early when Architecture pins a fixed profile."""
    from core.v1.services.delivery_stages.architecture_profile import (
        architecture_profile_id,
    )

    architecture = next(
        (
            row.source.content
            for row in evidence.additional
            if row.source.category == "architecture_design"
        ),
        "",
    )
    profile_id = architecture_profile_id(architecture)
    if not profile_id:
        return None, None
    profiles = {p.id: p for p in settings.AIAE_BUILD_PROFILES}
    profile = profiles.get(profile_id)
    if (
        profile is None
        or profile.allow_project_commands
        or len(profiles) != len(settings.AIAE_BUILD_PROFILES)
    ):
        return None, None

    async def load() -> tuple[str, list[ProjectFile]]:
        """Resolve the pinned image identity and projected runtime seed files."""
        image_id = await image_identity(settings, profile.image)
        files = await runtime_seeds(profile, image_id, settings.AIAE_BUILD_ROOT)
        return image_id, project_runtime_seeds(profile, files, architecture)

    return profile_id, asyncio.create_task(load())


async def _finish_preload(
    task: asyncio.Task[tuple[str, list[ProjectFile]]] | None,
    *,
    cancel: bool = False,
) -> tuple[str, list[ProjectFile]] | None:
    """Drain or cancel an early profile preload task without leaking errors."""
    if task is None:
        return None
    if cancel and not task.done():
        task.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await task
        return None
    return await task


async def _resolve_profile_and_assets(
    provider: AIProvider,
    request: AIRequest,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    previous: BuildBundle | None,
    task_scope: TaskBuildScope | None,
    plan: PlanningBundle,
    case_ids: set[str],
    baseline: AISource,
    baseline_project: BuildProject | None,
    report: Callable[[str, str], None],
    preloaded_id: str | None,
    preload_task: asyncio.Task[tuple[str, list[ProjectFile]]] | None,
) -> tuple[
    PlanningBundle,
    TaskBuildExecution | None,
    BuildRuntimeProfile,
    str,
    str,
    tuple[str, list[ProjectFile]] | None,
]:
    """Select the runtime profile and reuse matching preloaded Docker assets."""
    plan, task_metadata, profile, architecture = await _build_environment(
        provider,
        request,
        evidence,
        settings,
        previous,
        task_scope,
        plan,
        case_ids,
        baseline,
        report,
    )
    if baseline_project is not None:
        baseline_project.runtime_id = profile.id
    if preloaded_id == profile.id and preload_task is not None:
        report(
            "image",
            "Build environment ready"
            if preload_task.done()
            else "Finishing the preloaded build environment",
        )
        preloaded_assets = await _finish_preload(preload_task)
        return (
            plan,
            task_metadata,
            profile,
            architecture,
            preloaded_assets[0],
            preloaded_assets,
        )
    report("image", "Preparing the build image; first use may take longer")
    await _finish_preload(preload_task, cancel=True)
    image_id = await image_identity(settings, profile.image)
    return plan, task_metadata, profile, architecture, image_id, None


def _qa_build_request(request: AIRequest) -> AIRequest:
    """Apply fast first-pass thinking to Build verification requests."""
    return (
        replace(request, thinking_level="low")
        if gemini_config.GEMINI_BUILD_THINKING_LEVEL in {"low", "adaptive"}
        else request
    )


def _adaptive_repair_request(request: AIRequest) -> AIRequest:
    """Escalate adaptive Build repairs from low to complex thinking on failure."""
    if (
        gemini_config.GEMINI_BUILD_THINKING_LEVEL == "adaptive"
        and request.thinking_level == "low"
    ):
        return replace(
            request, thinking_level=gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
        )
    return request


def _build_thinking_level(
    request: AIRequest, implementation: list, *, repairing: bool = False
) -> str:
    """Balance fast simple drafts with full reasoning on complex tasks and repairs."""
    mode = gemini_config.GEMINI_BUILD_THINKING_LEVEL
    if mode == "low":
        return "low"
    if mode == "adaptive":
        return (
            gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
            if repairing or complex_implementation(implementation)
            else "low"
        )
    return (
        gemini_config.GEMINI_COMPLEX_THINKING_LEVEL
        if complex_implementation(implementation)
        else request.thinking_level
    )


async def _draft_build(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    progress: ProgressReporter | None,
    verification_work: AsyncExitStack,
    *,
    task_scope: TaskBuildScope | None,
    replacement_base_sha: str | None,
    replacement_seed: BuildBundle | None,
) -> AIResult[BuildBundle]:
    """Draft the complete source tree against approved Build evidence."""
    started = perf_counter()
    usage: list[AIResult] = []
    provider = BuildProvider(
        provider,
        usage,
        settings.AIAE_BUILD_ROOT / "telemetry" / (uuid4().hex + ".json"),
        task_id=task_scope.task.task_id if task_scope else None,
        progress=progress,
    )
    request = initial_request(evidence)
    request, baseline_project, repository_baseline = _repository_request(
        request, task_scope
    )
    timings: dict[str, int] = {}
    step_started = perf_counter()
    active_step = "readiness"

    def report(step: str, message: str) -> None:
        """Emit truthful user-facing progress for the durable worker."""
        nonlocal step_started, active_step
        now = perf_counter()
        timings[active_step] = timings.get(active_step, 0) + int(
            (now - step_started) * 1000
        )
        active_step, step_started = step, now
        report_progress(
            progress,
            stage="build",
            step=step,
            message=message,
            status="completed" if step == "completed" else "running",
            task_id=task_scope.task.task_id if task_scope else None,
        )

    report("readiness", "Assessing unresolved notes against the approved scope")
    # Check hard blockers once before assessing notes. Task-owned notes are assessed
    # only for this task's dependency chain by the readiness step.
    notes = open_build_decisions(evidence)
    plan, case_ids = source_contract(
        evidence,
        notes,
        active_task_ids={task_scope.task.task_id} if task_scope else None,
    )
    request, baseline, deferred = _approved_cases(request, case_ids)
    preloaded_id, preload_task = _preload_fixed_profile_assets(evidence, settings)
    preloaded_assets: tuple[str, list[ProjectFile]] | None = None
    try:
        readiness = await assess_readiness(
            provider,
            request,
            evidence,
            settings.AIAE_BUILD_ROOT,
            task=task_scope.task if task_scope else None,
            approved_plan=plan,
            notes=notes,
            completed_task_ids=task_scope.completed_task_ids if task_scope else (),
            deferred_cases=tuple(deferred),
        )
        request = _readiness_request(request, readiness)
        if replacement_base_sha:
            previous = replacement_seed
            repository_baseline = {
                "base_sha": replacement_base_sha,
                "mode": "approved_replacement",
            }
        else:
            previous = task_scope.previous if task_scope else previous_build(evidence)
        full_plan = plan
        (
            plan,
            task_metadata,
            profile,
            architecture,
            image_id,
            preloaded_assets,
        ) = await _resolve_profile_and_assets(
            provider,
            request,
            evidence,
            settings,
            previous,
            task_scope,
            plan,
            case_ids,
            baseline,
            baseline_project,
            report,
            preloaded_id,
            preload_task,
        )
        preload_task = None
        if previous is not None:
            repository_baseline = previous.repository_baseline
    finally:
        await _finish_preload(preload_task, cancel=True)
    if previous and not same_runtime(previous, profile):
        previous = None
        if task_metadata:
            task_metadata.revision_baseline_sha256 = None
    instructions = runtime_instruction(profile)
    request = replace(
        request,
        system_instruction=instructions
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
    )
    qa_request = _qa_build_request(request)
    requirements = {r for t in full_plan.plan.tasks for r in t.requirement_ids}
    revision_seed, qa_seed = _compatible_seeds(
        task_scope, task_metadata, previous, profile, readiness
    )
    cycle_prior = qa_seed or previous
    prior_revision_count = len(cycle_prior.verification_revisions) if cycle_prior else 0
    task_id = task_metadata.task_id if task_metadata else None

    scaffold = None
    scaffold_contract = None

    def prepare_source(contract: str) -> None:
        """Use the QA scheduler's spare slot only on a fresh empty workspace."""
        nonlocal scaffold, scaffold_contract
        if (
            not targeted_requests.get()
            or not settings.AIAE_BUILD_AGENT_ENABLED
            or not settings.AIAE_BUILD_PARALLEL_FEATURES
            or not task_scope
            or not task_metadata
            or task_metadata.mode != "implementation"
            or task_metadata.completed_task_ids
            or not task_metadata.active_test_ids
            or not set(task_metadata.active_test_ids) <= case_ids
            or baseline_project
            or previous
            or revision_seed
            or replacement_base_sha
            or task_scope.requested_source_change
            or evidence.review_messages
            or readiness
            or scaffold is not None
            or build_capacity(provider, gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY)
            < 2
        ):
            return
        scaffold_contract = contract
        scaffold = asyncio.create_task(
            _prepare_scaffold(
                provider,
                qa_request,
                profile,
                task_scope,
                set(task_metadata.active_test_ids),
                contract,
            )
        )
        verification_work.push_async_callback(_stop_verification, scaffold)

    # Read image manifests while the independent verification work starts.
    async def load_manifests() -> list[ProjectFile]:
        """Load only manifests from the pinned build image."""
        if preloaded_assets is not None:
            return preloaded_assets[1]
        files = await runtime_seeds(profile, image_id, settings.AIAE_BUILD_ROOT)
        return project_runtime_seeds(profile, files, architecture)

    (
        seeds,
        (verification, verification_revisions, verification_job, reassessed),
    ) = await gather_ordered(
        (
            load_manifests(),
            _initial_verification(
                provider,
                qa_request,
                profile,
                settings,
                image_id,
                case_ids,
                requirements,
                report,
                str(evidence.prior.artifact_id) if evidence.prior else None,
                cycle_prior,
                task_scope,
                task_metadata,
                verification_work,
                first_build=previous is None,
                on_contract_ready=prepare_source,
            ),
        )
    )
    prepared_revisions = max(0, len(verification_revisions) - prior_revision_count)
    validate_case_links(verification, request.sources)
    active_case_ids = (
        {case.test_id for case in verification.cases}
        & set(task_metadata.active_test_ids)
        if task_metadata
        else None
    )
    if task_scope and not active_case_ids:
        raise ValueError("Task has no executable native acceptance cases.")
    task_instruction = _task_instruction(task_scope, task_metadata, full_plan)
    prepared = task_scope.prepared_contract if task_scope else None
    contract_text = (
        prepared.text
        if prepared and prepared.matches(verification, active_case_ids)
        else coding_contract(verification, active_case_ids)
    )
    source_change = task_scope.requested_source_change if task_scope else None
    source_guidance = (
        render_prompt(
            "build/drafting_messages",
            "requested_source_change",
            feedback=source_change.feedback_quote,
            rejected_sha=source_change.rejected_sha256,
        )
        if source_change
        else ""
    )
    # The reviewed suite covers the whole plan. Keep its setup assignments
    # pinned through checkpoint recovery, repairs, handoff and inheritance.
    implementation = [task_scope.task] if task_scope else full_plan.plan.tasks
    request = replace(
        qa_request,
        thinking_level=_build_thinking_level(qa_request, implementation),
        system_instruction=render_prompt(
            "build/drafting_messages",
            "controller_authorized_delivery_scope",
            agentpromptname_build=load_agent_prompt(AgentPromptName.BUILD),
            instructions=instructions,
            scope=task_instruction,
        ),
        response_schema=BuildProject,
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "follow_this_independent_verification_contract",
                    exclude_files=contract_text,
                ),
            ),
            # Contract refreshes replace message zero. Keep the task and any
            # untrusted reviewer excerpt separate from that replaceable text.
            *(
                (AIMessage(role="user", text=coding_task(task_scope.task)),)
                if task_scope
                else ()
            ),
            *(
                (AIMessage(role="user", text=source_guidance),)
                if source_guidance
                else ()
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/drafting_messages",
                            "reviewed_readiness_assessment",
                            readiness_model_dump_json=readiness.model_dump_json(),
                        ),
                    ),
                )
                if readiness
                else ()
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/drafting_messages",
                            "prior_candidate_identity_current_source_and_actual",
                            encode_hexdigest=hashlib.sha256(
                                previous.model_dump_json().encode()
                            ).hexdigest(),
                        ),
                    ),
                )
                if previous
                else ()
            ),
        ),
    )
    recovery_request = request
    if task_metadata:
        metadata = task_metadata.model_dump_json()
        scope_source = AISource(
            artifact_id=uuid5(NAMESPACE_URL, metadata),
            display_name="build-task-scope.json",
            category="build_task_scope",
            media_type="application/json",
            content=metadata,
        )
        recovery_request = replace(request, sources=(*request.sources, scope_source))
        # Only the coder's plan is narrowed to cumulative obligations.
        request = replace(
            request,
            sources=tuple(
                replace(
                    source,
                    content=plan.to_storage_json(include_obligations=False),
                )
                if source.category == "implementation_plan"
                else source
                for source in recovery_request.sources
            ),
        )
    source_scope = {
        **checkpoint_policy(),
        "version": "approved-source-scope-v1",
        "inputs": [item.model_dump(mode="json") for item in input_manifest(evidence)],
        "task": task_metadata.model_dump(mode="json") if task_metadata else None,
        "repository_baseline": repository_baseline,
        "previous_source": files_hash(previous.project.files) if previous else None,
        "runtime": profile_hash(profile),
        "image_id": image_id,
        "model": request.model,
        "thinking": request.thinking_level,
        "public_contract": verification.contract,
    }
    if seeds:
        source_scope["managed_manifests"] = files_hash(seeds)
    # A task's audit metadata can evolve during a lease. For a revision with a
    # proven origin, recover from the owning command and its true input identities.
    owner = (
        task_scope.agent_run_id
        if task_scope and task_scope.revision_fingerprint
        else None
    )
    checkpoint_scope = (
        task_scope.revision_checkpoint_scope(source_scope, task_metadata)
        if owner
        else source_scope
    )
    source_reference, recovery_reference = build_source_references(
        settings.AIAE_BUILD_ROOT, checkpoint_scope, readiness
    )
    resume_path, recovered_state, pending_review_sha = _recover_build_attempt(
        recovery_request,
        profile,
        settings,
        image_id,
        previous,
        recovery_reference
        if not owner or task_metadata.revision_baseline_sha256
        else None,
        (verification, verification_revisions) if verification_job is None else None,
        active_case_ids,
        **({"agent_run_id": owner} if owner else {}),
    )
    handoff = None
    if (
        task_scope
        and task_scope.delivered_artifact_id
        and task_metadata
        and previous
        and previous.status == "checks_passed"
        and not task_scope.verification_seed
        and verification_job is None
    ):
        handoff = TaskSourceHandoff.open(
            settings.AIAE_BUILD_ROOT,
            source_scope=source_scope,
            task=task_metadata,
            ancestor_receipt=task_scope.delivered_artifact_id,
            evidence_fingerprint=evidence.fingerprint,
            verification_policy=verification_policy(qa_request, verification, profile),
            executor=executor_identity(),
            revisions=verification_revisions,
            readiness=readiness,
        )
        handoff, recovered_state = _resolve_handoff(
            handoff, recovered_state, verification, verification_revisions
        )
    requalify_head = bool(task_scope and task_scope.requalify_integrated_source)
    reusable_check = _reusable_build_check(
        None if revision_seed or requalify_head else previous,
        verification,
        profile,
        image_id,
        active_case_ids,
    )
    review_retry = _review_retry_feedback(previous, reusable_check)
    if (
        not reusable_check
        and previous
        and previous.status == "checks_failed"
        and task_metadata
        and previous.task_execution
        and previous.task_execution.task_id == task_metadata.task_id
        and not revision_seed
        and not requalify_head
        and not evidence.review_messages
        and not source_change
    ):
        # A toolchain change invalidates execution evidence, but a known
        # source defect can still be repaired before running the new checks.
        prior_check = previous.checks[-1]
        if (
            prior_check.project_sha256 == source_scope["previous_source"]
            and prior_check.verification_sha256 == files_hash(verification.files)
            and prior_check.executed_test_ids == sorted(active_case_ids or ())
        ):
            review_retry = _review_retry_feedback(previous, prior_check)
    saved_diagnosis = (
        reassessed
        if reassessed and reusable_check and cycle_prior is previous
        else _saved_application_diagnosis(previous, reusable_check)
    )
    source_retry = (
        review_feedback(reusable_check)
        + "\nSaved application diagnosis:\n"
        + saved_diagnosis.model_dump_json()
        if reusable_check and saved_diagnosis
        else ""
    )
    resumed = recovered_state is not None
    may_check_inherited = (
        not evidence.review_messages
        and not source_change
        and not revision_seed
        and _may_check_inherited(previous, task_metadata, task_scope, active_case_ids)
    )
    missing_operations = []
    added_cases: set[str] = set()
    if (
        may_check_inherited
        and previous
        and previous.status == "checks_passed"
        and active_case_ids
        and not requalify_head
        and settings.AIAE_BUILD_AGENT_ENABLED
        and task_metadata
        and task_metadata.commit_type in {"feat", "fix"}
    ):
        added_cases = active_case_ids.difference(
            previous.checks[-1].executed_test_ids or ()
        )
        # A resumed coding journal retains its own operation findings, but an
        # unfinished first patch still needs the new cases and task ownership.
        missing_operations = (
            []
            if resumed
            else missing_task_operations(previous, verification, added_cases)
        )
        if missing_operations:
            may_check_inherited = False
    revision_feedback = ""
    if replacement_base_sha and previous and previous.task_execution:
        reusable_check = None
        revision_feedback = render_prompt(
            "build/drafting_messages", "replace_partial_build"
        )
        if previous.reviews:
            revision_feedback += "\n" + render_prompt(
                "build/drafting_messages",
                "partial_build_review",
                assessment=previous.reviews[-1].assessment.model_dump_json(),
            )
    elif (
        task_scope
        and previous
        and (
            not previous.task_execution
            or previous.task_execution.task_id != task_scope.task.task_id
        )
    ):
        revision_feedback = (
            "Implement the assigned task on the saved project. Check these potentially "
            "missing operations and controls against the app before editing: "
            + ", ".join(missing_operations)
            if missing_operations
            else "Implement the assigned task on the saved project."
        )
    elif previous and previous.status == "checks_passed" and evidence.review_messages:
        revision_feedback = render_prompt(
            "build/drafting_messages", "passing_candidate_corrections"
        )
    if requalify_head or (revision_seed and not source_change) or may_check_inherited:
        # Check the saved source before asking the coder to change it.
        revision_feedback = ""
    initial_feedback = source_retry or review_retry or revision_feedback
    state = (
        recovered_state
        if recovered_state is not None
        else BuildCheckpoint(
            workspace_key=uuid4().hex,
            project=revision_seed.project
            if revision_seed
            else previous.project
            if previous
            else baseline_project,
            requires_fresh_check=revision_seed is not None or requalify_head,
            agent_run_id=owner,
            phase="coding"
            if initial_feedback or not previous
            else "assessment"
            if reusable_check
            else "checks",
            checks=[reusable_check] if reusable_check else [],
            diagnoses=[saved_diagnosis] if saved_diagnosis else [],
            feedback=initial_feedback,
        )
    )
    _report_resume(
        report,
        state,
        resumed,
        revision_seed,
        source_retry,
        review_retry,
        reusable_check,
    )
    if not resumed and previous and state.project and state.phase == "checks":
        # A fresh check after an image repair must use its managed manifests in
        # the delivered source as well as in the container. Preserve every
        # application file from the saved candidate.
        state.project = attach_runtime_seeds(
            state.project, seeds, repository_files=state.project.files
        )
    if state.phase == "coding" and state.project is not None and baseline_project:
        # An imported or recovered draft may still carry the exact pinned manifest.
        # All subsequent model operations must preserve the image-managed bytes.
        state.project = attach_runtime_seeds(
            state.project, seeds, repository_files=baseline_project.files
        )
    if state.verification is not None:
        reviewed_suite = verification
        if verification_job is not None:
            reviewed_suite = await verification_job
            verification_job = None
        verification = state.verification
        verification_revisions = state.verification_revisions
        validate_suite(verification, case_ids, requirements, profile)
        validate_case_links(verification, qa_request.sources)
        policy = verification_policy(qa_request, verification, profile)
        if (
            verification != reviewed_suite
            and state.verification_policy_sha256 != policy
        ):
            await check_verification(
                provider,
                qa_request,
                verification,
                case_ids,
                requirements,
                profile,
                review_checkpoint=verification_checkpoint(
                    qa_request,
                    profile,
                    settings.AIAE_BUILD_ROOT / "verification-cache",
                    image_id,
                ),
            )
        state.verification_policy_sha256 = policy
    workspace = settings.AIAE_BUILD_ROOT.resolve() / state.workspace_key
    workspace.mkdir(parents=True, exist_ok=True)
    runner = DockerBuildRunner(
        settings,
        image_id,
        profile,
        visual_review=not (task_scope and task_scope.task.ui_impact == "no_ui"),
    )
    coding_workspace = (
        CodingWorkspace(profile, image_id, workspace / "coding-tools")
        if settings.AIAE_BUILD_AGENT_ENABLED
        else None
    )

    formatter = FormatterSession()
    verification_work.push_async_callback(formatter.close)
    base_messages = _coding_messages(request, verification, active_case_ids, task_scope)
    ready = False
    blocking_reason = None
    experiments = []
    probe_results = None

    save_source_ref = _source_ref_saver(source_reference, resume_path)

    def save() -> None:
        """Retain source and outcomes before the next fallible external operation."""
        state.pending_review_sha256 = pending_review_sha
        if verification_job is None:
            if (
                state.verification is not verification
                or not state.verification_policy_sha256
            ):
                state.verification_policy_sha256 = verification_policy(
                    qa_request, verification, profile
                )
            state.verification = verification
        state.verification_revisions = verification_revisions
        save_snapshot(workspace / "checkpoint.json", state, mirror=resume_path)
        save_source_ref()

    # Historical repairs remain auditable. Only new work consumes this cycle.
    cycle_start = max(0, len(verification_revisions) - prepared_revisions)
    allowed_tasks = {
        task.task_id: set(task.requirement_ids) for task in plan.plan.tasks
    }
    protected_paths = frozenset(file.path for file in seeds)
    inherited_plan = plan
    if (
        may_check_inherited
        and task_metadata
        and state.project
        and not any(
            item.task_id == task_metadata.task_id for item in state.project.tasks
        )
    ):
        inherited_plan = plan.model_copy(
            update={
                "plan": plan.plan.model_copy(
                    update={
                        "tasks": [
                            item
                            for item in plan.plan.tasks
                            if item.task_id != task_metadata.task_id
                        ]
                    }
                )
            }
        )

    try:
        if _revalidate_source(
            state, resumed, inherited_plan, profile, source_change, source_guidance
        ):
            report("recovery", "Updating the saved application before testing")
            await _disk_io(save)
        _record_checkpoint_check_reuse(state, resumed)
        while state.attempt <= settings.AIAE_BUILD_REPAIRS:
            provisional = None
            staged_patch = None
            if state.phase == "coding":
                inherited_plan = plan
                if _repair_generated_example(
                    state,
                    task_scope,
                    plan,
                    request,
                    verification,
                    profile,
                    active_case_ids,
                    protected_paths,
                    enabled=bool(settings.AIAE_BUILD_REPAIRS),
                    has_feedback=bool(evidence.review_messages),
                    pending_verification=verification_job is not None,
                ):
                    report(
                        "repair",
                        "Aligned the generated developer test with the approved "
                        "example. Rechecking the saved application.",
                    )
                    await _disk_io(save)
                    continue
                feature_patch = bool(missing_operations and not state.checks)
                if feature_patch:
                    report(
                        "coding", "Implementing new operations on the saved application"
                    )
                elif state.project is None:
                    report("coding", "Generating application files")
                else:
                    report("repair", f"Repairing application: attempt {state.attempt}")
                current = replace(
                    request,
                    messages=base_messages
                    + (
                        (
                            AIMessage(
                                role="assistant", text=prompt_project(state.project)
                            ),
                            AIMessage(
                                role="user",
                                text=render_prompt(
                                    "build/drafting_messages",
                                    "repair_source_using_this_evidence_keep_verification",
                                    state_feedback=state.feedback,
                                ),
                            ),
                        )
                        if state.project
                        and state.feedback
                        and (coding_workspace is None or profile is None)
                        else ()
                    ),
                )

                async def canonicalize(
                    value: BuildProject, *, validate_lint: bool = False
                ) -> BuildProject:
                    """Attach protected assets and format source before validation."""
                    value = attach_runtime_seeds(value, seeds)
                    value = await format_project(
                        value,
                        profile,
                        image_id,
                        settings.AIAE_BUILD_ROOT,
                        validate_lint=validate_lint,
                        session=formatter,
                    )
                    return reuse_approved_preview(value, evidence)

                async def validate(
                    value: BaseModel, *, for_repair: bool = False
                ) -> None:
                    """Verify structured repairs against the formatted product."""
                    product = await canonicalize(
                        BuildProject.model_validate(value), validate_lint=True
                    )
                    validate_project(product, plan, profile)
                    if for_repair and state.checks:
                        reject_repeated_source_failure(
                            files_hash(product.files),
                            state.checks[-1],
                            [*(previous.checks if previous else ()), *state.checks],
                            active_case_ids=active_case_ids,
                        )
                    if (
                        for_repair
                        and source_change
                        and source_change.outstanding(product)
                    ):
                        raise _UnchangedRevisionSource(source_guidance)

                validate_repair = partial(validate, for_repair=True)

                async def retain_tool_source(
                    value: BuildProject, observation: dict | None
                ) -> None:
                    """Save accepted source before the next fallible operation."""
                    state.project = value
                    if observation is not None:
                        report("coding_tools", coding_activity(observation))
                        state.coding_observations.append(
                            observation | {"coding_attempt": state.attempt}
                        )
                    await _disk_io(save)

                if coding_workspace is not None and profile is not None:
                    review = _pending_review(state, verification, previous)
                    reviewed_base = state.project
                    validate_finish = _finish_validator(
                        validate_repair if state.checks else validate,
                        profile,
                        verification,
                        active_case_ids,
                        reviewed=reviewed_base,
                        review=review,
                    )
                    journal = workspace / f"coding-session-{state.attempt}.json"
                    recovery_journal = (
                        workspace / f"coding-recovery-{state.attempt}.json"
                    )

                    async def repair_saved_source(
                        project: BuildProject,
                        instruction: str,
                        checkpoint: str,
                        *,
                        checked_suite: VerificationSuite = verification,
                        validate_repair: Callable[
                            [BaseModel], Awaitable[None]
                        ] = validate_repair,
                        current: AIRequest = current,
                        selected_cases: set[str] | None = None,
                        base_messages: tuple[AIMessage, ...] = base_messages,
                    ) -> BuildProject:
                        """Patch the saved candidate without changing verification."""
                        protected = protected_paths | {"prototype.html"}
                        feedback = AIMessage(role="user", text=instruction)
                        # Give direct feature patches the same one-time route hint
                        # as tool-assisted edits, before a full native check.
                        validate_patch = (
                            _finish_validator(
                                validate_repair, profile, checked_suite, selected_cases
                            )
                            if selected_cases
                            else validate_repair
                        )
                        try:
                            return await repair_project(
                                provider,
                                replace(
                                    _adaptive_repair_request(current),
                                    messages=(
                                        *base_messages,
                                        AIMessage(
                                            role="assistant",
                                            text=prompt_project(project),
                                        ),
                                        feedback,
                                    ),
                                ),
                                project,
                                validate_patch,
                                allowed_tasks=allowed_tasks,
                                protected_paths=protected,
                                selected_cases=selected_cases,
                                parallel_feature=bool(
                                    settings.AIAE_BUILD_PARALLEL_FEATURES
                                    and selected_cases
                                    and profile.id == "react-fastapi"
                                    and task_scope
                                    and task_scope.task.ui_impact == "screens"
                                    and not source_change
                                    and not evidence.review_messages
                                    and build_capacity(
                                        provider,
                                        gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
                                    )
                                    >= 2
                                    and coding_api_operations(
                                        checked_suite, selected_cases
                                    )
                                ),
                                repair_checkpoint=workspace
                                / f"{checkpoint}-{state.attempt}.json",
                            )
                        except ProviderUnavailableError as repair_error:
                            retry_with_anchors = (
                                repair_error.error_code == "provider_output_truncated"
                                or repair_error.rejected_build_checkpoint is not None
                            )
                            if (
                                not retry_with_anchors
                                or not state.checks
                                or state.checks[-1].project_sha256
                                != files_hash(project.files)
                            ):
                                raise
                            checked = state.checks[-1]
                            if checked.passed:
                                review = _pending_review(state, checked_suite, previous)
                                if review is None:
                                    raise
                                paths = _review_edit_paths(project, review, protected)
                            else:
                                diagnosis = (
                                    state.diagnoses[-1] if state.diagnoses else None
                                )
                                if (
                                    diagnosis is None
                                    or diagnosis.category != "application"
                                    or diagnosis.model_dump_json() not in state.feedback
                                ):
                                    raise
                                paths = set(diagnosis.affected_paths)
                            if (
                                not paths
                                or not paths
                                <= {f.path for f in project.files} - protected
                            ):
                                raise
                        report(
                            "repair",
                            "Applying focused edits to the source files with findings",
                        )
                        checked_source = state.checks[-1].project_sha256
                        return await repair_diagnosed_source(
                            provider,
                            replace(
                                _adaptive_repair_request(current),
                                messages=(*base_messages, feedback),
                            ),
                            project,
                            paths,
                            validate_repair,
                            allowed_tasks=allowed_tasks,
                            protected_paths=protected,
                            repair_checkpoint=(
                                workspace
                                / f"{checkpoint}-{state.attempt}-{checked_source}.json"
                            ),
                        )

                    repairing_task = bool(
                        state.checks
                        and state.project
                        and (
                            not task_id
                            or any(t.task_id == task_id for t in state.project.tasks)
                        )
                    )
                    direct_repair = (
                        repairing_task
                        and not source_change
                        and not evidence.review_messages
                        and not journal.is_file()
                    )

                    async def run_coder(
                        current: AIRequest = current,
                        base_messages: tuple[AIMessage, ...] = base_messages,
                        verification: VerificationSuite = verification,
                        journal: Path = journal,
                        recovery_journal: Path = recovery_journal,
                        validate_finish: Callable[
                            [BuildProject], Awaitable[None]
                        ] = validate_finish,
                        *,
                        edit_errors: str = "",
                        repairing_task: bool = repairing_task,
                        review: BuildReview | None = review,
                        direct_repair: bool = direct_repair,
                    ) -> BuildProject:
                        """Resume this attempt with its frozen prompt and journal."""
                        nonlocal scaffold
                        feedback = (
                            _review_patch_feedback(review)
                            if review and direct_repair
                            else state.feedback
                        )
                        active_journal = journal
                        if edit_errors:
                            active_journal = recovery_journal
                            feedback += "\n\nPrevious tool feedback:\n" + edit_errors
                        generation = replace(
                            current,
                            messages=base_messages
                            + (
                                (AIMessage(role="user", text=feedback),)
                                if feedback
                                else ()
                            ),
                        )
                        if (
                            task_metadata
                            and not repairing_task
                            and not feedback
                            and not source_change
                            and not evidence.review_messages
                        ):
                            generation = _generation_request(
                                generation, verification, plan, task_metadata
                            )
                        parallel_expand = None
                        if (
                            settings.AIAE_BUILD_PARALLEL_FEATURES
                            and state.project is None
                            and not repairing_task
                            and not feedback
                            and profile.id == "react-fastapi"
                            and task_id
                            and build_capacity(
                                provider,
                                gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY,
                            )
                            >= 2
                        ):

                            async def parallel_expand(
                                seed: BuildProject,
                                generation: AIRequest = generation,
                            ) -> BuildProject | None:
                                """Expand backend and frontend modules in parallel."""
                                from core.v1.services.build.editing import (
                                    FeaturePatch,
                                    _parallel_feature,
                                    apply_repair,
                                )

                                # Use the same active cases, design and visual
                                # evidence as the tool-enabled coder. Both sides
                                # receive the complete seed and API contract.
                                context = (
                                    stable_build_prefix(repair_context(generation))
                                    if task_metadata and task_metadata.active_test_ids
                                    else generation
                                )
                                expand_req = replace(
                                    context,
                                    response_schema=FeaturePatch,
                                    system_instruction=generation.system_instruction
                                    + "\n\n"
                                    + load_agent_prompt(AgentPromptName.BUILD_REPAIR),
                                    messages=(
                                        *generation.messages,
                                        AIMessage(
                                            role="assistant",
                                            text=prompt_project(seed),
                                        ),
                                        AIMessage(
                                            role="user",
                                            text=render_prompt(
                                                "build/drafting_messages",
                                                "parallel_expand",
                                            ),
                                        ),
                                    ),
                                )
                                try:
                                    combined = await _parallel_feature(
                                        provider,
                                        expand_req,
                                        seed,
                                        task_id,
                                        allowed_tasks,
                                        protected_paths | {"prototype.html"},
                                    )
                                    return apply_repair(
                                        seed,
                                        combined,
                                        allowed_tasks=allowed_tasks,
                                        protected_paths=protected_paths
                                        | {"prototype.html"},
                                    )
                                except ValueError:
                                    return None
                                except ProviderUnavailableError as exc:
                                    if exc.error_code in {
                                        "provider_invalid_response",
                                        "provider_output_truncated",
                                    }:
                                        return None
                                    raise

                        coding_workspace.prewarm(settings.AIAE_BUILD_TIMEOUT_SECONDS)
                        ahead = None
                        if profile.formatter_entrypoint:
                            ahead = FormatAhead(canonicalize)
                            verification_work.push_async_callback(ahead.close)
                        seed_job, scaffold = scaffold, None
                        if seed_job and (
                            resumed
                            or state.project
                            or active_journal.exists()
                            or feedback
                            or verification.contract != scaffold_contract
                            or active_case_ids != set(task_metadata.active_test_ids)
                        ):
                            await _stop_verification(seed_job)
                            seed_job = None
                        return await code_with_tools(
                            provider,
                            generation,
                            state.project,
                            profile,
                            coding_workspace,
                            settings,
                            active_journal,
                            ahead or canonicalize,
                            validate_finish,
                            retain_tool_source,
                            allowed_tasks=allowed_tasks,
                            protected_paths=protected_paths | {"prototype.html"},
                            recover_edits=bool(edit_errors),
                            check_inputs_sha256=check_binding(
                                evidence.system_version_id,
                                evidence.fingerprint,
                                verification,
                            ),
                            project_memory=previous.project_memory if previous else [],
                            dependencies=tuple(task_scope.task.depends_on)
                            if task_scope
                            else (),
                            parallel_expand=parallel_expand,
                            prepared_draft=seed_job,
                            repair_turn_limit=(
                                settings.AIAE_BUILD_AGENT_REPAIR_TURNS
                                if repairing_task
                                or (
                                    edit_errors
                                    and _unedited_feature_cases(
                                        state, previous, added_cases
                                    )
                                )
                                else None
                            ),
                            prior_observations=tuple(
                                row
                                for row in state.coding_observations[-12:]
                                if edit_errors
                                or row.get("coding_attempt") != state.attempt
                            )
                            or (
                                tuple(previous.coding_observations[-12:])
                                if previous and saved_diagnosis and state.attempt == 0
                                else ()
                            ),
                        )

                    try:
                        if (
                            journal.is_file()
                            and (
                                workspace / f"source-draft-{state.attempt}.json"
                            ).is_file()
                            and state.project is not None
                            and state.checks
                            and files_hash(state.project.files)
                            != state.checks[-1].project_sha256
                        ):
                            raise CodingStalled("A saved edit is ready to check.")
                        if (
                            recovery_journal.is_file()
                            or journal.is_file()
                            and stalled_turns(
                                await asyncio.to_thread(CodingJournal(journal).load),
                                settings.AIAE_BUILD_AGENT_STALL_TURNS,
                            )
                            >= settings.AIAE_BUILD_AGENT_STALL_TURNS
                        ):
                            raise CodingStalled("The saved tool loop stalled.")
                        paths = _focused_paths(
                            state, verification, protected_paths | {"prototype.html"}
                        )
                        patch_review = False
                        if review and state.project:
                            protected = protected_paths | {"prototype.html"}
                            paths = _local_review_paths(
                                state.project, review, protected
                            )
                            if not paths:
                                patch_review = _review_patch_fits(state.project)
                        if (
                            feature_patch
                            and state.project
                            and not journal.is_file()
                            and _review_patch_fits(state.project)
                        ):
                            try:
                                state.project = await repair_saved_source(
                                    state.project,
                                    state.feedback,
                                    "feature-patch",
                                    selected_cases=added_cases,
                                )
                            except ProviderUnavailableError as exc:
                                if exc.error_code not in {
                                    "provider_invalid_response",
                                    "provider_output_truncated",
                                }:
                                    raise
                                state.project = await run_coder()
                        elif direct_repair and (patch_review or paths):
                            assert state.project is not None
                            try:
                                if patch_review:
                                    report(
                                        "repair", "Patching the saved review findings"
                                    )
                                    state.project = await repair_saved_source(
                                        state.project,
                                        _review_patch_feedback(review),
                                        f"review-patch-{review.project_sha256}",
                                    )
                                else:
                                    checked_sha = state.checks[-1].project_sha256
                                    checkpoint = (
                                        f"checked-edit-{state.attempt}-"
                                        f"{checked_sha}.json"
                                    )
                                    state.project = await repair_diagnosed_source(
                                        provider,
                                        replace(
                                            source_gate_context(current)
                                            if source_gate_failure(state.checks[-1])
                                            else current,
                                            messages=(
                                                *base_messages,
                                                AIMessage(
                                                    role="user",
                                                    text=_review_patch_feedback(review)
                                                    if review
                                                    else state.feedback,
                                                ),
                                            ),
                                        ),
                                        state.project,
                                        paths,
                                        validate_repair,
                                        allowed_tasks=allowed_tasks,
                                        protected_paths=protected_paths
                                        | {"prototype.html"},
                                        repair_checkpoint=workspace / checkpoint,
                                        repair_cases=(
                                            None
                                            if review
                                            else _failed_repair_cases(
                                                state.checks[-1], verification
                                            )
                                        ),
                                    )
                            except ProviderUnavailableError as exc:
                                if exc.error_code not in {
                                    "provider_invalid_response",
                                    "provider_output_truncated",
                                }:
                                    raise
                                state.project = await run_coder()
                        else:
                            state.project = await run_coder()
                    except (CodingStalled, TimeoutError) as error:
                        if state.project is None:
                            raise
                        if (
                            isinstance(error, CodingStalled)
                            and not state.checks
                            and (edit_errors := rejected_edit_feedback(journal))
                        ):
                            report(
                                "recovery",
                                "Recovering the edit against the saved files "
                                "before testing",
                            )
                            try:
                                state.project = await run_coder(edit_errors=edit_errors)
                            except (CodingStalled, TimeoutError) as recovery_error:
                                # The tool loop saves each accepted edit. An unfinished
                                # but valid candidate can still run independent checks.
                                error = recovery_error
                        unchanged_revision = (
                            previous is not None
                            and previous.status == "checks_passed"
                            and bool(evidence.review_messages)
                            and state.project.files == previous.project.files
                        )
                        needs_patch = bool(state.checks) or unchanged_revision
                        if needs_patch and state.checks and not unchanged_revision:
                            source_hash = files_hash(state.project.files)
                            if all(
                                c.project_sha256 != source_hash for c in state.checks
                            ):
                                try:
                                    await validate(state.project)
                                except ValueError:
                                    pass
                                else:
                                    # A turn limit can interrupt the coder before
                                    # it reaches the files named by the reviewer.
                                    needs_patch = bool(
                                        _untouched_review_files(
                                            reviewed_base, review, state.project
                                        )
                                    )
                        if isinstance(error, CodingStalled) and needs_patch:
                            report(
                                "repair",
                                (
                                    "Applying the scoped reviewer correction"
                                    if unchanged_revision or state.checks[-1].passed
                                    else "Applying a targeted repair from failed checks"
                                ),
                            )
                            state.project = await repair_saved_source(
                                state.project,
                                render_prompt(
                                    "build/drafting_messages",
                                    "apply_the_smallest_repair_based_on_the",
                                    state_feedback=state.feedback,
                                ),
                                "source-draft",
                            )
                        try:
                            await validate(state.project)
                        except ValueError as invalid_source:
                            if not isinstance(error, CodingStalled) or state.checks:
                                raise error from None
                            report(
                                "recovery",
                                "Repairing the saved source using the rejected edits",
                            )
                            feature_cases = _unedited_feature_cases(
                                state, previous, added_cases
                            )
                            state.project = await repair_saved_source(
                                state.project,
                                render_prompt(
                                    "build/drafting_messages",
                                    "recover_stalled_source",
                                    validation_error=str(invalid_source),
                                    edit_errors="\n\n".join(
                                        filter(
                                            None,
                                            (
                                                state.feedback if feature_cases else "",
                                                rejected_edit_feedback(journal),
                                                rejected_edit_feedback(
                                                    recovery_journal
                                                ),
                                            ),
                                        )
                                    ),
                                ),
                                "source-recovery",
                                selected_cases=feature_cases,
                            )
                            await _disk_io(save)
                        report("checks", "Checking the saved code before continuing")
                    if source_change and source_change.outstanding(state.project):
                        report(
                            "repair",
                            "Applying the requested application source correction",
                        )
                        state.project = await repair_saved_source(
                            state.project, source_guidance, "source-draft"
                        )
                else:
                    state.project = (
                        BuildProject.model_validate(
                            await generate_checked(
                                provider,
                                prototype_context(
                                    current, include_visual_reference=True
                                ),
                                validate_repair,
                                repair_checkpoint=workspace
                                / f"source-draft-{state.attempt}.json",
                                regenerate_on_repeat=True,
                            )
                        )
                        if state.project is None
                        else await repair_project(
                            provider,
                            _adaptive_repair_request(current),
                            state.project,
                            validate_repair,
                            allowed_tasks=allowed_tasks if task_scope else None,
                            protected_paths=protected_paths,
                            repair_checkpoint=workspace
                            / f"source-draft-{state.attempt}.json",
                        )
                    )
                state.project = await canonicalize(state.project)
                validate_project(state.project, plan, profile)
                state.phase = "checks"
                await _disk_io(save)
            assert state.project is not None
            if state.phase == "checks":
                if (
                    previous
                    and task_metadata
                    and task_metadata.mode == "implementation"
                    and not requalify_head
                ):
                    state.project = link_task_edits(
                        state.project,
                        previous.project,
                        task_metadata.task_id,
                        protected_paths,
                    )
                if profile and profile.id == "react-fastapi":
                    normalized = normalize_python_layout(state.project, protected_paths)
                    if normalized is not state.project:
                        report("checks", "Formatting Python source before testing")
                        state.project = await format_project(
                            normalized, profile, image_id, settings.AIAE_BUILD_ROOT
                        )
                        validate_project(state.project, inherited_plan, profile)
                        await _disk_io(save)
                if verification_job is not None:
                    if not verification_job.done():
                        report(
                            "verification", "Finishing the remaining acceptance tests"
                        )
                    verification = await verification_job
                    validate_suite(verification, case_ids, requirements, profile)
                    validate_case_links(verification, request.sources)
                    verification_job = None
                    base_messages = _coding_messages(
                        request, verification, active_case_ids, task_scope
                    )
                    await _disk_io(save)
                if _unchanged_application_failure(
                    state, verification, image_id, profile
                ):
                    blocking_reason = (
                        "The repair returned the same source and tests "
                        "as the diagnosed failure."
                    )
                    report(
                        "recovery",
                        "Retaining the failure evidence for the unchanged code",
                    )
                    break
                passing_check = None
                if (
                    not state.checks
                    and not state.requires_fresh_check
                    and previous is not None
                    and evidence.review_messages
                    and state.project.files == previous.project.files
                ):
                    passing_check = _reusable_build_check(
                        previous,
                        verification,
                        profile,
                        image_id,
                        active_case_ids,
                        passing_revision=True,
                    )
                if passing_check is not None:
                    record_build_reuse("native_checks", test_execution=True)
                    report(
                        "checks", "Reusing passing checks for the same source and tests"
                    )
                    state.checks.append(passing_check)
                else:
                    early_review = None
                    durations = (
                        _acceptance_history(state, task_scope)
                        if profile.id == "react-fastapi" and active_case_ids
                        else {}
                    )
                    if (
                        task_metadata
                        and task_metadata.mode == "implementation"
                        and profile.id == "react-fastapi"
                        and inherited_plan is plan
                        and not evidence.review_messages
                        and not task_metadata.revision_review
                        and active_case_ids
                        and parallel_acceptance(
                            [
                                case.test_name
                                for case in verification.cases
                                if case.test_id in active_case_ids
                            ],
                            durations,
                        )
                    ):

                        async def early_review(
                            suite: VerificationSuite = verification,
                            messages: tuple[AIMessage, ...] = base_messages,
                        ) -> tuple[BuildReview, bool]:
                            """Review frozen source and stage any eligible repair."""
                            nonlocal staged_patch, provisional
                            snapshot = state.project
                            assert snapshot is not None
                            assessment, ready = await review_candidate(
                                provider,
                                request,
                                snapshot,
                                None,
                                suite,
                                profile,
                                previous=previous,
                                cache_root=workspace.parent,
                                repair_reviews=_repair_review_history(state, previous),
                            )
                            if (
                                settings.AIAE_BUILD_AGENT_ENABLED
                                and state.attempt < settings.AIAE_BUILD_REPAIRS
                                and not source_change
                                and not ready
                            ):
                                provisional = assessment
                                staged_patch = await _prepare_review_patch(
                                    provider,
                                    replace(request, messages=messages),
                                    snapshot,
                                    assessment,
                                    allowed_tasks,
                                    protected_paths | {"prototype.html"},
                                )
                            return assessment, ready

                    completed_review = await _run_build_checks(
                        state,
                        runner,
                        verification,
                        workspace,
                        active_case_ids,
                        report,
                        task_scope=task_scope,
                        source_review=early_review,
                        case_durations=durations,
                    )
                    provisional = completed_review or provisional
                _retain_source_findings(state, provisional)
                state.requires_fresh_check = False
                state.phase = "assessment"
                await _disk_io(save)
            result = state.checks[-1]
            state.feedback = review_feedback(result)
            fixture_diagnosis = None
            if result.passed:
                # For new task implementations both checks consume the same
                # passing snapshot. Revisions and inherited task mappings need
                # the review decision first. Never speculate against those.
                assert state.project is not None
                sensitivity_suite = _probe_suite(verification, task_scope)
                probe_due = not (
                    task_metadata
                    and task_metadata.pending_test_ids
                    and not (previous and previous.status == "checks_failed")
                )
                probe = None
                if (
                    probe_due
                    and settings.AIAE_BUILD_VERIFICATION_PROBES
                    and sensitivity_suite.cases
                    and task_metadata
                    and task_metadata.mode == "implementation"
                    and inherited_plan is plan
                    and not evidence.review_messages
                    and not task_metadata.revision_review
                    and profile.id == "react-fastapi"
                    and _can_overlap_probe(
                        state, runner, verification, active_case_ids, provisional
                    )
                ):
                    probe = partial(
                        assess_verification,
                        provider,
                        request,
                        state.project,
                        sensitivity_suite,
                        runner,
                        workspace,
                        settings.AIAE_BUILD_VERIFICATION_PROBES,
                        previous=previous,
                    )
                report(
                    "review",
                    "Reviewing code and checking test sensitivity"
                    if probe
                    else "Reviewing application behaviour and code",
                )
                try:
                    review_attempt = partial(
                        _review_build_attempt,
                        provider,
                        request,
                        state,
                        verification,
                        profile,
                        evidence.review_messages,
                        workspace,
                        save,
                        previous_candidate=previous,
                        **({"source_review": provisional} if provisional else {}),
                        **(
                            {"revision_review": task_scope.revision_review}
                            if task_scope and task_scope.revision_review
                            else {}
                        ),
                    )
                    ready, probe_results = await _review_with_probe(
                        review_attempt, probe, report
                    )
                except FixtureCorrectionRequired as error:
                    fixture_diagnosis = error.diagnosis
                if ready:
                    if inherited_plan is not plan and task_metadata:
                        assert state.reviews
                        mapping = _inherited_implementation(
                            task_metadata, state.reviews[-1]
                        )
                        state.project = state.project.model_copy(
                            update={"tasks": [*state.project.tasks, mapping]}
                        )
                        validate_project(state.project, plan, profile)
                        await _disk_io(save)
                    break
                if fixture_diagnosis is None:
                    report(
                        "code_review_changes",
                        "Tests passed. Code review requested changes.",
                    )
                    if (
                        staged_patch is not None
                        and provisional is not None
                        and (pending := _pending_review(state, verification, previous))
                        and pending.assessment == provisional.assessment
                    ):
                        candidate = await format_project(
                            staged_patch, profile, image_id, settings.AIAE_BUILD_ROOT
                        )
                        candidate = reuse_approved_preview(candidate, evidence)
                        try:
                            validate_project(candidate, plan, profile)
                        except ValueError:
                            pass
                        else:
                            report("repair", "Applying the prepared review patch")
                            state.project = candidate
                            state.attempt += 1
                            state.phase = "checks"
                            await _disk_io(save)
                            continue
                    if state.attempt < settings.AIAE_BUILD_REPAIRS:
                        report(
                            "recovery",
                            "Updating the application to address code review findings",
                        )
            if not result.passed or fixture_diagnosis is not None:
                stalled_verification = (
                    not result.passed
                    and repeated_verification_failure(
                        [*(cycle_prior.checks if cycle_prior else ()), *state.checks],
                        verification_revisions,
                        task_id,
                    )
                )
                if (
                    stalled_verification
                    and state.attempt >= settings.AIAE_BUILD_REPAIRS
                ):
                    blocking_reason = VERIFICATION_REPAIR_STALLED
                    report("recovery", blocking_reason)
                    break
                if not result.passed and (
                    locator_gaps := browser_locator_gaps(
                        result, verification, state.project
                    )
                ):
                    state.feedback += "\n" + locator_gaps
                report(
                    "diagnosis",
                    "Rechecking whether the failed test reveals an application defect"
                    if stalled_verification
                    else "Identifying the source, test or environment failure",
                )
                prepared = None

                async def validate_diagnosed_repair(
                    repair: ProjectRepair, failed_check: BuildCheck = result
                ) -> None:
                    """Validate a gate patch under the original source policy."""
                    nonlocal prepared
                    candidate = apply_repair(
                        state.project,
                        repair,
                        allowed_tasks=allowed_tasks if task_scope else None,
                        protected_paths=protected_paths,
                    )
                    candidate = await format_project(
                        candidate, profile, image_id, settings.AIAE_BUILD_ROOT
                    )
                    candidate = reuse_approved_preview(candidate, evidence)
                    validate_project(candidate, plan, profile)
                    reject_repeated_source_failure(
                        files_hash(candidate.files),
                        failed_check,
                        [*(previous.checks if previous else ()), *state.checks],
                        active_case_ids=active_case_ids,
                    )
                    prepared = candidate

                diagnosis = fixture_diagnosis or await diagnose_failure(
                    provider,
                    request,
                    state.project,
                    result,
                    verification,
                    focused=stalled_verification,
                    cache_root=settings.AIAE_BUILD_ROOT,
                    verification_revision=verification_revisions[-1]
                    if verification_revisions
                    else None,
                    **(
                        {"check_repair": validate_diagnosed_repair}
                        if source_gate_failure(result)
                        and state.attempt < settings.AIAE_BUILD_REPAIRS
                        else {}
                    ),
                )
                if (
                    diagnosis.category == "application"
                    and provisional is not None
                    and provisional.project_sha256 == result.project_sha256
                    and provisional.assessment.verdict == "needs_attention"
                ):
                    paths = _review_edit_paths(
                        state.project, provisional, protected_paths
                    )
                    diagnosis.affected_paths = list(
                        dict.fromkeys([*diagnosis.affected_paths, *sorted(paths)])
                    )[:20]
                    state.feedback += "\n" + _review_patch_feedback(provisional)
                state.diagnoses.append(diagnosis)
                if fixture_diagnosis is None:
                    state.feedback += (
                        "\nEvidence-based diagnosis:\n" + diagnosis.model_dump_json()
                    )
                await _disk_io(save)
                check_label = f"Check run {result.attempt + 1}"
                if diagnosis.category == "transient" and state.transient_retries == 0:
                    report(
                        "recovery",
                        f"{check_label} hit a temporary error. "
                        "Rerunning checks on the saved code",
                    )
                    state.transient_retries += 1
                    state.phase = "checks"
                    await _disk_io(save)
                    continue
                if stalled_verification and diagnosis.category != "application":
                    blocking_reason = VERIFICATION_REPAIR_STALLED
                    report("recovery", blocking_reason)
                    break
                if diagnosis.category == "verification":
                    pause = _verification_pause_reason(
                        verification_revisions[cycle_start:],
                        task_id,
                        settings,
                        diagnosis.affected_paths,
                    )
                    if pause is not None:
                        blocking_reason = "verification: " + pause
                        report("recovery", pause)
                        break
                    if not fixture_diagnosis and profile.id == "react-fastapi":
                        related = related_click_files(
                            verification, diagnosis, result.failed_test_names
                        )
                        for path in related:
                            if len(diagnosis.affected_paths) >= 8:
                                break
                            if can_repair_verification(
                                verification_revisions[cycle_start:],
                                task_id,
                                settings,
                                [path],
                            ):
                                diagnosis.affected_paths.append(path)
                        if related:
                            await _disk_io(save)
                    report(
                        "verification_revision",
                        f"{check_label} found a test defect. "
                        "Correcting the test and keeping the saved code",
                    )
                    failed = BuildBundle(
                        prompt_version=request.prompt_version,
                        inputs=input_manifest(evidence),
                        status="checks_failed",
                        project=state.project,
                        verification=verification,
                        checks=state.checks,
                        diagnoses=state.diagnoses,
                        model_calls=len(provider.calls),
                        latency_ms=int((perf_counter() - started) * 1000),
                        workspace_key=state.workspace_key,
                        runtime=profile,
                        verification_revisions=verification_revisions,
                    )
                    try:
                        verification, revision = await revise_verification(
                            provider,
                            request,
                            failed,
                            case_ids,
                            requirements,
                            profile,
                            settings.AIAE_BUILD_ROOT / "verification-revisions",
                            **(
                                {"require_all_paths": True} if fixture_diagnosis else {}
                            ),
                        )
                    except VerificationRepairDeclined as decline:
                        diagnosis = await _reassess_declined_repair(
                            provider, request, failed, decline, report
                        )
                        state.diagnoses.append(diagnosis)
                        state.feedback = (
                            review_feedback(result)
                            + "\nReassessed diagnosis:\n"
                            + diagnosis.model_dump_json()
                        )
                        await _disk_io(save)
                    except ProviderUnavailableError as error:
                        if error.error_code != "provider_invalid_response":
                            raise
                        pause = (
                            "The proposed acceptance-test correction did not pass "
                            "validation. The saved test and application are available "
                            "for review."
                        )
                        blocking_reason = "verification: " + pause
                        report("recovery", pause)
                        break
                    else:
                        verification_revisions.append(
                            revision.model_copy(update={"task_id": task_id})
                        )
                        report(
                            "verification_revision",
                            "Saved acceptance-test correction. Rerunning checks on "
                            "the same application.",
                        )
                        base_messages = _coding_messages(
                            request, verification, active_case_ids, task_scope
                        )
                        state.requires_fresh_check = True
                        state.phase = "checks"
                        await _disk_io(save)
                        continue
                if diagnosis.category != "application":
                    report(
                        "recovery",
                        f"{check_label} stopped automatic repair "
                        f"after a {diagnosis.category} diagnosis",
                    )
                    blocking_reason = diagnosis.category + ": " + diagnosis.explanation
                    break
                if state.attempt < settings.AIAE_BUILD_REPAIRS:
                    report(
                        "recovery",
                        f"{check_label} found an application defect. "
                        "Repairing the code before checking again",
                    )
                if prepared is not None:
                    state.project = prepared
                    state.attempt += 1
                    state.phase = "checks"
                    await _disk_io(save)
                    continue
            state.attempt += 1
            state.phase = "coding"
            await _disk_io(save)
        if (
            ready
            and probe_due
            and settings.AIAE_BUILD_VERIFICATION_PROBES
            and sensitivity_suite.cases
        ):
            assert state.project is not None
            if probe_results is not None:
                experiments = probe_results
            else:
                report(
                    "sensitivity",
                    "Checking that acceptance tests detect a model-designed fault",
                )
                experiments = await assess_verification(
                    provider,
                    request,
                    state.project,
                    sensitivity_suite,
                    runner,
                    workspace,
                    settings.AIAE_BUILD_VERIFICATION_PROBES,
                    previous=previous,
                )
            unresolved = [item for item in experiments if not item.detected]
            if (
                unresolved
                and settings.AIAE_BUILD_QA_REPAIR_ENABLED
                and settings.AIAE_BUILD_QA_REPAIR_LIMIT
                and not (task_scope and task_scope.revision_review)
                and (
                    repaired := strengthen_developer_test(
                        state.project,
                        verification,
                        state.checks[-1],
                        unresolved,
                        profile,
                        protected_paths,
                    )
                )
                is not None
            ):
                report(
                    "verification_revision",
                    "Rechecking a stronger developer assertion against the same fault",
                )
                replayed = await assess_verification(
                    provider,
                    request,
                    repaired,
                    sensitivity_suite,
                    runner,
                    workspace,
                    settings.AIAE_BUILD_VERIFICATION_PROBES,
                    replay_from=(state.project, experiments),
                )
                if all(item.detected for item in replayed):
                    candidate = state.model_copy(
                        update={
                            "project": repaired,
                            "checks": state.checks.copy(),
                            "reviews": state.reviews.copy(),
                            "requires_fresh_check": True,
                        }
                    )
                    await _run_build_checks(
                        candidate,
                        runner,
                        verification,
                        workspace,
                        active_case_ids,
                        report,
                    )
                    if candidate.checks[-1].passed:
                        report(
                            "review",
                            "Reviewing the candidate with the strengthened test",
                        )
                        if await _review_build_attempt(
                            provider,
                            request,
                            candidate,
                            verification,
                            profile,
                            evidence.review_messages,
                            workspace,
                            lambda: None,
                            previous_candidate=previous,
                        ):
                            state = candidate
                            experiments = replayed
                            unresolved = []
            if unresolved:
                ready = False
                blocking_reason = (
                    "Verification sensitivity was not demonstrated; review the "
                    "saved negative control before changing application code."
                )
                diagnosis = control_diagnosis(verification, unresolved)
                if diagnosis is not None:
                    state.diagnoses.append(diagnosis)
                    blocking_reason = "verification: " + diagnosis.explanation
    except BaseException as error:
        timings[active_step] = timings.get(active_step, 0) + int(
            (perf_counter() - step_started) * 1000
        )
        for key, value in timings.items():
            state.stage_timings_ms[key] = state.stage_timings_ms.get(key, 0) + value
        state.elapsed_ms += int((perf_counter() - started) * 1000)
        state.model_requests.extend(provider.calls)
        state.generation_feedback.extend(provider.feedback)
        await _disk_io(save)
        if (
            isinstance(error, ProviderUnavailableError)
            and not isinstance(error, SavedBuildRepairError)
            and isinstance(error.__cause__, _UnchangedRevisionSource)
            and source_change is not None
        ):
            raise BuildChecksFailedError(
                "The requested application change is still open. "
                "Source repair returned the same reviewed files.",
                task_id=task_id,
                repair_key=hashlib.sha256(
                    f"{task_id}:{evidence.fingerprint}:application_revision".encode()
                ).hexdigest(),
                candidate_key=hashlib.sha256(
                    (
                        f"{task_id}:{source_change.rejected_sha256}:"
                        f"{files_hash(verification.files)}"
                    ).encode()
                ).hexdigest(),
            ) from error
        raise
    finally:
        if coding_workspace is not None:
            await coding_workspace.close()
    assert state.project is not None
    if not ready and blocking_reason is None:
        blocking_reason = (
            "Source repair budget exhausted; inspect saved execution evidence."
        )
        report("recovery", "Saving the remaining findings and repair history")
    report(
        "completed",
        "Build checks passed"
        if ready
        else "Checks still need repair. Results and diagnosis are saved.",
    )
    calls = state.model_requests + provider.calls
    for key, value in state.stage_timings_ms.items():
        timings[key] = timings.get(key, 0) + value
    invocation_ms = int((perf_counter() - started) * 1000)
    bundle = BuildBundle(
        prompt_version=request.prompt_version,
        inputs=input_manifest(evidence),
        status="checks_passed" if ready else "checks_failed",
        project=state.project,
        verification=verification,
        deferred_cases=deferred,
        verification_policy_sha256=verification_policy(
            qa_request, verification, profile
        ),
        checks=state.checks,
        reviews=state.reviews,
        diagnoses=state.diagnoses,
        verification_experiments=experiments,
        blocking_reason=blocking_reason,
        model_requests=calls,
        stage_timings_ms=timings,
        model_calls=len(calls),
        latency_ms=state.elapsed_ms + invocation_ms,
        invocation_latency_ms=invocation_ms,
        generation_feedback=state.generation_feedback + provider.feedback,
        readiness_assessment=readiness,
        verification_revisions=verification_revisions,
        task_execution=task_metadata,
        resumed=resumed,
        workspace_key=state.workspace_key,
        runtime=profile,
        coding_observations=state.coding_observations,
        repository_baseline=repository_baseline,
    )
    bundle.project_memory = integrated_memory(previous, bundle)
    if handoff is not None:
        handoff.publish(settings.AIAE_BUILD_ROOT, bundle)
    else:
        await _disk_io(save_snapshot, workspace / "build.json", bundle)
    resume_path.unlink(missing_ok=True)
    return AIResult(
        output=bundle,
        provider=usage[0].provider if usage else "checkpoint",
        model=request.model,
        input_token_count=reported_total(r.input_token_count for r in usage),
        output_token_count=reported_total(r.output_token_count for r in usage),
        cached_input_token_count=reported_total(
            r.cached_input_token_count for r in usage
        ),
        latency_ms=bundle.latency_ms,
        response_hash=hashlib.sha256(bundle.model_dump_json().encode()).hexdigest(),
    )
