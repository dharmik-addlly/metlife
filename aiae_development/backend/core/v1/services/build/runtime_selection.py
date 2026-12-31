"""Choose project environments from approved evidence and provisioned toolchains.

The model selects capabilities, not host execution privileges. Compatible revisions
reuse their exact runtime and frozen tests; changed runtime policy starts fresh QA.
"""

import hashlib
import json
from dataclasses import replace
from uuid import NAMESPACE_URL, uuid5

from config.v1.build_config import BuildConfig
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
    render_prompt,
)
from core.v1.services.agents.runtime.build_profile import public_profile
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AISource,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.environment_plan import apply_environment_plan
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.prompt_context import (
    runtime_instruction as runtime_instruction,
)
from core.v1.services.build.schemas import BuildBundle, VerificationSuite
from core.v1.services.build.structured_generation import generate_checked
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from model.api.v1.build_runtime import BuildRuntimeProfile, BuildRuntimeSelection
from utils.v1.errors import ConflictError


def build_review_feedback(messages: tuple[AIMessage, ...]) -> AISource:
    """Bind the original reviewer text and attribution to a stable evidence source."""
    feedback = render_prompt(
        "build/runtime_selection_messages",
        "reviewed_verification_evidence",
        comments="\n\n".join(message.text for message in messages),
    )
    return AISource(
        artifact_id=uuid5(NAMESPACE_URL, feedback),
        display_name="build-review-feedback.txt",
        category="build_review_feedback",
        media_type="text/plain",
        content=feedback,
    )


def initial_request(evidence: ApprovedEvidence) -> AIRequest:
    """Use the configured provider with the complete approved project context."""
    sources = evidence.execution_sources()
    if evidence.decision_messages:
        decisions = "\n\n".join(message.text for message in evidence.decision_messages)
        sources += (
            AISource(
                artifact_id=uuid5(NAMESPACE_URL, decisions),
                display_name="recorded-project-decisions.txt",
                category="recorded_project_decisions",
                media_type="text/plain",
                content=decisions,
            ),
        )
    if evidence.review_messages:
        sources += (build_review_feedback(evidence.review_messages),)
    return AIRequest(
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/runtime_selection_messages",
                    "specify_executable_checks_for_every_original_test",
                ),
            ),
        ),
        sources=sources,
        response_schema=VerificationSuite,
        model=gemini_config.GEMINI_BUILD_MODEL or gemini_config.GEMINI_MODEL,
        prompt_version="build-v19-tools",
        thinking_level=gemini_config.GEMINI_THINKING_LEVEL,
    )


def same_runtime(previous: BuildBundle, profile: BuildRuntimeProfile) -> bool:
    """Keep source across image and scheduling changes. Checks bind the full profile."""
    prior_runtime = previous.runtime
    if prior_runtime is None:
        return False
    excluded = {
        "image",
        "provisioning_sha256",
        "verification_batch_size",
        "build_cpus",
        "parallel_installs",
        "parallel_static_checks",
    }
    return (
        profile.model_dump(exclude=excluded)
        == prior_runtime.model_dump(exclude=excluded)
        or profile_hash(profile.model_copy(update={"image": prior_runtime.image}))
        == prior_runtime.provisioning_sha256
    )


