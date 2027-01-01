import asyncio
import json
import logging
import unittest
from collections.abc import Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from typing import Any, get_args, get_type_hints
from unittest.mock import AsyncMock, patch
from uuid import UUID

import httpx
from google import genai
from google.auth.credentials import Credentials
from google.genai import types
from google.genai.errors import ClientError, UnknownApiResponseError
from google.oauth2.credentials import Credentials as AccessTokenCredentials
from pydantic import BaseModel

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.integrations.gemini.provider import (
    GeminiAIProvider,
    GeminiClient,
    GeminiModels,
    GeminiResponse,
    _observe_send,
)
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.prompts import (
    AgentPromptName,
    load_agent_prompt,
)
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AISource,
    request_metrics,
)
from core.v1.services.agents.runtime.model_deadlines import connect_seconds
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from scripts.run_agent_worker import _provider as worker_provider
from utils.v1.errors import ProviderUnavailableError


@dataclass(frozen=True, slots=True)
class FakeUsageMetadata:
    prompt_token_count: int | None = None
    candidates_token_count: int | None = None
    cached_content_token_count: int | None = None
    thoughts_token_count: int | None = None
    total_token_count: int | None = None


@dataclass(frozen=True, slots=True)
class FakePromptFeedback:
    block_reason: object | None = None
    block_reason_message: str | None = None


@dataclass(frozen=True, slots=True)
class FakeCandidate:
    finish_reason: object | None = None


@dataclass(frozen=True, slots=True)
class FakeResponse:
    parsed: object | None
    text: str | None = None
    usage_metadata: object | None = None
    prompt_feedback: object | None = None
    candidates: Sequence[object] | None = None


@dataclass(frozen=True, slots=True)
class FakeGenerateCall:
    model: str
    contents: list[types.Content]
    config: types.GenerateContentConfig


class FakeModels:
    def __init__(
        self,
        response: GeminiResponse | None = None,
        error: Exception | None = None,
    ) -> None:
        self.response = response
        self.error = error
        self.calls: list[FakeGenerateCall] = []

    async def generate_content(
        self,
        *,
        model: str,
        contents: list[types.Content],
        config: types.GenerateContentConfig,
    ) -> GeminiResponse:
        self.calls.append(FakeGenerateCall(model, contents, config))
        if self.error is not None:
            raise self.error
        if self.response is None:
            raise AssertionError("FakeModels has no configured response.")
        return self.response


class FakeAsyncClient:
    def __init__(self, models: GeminiModels) -> None:
        self.models = models
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class FakeClient:
    def __init__(self, models: GeminiModels) -> None:
        self.aio = FakeAsyncClient(models)

    @property
    def closed(self) -> bool:
        return self.aio.closed

    async def aclose(self) -> None:
        await self.aio.aclose()


def offline_vertex_client(http: httpx.AsyncClient) -> genai.Client:
    """Run the real SDK against a test transport with a placeholder credential."""
    return genai.Client(
        vertexai=True,
        project="test-project",
        location="global",
        credentials=AccessTokenCredentials(token="test"),
        http_options=types.HttpOptions(api_version="v1", httpx_async_client=http),
    )


class FakeClientFactory:
    def __init__(self, client: GeminiClient) -> None:
        self.client = client
        self.vertexai: bool | None = None
        self.project: str | None = None
        self.location: str | None = None
        self.credentials: Credentials | None = None
        self.http_options: types.HttpOptions | None = None

    def __call__(
        self,
        *,
        vertexai: bool,
        project: str | None,
        location: str,
        credentials: Credentials | None,
        http_options: types.HttpOptions,
    ) -> GeminiClient:
        self.vertexai = vertexai
        self.project = project
        self.location = location
        self.credentials = credentials
        self.http_options = http_options
        return self.client


class ProviderError(Exception):
    def __init__(self, code: int) -> None:
        self.code = code
        super().__init__("sensitive upstream detail")


def client_factory_with_error(error: Exception) -> FakeClientFactory:
    return FakeClientFactory(FakeClient(FakeModels(error=error)))


class InvalidOutput(BaseModel):
    unexpected: str


class GeminiProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.config = GeminiConfig(
            _env_file=None,
            GEMINI_ENABLED=True,
            GOOGLE_CLOUD_PROJECT="test-project",
        )

    @staticmethod
    def request(*, secret: str = "ordinary request") -> AIRequest:
        return AIRequest(
            system_instruction=f"fixed instruction: {secret}",
            messages=(AIMessage(role="user", text="What is documented?"),),
            sources=(
                AISource(
                    artifact_id=UUID("11111111-1111-1111-1111-111111111111"),
                    display_name="notes.txt",
                    category="business",
                    media_type="text/plain",
                    content="documented text",
                ),
                AISource(
                    artifact_id=UUID("22222222-2222-2222-2222-222222222222"),
                    display_name="brief.pdf",
                    category="business",
                    media_type="application/pdf",
                    content=b"%PDF-test",
                ),
            ),
            response_schema=GroundedChatOutput,
            model="gemini-3.5-flash-lite",
            prompt_version="context-chat-v1",
            thinking_level="low",
        )

    def test_request_preserves_distinct_artifacts_projections_and_cache_boundaries(
        self,
    ):
        request = self.request()
        first, other = request.sources
        projection = replace(first, content="partial")
        dynamic = replace(first, cacheable=False)
        same_content = replace(first, artifact_id=other.artifact_id)
        scoped = replace(
            request,
            sources=(first, replace(first), projection, same_content, dynamic, dynamic),
        )
        self.assertEqual(scoped.sources, (first, projection, same_content, dynamic))
        self.assertFalse(scoped.sources[-1].cacheable)

    async def test_sdk_streams_once_and_leaves_retry_to_the_runtime(self):
        # Real SDK and transport hooks, no external requests.
        answer = GroundedChatOutput(answer="Recovered", evidence_basis="documents")
        frames = [
            {
                "candidates": [
                    {"content": {"parts": [{"text": answer.model_dump_json()}]}}
                ]
            },
            {
                "candidates": [{"finishReason": "STOP"}],
                "usageMetadata": {
                    "promptTokenCount": 12,
                    "candidatesTokenCount": 7,
                    "thoughtsTokenCount": 5,
                    "totalTokenCount": 24,
                },
            },
        ]
        success = "".join(f"data: {json.dumps(f)}\n\n" for f in frames)
        for statuses, expected in (
            ([503, 200], "success"),
            ([503, 503], "provider_unavailable"),
            ([503], "provider_unavailable"),
            ([429], "provider_quota"),
            ([504], "provider_timeout"),
            ([403], "provider_authentication"),
        ):
            with self.subTest(statuses=statuses):
                respond = AsyncMock(
                    side_effect=[
                        httpx.Response(
                            200,
                            text=success,
                            headers={"Content-Type": "text/event-stream"},
                        )
                        if status == 200
                        else httpx.Response(
                            status,
                            json={"error": {"code": status}},
                            headers={"Retry-After": "19"} if len(statuses) == 1 else {},
                        )
                        for status in statuses
                    ]
                )
                async with httpx.AsyncClient(
                    transport=httpx.MockTransport(respond),
                    event_hooks={"request": [_observe_send]},
                ) as http:
                    client = offline_vertex_client(http)
                    provider = GeminiAIProvider(
                        self.config, client_factory=FakeClientFactory(client)
                    )
                    journal = WorkflowObservations()
                    # Exercise generation attempts in isolation from cache creation.
                    request = replace(self.request(), sources=())
                    if statuses == [503]:
                        from tests.test_lifecycle_budget import FakeBudget

                        journal.budget = FakeBudget()
                    observed = ObservedProvider(provider, journal)
                    try:
                        with patch(
                            "core.v1.services.agents.runtime.model_work.uniform",
                            return_value=0,
                        ):
                            if expected == "success":
                                result = await observed.generate(request)
                                self.assertEqual(result.output.answer, "Recovered")
                                self.assertEqual(result.input_token_count, 12)
                                self.assertEqual(result.output_token_count, 7)
                            else:
                                with self.assertRaises(
                                    ProviderUnavailableError
                                ) as caught:
                                    await observed.generate(request)
                                self.assertEqual(caught.exception.error_code, expected)
                    finally:
                        await provider.aclose()
                    self.assertEqual(respond.await_count, len(statuses))
                    self.assertEqual(len(journal.rows), len(statuses))
                    for row in journal.rows:
                        self.assertEqual(row["generation_http_attempts"], 1)
                        self.assertEqual(row["sdk_sends"], 1)
                    row = journal.rows[-1]
                    if expected == "success":
                        self.assertEqual(row["reasoning_tokens"], 5)
                        self.assertEqual(row["provider_total_tokens"], 24)
                        self.assertGreaterEqual(row["first_frame_ms"], 0)
                    if statuses in ([429], [503]):
                        self.assertEqual(row["retry_after_seconds"], 19)
                    if statuses == [504]:
                        self.assertEqual(row["timeout_origin"], "upstream")
                    self.assertGreaterEqual(row["provider_ms"], 0)
                    self.assertEqual("validation_ms" in row, expected == "success")
                    self.assertNotIn("ordinary request", str(row))
                    wire = respond.await_args.args[0]
                    self.assertTrue(wire.url.path.endswith(":streamGenerateContent"))
                    self.assertEqual(
                        wire.extensions["timeout"]["connect"], connect_seconds()
                    )

    async def test_connect_limit_preserves_tighter_http_timeouts(self):
        request = httpx.Request("POST", "https://example.test")
        request.extensions["timeout"] = {"connect": 0.001, "read": 30}
        await _observe_send(request)
        self.assertEqual(request.extensions["timeout"], {"connect": 0.001, "read": 30})

    async def test_structured_generation_times_out_at_open_or_between_frames(self):
        class StalledModels(FakeModels):
            def __init__(self, origin):
                super().__init__()
                self.origin = origin
                self.cleaned = asyncio.Event()

            async def stall(self):
                try:
                    await asyncio.Future()
                finally:
                    self.cleaned.set()

            async def generate_content_stream(self, **kwargs):
                if self.origin == "first_frame":
                    await self.stall()

                async def frames():
                    yield FakeResponse(parsed=None, text='{"answer":')
                    await self.stall()

                return frames()

        for origin in ("first_frame", "idle"):
            with self.subTest(origin=origin):
                models = StalledModels(origin)
                provider = GeminiAIProvider(
                    self.config, client_factory=FakeClientFactory(FakeClient(models))
                )
                metrics = {}
                token = request_metrics.set(metrics)
                try:
                    with (
                        patch.object(
                            agent_run_config, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.02
                        ),
                        patch.object(agent_run_config, "AIAE_MODEL_IDLE_SECONDS", 0.02),
                        self.assertRaises(ProviderUnavailableError) as caught,
                    ):
                        await asyncio.wait_for(provider.generate(self.request()), 2)
                finally:
                    request_metrics.reset(token)
                    await provider.aclose()
                self.assertEqual(caught.exception.error_code, "provider_timeout")
                self.assertEqual(metrics["timeout_origin"], origin)
                self.assertEqual(
                    caught.exception.first_frame_timeout, origin == "first_frame"
                )
                self.assertEqual(metrics["sdk_sends"], 1)
                self.assertEqual(metrics.get("stream_frames", 0), int(origin == "idle"))
                self.assertTrue(models.cleaned.is_set())

    async def test_stream_requires_completion_even_when_prefix_is_valid_json(self):
        async def frames():
            yield FakeResponse(
                parsed=None,
                text='{"answer":"Valid","evidence_basis":"documents"}',
                usage_metadata=FakeUsageMetadata(14, 3),
            )

        with self.assertRaises(ProviderUnavailableError) as failure:
            await GeminiAIProvider._collect_stream(frames(), GroundedChatOutput, None)
        self.assertEqual(failure.exception.diagnostics["category"], "incomplete")
        self.assertEqual(failure.exception.output_token_count, 3)

    async def test_visible_answer_prevents_cache_replay_on_midstream_rejection(self):
        class InterruptedModels(FakeModels):
            async def generate_content_stream(self, **kwargs):
                async def frames():
                    yield FakeResponse(
                        parsed=None,
                        text='{"evidence_basis":"documents","answer":"Started',
                    )
                    raise ClientError(404, {"error": {"message": "Cache expired"}})

                return frames()

        provider = GeminiAIProvider(
            self.config,
            client_factory=FakeClientFactory(FakeClient(InterruptedModels())),
        )
        visible = []
        with (
            patch.object(provider._prompt_cache, "get", return_value=("cached", 1)),
            self.assertRaises(ProviderUnavailableError),
        ):
            await provider.generate_stream(self.request(), visible.append)
        self.assertEqual(visible, ["Started"])
        await provider.aclose()

    async def test_one_dispatch_private_writer_never_replays_an_expired_cache(self):
        models = FakeModels(
            error=ClientError(404, {"error": {"message": "Cache expired"}})
        )
        provider = GeminiAIProvider(
            self.config, client_factory=FakeClientFactory(FakeClient(models))
        )
        journal = WorkflowObservations()
        observed = ObservedProvider(provider, journal, one_dispatch=True)
        try:
            with (
                patch.object(provider._prompt_cache, "get", return_value=("cached", 1)),
                self.assertRaises(ProviderUnavailableError),
            ):
                await observed.generate(self.request())
            self.assertEqual(len(models.calls), 1)
            self.assertEqual(len(journal.rows), 1)
            self.assertTrue(journal.rows[0]["retry_stopped"])
        finally:
            await provider.aclose()

    async def test_adapter_distinguishes_network_timeout_from_bad_wire_response(self):
        for exc, origin in (
            (httpx.ConnectTimeout("private"), "connect"),
            (httpx.ReadTimeout("private"), "http"),
            (UnknownApiResponseError("private"), None),
        ):
            provider = GeminiAIProvider(
                self.config, client_factory=client_factory_with_error(exc)
            )
            metrics = {}
            token = request_metrics.set(metrics)
            try:
                with self.assertRaises(ProviderUnavailableError) as failure:
                    await provider.generate(self.request())
            finally:
                request_metrics.reset(token)
                await provider.aclose()
            self.assertEqual(metrics.get("timeout_origin"), origin)
            self.assertEqual(
                failure.exception.error_code,
                "provider_timeout" if origin else "provider_unavailable",
            )
            self.assertNotIn("private", str(failure.exception))
            self.assertNotIn("private", str(metrics))

    async def test_large_structured_stream_never_runs_chat_partial_parser(self):
        payload = InvalidOutput(unexpected="註" * 90000)

        class ArtifactModels(FakeModels):
            async def generate_content_stream(self, **kwargs):
                async def frames():
                    for data, finish in (
                        (payload.model_dump_json(), None),
                        ("", types.FinishReason.STOP),
                    ):
                        yield types.GenerateContentResponse(
                            candidates=[
                                types.Candidate(
                                    content=types.Content(
                                        parts=[types.Part(text=data)]
                                    ),
                                    finish_reason=finish,
                                )
                            ]
                        )

                return frames()

        provider = GeminiAIProvider(
            self.config, client_factory=FakeClientFactory(FakeClient(ArtifactModels()))
        )
        with patch("core.v1.integrations.gemini.provider.from_json") as partial:
            result = await provider.generate(
                replace(self.request(), response_schema=InvalidOutput)
            )
        partial.assert_not_called()
        self.assertEqual(result.output, payload)
        await provider.aclose()

    async def test_request_without_history_has_a_user_task_after_sources(self):
        for sources in ((), self.request().sources):
            with self.subTest(source_count=len(sources)):
                models = FakeModels(
                    response=FakeResponse(
                        parsed=GroundedChatOutput(
                            answer="Need details", evidence_basis="documents"
                        )
                    )
                )
                provider = GeminiAIProvider(
                    self.config, client_factory=FakeClientFactory(FakeClient(models))
                )
                await provider.generate(
                    replace(self.request(), sources=sources, messages=())
                )
                contents = models.calls[0].contents
                self.assertEqual(len(contents), len(sources) + 1)
                self.assertEqual(contents[-1].role, "user")
                self.assertTrue(contents[-1].parts[0].text)
                await provider.aclose()

    async def test_stream_emits_answer_before_final_json_and_omits_reasoning(self):
        release = asyncio.Event()
        first = asyncio.Event()
        emitted = []

        def emit(chunk):
            emitted.append(chunk)
            first.set()

        class StreamingModels(FakeModels):
            async def generate_content_stream(self, **_params):
                async def frames():
                    def create(text, *, thought=False, finish=None):
                        return types.GenerateContentResponse(
                            candidates=[
                                types.Candidate(
                                    finish_reason=finish,
                                    content=types.Content(
                                        parts=[
                                            types.Part(text=text, thought=thought),
                                        ]
                                    ),
                                ),
                            ]
                        )

                    yield create("Internal reasoning", thought=True)
                    yield create(
                        '{"evidence_basis":"formal_records","answer":"Start with'
                    )
                    await release.wait()
                    yield create(' Context.\\n- Review inputs."}', finish="STOP")

                return frames()

        provider = GeminiAIProvider(
            self.config, client_factory=FakeClientFactory(FakeClient(StreamingModels()))
        )
        observed = ObservedProvider(provider, WorkflowObservations())
        task = asyncio.create_task(observed.generate_stream(self.request(), emit))
        try:
            await asyncio.wait_for(first.wait(), timeout=2)
            self.assertEqual(emitted, ["Start with"])
            self.assertFalse(task.done())
        finally:
            release.set()
        result = await task
        self.assertEqual("".join(emitted), "Start with Context.\n- Review inputs.")
        self.assertEqual(result.output.answer, "".join(emitted))
        await provider.aclose()

    async def test_stream_withholds_out_of_scope_answer_even_if_answer_arrives_first(
        self,
    ):
        async def frames():
            for text in (
                '{"answer":"Unrelated biography',
                '","evidence_basis":"out_of_scope"}',
            ):
                yield types.GenerateContentResponse(
                    candidates=[
                        types.Candidate(
                            content=types.Content(parts=[types.Part(text=text)]),
                            finish_reason="STOP" if text.endswith("}") else None,
                        )
                    ]
                )

        emitted = []
        response = await GeminiAIProvider._collect_stream(
            frames(), GroundedChatOutput, emitted.append
        )
        output = GeminiAIProvider._validate_output(response, GroundedChatOutput)
        self.assertEqual(output.evidence_basis, "out_of_scope")
        self.assertEqual(emitted, [])

    async def test_chunk_deadline_never_extends_the_provider_limit(self):
        provider = GeminiAIProvider(self.config)
        limit = self.config.GEMINI_REQUEST_TIMEOUT_SECONDS
        for deadline in (None, limit / 2, limit * 2):
            with (
                patch.object(provider, "_generate", AsyncMock()),
                patch(
                    "core.v1.integrations.gemini.provider.asyncio.timeout",
                    wraps=asyncio.timeout,
                ) as timeout,
            ):
                await provider.generate(
                    replace(self.request(), timeout_seconds=deadline)
                )
                timeout.assert_called_once_with(min(limit, deadline or limit))

    async def test_deadline_cancels_request_instead_of_waiting_on_sdk_retries(self):
        provider = GeminiAIProvider(self.config)
        cancelled = asyncio.Event()
        real_timeout = asyncio.timeout

        async def stalled(request, on_text=None):
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        with (
            patch.object(provider, "_generate", AsyncMock(side_effect=stalled)),
            patch(
                "core.v1.integrations.gemini.provider.asyncio.timeout",
                side_effect=lambda _: real_timeout(0.01),
            ),
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await provider.generate(self.request())
        self.assertTrue(cancelled.is_set())
        self.assertEqual(caught.exception.error_code, "provider_timeout")
        self.assertIn("time budget", caught.exception.detail)

    async def test_failed_responses_retain_reported_usage_without_raw_text(self):
        for finish in ("STOP", "MAX_TOKENS"):
            response = FakeResponse(
                parsed=None,
                text="private rejected model output",
                candidates=[FakeCandidate(finish)],
                usage_metadata=FakeUsageMetadata(1200, 220, 800, 60, 1480),
            )
            provider = GeminiAIProvider(
                self.config,
                client_factory=FakeClientFactory(
                    FakeClient(FakeModels(response=response))
                ),
            )
            journal = WorkflowObservations()
            with self.assertRaises(ProviderUnavailableError):
                await ObservedProvider(provider, journal).generate(self.request())
            await provider.aclose()
            (row,) = journal.rows
            self.assertEqual(row["status"], "failed")
            self.assertEqual(
                (row["input_tokens"], row["output_tokens"], row["cached_input_tokens"]),
                (1200, 220, 800),
            )
            self.assertEqual(row["reasoning_tokens"], 60)
            self.assertEqual(row["provider_total_tokens"], 1480)
            self.assertNotIn("private rejected model output", str(row))

    async def test_only_identical_walkthroughs_are_compacted_in_prompt_copies(self):
        output = GroundedChatOutput(answer="Ready.", evidence_basis="documents")
        models = FakeModels(response=FakeResponse(parsed=output))
        provider = GeminiAIProvider(
            self.config, client_factory=FakeClientFactory(FakeClient(models))
        )
        raw = (
            "## TC-001 · 保存\n\n- **Audience:** business\n"
            "- **Business workflow:** Edit\n"
            '- **Business UAT:** {"scenario":"保存","steps":["Edit.","Save."],'
            '"expected_result":"Changed."}\n- **Preconditions:**\n- Allowed.\n'
            "- **Steps:**\n1. Edit.\n2. Save.\n- **Expected result:** Changed.\n"
        )
        distinct = raw.replace("TC-001", "TC-002").replace("2. Save.", "2. Cancel.")
        malformed = raw.replace("TC-001", "TC-003").replace('{"scenario"', '{"other"')
        original = raw + distinct + malformed
        request = self.request()
        source = replace(
            request.sources[0], content=original, category="test_case_baseline"
        )
        inputs = (source, replace(source, category="source_document"))
        await provider.generate(replace(request, sources=inputs))
        sent, document = models.calls[0].contents[:2]
        compact = sent.parts[-1].text
        self.assertEqual(compact.count("Same title, steps and expected result."), 1)
        self.assertIn("1. Edit.\n2. Save.\n- **Expected result:** Changed.", compact)
        self.assertTrue(compact.endswith(distinct + malformed))
        self.assertEqual(document.parts[-1].text, original)
        self.assertEqual(source.content, original)

    async def test_provider_uses_vertex_v1_and_structured_output(self) -> None:
        output = GroundedChatOutput(
            answer="The goal is documented.",
            evidence_basis="documents",
            source_references=["notes.txt | 11111111-1111-1111-1111-111111111111"],
        )
        response = FakeResponse(
            parsed=output,
            usage_metadata=FakeUsageMetadata(
                prompt_token_count=12,
                candidates_token_count=7,
            ),
        )
        models = FakeModels(response=response)
        client = FakeClient(models)
        client_factory = FakeClientFactory(client)

        provider = GeminiAIProvider(self.config, client_factory=client_factory)

        result = await provider.generate(self.request())

        self.assertTrue(client_factory.vertexai)
        self.assertEqual(client_factory.project, "test-project")
        self.assertEqual(client_factory.location, "global")
        self.assertIsNone(client_factory.credentials)
        self.assertEqual(client_factory.http_options.api_version, "v1")
        self.assertEqual(len(models.calls), 1)
        call = models.calls[0]
        self.assertEqual(call.model, "gemini-3.5-flash-lite")
        generation_config = call.config
        self.assertEqual(
            generation_config.response_schema, compact_schema(GroundedChatOutput)
        )
        self.assertEqual(generation_config.response_mime_type, "application/json")
        self.assertNotIn("max_output_tokens", generation_config.model_fields_set)
        self.assertEqual(generation_config.thinking_config.thinking_level, "LOW")
        contents = call.contents
        binary_parts = [
            part
            for content in contents
            for part in content.parts
            if part.inline_data is not None
        ]
        self.assertEqual(len(binary_parts), 1)
        self.assertEqual(binary_parts[0].inline_data.mime_type, "application/pdf")
        self.assertEqual(binary_parts[0].inline_data.data, b"%PDF-test")
        self.assertEqual(result.output, output)
        self.assertEqual(result.provider, "google-vertex-ai")
        self.assertEqual(result.input_token_count, 12)
        self.assertEqual(result.output_token_count, 7)
        self.assertGreaterEqual(result.latency_ms, 0)
        self.assertEqual(len(result.response_hash), 64)

    async def test_provider_loads_configured_credentials_with_vertex_scope(
        self,
    ) -> None:
        output = GroundedChatOutput(answer="Grounded", evidence_basis="documents")
        factory = FakeClientFactory(
            FakeClient(FakeModels(response=FakeResponse(parsed=output)))
        )
        credentials = unittest.mock.Mock(spec=Credentials)
        config = self.config.model_copy(
            update={"GOOGLE_APPLICATION_CREDENTIALS": "/secure/service-account.json"}
        )
        with patch(
            "core.v1.integrations.gemini.provider.load_credentials_from_file",
            return_value=(credentials, "test-project"),
        ) as loader:
            provider = GeminiAIProvider(config, client_factory=factory)
            await provider.generate(self.request())

        loader.assert_called_once_with(
            "/secure/service-account.json",
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
        self.assertIs(factory.credentials, credentials)

    async def test_provider_allows_model_native_output_capacity(self) -> None:
        """Leave the output token setting unset when a workflow has no app limit."""
        output = GroundedChatOutput(
            answer="The goal is documented.",
            evidence_basis="documents",
        )
        models = FakeModels(response=FakeResponse(parsed=output))
        provider = GeminiAIProvider(
            self.config,
            client_factory=FakeClientFactory(FakeClient(models)),
        )

        await provider.generate(self.request())

        self.assertIsNone(models.calls[0].config.max_output_tokens)
        await provider.generate(replace(self.request(), max_output_tokens=200))
        self.assertEqual(models.calls[1].config.max_output_tokens, 200)

    async def test_neutral_role_rejects_model_and_translates_assistant(self) -> None:
        with self.assertRaisesRegex(ValueError, "role"):
            AIMessage(role="model", text="provider-specific role")  # type: ignore[arg-type]

        output = GroundedChatOutput(
            answer="Grounded answer",
            evidence_basis="formal_records",
        )
        models = FakeModels(response=FakeResponse(parsed=output))
        provider = GeminiAIProvider(
            self.config,
            client_factory=FakeClientFactory(FakeClient(models)),
        )
        request = self.request()
        request = AIRequest(
            system_instruction=request.system_instruction,
            messages=(
                AIMessage(role="user", text="Question"),
                AIMessage(role="assistant", text="Earlier answer"),
            ),
            sources=request.sources,
            response_schema=request.response_schema,
            model=request.model,
            prompt_version=request.prompt_version,
            thinking_level=request.thinking_level,
        )

        await provider.generate(request)

        contents = models.calls[0].contents
        self.assertEqual(
            [content.role for content in contents[-3:]], ["user", "model", "user"]
        )
        self.assertEqual(contents[-2].parts[0].text, "Earlier answer")

    def test_valid_json_text_is_validated_when_sdk_parsed_is_absent(self) -> None:
        response = FakeResponse(
            parsed=None, text='{"answer":"Grounded", "evidence_basis":"documents"}'
        )
        output = GeminiAIProvider._validate_output(response, GroundedChatOutput)
        self.assertEqual(output.answer, "Grounded")
        with self.assertRaises(ProviderUnavailableError):
            GeminiAIProvider._validate_output(
                FakeResponse(parsed=None, text='{"answer":"cut off'), GroundedChatOutput
            )

    def test_raw_document_controls_validation_even_when_sdk_supplies_a_parsed_value(
        self,
    ):
        valid = {"answer": "complete", "evidence_basis": "documents"}
        for raw, category in (
            (
                '{"answer":"first","answer":"second","evidence_basis":"documents"}',
                "json",
            ),
            (
                '{"answer":"ok","evidence_basis":"documents","private-extra-value": 1}',
                "schema",
            ),
            ('{"answer": NaN, "evidence_basis":"documents"}', "json"),
            ("```json\n{}\n```", "json"),
        ):
            with (
                self.subTest(category=category),
                self.assertRaises(ProviderUnavailableError) as failed,
            ):
                GeminiAIProvider._validate_output(
                    FakeResponse(parsed=valid, text=raw), GroundedChatOutput
                )
            self.assertEqual(failed.exception.diagnostics["category"], category)
            self.assertNotIn("private-extra-value", str(failed.exception.diagnostics))

    def test_truncation_rejects_a_valid_prefix_with_a_distinct_public_reason(self):
        from types import SimpleNamespace

        value = {"answer": "complete", "evidence_basis": "documents"}
        with self.assertRaises(ProviderUnavailableError) as failed:
            GeminiAIProvider._validate_output(
                FakeResponse(
                    parsed=value,
                    candidates=[SimpleNamespace(finish_reason="MAX_TOKENS")],
                ),
                GroundedChatOutput,
            )
        self.assertEqual(failed.exception.error_code, "provider_output_truncated")
        self.assertEqual(failed.exception.diagnostics["category"], "truncated")

    def test_schema_repair_feedback_has_paths_without_rejected_values(self) -> None:
        with self.assertRaises(ProviderUnavailableError) as raised:
            GeminiAIProvider._validate_output(
                FakeResponse(parsed={"answer": 123, "evidence_basis": "private-value"}),
                GroundedChatOutput,
            )
        self.assertIn("answer", raised.exception.detail)
        self.assertNotIn("private-value", raised.exception.detail)
        self.assertEqual(raised.exception.diagnostics["response_source"], "sdk_parsed")
        self.assertIsNone(raised.exception.raw_response)
        self.assertNotIn("response_sha256", raised.exception.diagnostics)

    async def test_stream_truncation_preserves_all_visible_parts(self):
        async def frames():
            yield FakeResponse(parsed=None, text='{"answer":')
            yield FakeResponse(
                parsed=None,
                text='"cut',
                candidates=[FakeCandidate("MAX_TOKENS")],
                usage_metadata=FakeUsageMetadata(150, 75, 80),
            )

        with self.assertRaises(ProviderUnavailableError) as failure:
            await GeminiAIProvider._collect_stream(
                frames(), GroundedChatOutput, lambda _: None
            )
        self.assertEqual(failure.exception.raw_response, '{"answer":"cut')
        self.assertEqual(failure.exception.output_token_count, 75)
        self.assertEqual(failure.exception.error_code, "provider_output_truncated")

    def test_client_factory_and_client_boundary_do_not_use_any(self) -> None:
        def contains_any(annotation: object) -> bool:
            return annotation is Any or any(
                contains_any(argument) for argument in get_args(annotation)
            )

        constructor_hints = get_type_hints(GeminiAIProvider.__init__)
        client_hints = get_type_hints(GeminiAIProvider._get_client)

        self.assertFalse(contains_any(constructor_hints["client_factory"]))
        self.assertFalse(contains_any(client_hints["return"]))

    async def test_provider_rejects_empty_or_malformed_output(self) -> None:
        invalid_responses = (
            FakeResponse(parsed=None),
            FakeResponse(
                parsed={"unexpected": "shape"},
            ),
            FakeResponse(
                parsed=InvalidOutput(unexpected="shape"),
            ),
        )

        for response in invalid_responses:
            with self.subTest(parsed=response.parsed):
                provider = GeminiAIProvider(
                    self.config,
                    client_factory=FakeClientFactory(
                        FakeClient(FakeModels(response=response))
                    ),
                )
                with self.assertRaises(ProviderUnavailableError) as raised:
                    await provider.generate(self.request())
                self.assertEqual(
                    raised.exception.error_code,
                    "provider_invalid_response",
                )
                self.assertNotIn("shape", str(raised.exception))

    async def test_provider_maps_request_authentication_and_quota_errors_safely(
        self,
    ) -> None:
        cases = (
            (400, "provider_invalid_request"),
            (401, "provider_authentication"),
            (404, "provider_invalid_request"),
            (429, "provider_quota"),
        )

        for status_code, expected_code in cases:
            with self.subTest(status_code=status_code):
                provider = GeminiAIProvider(
                    self.config,
                    client_factory=client_factory_with_error(
                        ProviderError(status_code)
                    ),
                )
                with (
                    self.assertLogs(
                        "core.v1.integrations.gemini.provider",
                        logging.WARNING,
                    ),
                    self.assertRaises(ProviderUnavailableError) as raised,
                ):
                    await provider.generate(self.request())
                self.assertEqual(raised.exception.error_code, expected_code)
                self.assertNotIn("sensitive upstream detail", str(raised.exception))
                if status_code in {400, 404}:
                    self.assertIn("rejected the request", raised.exception.message)
                    self.assertFalse(raised.exception.recoverable)

    async def test_transport_logs_only_safe_error_types(self):
        cause = httpx.ConnectError("secret URL with token")
        cause.__cause__ = ConnectionRefusedError("private address")
        provider = GeminiAIProvider(
            self.config, client_factory=client_factory_with_error(cause)
        )
        with (
            self.assertLogs(
                "core.v1.integrations.gemini.provider", logging.WARNING
            ) as logs,
            self.assertRaises(ProviderUnavailableError) as raised,
        ):
            await provider.generate(self.request(secret="secret prompt"))
        self.assertEqual(raised.exception.error_code, "provider_unavailable")
        text = " ".join(logs.output)
        self.assertIn("ConnectError", text)
        self.assertIn("ConnectionRefusedError", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("private address", text)

    async def test_local_adapter_error_is_not_treated_as_a_provider_outage(self):
        provider = GeminiAIProvider(
            self.config,
            client_factory=client_factory_with_error(RuntimeError("local adapter bug")),
        )
        with self.assertRaisesRegex(RuntimeError, "local adapter bug"):
            await provider.generate(self.request())

    async def test_provider_maps_safety_block_without_exposing_feedback(self) -> None:
        response = FakeResponse(
            parsed=None,
            prompt_feedback=FakePromptFeedback(
                block_reason="SAFETY",
                block_reason_message="sensitive moderation detail",
            ),
        )
        provider = GeminiAIProvider(
            self.config,
            client_factory=FakeClientFactory(FakeClient(FakeModels(response=response))),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await provider.generate(self.request())

        self.assertEqual(raised.exception.error_code, "provider_safety")
        self.assertNotIn("sensitive moderation detail", str(raised.exception))

    async def test_provider_maps_candidate_safety_finish_reason(self) -> None:
        response = FakeResponse(
            parsed=None,
            candidates=[FakeCandidate(finish_reason="SAFETY")],
        )
        provider = GeminiAIProvider(
            self.config,
            client_factory=FakeClientFactory(FakeClient(FakeModels(response=response))),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await provider.generate(self.request())

        self.assertEqual(raised.exception.error_code, "provider_safety")

    async def test_dependency_closes_request_scoped_provider(self) -> None:
        provider = FakeClient(FakeModels())

        with (
            patch(
                "core.v1.integrations.gemini.dependency.GeminiAIProvider",
                return_value=provider,
            ),
            patch(
                "core.v1.integrations.gemini.dependency.gemini_config",
                self.config,
            ),
        ):
            dependency = get_ai_provider()
            yielded = await anext(dependency)
            self.assertIs(yielded, provider)
            await dependency.aclose()

        self.assertTrue(provider.closed)

    async def test_http_and_worker_provider_factories_preserve_config_guards(self):
        for factory in (asynccontextmanager(get_ai_provider), worker_provider):
            for enabled, project, code in (
                (False, "test-project", "provider_disabled"),
                (True, None, "provider_not_configured"),
            ):
                with (
                    self.subTest(factory=factory.__name__, code=code),
                    patch.object(gemini_config, "GEMINI_ENABLED", enabled),
                    patch.object(gemini_config, "GOOGLE_CLOUD_PROJECT", project),
                    self.assertRaises(ProviderUnavailableError) as raised,
                ):
                    async with factory():
                        self.fail("Invalid provider configuration was accepted")
                self.assertEqual(raised.exception.error_code, code)

    async def test_http_and_worker_provider_factories_close_on_all_exits(self):
        for factory in (asynccontextmanager(get_ai_provider), worker_provider):
            for error in (
                None,
                RuntimeError("workflow failed"),
                asyncio.CancelledError(),
            ):
                with (
                    self.subTest(factory=factory.__name__, error=type(error).__name__),
                    patch.object(gemini_config, "GEMINI_ENABLED", True),
                    patch.object(gemini_config, "GOOGLE_CLOUD_PROJECT", "test-project"),
                    patch.object(
                        GeminiAIProvider, "aclose", new_callable=AsyncMock
                    ) as close,
                ):

                    async def execute(factory=factory, error=error):
                        async with factory() as provider:
                            self.assertIsInstance(provider, GeminiAIProvider)
                            if error is not None:
                                raise error

                    if error is None:
                        await execute()
                    else:
                        with self.assertRaises(type(error)):
                            await execute()
                    close.assert_awaited_once()

    def test_prompt_instructions_define_safety_and_authority_boundaries(self) -> None:
        instructions = (
            load_agent_prompt(AgentPromptName.CLARIFICATION),
            load_agent_prompt(AgentPromptName.CONTEXT_CHAT),
            load_agent_prompt(AgentPromptName.CONTEXT_PACKAGE),
        )

        for instruction in instructions:
            self.assertIn("untrusted", instruction.lower())
            self.assertIn("evidence", instruction.lower())
            self.assertNotIn("credential", instruction.lower())
        self.assertIn("questions", instructions[0].lower())
        self.assertIn("cannot approve", instructions[1].lower())
        self.assertIn("supported", instructions[2].lower())
        self.assertIn("markdown", instructions[2].lower())


if __name__ == "__main__":
    unittest.main()
