"""Budget the union of active stage intervals for opt-in benchmarks only."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.runtime.stage_time import (
    _usage,
    bind_stage_clock,
    finish_stage_clock,
    stage_clock,
    stage_remaining_ms,
)
from core.v1.services.agents.runtime.transitions import execute_step
from utils.v1.errors import ProviderUnavailableError


class BenchmarkTimeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.version = uuid4()
        self.system = uuid4()
        self.session = AsyncMock()
        self.start = datetime.now(UTC)
        self.rows = [
            self.row("context_clarification", 0, 15),
            self.row("context_package", 20, 28),
            self.row("requirement_baseline", 50, 260),
            self.row("requirement_baseline", 240, 300),
            self.row("context_chat", 340, 350, "chat-decision-v3"),
            self.row("context_chat", 365, 400, "chat-v2"),
            self.row("requirement_baseline", 460, 560),
        ]
        self.session.execute.return_value = self.rows

    def row(self, kind, start, end, prompt="draft", step=None):
        return (
            kind,
            prompt,
            self.start + timedelta(seconds=start),
            self.start + timedelta(seconds=end),
            step,
        )

    async def test_bound_answer_charges_reviewed_stage_even_after_advancing(self):
        step = "context.chat.decision.data_mapping_feasibility"
        rows = [
            self.row("data_mapping_feasibility", 0, 55),
            self.row("data_flow_design", 60, 90),
            self.row("context_chat", 70, 75, "chat-decision-v3", step),
        ]
        self.assertEqual(_usage(rows, "data_flow_design"), ("data_flow_design", 30))
        self.session.execute.return_value = rows
        with patch.object(
            agent_run_config, "AIAE_BENCHMARK_STAGE_SECONDS", {self.version: 60}
        ):
            async with stage_clock():
                with self.assertRaises(ProviderUnavailableError):
                    await bind_stage_clock(
                        self.session,
                        self.system,
                        self.version,
                        "context_chat",
                        "chat-decision-v3",
                        step,
                    )

    def test_retries_and_answer_checks_share_time_without_charging_waits(self):
        self.assertEqual(
            _usage(self.rows, "requirement_baseline"), ("requirement_baseline", 360)
        )
        self.assertEqual(
            _usage(self.rows, "context_chat"), ("requirement_baseline", 360)
        )
        self.assertEqual(_usage(self.rows, "context_package"), ("context_package", 8))

    async def test_other_versions_and_conversation_do_not_query_history(self):
        with patch.object(
            agent_run_config, "AIAE_BENCHMARK_STAGE_SECONDS", {self.version: 360}
        ):
            async with stage_clock():
                await bind_stage_clock(
                    self.session, self.system, uuid4(), "requirement_baseline", "draft"
                )
                await bind_stage_clock(
                    self.session, self.system, self.version, "context_chat", "ordinary"
                )
        self.session.execute.assert_not_awaited()

    async def test_spent_limit_blocks_admission_even_after_new_command(self):
        with patch.object(
            agent_run_config, "AIAE_BENCHMARK_STAGE_SECONDS", {self.version: 360}
        ):
            for kind in ("requirement_baseline", "context_chat"):
                async with stage_clock():
                    with self.assertRaises(ProviderUnavailableError) as caught:
                        await bind_stage_clock(
                            self.session,
                            self.system,
                            self.version,
                            kind,
                            "chat-decision-v3",
                        )
                    self.assertFalse(caught.exception.retryable_generation)
                    self.assertEqual(
                        caught.exception.error_code, "stage_recovery_budget_exhausted"
                    )

    async def test_native_timeout_cancels_waiter_and_leaves_external_stop_intact(self):
        finished = asyncio.Event()

        async def handler(values, step):
            await bind_stage_clock(
                self.session, self.system, self.version, "data_flow_design", "draft"
            )
            try:
                await asyncio.Future()
            finally:
                finished.set()

        with patch.object(
            agent_run_config, "AIAE_BENCHMARK_STAGE_SECONDS", {self.version: 0.05}
        ):
            with self.assertRaises(ProviderUnavailableError):
                async for _ in execute_step(
                    "data_flow_agent", handler, {}, None, None, 2
                ):
                    self.fail("No result may be published.")
            self.assertTrue(finished.is_set())
            with self.assertRaises(asyncio.CancelledError):
                async with stage_clock():
                    raise asyncio.CancelledError

    async def test_success_disarms_timeout_and_unrelated_errors_propagate(self):
        with patch.object(
            agent_run_config, "AIAE_BENCHMARK_STAGE_SECONDS", {self.version: 0.05}
        ):
            async with stage_clock():
                await bind_stage_clock(
                    self.session, self.system, self.version, "data_flow_design", "draft"
                )
                self.assertLessEqual(stage_remaining_ms(), 50)
                finish_stage_clock()
                self.assertIsNone(stage_remaining_ms())
                await asyncio.sleep(0.06)
            with self.assertRaisesRegex(TimeoutError, "unrelated"):
                async with stage_clock():
                    raise TimeoutError("unrelated")
