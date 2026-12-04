"""Generate large native acceptance suites in bounded, independently reviewed parts.

The model defines the public interface once and writes every test. Partitioning only
limits request scope; the combined suite still must cover the exact original baseline.
"""

import asyncio
import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Literal

from pydantic import Field, create_model

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.prompt_context import (
    coding_context as coding_context,
)
from core.v1.services.build.prompt_context import (
    prototype_context as prototype_context,
)
from core.v1.services.build.prompt_context import (
    runtime_instruction,
)
from core.v1.services.build.prompt_context import (
    verification_context as verification_context,
)
from core.v1.services.build.schemas import (
    BuildModel,
    PlatformVerificationCase,
    VerificationSuite,
)
from core.v1.services.build.structured_generation import generate_checked
from core.v1.services.build.validation import generation_policy_identity, validate_suite
from core.v1.services.build.verification_integrity import baseline_case_links
from model.api.v1.build_runtime import BuildRuntimeProfile


class VerificationContract(BuildModel):
    """Freeze public test interfaces before independently drafting suite parts."""

    contract: str = Field(min_length=1, max_length=30_000)
    interfaces: str = Field(
        min_length=1,
        description=(
            "Exact public operations, request/response JSON keys, "
            "statuses/errors, UI locators or CLI/library interfaces. "
            "No unresolved alternatives."
        ),
    )
    configuration: str = Field(
        min_length=1,
        description=(
            "Exact external configuration names, defaults, types, required "
            "values and failure behavior. Explain if not applicable."
        ),
    )
    storage: str = Field(
        min_length=1,
        description=(
            "Exact observable storage paths, object/column names and "
            "permitted write/query inspection required by baseline cases. "
            "Never guess private helpers. Explain if stateless."
        ),
    )
    test_lifecycle: str = Field(
        min_length=1,
        description=(
            "Exact public startup, lifespan/readiness, isolation and cleanup "
            "procedure usable by independent test batches."
        ),
    )
    platform_cases: list[PlatformVerificationCase] = Field(default_factory=list)


