"""Explicit cache reuse preserves evidence and degrades to ordinary requests."""

import asyncio
import unittest
from collections import OrderedDict
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from google.genai import errors

from config.v1.metiq_config import GeminiConfig
from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests import test_gemini_provider as fixtures
from tests.agent_stream_fakes import MemoryArtifactStorage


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
        render = GeminiAIProvider._source_content
        cache = GeminiPromptCache()
        self.assertEqual(await cache.get(client, request, render), (None, 2))
        results = await asyncio.gather(
            *(cache.get(client, request, render) for _ in range(6))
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
                await cache.get(client, reviewing, GeminiAIProvider._source_content),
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
                (await cache.get(client, changed, GeminiAIProvider._source_content))[0]
            )
        await cache.close(client)
        cache_api.delete.assert_awaited_once_with(name="cache/owned")

    async def test_clients_share_one_inflight_prefix_creation(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        foreground, private = GeminiPromptCache(), GeminiPromptCache()
        handles = OrderedDict()
        for cache in (foreground, private):
            cache.bind(handles, "same scope")
            self.assertEqual(await cache.get(client, request, render), (None, 2))
        started, release = asyncio.Event(), asyncio.Event()

        async def create(**kwargs):
            started.set()
            await release.wait()
            return SimpleNamespace(name="cachedContents/new")

        client.aio.caches.create.side_effect = create
        first = asyncio.create_task(private.get(client, request, render))
        await started.wait()
        second = asyncio.create_task(foreground.get(client, request, render))
        await asyncio.sleep(0)
        release.set()
        results = await asyncio.gather(first, second)
        self.assertEqual(results, [("cachedContents/new", 2)] * 2)
        client.aio.caches.create.assert_awaited_once()

    async def test_rejected_handle_cannot_remove_a_replacement_during_eviction(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        handles = OrderedDict()
        storage = MemoryArtifactStorage()
        original, replacement = GeminiPromptCache(), GeminiPromptCache()
        for cache in (original, replacement):
            cache.bind(handles, "same scope", storage)
            await cache.get(client, request, render)
        client.aio.caches.create.return_value.name = "cachedContents/old"
        await original.get(client, request, render)
        started, release = asyncio.Event(), asyncio.Event()
        delete = storage.delete

        async def pause_delete(path):
            started.set()
            await release.wait()
            await delete(path)

        storage.delete = pause_delete
        evict = asyncio.create_task(original.invalidate("cachedContents/old"))
        await started.wait()
        client.aio.caches.create.return_value.name = "cachedContents/new"
        refresh = asyncio.create_task(replacement.get(client, request, render))
        await asyncio.sleep(0)
        release.set()
        await evict
        self.assertEqual(await refresh, ("cachedContents/new", 2))
        resumed = GeminiPromptCache()
        resumed.bind(OrderedDict(), "same scope", storage)
        self.assertEqual(
            await resumed.get(client, request, render), ("cachedContents/new", 2)
        )

    async def test_worker_reuse_is_bound_to_scope_and_provider_expiry(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        handles = OrderedDict()
        first = GeminiPromptCache()
        first.bind(handles, "project1/version1/user1")
        await first.get(client, request, render)
        await first.get(client, request, render)
        await first.close(client)
        client.aio.caches.delete.assert_not_awaited()
        for scope in (
            "project2/version1/user1",
            "project1/version2/user1",
            "project1/version1/user2",
        ):
            other = GeminiPromptCache()
            other.bind(handles, scope)
            self.assertEqual(await other.get(client, request, render), (None, 2))
        resumed = GeminiPromptCache()
        resumed.bind(handles, "project1/version1/user1")
        self.assertEqual(await resumed.get(client, request, render), ("cache/owned", 2))
        key = next(iter(handles))
        handles[key] = ("cache/owned", datetime.now(UTC) - timedelta(seconds=1))
        self.assertEqual(await resumed.get(client, request, render), (None, 2))
        self.assertFalse(handles)
        self.assertEqual(await resumed.get(client, request, render), ("cache/owned", 2))
        await resumed.invalidate("cache/owned")
        self.assertFalse(handles)
        self.assertEqual(await resumed.get(client, request, render), (None, 2))

    async def test_restart_reuses_only_matching_live_handles_and_forgets_rejections(
        self,
    ):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        name = "projects/123/locations/us-central1/cachedContents/42"
        client.aio.caches.create.return_value.name = name
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        storage = MemoryArtifactStorage()

        def restart(scope="tenant/project/version/user"):
            cache = GeminiPromptCache()
            cache.bind(OrderedDict(), scope, storage)
            return cache

        first = restart()
        self.assertEqual(await first.get(client, request, render), (None, 2))
        self.assertEqual(await first.get(client, request, render), (name, 2))
        await first.close(client)
        self.assertEqual(len(storage.values), 1)
        key, record = next(iter(storage.values.items()))
        self.assertNotIn(request.system_instruction.encode(), record)
        self.assertNotIn("tenant/project", key)
        self.assertEqual(await restart("other").get(client, request, render), (None, 2))
        changed = replace(request, prompt_version="changed-version")
        self.assertEqual(await restart().get(client, changed, render), (None, 2))
        storage.values[key] = record.replace(b"Contents/42", b"Contents/99")
        self.assertEqual(await restart().get(client, request, render), (None, 2))
        storage.values[key] = record
        resumed = restart()
        self.assertEqual(await resumed.get(client, request, render), (name, 2))
        self.assertEqual(storage.values[key], record)
        client.aio.caches.create.assert_awaited_once()
        await resumed.invalidate(name)
        self.assertFalse(storage.values)
        self.assertEqual(await restart().get(client, request, render), (None, 2))

        client.aio.caches.create.return_value.expire_time = datetime.now(
            UTC
        ) - timedelta(seconds=1)
        expired = restart()
        await expired.get(client, request, render)
        self.assertEqual(await expired.get(client, request, render), (None, 2))
        self.assertFalse(storage.values)
        self.assertEqual(await restart().get(client, request, render), (None, 2))

    async def test_expired_shared_handle_is_not_reused_by_its_creator(self):
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        handles = OrderedDict()
        cache = GeminiPromptCache()
        cache.bind(handles, "project/version/user")
        await cache.get(client, request, render)
        await cache.get(client, request, render)
        key = next(iter(handles))
        handles[key] = ("cache/owned", datetime.now(UTC) - timedelta(seconds=1))
        client.aio.caches.create.return_value = SimpleNamespace(name="cache/new")
        self.assertEqual(await cache.get(client, request, render), ("cache/new", 2))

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
        journal = WorkflowObservations()
        observed = ObservedProvider(provider, journal)
        for part in ("first", "second", "third"):
            batch = replace(request.sources[0], content=part, cacheable=False)
            current = replace(request, sources=(*request.sources, batch))
            with patch.object(
                GeminiAIProvider,
                "_source_content",
                wraps=GeminiAIProvider._source_content,
            ) as render:
                result = await observed.generate(current)
            if part == "third":
                render.assert_called_once_with(batch)
            self.assertEqual(result.explicit_cache_used, part != "first")
            call = models.calls[-1]
            self.assertEqual(call.contents[-2].parts[-1].text, part)
            if part != "first":
                self.assertEqual(call.config.cached_content, "cache/owned")
                self.assertEqual(len(call.contents), 2)
        self.assertEqual(client.aio.caches.create.call_count, 1)
        self.assertEqual(
            [row["cache_status"] for row in journal.rows],
            ["first_use", "created", "local_hit"],
        )
        self.assertTrue(all(row["cacheable_sources"] == 2 for row in journal.rows))
        self.assertNotIn("cache/owned", str(journal.rows))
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

    async def test_only_model_rejection_skips_cache_for_other_prefixes(self):
        request = fixtures.GeminiProviderTests.request()
        render = GeminiAIProvider._source_content
        for message, calls in (
            ("Model does not support explicit context caching.", 1),
            ("Cache contents too small.", 2),
        ):
            with self.subTest(message=message):
                cache = GeminiPromptCache()
                api = caches()
                api.create.side_effect = errors.ClientError(
                    400, {"error": {"message": message}}
                )
                client = SimpleNamespace(aio=SimpleNamespace(caches=api))
                for version in ("first", "second"):
                    current = replace(request, prompt_version=version)
                    for _ in range(2):
                        name, _ = await cache.get(client, current, render)
                        self.assertIsNone(name)
                self.assertEqual(api.create.await_count, calls)
                api.create.side_effect = None
                other = replace(request, model="other-model")
                await cache.get(client, other, render)
                self.assertEqual(
                    await cache.get(client, other, render), ("cache/owned", 2)
                )

    async def test_parallel_prefixes_probe_an_unknown_model_once_without_waiting(self):
        api = caches()
        cache = GeminiPromptCache()
        client = SimpleNamespace(aio=SimpleNamespace(caches=api))
        render = GeminiAIProvider._source_content
        request = fixtures.GeminiProviderTests.request()
        requests = [replace(request, prompt_version=str(n)) for n in range(4)]
        for item in requests:
            await cache.get(client, item, render)
        started, release = asyncio.Event(), asyncio.Event()

        async def unsupported(**kwargs):
            started.set()
            await release.wait()
            raise errors.ClientError(
                400,
                {
                    "error": {
                        "message": "Model does not support explicit context caching."
                    }
                },
            )

        api.create.side_effect = unsupported
        first = asyncio.create_task(cache.get(client, requests[0], render))
        try:
            async with asyncio.timeout(2):
                await started.wait()
                results = await asyncio.gather(
                    *(cache.get(client, item, render) for item in requests[1:])
                )
                self.assertEqual(results, [(None, 2)] * 3)
        finally:
            release.set()
            await first
        self.assertEqual(await cache.get(client, requests[2], render), (None, 0))
        self.assertEqual(api.create.await_count, 1)

    async def test_cancelled_probe_does_not_block_a_new_cache_or_other_models(self):
        api = caches()
        cache = GeminiPromptCache()
        client = SimpleNamespace(aio=SimpleNamespace(caches=api))
        render = GeminiAIProvider._source_content
        request = fixtures.GeminiProviderTests.request()
        entered = asyncio.Event()

        async def probe(*, model, **kwargs):
            if model == request.model:
                entered.set()
                await asyncio.Event().wait()
            return SimpleNamespace(name="cache/other")

        api.create.side_effect = probe
        await cache.get(client, request, render)
        pending = asyncio.create_task(cache.get(client, request, render))
        try:
            async with asyncio.timeout(2):
                await entered.wait()
                other = replace(request, model="another-model")
                await cache.get(client, other, render)
                self.assertEqual(
                    await cache.get(client, other, render), ("cache/other", 2)
                )
        finally:
            pending.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await pending
        api.create.side_effect = None
        self.assertEqual(await cache.get(client, request, render), ("cache/owned", 2))

    async def test_model_rejection_expires_and_stays_in_worker_scope(self):
        handles = OrderedDict()
        client = SimpleNamespace(aio=SimpleNamespace(caches=caches()))
        create = client.aio.caches.create
        create.side_effect = errors.ClientError(
            400,
            {"error": {"message": "Model does not support explicit context caching."}},
        )
        request = fixtures.GeminiProviderTests.request()

        async def run(scope):
            cache = GeminiPromptCache()
            cache.bind(handles, scope)
            for _ in range(2):
                await cache.get(client, request, GeminiAIProvider._source_content)
            await cache.close(client)

        await run("first")
        await run("first")
        self.assertEqual(create.await_count, 1)
        await run("other")
        self.assertEqual(create.await_count, 2)
        for key in handles:
            handles[key] = ("", datetime.now(UTC) - timedelta(seconds=1))
        create.side_effect = None
        await run("first")
        self.assertEqual(create.await_count, 3)

    async def test_unavailable_cache_does_not_repeat_failed_creation(self):
        cache_api = caches()
        cache_api.create.side_effect = RuntimeError("Cache unavailable")
        client = SimpleNamespace(aio=SimpleNamespace(caches=cache_api))
        request = fixtures.GeminiProviderTests.request()
        cache = GeminiPromptCache()
        for _ in range(3):
            self.assertIsNone(
                (await cache.get(client, request, GeminiAIProvider._source_content))[0]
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
        journal = WorkflowObservations()
        observed = ObservedProvider(provider, journal)
        for _ in range(3):
            result = await observed.generate(request)
            self.assertEqual(result.output.answer, "Documented")
            self.assertFalse(result.explicit_cache_used)
        self.assertEqual(client.aio.caches.create.call_count, 1)
        self.assertEqual(journal.rows[1]["cache_fallback_code"], 404)
        self.assertEqual(journal.rows[1]["sdk_sends"], 2)
        self.assertFalse(journal.rows[1]["explicit_cache_used"])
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
