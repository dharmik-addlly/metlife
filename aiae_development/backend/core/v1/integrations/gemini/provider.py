"""Google Gemini adapter for the provider-neutral AI boundary.

This module adapts an external platform to an internal AIAE contract so business
services remain provider independent.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Sequence
from time import perf_counter
from typing import Protocol, cast

from google import genai
from google.auth import load_credentials_from_file
from google.auth.credentials import Credentials
from google.auth.exceptions import DefaultCredentialsError, RefreshError
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.contracts import AIRequest, AIResult, AISource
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


class GeminiAIProvider:
    """Run governed Gemini requests through the provider-neutral AI contract."""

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
                http_options=types.HttpOptions(api_version="v1"),
            )
        return self._client

    async def generate(self, request: AIRequest) -> AIResult:
        """Bound the complete request, including cache work and SDK wire retries."""
        try:
            async with asyncio.timeout(self._config.GEMINI_REQUEST_TIMEOUT_SECONDS):
                return await self._generate(request)
        except TimeoutError as error:
            failure = ProviderUnavailableError("provider_unavailable")
            failure.detail = "Model request exceeded its configured time budget."
            raise failure from error

    async def _generate(self, request: AIRequest) -> AIResult:
        """Generate, validate, and measure one governed Gemini request."""
        started_at = perf_counter()
        try:
            client = self._get_client()
            contents = self._build_contents(request)
            cache_name, prefix_count = await self._prompt_cache.get(
                client, request, contents
            )
            wire_schema = (
                compact_schema(request.response_schema) or request.response_schema
            )

            async def send(
                cached_content: str | None,
            ) -> GeminiResponse:
                """Send one request with an optional explicit evidence cache."""
                return await client.aio.models.generate_content(
                    model=request.model,
                    contents=contents[prefix_count:] if cached_content else contents,
                    config=types.GenerateContentConfig(
                        system_instruction=None
                        if cached_content
                        else request.system_instruction,
                        cached_content=cached_content,
                        max_output_tokens=request.max_output_tokens,
                        response_mime_type="application/json",
                        response_schema=wire_schema,
                        thinking_config=types.ThinkingConfig(
                            thinking_level=self._thinking_level(request.thinking_level)
                        ),
                    ),
                )

            try:
                response = await send(cache_name)
            except genai_errors.APIError as exc:
                if not cache_name or exc.code not in {400, 403, 404}:
                    raise
                self._prompt_cache.invalidate(cache_name)
                response = await send(None)
            output = self._validate_output(response, request.response_schema)
        except (DefaultCredentialsError, RefreshError) as exc:
            self._raise_unavailable("provider_authentication", exc)
        except ValidationError as exc:
            self._raise_unavailable("provider_invalid_response", exc)
        except ProviderUnavailableError:
            raise
        except genai_errors.APIError as exc:
            self._raise_unavailable(self._api_error_code(exc.code), exc)
        except Exception as exc:
            status_code = getattr(exc, "code", None)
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
            "cached_input_tokens=%s output_tokens=%s latency_ms=%s",
            request.model,
            request.prompt_version,
            getattr(usage, "prompt_token_count", None),
            getattr(usage, "cached_content_token_count", None),
            getattr(usage, "candidates_token_count", None),
            round((perf_counter() - started_at) * 1000),
        )
        return AIResult(
            output=output,
            provider=_PROVIDER_KEY,
            model=request.model,
            input_token_count=getattr(usage, "prompt_token_count", None),
            output_token_count=getattr(usage, "candidates_token_count", None),
            cached_input_token_count=getattr(usage, "cached_content_token_count", None),
            latency_ms=max(0, round((perf_counter() - started_at) * 1000)),
            response_hash=hashlib.sha256(serialized).hexdigest(),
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
    def _build_contents(request: AIRequest) -> list[types.Content]:
        """Build contents from validated inputs."""
        # Stable evidence precedes changing questions and repair feedback so provider
        # implicit caching can reuse the identical prefix across related requests.
        contents = [
            GeminiAIProvider._source_content(source) for source in request.sources
        ]
        contents.extend(
            types.Content(
                role="model" if message.role == "assistant" else "user",
                parts=[types.Part.from_text(text=message.text)],
            )
            for message in request.messages
        )
        if not request.messages:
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
            parts.append(types.Part.from_text(text=source.content))
        return types.Content(role="user", parts=parts)

    @staticmethod
    def _validate_output(
        response: GeminiResponse,
        schema: type[BaseModel],
    ) -> BaseModel:
        """Validate output and raise a clear error when it is invalid."""
        parsed = getattr(response, "parsed", None)
        if parsed is None:
            if GeminiAIProvider._is_safety_blocked(response):
                raise ProviderUnavailableError("provider_safety")
            # Some SDK responses expose JSON text without a populated parsed field.
            # Apply the identical strict schema; never repair or truncate the JSON.
            raw_text = getattr(response, "text", None)
            if isinstance(raw_text, str) and raw_text.strip():
                try:
                    return schema.model_validate_json(raw_text)
                except ValidationError as exc:
                    logger.warning(
                        "Gemini structured response rejected schema=%s issues=%s "
                        "finish_reasons=%s thoughts_tokens=%s output_tokens=%s",
                        schema.__name__,
                        [(error["loc"], error["type"]) for error in exc.errors()],
                        [
                            str(getattr(c, "finish_reason", None))
                            for c in getattr(response, "candidates", None) or ()
                        ],
                        getattr(
                            getattr(response, "usage_metadata", None),
                            "thoughts_token_count",
                            None,
                        ),
                        getattr(
                            getattr(response, "usage_metadata", None),
                            "candidates_token_count",
                            None,
                        ),
                    )
                    raise GeminiAIProvider._schema_error(schema, exc) from exc
            raise ProviderUnavailableError("provider_invalid_response")
        if isinstance(parsed, schema):
            return parsed
        if isinstance(parsed, BaseModel):
            parsed = parsed.model_dump(mode="json")
        try:
            return schema.model_validate(parsed)
        except ValidationError as exc:
            raise GeminiAIProvider._schema_error(schema, exc) from exc
        except TypeError as exc:
            raise ProviderUnavailableError("provider_invalid_response") from exc

    @staticmethod
    def _schema_error(
        schema: type[BaseModel], cause: ValidationError
    ) -> ProviderUnavailableError:
        """Give repair loops actionable schema paths without rejected source values."""
        error = ProviderUnavailableError("provider_invalid_response")
        error.detail = (
            "Correct the "
            + schema.__name__
            + " schema errors: "
            + json.dumps(
                [
                    {
                        "path": item["loc"],
                        "issue": item["type"],
                        **(
                            {"message": item["msg"]}
                            if item["type"] == "json_invalid"
                            else {}
                        ),
                    }
                    for item in cause.errors()
                ]
            )
        )
        return error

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
        if status_code == 429:
            return "provider_quota"
        return "provider_unavailable"

    @staticmethod
    def _raise_unavailable(error_code: str, cause: Exception) -> None:
        """Raise the mapped provider error for unavailable."""
        logger.warning(
            "Gemini provider request failed",
            extra={"error_code": error_code},
        )
        raise ProviderUnavailableError(error_code) from cause
