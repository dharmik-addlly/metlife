"""Validate bounded structured model output and record build request evidence.

Generation retries and metering are shared by the runtime selector, correction
criteria extractor, and both review paths without importing those workflows.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import asdict, replace
from inspect import isawaitable
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
)
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.schemas import GenerationFeedback, ModelCall
from core.v1.services.requirements.case_baseline import case_sections
from utils.v1.atomic_files import write_text_atomic
from utils.v1.errors import ProviderUnavailableError, SavedBuildRepairError


def request_digest(request: AIRequest, provider: AIProvider, **scope: object) -> str:
    """Bind scratch reuse to exact request evidence without storing raw inputs."""
    identity = {
        "scope": scope,
        "provider": type(provider).__module__ + "." + type(provider).__qualname__,
        "model": request.model,
        "thinking": request.thinking_level,
        "version": request.prompt_version,
        "schema": request.response_schema.model_json_schema(),
        "instruction": request.system_instruction,
        "messages": [asdict(message) for message in request.messages],
        "sources": [
            (
                str(source.artifact_id),
                source.category,
                source.display_name,
                source.media_type,
                hashlib.sha256(
                    source.content.encode()
                    if isinstance(source.content, str)
                    else source.content
                ).hexdigest(),
            )
            for source in request.sources
        ],
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def checkpoint_rejection_identity(
    checkpoint: Path, candidate_json: str, detail: str
) -> tuple[str, str]:
    """Identify the same saved candidate and finding across worker attempts."""
    return (
        hashlib.sha256(f"{checkpoint.name}\0{detail}".encode()).hexdigest(),
        hashlib.sha256(candidate_json.encode()).hexdigest(),
    )


async def generate_checked(
    provider: AIProvider,
    request: AIRequest,
    check: Callable[[BaseModel], Awaitable[None] | None],
    *,
    repair_checkpoint: Path | None = None,
    retry_request: Callable[[Exception], AIRequest | None] | None = None,
    review: Callable[[BaseModel, AIRequest], Awaitable[None] | None] | None = None,
    max_attempts: int = 3,
    resume_source_repair: bool = False,
    source_observation: Callable[[BaseModel], AIMessage | None] | None = None,
    regenerate_on_repeat: bool = False,
) -> BaseModel:
    """Keep model output, validation and usage accounting consistent across roles."""
    current = request
    corrections: list[str] = []
    rejected = set()
    saved = None
    regenerate = False

    def fresh_request() -> AIRequest:
        """Preserve approved inputs and findings without anchoring a new draft."""
        return replace(
            request,
            system_instruction=render_prompt(
                "build/structured_generation_messages",
                "regenerate_after_repeated_rejection",
                request_system_instruction=request.system_instruction,
                join_corrections="\n".join(dict.fromkeys(corrections)),
            ),
        )

    if repair_checkpoint:
        # Older workers could leave a partial scratch file on interruption.
        with suppress(FileNotFoundError, json.JSONDecodeError):
            saved = json.loads(repair_checkpoint.read_text())
    if saved:
        corrections = saved["corrections"]
        if corrections:
            rejected.add(
                (json.dumps(saved["candidate"], sort_keys=True), corrections[-1])
            )
        regenerate = regenerate_on_repeat and saved.get("regenerate") is True
        current = (
            fresh_request()
            if regenerate
            else replace(
                request,
                system_instruction=render_prompt(
                    "build/structured_generation_messages",
                    "controller_validation_corrections_all_still_apply",
                    request_system_instruction=request.system_instruction,
                    join_corrections="\n".join(dict.fromkeys(corrections)),
                ),
                messages=(
                    *request.messages,
                    AIMessage(role="assistant", text=json.dumps(saved["candidate"])),
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/structured_generation_messages",
                            "resume_the_unfinished_draft_return_a_complete",
                        ),
                    ),
                ),
            )
        )
    if saved and saved.get("provider_feedback"):
        current = replace(
            current,
            messages=(
                *current.messages,
                AIMessage(role="user", text=saved["provider_feedback"]),
            ),
        )
    if max_attempts < 1:
        raise ValueError("A generation cycle needs at least one attempt.")
    observations: tuple[AIMessage, ...] = ()
    attempt = 0
    while attempt < max_attempts:
        try:
            result = await provider.generate(
                replace(current, messages=(*current.messages, *observations))
                if observations
                else current
            )
        except ProviderUnavailableError as error:
            if isinstance(provider, BuildProvider):
                provider.record_feedback(request, attempt, None, error)
            if error.error_code != "provider_invalid_response":
                raise
            feedback = render_prompt(
                "build/structured_generation_messages",
                "the_provider_response_did_not_match_the",
                error_message=getattr(error, "detail", error.message),
            )
            if resume_source_repair and repair_checkpoint and saved and corrections:
                saved["provider_feedback"] = feedback
                write_text_atomic(repair_checkpoint, json.dumps(saved))
                if attempt == max_attempts - 1:
                    # Resume only a saved proposal that still matches the schema.
                    with suppress(ValueError):
                        request.response_schema.model_validate(saved["candidate"])
                        raise SavedBuildRepairError(
                            "provider_invalid_response",
                            message="The source repair and feedback are saved.",
                        ) from error
            if attempt == max_attempts - 1:
                raise
            correction = AIMessage(role="user", text=feedback)
            if correction not in current.messages:
                current = replace(current, messages=(*current.messages, correction))
            attempt += 1
            continue
        output = None
        try:
            output = current.response_schema.model_validate(
                result.output.model_dump() if source_observation else result.output
            )
            if source_observation and (observation := source_observation(output)):
                observations = (*observations, observation)
                continue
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
            identity = (
                json.dumps(result.output.model_dump(mode="json"), sort_keys=True),
                detail,
            )
            unchanged_rejection = identity in rejected
            rejected.add(identity)
            # Keep the last two occurrences for the line-anchor fallback. A
            # repeated verdict must not grow the resumed prompt on every claim.
            if corrections.count(detail) >= 2:
                corrections = [item for item in corrections if item != detail] + [
                    detail
                ]
            corrections.append(detail)
            switch_strategy = (
                unchanged_rejection
                and regenerate_on_repeat
                and not regenerate
                and attempt + 1 < max_attempts
            )
            regenerate = regenerate or switch_strategy
            if repair_checkpoint:
                saved = {
                    "candidate": result.output.model_dump(mode="json"),
                    "corrections": corrections,
                    **({"regenerate": True} if regenerate else {}),
                }
                write_text_atomic(repair_checkpoint, json.dumps(saved))
            if switch_strategy:
                current = fresh_request()
                observations = ()
                attempt += 1
                continue
            if unchanged_rejection or attempt == max_attempts - 1:
                if isinstance(error, QualityReviewError):
                    failure = error
                elif (
                    resume_source_repair
                    and repair_checkpoint is not None
                    and output is not None
                    and not unchanged_rejection
                ):
                    raise SavedBuildRepairError(
                        "provider_invalid_response",
                        message="The source repair and feedback are saved.",
                    ) from error
                else:
                    failure = ProviderUnavailableError("provider_invalid_response")
                if unchanged_rejection and repair_checkpoint is not None:
                    failure.rejected_build_checkpoint = checkpoint_rejection_identity(
                        repair_checkpoint, identity[0], detail
                    )
                if failure is error:
                    raise
                raise failure from error
            attempt += 1
            if regenerate:
                current = fresh_request()
                continue
            if (
                retry_request is not None
                and (scoped := retry_request(error)) is not None
            ):
                current = scoped
                continue
            current = replace(
                current,
                system_instruction=render_prompt(
                    "build/structured_generation_messages",
                    "controller_validation_corrections_all_still_apply",
                    request_system_instruction=request.system_instruction,
                    join_corrections="\n".join(dict.fromkeys(corrections)),
                ),
                messages=(
                    *request.messages,
                    AIMessage(role="assistant", text=result.output.model_dump_json()),
                    AIMessage(
                        role="user",
                        text=render_prompt(
                            "build/structured_generation_messages",
                            "return_a_complete_corrected_response_for_the",
                            str_error=getattr(error, "detail", str(error)),
                        ),
                    ),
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
                for key in case_sections(str(source.content))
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
