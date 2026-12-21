"""Generate large native acceptance suites in bounded, independently reviewed parts.

The model defines the public interface once and writes every test. Partitioning only
limits request scope; the combined suite still must cover the exact original baseline.
"""

import asyncio
import hashlib
import json
import re
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import replace
from inspect import getsource
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import Field, create_model

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.prompts.loader import artifact_review_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    review_artifact,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.profile_harness import assert_passed_developer_result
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
from core.v1.services.build.structured_generation import (
    checkpoint_rejection_identity,
    generate_checked,
)
from core.v1.services.build.validation import (
    generation_policy_identity,
    validate_files,
    validate_suite,
)
from core.v1.services.build.verification_integrity import (
    baseline_case_links,
    reject_duplicate_keys,
    reject_fixed_due_date_fixtures,
    reject_swallowed_http_setup,
)
from core.v1.services.requirements.case_baseline import case_sections
from model.api.v1.build_runtime import BuildRuntimeProfile
from utils.v1.atomic_files import write_text_atomic


class VerificationTimingControl(BuildModel):
    """Make timing-dependent acceptance use a reachable, observable boundary."""

    test_id: str = Field(pattern=r"^TC-\d{3,}$")
    setup: str = Field(
        min_length=1, description="Exact setting, value, units and public setup."
    )
    clock_and_observations: str = Field(
        min_length=1,
        description=(
            "Exact clock, threshold and observations before and after crossing."
        ),
    )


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
    timing_controls: list[VerificationTimingControl] = Field(default_factory=list)


_QA_POLICY_FUNCTIONS = (
    validate_suite,
    validate_files,
    check_verification,
    verification_context,
    prototype_context,
    assert_passed_developer_result,
)


def verification_policy_identity() -> str:
    """Invalidate QA when its validators or review change, not for delivery edits."""
    root = Path(__file__).parent
    digest = hashlib.sha256()
    for name in (
        "verification_generation.py",
        "prompt_context.py",
        "verification_integrity.py",
        "native_contract.py",
        "../agents/runtime/quality_review.py",
        "../agents/runtime/quality_review_models.py",
        "../agents/prompts/build/prompt_context_messages.md",
        "../agents/prompts/build/verification_generation_messages.md",
        "../agents/prompts/build/verification_review_messages.md",
        "../agents/prompts/shared/quality_review_messages.md",
    ):
        digest.update(name.encode() + b"\0" + (root / name).read_bytes())
    for function in _QA_POLICY_FUNCTIONS:
        digest.update(getsource(function).encode())
    for schema in (VerificationContract, VerificationSuite):
        digest.update(json.dumps(schema.model_json_schema(), sort_keys=True).encode())
    return digest.hexdigest()


