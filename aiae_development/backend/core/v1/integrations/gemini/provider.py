"""Google Gemini adapter for the provider-neutral AI boundary."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Sequence
from time import perf_counter
from typing import Protocol, cast

from google import genai
from google.auth.exceptions import DefaultCredentialsError, RefreshError
from google.genai import errors as genai_errors
from google.genai import types
from pydantic import BaseModel, ValidationError

from config.v1.metiq_config import GeminiConfig
from core.v1.services.agents.provider_contracts import AIRequest, AIResult, AISource
from utils.v1.errors import ProviderUnavailableError

logger = logging.getLogger(__name__)

_PROVIDER_KEY = "google-vertex-ai"


class GeminiResponse(Protocol):
    @property
    def parsed(self) -> object | None: ...

    @property
    def usage_metadata(self) -> object | None: ...

    @property
    def prompt_feedback(self) -> object | None: ...

    @property
    def candidates(self) -> Sequence[object] | None: ...


class GeminiModels(Protocol):
    async def generate_content(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> GeminiResponse: ...


class GeminiAsyncClient(Protocol):
    @property
    def models(self) -> GeminiModels: ...

    async def aclose(self) -> None: ...


class GeminiClient(Protocol):
    @property
    def aio(self) -> GeminiAsyncClient: ...


class GeminiClientFactory(Protocol):
    def __call__(
        self,
        *,
        vertexai: bool,
        project: str | None,
        location: str,
        http_options: types.HttpOptions,
    ) -> GeminiClient: ...


def _create_gemini_client(
    *,
    vertexai: bool,
    project: str | None,
    location: str,
    http_options: types.HttpOptions,
) -> GeminiClient:
    return cast(
        GeminiClient,
        genai.Client(
            vertexai=vertexai,
            project=project,
            location=location,
            http_options=http_options,
        ),
    )


class GeminiAIProvider:
    def __init__(
        self,
        config: GeminiConfig,
        *,
        client_factory: GeminiClientFactory = _create_gemini_client,
    ) -> None:
        self._config = config
        self._client_factory = client_factory
        self._client: GeminiClient | None = None

    def _get_client(self) -> GeminiClient:
        if self._client is None:
            self._client = self._client_factory(
                vertexai=True,
                project=self._config.GOOGLE_CLOUD_PROJECT,
                location=self._config.GOOGLE_CLOUD_LOCATION,
                http_options=types.HttpOptions(api_version="v1"),
            )
        return self._client

    async def generate(self, request: AIRequest) -> AIResult:
        started_at = perf_counter()
        try:
            async with asyncio.timeout(self._config.GEMINI_TIMEOUT_SECONDS):
                response = await self._get_client().aio.models.generate_content(
                    model=request.model,
                    contents=self._build_contents(request),
                    config=types.GenerateContentConfig(
                        system_instruction=request.system_instruction,
                        max_output_tokens=request.max_output_tokens,
                        response_mime_type="application/json",
                        response_schema=request.response_schema,
                        thinking_config=types.ThinkingConfig(
                            thinking_level=self._thinking_level(request.thinking_level)
                        ),
                    ),
                )
            output = self._validate_output(response, request.response_schema)
        except TimeoutError as exc:
            self._raise_unavailable("provider_timeout", exc)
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
        return AIResult(
            output=output,
            provider=_PROVIDER_KEY,
            model=request.model,
            input_token_count=getattr(usage, "prompt_token_count", None),
            output_token_count=getattr(usage, "candidates_token_count", None),
            latency_ms=max(0, round((perf_counter() - started_at) * 1000)),
            response_hash=hashlib.sha256(serialized).hexdigest(),
        )

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aio.aclose()
            self._client = None

    @staticmethod
    def _thinking_level(level: str) -> types.ThinkingLevel:
        if level == "low":
            return types.ThinkingLevel.LOW
        raise ValueError("Unsupported Gemini thinking level.")

    @staticmethod
    def _build_contents(request: AIRequest) -> list[types.Content]:
        contents = [
            types.Content(
                role="model" if message.role == "assistant" else "user",
                parts=[types.Part.from_text(text=message.text)],
            )
            for message in request.messages
        ]
        contents.extend(
            GeminiAIProvider._source_content(source) for source in request.sources
        )
        return contents

    @staticmethod
    def _source_content(source: AISource) -> types.Content:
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
        parsed = getattr(response, "parsed", None)
        if parsed is None:
            if GeminiAIProvider._is_safety_blocked(response):
                raise ProviderUnavailableError("provider_safety")
            raise ProviderUnavailableError("provider_invalid_response")
        if isinstance(parsed, schema):
            return parsed
        if isinstance(parsed, BaseModel):
            parsed = parsed.model_dump(mode="json")
        try:
            return schema.model_validate(parsed)
        except (TypeError, ValidationError) as exc:
            raise ProviderUnavailableError("provider_invalid_response") from exc

    @staticmethod
    def _is_safety_blocked(response: GeminiResponse) -> bool:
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
        if status_code in {401, 403}:
            return "provider_authentication"
        if status_code == 429:
            return "provider_quota"
        return "provider_unavailable"

    @staticmethod
    def _raise_unavailable(error_code: str, cause: Exception) -> None:
        logger.warning(
            "Gemini provider request failed",
            extra={"error_code": error_code},
        )
        raise ProviderUnavailableError(error_code) from cause
