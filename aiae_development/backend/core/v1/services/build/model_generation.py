"""Bound structural output repairs without implementing application behaviour.

Both independent verification and application coding use this small helper. Invalid
responses receive actionable feedback; exhaustion fails instead of substituting code.
"""

import hashlib
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import replace
from inspect import isawaitable
from pathlib import Path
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
from core.v1.services.build.runtime_seeds import prompt_project
from core.v1.services.build.schemas import (
    BuildCheck,
    BuildProject,
    BuildReview,
    GenerationFeedback,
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


def review_feedback(result: BuildCheck) -> str:
    """Keep verified outcomes and hashes without repeating passing report bodies."""
    if not result.passed:
        return check_feedback(result)
    data = result.model_dump(exclude={"log", "test_reports"})
    records = []
    for line in result.log.splitlines():
        if line.startswith("AIAE_STEP_RESULT="):
            try:
                records.append(json.loads(line.partition("=")[2]))
            except ValueError:
                records.append({"unparsed_record": line[:500]})
    data["reported_command_records"] = records
    data["log_sha256"] = hashlib.sha256(result.log.encode()).hexdigest()
    data["native_reports"] = {
        path: {
            "sha256": hashlib.sha256(raw.encode()).hexdigest(),
            "executed_cases": [
                {"name": case.get("name"), "class": case.get("classname")}
                for case in fromstring(raw).iter("testcase")
            ],
        }
        for path, raw in result.test_reports.items()
    }
    data["evidence_note"] = (
        "These reports passed host native-evidence validation. Complete logs and "
        "original report bytes remain in the immutable BuildCheck and QA export."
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
    *,
    repair_checkpoint: Path | None = None,
    review: Callable[[BaseModel, AIRequest], Awaitable[None] | None] | None = None,
    max_attempts: int = 3,
    max_total_attempts: int = 6,
) -> BaseModel:
    """Keep model output, validation and usage accounting consistent across roles."""
    current = request
    corrections: list[str] = []
    rejected = set()
    if repair_checkpoint and repair_checkpoint.is_file():
        saved = json.loads(repair_checkpoint.read_text())
        corrections = saved["corrections"]
        current = replace(
            request,
            system_instruction=request.system_instruction
            + "\nController validation corrections (all still apply):\n"
            + "\n".join(corrections),
            messages=(
                *request.messages,
                AIMessage(role="assistant", text=json.dumps(saved["candidate"])),
                AIMessage(
                    role="user",
                    text="Resume the unfinished draft. Return a complete corrected "
                    "response satisfying every controller correction above.",
                ),
            ),
        )
    if max_attempts < 1 or max_total_attempts < max_attempts:
        raise ValueError("Generation attempt limits must be positive and bounded.")
    attempt_limit = (
        min(max_attempts, max_total_attempts - len(corrections))
        if repair_checkpoint
        else max_attempts
    )
    if attempt_limit <= 0:
        raise ProviderUnavailableError("provider_invalid_response")
    for attempt in range(attempt_limit):
        try:
            result = await provider.generate(current)
        except ProviderUnavailableError as error:
            if isinstance(provider, BuildProvider):
                provider.record_feedback(request, attempt, None, error)
            if (
                error.error_code != "provider_invalid_response"
                or attempt == attempt_limit - 1
            ):
                raise
            current = replace(
                current,
                messages=(
                    *current.messages,
                    AIMessage(
                        role="user", text=getattr(error, "detail", error.message)
                    ),
                ),
            )
            continue
        output = None
        try:
            output = current.response_schema.model_validate(result.output)
            checked = check(output)
            if isawaitable(checked):
                await checked
            if review is not None:
                reviewed = review(output, current)
                if isawaitable(reviewed):
                    await reviewed
            if isinstance(provider, BuildProvider):
                provider.record_feedback(request, attempt, output, None)
            if repair_checkpoint:
                repair_checkpoint.unlink(missing_ok=True)
            return output
        except (ValueError, SyntaxError, QualityReviewError) as error:
            if isinstance(provider, BuildProvider):
                provider.record_feedback(request, attempt, output, error)
            detail = getattr(error, "detail", str(error))
            identity = (result.output.model_dump_json(), detail)
            unchanged_rejection = identity in rejected
            rejected.add(identity)
            corrections.append(detail)
            if repair_checkpoint:
                repair_checkpoint.parent.mkdir(parents=True, exist_ok=True)
                repair_checkpoint.write_text(
                    json.dumps(
                        {
                            "candidate": result.output.model_dump(mode="json"),
                            "corrections": corrections,
                        }
                    )
                )
            if unchanged_rejection or attempt == attempt_limit - 1:
                raise ProviderUnavailableError("provider_invalid_response") from error
            current = replace(
                current,
                system_instruction=request.system_instruction
                + "\n\nController validation corrections (all still apply):\n"
                + "\n".join(corrections),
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
    from core.v1.services.build.verification_generation import verification_context

    task_scope = next(
        (
            source.content
            for source in request.sources
            if source.category == "build_task_scope"
        ),
        None,
    )
    review_request = replace(
        verification_context(request),
        response_schema=CodeReviewAssessment,
        model=gemini_config.GEMINI_REVIEW_MODEL or request.model,
        thinking_level=gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
        system_instruction=load_agent_prompt(AgentPromptName.BUILD_REVIEW)
        + "\n\n"
        + runtime_instruction(profile)
        + (
            "\n\nController-authorized cumulative task scope:\n"
            + str(task_scope)
            + "\nReject new business features owned only by pending tasks, "
            "even when the model maps their files to the current task. Shared UI "
            "rendering or contracts needed by active cases do not authorize future "
            "business operations. Cite the actual unauthorized implementation path. "
            "Do not infer scope from a passing test count or a task mapping alone."
            " A pinned repository_baseline may already contain other features. "
            "Preserving their existing behavior is allowed and regression checks "
            "remain mandatory; compare the baseline before alleging new scope."
            if task_scope
            else ""
        ),
        messages=(
            AIMessage(
                role="user",
                text=prompt_project(project)
                + "\nReal checks:\n"
                + review_feedback(result)
                + "\nVerification:\n"
                + verification.model_dump_json(exclude={"files"}),
            ),
            *review_messages,
            *(
                (
                    AIMessage(
                        role="user",
                        text=(
                            "Audit every correction against current source. "
                            "Cite file paths and short source evidence in the "
                            "summary. Report unclosed corrections as findings. "
                            "Folder names, prior reviews, developer assertions "
                            "and finite passing test counts cannot prove closure."
                        ),
                    ),
                )
                if review_messages
                else ()
            ),
        ),
    )
    criteria = None
    if review_messages:
        from core.v1.services.build.correction_review import (
            CorrectiveReview,
            correction_criteria,
            reconcile_corrections,
        )

        criteria = await correction_criteria(provider, review_request, review_messages)
        review_request = replace(
            review_request,
            response_schema=CorrectiveReview,
            prompt_version=request.prompt_version + "-corrections-v2",
            system_instruction=load_agent_prompt(
                AgentPromptName.BUILD_CORRECTION_REVIEW
            )
            + "\n\n"
            + runtime_instruction(profile),
            sources=tuple(
                source
                for source in review_request.sources
                if source.category
                in {"requirement_baseline", "build_task_scope", "html_prototype"}
            ),
            messages=(
                AIMessage(
                    role="user",
                    text="Current source and task mappings; seek counterexamples:\n"
                    + prompt_project(project),
                ),
                *review_messages,
                AIMessage(
                    role="user",
                    text="Independently extracted correction catalog:\n"
                    + criteria.model_dump_json(),
                ),
            ),
        )
    paths = {f.path for f in project.files}

    def check(assessment: CodeReviewAssessment) -> None:
        """Require actionable findings against files that actually exist."""
        if any(f.path not in paths for f in assessment.findings):
            raise ValueError("Review findings must reference an existing project path.")
        if criteria is not None:
            reconcile_corrections(assessment, criteria, project)

    raw_assessment = await generate_checked(provider, review_request, check)
    checks = (
        [item.model_dump() for item in raw_assessment.correction_checks]
        if criteria is not None
        else []
    )
    assessment = (
        reconcile_corrections(raw_assessment, criteria, project)
        if criteria is not None
        else raw_assessment
    )
    ready = assessment.verdict == "ready" and not any(
        finding.severity in {"high", "medium"} for finding in assessment.findings
    )
    return BuildReview(
        attempt=result.attempt,
        project_sha256=result.project_sha256,
        assessment=assessment,
        correction_checks=checks,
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
        request,
        suite,
        focus=(
            "Review only these selected original cases: "
            + ", ".join(sorted(cases))
            + ". Other original cases belong to other partitions.\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION_REVIEW)
            + "\nEarlier findings are a checklist, not proof of current failure. "
            "Recheck every prior finding against the current test bodies; retain "
            "unfixed clauses even when a different clause has been repaired."
        ),
    )


class BuildProvider:
    """Count every real model response, including rejected verifier reviews."""

    def __init__(
        self,
        provider: AIProvider,
        usage: list[AIResult],
        trace_path: Path | None = None,
    ) -> None:
        """Scope metering to this build without changing provider behaviour."""
        self.provider = provider
        self.usage = usage
        self.calls: list[ModelCall] = []
        self.feedback: list[GenerationFeedback] = []
        self.trace_path = trace_path
        self.started = perf_counter()

    def save_trace(self) -> None:
        """Retain failures occurring before an application checkpoint exists."""
        if self.trace_path is None:
            return
        from core.v1.services.build.checkpoint import save_snapshot

        class Trace(BaseModel):
            """Retain observed model requests and validation feedback for recovery."""

            calls: list[ModelCall]
            feedback: list[GenerationFeedback]
            elapsed_ms: int

        save_snapshot(
            self.trace_path,
            Trace(
                calls=self.calls,
                feedback=self.feedback,
                elapsed_ms=int((perf_counter() - self.started) * 1000),
            ),
        )

    def record_feedback(
        self,
        request: AIRequest,
        attempt: int,
        output: BaseModel | None,
        error: BaseException | None,
    ) -> None:
        """Count improvements only when comparable review findings decrease."""
        ids = sorted(
            {
                key
                for source in request.sources
                if source.category == "test_case_baseline"
                for key in re.findall(r"\bTC-\d{3,}\b", str(source.content))
            }
        )
        count = 0 if error is None else None
        detail = getattr(error, "detail", str(error)) if error else ""
        if isinstance(error, QualityReviewError):
            count = len(json.loads(error.detail)["findings"])
        record = GenerationFeedback(
            schema_name=request.response_schema.__name__,
            case_ids=ids,
            attempt=attempt + 1,
            accepted=error is None,
            blocking_findings=count,
            candidate_sha256=hashlib.sha256(
                output.model_dump_json().encode()
            ).hexdigest()
            if output
            else None,
            detail=detail[:12000],
        )
        prior = next(
            (
                row
                for row in reversed(self.feedback)
                if row.schema_name == record.schema_name and row.case_ids == ids
            ),
            None,
        )
        if prior and prior.blocking_findings is not None and count is not None:
            record.improved_from_previous = (
                prior.candidate_sha256 != record.candidate_sha256
                and count < prior.blocking_findings
            )
        self.feedback.append(record)
        self.save_trace()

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
            self.save_trace()

    async def aclose(self) -> None:
        """Delegate explicit closure to the existing provider owner."""
        await self.provider.aclose()
