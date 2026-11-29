"""Generate, execute and repair a whole application from approved evidence.

The model writes project-specific code and tests. Independent acceptance tests are
generated first and frozen; only application source changes during bounded repair.
"""

import hashlib
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid4, uuid5

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
    source_reference_path,
)
from core.v1.services.build.coding_agent import code_with_tools, continue_coding
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.diagnosis import diagnose_failure, source_gate_failure
from core.v1.services.build.editing import ProjectRepair, apply_repair, repair_project
from core.v1.services.build.formatting import format_project
from core.v1.services.build.model_generation import (
    BuildProvider,
    check_feedback,
    generate_checked,
    review_candidate,
)
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.readiness import assess_readiness
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_seeds import (
    attach_runtime_seeds,
    prompt_project,
    runtime_seeds,
)
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    same_runtime,
    select_runtime,
)
from core.v1.services.build.schemas import BuildBundle, BuildProject
from core.v1.services.build.task_scope import TaskBuildScope, coding_verification
from core.v1.services.build.validation import (
    executor_identity,
    files_hash,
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
    verification_checkpoint,
)
from core.v1.services.build.verification_integrity import validate_case_links
from core.v1.services.build.verification_revision import revise_verification
from core.v1.services.build.verification_strength import assess_verification
from core.v1.services.requirements.evidence_service import ApprovedEvidence


