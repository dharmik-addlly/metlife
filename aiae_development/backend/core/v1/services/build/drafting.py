"""Generate, execute and repair a whole application from approved evidence.

The model writes project-specific code and tests. Tests are independently reviewed
before execution, with the first task's reviewed cases available before coding.
"""

import asyncio
import hashlib
import json
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import AsyncExitStack
from dataclasses import replace
from functools import partial
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import BaseModel

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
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
    rejected_edit_feedback,
    stalled_turns,
)
from core.v1.services.build.coding_contracts import CodingSession
from core.v1.services.build.coding_workspace import CodingWorkspace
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
from core.v1.services.build.formatting import format_project
from core.v1.services.build.model_generation import (
    BuildProvider,
    check_verification,
    generate_checked,
    review_candidate,
    review_feedback,
    visual_review_sources,
)
from core.v1.services.build.native_contract import (
    executed_acceptance_names,
    profile_hash,
)
from core.v1.services.build.prompt_context import prototype_context
from core.v1.services.build.python_layout import normalize_python_layout
from core.v1.services.build.readiness import assess_readiness, readiness_basis
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_seeds import (
    attach_runtime_seeds,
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
    BuildProject,
    BuildReview,
    RevisionReviewScope,
    TaskBuildExecution,
    TaskImplementation,
    VerificationRevision,
    VerificationSuite,
)
from core.v1.services.build.task_handoff import TaskSourceHandoff
from core.v1.services.build.task_scope import TaskBuildScope, coding_contract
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
    validate_project,
    validate_suite,
)
from core.v1.services.build.verification_generation import (
    draft_verification,
    read_reviewed_suite,
    verification_checkpoint,
    verification_policy,
)
from core.v1.services.build.verification_integrity import validate_case_links
from core.v1.services.build.verification_revision import (
    FixtureCorrectionRequired,
    check_inherited_fixtures,
    inherited_test_diagnosis,
    revise_verification,
)
from core.v1.services.build.verification_strength import (
    assess_verification,
    control_diagnosis,
    strengthen_developer_test,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.schemas import PlanningBundle
from core.v1.services.requirements.case_baseline import (
    case_sections,
    post_deployment_cases,
)
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.atomic_files import write_bytes_atomic
from utils.v1.errors import (
    BuildChecksFailedError,
    ProviderUnavailableError,
    SavedBuildRepairError,
)


class _UnchangedRevisionSource(ValueError):
    """Identify a repair that still contains exactly the rejected product files."""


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
                and previous.diagnoses
                and previous.diagnoses[-1].category == "application"
                and check.purpose == "baseline"
                and check.exit_code > 0
                and not check.timed_out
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


async def _run_build_checks(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    verification: VerificationSuite,
    workspace: Path,
    active_case_ids: set[str] | None,
    report: Callable[[str, str], None],
) -> None:
    """Run the required regression once on each candidate, including repairs."""
    assert state.project is not None
    if _can_reuse_reviewed_execution(
        state, runner, verification, workspace, active_case_ids
    ):
        report(
            "checks", "Reusing the passing native run and reassessing its open review"
        )
        return
    if state.native_receipt_origin:
        inherited = _prior_native_check(
            state, runner, verification, workspace, active_case_ids
        )
        state.native_receipt_origin = None
        if inherited is not None:
            report(
                "checks",
                "Reusing the measured test results for this source and test suite",
            )
            check, prior_review = inherited
            state.checks.append(check)
            state.reviews.append(prior_review)
            return
    # An interrupted Docker attempt may already own its directory.
    indices = [
        int(p.name.removeprefix("attempt-"))
        for p in workspace.glob("attempt-*")
        if p.name.removeprefix("attempt-").isdigit()
    ]
    run_index = max([c.attempt for c in state.checks] + indices, default=-1) + 1
    priority_cases = ()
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
        priority_cases = tuple(
            case.test_name
            for case in verification.cases
            if (active_case_ids is None or case.test_id in active_case_ids)
            and case.test_name in prior.failed_test_names
        )
    report(
        "checks",
        "Running application and acceptance tests in an isolated container. "
        "Previously failed cases run first."
        if priority_cases
        else "Running application and acceptance tests in an isolated container",
    )
    args = (state.project, verification, workspace, run_index)
    result = await runner.check(
        *args,
        **({"case_ids": active_case_ids} if active_case_ids is not None else {}),
        **({"priority_cases": priority_cases} if priority_cases else {}),
    )
    state.checks.append(result)
    save_snapshot(workspace / f"check-{run_index}.json", result)


def _needs_native_captures(runner: DockerBuildRunner, project: BuildProject) -> bool:
    """Require the original capture pair on each viewport used for visual review."""
    return (
        runner.visual_review
        and runner.profile is not None
        and runner.profile.id in {"react-fastapi", "python-browser"}
        and any(file.path == "prototype.html" for file in project.files)
    )


def _can_reuse_reviewed_execution(
    state: BuildCheckpoint,
    runner: DockerBuildRunner,
    suite: VerificationSuite,
    workspace: Path,
    active_case_ids: set[str] | None,
) -> bool:
    """Bind an unchanged review retry to its latest actual local native receipt."""
    if state.requires_fresh_check or not state.checks or not state.reviews:
        return False
    check, review = state.checks[-1], state.reviews[-1]
    if (
        not check.passed
        or state.project is None
        or review.attempt != check.attempt
        or review.project_sha256 != check.project_sha256
        or review.assessment.verdict != "needs_attention"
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
    if (
        not selected
        or active_case_ids is not None
        and selected.keys() != active_case_ids
        or check.executed_test_ids != sorted(selected)
        or set(selected.values()) != executed_acceptance_names(check.test_reports)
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
        or state.reviews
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


def _task_instruction(
    task_scope: TaskBuildScope | None, task_metadata: TaskBuildExecution | None
) -> str:
    """Render the approved instruction for whole, incremental or correction builds."""
    if task_scope is None:
        return render_prompt("build/drafting_messages", "task_instruction")
    assert task_metadata is not None
    if task_metadata.mode == "revision":
        return render_prompt(
            "build/drafting_messages",
            "task_instruction_2",
            task_model_dump_json=task_scope.task.model_dump_json(),
        )
    return render_prompt(
        "build/drafting_messages",
        "task_instruction_3",
        task_model_dump_json=task_scope.task.model_dump_json(),
        task_metadata_model_dump_json=task_metadata.model_dump_json(),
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
            **({"previous": previous_candidate} if previous_candidate else {}),
        )
        prior_count = sum(r.attempt == result.attempt for r in state.reviews)
        state.reviews.append(review)
        suffix = f"-assessment-{prior_count + 1}" if prior_count else ""
        save_snapshot(workspace / f"review-{result.attempt}{suffix}.json", review)
        save()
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


async def _stop_verification(task: asyncio.Task[VerificationSuite]) -> None:
    """Cancel and drain the verification task when the Build cannot continue."""
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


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
    plan, case_ids = source_contract(evidence, open_build_decisions(evidence))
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
    readiness = await assess_readiness(
        provider,
        request,
        evidence,
        settings.AIAE_BUILD_ROOT,
        task=task_scope.task if task_scope else None,
        approved_plan=plan,
        completed_task_ids=task_scope.completed_task_ids if task_scope else (),
        deferred_cases=tuple(deferred),
    )
    if readiness:
        reviewed_choices = {
            decision.decision_id: decision.implementation_choice
            for decision in readiness.decisions
            if decision.disposition in {"stakeholder_answer", "engineering_choice"}
        }
        if reviewed_choices:
            answers = json.dumps(reviewed_choices, sort_keys=True)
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
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text=render_prompt(
                        "build/drafting_messages",
                        "reviewed_engineering_choices_and_scope_dispositions",
                        readiness_model_dump_json=readiness.model_dump_json(),
                    ),
                ),
            ),
        )
    if replacement_base_sha:
        previous = replacement_seed
        repository_baseline = {
            "base_sha": replacement_base_sha,
            "mode": "approved_replacement",
        }
    else:
        previous = task_scope.previous if task_scope else previous_build(evidence)
    full_plan = plan
    task_metadata = None
    if task_scope:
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
                        ARTIFACT_STORAGE_ROOT=settings.AIAE_BUILD_ROOT
                        / "dependency-audits"
                    )
                ),
            )
            plan = plan.model_copy(update={"test_dependencies": audit.cases})
        if not task_scope.revision_fingerprint:
            validate_test_placement(plan.plan, plan.test_dependencies)
        staging_verification = False
        if not task_scope.task.test_ids:
            planned = next(
                source.content
                for source in request.sources
                if source.category == "implementation_plan"
            )
            original_task = next(
                task
                for task in PlanningBundle.model_validate_json(planned).plan.tasks
                if task.task_id == task_scope.task.task_id
            )
            staging_verification = (
                bool(original_task.test_ids)
                and set(original_task.test_ids)
                <= post_deployment_cases(str(baseline.content)).keys()
            )
        plan, task_metadata = task_scope.constrain(
            plan, case_ids, staging_verification=staging_verification
        )
    report("environment", "Selecting a development environment from the approved plan")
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
    if profile_id:
        profile = await select_runtime(
            provider, request, settings, previous, planned_profile_id=profile_id
        )
    else:
        profile = await select_runtime(provider, request, settings, previous)
    if baseline_project is not None:
        baseline_project.runtime_id = profile.id
    if previous is not None:
        repository_baseline = previous.repository_baseline
    report("image", "Preparing the build image; first use may take longer")
    image_id = await image_identity(settings, profile.image)
    seeds = project_runtime_seeds(
        profile,
        await runtime_seeds(profile, image_id, settings.AIAE_BUILD_ROOT),
        architecture,
    )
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
    requirements = {r for t in full_plan.plan.tasks for r in t.requirement_ids}
    verification_job = None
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
    cycle_prior = qa_seed or previous
    prior_revision_count = len(cycle_prior.verification_revisions) if cycle_prior else 0
    task_id = task_metadata.task_id if task_metadata else None
    if (
        previous is None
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
            str(evidence.prior.artifact_id) if evidence.prior else None,
            task_id=task_id,
            task_test_ids=set(task_scope.task.test_ids) if task_scope else None,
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
    task_instruction = _task_instruction(task_scope, task_metadata)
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
    if source_guidance:
        task_instruction += "\n\n" + source_guidance
    if task_metadata:
        # The coder sees only cumulative obligations, so future tests cannot
        # expand this task.
        request = replace(
            request,
            sources=(
                *(
                    replace(source, content=plan.model_dump_json())
                    if source.category == "implementation_plan"
                    else source
                    for source in request.sources
                ),
                AISource(
                    artifact_id=uuid5(NAMESPACE_URL, task_metadata.model_dump_json()),
                    display_name="build-task-scope.json",
                    category="build_task_scope",
                    media_type="application/json",
                    content=task_metadata.model_dump_json(),
                ),
            ),
        )
    request = replace(
        request,
        system_instruction=render_prompt(
            "build/drafting_messages",
            "controller_authorized_delivery_scope",
            agentpromptname_build=load_agent_prompt(AgentPromptName.BUILD),
            instructions=instructions,
            task_instruction=task_instruction,
        ),
        response_schema=BuildProject,
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "follow_this_independent_verification_contract",
                    task_instruction=task_instruction,
                    exclude_files=coding_contract(verification, active_case_ids),
                ),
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
    source_scope = {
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
        request,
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
            verification_policy=verification_policy(request, verification, profile),
            executor=executor_identity(),
            revisions=verification_revisions,
            readiness=readiness,
        )
        if handoff is not None:
            if recovered_state is None:
                recovered_state = handoff.recover(verification, verification_revisions)
                if handoff.observed and recovered_state is None:
                    handoff = None
            elif handoff.observed:
                # The in-flight checkpoint wins. Its ancestry from a different
                # completed workspace has not been established.
                handoff = None
    requalify_head = bool(task_scope and task_scope.requalify_integrated_source)
    reusable_check = _reusable_build_check(
        None if revision_seed or requalify_head else previous,
        verification,
        profile,
        image_id,
        active_case_ids,
    )
    review_retry = _review_retry_feedback(previous, reusable_check)
    saved_diagnosis = (
        previous.diagnoses[-1]
        if previous
        and previous.diagnoses
        and reusable_check
        and not reusable_check.passed
        and reusable_check.purpose == "baseline"
        and reusable_check.exit_code > 0
        and not reusable_check.timed_out
        and previous.diagnoses[-1].category == "application"
        else None
    )
    source_retry = (
        review_feedback(reusable_check)
        + "\nSaved application diagnosis:\n"
        + saved_diagnosis.model_dump_json()
        if reusable_check and saved_diagnosis
        else ""
    )
    resumed = recovered_state is not None
    revision_feedback = (
        task_instruction
        if task_scope
        and previous
        and (
            not previous.task_execution
            or previous.task_execution.task_id != task_scope.task.task_id
        )
        else render_prompt(
            "build/drafting_messages",
            "passing_candidate_corrections",
        )
        if previous and previous.status == "checks_passed" and evidence.review_messages
        else ""
    )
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
    if requalify_head or revision_seed and not source_change:
        # Evaluate a fixture-only correction directly against the saved source.
        revision_feedback = ""
    may_check_inherited = bool(
        previous
        and previous.task_execution
        and task_metadata
        and task_metadata.mode == "implementation"
        and not evidence.review_messages
        and not source_change
        and not revision_seed
        and (
            previous.status == "checks_passed"
            and previous.task_execution.task_id != task_metadata.task_id
            and active_case_ids - set(previous.checks[-1].executed_test_ids or ())
            or task_scope
            and task_scope.failed_on_inherited_source
            and previous.diagnoses
            and previous.diagnoses[-1].category == "verification"
        )
    )
    if may_check_inherited:
        # Earlier tasks may already implement this behavior. The expanded suite
        # and current task review must still approve it before delivery.
        revision_feedback = ""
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
            if source_retry or review_retry or revision_feedback
            else "assessment"
            if reusable_check
            else "checks"
            if previous
            else "coding",
            checks=[reusable_check] if reusable_check else [],
            diagnoses=[saved_diagnosis] if saved_diagnosis else [],
            feedback=source_retry or review_retry or revision_feedback,
        )
    )
    if resumed:
        report("recovery", f"Resuming the saved build at {state.phase}")
    elif revision_seed:
        report("recovery", "Continuing the saved task draft under the updated review")
    elif source_retry:
        report("repair", "Applying the saved failure diagnosis before checking again")
    elif review_retry:
        report("recovery", "Repairing the saved code review findings")
    elif reusable_check and state.phase == "assessment":
        report("recovery", "Reusing the saved checks for the same code and test scope")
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
        validate_case_links(verification, request.sources)
        policy = verification_policy(request, verification, profile)
        if (
            verification != reviewed_suite
            and state.verification_policy_sha256 != policy
        ):
            await check_verification(
                provider, request, verification, case_ids, requirements, profile
            )
        state.verification_policy_sha256 = policy
    workspace = settings.AIAE_BUILD_ROOT.resolve() / state.workspace_key
    workspace.mkdir(parents=True, exist_ok=True)
    runner = DockerBuildRunner(settings, image_id, profile, visual_review=True)
    coding_workspace = (
        CodingWorkspace(profile, image_id, workspace / "coding-tools")
        if settings.AIAE_BUILD_AGENT_ENABLED
        else None
    )

    def coding_messages() -> tuple[AIMessage, ...]:
        """Attach the current frozen verification contract to coding requests."""
        messages = (
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/drafting_messages",
                    "current_independently_reviewed_verification",
                    exclude_files=coding_contract(verification, active_case_ids),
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

    base_messages = coding_messages()
    ready = False
    blocking_reason = None
    experiments = []

    def save() -> None:
        """Retain source and outcomes before the next fallible external operation."""
        state.pending_review_sha256 = pending_review_sha
        if verification_job is None:
            if (
                state.verification is not verification
                or not state.verification_policy_sha256
            ):
                state.verification_policy_sha256 = verification_policy(
                    request, verification, profile
                )
            state.verification = verification
        state.verification_revisions = verification_revisions
        save_snapshot(workspace / "checkpoint.json", state)
        save_snapshot(resume_path, state)
        save_source_reference(source_reference, resume_path)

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
        if state.project is not None and state.phase in {"checks", "assessment"}:
            # A checkpoint can predate the current source validation rules.
            try:
                validate_project(state.project, inherited_plan, profile)
                if source_change and source_change.outstanding(state.project):
                    raise ValueError(source_guidance)
            except ValueError as error:
                state.phase = "coding"
                state.feedback = "\n".join(filter(None, (state.feedback, str(error))))
                report("recovery", "Updating the saved application before testing")
                save()
        while state.attempt <= settings.AIAE_BUILD_REPAIRS:
            if state.phase == "coding":
                inherited_plan = plan
                report(
                    "coding" if state.project is None else "repair",
                    "Generating application files"
                    if state.project is None
                    else f"Repairing application: attempt {state.attempt}",
                )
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

                async def canonicalize(value: BuildProject) -> BuildProject:
                    """Attach protected assets and format source before validation."""
                    value = attach_runtime_seeds(value, seeds)
                    value = await format_project(
                        value, profile, image_id, settings.AIAE_BUILD_ROOT
                    )
                    return reuse_approved_preview(value, evidence)

                async def validate(
                    value: BaseModel, *, for_repair: bool = False
                ) -> None:
                    """Verify structured repairs against the formatted product."""
                    product = await canonicalize(BuildProject.model_validate(value))
                    validate_project(product, plan, profile)
                    if (
                        for_repair
                        and state.checks
                        and source_gate_failure(state.checks[-1])
                    ):
                        reject_repeated_source_failure(
                            files_hash(product.files),
                            state.checks[-1],
                            [*(previous.checks if previous else ()), *state.checks],
                        )
                    if (
                        for_repair
                        and source_change
                        and source_change.outstanding(product)
                    ):
                        raise _UnchangedRevisionSource(source_guidance)

                validate_repair = partial(validate, for_repair=True)

                def retain_tool_source(
                    value: BuildProject, observation: dict | None
                ) -> None:
                    """Save accepted source before the next fallible operation."""
                    state.project = value
                    if observation is not None:
                        report(
                            "coding_tools",
                            "Observed coding tool step "
                            + str(observation["sequence"] + 1),
                        )
                        state.coding_observations.append(
                            observation | {"coding_attempt": state.attempt}
                        )
                    save()

                if coding_workspace is not None and profile is not None:
                    journal = workspace / f"coding-session-{state.attempt}.json"
                    recovery_journal = (
                        workspace / f"coding-recovery-{state.attempt}.json"
                    )

                    async def repair_saved_source(
                        project: BuildProject,
                        instruction: str,
                        checkpoint: str,
                        validate_repair: Callable[
                            [BaseModel], Awaitable[None]
                        ] = validate_repair,
                        current: AIRequest = current,
                        base_messages: tuple[AIMessage, ...] = base_messages,
                    ) -> BuildProject:
                        """Patch the saved candidate without changing verification."""
                        protected = protected_paths | {"prototype.html"}
                        feedback = AIMessage(role="user", text=instruction)
                        try:
                            return await repair_project(
                                provider,
                                replace(
                                    current,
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
                                validate_repair,
                                allowed_tasks=allowed_tasks,
                                protected_paths=protected,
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
                                review = state.reviews[-1] if state.reviews else None
                                if (
                                    review is None
                                    or review.attempt != checked.attempt
                                    or review.project_sha256 != checked.project_sha256
                                    or review.assessment.verdict != "needs_attention"
                                    or review.assessment.model_dump_json()
                                    not in state.feedback
                                ):
                                    raise
                                paths = {
                                    finding.path
                                    for finding in review.assessment.findings
                                    if finding.severity in {"high", "medium"}
                                }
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
                            replace(current, messages=(*base_messages, feedback)),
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

                    async def run_coder(
                        current: AIRequest = current,
                        base_messages: tuple[AIMessage, ...] = base_messages,
                        journal: Path = journal,
                        recovery_journal: Path = recovery_journal,
                        *,
                        edit_errors: str = "",
                    ) -> BuildProject:
                        """Resume this attempt with its frozen prompt and journal."""
                        feedback = state.feedback
                        active_journal = journal
                        if edit_errors:
                            active_journal = recovery_journal
                            feedback += "\n\nPrevious tool feedback:\n" + edit_errors
                        return await code_with_tools(
                            provider,
                            replace(
                                current,
                                messages=base_messages
                                + (
                                    (AIMessage(role="user", text=feedback),)
                                    if feedback
                                    else ()
                                ),
                            ),
                            state.project,
                            profile,
                            coding_workspace,
                            settings,
                            active_journal,
                            canonicalize,
                            validate,
                            retain_tool_source,
                            allowed_tasks=allowed_tasks,
                            protected_paths=protected_paths | {"prototype.html"},
                            recover_edits=bool(edit_errors),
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
                                CodingSession.model_validate_json(journal.read_text())
                            )
                            >= settings.AIAE_BUILD_AGENT_STALL_TURNS
                        ):
                            raise CodingStalled("The saved tool loop stalled.")
                        paths = (
                            set(saved_diagnosis.affected_paths)
                            if saved_diagnosis is not None
                            else set()
                        )
                        if (
                            not resumed
                            and not source_change
                            and not evidence.review_messages
                            and state.attempt == 0
                            and not journal.is_file()
                            and reusable_check is not None
                            and source_gate_failure(reusable_check)
                            and state.project is not None
                            and reusable_check.project_sha256
                            == files_hash(state.project.files)
                            and paths
                            and paths
                            <= {file.path for file in state.project.files}
                            - protected_paths
                            - {"prototype.html"}
                        ):
                            try:
                                state.project = await repair_diagnosed_source(
                                    provider,
                                    replace(
                                        current,
                                        messages=(
                                            *base_messages,
                                            AIMessage(role="user", text=state.feedback),
                                        ),
                                    ),
                                    state.project,
                                    paths,
                                    validate_repair,
                                    allowed_tasks=allowed_tasks,
                                    protected_paths=protected_paths
                                    | {"prototype.html"},
                                    repair_checkpoint=workspace
                                    / "source-gate-retry.json",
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
                                    # The tool already saved a valid, untested edit.
                                    needs_patch = False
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
                                                rejected_edit_feedback(journal),
                                                rejected_edit_feedback(
                                                    recovery_journal
                                                ),
                                            ),
                                        )
                                    ),
                                ),
                                "source-recovery",
                            )
                            save()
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
                            current,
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
                save()
            assert state.project is not None
            if state.phase == "checks":
                if profile and profile.id == "react-fastapi":
                    normalized = normalize_python_layout(state.project, protected_paths)
                    if normalized is not state.project:
                        report("checks", "Formatting Python source before testing")
                        state.project = await format_project(
                            normalized, profile, image_id, settings.AIAE_BUILD_ROOT
                        )
                        validate_project(state.project, inherited_plan, profile)
                        save()
                if verification_job is not None:
                    if not verification_job.done():
                        report(
                            "verification", "Finishing the remaining acceptance tests"
                        )
                    verification = await verification_job
                    validate_suite(verification, case_ids, requirements, profile)
                    validate_case_links(verification, request.sources)
                    verification_job = None
                    base_messages = coding_messages()
                    save()
                if (
                    state.checks
                    and state.diagnoses
                    and state.diagnoses[-1].category == "application"
                ):
                    failed = state.checks[-1]
                    if (
                        failed.purpose == "baseline"
                        and failed.exit_code > 0
                        and not failed.timed_out
                        and failed.project_sha256 == files_hash(state.project.files)
                        and failed.verification_sha256 == files_hash(verification.files)
                        and failed.image_id == image_id
                        and failed.executor_sha256 == executor_identity()
                        and failed.runtime_sha256
                        == (profile_hash(profile) if profile else None)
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
                    report(
                        "checks", "Reusing passing checks for the same source and tests"
                    )
                    state.checks.append(passing_check)
                else:
                    await _run_build_checks(
                        state,
                        runner,
                        verification,
                        workspace,
                        active_case_ids,
                        report,
                    )
                state.requires_fresh_check = False
                state.phase = "assessment"
                save()
            result = state.checks[-1]
            state.feedback = review_feedback(result)
            fixture_diagnosis = None
            if result.passed:
                report("review", "Reviewing application behaviour and code")
                try:
                    ready = await _review_build_attempt(
                        provider,
                        request,
                        state,
                        verification,
                        profile,
                        evidence.review_messages,
                        workspace,
                        save,
                        previous_candidate=previous,
                        **(
                            {"revision_review": task_scope.revision_review}
                            if task_scope and task_scope.revision_review
                            else {}
                        ),
                    )
                except FixtureCorrectionRequired as error:
                    fixture_diagnosis = error.diagnosis
                if ready:
                    report("code_review_passed", "Code review passed")
                    if inherited_plan is not plan and task_metadata:
                        assert state.reviews
                        paths = sorted(
                            {
                                item.path
                                for item in state.reviews[-1].assessment.outcome_checks
                                if item.outcome_id.startswith(
                                    task_metadata.task_id + "-OUT-"
                                )
                                and item.status == "supported"
                                and item.path
                            }
                        )
                        if not paths:
                            raise ValueError(
                                "The new task requires citations from inherited source."
                            )
                        mapping = TaskImplementation(
                            task_id=task_metadata.task_id,
                            requirement_ids=task_metadata.requirement_ids,
                            paths=paths,
                            explanation=(
                                "Verified inherited source with expanded checks "
                                "and independent review."
                            ),
                        )
                        state.project = state.project.model_copy(
                            update={"tasks": [*state.project.tasks, mapping]}
                        )
                        validate_project(state.project, plan, profile)
                        save()
                    break
                if fixture_diagnosis is None:
                    report(
                        "code_review_changes",
                        "Tests passed. Code review requested changes.",
                    )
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
                state.diagnoses.append(diagnosis)
                if fixture_diagnosis is None:
                    state.feedback += (
                        "\nEvidence-based diagnosis:\n" + diagnosis.model_dump_json()
                    )
                save()
                check_label = f"Check run {result.attempt + 1}"
                if diagnosis.category == "transient" and state.transient_retries == 0:
                    report(
                        "recovery",
                        f"{check_label} hit a temporary error. "
                        "Rerunning checks on the saved code",
                    )
                    state.transient_retries += 1
                    state.phase = "checks"
                    save()
                    continue
                if stalled_verification and diagnosis.category != "application":
                    blocking_reason = VERIFICATION_REPAIR_STALLED
                    report("recovery", blocking_reason)
                    break
                if diagnosis.category == "verification":
                    pause = verification_repair_pause(
                        verification_revisions[cycle_start:],
                        task_id,
                        settings,
                        diagnosis.affected_paths,
                    )
                    if pause is not None:
                        blocking_reason = "verification: " + pause
                        report("recovery", pause)
                        break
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
                    verification_revisions.append(
                        revision.model_copy(update={"task_id": task_id})
                    )
                    report(
                        "verification_revision",
                        "Saved acceptance-test correction. Rerunning checks on "
                        "the same application.",
                    )
                    base_messages = coding_messages()
                    state.requires_fresh_check = True
                    state.phase = "checks"
                    save()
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
                    save()
                    continue
            state.attempt += 1
            state.phase = "coding"
            save()
        sensitivity_suite = (
            verification.model_copy(
                update={
                    "cases": [
                        case
                        for case in verification.cases
                        if case.test_id in task_scope.task.test_ids
                    ]
                }
            )
            if ready and task_scope
            else verification
        )
        if (
            ready
            and settings.AIAE_BUILD_VERIFICATION_PROBES
            and sensitivity_suite.cases
        ):
            assert state.project is not None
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
        save()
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
        "Build checks passed; ready for human review"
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
        verification_policy_sha256=verification_policy(request, verification, profile),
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
    if handoff is not None:
        handoff.publish(settings.AIAE_BUILD_ROOT, bundle)
    else:
        save_snapshot(workspace / "build.json", bundle)
    resume_path.unlink(missing_ok=True)
    return AIResult(
        output=bundle,
        provider=usage[0].provider if usage else "checkpoint",
        model=request.model,
        input_token_count=sum(r.input_token_count or 0 for r in usage),
        output_token_count=sum(r.output_token_count or 0 for r in usage),
        cached_input_token_count=sum(r.cached_input_token_count or 0 for r in usage),
        latency_ms=bundle.latency_ms,
        response_hash=hashlib.sha256(bundle.model_dump_json().encode()).hexdigest(),
    )
