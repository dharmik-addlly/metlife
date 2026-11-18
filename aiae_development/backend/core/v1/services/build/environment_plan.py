"""Apply AI-designed project environments within operator-provisioned tool limits.

The model can adapt package managers, commands, paths and coding conventions to a
project. Image, networking, resources and executable availability remain host policy.
"""

from core.v1.services.build.native_contract import profile_hash
from model.api.v1.build_runtime import BuildRuntimeProfile, ProjectEnvironmentPlan


def apply_environment_plan(
    profile: BuildRuntimeProfile, plan: ProjectEnvironmentPlan | None
) -> BuildRuntimeProfile:
    """Freeze project commands within the provisioned execution policy."""
    if plan is None:
        if profile.allow_project_commands:
            raise ValueError(
                "Derive environment_plan for this project's stack and conventions."
            )
        return profile
    if not profile.allow_project_commands:
        raise ValueError("This profile permits only its provisioned command contract.")
    return BuildRuntimeProfile.model_validate(
        profile.model_dump()
        | plan.model_dump()
        | {
            "provisioning_sha256": profile_hash(profile),
        }
    )
