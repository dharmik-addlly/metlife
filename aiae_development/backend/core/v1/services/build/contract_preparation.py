"""Prepare the public acceptance interface without starting a build.

Use only settled evidence and an installed runtime pinned by the approved design.
"""

from dataclasses import replace

from config.v1.build_config import BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.build.image_provisioning import _installed
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    select_runtime,
)
from core.v1.services.build.verification_generation import prepare_verification_contract
from core.v1.services.delivery_stages.architecture_profile import (
    architecture_profile_id,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.planning.preflight import require_named_fixtures
from core.v1.services.prototype.schemas import PrototypeBundle
from core.v1.services.requirements.case_baseline import (
    case_requirement_links,
    deferred_tests,
)


async def prepare_build_contract(
    provider: AIProvider, evidence: ApprovedEvidence
) -> bool:
    """Use a known runtime and settled case selection for a first build only."""
    settings = BuildConfig()
    if not settings.AIAE_BUILD_ENABLED:
        return False
    sources = {s.category: s.content for s in evidence.execution_sources()}
    profile_id = architecture_profile_id(sources["architecture_design"])
    baseline = str(sources["test_case_baseline"])
    if not profile_id or deferred_tests(baseline):
        return False
    cases = set(case_requirement_links(baseline))
    request = initial_request(evidence)
    profile = await select_runtime(
        provider, request, settings, None, planned_profile_id=profile_id
    )
    if not 0 < profile.verification_batch_size < len(cases):
        return False
    prototype = PrototypeBundle.model_validate_json(sources["html_prototype"]).plan
    if (
        prototype.open_decisions
        or any(screen.open_decisions for screen in prototype.screens)
        or any(item.disposition == "blocked" for item in prototype.coverage)
    ):
        return False
    require_named_fixtures(baseline, str(sources["synthetic_dataset"]))
    image_id = await _installed(profile.image)
    if not image_id:
        return False
    request = replace(
        request,
        system_instruction=runtime_instruction(profile)
        + "\n\n"
        + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
    )
    await prepare_verification_contract(
        provider,
        request,
        cases,
        profile,
        settings.AIAE_BUILD_ROOT / "verification-cache",
        image_id,
    )
    return True
