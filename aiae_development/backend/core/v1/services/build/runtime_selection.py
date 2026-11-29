"""Choose project environments from approved evidence and provisioned toolchains.

The model selects capabilities, not host execution privileges. Compatible revisions
reuse their exact runtime and frozen tests; changed runtime policy starts fresh QA.
"""

import json
from dataclasses import replace
from pathlib import Path

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.environment_plan import apply_environment_plan
from core.v1.services.build.model_generation import generate_checked
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.schemas import BuildBundle, VerificationSuite
from core.v1.services.requirements.evidence_service import ApprovedEvidence
from model.api.v1.build_runtime import BuildRuntimeProfile, BuildRuntimeSelection
from utils.v1.errors import ConflictError


def runtime_instruction(profile: BuildRuntimeProfile | None) -> str:
    """Provide the actual stack contract to the coder, verifier and reviewer."""
    if profile is None:
        return (
            (
                Path(__file__).resolve().parents[4]
                / "docs/runtime-profiles/python-stdlib.md"
            )
            .read_text(encoding="utf-8")
            .strip()
        )
    return (
        "## Selected runtime contract\n"
        + profile.model_dump_json(indent=2)
        + "\nUse runtime_id="
        + profile.id
        + ". Native tests must write real JUnit XML to the configured paths. "
        "Commands substitute ${PROJECT}, ${WORK}, ${VERIFICATION}, "
        "${DEVELOPER_REPORT} and ${ACCEPTANCE_REPORT}. "
        "Native test processes receive AIAE_PROJECT_DIR (candidate root), "
        "AIAE_VERIFICATION_DIR (protected test root), AIAE_DEVELOPER_REPORT and "
        "AIAE_ACCEPTANCE_REPORT. PROJECT is a command placeholder, not an "
        "environment variable. Resolve candidate files with AIAE_PROJECT_DIR, "
        "never verification __file__ parents or filesystem-root aliases. "
        "The controller's Python is infrastructure; "
        "it does not prescribe the application language."
    )


def initial_request(evidence: ApprovedEvidence) -> AIRequest:
    """Use the configured provider with the complete approved project context."""
    return AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
        messages=(
            AIMessage(
                role="user",
                text="Specify executable checks for every original test case "
                "and a fair public interface contract.",
            ),
        ),
        sources=tuple(row.source for row in (evidence, *evidence.additional)),
        response_schema=VerificationSuite,
        model=gemini_config.GEMINI_BUILD_MODEL or gemini_config.GEMINI_MODEL,
        prompt_version="build-v14-tools",
        max_output_tokens=gemini_config.GEMINI_BUILD_MAX_OUTPUT_TOKENS,
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )


def same_runtime(previous: BuildBundle, profile: BuildRuntimeProfile | None) -> bool:
    """Retain frozen checks only when the runtime policy has not changed."""
    if previous.runtime is None or profile is None:
        return previous.runtime is None and profile is None
    return profile_hash(previous.runtime) == profile_hash(
        profile
    ) or previous.runtime.provisioning_sha256 == profile_hash(profile)


async def select_runtime(
    provider: AIProvider,
    request: AIRequest,
    settings: BuildConfig,
    previous: BuildBundle | None,
) -> BuildRuntimeProfile | None:
    """Choose a compatible configured profile or fail with explicit environment gaps."""
    profiles = {profile.id: profile for profile in settings.AIAE_BUILD_PROFILES}
    if (
        len(profiles) != len(settings.AIAE_BUILD_PROFILES)
        or "python-stdlib" in profiles
    ):
        raise ConflictError(
            "Runtime profile IDs must be unique; python-stdlib is reserved."
        )
    available: dict[str, BuildRuntimeProfile | None] = dict(profiles)
    if settings.AIAE_BUILD_BUILTIN_RUNTIME_ENABLED:
        available["python-stdlib"] = None
    if not available:
        raise ConflictError(
            "No Build runtime profiles are configured. Set AIAE_BUILD_PROFILES "
            "or AIAE_BUILD_PROFILES_FILE to provision the required toolchain."
        )
    if previous:
        previous_id = previous.runtime.id if previous.runtime else "python-stdlib"
        if previous_id in available and same_runtime(previous, available[previous_id]):
            return previous.runtime
    catalogue = [
        profile.model_dump(mode="json")
        if profile
        else {
            "id": "python-stdlib",
            "description": "Python 3.14 stdlib WSGI/SQLite only; "
            "no external packages/services",
            "allow_project_commands": False,
            "environment_plan": None,
            "instructions": runtime_instruction(None),
        }
        for profile in available.values()
    ]
    selection_request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_RUNTIME),
        response_schema=BuildRuntimeSelection,
        messages=(
            AIMessage(
                role="user",
                text="Available operator-provisioned environments:\n"
                + json.dumps(catalogue),
            ),
        ),
    )

    def check(selection: BuildRuntimeSelection) -> None:
        """Prevent selection of invented images or incomplete availability claims."""
        if selection.profile_id is not None and selection.profile_id not in available:
            raise ValueError("Select an existing profile ID or null with blockers.")
        if selection.profile_id is None and not selection.blockers:
            raise ValueError("An unavailable environment requires concrete blockers.")
        if selection.profile_id is not None and not selection.blockers:
            selected = available[selection.profile_id]
            if selected:
                apply_environment_plan(selected, selection.environment_plan)
            elif selection.environment_plan:
                raise ValueError(
                    "The legacy built-in profile cannot change its fixed runtime."
                )

    selection = await generate_checked(provider, selection_request, check)
    if selection.profile_id is None or selection.blockers:
        raise ConflictError(
            "Build environment unavailable: " + "; ".join(selection.blockers)
        )
    selected = available[selection.profile_id]
    return (
        apply_environment_plan(selected, selection.environment_plan)
        if selected
        else None
    )
