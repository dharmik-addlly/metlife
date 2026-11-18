"""Bound structural output repairs without implementing application behaviour.

Both independent verification and application coding use this small helper. Invalid
responses receive actionable feedback; exhaustion fails instead of substituting code.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from inspect import isawaitable
from time import perf_counter
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildProject,
    BuildReview,
    ModelCall,
    VerificationSuite,
)
from core.v1.services.build.verification_integrity import validate_case_links
from model.api.v1.build_runtime import BuildRuntimeProfile
from model.api.v1.code_change import CodeReviewAssessment
from utils.v1.errors import ProviderUnavailableError


def check_feedback(result: BuildCheck) -> str:
    """Send real diagnostics once, without duplicate base64 copies of XML reports."""
    data = result.model_dump()
    data["log"] = "\n".join(
        line
        for line in result.log.splitlines()
        if not line.startswith("AIAE_NATIVE_REPORT=")
    )
    return json.dumps(data)


def repeated_failures(previous: BuildCheck, current: BuildCheck) -> bool:
    """Request diagnosis when the same executed cases fail after a code repair."""

    def failures(check: BuildCheck) -> set[tuple[str, str]]:
        """Read host-validated native reports without trusting model pass flags."""
        return {
            (path, case.get("name", ""))
            for path, raw in check.test_reports.items()
            for case in fromstring(raw).iter("testcase")
            if case.find("failure") is not None or case.find("error") is not None
        }

    try:
        return (
            not previous.passed
            and not current.passed
            and bool(failed := failures(current))
            and failed == failures(previous)
        )
    except ParseError, DefusedXmlException:
        return False


async def generate_checked(
    provider: AIProvider,
    request: AIRequest,
    check: Callable[[BaseModel], Awaitable[None] | None],
) -> BaseModel:
    """Keep model output, validation and usage accounting consistent across roles."""
    current = request
    for attempt in range(3):
        try:
            result = await provider.generate(current)
        except ProviderUnavailableError as error:
            if error.error_code != "provider_invalid_response" or attempt == 2:
                raise
            current = replace(
                request,
                messages=(*request.messages, AIMessage(role="user", text=error.detail)),
            )
            continue
        try:
            output = current.response_schema.model_validate(result.output)
            checked = check(output)
            if isawaitable(checked):
                await checked
            return output
        except (ValueError, SyntaxError, QualityReviewError) as error:
            if attempt == 2:
                raise ProviderUnavailableError("provider_invalid_response") from error
            current = replace(
                current,
                messages=(
                    *request.messages,
                    AIMessage(role="assistant", text=result.output.model_dump_json()),
                    AIMessage(
                        role="user",
                        text="Return a complete corrected response for the original "
                        "inputs. Keep valid prior corrections; for incremental "
                        "edits include their edits again, not only the latest fix. "
                        "Correct the response contract: "
                        + getattr(error, "detail", str(error)),
                    ),
                ),
            )


async def review_candidate(
    provider: AIProvider,
    request: AIRequest,
    project: BuildProject,
    result: BuildCheck,
    verification: VerificationSuite,
    profile: BuildRuntimeProfile | None = None,
    review_messages: tuple[AIMessage, ...] = (),
) -> tuple[BuildReview, bool]:
    """Review the exact checked project and reject unsupported finding paths."""
    from core.v1.services.build.runtime_selection import runtime_instruction

    review_request = replace(
        request,
        response_schema=CodeReviewAssessment,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_REVIEW)
        + "\n\n"
        + runtime_instruction(profile),
        messages=(
            *review_messages,
            AIMessage(
                role="user",
                text=project.model_dump_json()
                + "\nReal checks:\n"
                + check_feedback(result)
                + "\nVerification:\n"
                + verification.model_dump_json(),
            ),
        ),
    )
    paths = {f.path for f in project.files}

    def check(assessment: CodeReviewAssessment) -> None:
        """Require actionable findings against files that actually exist."""
        if any(f.path not in paths for f in assessment.findings):
            raise ValueError("Review findings must reference an existing project path.")

    assessment = await generate_checked(provider, review_request, check)
    if any(f.severity in {"high", "medium"} for f in assessment.findings):
        assessment.verdict = "needs_attention"
    ready = assessment.verdict == "ready"
    return BuildReview(
        attempt=result.attempt,
        project_sha256=result.project_sha256,
        assessment=assessment,
    ), ready


async def check_verification(
    provider: AIProvider,
    request: AIRequest,
    suite: VerificationSuite,
    cases: set[str],
    requirements: set[str],
    profile: BuildRuntimeProfile | None = None,
) -> None:
    """Check semantics before freezing independently generated acceptance tests."""
    from core.v1.services.agents.runtime.quality_review import review_artifact
    from core.v1.services.build.validation import validate_suite

    validate_suite(suite, cases, requirements, profile)
    validate_case_links(suite, request.sources)
    await review_artifact(
        provider,
        replace(request, messages=()),
        suite,
        focus=(
            "Review only these selected original cases: "
            + ", ".join(sorted(cases))
            + ". Other original cases belong to other partitions.\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_REVIEW)
        ),
    )


class BuildProvider:
    """Count every real model response, including rejected verifier reviews."""

    def __init__(self, provider: AIProvider, usage: list[AIResult]) -> None:
        """Scope metering to this build without changing provider behaviour."""
        self.provider = provider
        self.usage = usage
        self.calls: list[ModelCall] = []

    async def generate(self, request: AIRequest) -> AIResult:
        """Record each returned response exactly once before any validation."""
        started = perf_counter()
        result = None
        error_code = None
        try:
            result = await self.provider.generate(request)
            self.usage.append(result)
            return result
        except BaseException as error:
            error_code = getattr(error, "error_code", type(error).__name__)
            raise
        finally:
            self.calls.append(
                ModelCall(
                    schema_name=request.response_schema.__name__,
                    model=request.model,
                    prompt_version=request.prompt_version,
                    status="returned" if result else "failed",
                    latency_ms=int((perf_counter() - started) * 1000),
                    input_tokens=result.input_token_count if result else None,
                    output_tokens=result.output_token_count if result else None,
                    error_code=error_code,
                )
            )

    async def aclose(self) -> None:
        """Delegate explicit closure to the existing provider owner."""
        await self.provider.aclose()
