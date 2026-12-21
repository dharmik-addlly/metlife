"""Explicit cache reuse preserves evidence and degrades to ordinary requests."""

import asyncio
import unittest
from collections import OrderedDict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from google.genai import errors

from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from tests import test_gemini_provider as fixtures


def caches():
    return SimpleNamespace(
        create=AsyncMock(
            return_value=SimpleNamespace(
                name="cache/owned", expire_time=datetime.now(UTC) + timedelta(hours=1)
            )
        ),
        delete=AsyncMock(),
    )


class GeminiPromptCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_concurrent_reuse_and_source_or_prompt_changes(self):
        cache_api = caches()
        client = SimpleNamespace(aio=SimpleNamespace(caches=cache_api))
        request = fixtures.GeminiProviderTests.request()
        contents = GeminiAIProvider._build_contents(request)
        cache = GeminiPromptCache()
        self.assertEqual(await cache.get(client, request, contents), (None, 2))
        results = await asyncio.gather(
            *(cache.get(client, request, contents) for _ in range(6))
        )
        self.assertEqual(results, [("cache/owned", 2)] * 6)
        self.assertEqual(cache_api.create.call_count, 1)
        for draft in ("first candidate", "corrected candidate"):
            reviewing = replace(
                request,
                sources=(
                    *request.sources,
                    replace(
                        request.sources[0],
                        category="candidate_for_review",
                        content=draft,
                    ),
                ),
            )
            self.assertEqual(
                await cache.get(
                    client, reviewing, GeminiAIProvider._build_contents(reviewing)
                ),
                ("cache/owned", 2),
            )
        self.assertEqual(cache_api.create.call_count, 1)
        for changed in (
            replace(request, system_instruction="Changed instructions"),
            replace(request, model="another-model"),
            replace(
                request,
                sources=(replace(request.sources[0], content="Changed evidence"),),
            ),
        ):
            self.assertIsNone(
                (
                    await cache.get(
                        client, changed, GeminiAIProvider._build_contents(changed)
                    )
                )[0]
            )
        await cache.close(client)
        cache_api.delete.assert_awaited_once_with(name="cache/owned")

    async def test_worker_reuse_is_bound_to_scope_and_provider_expiry(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        contents = GeminiAIProvider._build_contents(request)
        handles = OrderedDict()
        first = GeminiPromptCache()
        first.bind(handles, "project1/version1/user1")
        await first.get(client, request, contents)
        await first.get(client, request, contents)
        await first.close(client)
        client.aio.caches.delete.assert_not_awaited()
        for scope in (
            "project2/version1/user1",
            "project1/version2/user1",
            "project1/version1/user2",
        ):
            other = GeminiPromptCache()
            other.bind(handles, scope)
            self.assertEqual(await other.get(client, request, contents), (None, 2))
        resumed = GeminiPromptCache()
        resumed.bind(handles, "project1/version1/user1")
        self.assertEqual(
            await resumed.get(client, request, contents), ("cache/owned", 2)
        )
        key = next(iter(handles))
        handles[key] = ("cache/owned", datetime.now(UTC) - timedelta(seconds=1))
        self.assertEqual(await resumed.get(client, request, contents), (None, 2))
        self.assertFalse(handles)
        self.assertEqual(
            await resumed.get(client, request, contents), ("cache/owned", 2)
        )
        resumed.invalidate("cache/owned")
        self.assertFalse(handles)
        self.assertEqual(await resumed.get(client, request, contents), (None, 2))

    async def test_expired_shared_handle_is_not_reused_by_its_creator(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        contents = GeminiAIProvider._build_contents(request)
        handles = OrderedDict()
        cache = GeminiPromptCache()
        cache.bind(handles, "project/version/user")
        await cache.get(client, request, contents)
        await cache.get(client, request, contents)
        key = next(iter(handles))
        handles[key] = ("cache/owned", datetime.now(UTC) - timedelta(seconds=1))
        client.aio.caches.create.return_value = SimpleNamespace(name="cache/new")
        self.assertEqual(await cache.get(client, request, contents), ("cache/new", 2))

    async def test_variable_slice_stays_outside_the_shared_evidence(self):
        models = fixtures.FakeModels(
            response=fixtures.FakeResponse(
                parsed=GroundedChatOutput(
                    answer="Documented", evidence_basis="documents"
                )
            )
        )
        client = fixtures.FakeClient(models)
        client.aio.caches = caches()
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None),
            client_factory=fixtures.FakeClientFactory(client),
        )
        request = fixtures.GeminiProviderTests.request()
        for part in ("first", "second", "third"):
            batch = replace(request.sources[0], content=part, cacheable=False)
            current = replace(request, sources=(*request.sources, batch))
            result = await provider.generate(current)
            self.assertEqual(result.explicit_cache_used, part != "first")
            call = models.calls[-1]
            self.assertEqual(call.contents[-2].parts[-1].text, part)
            if part != "first":
                self.assertEqual(call.config.cached_content, "cache/owned")
                self.assertEqual(len(call.contents), 2)
        self.assertEqual(client.aio.caches.create.call_count, 1)
        await provider.aclose()

    def test_json_layout_does_not_change_values(self):
        source = replace(
            fixtures.GeminiProviderTests.request().sources[0],
            media_type="application/json",
            content='{\n  "name": " a  b ",\n  "id": 1.000000000000000001\n}',
        )
        self.assertEqual(
            GeminiAIProvider._source_content(source).parts[-1].text,
            '{"name": " a  b ","id": 1.000000000000000001}',
        )

    async def test_unavailable_cache_does_not_repeat_failed_creation(self):
        cache_api = caches()
        cache_api.create.side_effect = RuntimeError("Cache unavailable")
        client = SimpleNamespace(aio=SimpleNamespace(caches=cache_api))
        request = fixtures.GeminiProviderTests.request()
        cache = GeminiPromptCache()
        for _ in range(3):
            self.assertIsNone(
                (
                    await cache.get(
                        client, request, GeminiAIProvider._build_contents(request)
                    )
                )[0]
            )
        self.assertEqual(cache_api.create.call_count, 1)

    async def test_rejected_cache_falls_back_with_full_evidence_and_system_prompt(self):
        output = GroundedChatOutput(answer="Documented", evidence_basis="documents")
        models = fixtures.FakeModels(response=fixtures.FakeResponse(parsed=output))
        original = models.generate_content

        async def generate(**kwargs):
            if kwargs["config"].cached_content:
                self.assertIsNone(kwargs["config"].system_instruction)
                self.assertEqual(len(kwargs["contents"]), 1)
                raise errors.ClientError(404, {"error": {"message": "Cache expired"}})
            return await original(**kwargs)

        models.generate_content = generate
        client = fixtures.FakeClient(models)
        client.aio.caches = caches()
        provider = GeminiAIProvider(
            GeminiConfig(
                _env_file=None, GEMINI_ENABLED=True, GOOGLE_CLOUD_PROJECT="test"
            ),
            client_factory=fixtures.FakeClientFactory(client),
        )
        request = fixtures.GeminiProviderTests.request()
        for _ in range(3):
            result = await provider.generate(request)
            self.assertEqual(result.output.answer, "Documented")
            self.assertFalse(result.explicit_cache_used)
        self.assertEqual(client.aio.caches.create.call_count, 1)
        self.assertTrue(all(len(call.contents) == 3 for call in models.calls))
        self.assertTrue(all(call.config.system_instruction for call in models.calls))
        await provider.aclose()
        client.aio.caches.delete.assert_awaited_once_with(name="cache/owned")

    async def test_source_only_request_keeps_user_task_outside_cache(self):
        models = fixtures.FakeModels(
            response=fixtures.FakeResponse(
                parsed=GroundedChatOutput(
                    answer="Documented", evidence_basis="documents"
                )
            )
        )
        client = fixtures.FakeClient(models)
        client.aio.caches = caches()
        provider = GeminiAIProvider(
            GeminiConfig(_env_file=None),
            client_factory=fixtures.FakeClientFactory(client),
        )
        request = replace(fixtures.GeminiProviderTests.request(), messages=())
        try:
            await provider.generate(request)
            await provider.generate(request)
            call = models.calls[-1]
            self.assertEqual(call.config.cached_content, "cache/owned")
            self.assertEqual(len(call.contents), 1)
            self.assertEqual(call.contents[0].role, "user")
            self.assertTrue(call.contents[0].parts[0].text)
        finally:
            await provider.aclose()
