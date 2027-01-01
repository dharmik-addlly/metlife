"""Exercise model liveness, budget and consent boundaries without external sends."""

import asyncio
import json
import unittest
from contextlib import aclosing
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config as settings
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.dependency import get_ai_provider
from core.v1.services.agents.jobs.worker_state import _retry_after
from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AISource,
    FirstFrameRetry,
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
from tests.agent_stream_results import _agent_result, requirements_result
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
            Route(
                "gemini-fallback",
                self.alternate,
                "other",
                lambda req: all(isinstance(s.content, str) for s in req.sources),
            ),
            frozenset({"generation"}),
        )
        self.journal = WorkflowObservations()
        self.provider = ObservedProvider(self.routes, self.journal)
        self.enterContext(patch(f"{_RUNTIME}.model_work.uniform", return_value=0))
        self.enterContext(patch.object(settings, "AIAE_MODEL_TIMEOUT_SECONDS", 600))

    async def test_matching_silent_retry_uses_measured_headroom_under_one_cap(self):
        journal = WorkflowObservations()
        provider = ObservedProvider(self.primary, journal)

        async def generate(request):
            async with stream_watch() as progress:
                if not request.recovery:
                    await asyncio.Event().wait()
                progress()
                return self.result

        self.primary.generate.side_effect = generate
        with (
            patch.object(settings, "AIAE_MODEL_TIMEOUT_SECONDS", 2),
            patch.object(settings, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.02),
        ):
            await asyncio.wait_for(provider.generate(self.request), 2)
        first, retry = journal.rows
        self.assertEqual(first["timeout_origin"], "first_frame")
        self.assertGreater(
            retry["first_response_limit_ms"], first["first_response_limit_ms"]
        )
        self.assertLessEqual(
            retry["first_response_limit_ms"], retry["timeout_seconds"] * 1000
        )
        self.assertLessEqual(retry["timeout_seconds"] + first["latency_ms"] / 1000, 2)
        self.assertEqual(first["input_hash"], retry["input_hash"])

    async def test_progress_estimate_does_not_cancel_productive_stream(self):
        async def send(_request):
            async with stream_watch() as progress:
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
        async def send(_request):
            async with stream_watch() as progress:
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

    async def test_story_writer_can_outlast_fast_peers_within_first_response_limit(
        self,
    ):
        story = requirements_result(uuid4()).output.requirements[0]
        request = replace(self.request, response_schema=type(story))
        loop = asyncio.get_running_loop()
        clock = loop.time
        offset = 0

        async def send(_request):
            nonlocal offset
            async with stream_watch() as progress:
                for advance in (46, 20):
                    offset += advance
                    await asyncio.sleep(0.001)
                progress()
                return _agent_result(story, "draft")

        def deadline(_request, row):
            row["expected_first_frame_ms"] = 29027
            return 600

        self.primary.generate.side_effect = send
        with (
            patch.object(loop, "time", side_effect=lambda: clock() + offset),
            patch.object(loop, "slow_callback_duration", 120),
            patch.object(settings, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 120),
            patch.object(self.journal, "deadline", side_effect=deadline),
        ):
            result = await self.provider.generate(request)
        self.assertEqual(result.output, story)
        self.primary.generate.assert_awaited_once()
        self.alternate.generate.assert_not_called()
        self.assertEqual(self.journal.rows[0]["first_response_limit_ms"], 120000)

    async def test_idle_only_retries_failed_member_with_fresh_budget_and_route(self):
        async def stall(_request):
            async with stream_watch() as progress:
                progress()
                await asyncio.Event().wait()

        self.primary.generate.side_effect = stall
        self.journal.budget = FakeBudget()
        with patch.object(settings, "AIAE_MODEL_IDLE_SECONDS", 0.02):
            request = replace(
                self.request, first_frame_retry=FirstFrameRetry((), "medium")
            )
            await asyncio.wait_for(self.provider.generate(request), 2)
        first, retry = self.journal.rows
        self.assertEqual(first["timeout_origin"], "idle")
        self.assertEqual(first["input_hash"], retry["input_hash"])
        self.assertEqual(retry["transport_attempt"], 2)
        self.assertLess(retry["timeout_seconds"], first["timeout_seconds"])
        self.assertTrue(retry["fallback"])
        self.assertNotIn("retry_input_hash", retry)
        self.assertEqual(retry["thinking_level"], first["thinking_level"])
        self.assertEqual(retry["model"], "other")
        self.assertEqual(retry["route"], "gemini-fallback")
        self.assertEqual(self.alternate.generate.await_args.args[0].model, "other")
        self.assertEqual(len(self.journal.budget.ledger.charges), 2)
        self.assertEqual(retry["budget_pool"], "recovery")
        self.assertEqual(self.journal.unknown_calls, 1)

    async def test_first_frame_retry_uses_remaining_budget_and_survives_worker_restart(
        self,
    ):
        source = AISource(
            uuid4(), "approved.md", "context_package", "text/plain", "approved evidence"
        )
        smaller = replace(source, content="evidence")
        request = replace(
            self.request,
            sources=(source,),
            thinking_level="high",
            first_frame_retry=FirstFrameRetry((smaller,), "medium"),
        )

        async def silent(_request):
            async with stream_watch():
                await asyncio.Event().wait()

        self.primary.generate.side_effect = silent
        with patch.object(settings, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.02):
            result = await asyncio.wait_for(self.provider.generate(request), 2)
        self.assertEqual(result.output, self.result.output)
        first, retry = self.journal.rows
        self.assertEqual(first["timeout_origin"], "first_frame")
        self.assertEqual(retry["source_bytes"], len(smaller.content))
        self.assertEqual(retry["thinking_level"], "medium")
        self.assertEqual(retry["transport_attempt"], 2)
        self.assertFalse(retry["repeated_input"])
        self.assertTrue(retry["recovery"])
        self.assertTrue(retry["fallback"])
        self.assertNotEqual(retry["input_hash"], retry["retry_input_hash"])
        self.assertLess(retry["timeout_seconds"], first["timeout_seconds"])

        # An interruption between the two sends must resume the lighter request.
        replay = ObservedProvider(self.routes, WorkflowObservations([first]))
        self.alternate.generate.side_effect = silent
        with (
            patch.object(settings, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.02),
            self.assertRaises(ProviderUnavailableError) as interrupted,
        ):
            await asyncio.wait_for(replay.generate(request), 2)
        self.assertTrue(interrupted.exception.retry_stopped)
        (second,) = replay.journal.rows
        self.assertEqual(second["retry_input_hash"], retry["retry_input_hash"])
        self.assertEqual(second["transport_attempt"], 2)
        replay = ObservedProvider(self.routes, WorkflowObservations([first, second]))
        with self.assertRaises(ProviderUnavailableError) as exhausted:
            await replay.generate(request)
        self.assertEqual(
            exhausted.exception.error_code, "stage_recovery_budget_exhausted"
        )
        self.primary.generate.assert_awaited_once()
        self.assertEqual(self.alternate.generate.await_count, 2)

    async def test_manual_resume_reuses_the_silent_request_signal_only(self):
        request = replace(
            self.request,
            thinking_level="high",
            first_frame_retry=FirstFrameRetry((), "medium"),
        )
        source = AsyncMock()
        source.generate.return_value = self.result
        stalled = dict(
            id=str(uuid4()),
            kind="model_request",
            status="failed",
            input_hash=request_digest(request, source),
            recovery_scope="generation",
            error_code="provider_timeout",
            timeout_origin="first_frame",
            latency_ms=120000,
            transport_attempt=2,
            retry_stopped=True,
        )
        session = AsyncMock()
        session.scalars.return_value = Mock()
        sibling = replace(request, system_instruction="cancelled sibling")
        sibling_timeout = dict(
            stalled,
            id=str(uuid4()),
            input_hash=request_digest(sibling, source),
            transport_attempt=1,
            retry_stopped=False,
        )
        other = replace(request, system_instruction="completed section")
        completed = dict(
            id=str(uuid4()),
            kind="model_request",
            status="completed",
            recovery_scope="generation",
            input_hash=request_digest(other, source),
        )
        session.scalars.return_value.all.return_value = [
            json.dumps(completed),
            json.dumps(sibling_timeout),
            json.dumps(stalled),
            json.dumps(
                dict(stalled, id=str(uuid4()), input_hash=completed["input_hash"])
            ),
        ]
        await self.journal.load_timings(session, uuid4(), uuid4())
        self.journal.resume_silent_requests()
        provider = ObservedProvider(source, self.journal)
        await provider.generate(other)
        await provider.generate(sibling)
        await provider.generate(request)
        await provider.generate(request)
        success, interrupted, resumed, fresh = self.journal.rows
        self.assertEqual(success["thinking_level"], "high")
        self.assertEqual(interrupted["thinking_level"], "medium")
        self.assertEqual(resumed["thinking_level"], "medium")
        self.assertEqual(resumed["transport_attempt"], 1)
        self.assertEqual(resumed["timeout_seconds"], 600)
        self.assertEqual(fresh["thinking_level"], "high")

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
            patch.object(settings, "AIAE_FALLBACK_PROVIDER", "gemini"),
            patch.object(settings, "AIAE_FALLBACK_NODES", frozenset()),
            self.assertRaises(ProviderUnavailableError),
        ):
            await anext(get_ai_provider())
        with (
            patch.object(settings, "AIAE_AGENT_PROVIDER", "gemini"),
            patch.object(gemini_config, "GEMINI_ENABLED", False),
            self.assertRaises(ProviderUnavailableError),
        ):
            await anext(get_ai_provider())

    async def test_opt_in_primary_honors_model_and_lifetime(self):
        with (
            patch.object(settings, "AIAE_AGENT_PROVIDER", "gemini"),
            patch.object(settings, "AIAE_AGENT_MODEL", "configured"),
            patch.object(gemini_config, "GEMINI_ENABLED", True),
            patch.object(gemini_config, "GOOGLE_CLOUD_PROJECT", "test-proj"),
            patch(
                "core.v1.integrations.gemini.dependency.GeminiAIProvider",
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
        self.assertEqual(self.journal.rows[0]["route"], "gemini")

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

    def test_inclusive_reasoning_does_not_spend_budget_twice(self):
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