def verification_policy(
    request: AIRequest, suite: VerificationSuite, profile: BuildRuntimeProfile | None
) -> str:
    """Bind inherited QA to current evidence, review rules, model and runtime."""
    data = {
        "version": "native-review-evidence-v3",
        "policy": verification_policy_identity(),
        "suite": suite.model_dump(mode="json"),
        "sources": [
            (str(s.artifact_id), s.category, str(s.content))
            for s in verification_context(request).sources
            if s.category not in {"build_task_scope", "repository_baseline"}
        ],
        "review_model": gemini_config.GEMINI_REVIEW_MODEL or request.model,
        "review_thinking": gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        "runtime": profile.model_dump(mode="json") if profile else None,
        "prompts": [artifact_review_prompt("VerificationSuite")]
        + [
            load_agent_prompt(name)
            for name in (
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
    on_repair: Callable[[], None] | None = None,
) -> VerificationSuite:
    """Use optional operator-enabled batching for recursive native test runners."""
    request = verification_context(request)
    guidance = []
    if profile and profile.acceptance_server:
        guidance.append(
            render_prompt(
                "build/verification_generation_messages", "isolated_http_verification"
            )
        )
    if any(
        json.loads(source.content)["plan"].get("screens")
        for source in request.sources
        if source.category == "html_prototype"
    ):
        guidance.append(
            render_prompt(
                "build/verification_generation_messages",
                "approved_browser_verification",
            )
        )
    if guidance:
        request = replace(
            request,
            system_instruction="\n\n".join(
                (
                    request.system_instruction,
                    *guidance,
                )
            ),
        )
    size = profile.verification_batch_size if profile else 0
    if not size or len(cases) <= size:

        def check_candidate(suite: VerificationSuite) -> None:
            """Verify the candidate fixtures and their coverage before review."""
            reject_duplicate_keys(suite.files)
            reject_swallowed_http_setup(suite.files)
            if profile and profile.id == "react-fastapi":
                reject_fixed_due_date_fixtures(suite.files, request.sources)
            validate_suite(suite, cases, requirements, profile)

        return await generate_checked(
            provider,
            request,
            check_candidate,
            repair_checkpoint=checkpoint.with_suffix(".repair.json")
            if checkpoint
            else None,
            regenerate_on_repeat=True,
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

    timing_cases = {
        key
        for source in request.sources
        if source.category == "test_case_baseline"
        for key, section in case_sections(str(source.content)).items()
        if key in cases
        and re.search(
            r"\badvance\s+(?:(?:the|business|system|test)\s+)*(?:clock|time)\b",
            section,
            re.I,
        )
    }

    def check_contract(value: VerificationContract) -> None:
        """Reject unsupported deferrals; app behavior stays in native acceptance."""
        ids = [row.test_id for row in value.platform_cases]
        owners = baseline_case_links(request.sources)
        if len(ids) != len(set(ids)) or (ids and not set(ids) < cases):
            raise ValueError(
                "Use original TC IDs exactly once, retaining native cases. "
                "Allowed IDs: " + ", ".join(sorted(cases))
            )
        controls = [control.test_id for control in value.timing_controls]
        if len(controls) != len(set(controls)) or not set(controls) <= (
            cases - set(ids)
        ):
            raise ValueError("Use one timing control per original executable case.")
        if missing := timing_cases - set(controls):
            raise ValueError(
                "Define the exact setup and clock boundary in timing_controls for "
                + ", ".join(sorted(missing))
            )
        for control in value.timing_controls:
            paths = set(
                re.findall(
                    r"/api/[\w/{}-]+",
                    f"{control.setup}\n{control.clock_and_observations}",
                )
            )
            if any(path not in value.interfaces for path in paths):
                raise ValueError(
                    f"{control.test_id}: define each setup operation in interfaces."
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
            focus=render_prompt(
                "build/verification_generation_messages",
                "this_is_execution_scope_planning_not_executable",
            ),
        )

    contract = None
    if contract_path:
        try:
            saved = contract_schema.model_validate_json(contract_path.read_text())
            check_contract(saved)
            contract = saved
        except FileNotFoundError, ValueError:
            pass
    if contract is None:
        contract = await generate_checked(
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
                        text=render_prompt(
                            "build/verification_generation_messages",
                            "define_only_the_shared_public_application_interface",
                            sorted_cases=", ".join(sorted(cases)),
                            profile_else=json.dumps(
                                profile.platform_verification_capabilities
                                if profile
                                else []
                            ),
                        ),
                    ),
                ),
            ),
            check_contract,
            repair_checkpoint=contract_path.with_suffix(".repair.json")
            if contract_path
            else None,
            regenerate_on_repeat=True,
            review=review_contract,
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
            *(
                "Timing control " + control.model_dump_json()
                for control in contract.timing_controls
            ),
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
            if path and (
                saved := read_reviewed_suite(path, selected, requirements, profile)
            ):
                return saved
            partition_instruction = AIMessage(
                role="user",
                text=render_prompt(
                    "build/verification_generation_messages",
                    "this_response_is_one_part_of_a",
                    sorted_selected=", ".join(sorted(selected)),
                    shared_contract=shared_contract,
                ),
            )
            current = replace(
                verification_context(request, selected),
                system_instruction=render_prompt(
                    "build/verification_generation_messages",
                    "protected_file_paths_are_relative_to_the",
                    request_system_instruction=request.system_instruction,
                    test__py=json.dumps(
                        profile.verification_file_globs if profile else ["test_*.py"]
                    ),
                ),
                messages=(*request.messages, partition_instruction),
            )

            async def check_part(value: VerificationSuite) -> None:
                """Limit partition files before structural and semantic review."""
                reject_duplicate_keys(value.files)
                reject_swallowed_http_setup(value.files)
                if profile and profile.id == "react-fastapi":
                    reject_fixed_due_date_fixtures(value.files, current.sources)
                if len(value.files) > 2:
                    raise ValueError(
                        "A partition contains at most two self-contained test files. "
                        "Do not implement the application or its developer tests. "
                        "Use the selected runtime's public verification boundary."
                    )

            async def review_part(
                value: VerificationSuite, review_request: AIRequest
            ) -> None:
                """Check current test bodies against all earlier repair findings."""
                # The host includes the authoritative contract in the candidate.
                # The writer-only instruction repeats it and asks for a test suite.
                review_request = replace(
                    review_request,
                    messages=tuple(
                        message
                        for message in review_request.messages
                        if message is not partition_instruction
                    ),
                )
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
                regenerate_on_repeat=True,
                max_attempts=5,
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
        """Merge batch suites and include platform cases within scope."""
        return VerificationSuite(
            contract=shared_contract,
            files=[file for suite in suites for file in suite.files],
            cases=[case for suite in suites for case in suite.cases],
            platform_cases=[
                row for row in contract.platform_cases if row.test_id in scope
            ],
        )

    # Give a newly identified partition its own repair opportunity, including
    # findings that first appear after other partitions have been corrected.
    repairs = [0] * len(groups)
    rejected_assemblies: set[tuple[str, str]] = set()
    while True:
        async with asyncio.TaskGroup() as tasks:
            pending = [
                tasks.create_task(part(i, selected))
                for i, selected in enumerate(groups)
            ]
            if on_priority_ready and priority_count and not any(repairs):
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
            if checkpoint is None:
                raise
            rejection = checkpoint_rejection_identity(
                checkpoint,
                json.dumps(combined.model_dump(mode="json"), sort_keys=True),
                error.detail,
            )
            repeated = rejection in rejected_assemblies
            findings = json.loads(error.detail)["findings"]
            affected = []
            for i, selected in enumerate(groups):
                prefix = f"part-{i:03d}/"
                scoped_findings = [
                    finding
                    for finding in findings
                    if finding.get("item_key") in selected
                    or prefix in finding.get("location", "")
                ]
                if not scoped_findings:
                    continue
                affected.append(i)
                path = checkpoint.with_suffix(f".part-{i:03d}.json")
                candidate = suites[i].model_copy(
                    update={
                        "files": [
                            file.model_copy(
                                update={"path": file.path.removeprefix(prefix)}
                            )
                            for file in suites[i].files
                        ]
                    }
                )
                write_text_atomic(
                    path.with_suffix(".repair.json"),
                    json.dumps(
                        {
                            "candidate": candidate.model_dump(mode="json"),
                            "corrections": [json.dumps({"findings": scoped_findings})],
                            **({"regenerate": True} if repeated else {}),
                        }
                    ),
                )
                path.unlink(missing_ok=True)
            if not affected or any(repairs[i] >= 2 for i in affected):
                error.rejected_build_checkpoint = rejection
                raise
            rejected_assemblies.add(rejection)
            if on_repair:
                on_repair()
            for i in affected:
                repairs[i] += 1


def verification_checkpoint(
    request: AIRequest,
    profile: BuildRuntimeProfile | None,
    root: Path,
    image_id: str,
    *,
    for_build_recovery: bool = False,
) -> Path:
    """Bind a reviewed suite to exact inputs, prompt, model and runtime image."""
    from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt

    identity = json.dumps(
        {
            "version": "reviewed-verification-v10"
            if for_build_recovery
            else "reviewed-verification-v11",
            "policy": generation_policy_identity()
            if for_build_recovery
            else verification_policy_identity(),
            "model": request.model,
            "prompt": request.system_instruction,
            "thinking": request.thinking_level,
            "review": artifact_review_prompt("VerificationSuite"),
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
        reject_duplicate_keys(suite.files)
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
    on_repair: Callable[[], None] | None = None,
) -> VerificationSuite:
    """Reuse only a completed reviewed suite; failed generation never gets cached."""
    with nullcontext(cache_root) if cache_root else TemporaryDirectory() as root:
        path = verification_checkpoint(request, profile, Path(root), image_id)
        if suite := read_reviewed_suite(path, cases, requirements, profile):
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
            on_repair=on_repair,
        )
        if cache_root:
            save_snapshot(path, suite)
        return suite
