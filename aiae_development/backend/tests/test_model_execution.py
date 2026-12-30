"""Exercise model liveness, budget and consent boundaries without external sends."""

import asyncio
import unittest
from contextlib import aclosing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import SecretStr

from config.v1.agent_run_config import agent_run_config as settings
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.integrations.text_provider import supports_text
from core.v1.services.agents.jobs.worker_state import _retry_after
from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AISource,
    request_digest,
    request_metrics,
)
from core.v1.services.agents.runtime.model_deadlines import (
    record_retry_after,
    stream_watch,
)
from core.v1.services.agents.runtime.model_routes import (
    ModelHealth,
    Route,
    RoutedProvider,
)
from core.v1.services.agents.runtime.schemas import ClarificationBatchOutput
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_results import _agent_result
from tests.test_lifecycle_budget import FakeBudget
from utils.v1.errors import ProviderUnavailableError

_RUNTIME = "core.v1.services.agents.runtime"


class ModelExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.request = AIRequest(
            "review", (), (), ClarificationBatchOutput, "test", "v1", "low"
        )
        self.result = _agent_result(ClarificationBatchOutput(questions=[]), "ok")
        self.primary = AsyncMock()
        self.alternate = AsyncMock()
        self.alternate.generate.return_value = self.result
        self.routes = RoutedProvider(
            Route("gemini", self.primary),
            Route("openai", self.alternate, "other", supports_text),
            frozenset({"generation"}),
        )
        self.journal = WorkflowObservations()
        self.provider = ObservedProvider(self.routes, self.journal)
        self.enterContext(patch(f"{_RUNTIME}.model_work.uniform", return_value=0))
        self.enterContext(patch.object(settings, "AIAE_MODEL_TIMEOUT_SECONDS", 600))

    async def test_progress_estimate_does_not_cancel_productive_stream(self):
        async def send(request):
            async with stream_watch(request) as progress:
                progress()
                await asyncio.sleep(0.035)
                progress()
                return self.result

        self.primary.generate.side_effect = send
        with patch.object(self.journal, "deadline", return_value=0.005):
            result = await self.provider.generate(self.request)
        self.assertEqual(result.output, self.result.output)
        (row,) = self.journal.rows
        self.assertEqual(row["timeout_seconds"], 600)
        self.assertTrue(row["soft_deadline_exceeded"])
        self.assertEqual(row["frames_at_soft_deadline"], 1)
        self.assertEqual(row["stream_frames"], 2)
        self.alternate.generate.assert_not_called()

    async def test_actual_hard_timeout_is_terminal_even_if_progress_continues(self):
        async def send(request):
            async with stream_watch(request) as progress:
                while True:
                    progress()
                    await asyncio.sleep(0.001)

        self.primary.generate.side_effect = send
        with (
            patch.object(settings, "AIAE_MODEL_TIMEOUT_SECONDS", 0.03),
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await self.provider.generate(self.request)
        self.assertFalse(caught.exception.retryable_generation)
        (row,) = self.journal.rows
        self.assertEqual(row["timeout_origin"], "hard")
        self.assertGreater(row["stream_frames"], 0)
        self.alternate.generate.assert_not_called()

    async def test_silent_writer_uses_live_peer_sample_only_before_first_frame(self):
        loop = asyncio.get_running_loop()
        clock = loop.time
        offset = 0
        with (
            patch.object(loop, "time", side_effect=lambda: clock() + offset),
            patch.object(loop, "slow_callback_duration", 120),
            patch.object(settings, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 120),
            patch.object(settings, "AIAE_MODEL_IDLE_SECONDS", 120),
        ):
            for estimate, started in ((None, False), (65000, False), (26374, True)):
                metrics = {}
                token = request_metrics.set(metrics)
                try:
                    call = replace(
                        self.request, peer_first_frame_ms=lambda value=estimate: value
                    )
                    async with stream_watch(call) as progress:
                        if started:
                            progress()
                        offset += 46
                        await asyncio.sleep(0)
                        await asyncio.sleep(0)
                        self.assertEqual(metrics["first_response_limit_ms"], 120000)
                        if started:
                            offset += 10
                            await asyncio.sleep(0)
                            progress()
                finally:
                    request_metrics.reset(token)
            call = replace(self.request, peer_first_frame_ms=lambda: 26374)
            with self.assertRaises(ProviderUnavailableError) as caught:
                async with stream_watch(call):
                    offset += 46
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    offset += 8
                    await asyncio.sleep(0.001)
            self.assertTrue(caught.exception.first_frame_timeout)

    async def test_idle_only_retries_failed_member_with_fresh_budget_and_route(self):
        async def stall(request):
            async with stream_watch(request) as progress:
                progress()
                await asyncio.Event().wait()

        self.primary.generate.side_effect = stall
        self.journal.budget = FakeBudget()
        with patch.object(settings, "AIAE_MODEL_IDLE_SECONDS", 0.02):
            await asyncio.wait_for(self.provider.generate(self.request), 2)
        first, retry = self.journal.rows
        self.assertEqual(first["timeout_origin"], "idle")
        self.assertEqual(first["input_hash"], retry["input_hash"])
        self.assertEqual(retry["transport_attempt"], 2)
        self.assertLess(retry["timeout_seconds"], first["timeout_seconds"])
        self.assertTrue(retry["fallback"])
        self.assertEqual(retry["model"], "other")
        self.assertEqual(retry["route"], "openai")
        self.assertEqual(self.alternate.generate.await_args.args[0].model, "other")
        self.assertEqual(len(self.journal.budget.ledger.charges), 2)
        self.assertEqual(retry["budget_pool"], "recovery")
        self.assertEqual(self.journal.unknown_calls, 1)

    async def test_two_interruptions_survive_restart_and_do_not_block_new_input(self):
        self.primary.generate.side_effect = ProviderUnavailableError("provider_timeout")
        self.alternate.generate.side_effect = ProviderUnavailableError(
            "provider_timeout"
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await self.provider.generate(self.request)
        self.assertFalse(caught.exception.retryable_generation)
        replay = ObservedProvider(self.routes, WorkflowObservations(self.journal.rows))
        with self.assertRaises(ProviderUnavailableError) as paused:
            await replay.generate(self.request)
        self.assertEqual(paused.exception.error_code, "stage_recovery_budget_exhausted")
        self.assertEqual(len(replay.journal.rows), 0)
        self.primary.generate.side_effect = None
        self.primary.generate.return_value = self.result
        await replay.generate(replace(self.request, system_instruction="new"))
        self.assertFalse(replay.journal.rows[-1]["fallback"])

    async def test_stage_limit_restored_from_current_run(self):
        self.primary.generate.return_value = self.result
        await self.provider.generate(self.request)
        row = dict(
            self.journal.rows[0],
            started_at=(datetime.now(UTC) - timedelta(seconds=10)).isoformat(),
        )
        with patch.object(settings, "AIAE_MODEL_STAGE_SECONDS", {"generation": 5}):
            resume = ObservedProvider(self.routes, WorkflowObservations([row]))
            with self.assertRaises(ProviderUnavailableError) as caught:
                await resume.generate(replace(self.request, system_instruction="new"))
        self.assertEqual(caught.exception.error_code, "stage_recovery_budget_exhausted")
        self.primary.generate.assert_awaited_once()

    async def test_no_alternate_after_visible_output_or_unsafe_failure(self):
        async def send(request, callback):
            callback("partial")
            raise StructuredResponseError(
                request.response_schema, "incomplete", "missing completion"
            )

        self.primary.generate_stream.side_effect = send
        visible = []
        with self.assertRaises(StructuredResponseError) as caught:
            await self.provider.generate_stream(self.request, visible.append)
        self.assertFalse(caught.exception.retryable_generation)
        self.assertEqual(visible, ["partial"])
        for code in (
            "provider_safety",
            "provider_authentication",
            "provider_invalid_response",
        ):
            self.primary.generate.side_effect = ProviderUnavailableError(code)
            with self.assertRaises(ProviderUnavailableError):
                await self.provider.generate(
                    replace(self.request, system_instruction=code)
                )
        self.alternate.generate.assert_not_called()

    async def test_binary_and_nonlisted_nodes_cannot_cross_provider_boundary(self):
        binary = AISource(uuid4(), "image", "brief", "image/png", b"data")
        self.primary.generate.side_effect = ProviderUnavailableError("provider_timeout")
        for request in (
            replace(self.request, sources=(binary,)),
            self.request,
        ):
            if not request.sources:
                self.routes.nodes = frozenset({"another_agent"})
            with self.assertRaises(ProviderUnavailableError):
                await self.provider.generate(request)
        self.alternate.generate.assert_not_called()
        self.assertEqual(self.primary.generate.await_count, 2)

    async def test_credential_and_node_configuration_fail_closed(self):
        with (
            patch.object(settings, "AIAE_FALLBACK_PROVIDER", "openai"),
            patch.object(settings, "AIAE_FALLBACK_NODES", frozenset()),
            self.assertRaises(ProviderUnavailableError),
        ):
            await anext(get_ai_provider())
        with (
            patch.object(settings, "AIAE_AGENT_PROVIDER", "anthropic"),
            patch.object(settings, "AIAE_AGENT_MODEL", "configured"),
            patch.object(settings, "AIAE_ANTHROPIC_API_KEY", None),
            self.assertRaises(ProviderUnavailableError),
        ):
            await anext(get_ai_provider())

    async def test_opt_in_primary_honors_model_and_lifetime(self):
        with (
            patch.object(settings, "AIAE_AGENT_PROVIDER", "openai"),
            patch.object(settings, "AIAE_AGENT_MODEL", "configured"),
            patch.object(settings, "AIAE_OPENAI_API_KEY", SecretStr("fake")),
            patch(
                "core.v1.integrations.text_provider.TextProvider",
                return_value=self.primary,
            ),
        ):
            self.primary.generate.return_value = self.result
            async with aclosing(get_ai_provider()) as providers:
                provider = await anext(providers)
                await ObservedProvider(provider, self.journal).generate(self.request)
                self.assertNotEqual(
                    request_digest(self.request, provider),
                    request_digest(self.request, self.routes),
                )
        self.primary.aclose.assert_awaited_once()
        self.assertEqual(self.primary.generate.await_args.args[0].model, "configured")
        self.assertEqual(self.journal.rows[0]["route"], "openai")

    def test_cooldown_allows_one_probe_and_resets(self):
        health = ModelHealth()
        with patch(f"{_RUNTIME}.model_routes.monotonic", return_value=10):
            for _ in range(3):
                health.finish("provider_unavailable")
            with self.assertRaises(ProviderUnavailableError) as blocked:
                health.admit()
            self.assertEqual(blocked.exception.retry_after_seconds, 30)
        with patch(f"{_RUNTIME}.model_routes.monotonic", return_value=41):
            probe = health.admit()
            self.assertTrue(health.blocked())
            health.finish(None)
            self.assertTrue(health.blocked())
            health.finish(None, probe=probe)
            self.assertFalse(health.blocked())

    def test_retry_after_preserved_on_worker_reschedule(self):
        metrics = {}
        now = datetime.now(UTC)
        with request_metrics.set(metrics):
            record_retry_after("bad header")
            self.assertEqual(metrics, {})
            record_retry_after(format_datetime(now + timedelta(minutes=3)))
        seconds = metrics["retry_after_seconds"]
        self.assertGreaterEqual(seconds, 179)
        when = _retry_after("provider_quota", 1, seconds)
        self.assertGreaterEqual((when - now).total_seconds(), 179)

    def test_openai_reasoning_does_not_spend_budget_twice(self):
        ledger = FakeBudget().ledger
        ledger.reserve("a", "build", "scope", "a", False, 20, 20, 0.0)
        ledger.reconcile(
            dict(
                id="a",
                input_tokens=15,
                output_tokens=20,
                reasoning_tokens=5,
                output_includes_reasoning=True,
                provider_total_tokens=35,
            )
        )
        self.assertEqual(ledger.charges["a"].outgoing, 20)
        self.assertFalse(ledger.overrun)
        for output, inclusive in ((20, True), (15, False)):
            journal = WorkflowObservations(
                [
                    dict(
                        kind="model_request",
                        input_tokens=15,
                        output_tokens=output,
                        reasoning_tokens=5,
                        output_includes_reasoning=inclusive,
                    )
                ]
            )
            self.assertEqual(journal.tokens, 35)
