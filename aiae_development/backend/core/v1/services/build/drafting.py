"""Generate, execute and repair a whole application from approved evidence.

The model writes project-specific code and tests. Independent acceptance tests are
generated first and frozen; only application source changes during bounded repair.
"""

import hashlib
from dataclasses import replace
from time import perf_counter
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIResult
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.build.checkpoint import BuildCheckpoint, save_snapshot
from core.v1.services.build.diagnosis import diagnose_failure
from core.v1.services.build.editing import repair_project
from core.v1.services.build.model_generation import (
    BuildProvider,
    check_feedback,
    generate_checked,
    review_candidate,
)
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    same_runtime,
    select_runtime,
)
from core.v1.services.build.schemas import BuildBundle, BuildProject
from core.v1.services.build.validation import (
    executor_identity,
    files_hash,
    input_manifest,
    previous_build,
    reuse_approved_preview,
    source_contract,
    validate_project,
    validate_suite,
)
from core.v1.services.build.verification_generation import (
    draft_verification,
    verification_checkpoint,
)
from core.v1.services.build.verification_integrity import validate_case_links
from core.v1.services.build.verification_strength import assess_verification
from core.v1.services.requirements.evidence_service import ApprovedEvidence


async def draft_build(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    progress: ProgressReporter | None = None,
) -> AIResult:
    """Return actual execution evidence and a complete downloadable source bundle."""
    plan, case_ids = source_contract(evidence)
    started = perf_counter()
    usage: list[AIResult] = []
    provider = BuildProvider(provider, usage)
    request = initial_request(evidence)
    timings: dict[str, int] = {}
    step_started = perf_counter()
    active_step = "environment"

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
        )

    previous = previous_build(evidence)
    report("environment", "Selecting a development environment from the approved plan")
    profile = await select_runtime(provider, request, settings, previous)
    report("image", "Preparing the build image; first use may take longer")
    image_id = await image_identity(settings, profile.image if profile else None)
    if previous and not same_runtime(previous, profile):
        previous = None
    instructions = runtime_instruction(profile)
    request = replace(
        request, system_instruction=request.system_instruction + "\n\n" + instructions
    )
    report("verification", "Preparing independent acceptance tests")
    requirements = {r for t in plan.plan.tasks for r in t.requirement_ids}
    verification = (
        previous.verification
        if previous
        else await draft_verification(
            provider,
            request,
            case_ids,
            requirements,
            profile,
            cache_root=settings.AIAE_BUILD_ROOT / "verification-cache",
            image_id=image_id,
        )
    )
    validate_suite(verification, case_ids, requirements, profile)
    validate_case_links(verification, request.sources)
    request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD)
        + "\n\n"
        + instructions,
        response_schema=BuildProject,
        messages=(
            AIMessage(
                role="user",
                text="Implement all approved tasks. Follow this "
                "independent verification contract:\n" + verification.model_dump_json(),
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text="Previous candidate and evidence:\n"
                        + previous.project.model_dump_json()
                        + "\nLatest execution:\n"
                        + check_feedback(previous.checks[-1]),
                    ),
                )
                if previous
                else ()
            ),
            *evidence.review_messages,
        ),
    )
    resume_request = replace(
        request,
        system_instruction=request.system_instruction
        + load_agent_prompt(AgentPromptName.BUILD_REPAIR)
        + load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS)
        + load_agent_prompt(AgentPromptName.BUILD_REVIEW)
        + load_agent_prompt(AgentPromptName.BUILD_SENSITIVITY)
        + executor_identity(),
    )
    resume_path = verification_checkpoint(
        resume_request, profile, settings.AIAE_BUILD_ROOT / "resume", image_id
    )
    reusable_check = (
        previous.checks[-1]
        if previous
        and previous.status == "checks_failed"
        and previous.checks[-1].project_sha256 == files_hash(previous.project.files)
        and previous.checks[-1].verification_sha256 == files_hash(verification.files)
        and previous.checks[-1].image_id == image_id
        and previous.checks[-1].executor_sha256 == executor_identity()
        and previous.checks[-1].runtime_sha256
        == (profile_hash(profile) if profile else None)
        else None
    )
    resumed = resume_path.is_file()
    state = (
        BuildCheckpoint.model_validate_json(resume_path.read_text())
        if resumed
        else BuildCheckpoint(
            workspace_key=uuid4().hex,
            project=previous.project if previous else None,
            phase="assessment"
            if reusable_check
            else "checks"
            if previous
            else "coding",
            checks=[reusable_check] if reusable_check else [],
        )
    )
    workspace = settings.AIAE_BUILD_ROOT.resolve() / state.workspace_key
    workspace.mkdir(parents=True, exist_ok=True)
    runner = DockerBuildRunner(settings, image_id, profile)
    base_messages = request.messages
    ready = False
    blocking_reason = None
    experiments = []

    def save() -> None:
        """Retain source and outcomes before the next fallible external operation."""
        save_snapshot(workspace / "checkpoint.json", state)
        save_snapshot(resume_path, state)

    try:
        while state.attempt <= settings.AIAE_BUILD_REPAIRS:
            if state.phase == "coding":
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
                                role="assistant", text=state.project.model_dump_json()
                            ),
                            AIMessage(
                                role="user",
                                text="Repair source using this evidence; "
                                "keep verification unchanged:\n" + state.feedback,
                            ),
                        )
                        if state.project and state.feedback
                        else ()
                    ),
                )

                def validate(value: BuildProject) -> None:
                    """Check the assembled source with its preserved preview asset."""
                    validate_project(
                        reuse_approved_preview(value, evidence), plan, profile
                    )

                state.project = (
                    await generate_checked(provider, current, validate)
                    if state.project is None
                    else await repair_project(
                        provider, current, state.project, validate
                    )
                )
                state.project = reuse_approved_preview(state.project, evidence)
                state.phase = "checks"
                save()
            assert state.project is not None
            validate_project(state.project, plan, profile)
            if state.phase == "checks":
                report(
                    "checks",
                    "Running application and acceptance tests in an isolated container",
                )
                # An interrupted Docker attempt may already own its directory.
                indices = [
                    int(p.name.removeprefix("attempt-"))
                    for p in workspace.glob("attempt-*")
                    if p.name.removeprefix("attempt-").isdigit()
                ]
                run_index = (
                    max([c.attempt for c in state.checks] + indices, default=-1) + 1
                )
                result = await runner.check(
                    state.project, verification, workspace, run_index
                )
                state.checks.append(result)
                save_snapshot(workspace / f"check-{run_index}.json", result)
                state.phase = "assessment"
                save()
            result = state.checks[-1]
            state.feedback = check_feedback(result)
            if result.passed:
                report("review", "Reviewing application behaviour and code")
                cached = next(
                    (
                        r
                        for r in reversed(state.reviews)
                        if r.attempt == result.attempt
                        and r.project_sha256
                        == result.project_sha256
                        == files_hash(state.project.files)
                        and r.assessment.verdict == "ready"
                        and not any(
                            f.severity in {"high", "medium"}
                            for f in r.assessment.findings
                        )
                    ),
                    None,
                )
                if cached:
                    review, ready = cached, True
                else:
                    review, ready = await review_candidate(
                        provider,
                        request,
                        state.project,
                        result,
                        verification,
                        profile,
                        evidence.review_messages,
                    )
                    state.reviews.append(review)
                    save_snapshot(workspace / f"review-{result.attempt}.json", review)
                    save()
                if ready:
                    break
                state.feedback += (
                    "\nIndependent review:\n" + review.assessment.model_dump_json()
                )
            else:
                report(
                    "diagnosis",
                    "Identifying the source, test or environment failure",
                )
                diagnosis = await diagnose_failure(
                    provider, request, state.project, result, verification
                )
                state.diagnoses.append(diagnosis)
                state.feedback += (
                    "\nEvidence-based diagnosis:\n" + diagnosis.model_dump_json()
                )
                save()
                if diagnosis.category == "transient" and state.transient_retries == 0:
                    state.transient_retries += 1
                    state.phase = "checks"
                    save()
                    continue
                if diagnosis.category != "application":
                    blocking_reason = diagnosis.category + ": " + diagnosis.explanation
                    break
            state.attempt += 1
            state.phase = "coding"
            save()
        if ready and settings.AIAE_BUILD_VERIFICATION_PROBES:
            report(
                "sensitivity",
                "Checking that acceptance tests detect a model-designed fault",
            )
            experiments = await assess_verification(
                provider,
                request,
                state.project,
                verification,
                runner,
                workspace,
                settings.AIAE_BUILD_VERIFICATION_PROBES,
            )
            if not all(item.detected for item in experiments):
                ready = False
                blocking_reason = (
                    "Verification sensitivity was not demonstrated; review the "
                    "saved negative control before changing application code."
                )
    except BaseException:
        timings[active_step] = timings.get(active_step, 0) + int(
            (perf_counter() - step_started) * 1000
        )
        for key, value in timings.items():
            state.stage_timings_ms[key] = state.stage_timings_ms.get(key, 0) + value
        state.elapsed_ms += int((perf_counter() - started) * 1000)
        state.model_requests.extend(provider.calls)
        save()
        raise
    assert state.project is not None
    if not ready and blocking_reason is None:
        blocking_reason = (
            "Source repair budget exhausted; inspect saved execution evidence."
        )
    report(
        "completed",
        "Build checks passed; ready for human review"
        if ready
        else "Build stopped; execution and diagnosis evidence saved",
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
        resumed=resumed,
        workspace_key=state.workspace_key,
        runtime=profile,
    )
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
