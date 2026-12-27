"""Exercise provider selection, structured output and safe local failures."""

import asyncio
import json
import os
import unittest
from contextlib import aclosing
from dataclasses import replace
from unittest.mock import patch
from uuid import uuid4

import httpx

from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.integrations.ollama_code import OllamaCodeProvider
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from model.api.v1.build_code import BuildCodeAction, CodeRunControlAction
from model.api.v1.code_context import RepositorySelection
from utils.v1.errors import ProviderUnavailableError


class LocalRepositoryProviderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.request = AIRequest(
            "Inspect",
            (AIMessage("user", "repo"),),
            (),
            RepositorySelection,
            "unused",
            "fixture",
            "low",
            max_output_tokens=64,
        )
        self.provider = OllamaCodeProvider("example:7b")
        self.addAsyncCleanup(self.provider.aclose)
        self.reply = dict(
            done=True,
            done_reason="stop",
            model="example:7b",
            prompt_eval_count=23,
            eval_count=8,
            message=dict(role="assistant", content='{"status":"ready"}'),
        )

    async def mock(self, handler):
        await self.provider.aclose()
        self.provider.client = httpx.AsyncClient(
            transport=httpx.MockTransport(handler), base_url="http://127.0.0.1:11434"
        )

    async def test_schema_model_limit_and_metering(self):
        def chat(req):
            self.assertEqual(req.url.path, "/api/chat")
            body = json.loads(req.content)
            self.assertEqual(body["format"], RepositorySelection.model_json_schema())
            self.assertEqual(body["options"]["num_predict"], 64)
            self.assertFalse(body["stream"])
            self.assertEqual(body["model"], "example:7b")
            return httpx.Response(200, json=self.reply)

        await self.mock(chat)
        result = await self.provider.generate(self.request)
        self.assertEqual(result.output.status, "ready")
        self.assertEqual((result.input_token_count, result.output_token_count), (23, 8))

    async def test_failed_responses_never_become_decisions(self):
        for response, code in [
            (httpx.Response(429), "provider_rate_limit"),
            (
                httpx.Response(200, json=self.reply | {"done_reason": "length"}),
                "provider_output_truncated",
            ),
            (
                httpx.Response(
                    200,
                    json=self.reply
                    | {"message": {"role": "assistant", "content": "bad"}},
                ),
                "provider_invalid_response",
            ),
            (
                httpx.Response(200, json=self.reply | {"done": False}),
                "provider_invalid_response",
            ),
            (httpx.Response(200, content=b"x" * 2000001), "provider_output_truncated"),
        ]:
            await self.mock(lambda _, response=response: response)
            with self.assertRaises(ProviderUnavailableError) as caught:
                await self.provider.generate(self.request)
            self.assertEqual(caught.exception.error_code, code)

    async def test_deadline_interrupts_slow_generation(self):
        async def delayed(_):
            await asyncio.sleep(2)

        await self.mock(delayed)
        with self.assertRaises(ProviderUnavailableError) as caught:
            await self.provider.generate(replace(self.request, timeout_seconds=0.01))
        self.assertEqual(caught.exception.error_code, "provider_timeout")

    async def test_stream_dependency_only_overrides_repository_inference(self):
        with patch.dict(os.environ, AIAE_CODE_OLLAMA_MODEL="example:7b"):
            command = BuildCodeAction(action="build_code", run_id=uuid4())
            async with aclosing(get_agent_stream_provider(command)) as stream:
                provider = await anext(stream)
                self.assertIsInstance(provider, OllamaCodeProvider)
            self.assertTrue(provider.client.is_closed)
            cancel = CodeRunControlAction(action="cancel_code", run_id=uuid4())
            async with aclosing(get_agent_stream_provider(cancel)) as stream:
                self.assertIsNone(await anext(stream))