def verification_policy(
    request: AIRequest, suite: VerificationSuite, profile: BuildRuntimeProfile | None
) -> str:
    """Bind inherited QA to current evidence, review rules, model and runtime."""
    data = {
        "version": "native-review-evidence-v2",
        "policy": generation_policy_identity(),
        "suite": suite.model_dump(mode="json"),
        "sources": [
            (str(s.artifact_id), s.category, str(s.content))
            for s in verification_context(request).sources
            if s.category not in {"build_task_scope", "repository_baseline"}
        ],
        "review_model": gemini_config.GEMINI_REVIEW_MODEL or request.model,
        "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        "runtime": profile.model_dump(mode="json") if profile else None,
        "prompts": [
            load_agent_prompt(name)
            for name in (
                AgentPromptName.ARTIFACT_QUALITY_REVIEW,
                AgentPromptName.BUILD_VERIFICATION_REVIEW,
                AgentPromptName.BUILD_VERIFICATION_CONTRACT,
                AgentPromptName.BUILD_VERIFICATION,
            )
        ],
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


async def _draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    checkpoint: Path | None = None,
    *,
    priority_cases: frozenset[str] = frozenset(),
    on_priority_ready: Callable[[VerificationSuite], None] | None = None,
) -> VerificationSuite:
    """Use optional operator-enabled batching for recursive native test runners."""
    request = verification_context(request)
    size = profile.verification_batch_size if profile else 0
    if not size or len(cases) <= size:
        return await generate_checked(
            provider,
            request,
            lambda suite: validate_suite(suite, cases, requirements, profile),
            review=lambda suite, current: check_verification(
                provider, current, suite, cases, requirements, profile
            ),
        )
    contract_path = checkpoint.with_suffix(".contract.json") if checkpoint else None
    capabilities = set(profile.platform_verification_capabilities) if profile else set()
    contract_schema = VerificationContract
    if capabilities:
        known_case = create_model(
            "KnownPlatformCase",
            __base__=PlatformVerificationCase,
            test_id=(Literal[tuple(sorted(cases))], ...),
        )
        contract_schema = create_model(
            "VerificationContract",
            __base__=VerificationContract,
            platform_cases=(list[known_case], Field(default_factory=list)),
        )

    async def check_contract(value: VerificationContract) -> None:
        """Reject unsupported deferrals; app behavior stays in native acceptance."""
        ids = [row.test_id for row in value.platform_cases]
        owners = baseline_case_links(request.sources)
        if len(ids) != len(set(ids)) or (ids and not set(ids) < cases):
            raise ValueError(
                "Use original TC IDs exactly once, retaining native cases. "
                "Allowed IDs: " + ", ".join(sorted(cases))
            )
        for row in value.platform_cases:
            if row.capability not in capabilities or set(
                row.requirement_ids
            ) != owners.get(row.test_id):
                raise ValueError(
                    "Preserve ownership and use provisioned platform capabilities."
                )

    async def review_contract(value: VerificationContract, current: AIRequest) -> None:
        """Review the current contract with every accumulated repair finding."""
        await review_artifact(
            provider,
            current,
            value,
            required_coverage_ids=cases,
            focus="This is execution-scope planning, not executable tests. "
            "Review platform_cases against their exact baseline cases. "
            "Only Git delivery/file-exclusion operations may use the declared Git "
            "capabilities. UI, API, storage, cryptography and developer tests "
            "must remain native application tests; never defer them. "
            "Unassigned cases receive executable tests next. Also require an "
            "unambiguous public interface: exact operations, request/response "
            "fields and statuses, entrypoints, external configuration and test "
            "setup. Reject unresolved alternatives for interfaces that separate "
            "test batches must share. Require explicit success/error HTTP status "
            "values, response JSON keys and setting names for every configurable "
            "boundary. A list of endpoint names alone is incomplete. "
            "git.source_policy proves only excluded secrets/runtime assets; it "
            "cannot prove maintainer documentation, dependency setup, startup, "
            "developer tests or shutdown. Those must remain native. "
            "git.tests_required DOES prove an operational PR merge is refused "
            "when the source-bound checks are failing; that case belongs to the "
            "controller because native application tests cannot call GitHub. "
            "Distinguish that merge refusal from actually executing a linter "
            "or developer tests, which remains native. "
            "delivery.handover covers the controller-produced source/QA pack, "
            "exact case-to-requirement traceability of its frozen evidence, "
            "business-only unexecuted UAT sheet and completed Git delivery. "
            "A case about auditing the pack's test-to-requirement matrix uses "
            "delivery.handover; endpoint discovery and git.source_policy do "
            "not prove traceability. "
            "It is proved after delivery, never by a native application test "
            "and never by Git success alone. Preserve its original TC ID; "
            "do not ask application code to manufacture its own QA pack. "
            "For EVERY original TC, verify that its complete setup and fault "
            "conditions can be reached using this contract, not guessed private "
            "helpers. Required exception, provider failure, lease race, restart and "
            "timeout tests need explicit injection/control interfaces and observable "
            "results. Declare any test-only fault seam precisely, guarded by explicit "
            "test configuration, with defaults disabled and defined authorization. "
            "Where authenticated roles are required, name exact seeded credentials "
            "or an explicit credential-injection procedure and a valid login/session "
            "path. A list of usernames without usable passwords is incomplete. "
            "For time-bound cases, define a deterministic initial business time "
            "and operations precise enough to reach every required boundary; "
            "relative whole-day/hour increments from the real current time cannot "
            "prove exact minute/second boundaries. Keep session time independent. "
            "For session-expiry cases, define a short positive configurable TTL "
            "with exact units/precision or a separate authentication-time fixture, "
            "including a successful active-session positive control before expiry. "
            "When the selected runtime provisions short reset, email verification "
            "or session lifetimes, document each as a QA override. Reject treating "
            "a provisioned test value as a deployment default. Preserve exact "
            "approved policy thresholds and distinguish any open decisions. "
            "Reject undocumented private fixture alternatives and new business "
            "policy such as sliding session renewal unless authorized by sources. "
            "Runtime environment fixture secrets must never become application "
            "fallback defaults. Preserve fail-closed missing-secret behavior in all "
            "modes; an invented production/test mode must not weaken the contract. "
            "Do not demand executable files at this step.",
        )

    contract = (
        VerificationContract.model_validate_json(contract_path.read_text())
        if contract_path and contract_path.is_file()
        else await generate_checked(
            provider,
            replace(
                request,
                system_instruction=runtime_instruction(profile)
                + "\n\n"
                + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_CONTRACT),
                response_schema=contract_schema,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text="Define only the shared public application "
                        "interface and test setup contract for this entire baseline. "
                        "Do not write files or application code. Preserve specified "
                        "paths, inputs, outputs and error rules exactly. All later "
                        "test batches will use this contract without changing it. "
                        "Specify stable public UI locators, external configuration, "
                        "startup/readiness/cleanup commands and response schemas. "
                        "Where persistence inspection is required, declare its "
                        "observable storage contract; never require private helpers. "
                        "Include a real test secret configuration for test processes, "
                        "not a default secret in application source. "
                        "Preserve original TC IDs in platform_cases; never invent "
                        "TC-PLAT or a new namespace. Allowed IDs: "
                        + ", ".join(sorted(cases))
                        + ". "
                        "Provisioned controller capabilities: "
                        + json.dumps(
                            profile.platform_verification_capabilities
                            if profile
                            else []
                        )
                        + ". git.source_policy checks secrets/runtime-asset exclusion; "
                        "git.development_only checks that real Git writes "
                        "preserve other branches. git.tests_required attests the "
                        "source-bound "
                        "passed-test gate enforced before publishing or merging; "
                        "failed "
                        "candidates cannot enter Git delivery. "
                        "delivery.handover checks the actual QA pack, its exact "
                        "frozen test-to-requirement matrix against the approved "
                        "baseline, the business UAT sheet, and the Git receipt. "
                        "Use this capability for operational handover or test "
                        "traceability evidence. "
                        "They run after application QA, "
                        "never inside the application or its offline container. "
                        "Assign only cases that expect those operations.",
                    ),
                ),
            ),
            check_contract,
            review=review_contract,
        )
    )
    if contract_path:
        save_snapshot(contract_path, contract)
    shared_contract = "\n\n".join(
        [
            contract.contract,
            "Public interfaces:\n" + contract.interfaces,
            "Configuration:\n" + contract.configuration,
            "Storage:\n" + contract.storage,
            "Test lifecycle:\n" + contract.test_lifecycle,
        ]
    )
    native = cases - {row.test_id for row in contract.platform_cases}
    first, later = sorted(native & priority_cases), sorted(native - priority_cases)
    groups = [
        set(ordered[i : i + size])
        for ordered in (first, later)
        for i in range(0, len(ordered), size)
    ]
    priority_count = (len(first) + size - 1) // size
    if checkpoint and priority_cases:
        scope = hashlib.sha256(json.dumps(sorted(priority_cases)).encode()).hexdigest()
        # Partition indices may differ from an earlier, unprioritized run.
        checkpoint = checkpoint.with_suffix(f".priority-{scope}.json")
    semaphore = asyncio.Semaphore(3)

    async def part(index: int, selected: set[str]) -> VerificationSuite:
        """Generate and independently review one bounded original-case partition."""
        async with semaphore:
            path = (
                checkpoint.with_suffix(f".part-{index:03d}.json")
                if checkpoint
                else None
            )
            if path and path.is_file():
                suite = VerificationSuite.model_validate_json(path.read_text())
                validate_suite(suite, selected, requirements, profile)
                return suite
            current = replace(
                verification_context(request, selected),
                system_instruction=request.system_instruction
                + "\nProtected file paths are relative to the verification directory, "
                "NOT the application directory. Allowed exact glob patterns: "
                + json.dumps(
                    profile.verification_file_globs if profile else ["test_*.py"]
                )
                + ". Emit at most TWO self-contained test files. "
                + "\nFor this partition, every original TC means only the selected "
                "IDs in the latest message. Do not include other cases. The host "
                "combines and reviews all partitions against the full baseline.",
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text="This response is ONE PART of a larger "
                        "suite. Cover ONLY these original TC IDs: "
                        + ", ".join(sorted(selected))
                        + ". Do not include other cases; the host combines every "
                        "partition. Write complete real tests for this part, "
                        "never placeholders. Use at most two self-contained "
                        "test files; do not import support from another part. "
                        "The runner recursively discovers partition folders. "
                        "Shared immutable public contract:\n" + shared_contract,
                    ),
                ),
            )

            async def check_part(value: VerificationSuite) -> None:
                """Limit partition files before structural and semantic review."""
                if len(value.files) > 2:
                    raise ValueError(
                        "A partition contains at most two self-contained test files. "
                        "Do not implement the application or its developer tests. "
                        "Invoke those deliverables through AIAE_PROJECT_DIR."
                    )

            async def review_part(
                value: VerificationSuite, review_request: AIRequest
            ) -> None:
                """Check current test bodies against all earlier repair findings."""
                await check_verification(
                    provider,
                    review_request,
                    value.model_copy(update={"contract": shared_contract}),
                    selected,
                    requirements,
                    profile,
                )

            suite = await generate_checked(
                provider,
                current,
                check_part,
                review=review_part,
                repair_checkpoint=path.with_suffix(".repair.json") if path else None,
                max_attempts=5,
                max_total_attempts=12,
            )
            suite = suite.model_copy(
                update={
                    "contract": shared_contract,
                    "files": [
                        file.model_copy(
                            update={"path": f"part-{index:03d}/{file.path}"}
                        )
                        for file in suite.files
                    ],
                }
            )
            if path:
                save_snapshot(path, suite)
            return suite

    def assemble(
        suites: list[VerificationSuite], scope: set[str] | frozenset[str]
    ) -> VerificationSuite:
        return VerificationSuite(
            contract=shared_contract,
            files=[file for suite in suites for file in suite.files],
            cases=[case for suite in suites for case in suite.cases],
            platform_cases=[
                row for row in contract.platform_cases if row.test_id in scope
            ],
        )

    for review_attempt in range(3):
        async with asyncio.TaskGroup() as tasks:
            pending = [
                tasks.create_task(part(i, selected))
                for i, selected in enumerate(groups)
            ]
            if on_priority_ready and priority_count and review_attempt == 0:
                first_suites = [await task for task in pending[:priority_count]]
                on_priority_ready(assemble(first_suites, priority_cases))
        suites = [task.result() for task in pending]
        combined = assemble(suites, cases)
        try:
            await check_verification(
                provider,
                request,
                combined,
                cases,
                requirements,
                profile,
                partitions_reviewed=True,
            )
            return combined
        except QualityReviewError as error:
            if checkpoint is None or review_attempt == 2:
                raise
            findings = json.loads(error.detail)["findings"]
            affected = {
                i
                for i, selected in enumerate(groups)
                if any(
                    finding.get("item_key") in selected
                    or f"part-{i:03d}/" in finding.get("location", "")
                    for finding in findings
                )
            }
            if not affected:
                raise
            for i in affected:
                path = checkpoint.with_suffix(f".part-{i:03d}.json")
                candidate = suites[i].model_copy(
                    update={
                        "files": [
                            file.model_copy(
                                update={
                                    "path": file.path.removeprefix(f"part-{i:03d}/")
                                }
                            )
                            for file in suites[i].files
                        ]
                    }
                )
                path.with_suffix(".repair.json").write_text(
                    json.dumps(
                        {
                            "candidate": candidate.model_dump(mode="json"),
                            "corrections": [error.detail],
                        }
                    )
                )
                path.unlink(missing_ok=True)


