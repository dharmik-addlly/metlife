"""Stream text-only structured responses from an explicitly approved alternate.

Each call issues one HTTP request. The shared execution policy owns admission,
hard deadlines and recovery. Only complete, locally validated data can escape.
"""

import hashlib
import json
from collections.abc import AsyncIterator, Callable
from time import perf_counter
from typing import Literal

import httpx

from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AIResult,
    request_metrics,
)
from core.v1.services.agents.runtime.model_deadlines import (
    connect_seconds,
    record_retry_after,
    stream_watch,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from utils.v1.errors import ProviderUnavailableError

type ProviderName = Literal["openai", "anthropic"]


def supports_text(request: AIRequest) -> bool:
    """Never discard binary evidence or forward it to a text-only provider."""
    return all(isinstance(source.content, str) for source in request.sources)


def _messages(request: AIRequest) -> list[dict[str, str]]:
    """Send the ordered evidence as user data, retaining its citation identity."""
    messages = [
        {
            "role": "user",
            "content": (
                f"SOURCE\nartifact_id: {s.artifact_id}\nfilename: {s.display_name}\n"
                f"category: {s.category}\nmedia_type: {s.media_type}\n"
                f"CONTENT\n{s.content}"
            ),
        }
        for s in request.sources
    ]
    messages.extend({"role": m.role, "content": m.text} for m in request.messages)
    if not request.messages or request.messages[-1].role == "assistant":
        messages.append(
            {
                "role": "user",
                "content": "Complete the requested task using the instructions "
                "and available sources. Do not invent missing information.",
            }
        )
    return messages


def _grammar(node: dict) -> dict:
    """Project Pydantic schemas onto the two APIs' common closed-object grammar."""
    if not node.keys() & {"$ref", "type", "anyOf", "enum", "const"}:
        raise ValueError("Unconstrained field")
    result = {k: node[k] for k in ("type", "$ref", "description", "enum") if k in node}
    if "const" in node:
        result["enum"] = [node["const"]]
    if "$defs" in node:
        result["$defs"] = {k: _grammar(v) for k, v in node["$defs"].items()}
    if node.get("type") == "object":
        if "properties" not in node or node.get("additionalProperties"):
            raise ValueError("Open map")
        fields = {k: _grammar(v) for k, v in node["properties"].items()}
        result.update(
            properties=fields, required=list(fields), additionalProperties=False
        )
    if node.get("type") == "array":
        result["items"] = _grammar(node.get("items", {}))
    if "anyOf" in node:
        result["anyOf"] = [_grammar(v) for v in node["anyOf"]]
    # Bounds and regular expressions can be unsupported by the wire grammar.
    # Keep them visible to the model. The original schema enforces them locally.
    limits = {
        k: v
        for k, v in node.items()
        if k not in result and k not in {"title", "const", "examples"}
    }
    if limits:
        result["description"] = (
            result.get("description", "")
            + " "
            + json.dumps(limits, separators=(",", ":"))
        ).strip()
    return result


def _payload(provider: ProviderName, request: AIRequest) -> dict:
    """Build the provider request with a native grammar when representable."""
    messages = _messages(request)
    instruction = request.system_instruction
    schema = request.response_schema.model_json_schema()
    try:
        grammar = _grammar(schema)
    except ValueError:
        # E.g. CodingTurn names edited files dynamically. A closed map would
        # silently forbid those edits. Always check the original schema on return.
        grammar = None
        instruction += "\nReturn only a JSON document matching this JSON Schema.\n"
        instruction += json.dumps(schema, separators=(",", ":"))
    common = {"model": request.model, "stream": True}
    if provider == "openai":
        fmt = (
            {"type": "json_schema", "name": "result", "strict": True, "schema": grammar}
            if grammar
            else {"type": "json_object"}
        )
        if request.max_output_tokens is not None:
            common["max_output_tokens"] = request.max_output_tokens
        cache_key = hashlib.sha256(
            json.dumps([request.prompt_version, instruction]).encode()
        ).hexdigest()[:24]
        return {
            **common,
            "store": False,
            "prompt_cache_key": f"aiae:{cache_key}",
            "instructions": instruction,
            "input": messages,
            "reasoning": {"effort": request.thinking_level},
            "text": {"format": fmt},
        }
    config = {"effort": request.thinking_level}
    if grammar:
        config["format"] = {"type": "json_schema", "schema": grammar}
    # Mark the static system prompt and final cacheable source for Anthropic
    # prompt caching so multi-turn and sibling reviews reuse the prefix.
    stable_count = 0
    for source in request.sources:
        if not source.cacheable or source.category == "candidate_for_review":
            break
        stable_count += 1
    anthropic_messages: list[dict] = []
    for index, message in enumerate(messages):
        if stable_count and index == stable_count - 1:
            anthropic_messages.append(
                {
                    "role": message["role"],
                    "content": [
                        {
                            "type": "text",
                            "text": message["content"],
                            "cache_control": {"type": "ephemeral"},
                        }
                    ],
                }
            )
        else:
            anthropic_messages.append(message)
    return {
        **common,
        "system": [
            {
                "type": "text",
                "text": instruction,
                "cache_control": {"type": "ephemeral"},
            }
        ],
        "messages": anthropic_messages,
        "max_tokens": request.max_output_tokens or 16384,
        "output_config": config,
    }


def _check_status(response: httpx.Response, metrics: dict) -> None:
    """Map HTTP failures to workflow errors and track retry delays."""
    status = response.status_code
    if status == 200:
        return
    record_retry_after(response.headers.get("retry-after"))
    if status in {408, 504}:
        metrics["timeout_origin"] = "upstream"
        raise ProviderUnavailableError("provider_timeout")
    if status in {401, 403}:
        raise ProviderUnavailableError("provider_authentication")
    if status == 429:
        raise ProviderUnavailableError("provider_quota")
    if status >= 500:
        raise ProviderUnavailableError("provider_unavailable")
    raise ProviderUnavailableError("provider_invalid_request")


async def _events(response: httpx.Response) -> AsyncIterator[dict]:
    """Ignore SSE comments and dispatch only decoded JSON event payloads."""
    data = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            if data == ["[DONE]"]:
                break
            event = json.loads("\n".join(data))
            data.clear()
            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                raise ProviderUnavailableError("provider_invalid_response")
            yield event


def _incomplete(reason: object) -> str:
    """Distinguish output limits from policy refusals and incomplete streams."""
    if reason in {"refusal", "content_filter"}:
        raise ProviderUnavailableError("provider_safety")
    if reason in {"max_output_tokens", "max_tokens", "model_context_window_exceeded"}:
        return "truncated"
    return "incomplete"


async def _collect(
    response: httpx.Response,
    provider: ProviderName,
    progress: Callable[[], None],
    usage: dict,
) -> tuple[str, str]:
    """Require the provider's final success event even for valid JSON prefixes."""
    parts = []
    reason = None
    async for event in _events(response):
        kind = event["type"]
        if kind != "ping":
            progress()
        if kind in {"error", "response.failed"}:
            detail = event.get("response", event).get("error") or event
            code = detail.get("code") or detail.get("type")
            raise ProviderUnavailableError(
                {
                    "rate_limit_error": "provider_quota",
                    "rate_limit_exceeded": "provider_quota",
                    "authentication_error": "provider_authentication",
                    "invalid_request_error": "provider_invalid_request",
                    "content_filter": "provider_safety",
                    "content_policy_violation": "provider_safety",
                    "refusal": "provider_safety",
                    "overloaded_error": "provider_unavailable",
                    "server_error": "provider_unavailable",
                    "api_error": "provider_unavailable",
                }.get(code, "provider_invalid_response")
            )
        if provider == "openai":
            if kind == "response.output_text.delta":
                parts.append(event["delta"])
            elif kind == "response.refusal.delta":
                raise ProviderUnavailableError("provider_safety")
            elif kind in {"response.completed", "response.incomplete"}:
                final = event["response"]
                usage.update(final.get("usage") or {})
                if kind == "response.completed" and final.get("status") == "completed":
                    content = [
                        part
                        for item in final.get("output", [])
                        for part in item.get("content") or []
                    ]
                    if any(part.get("type") == "refusal" for part in content):
                        raise ProviderUnavailableError("provider_safety")
                    # Compare the terminal snapshot to the stream to catch a
                    # dropped delta that accidentally leaves parseable JSON.
                    raw = "".join(parts)
                    if content and raw != "".join(
                        part["text"]
                        for part in content
                        if part.get("type") == "output_text"
                    ):
                        raise ProviderUnavailableError("provider_invalid_response")
                    return raw, "success"
                reason = (final.get("incomplete_details") or {}).get("reason")
                return "".join(parts), _incomplete(reason)
        elif kind == "message_start":
            usage.update(event["message"].get("usage") or {})
        elif kind == "content_block_delta":
            delta = event["delta"]
            if delta.get("type") == "text_delta":
                parts.append(delta["text"])
        elif kind == "message_delta":
            usage.update(event.get("usage") or {})
            reason = event["delta"].get("stop_reason") or reason
        elif kind == "message_stop":
            return "".join(parts), "success" if reason == "end_turn" else _incomplete(
                reason
            )
    raise ProviderUnavailableError("provider_unavailable")


def _count(value: object) -> int | None:
    """Accept only nonnegative integer usage counts."""
    return value if type(value) is int and value >= 0 else None


def _usage(provider: ProviderName, usage: dict, metrics: dict) -> tuple:
    """Normalize billable totals without double counting cached or reasoning tokens."""
    incoming = _count(usage.get("input_tokens"))
    outgoing = _count(usage.get("output_tokens"))
    if provider == "openai":
        cached = _count((usage.get("input_tokens_details") or {}).get("cached_tokens"))
        reasoning = _count(
            (usage.get("output_tokens_details") or {}).get("reasoning_tokens")
        )
        # OpenAI includes reasoning in output_tokens. Retain that billing basis.
        if reasoning is not None:
            metrics["reasoning_tokens"] = reasoning
            metrics["output_includes_reasoning"] = True
    else:
        cached = _count(usage.get("cache_read_input_tokens"))
        if incoming is not None:
            incoming += (cached or 0) + (
                _count(usage.get("cache_creation_input_tokens")) or 0
            )
    if incoming is not None and outgoing is not None:
        metrics["provider_total_tokens"] = incoming + outgoing
    return incoming, outgoing, cached


async def _observe_send(request: httpx.Request) -> None:
    """Record only the number and body size of outbound model requests."""
    metrics = request_metrics.get()
    if metrics is None:
        return
    metrics["generation_http_attempts"] = (
        int(metrics.get("generation_http_attempts", 0)) + 1
    )
    size = request.headers.get("content-length", "")
    if size.isdecimal():
        metrics["generation_http_body_bytes"] = int(
            metrics.get("generation_http_body_bytes", 0)
        ) + int(size)
    else:
        metrics["generation_unknown_body_sizes"] = (
            int(metrics.get("generation_unknown_body_sizes", 0)) + 1
        )


class TextProvider:
    """One credential and one fixed TLS destination per opt-in provider."""

    def __init__(self, provider: ProviderName, api_key: str) -> None:
        """Create a provider-specific client with redirects disabled."""
        if not api_key.strip() or provider not in {"openai", "anthropic"}:
            raise ValueError("Missing provider or credential.")
        self.provider = provider
        if provider == "openai":
            self._url = "https://api.openai.com/v1/responses"
            headers = {"Authorization": f"Bearer {api_key}"}
        else:
            self._url = "https://api.anthropic.com/v1/messages"
            headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        self._http = httpx.AsyncClient(
            headers=headers,
            event_hooks={"request": [_observe_send]},
            follow_redirects=False,
            timeout=httpx.Timeout(connect_seconds(), read=None),
        )

    async def generate(self, request: AIRequest) -> AIResult:
        """Check termination, validate locally and preserve reported usage."""
        if not supports_text(request):
            raise ProviderUnavailableError("provider_invalid_request")
        assembling = perf_counter()
        payload = _payload(self.provider, request)
        metrics = request_metrics.get()
        if metrics is None:
            metrics = {}
        usage = {}
        started = perf_counter()
        metrics["provider_assembly_us"] = round((started - assembling) * 1_000_000)
        try:
            async with (
                stream_watch() as progress,
                self._http.stream("POST", self._url, json=payload) as response,
            ):
                _check_status(response, metrics)
                raw, reason = await _collect(response, self.provider, progress, usage)
            incoming, outgoing, cached = _usage(self.provider, usage, metrics)
        except httpx.TimeoutException as exc:
            metrics["timeout_origin"] = (
                "connect" if isinstance(exc, httpx.ConnectTimeout) else "http"
            )
            raise ProviderUnavailableError("provider_timeout") from None
        except httpx.RequestError:
            raise ProviderUnavailableError("provider_unavailable") from None
        except AttributeError, KeyError, ValueError, TypeError, RecursionError:
            raise ProviderUnavailableError("provider_invalid_response") from None
        finally:
            metrics["provider_ms"] = metrics.get("provider_ms", 0) + round(
                (perf_counter() - started) * 1000
            )

        validation_started = perf_counter()
        try:
            if reason != "success":
                raise StructuredResponseError(
                    request.response_schema,
                    reason,
                    "The model reached its response limit."
                    if reason == "truncated"
                    else "The response was incomplete.",
                    raw=raw,
                )
            output = parse_response(raw, request.response_schema)
        except StructuredResponseError as exc:
            exc.input_token_count = incoming
            exc.output_token_count = outgoing
            exc.cached_input_token_count = cached
            raise
        finally:
            metrics["validation_ms"] = round(
                (perf_counter() - validation_started) * 1000
            )
        serialized = json.dumps(
            output.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        )
        return AIResult(
            output=output,
            provider=self.provider,
            model=request.model,
            input_token_count=incoming,
            output_token_count=outgoing,
            cached_input_token_count=cached,
            latency_ms=round((perf_counter() - started) * 1000),
            response_hash=hashlib.sha256(serialized.encode()).hexdigest(),
        )

    async def aclose(self) -> None:
        """Release the request-scoped HTTP connection pool."""
        await self._http.aclose()
