"""Validate bounded structured model output and record build request evidence.

Generation retries and metering are shared by the runtime selector, correction
criteria extractor, and both review paths without importing those workflows.
"""

import hashlib
import json
from collections.abc import Awaitable, Callable, Iterable
from contextlib import suppress
from dataclasses import replace
from functools import cache
from inspect import isawaitable
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, ConfigDict, ValidationError, create_model

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIProvider,
    AIRequest,
    AIResult,
    ProviderMeter,
    json_safe_asdict,
    output_progress,
)
from core.v1.services.agents.runtime.contracts import (
    request_digest as request_digest,
)
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.agents.runtime.quality_review import (
    QualityReviewError,
    candidate_contract_id,
)
from core.v1.services.agents.runtime.request_policy import sanitized_request_trace
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.build.checkpoint import save_snapshot
from core.v1.services.build.schemas import (
    GenerationFeedback,
    ModelCall,
    VerificationFileRepair,
    VerificationSuite,
)
from core.v1.services.requirements.case_baseline import case_sections
from utils.v1.atomic_files import write_text_atomic
from utils.v1.errors import ProviderUnavailableError, SavedBuildRepairError


def reported_total(values: Iterable[int | None]) -> int | None:
    """Keep missing telemetry distinct from a measured zero."""
    counts = [value for value in values if value is not None]
    return sum(counts) if counts else None


def checkpoint_rejection_identity(
    checkpoint: Path, candidate_json: str, detail: str
) -> tuple[str, str]:
    """Identify the same saved candidate and finding across worker attempts."""
    return (
        hashlib.sha256(f"{checkpoint.name}\0{detail}".encode()).hexdigest(),
        hashlib.sha256(candidate_json.encode()).hexdigest(),
    )


@cache
def _note_schema(schema: type[BaseModel], fields: tuple[str, ...]) -> type[BaseModel]:
    """Require all selected notes and retain their actual field constraints."""
    return create_model(
        schema.__name__ + "Notes_" + "_".join(fields),
        __config__=ConfigDict(extra="forbid"),
        **{
            name: (schema.model_fields[name].rebuild_annotation(), ...)
            for name in fields
        },
    )


def _note_correction(
    request: AIRequest, error: StructuredResponseError, allowed: frozenset[str]
) -> tuple[AIRequest, dict] | None:
    """Restrict regeneration to oversized annotations on a complete JSON reply."""
    diagnostics = error.diagnostics
    if not (
        allowed
        and error.raw_response
        and diagnostics.get("category") == "schema"
        and diagnostics.get("schema") == request.response_schema.__name__
        and diagnostics.get("response_source") == "visible_text"
    ):
        return None
    fields = set()
    for issue in diagnostics["issues"]:
        path = issue.get("path")
        if (
            not path
            or path[0] not in allowed
            or issue["issue"] not in {"too_long", "string_too_long"}
        ):
            return None
        fields.add(path[0])
    if not fields or not fields <= request.response_schema.model_fields.keys():
        return None
    # Only schema errors have already cleared the duplicate-key and JSON gates.
    original = json.loads(error.raw_response)
    if not isinstance(original, dict) or not fields <= original.keys():
        return None
    names = tuple(sorted(fields))
    notes = {key: original.pop(key) for key in names}
    try:
        parse_response(json.dumps(original), request.response_schema)
    except StructuredResponseError:
        return None
    return AIRequest(
        system_instruction=render_prompt(
            "build/structured_generation_messages", "shorten_notes"
        ),
        messages=(
            AIMessage(
                "user",
                json.dumps(
                    {"notes": notes, "issues": diagnostics["issues"]},
                    ensure_ascii=False,
                ),
            ),
        ),
        sources=(),
        response_schema=_note_schema(request.response_schema, names),
        model=request.model,
        prompt_version=request.prompt_version + "-notes",
        thinking_level="low"
        if gemini_config.GEMINI_ROUTINE_THINKING_LEVEL == "low"
        else request.thinking_level,
        recovery=True,
        recovery_task=request.recovery_task,
        timeout_seconds=request.timeout_seconds,
        max_output_tokens=request.max_output_tokens,
    ), original


