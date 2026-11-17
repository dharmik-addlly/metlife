"""Generate large native acceptance suites in bounded, independently reviewed parts.

The model defines the public interface once and writes every test. Partitioning only
limits request scope; the combined suite still must cover the exact original baseline.
"""

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path

from pydantic import Field

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.model_generation import check_verification, generate_checked
from core.v1.services.build.schemas import BuildModel, VerificationSuite
from core.v1.services.build.validation import validate_suite
from model.api.v1.build_runtime import BuildRuntimeProfile


class VerificationContract(BuildModel):
    """Freeze public test interfaces before independently drafting suite parts."""

    contract: str = Field(min_length=1, max_length=30_000)


async def _draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    checkpoint: Path | None = None,
) -> VerificationSuite:
    """Use optional operator-enabled batching for recursive native test runners."""
    size = profile.verification_batch_size if profile else 0
    if not size or len(cases) <= size:
        return await generate_checked(
            provider,
            request,
            lambda suite: check_verification(
                provider, request, suite, cases, requirements, profile
            ),
        )
    contract_path = checkpoint.with_suffix(".contract.json") if checkpoint else None
    contract = (
        VerificationContract.model_validate_json(contract_path.read_text())
        if contract_path and contract_path.is_file()
        else await generate_checked(
            provider,
            replace(
                request,
                system_instruction=request.system_instruction
                + "\nFor this preliminary step return only VerificationContract; "
                "no files or cases.",
                response_schema=VerificationContract,
                messages=(
                    *request.messages,
                    AIMessage(
                        role="user",
                        text="Define only the shared public application "
                        "interface and test setup contract for this entire baseline. "
                        "Do not write files or application code. Preserve specified "
                        "paths, inputs, outputs and error rules exactly. All later "
                        "test batches will use this contract without changing it.",
                    ),
                ),
            ),
            lambda value: None,
        )
    )
    if contract_path:
        save_snapshot(contract_path, contract)
    ordered = sorted(cases)
    groups = [set(ordered[i : i + size]) for i in range(0, len(ordered), size)]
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
                request,
                system_instruction=request.system_instruction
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
                        "Shared immutable public contract:\n" + contract.contract,
                    ),
                ),
            )
            suite = await generate_checked(
                provider,
                current,
                lambda value: check_verification(
                    provider, current, value, selected, requirements, profile
                ),
            )
            suite = suite.model_copy(
                update={
                    "files": [
                        file.model_copy(
                            update={"path": f"part-{index:03d}/{file.path}"}
                        )
                        for file in suite.files
                    ]
                }
            )
            if path:
                save_snapshot(path, suite)
            return suite

    async with asyncio.TaskGroup() as tasks:
        pending = [
            tasks.create_task(part(i, selected)) for i, selected in enumerate(groups)
        ]
    suites = [task.result() for task in pending]
    combined = VerificationSuite(
        contract=contract.contract,
        files=[file for suite in suites for file in suite.files],
        cases=[case for suite in suites for case in suite.cases],
    )
    await check_verification(provider, request, combined, cases, requirements, profile)
    return combined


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
            "version": "reviewed-verification-v3",
            "model": request.model,
            "prompt": request.system_instruction,
            "thinking": request.thinking_level,
            "review": load_agent_prompt(AgentPromptName.ARTIFACT_QUALITY_REVIEW),
            "review_focus": load_agent_prompt(
                AgentPromptName.BUILD_VERIFICATION_REVIEW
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


async def draft_verification(
    provider: AIProvider,
    request: AIRequest,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None,
    *,
    cache_root: Path | None = None,
    image_id: str = "",
) -> VerificationSuite:
    """Reuse only a completed reviewed suite; failed generation never gets cached."""
    path = (
        verification_checkpoint(request, profile, cache_root, image_id)
        if cache_root
        else None
    )
    if path and path.is_file():
        try:
            suite = VerificationSuite.model_validate_json(path.read_text())
            validate_suite(suite, cases, requirements, profile)
            return suite
        except ValueError, SyntaxError:
            pass
    suite = await _draft_verification(
        provider, request, cases, requirements, profile, path
    )
    if path:
        save_snapshot(path, suite)
    return suite