async def select_runtime(
    provider: AIProvider,
    request: AIRequest,
    settings: BuildConfig,
    previous: BuildBundle | None,
    *,
    planned_profile_id: str | None = None,
) -> BuildRuntimeProfile:
    """Choose a compatible configured profile or fail with explicit environment gaps."""
    profiles = {profile.id: profile for profile in settings.AIAE_BUILD_PROFILES}
    if len(profiles) != len(settings.AIAE_BUILD_PROFILES):
        raise ConflictError("Runtime profile IDs must be unique.")
    if not profiles:
        raise ConflictError(
            "No Build runtime profiles are configured. Set AIAE_BUILD_PROFILES "
            "or AIAE_BUILD_PROFILES_FILE to provision the required toolchain."
        )
    if planned_profile_id is not None:
        planned = profiles.get(planned_profile_id)
        if planned is None or planned.allow_project_commands:
            raise ConflictError(
                "The Build profile recorded in Architecture is no longer available "
                "as a fixed profile. Restore it or revise Architecture before building."
            )
        return planned
    if previous and previous.runtime:
        configured = profiles.get(previous.runtime.id)
        if configured and same_runtime(previous, configured):
            scheduling = {
                "image": configured.image,
                "verification_batch_size": configured.verification_batch_size,
                "build_cpus": configured.build_cpus,
                "parallel_installs": configured.parallel_installs,
                "parallel_static_checks": configured.parallel_static_checks,
            }
            if any(
                getattr(previous.runtime, key) != value
                for key, value in scheduling.items()
            ):
                return previous.runtime.model_copy(
                    update={
                        **scheduling,
                        "provisioning_sha256": profile_hash(configured),
                    }
                )
            return previous.runtime
    catalogue = [_profile_capabilities(profile) for profile in profiles.values()]
    selection_request = replace(
        request,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_RUNTIME),
        response_schema=BuildRuntimeSelection,
        thinking_level=gemini_config.GEMINI_ROUTING_THINKING_LEVEL,
        sources=tuple(
            s
            for s in request.sources
            if s.category
            not in {"html_prototype", "synthetic_dataset", "test_case_baseline"}
        ),
        messages=(
            AIMessage(
                role="user",
                text=render_prompt(
                    "build/runtime_selection_messages",
                    "available_operator_provisioned_environments",
                    dumps_catalogue=json.dumps(catalogue, separators=(",", ":")),
                ),
            ),
        ),
    )

    def check(selection: BuildRuntimeSelection) -> None:
        """Prevent selection of invented images or incomplete availability claims."""
        if selection.profile_id is not None and selection.profile_id not in profiles:
            raise ValueError("Select an existing profile ID or null with blockers.")
        if selection.profile_id is None and not selection.blockers:
            raise ValueError("An unavailable environment requires concrete blockers.")
        if selection.profile_id is not None and not selection.blockers:
            apply_environment_plan(
                profiles[selection.profile_id], selection.environment_plan
            )

    identity = json.dumps(
        {
            "version": "runtime-selection-v2",
            # Bind the local decision to every provisioned toolchain, including
            # values deliberately excluded from the public selection prompt.
            "profiles": [profile_hash(p) for p in profiles.values()],
            "prompt": selection_request.system_instruction,
            "messages": [m.text for m in selection_request.messages],
            "model": selection_request.model,
            "thinking": selection_request.thinking_level,
            "inputs": [
                (str(s.artifact_id), s.category, str(s.content))
                for s in selection_request.sources
            ],
        },
        sort_keys=True,
    )
    path = (
        settings.AIAE_BUILD_ROOT
        / "runtime-selection"
        / (hashlib.sha256(identity.encode()).hexdigest() + ".json")
    )
    selection = None
    try:
        cached = BuildRuntimeSelection.model_validate_json(path.read_text())
        check(cached)
        if cached.profile_id is not None and not cached.blockers:
            selection = cached
    except FileNotFoundError, ValueError:
        pass
    fresh = selection is None
    if selection is None:
        selection = await generate_checked(provider, selection_request, check)
    if selection.profile_id is None or selection.blockers:
        raise ConflictError(
            "Build environment unavailable: " + "; ".join(selection.blockers)
        )
    profile = apply_environment_plan(
        profiles[selection.profile_id], selection.environment_plan
    )
    if fresh:
        save_snapshot(path, selection)
    return profile


def _profile_capabilities(profile: BuildRuntimeProfile) -> dict:
    """Expose selection evidence without operator values or managed source bodies."""
    return public_profile(profile, selection=True)