async def generate_checked(
    provider: AIProvider,
    request: AIRequest,
    check: Callable[[BaseModel], Awaitable[None] | None],
    *,
    repair_checkpoint: Path | None = None,
    retry_request: Callable[[Exception], AIRequest | None] | None = None,
    review: Callable[[BaseModel, AIRequest], Awaitable[None] | None] | None = None,
    max_attempts: int | None = None,
    editable_notes: frozenset[str] = frozenset(),
    resume_source_repair: bool = False,
    source_observation: Callable[[BaseModel], AIMessage | None] | None = None,
    source_invocation: Callable[[AIRequest], AIRequest] | None = None,
    regenerate_on_repeat: bool = False,
    initial_candidate: BaseModel | None = None,
    patchable_review: Callable[[QualityReviewError], bool] | None = None,
    patchable_validation: Callable[[BaseModel, Exception], bool] | None = None,
    assembled_source: BaseModel | None = None,
    repair_reviewed: Callable[[BaseModel, tuple[str, ...]], Awaitable[BaseModel]]
    | None = None,
    on_result: Callable[[object], None] | None = None,
) -> BaseModel:
    """Keep model output, validation and usage accounting consistent across roles."""
    current = request
    corrections: list[str] = []
    rejected = set()
    saved = None
    regenerate = False
    # A draft from a previous policy may save generation, never validation
    # or review. An interrupted attempt on the current policy takes precedence.
    pending = None
    repair_base = None
    attempted_repair = False
    review_identity = (
        request_digest(request, provider) if review and repair_checkpoint else None
    )

    def repair_request(candidate: str | None = None) -> AIRequest:
        """Send one copy of each diagnostic, always as untrusted data."""
        messages = request.messages
        if candidate is not None:
            messages = (*messages, AIMessage(role="assistant", text=candidate))
        feedback = render_prompt(
            "build/structured_generation_messages",
            "validation_history",
            diagnostics=json.dumps(
                list(dict.fromkeys(corrections)), ensure_ascii=False
            ),
        )
        return replace(
            request,
            system_instruction=render_prompt(
                "build/structured_generation_messages",
                "controller_validation_corrections_all_still_apply"
                if candidate is not None
                else "regenerate_after_repeated_rejection",
                request_system_instruction=request.system_instruction,
            ),
            messages=(*messages, AIMessage(role="user", text=feedback)),
        )

    if repair_checkpoint:
        # Older workers could leave a partial scratch file on interruption.
        with suppress(FileNotFoundError, json.JSONDecodeError):
            saved = json.loads(repair_checkpoint.read_text())
    # Parallel writers already paid for the first proposal. Run the same
    # validation, checkpoint and correction loop as a single source writer.
    if assembled_source is not None and not saved:
        if not resume_source_repair or initial_candidate is not None:
            raise ValueError("Expected a single assembled source repair.")
        pending = request.response_schema.model_validate(assembled_source)
    if initial_candidate is not None and not saved:
        if review is None:
            raise ValueError("An imported draft requires independent review.")
        pending = request.response_schema.model_validate(initial_candidate.model_dump())
    if saved and saved.get("pending_review"):
        if review_identity and saved["pending_review"] == review_identity:
            with suppress(KeyError, TypeError, ValidationError):
                pending = request.response_schema.model_validate(saved["candidate"])
                corrections = saved.get("corrections", [])
                current = replace(
                    request,
                    system_instruction=saved["instruction"],
                    messages=tuple(
                        AIMessage(
                            message["role"],
                            message["text"],
                            tuple(message.get("questions_with_replies", ())),
                        )
                        for message in saved["messages"]
                    ),
                )
        saved = None
    if saved:
        corrections = saved["corrections"]
        if corrections:
            rejected.add(
                (json.dumps(saved["candidate"], sort_keys=True), corrections[-1])
            )
        regenerate = regenerate_on_repeat and saved.get("regenerate") is True
        if repair_reviewed and saved.get("repair_reviewed") and not regenerate:
            with suppress(ValidationError):
                repair_base = request.response_schema.model_validate(saved["candidate"])
        current = repair_request(None if regenerate else json.dumps(saved["candidate"]))
    if saved and saved.get("provider_feedback"):
        current = replace(
            current,
            messages=(
                *current.messages,
                AIMessage(role="user", text=saved["provider_feedback"]),
            ),
        )
    if max_attempts is None:
        max_attempts = agent_run_config.AIAE_CORRECTION_ATTEMPTS
    if max_attempts < 1:
        raise ValueError("A generation cycle needs at least one attempt.")
    observations: tuple[AIMessage, ...] = ()
    note_retry = None
    attempt = 0
    while attempt < max_attempts:
        edit_error = None
        try:
            invocation = replace(
                current,
                messages=(*current.messages, *observations),
                recovery=current.recovery or bool(corrections) or attempt > 0,
            )
            if pending is not None:
                raw_output, pending = pending, None
            elif note_retry is not None:
                scoped, retained = note_retry
                notes = (await provider.generate(scoped)).output
                checked_notes = parse_response(
                    notes.model_dump_json(), scoped.response_schema
                )
                note_retry = None
                raw_output = parse_response(
                    json.dumps(retained | checked_notes.model_dump(mode="json")),
                    current.response_schema,
                )
            elif repair_base is not None and repair_reviewed is not None:
                # Keep the complete reviewed candidate on disk until edits have
                # assembled successfully. A bad edit spends one normal attempt
                # and retains the complete draft with all prior findings.
                attempted_repair = True
                raw_output, repair_base = repair_base, None
                try:
                    raw_output = await repair_reviewed(raw_output, tuple(corrections))
                except ValueError as error:
                    edit_error = error
            else:
                if source_invocation:
                    invocation = source_invocation(invocation)
                call_result = await provider.generate(invocation)
                if on_result is not None:
                    on_result(call_result)
                raw_output = call_result.output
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
                # After malformed narrow edits, resume the complete proposal
                # with provider feedback instead of replaying the same request.
                saved.pop("repair_reviewed", None)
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
            if note_retry is not None:
                # An invalid summary cannot authorize a new set of actions.
                scoped, retained = note_retry
                note_retry = (
                    replace(scoped, messages=(scoped.messages[0], correction)),
                    retained,
                )
            elif isinstance(error, StructuredResponseError):
                note_retry = _note_correction(invocation, error, editable_notes)
            if note_retry is None and correction not in current.messages:
                current = replace(current, messages=(*current.messages, correction))
            attempt += 1
            continue
        output = None
        try:
            if edit_error is not None:
                raise edit_error
            output = current.response_schema.model_validate(
                raw_output.model_dump() if source_observation else raw_output
            )
            if source_observation and (observation := source_observation(output)):
                observations = (*observations, observation)
                continue
            checked = check(output)
            if isawaitable(checked):
                await checked
            if review is not None:
                if repair_checkpoint:
                    write_text_atomic(
                        repair_checkpoint,
                        json.dumps(
                            {
                                "candidate": output.model_dump(mode="json"),
                                "pending_review": review_identity,
                                "corrections": corrections,
                                "instruction": current.system_instruction,
                                "messages": [
                                    json_safe_asdict(message)
                                    for message in invocation.messages
                                ],
                            }
                        ),
                    )
                reviewed = review(output, invocation)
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
            detail = (
                error.repair_detail
                if isinstance(error, QualityReviewError)
                else getattr(error, "detail", str(error))
            )
            candidate = (output or raw_output).model_dump(mode="json")
            identity = (json.dumps(candidate, sort_keys=True), detail)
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
            if repair_reviewed and output is not None and not regenerate:
                # Default edits reserve a complete fallback. Patch local
                # validation errors too so a 15K-token suite never re-emits
                # verbatim just to fix one broken file. Callers that recognize
                # repairable review fields can still opt into one patch even
                # after a late first review, within the same attempt cap.
                if patchable_validation is not None:
                    # Source patches can be corrected in place while each new
                    # preflight diagnostic still names an editable file.
                    if patchable_validation(output, error):
                        repair_base = output
                elif patchable_review is None:
                    if (
                        isinstance(error, (QualityReviewError, ValueError, SyntaxError))
                        and attempt + 2 < max_attempts
                    ):
                        repair_base = output
                elif (
                    isinstance(error, QualityReviewError)
                    and not attempted_repair
                    and attempt + 1 < max_attempts
                    and patchable_review(error)
                ):
                    repair_base = output
            if repair_checkpoint:
                saved = {
                    "candidate": candidate,
                    "corrections": corrections,
                    **({"regenerate": True} if regenerate else {}),
                    **({"repair_reviewed": True} if repair_base is not None else {}),
                }
                write_text_atomic(repair_checkpoint, json.dumps(saved))
            if switch_strategy:
                current = repair_request()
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
                current = repair_request()
                continue
            if (
                repair_base is None
                and retry_request is not None
                and (scoped := retry_request(error)) is not None
            ):
                # A scoped replacement owns its evidence and resets the read
                # cursor. Replaying earlier observations can append the entire
                # source snapshot to a small citation correction.
                current = scoped
                observations = ()
                continue
            current = repair_request(raw_output.model_dump_json())


