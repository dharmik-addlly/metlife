"""Exercise alternate providers against captured protocol shapes, without a network."""

import asyncio
import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

import httpx

from config.v1.agent_run_config import agent_run_config
from core.v1.integrations.text_provider import TextProvider, supports_text
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AISource,
    request_metrics,
)
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ContextPackageOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.build.coding_contracts import CodingTurn
from utils.v1.errors import ProviderUnavailableError


def sse(*events):
    return httpx.Response(
        200,
        text="".join(f"data: {json.dumps(e)}\n\n" for e in events),
        headers={"content-type": "text/event-stream"},
    )


def openai_done():
    return {
        "type": "response.completed",
        "response": {
            "status": "completed",
            "usage": {
                "input_tokens": 15,
                "input_tokens_details": {"cached_tokens": 4},
                "output_tokens": 20,
                "output_tokens_details": {"reasoning_tokens": 5},
            },
        },
    }


class TextProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source = AISource(uuid4(), "brief.txt", "brief", "text/plain", "evidence")
        self.request = AIRequest(
            "preserve the scope",
            (AIMessage("user", "review this"),),
            (self.source,),
            ClarificationBatchOutput,
            "configured-model",
            "v1",
            "medium",
            max_output_tokens=2048,
        )
        self.calls = []
        self.metrics = {}
        self.token = request_metrics.set(self.metrics)

    def tearDown(self):
        request_metrics.reset(self.token)

    def provider(self, name, output):
        async def handler(request):
            self.calls.append(request)
            if isinstance(output, Exception):
                raise output
            return output

        client = httpx.AsyncClient
        with patch(
            "core.v1.integrations.text_provider.httpx.AsyncClient",
            side_effect=lambda **kwargs: client(
                transport=httpx.MockTransport(handler), **kwargs
            ),
        ):
            provider = TextProvider(name, "private-test-key")
        self.addAsyncCleanup(provider.aclose)
        return provider

    async def test_responses_preserves_request_and_usage(self):
        result = await self.provider(
            "openai",
            sse(
                {"type": "response.output_text.delta", "delta": '{"questions":'},
                {
                    "type": "response.output_text.delta",
                    "delta": '[],"decision_reviews":[]}',
                },
                openai_done(),
            ),
        ).generate(self.request)
        self.assertIsInstance(result.output, ClarificationBatchOutput)
        self.assertEqual(result.input_token_count, 15)
        self.assertEqual(result.cached_input_token_count, 4)
        self.assertEqual(result.output_token_count, 20)
        self.assertEqual(self.metrics["provider_total_tokens"], 35)
        self.assertEqual(self.metrics["reasoning_tokens"], 5)
        self.assertTrue(self.metrics["output_includes_reasoning"])
        self.assertEqual(self.metrics["stream_frames"], 3)
        self.assertNotIn("private-test-key", str(self.metrics))
        (call,) = self.calls
        self.assertEqual(self.metrics["generation_http_body_bytes"], len(call.content))
        self.assertEqual(self.metrics["generation_http_attempts"], 1)
        self.assertEqual(str(call.url), "https://api.openai.com/v1/responses")
        self.assertEqual(call.headers["authorization"], "Bearer private-test-key")
        body = json.loads(call.content)
        self.assertFalse(body["store"])
        self.assertTrue(body["stream"])
        self.assertEqual(body["max_output_tokens"], 2048)
        self.assertEqual(body["instructions"], self.request.system_instruction)
        self.assertEqual(body["input"][-1]["content"], "review this")
        self.assertIn(str(self.source.artifact_id), body["input"][0]["content"])
        fmt = body["text"]["format"]
        self.assertTrue(fmt["strict"])
        self.assertEqual(fmt["schema"]["required"], ["questions", "decision_reviews"])
        self.assertFalse(fmt["schema"]["additionalProperties"])

    async def test_messages_requires_end_turn_skips_thinking_and_counts_cache(self):
        provider = self.provider(
            "anthropic",
            sse(
                {
                    "type": "message_start",
                    "message": {
                        "usage": {
                            "input_tokens": 12,
                            "cache_read_input_tokens": 4,
                            "cache_creation_input_tokens": 3,
                            "output_tokens": 1,
                        }
                    },
                },
                {"type": "ping"},
                {
                    "type": "content_block_delta",
                    "delta": {"type": "thinking_delta", "thinking": "private"},
                },
                {
                    "type": "content_block_delta",
                    "delta": {
                        "type": "text_delta",
                        "text": '{"questions":[],"decision_reviews":[]}',
                    },
                },
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": "end_turn"},
                    "usage": {"output_tokens": 10},
                },
                {"type": "message_stop"},
            ),
        )
        result = await provider.generate(self.request)
        self.assertEqual(result.output.questions, [])
        self.assertEqual(result.input_token_count, 19)
        self.assertEqual(result.output_token_count, 10)
        self.assertEqual(result.cached_input_token_count, 4)
        self.assertEqual(self.metrics["provider_total_tokens"], 29)
        self.assertEqual(self.metrics["stream_frames"], 5)
        (call,) = self.calls
        self.assertEqual(str(call.url), "https://api.anthropic.com/v1/messages")
        self.assertEqual(call.headers["x-api-key"], "private-test-key")
        body = json.loads(call.content)
        self.assertEqual(body["max_tokens"], 2048)
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        self.assertIn("evidence", body["messages"][0]["content"])

    async def test_context_package_keeps_local_bounds_for_both_grammars(self):
        request = replace(self.request, response_schema=ContextPackageOutput)
        # A closed, complete JSON object can still lack mandatory source content.
        empty = '{"sections":[],"source_inventory":[]}'
        for name, response in [
            (
                "openai",
                sse(
                    {"type": "response.output_text.delta", "delta": empty},
                    openai_done(),
                ),
            ),
            (
                "anthropic",
                sse(
                    {
                        "type": "content_block_delta",
                        "delta": {"type": "text_delta", "text": empty},
                    },
                    {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                    {"type": "message_stop"},
                ),
            ),
        ]:
            with (
                self.subTest(provider=name),
                self.assertRaises(StructuredResponseError),
            ):
                await self.provider(name, response).generate(request)
            body = json.loads(self.calls[-1].content)
            config = body["text"] if name == "openai" else body["output_config"]
            self.assertIn("ContextPermission", config["format"]["schema"]["$defs"])

    async def test_open_maps_use_full_schema_and_validate_coding_turn(self):
        request = replace(self.request, response_schema=CodingTurn)
        result = await self.provider(
            "openai",
            sse(
                {
                    "type": "response.output_text.delta",
                    "delta": '{"decision":"finish"}',
                },
                openai_done(),
            ),
        ).generate(request)
        self.assertIsInstance(result.output, CodingTurn)
        body = json.loads(self.calls[0].content)
        self.assertEqual(body["text"]["format"]["type"], "json_object")
        self.assertIn("rename_files", body["instructions"])

    async def test_binary_is_refused_before_http(self):
        request = replace(
            self.request, sources=(replace(self.source, content=b"bytes"),)
        )
        self.assertFalse(supports_text(request))
        with self.assertRaises(ProviderUnavailableError) as caught:
            await self.provider("openai", sse()).generate(request)
        self.assertEqual(caught.exception.error_code, "provider_invalid_request")
        self.assertEqual(self.calls, [])

    async def test_incomplete_stream_or_stop_cannot_accept_valid_json_prefix(self):
        delta = {"type": "response.output_text.delta", "delta": "{}"}
        mismatch = openai_done()
        mismatch["response"]["output"] = [
            {"content": [{"type": "output_text", "text": '{"decision_reviews":[]}'}]}
        ]
        for final, code in [
            ([], "provider_unavailable"),
            ([mismatch], "provider_invalid_response"),
            (
                [{"type": "error", "code": "content_policy_violation"}],
                "provider_safety",
            ),
            (
                [
                    {
                        "type": "response.incomplete",
                        "response": {
                            "incomplete_details": {"reason": "max_output_tokens"}
                        },
                    }
                ],
                "provider_output_truncated",
            ),
            ([{"type": "response.refusal.delta"}], "provider_safety"),
            ([{"type": "error", "code": "rate_limit_exceeded"}], "provider_quota"),
        ]:
            with (
                self.subTest(code=code),
                self.assertRaises(ProviderUnavailableError) as exc,
            ):
                await self.provider("openai", sse(delta, *final)).generate(self.request)
            self.assertEqual(exc.exception.error_code, code)
        with self.assertRaises(ProviderUnavailableError) as exc:
            await self.provider(
                "anthropic",
                sse(
                    {
                        "type": "content_block_delta",
                        "delta": {"type": "text_delta", "text": "{}"},
                    },
                    {"type": "message_delta", "delta": {"stop_reason": "refusal"}},
                    {"type": "message_stop"},
                ),
            ).generate(self.request)
        self.assertEqual(exc.exception.error_code, "provider_safety")

    async def test_schema_rejection_preserves_usage_without_leaking_output(self):
        response = sse(
            {"type": "response.output_text.delta", "delta": '{"questions":"private"}'},
            openai_done(),
        )
        with self.assertRaises(StructuredResponseError) as caught:
            await self.provider("openai", response).generate(self.request)
        self.assertEqual(caught.exception.input_token_count, 15)
        self.assertNotIn("private", str(caught.exception.diagnostics))
        self.assertNotIn("private", str(self.metrics))

    async def test_http_failures_are_safe_and_never_retried_or_redirected(self):
        for status, code in [
            (307, "provider_invalid_request"),
            (401, "provider_authentication"),
            (429, "provider_quota"),
            (504, "provider_timeout"),
            (529, "provider_unavailable"),
        ]:
            response = httpx.Response(
                status,
                headers={"location": "https://elsewhere.example/", "retry-after": "8"},
                text="private",
            )
            with (
                self.subTest(status=status),
                self.assertRaises(ProviderUnavailableError) as exc,
            ):
                await self.provider("anthropic", response).generate(self.request)
            self.assertEqual(exc.exception.error_code, code)
            self.assertNotIn("private", str(exc.exception))
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(self.metrics["retry_after_seconds"], 8)
        self.assertEqual(self.metrics["timeout_origin"], "upstream")

    async def test_connect_and_idle_timeouts_are_distinct(self):
        with self.assertRaises(ProviderUnavailableError) as exc:
            await self.provider("openai", httpx.ConnectTimeout("private")).generate(
                self.request
            )
        self.assertEqual(exc.exception.error_code, "provider_timeout")
        self.assertEqual(self.metrics["timeout_origin"], "connect")

        class StalledStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"type":"response.created"}\n\n'
                await asyncio.Event().wait()

        response = httpx.Response(200, stream=StalledStream())
        with (
            patch.object(agent_run_config, "AIAE_MODEL_IDLE_SECONDS", 0.01),
            self.assertRaises(ProviderUnavailableError) as exc,
        ):
            await self.provider("openai", response).generate(self.request)
        self.assertEqual(exc.exception.error_code, "provider_timeout")
        self.assertEqual(self.metrics["timeout_origin"], "idle")
        self.assertTrue(response.is_closed)
