"""Ask the model which boundary owns a failure before spending a source repair.

Source citations are validated locally. Retry and edit permissions remain host policy
so a model diagnosis cannot weaken QA or change container privileges.
"""

from dataclasses import replace

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.model_generation import check_feedback, generate_checked
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    VerificationSuite,
)


async def diagnose_failure(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    result: BuildCheck,
    verification: VerificationSuite,
) -> BuildDiagnosis:
    """Validate source citations; keep retry/stop/edit policy outside model control."""
    paths = {file.path for file in project.files} | {
        "verification/" + file.path for file in verification.files
    }

    def validate(value: BuildDiagnosis) -> None:
        """Reject invented paths and unsupported source ownership claims."""
        if not set(value.affected_paths) <= paths:
            raise ValueError(
                "Diagnosis must cite existing project or verification paths."
            )
        if (
            value.category in {"application", "verification"}
            and not value.affected_paths
        ):
            raise ValueError(
                "Source/test diagnoses require at least one affected path."
            )
        if value.category == "verification" and any(
            not path.startswith("verification/") for path in value.affected_paths
        ):
            raise ValueError("Verification diagnoses must identify frozen test paths.")
        if value.category == "application" and not any(
            path in {f.path for f in project.files} for path in value.affected_paths
        ):
            raise ValueError(
                "Application diagnoses require an application source path."
            )

    return await generate_checked(
        provider,
        replace(
            request,
            response_schema=BuildDiagnosis,
            model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            system_instruction=load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS),
            messages=(
                AIMessage(
                    role="user",
                    text="Current source:\n"
                    + project.model_dump_json()
                    + "\nFrozen verification:\n"
                    + verification.model_dump_json()
                    + "\nLatest actual execution:\n"
                    + check_feedback(result),
                ),
            ),
        ),
        validate,
    )
