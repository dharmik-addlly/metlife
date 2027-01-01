"""Google Gemini adapter for the provider-neutral AI boundary.

This module adapts an external platform to an internal AIAE contract so business
services remain provider independent.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import OrderedDict
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import aclosing
from dataclasses import replace
from datetime import datetime
from time import perf_counter
from typing import Protocol, cast

import httpx
from google import genai
from google.auth import load_credentials_from_file
from google.auth.credentials import Credentials
from google.auth.exceptions import DefaultCredentialsError, RefreshError, TransportError
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError
from pydantic_core import from_json

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AIResult,
    AISource,
    output_progress,
    request_metrics,
)
from core.v1.services.agents.runtime.model_deadlines import (
    connect_seconds,
    record_retry_after,
    stream_watch,
)
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
    schema_error,
)
from core.v1.services.requirements.case_baseline import compact_walkthroughs
from core.v1.storage.artifact_storage import ArtifactStorage
from utils.v1.constant import MAX_MESSAGE_BODY_LENGTH
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

_PROVIDER_KEY = "google-vertex-ai"
_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


class GeminiResponse(Protocol):
    """Expose the structured output and safety metadata returned by Gemini."""

    @property
    def parsed(self) -> object | None:
        """Return the response parsed against the requested output schema."""
        ...

    @property
    def usage_metadata(self) -> object | None:
        """Return token usage metadata when Gemini supplies it."""
        ...

    @property
    def prompt_feedback(self) -> object | None:
        """Return prompt-level safety feedback when Gemini supplies it."""
        ...

    @property
    def candidates(self) -> Sequence[object] | None:
        """Return response candidates used for finish and safety checks."""
        ...


class GeminiModels(Protocol):
    """Describe the asynchronous Gemini model operation used by AIAE."""

    async def generate_content(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> GeminiResponse:
        """Generate content from the approved inputs."""
        ...

    async def generate_content_stream(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> AsyncGenerator[types.GenerateContentResponse]:
        """Receive incremental content from Gemini."""
        ...


class GeminiAsyncClient(Protocol):
    """Expose Gemini model operations and asynchronous client cleanup."""

    @property
    def models(self) -> GeminiModels:
        """Return the Gemini model operation interface."""
        ...

    async def aclose(self) -> None:
        """Close gemini async client and release its resources."""
        ...


class GeminiClient(Protocol):
    """Expose the asynchronous interface of a Gemini client."""

    @property
    def aio(self) -> GeminiAsyncClient:
        """Return the asynchronous Gemini client interface."""
        ...


class GeminiClientFactory(Protocol):
    """Create a Gemini client from validated regional configuration."""

    def __call__(
        self,
        *,
        vertexai: bool,
        project: str | None,
        location: str,
        credentials: Credentials | None,
        http_options: types.HttpOptions,
    ) -> GeminiClient:
        """Run the gemini client factory as a callable and return its result."""
        ...


def _create_gemini_client(
    *,
    vertexai: bool,
    project: str | None,
    location: str,
    credentials: Credentials | None,
    http_options: types.HttpOptions,
) -> GeminiClient:
    """Create gemini client and return the resulting value."""
    return cast(
        GeminiClient,
        genai.Client(
            vertexai=vertexai,
            project=project,
            location=location,
            credentials=credentials,
            http_options=http_options,
        ),
    )


def _record_rejected_usage(
    error: StructuredResponseError, usage: object | None
) -> None:
    """Keep provider-reported counts even when the response cannot be accepted."""
    error.input_token_count = getattr(usage, "prompt_token_count", None)
    error.output_token_count = getattr(usage, "candidates_token_count", None)
    error.cached_input_token_count = getattr(usage, "cached_content_token_count", None)


async def _observe_send(request: httpx.Request) -> None:
    """Bound connection setup even when the SDK overrides HTTPX client timeouts."""
    timeout = request.extensions.setdefault("timeout", {})
    connect = timeout.get("connect")
    limit = connect_seconds()
    if connect is None or connect > limit:
        timeout["connect"] = limit
    metrics = request_metrics.get()
    if metrics is None:
        return
    if request.url.path.endswith((":generateContent", ":streamGenerateContent")):
        key = "generation_http_attempts"
    elif request.url.path.endswith("/cachedContents"):
        key = "cache_http_attempts"
    else:
        return
    metrics[key] = int(metrics.get(key, 0)) + 1
    # Count HTTP request bodies only. Never inspect the payload or credentials.
    prefix = key.removesuffix("_http_attempts")
    length = request.headers.get("content-length", "")
    if length.isdecimal():
        size_key = prefix + "_http_body_bytes"
        metrics[size_key] = int(metrics.get(size_key, 0)) + int(length)
    else:
        missing_key = prefix + "_unknown_body_sizes"
        metrics[missing_key] = int(metrics.get(missing_key, 0)) + 1


def _observe_usage(usage: object | None) -> None:
    """Attach provider usage to the active request metrics."""
    metrics = request_metrics.get()
    if metrics is not None:
        for key, attr in (
            ("reasoning_tokens", "thoughts_token_count"),
            ("provider_total_tokens", "total_token_count"),
        ):
            count = getattr(usage, attr, None)
            if isinstance(count, int):
                metrics[key] = count


class GeminiAIProvider:
    """Run governed Gemini requests through the provider-neutral AI contract."""

    route_name = "gemini"

    def __init__(
        self,
        config: GeminiConfig,
        *,
        client_factory: GeminiClientFactory = _create_gemini_client,
    ) -> None:
        """Initialize Gemini with regional settings and a client factory."""
        self._config = config
        self._client_factory = client_factory
        self._client: GeminiClient | None = None
        self._prompt_cache = GeminiPromptCache()
        self._capacity = asyncio.Semaphore(config.GEMINI_EVIDENCE_MAX_CONCURRENCY)

    def bind_worker_cache(
        self,
        handles: OrderedDict[str, tuple[str, datetime]],
        scope: str,
        storage: ArtifactStorage | None = None,
    ) -> None:
        """Limit reuse to the same provider, region and authorization scope."""
        self._prompt_cache.bind(
            handles,
            repr(
                (
                    self._config.GOOGLE_CLOUD_PROJECT,
                    self._config.GOOGLE_CLOUD_LOCATION,
                    self._config.GOOGLE_APPLICATION_CREDENTIALS,
                    scope,
                )
            ),
            storage if scope else None,
        )

    def _get_client(self) -> GeminiClient:
        """Create the regional Gemini client once and return the cached instance."""
        if self._client is None:
            credentials = None
            if self._config.GOOGLE_APPLICATION_CREDENTIALS is not None:
                credentials, _ = load_credentials_from_file(
                    str(self._config.GOOGLE_APPLICATION_CREDENTIALS),
                    scopes=[_CLOUD_PLATFORM_SCOPE],
                )
            self._client = self._client_factory(
                vertexai=True,
                project=self._config.GOOGLE_CLOUD_PROJECT,
                location=self._config.GOOGLE_CLOUD_LOCATION,
                credentials=credentials,
                http_options=types.HttpOptions(
                    api_version="v1",
                    async_client_args={"event_hooks": {"request": [_observe_send]}},
                ),
            )
        return self._client

    async def generate(self, request: AIRequest) -> AIResult:
        """Stream structured work internally and return only validated output."""
        return await self._bounded_generate(request)

    async def generate_stream(
        self, request: AIRequest, on_text: Callable[[str], None]
    ) -> AIResult:
        """Stream the visible answer field while validating the complete response."""
        return await self._bounded_generate(request, on_text)

    async def _bounded_generate(
        self, request: AIRequest, on_text: Callable[[str], None] | None = None
    ) -> AIResult:
        """Apply one request deadline to streamed and non-streamed generation."""
        deadline = (
            agent_run_config.AIAE_MODEL_TIMEOUT_SECONDS
            or self._config.GEMINI_REQUEST_TIMEOUT_SECONDS
        )
        if request.timeout_seconds is not None:
            deadline = min(deadline, request.timeout_seconds)
        try:
            async with (
                asyncio.timeout(deadline),
                self._capacity,
            ):
                return await self._generate(request, on_text)
        except TimeoutError as error:
            if (metrics := request_metrics.get()) is not None:
                metrics["timeout_origin"] = "hard"
            failure = ProviderUnavailableError("provider_timeout")
            failure.detail = "Model request exceeded its configured time budget."
            raise failure from error

    async def _generate(
        self, request: AIRequest, on_text: Callable[[str], None] | None = None
    ) -> AIResult:
        """Generate, validate, and measure one governed Gemini request."""
        started_at = perf_counter()
        try:
            client = self._get_client()
            # Use the same prompt copy for cache identity and generation. Keep
            # the approved evidence intact for validation, display and handover.
            request = replace(
                request,
                sources=tuple(
                    replace(source, content=compact_walkthroughs(source.content))
                    if source.category == "test_case_baseline"
                    and isinstance(source.content, str)
                    else source
                    for source in request.sources
                ),
            )
            metrics = request_metrics.get()
            # Meter retries separately for capped projects and one-call preparation.
            metered_retry = bool(
                metrics
                and (metrics.get("project_budget") or metrics.get("single_dispatch"))
            )
            cache_started = perf_counter()
            cache_name, prefix_count = await self._prompt_cache.get(
                client, request, self._source_content
            )
            if metrics is not None:
                metrics["cache_lookup_ms"] = round(
                    (perf_counter() - cache_started) * 1000
                )
            wire_schema = (
                compact_schema(
                    request.response_schema,
                    coverage_location=request.coverage_location,
                    coverage_subject_ids=request.coverage_subject_ids,
                    candidate_reference_ids=request.candidate_reference_ids,
                    fixture_review=bool(request.fixture_case_ids),
                    revision_binding=request.revision_binding,
                    flow_source_ids=tuple(
                        str(source.artifact_id)
                        for source in request.sources
                        if source.category != "data_flow_design"
                    )
                    if request.response_schema.__name__
                    in {"FlowPart", "CompactFlowPart", "FlowGraph", "DataFlowDesign"}
                    else (),
                )
                or request.response_schema
            )

            if metrics is not None:
                components = payload_components(
                    request, wire_schema if isinstance(wire_schema, dict) else None
                )
                metrics["provider_prompt_bytes"] = sum(components.values())
                metrics["provider_schema_bytes"] = components["schema_bytes"]
                metrics["provider_source_bytes"] = components["source_bytes"]
                metrics["provider_assembly_us"] = max(
                    0,
                    round((perf_counter() - started_at) * 1_000_000)
                    - 1000 * int(metrics["cache_lookup_ms"]),
                )

            emitted = ""

            def emit(text: str) -> None:
                """Forward visible text and record that it reached the caller."""
                nonlocal emitted
                if on_text is not None:
                    on_text(text)
                    emitted += text

            async def send(cached_content: str | None) -> GeminiResponse:
                """Send only uncached content when a cached prompt prefix exists."""
                if metrics is not None:
                    metrics["sdk_sends"] = int(metrics.get("sdk_sends", 0)) + 1
                    metrics["explicit_cache_used"] = bool(cached_content)
                assemble_started = perf_counter()
                selected = self._build_contents(
                    request, skip_sources=prefix_count if cached_content else 0
                )
                config = types.GenerateContentConfig(
                    # Retry admission, cost and backoff belong to the runtime.
                    http_options=types.HttpOptions(
                        retry_options=types.HttpRetryOptions(attempts=1)
                    ),
                    system_instruction=None
                    if cached_content
                    else request.system_instruction,
                    cached_content=cached_content,
                    response_mime_type="application/json",
                    response_schema=wire_schema,
                    **(
                        {"max_output_tokens": request.max_output_tokens}
                        if request.max_output_tokens is not None
                        else {}
                    ),
                    thinking_config=types.ThinkingConfig(
                        thinking_level=self._thinking_level(request.thinking_level)
                    ),
                )
                started = perf_counter()
                if metrics is not None:
                    metrics["provider_assembly_us"] += round(
                        (started - assemble_started) * 1_000_000
                    )
                try:
                    models = client.aio.models
                    stream_api = getattr(models, "generate_content_stream", None)
                    if stream_api is None:
                        return await models.generate_content(
                            model=request.model, contents=selected, config=config
                        )
                    async with stream_watch() as progress:
                        stream = await stream_api(
                            model=request.model, contents=selected, config=config
                        )
                        return await self._collect_stream(
                            stream,
                            request.response_schema,
                            emit if on_text is not None else None,
                            progress=progress,
                        )
                finally:
                    if metrics is not None:
                        metrics["provider_ms"] = int(
                            metrics.get("provider_ms", 0)
                        ) + round((perf_counter() - started) * 1000)

            try:
                response = await send(cache_name)
            except genai_errors.APIError as exc:
                if emitted or not cache_name or exc.code not in {400, 403, 404}:
                    raise
                detail = str(getattr(exc, "message", "") or exc).lower()
                if exc.code != 404 and not any(
                    token in detail
                    for token in ("cache", "cachedcontent", "cached_content")
                ):
                    raise
                logger.info("Explicit cache rejected by provider code=%s", exc.code)
                if metrics is not None:
                    metrics["cache_fallback_code"] = exc.code
                await self._prompt_cache.invalidate(cache_name)
                if metered_retry:
                    raise ProviderUnavailableError("provider_unavailable") from exc
                cache_name = None
                response = await send(None)
            validation_started = perf_counter()
            try:
                _observe_usage(getattr(response, "usage_metadata", None))
                output = self._validate_output(response, request.response_schema)
            except StructuredResponseError as error:
                _record_rejected_usage(error, response.usage_metadata)
                raise
            finally:
                if metrics is not None:
                    metrics["validation_ms"] = round(
                        (perf_counter() - validation_started) * 1000
                    )
            if on_text is not None:
                answer = getattr(output, "answer", None)
                if (
                    getattr(output, "evidence_basis", None)
                    not in {"out_of_scope", "none"}
                    and isinstance(answer, str)
                    and answer.startswith(emitted)
                    and len(emitted) < len(answer) <= MAX_MESSAGE_BODY_LENGTH
                ):
                    on_text(answer[len(emitted) :])
        except (TimeoutError, httpx.TimeoutException) as exc:
            self._raise_unavailable("provider_timeout", exc)
        except (DefaultCredentialsError, RefreshError) as exc:
            self._raise_unavailable("provider_authentication", exc)
        except ValidationError as exc:
            raise schema_error(
                request.response_schema, exc, None, "sdk_validation"
            ) from exc
        except ProviderUnavailableError:
            raise
        except genai_errors.UnknownApiResponseError as exc:
            # A malformed SSE envelope can contain private data from the wire.
            # It is distinct from a model reply rejected by parse_response.
            self._raise_unavailable("provider_unavailable", exc)
        except genai_errors.APIError as exc:
            self._raise_unavailable(self._api_error_code(exc.code), exc)
        except (httpx.RequestError, TransportError) as exc:
            self._raise_unavailable("provider_unavailable", exc)
        except Exception as exc:
            status_code = getattr(exc, "code", None)
            if status_code is None:
                raise
            self._raise_unavailable(self._api_error_code(status_code), exc)

        usage = getattr(response, "usage_metadata", None)
        serialized = json.dumps(
            output.model_dump(mode="json"),
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode()
        logger.info(
            "Gemini usage model=%s prompt_version=%s input_tokens=%s "
            "cached_input_tokens=%s output_tokens=%s latency_ms=%s "
            "explicit_cache_used=%s cacheable_sources=%s",
            request.model,
            request.prompt_version,
            getattr(usage, "prompt_token_count", None),
            getattr(usage, "cached_content_token_count", None),
            getattr(usage, "candidates_token_count", None),
            round((perf_counter() - started_at) * 1000),
            bool(cache_name),
            prefix_count,
        )
        return AIResult(
            output=output,
            provider=_PROVIDER_KEY,
            model=request.model,
            input_token_count=getattr(usage, "prompt_token_count", None),
            output_token_count=getattr(usage, "candidates_token_count", None),
            cached_input_token_count=getattr(usage, "cached_content_token_count", None),
            explicit_cache_used=bool(cache_name),
            latency_ms=max(0, round((perf_counter() - started_at) * 1000)),
            response_hash=hashlib.sha256(serialized).hexdigest(),
            reasoning_parts=GeminiAIProvider._extract_reasoning_parts(response),
        )

    @classmethod
    async def _collect_stream(
        cls,
        stream: AsyncGenerator[types.GenerateContentResponse],
        schema: type[BaseModel],
        emit: Callable[[str], None] | None,
        *,
        progress: Callable[[], None] | None = None,
    ) -> types.GenerateContentResponse:
        """Expose only the answer string, never JSON metadata or reasoning parts."""
        raw = ""
        emitted = ""
        last_emit = 0.0
        usage = None
        stopped = False
        thought_parts: list[types.Part] = []
        count_output = output_progress.get()
        async with aclosing(stream):
            async for frame in stream:
                if progress is not None:
                    progress()
                if frame.usage_metadata is not None:
                    usage = frame.usage_metadata
                    _observe_usage(usage)
                try:
                    stopped = (
                        cls._require_complete(frame, schema, preceding_text=raw)
                        or stopped
                    )
                except StructuredResponseError as error:
                    _record_rejected_usage(error, usage)
                    raise
                for candidate in getattr(frame, "candidates", None) or ():
                    content = getattr(candidate, "content", None)
                    thought_parts.extend(
                        part
                        for part in getattr(content, "parts", None) or ()
                        if getattr(part, "thought", None)
                        or getattr(part, "thought_signature", None)
                    )
                text = frame.text
                if not text:
                    continue
                raw += text
                if count_output is not None:
                    count_output(len(raw))
                if emit is None:
                    # Large artifacts can exceed the chat limit. Parse them once
                    # at completion with the original, unabridged local schema.
                    continue
                if len(raw) > MAX_MESSAGE_BODY_LENGTH * 8:
                    raise ProviderUnavailableError("provider_invalid_response")
                now = perf_counter()
                if now - last_emit < 0.12:
                    continue
                try:
                    partial = from_json(raw, allow_partial="trailing-strings")
                except ValueError:
                    continue
                answer = partial.get("answer") if isinstance(partial, dict) else None
                # Wait for the scope decision before any chat text reaches the UI.
                if schema is GroundedChatOutput and (
                    not isinstance(partial, dict)
                    or partial.get("evidence_basis")
                    not in {"documents", "formal_records", "mixed", "conversation"}
                ):
                    continue
                if (
                    isinstance(answer, str)
                    and len(emitted) < len(answer) <= MAX_MESSAGE_BODY_LENGTH
                    and answer.startswith(emitted)
                ):
                    emit(answer[len(emitted) :])
                    emitted = answer
                    last_emit = now
        if not stopped:
            # A connection can close on a syntactically valid JSON prefix.
            error = StructuredResponseError(
                schema, "incomplete", "The stream closed without a completion signal."
            )
            _record_rejected_usage(error, usage)
            raise error
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    finish_reason=types.FinishReason.STOP,
                    content=types.Content(parts=[*thought_parts, types.Part(text=raw)]),
                )
            ],
            usage_metadata=usage,
        )

    async def aclose(self) -> None:
        """Close gemini ai provider and release its resources."""
        if self._client is not None:
            await self._prompt_cache.close(self._client)
            await self._client.aio.aclose()
            self._client = None

    @staticmethod
    def _thinking_level(level: str) -> types.ThinkingLevel:
        """Convert level to the Gemini thinking-level value."""
        levels = {
            "low": types.ThinkingLevel.LOW,
            "medium": types.ThinkingLevel.MEDIUM,
            "high": types.ThinkingLevel.HIGH,
        }
        if level not in levels:
            raise ValueError("Unsupported Gemini thinking level.")
        return levels[level]

    @staticmethod
    def _extract_reasoning_parts(
        response: GeminiResponse,
    ) -> tuple[tuple[str | None, bytes | None], ...]:
        """Preserve opaque thought text and signatures for multi-turn continuity."""
        extracted: list[tuple[str | None, bytes | None]] = []
        for candidate in getattr(response, "candidates", None) or ():
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", None) or ():
                thought = getattr(part, "thought", None)
                signature = getattr(part, "thought_signature", None)
                if thought or signature:
                    text = getattr(part, "text", None) if thought else None
                    extracted.append(
                        (
                            text if isinstance(text, str) else None,
                            signature if isinstance(signature, bytes) else None,
                        )
                    )
        return tuple(extracted)

    @staticmethod
    def _build_contents(
        request: AIRequest, *, skip_sources: int = 0
    ) -> list[types.Content]:
        """Build contents from validated inputs."""
        # Stable evidence precedes changing questions and repair feedback so provider
        # implicit caching can reuse the identical prefix across related requests.
        contents = [
            GeminiAIProvider._source_content(source)
            for source in request.sources[skip_sources:]
        ]
        for message in request.messages:
            parts: list[types.Part] = []
            if message.role == "assistant" and message.reasoning_parts:
                for thought_text, signature in message.reasoning_parts:
                    kwargs: dict[str, object] = {}
                    if thought_text is not None:
                        kwargs["text"] = thought_text
                        kwargs["thought"] = True
                    if signature is not None:
                        kwargs["thought_signature"] = signature
                    if kwargs:
                        parts.append(types.Part(**kwargs))
            parts.append(types.Part.from_text(text=message.text))
            contents.append(
                types.Content(
                    role="model" if message.role == "assistant" else "user",
                    parts=parts,
                )
            )
        # A fresh generation must end on a user task, even when earlier model
        # turns are present in the conversation history.
        if not request.messages or request.messages[-1].role == "assistant":
            contents.append(
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(
                            text="Complete the requested task using the instructions "
                            "and available sources. Do not invent missing information."
                        )
                    ],
                )
            )
        return contents

    @staticmethod
    def _source_content(source: AISource) -> types.Content:
        """Build content from approved source evidence."""
        label = (
            f"SOURCE\nartifact_id: {source.artifact_id}\n"
            f"filename: {source.display_name}\ncategory: {source.category}\n"
            f"media_type: {source.media_type}\nCONTENT\n"
        )
        parts = [types.Part.from_text(text=label)]
        if isinstance(source.content, bytes):
            parts.append(
                types.Part.from_bytes(
                    data=source.content,
                    mime_type=source.media_type,
                )
            )
        else:
            text = source.content
            if source.media_type == "application/json" and "\n" in text:
                # Remove indentation only. Preserve the original tokens, including
                # number precision, duplicate keys and whitespace inside strings.
                # Unwrap BEGIN/END SOURCE DATA when SourceContextBuilder labelled JSON.
                start_marker = "\nBEGIN SOURCE DATA\n"
                end_marker = "\nEND SOURCE DATA"
                if start_marker in text and text.rstrip().endswith(end_marker):
                    head, _, rest = text.partition(start_marker)
                    body, _, tail = rest.rpartition(end_marker)
                    try:
                        json.loads(body)
                    except ValueError, RecursionError:
                        pass
                    else:
                        packed = "".join(line.strip() for line in body.split("\n"))
                        text = f"{head}{start_marker}{packed}{end_marker}{tail}"
                else:
                    try:
                        json.loads(text)
                    except ValueError, RecursionError:
                        pass
                    else:
                        text = "".join(line.strip() for line in text.split("\n"))
            parts.append(types.Part.from_text(text=text))
        return types.Content(role="user", parts=parts)

    @staticmethod
    def _validate_output(
        response: GeminiResponse,
        schema: type[BaseModel],
    ) -> BaseModel:
        """Validate output and raise a clear error when it is invalid."""
        GeminiAIProvider._require_complete(response, schema)
        raw = getattr(response, "text", None)
        if isinstance(raw, str) and raw.strip():
            return parse_response(raw, schema)
        parsed = getattr(response, "parsed", None)
        if parsed is None:
            raise StructuredResponseError(
                schema, "empty", "The model returned no structured content."
            )
        if isinstance(parsed, BaseModel):
            parsed = parsed.model_dump(mode="json")
        try:
            raw = json.dumps(parsed, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise StructuredResponseError(
                schema, "json", "The model returned an unsupported value."
            ) from exc
        return parse_response(raw, schema, response_source="sdk_parsed")

    @staticmethod
    def _require_complete(
        response: GeminiResponse, schema: type[BaseModel], *, preceding_text: str = ""
    ) -> bool:
        """Reject blocked or interrupted frames and report a clean completion."""
        if GeminiAIProvider._is_safety_blocked(response):
            raise ProviderUnavailableError("provider_safety")
        stopped = False
        for candidate in getattr(response, "candidates", None) or ():
            reason = getattr(candidate, "finish_reason", None)
            reason = getattr(reason, "value", reason)
            if reason == "STOP":
                stopped = True
            if reason == "MAX_TOKENS":
                raise StructuredResponseError(
                    schema,
                    "truncated",
                    "The model reached its output limit before it finished. "
                    "Retry with a smaller independently verifiable section.",
                    raw=(preceding_text + (getattr(response, "text", None) or ""))
                    or None,
                )
            if reason in {
                "RECITATION",
                "BLOCKLIST",
                "PROHIBITED_CONTENT",
                "SPII",
                "MODEL_ARMOR",
                "SAFETY",
            }:
                raise ProviderUnavailableError("provider_safety")
            if reason not in {None, "", "STOP", "FINISH_REASON_UNSPECIFIED"}:
                raise StructuredResponseError(
                    schema,
                    "incomplete",
                    "The model stopped before completing the response.",
                )
        return stopped

    @staticmethod
    def _is_safety_blocked(response: GeminiResponse) -> bool:
        """Return whether safety blocked."""
        feedback = getattr(response, "prompt_feedback", None)
        block_reason = getattr(feedback, "block_reason", None)
        block_value = getattr(block_reason, "value", block_reason)
        if block_value not in {None, "BLOCK_REASON_UNSPECIFIED"}:
            return True
        return any(
            getattr(getattr(candidate, "finish_reason", None), "value", None)
            == "SAFETY"
            or getattr(candidate, "finish_reason", None) == "SAFETY"
            for candidate in (getattr(response, "candidates", None) or ())
        )

    @staticmethod
    def _api_error_code(status_code: object) -> str:
        """Map error code to a stable API error code."""
        if status_code in {401, 403}:
            return "provider_authentication"
        if status_code in {408, 504}:
            return "provider_timeout"
        if status_code in {400, 404, 422}:
            return "provider_invalid_request"
        if status_code == 429:
            return "provider_quota"
        return "provider_unavailable"

    @staticmethod
    def _raise_unavailable(error_code: str, cause: Exception) -> None:
        """Raise the mapped provider error for unavailable."""
        if (metrics := request_metrics.get()) is not None:
            if error_code == "provider_timeout":
                if isinstance(cause, httpx.ConnectTimeout):
                    metrics["timeout_origin"] = "connect"
                elif isinstance(cause, (TimeoutError, httpx.TimeoutException)):
                    metrics["timeout_origin"] = "http"
                else:
                    metrics["timeout_origin"] = "upstream"
            headers = getattr(getattr(cause, "response", None), "headers", None)
            if headers:
                record_retry_after(headers.get("retry-after"))
        # Exception messages and request URLs can include credentials or user data.
        underlying = cause.__cause__ or cause.__context__
        logger.warning(
            "Gemini provider request failed: error_code=%s error_type=%s cause_type=%s",
            error_code,
            type(cause).__name__,
            type(underlying).__name__ if underlying is not None else None,
            extra={"error_code": error_code},
        )
        raise ProviderUnavailableError(error_code) from cause