def verification_checkpoint(
    request: AIRequest,
    profile: BuildRuntimeProfile | None,
    root: Path,
    image_id: str,
) -> Path:
    """Bind a reviewed suite to exact inputs, prompt, model and runtime image."""
    from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt

    identity = json.dumps(
        {
            "version": "reviewed-verification-v10",
            "policy": generation_policy_identity(),
            "model": request.model,
            "prompt": request.system_instruction,
            "thinking": request.thinking_level,
            "review": load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW),
            "review_focus": load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_REVIEW
            ),
            "contract_prompt": load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_CONTRACT
            ),
            "review_model": gemini_config.GEMINI_REVIEW_MODEL or request.model,
            "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            "messages": [(m.role, m.text) for m in request.messages],
            "sources": [(str(s.artifact_id), str(s.content)) for s in request.sources],
            "runtime": profile.model_dump(mode="json") if profile else None,
            "image_id": image_id,
        },
        sort_keys=True,
    )
    return root / (hashlib.sha256(identity.encode()).hexdigest() + ".json")


def read_reviewed_suite(
    path: Path,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
) -> VerificationSuite | None:
    """Load exact reviewed cache entries only when they still cover the baseline."""
    try:
        suite = VerificationSuite.model_validate_json(path.read_text())
        validate_suite(suite, cases, requirements, profile)
        return suite
    except FileNotFoundError, ValueError, SyntaxError:
        return None


async def draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    *,
    cache_root: Path | None = None,
    image_id: str = "",
    priority_cases: frozenset[str] = frozenset(),
    on_priority_ready: Callable[[VerificationSuite], None] | None = None,
) -> VerificationSuite:
    """Reuse only a completed reviewed suite; failed generation never gets cached."""
    path = (
        verification_checkpoint(request, profile, cache_root, image_id)
        if cache_root
        else None
    )
    if path and (suite := read_reviewed_suite(path, cases, requirements, profile)):
        return suite
    suite = await _draft_verification(
        provider,
        request,
        cases,
        requirements,
        profile,
        path,
        priority_cases=priority_cases,
        on_priority_ready=on_priority_ready,
    )
    if path:
        save_snapshot(path, suite)
    return suite
