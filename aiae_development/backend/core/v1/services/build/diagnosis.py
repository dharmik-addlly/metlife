"""Ask the model which boundary owns a failure before spending a source repair.

Source citations are validated locally. Retry and edit permissions remain host policy
so a model diagnosis cannot weaken QA or change container privileges.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from inspect import isawaitable

from defusedxml.ElementTree import fromstring

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIProvider, AIRequest
from core.v1.services.build.editing import ProjectRepair
from core.v1.services.build.model_generation import check_feedback, generate_checked
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildDiagnosis,
    BuildProject,
    VerificationSuite,
)
from core.v1.services.build.verification_generation import verification_context


class DiagnosedRepair(BuildDiagnosis):
    """Offer an optional source patch without authorizing test or runtime edits."""

    repair: ProjectRepair | None = None


def source_gate_failure(result: BuildCheck) -> bool:
    """Identify executed source quality gates before any native tests ran."""
    if result.test_reports or result.tests_run or result.timed_out:
        return False
    for line in result.log.splitlines():
        if not line.startswith("AIAE_STEP_RESULT="):
            continue
        try:
            step = json.loads(line.partition("=")[2])
        except ValueError:
            continue
        if step.get("exit_code") and step.get("stage") in {
            "lint",
            "typecheck",
            "build",
        }:
            return True
    return False


async def diagnose_failure(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    result: BuildCheck,
    verification: VerificationSuite,
    *,
    check_repair: Callable[[ProjectRepair], Awaitable[None] | None] | None = None,
) -> BuildDiagnosis:
    """Validate source citations; keep retry/stop/edit policy outside model control."""
    paths = {file.path for file in project.files} | {
        "verification/" + file.path for file in verification.files
    }
    failures = [
        {"report": path, "test": node.get("name"), "failure": error.text[:4000]}
        for path, raw in result.test_reports.items()
        for node in fromstring(raw).iter("testcase")
        for error in node
        if error.tag in {"failure", "error"} and error.text
    ]

    def validate(value: BuildDiagnosis) -> None:
        """Reject invented paths and unsupported source ownership claims."""
        if not set(value.affected_paths) <= paths:
            raise ValueError(
                "Diagnosis must cite exact existing paths, never directories. "
                "Allowed paths: " + ", ".join(sorted(paths))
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

    async def validate_response(value: BuildDiagnosis) -> None:
        """Apply the same source boundary checks before accepting a proposed patch."""
        validate(value)
        repair = value.repair if isinstance(value, DiagnosedRepair) else None
        if repair is not None:
            if value.category != "application" or check_repair is None:
                raise ValueError(
                    "Only a supported application diagnosis permits repair."
                )
            checked = check_repair(repair)
            if isawaitable(checked):
                await checked

    combined = check_repair is not None
    return await generate_checked(
        provider,
        replace(
            verification_context(request, include_visual_reference=combined),
            response_schema=DiagnosedRepair if combined else BuildDiagnosis,
            model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
            thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            system_instruction=load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS)
            + (
                "\n"
                + load_agent_prompt(AgentPromptName.BUILD_REPAIR)
                + "\n\n"
                + load_agent_prompt(AgentPromptName.BUILD_DIAGNOSIS_REPAIR)
                if combined
                else ""
            ),
            messages=(
                *request.messages[1:],
                AIMessage(
                    role="user",
                    text="Current source:\n"
                    + prompt_project(project)
                    + "\nApplication-owned paths (including developer tests):\n"
                    + ", ".join(sorted(file.path for file in project.files))
                    + "\nFrozen verification:\n"
                    + verification.model_dump_json(
                        exclude={"files"} if combined else None
                    )
                    + "\nLatest actual execution:\n"
                    + check_feedback(result)
                    + "\nAll executed failures (inspect every owner before choosing "
                    "one repair category):\n" + json.dumps(failures),
                ),
            ),
        ),
        validate_response,
    )