def _case_ids(request: AIRequest) -> list[str]:
    """Identify the verification partition by its sorted baseline case IDs."""
    return sorted(
        {
            key
            for source in request.sources
            if source.category == "test_case_baseline"
            for key in case_sections(str(source.content))
        }
    )


def _recovery_task(task_id: str, request: AIRequest) -> str:
    """A frozen QA partition and its review share one bounded repair budget."""
    draft_edit = (
        request.response_schema is VerificationFileRepair
        and request.prompt_version.endswith("-qa-patch")
    )
    verification = (
        draft_edit
        or request.response_schema is VerificationSuite
        or any(
            source.category == "candidate_contract"
            and source.artifact_id == candidate_contract_id(VerificationSuite)
            for source in request.sources
        )
    )
    if verification and (ids := _case_ids(request)):
        digest = hashlib.sha256(",".join(ids).encode()).hexdigest()[:16]
        return f"{task_id}/qa-{digest}"
    return task_id


_STREAM_LABELS = {
    "CodingTurn": "Generating coding actions",
    "BuildProject": "Drafting application",
    "FeaturePatch": "Writing feature changes",
    "ProjectRepair": "Preparing code changes",
    "DiagnosedSourceEdits": "Correcting source",
    "FileEdit": "Correcting an edit",
}