async def draft_build(
    provider: AIProvider,
    evidence: ApprovedEvidence,
    settings: BuildConfig,
    progress: ProgressReporter | None = None,
    *,
    task_scope: TaskBuildScope | None = None,
) -> AIResult:
    """Return actual execution evidence and a complete downloadable source bundle."""
    started = perf_counter()
    usage: list[AIResult] = []
    provider = BuildProvider(
        provider,
        usage,
        settings.AIAE_BUILD_ROOT / "telemetry" / (uuid4().hex + ".json"),
    )
    request = initial_request(evidence)
    baseline_project = None
    repository_baseline = None
    if task_scope and task_scope.baseline_files:
        baseline_project = BuildProject(
            title="Connected repository application",
            runtime_id="repository-baseline",
            files=list(task_scope.baseline_files),
            tasks=[
                dict(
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
                        "The repository has source. Inspect and adapt it incrementally "
                        "for this task, preserving existing behavior and files. "
                        "Existing features predate this task; do not add future "
                        "task behavior. Verification uses actual public interfaces "
                        "unless an approved requirement changes them."
                    ),
                ),
            ),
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
        )

    report("readiness", "Assessing unresolved notes against the approved scope")
    readiness = await assess_readiness(
        provider, request, evidence, settings.AIAE_BUILD_ROOT
    )
    plan, case_ids = source_contract(
        evidence, open_build_decisions(evidence) if readiness else frozenset()
    )
    if readiness:
        request = replace(
            request,
            messages=(
                *request.messages,
                AIMessage(
                    role="user",
                    text="Reviewed engineering choices and scope dispositions:\n"
                    + readiness.model_dump_json(),
                ),
            ),
        )
    previous = task_scope.previous if task_scope else previous_build(evidence)
    full_plan = plan
    task_metadata = None
    if task_scope:
        plan, task_metadata = task_scope.constrain(plan, case_ids)
    report("environment", "Selecting a development environment from the approved plan")
    profile = await select_runtime(provider, request, settings, previous)
    if baseline_project is not None:
        baseline_project.runtime_id = profile.id if profile else "python-stdlib"
    if previous is not None:
        repository_baseline = previous.repository_baseline
    report("image", "Preparing the build image; first use may take longer")
    image_id = await image_identity(settings, profile.image if profile else None)
    seeds = await runtime_seeds(profile, image_id, settings.AIAE_BUILD_ROOT)
    if previous and not same_runtime(previous, profile):
        previous = None
    instructions = runtime_instruction(profile)
    request = replace(
        request,
        system_instruction=instructions
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
    )
    report("verification", "Preparing independent acceptance tests")
    requirements = {r for t in full_plan.plan.tasks for r in t.requirement_ids}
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
    verification_revisions = list(previous.verification_revisions) if previous else []
    if (
        previous
        and settings.AIAE_BUILD_QA_REPAIR_ENABLED
        and previous.status == "checks_failed"
        and previous.diagnoses
        and previous.diagnoses[-1].category == "verification"
        and len(verification_revisions) < settings.AIAE_BUILD_QA_REPAIR_LIMIT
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
        verification_revisions.append(revision)
        if evidence.prior:
            verification_revisions[-1] = revision.model_copy(
                update={"previous_artifact_id": str(evidence.prior.artifact_id)}
            )
    validate_case_links(verification, request.sources)
    active_case_ids = (
        {case.test_id for case in verification.cases}
        & set(task_metadata.active_test_ids)
        if task_metadata
        else None
    )
    if task_scope and not active_case_ids:
        raise ValueError("Task has no executable native acceptance cases.")
    task_instruction = (
        "Implement ONLY this next task; preserve all previously implemented behavior. "
        "Do not implement pending tasks. Return cumulative source/task mappings for "
        "completed tasks plus this task. Shared scaffolding must support the approved "
        "stack without substituting future business features. An active UI case may "
        "require rendering shared views, input controls and request/error states. "
        "That does not authorize implementing a pending backend business operation, "
        "storage workflow or session protocol just to satisfy a UI assertion. "
        "Keep those operations pending and preserve the approved task boundary. "
        "Current task:\n"
        + task_scope.task.model_dump_json()
        + "\nExecution scope:\n"
        + task_metadata.model_dump_json()
        if task_scope
        else "Implement all approved tasks."
    )
    if task_metadata and task_metadata.mode == "revision":
        task_instruction = (
            "Apply reviewer corrections to this existing feature while preserving all "
            "completed features and mappings. Run the full regression baseline.\n"
            + task_scope.task.model_dump_json()
        )
    if task_metadata:
        # The complete suite remains frozen in execution evidence. The coder sees
        # only cumulative obligations, so future test bodies cannot expand this task.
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
        system_instruction=load_agent_prompt(AgentPromptName.BUILD)
        + "\n\n"
        + instructions
        + "\n\nController-authorized delivery scope:\n"
        + task_instruction,
        response_schema=BuildProject,
        messages=(
            AIMessage(
                role="user",
                text=task_instruction
                + "\nFollow this independent verification contract:\n"
                + coding_verification(verification, active_case_ids).model_dump_json(
                    exclude={"files"}
                ),
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text="Reviewed readiness assessment:\n"
                        + readiness.model_dump_json(),
                    ),
                )
                if readiness
                else ()
            ),
            *(
                (
                    AIMessage(
                        role="user",
                        text="Prior candidate identity; current source and actual "
                        "diagnostics are provided separately:\n"
                        + hashlib.sha256(
                            previous.model_dump_json().encode()
                        ).hexdigest(),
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
        + load_agent_prompt(AgentPromptName.BUILD_CODING_TOOLS)
        + str(settings.AIAE_BUILD_AGENT_ENABLED)
        + executor_identity(),
    )
    resume_path = verification_checkpoint(
        resume_request, profile, settings.AIAE_BUILD_ROOT / "resume", image_id
    )
    previous_executor_path = None
    if previous and previous.checks[-1].executor_sha256:
        previous_executor_path = verification_checkpoint(
            replace(
                resume_request,
                system_instruction=resume_request.system_instruction.removesuffix(
                    executor_identity()
                )
                + previous.checks[-1].executor_sha256,
            ),
            profile,
            settings.AIAE_BUILD_ROOT / "resume",
            image_id,
        )
    source_reference = source_reference_path(
        settings.AIAE_BUILD_ROOT,
        {
            "version": "approved-source-scope-v1",
            "inputs": [
                item.model_dump(mode="json") for item in input_manifest(evidence)
            ],
            "task": task_metadata.model_dump(mode="json") if task_metadata else None,
            "repository_baseline": repository_baseline,
            "previous_source": files_hash(previous.project.files) if previous else None,
            "runtime": profile_hash(profile) if profile else None,
            "image_id": image_id,
            "model": request.model,
            "thinking": request.thinking_level,
            "public_contract": verification.contract,
        },
    )
    recovered_state = recover_checkpoint(
        resume_path, previous_executor_path, source_reference
    )
    if recovered_state is None:
        # Migrate checkpoints written before execution budgets were removed from
        # the identity. The old default also covers a run whose limits changed.
        for turns, seconds in (
            (settings.AIAE_BUILD_AGENT_TURNS, settings.AIAE_BUILD_AGENT_SECONDS),
            (16, 600),
        ):
            legacy_request = replace(
                resume_request,
                system_instruction=resume_request.system_instruction.removesuffix(
                    executor_identity()
                )
                + str(turns)
                + str(seconds)
                + executor_identity(),
            )
            legacy_path = verification_checkpoint(
                legacy_request,
                profile,
                settings.AIAE_BUILD_ROOT / "resume",
                image_id,
            )
            if legacy_path.is_file():
                recovered_state = recover_checkpoint(legacy_path, None)
                save_snapshot(resume_path, recovered_state)
                legacy_path.unlink()
                break
    reusable_check = (
        previous.checks[-1]
        if previous
        and previous.status == "checks_failed"
        and previous.checks[-1].project_sha256 == files_hash(previous.project.files)
        and previous.checks[-1].verification_sha256 == files_hash(verification.files)
        and previous.checks[-1].image_id == image_id
        and previous.checks[-1].executor_sha256 == executor_identity()
        and previous.checks[-1].executed_test_ids
        == (
            sorted(active_case_ids)
            if active_case_ids is not None
            else previous.checks[-1].executed_test_ids
        )
        and previous.checks[-1].runtime_sha256
        == (profile_hash(profile) if profile else None)
        else None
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
        else "Requested corrections to the previously passing candidate:\n"
        + "\n".join(message.text for message in evidence.review_messages)
        if previous and previous.status == "checks_passed" and evidence.review_messages
        else ""
    )
    state = (
        recovered_state
        if resumed
        else BuildCheckpoint(
            workspace_key=uuid4().hex,
            project=previous.project if previous else baseline_project,
            phase="coding"
            if revision_feedback
            else "assessment"
            if reusable_check
            else "checks"
            if previous
            else "coding",
            checks=[reusable_check] if reusable_check else [],
            feedback=revision_feedback,
        )
    )
    if state.verification is not None:
        verification = state.verification
        verification_revisions = state.verification_revisions
        validate_suite(verification, case_ids, requirements, profile)
        validate_case_links(verification, request.sources)
    workspace = settings.AIAE_BUILD_ROOT.resolve() / state.workspace_key
    workspace.mkdir(parents=True, exist_ok=True)
    runner = DockerBuildRunner(settings, image_id, profile)
    coding_workspace = (
        CodingWorkspace(profile, image_id, workspace / "coding-tools")
        if profile and settings.AIAE_BUILD_AGENT_ENABLED
        else None
    )
    base_messages = (
        AIMessage(
            role="user",
            text=task_instruction
            + "\nCurrent independently reviewed verification:\n"
            + coding_verification(verification, active_case_ids).model_dump_json(
                exclude={"files"}
            ),
        ),
        *request.messages[1:],
    )
    ready = False
    blocking_reason = None
    experiments = []

    def save() -> None:
        """Retain source and outcomes before the next fallible external operation."""
        state.verification = verification
        state.verification_revisions = verification_revisions
        save_snapshot(workspace / "checkpoint.json", state)
        save_snapshot(resume_path, state)
        save_source_reference(source_reference, resume_path)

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
                                role="assistant", text=prompt_project(state.project)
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

                async def canonicalize(value: BuildProject) -> BuildProject:
                    """Attach protected assets and format source before validation."""
                    value = attach_runtime_seeds(value, seeds)
                    value = await format_project(
                        value, profile, image_id, settings.AIAE_BUILD_ROOT
                    )
                    return reuse_approved_preview(value, evidence)

                async def validate(value: BuildProject) -> None:
                    """Check the assembled source with its preserved preview asset."""
                    validate_project(
                        await canonicalize(value),
                        plan,
                        profile,
                    )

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

                if coding_workspace is not None:
                    journal = workspace / f"coding-session-{state.attempt}.json"
                    total_turns = (
                        settings.AIAE_BUILD_AGENT_TURNS
                        * settings.AIAE_BUILD_AGENT_WINDOWS
                    )

                    async def coding_window(
                        current: AIRequest = current,
                        base_messages: tuple[AIMessage, ...] = base_messages,
                        journal: Path = journal,
                    ) -> BuildProject:
                        """Resume this attempt with its frozen prompt and journal."""
                        return await code_with_tools(
                            provider,
                            replace(
                                current,
                                messages=base_messages
                                + (
                                    (AIMessage(role="user", text=state.feedback),)
                                    if state.feedback
                                    else ()
                                ),
                            ),
                            state.project,
                            profile,
                            coding_workspace,
                            settings,
                            journal,
                            canonicalize,
                            validate,
                            retain_tool_source,
                            allowed_tasks={
                                task.task_id: set(task.requirement_ids)
                                for task in plan.plan.tasks
                            },
                            protected_paths=frozenset(file.path for file in seeds)
                            | {"prototype.html"},
                        )

                    state.project = await continue_coding(
                        coding_window,
                        journal,
                        settings,
                        lambda used, total_turns=total_turns: report(
                            "coding_tools",
                            f"Resuming saved code ({used}/{total_turns} turns)",
                        ),
                    )
                else:
                    state.project = (
                        await generate_checked(
                            provider,
                            current,
                            validate,
                            repair_checkpoint=workspace
                            / f"source-draft-{state.attempt}.json",
                        )
                        if state.project is None
                        else await repair_project(
                            provider,
                            current,
                            state.project,
                            validate,
                            allowed_tasks={
                                task.task_id: set(task.requirement_ids)
                                for task in plan.plan.tasks
                            }
                            if task_scope
                            else None,
                            protected_paths=frozenset(file.path for file in seeds),
                            repair_checkpoint=workspace
                            / f"source-draft-{state.attempt}.json",
                        )
                    )
                state.project = await canonicalize(state.project)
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
                    state.project,
                    verification,
                    workspace,
                    run_index,
                    **({"case_ids": active_case_ids} if task_scope else {}),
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
                prepared = None

                async def validate_diagnosed_repair(repair: ProjectRepair) -> None:
                    """Validate a gate patch under the original source policy."""
                    nonlocal prepared
                    candidate = apply_repair(
                        state.project,
                        repair,
                        allowed_tasks={
                            task.task_id: set(task.requirement_ids)
                            for task in plan.plan.tasks
                        }
                        if task_scope
                        else None,
                        protected_paths=frozenset(file.path for file in seeds),
                    )
                    candidate = await format_project(
                        candidate, profile, image_id, settings.AIAE_BUILD_ROOT
                    )
                    candidate = reuse_approved_preview(candidate, evidence)
                    validate_project(candidate, plan, profile)
                    prepared = candidate

                diagnosis = await diagnose_failure(
                    provider,
                    request,
                    state.project,
                    result,
                    verification,
                    **(
                        {"check_repair": validate_diagnosed_repair}
                        if source_gate_failure(result)
                        and state.attempt < settings.AIAE_BUILD_REPAIRS
                        else {}
                    ),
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
                if (
                    diagnosis.category == "verification"
                    and settings.AIAE_BUILD_QA_REPAIR_ENABLED
                    and len(verification_revisions)
                    < settings.AIAE_BUILD_QA_REPAIR_LIMIT
                ):
                    report(
                        "verification_revision", "Correcting the diagnosed test defect"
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
                    )
                    verification, revision = await revise_verification(
                        provider,
                        request,
                        failed,
                        case_ids,
                        requirements,
                        profile,
                        settings.AIAE_BUILD_ROOT / "verification-revisions",
                    )
                    verification_revisions.append(revision)
                    base_messages = (
                        AIMessage(
                            role="user",
                            text=task_instruction
                            + "\nCurrent independently reviewed verification:\n"
                            + coding_verification(
                                verification, active_case_ids
                            ).model_dump_json(exclude={"files"}),
                        ),
                        *base_messages[1:],
                    )
                    state.phase = "checks"
                    save()
                    continue
                if diagnosis.category != "application":
                    blocking_reason = diagnosis.category + ": " + diagnosis.explanation
                    break
                if prepared is not None:
                    state.project = prepared
                    state.attempt += 1
                    state.phase = "checks"
                    save()
                    continue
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
                verification.model_copy(
                    update={
                        "cases": [
                            case
                            for case in verification.cases
                            if case.test_id in task_scope.task.test_ids
                        ]
                    }
                )
                if task_scope
                else verification,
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
        state.generation_feedback.extend(provider.feedback)
        save()
        raise
    finally:
        if coding_workspace is not None:
            await coding_workspace.close()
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