class BuildProvider(ProviderMeter):
    """Count every real model response, including rejected verifier reviews."""

    def __init__(
        self,
        provider: AIProvider,
        usage: list[AIResult],
        trace_path: Path | None = None,
        task_id: str | None = None,
        progress: ProgressReporter | None = None,
    ) -> None:
        """Scope metering to this build without changing provider behaviour."""
        self.provider = provider
        self.usage = usage
        self.calls: list[ModelCall] = []
        self.feedback: list[GenerationFeedback] = []
        self.trace_path = trace_path
        self.task_id = task_id
        self.progress = progress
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
        ids = _case_ids(request)
        count = 0 if error is None else None
        detail = getattr(error, "detail", str(error)) if error else ""
        if isinstance(error, QualityReviewError):
            count = len(error.review.findings)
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
        usage = None
        error_code = None
        try:
            if self.task_id:
                request = replace(
                    request, recovery_task=_recovery_task(self.task_id, request)
                )
            label = _STREAM_LABELS.get(request.response_schema.__name__)
            if request.response_schema.__name__ == "FeaturePatch":
                side = request.prompt_version.rsplit("-", 1)[-1]
                if side in {"frontend", "backend"}:
                    label = f"Writing {side} changes"
            last_update = None

            def on_output(characters: int) -> None:
                """Show the first frame immediately and bound durable event writes."""
                nonlocal last_update
                now = perf_counter()
                if last_update is not None and now - last_update < 5:
                    return
                last_update = now
                report_progress(
                    self.progress,
                    stage="build",
                    step="coding_output",
                    task_id=self.task_id,
                    message=f"{label} · {characters:,} characters received",
                )

            with output_progress.set(on_output if label and self.progress else None):
                result = await self.provider.generate(request)
            usage = result
            self.usage.append(result)
            return result
        except BaseException as error:
            if isinstance(error, StructuredResponseError):
                usage = error
            error_code = getattr(error, "error_code", type(error).__name__)
            raise
        finally:
            self.calls.append(
                ModelCall(
                    schema_name=request.response_schema.__name__,
                    model=request.model,
                    prompt_version=request.prompt_version,
                    status="failed" if error_code is not None else "returned",
                    latency_ms=int((perf_counter() - started) * 1000),
                    input_tokens=usage.input_token_count if usage else None,
                    output_tokens=usage.output_token_count if usage else None,
                    cached_input_tokens=usage.cached_input_token_count
                    if usage
                    else None,
                    error_code=error_code,
                    request_trace=sanitized_request_trace(request),
                )
            )
            self.save_trace()

    async def aclose(self) -> None:
        """Delegate explicit closure to the existing provider owner."""
        await self.provider.aclose()
