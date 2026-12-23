"""Record actual failed and successful requests without claiming business accuracy."""

import asyncio
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from core.v1.services.agents.runtime.concurrency import gather_ordered, run_independent
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    canonical_stage,
    workflow_slots,
)
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture
from utils.v1.errors import ProviderUnavailableError


class OrderedCallTests(unittest.IsolatedAsyncioTestCase):
    async def test_ready_work_uses_first_free_slot_without_crossing_limit(self):
        started = []
        unblock = asyncio.Event()

        async def job(index):
            started.append(index)
            if index == 0:
                await unblock.wait()
            if index == 1:
                await asyncio.sleep(0)
                self.assertEqual(started, [0, 1])
            if index == 2:
                unblock.set()
            return index

        jobs = (lambda i=i: job(i) for i in range(4))
        result = await asyncio.wait_for(run_independent(jobs, limit=2), 2)
        self.assertEqual(result, [0, 1, 2, 3])
        self.assertEqual(await run_independent([]), [])

    async def test_failed_batch_drains_active_work_and_skips_queued_calls(self):
        cleaned = asyncio.Event()

        async def running():
            try:
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        async def fail():
            raise RuntimeError("invalid group")

        queued = AsyncMock()
        with self.assertRaisesRegex(RuntimeError, "invalid group"):
            await run_independent([running, fail, queued], limit=2)
        self.assertTrue(cleaned.is_set())
        queued.assert_not_called()

    async def test_results_follow_input_order(self):
        ready = asyncio.Event()

        async def first():
            await ready.wait()
            return 1

        async def second():
            ready.set()
            return 2

        self.assertEqual(await gather_ordered([first(), second()]), [1, 2])
        self.assertEqual(await gather_ordered([]), [])

    async def test_cancelling_batch_waits_for_child_cleanup(self):
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def pending():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        batch = asyncio.create_task(gather_ordered([pending()]))
        await started.wait()
        batch.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await batch
        self.assertTrue(cleaned.is_set())

    async def test_failure_drains_siblings_before_propagating_original_error(self):
        started = asyncio.Event()
        cleaned = asyncio.Event()
        failure = RuntimeError("review failed")

        async def sibling():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        async def fail():
            await started.wait()
            raise failure

        with self.assertRaises(RuntimeError) as raised:
            await gather_ordered([sibling(), fail()])
        self.assertIs(raised.exception, failure)
        self.assertTrue(cleaned.is_set())


class ObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_identical_review_calls_share_work_only_while_pending(self):
        request = AIRequest("check", (), (), ReviewCoveragePatch, "test", "v1", "low")
        started, release = asyncio.Event(), asyncio.Event()

        async def generate(current):
            started.set()
            await release.wait()
            return _agent_result(
                ReviewCoveragePatch(corrections=[], missing_coverage=[]), "checked"
            )

        source = AsyncMock()
        source.generate.side_effect = generate
        provider = ObservedProvider(source, WorkflowObservations())
        calls = [
            asyncio.create_task(provider.generate(r))
            for r in (
                request,
                request,
                request,
                replace(request, recovery_task="TASK-002"),
                replace(request, system_instruction="different"),
            )
        ]
        await asyncio.wait_for(started.wait(), 2)
        calls[0].cancel()
        with self.assertRaises(asyncio.CancelledError):
            await calls[0]
        release.set()
        results = await asyncio.gather(*calls[1:])
        self.assertEqual(source.generate.await_count, 3)
        self.assertEqual(len(provider.journal.rows), 3)
        self.assertEqual(sum(r.input_token_count for r in results), 36)
        self.assertEqual(sum(r.output_token_count for r in results), 24)
        self.assertIsNot(results[0].output, results[1].output)
        await provider.generate(request)
        self.assertEqual(source.generate.await_count, 4)

    async def test_review_failure_is_released_for_retry(self):
        request = AIRequest("check", (), (), ReviewCoveragePatch, "test", "v1", "low")
        source = AsyncMock()
        source.generate.side_effect = [
            ProviderUnavailableError("provider_timeout"),
            _agent_result(
                ReviewCoveragePatch(corrections=[], missing_coverage=[]), "ok"
            ),
        ]
        provider = ObservedProvider(source, WorkflowObservations())
        errors = await asyncio.gather(
            provider.generate(request),
            provider.generate(request),
            return_exceptions=True,
        )
        self.assertTrue(all(isinstance(e, ProviderUnavailableError) for e in errors))
        await provider.generate(request)
        self.assertEqual(source.generate.await_count, 2)

    async def test_project_lanes_share_capacity_and_release_it_on_cancellation(self):
        started = asyncio.Event()
        hold = asyncio.Event()

        async def generate(request):
            started.set()
            await hold.wait()
            return _agent_result(architecture(), "ok")

        call = AsyncMock(side_effect=generate)
        first, second = [
            ObservedProvider(SimpleNamespace(generate=call), WorkflowObservations())
            for _ in range(2)
        ]
        request = AIRequest("call", (), (), ArchitectureDesign, "test", "v1", "low")
        with workflow_slots.set(asyncio.Semaphore(1)):
            running = asyncio.create_task(first.generate(request))
            await asyncio.wait_for(started.wait(), 2)
            pending = asyncio.create_task(second.generate(request))
            await asyncio.sleep(0)
            self.assertEqual(call.await_count, 1)
            running.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await running
            hold.set()
            await asyncio.wait_for(pending, 2)
        self.assertEqual(call.await_count, 2)
        self.assertIsNone(workflow_slots.get())

    async def test_shared_limit_shrinks_on_throttle_and_recovers_without_replay(self):
        from unittest.mock import patch

        from config.v1.metiq_config import gemini_config

        source = AsyncMock()
        request = AIRequest("call", (), (), ArchitectureDesign, "test", "v1", "low")
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            provider = ObservedProvider(source, WorkflowObservations())
        started = asyncio.Event()
        release = asyncio.Event()
        active = peak = 0

        async def call(request):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == 2:
                started.set()
            try:
                await release.wait()
                if request.system_instruction == "throttle":
                    raise ProviderUnavailableError("provider_rate_limit")
                return _agent_result(architecture(), "ok")
            finally:
                active -= 1

        source.generate.side_effect = call
        tasks = [
            asyncio.create_task(
                provider.generate(replace(request, system_instruction=text))
            )
            for text in ("throttle", "b", "c", "d")
        ]
        await asyncio.wait_for(started.wait(), 2)
        tasks[-1].cancel()
        release.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        self.assertIsInstance(results[0], ProviderUnavailableError)
        self.assertIsInstance(results[-1], asyncio.CancelledError)
        self.assertEqual(peak, 2)
        self.assertEqual(len(provider.journal.rows), 3)
        self.assertEqual(provider.journal.rows[-1]["concurrency_limit"], 1)
        for i in range(5):
            await provider.generate(replace(request, system_instruction=str(i)))
        self.assertEqual(provider.journal.rows[-1]["concurrency_limit"], 2)
        self.assertEqual(source.generate.await_count, 8)

    def test_token_charge_does_not_double_count_cached_input(self):
        from unittest.mock import patch

        from config.v1.metiq_config import TokenRates, gemini_config
        from core.v1.services.telemetry.metrics import _token_cost

        usage = dict(
            input_tokens=100,
            cached_input_tokens=50,
            output_tokens=10,
            requests=1,
            input_tokens_reports=1,
            cached_input_tokens_reports=1,
            output_tokens_reports=1,
        )
        with patch.dict(
            gemini_config.AIAE_TOKEN_RATES_USD_PER_MILLION,
            {"sample": TokenRates(input=2, cached_input=1, output=5)},
        ):
            self.assertAlmostEqual(_token_cost("sample", usage), 0.0002)
            self.assertIsNone(
                _token_cost("sample", dict(usage, cached_input_tokens_reports=0))
            )
            self.assertIsNone(_token_cost("unpriced", usage))

    def test_repeated_build_inputs_stop_only_the_stalled_task_after_resume(self):
        history = [{"recovery_scope": "build_agent/TASK-001", "input_hash": "same"}] * 4
        journal = WorkflowObservations(history)
        with self.assertRaises(ProviderUnavailableError):
            journal.admit_request("build_agent/TASK-001", "same", False)
        journal.admit_request("build_agent/TASK-002", "same", False)
        journal.admit_request("build_agent/TASK-001", "changed", True)

    async def test_generation_and_review_share_recovery_budget_after_worker_resume(
        self,
    ):
        from unittest.mock import patch

        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "a")
        initial = WorkflowObservations()
        provider = ObservedProvider(source, initial)
        draft = AIRequest("draft", (), (), ArchitectureDesign, "model", "v1", "low")
        review = replace(draft, system_instruction="review")

        with patch("core.v1.services.telemetry.observations._STAGE_RECOVERY_LIMIT", 2):
            await provider.generate(draft)
            await provider.generate(draft)  # Replayed exact request.
            resumed = ObservedProvider(source, WorkflowObservations(initial.rows))
            await resumed.generate(replace(review, recovery=True))
            with self.assertRaises(ProviderUnavailableError) as stopped:
                await resumed.generate(replace(draft, recovery=True))
            self.assertEqual(
                stopped.exception.error_code, "stage_recovery_budget_exhausted"
            )
            self.assertFalse(stopped.exception.retryable_generation)
            # A separately scoped, unseen first attempt can still proceed.
            await resumed.generate(replace(draft, system_instruction="different task"))
        self.assertEqual(source.generate.await_count, 4)

    async def test_rejected_text_is_saved_under_the_scoped_evidence_prefix_only(self):
        source = AsyncMock()
        failure = StructuredResponseError(
            ArchitectureDesign, "json", "Invalid JSON", raw="sensitive rejected text"
        )
        source.generate.side_effect = failure
        journal = WorkflowObservations()
        storage = AsyncMock()
        prefix = f"evidence/{uuid4()}/{uuid4()}/invalid-responses/{uuid4()}"
        journal.failure_evidence = (storage, prefix)
        request = AIRequest(
            "instruction", (), (), ArchitectureDesign, "model", "v1", "low"
        )
        for unavailable in (False, True):
            storage.save.side_effect = OSError("unavailable") if unavailable else None
            with self.assertRaises(StructuredResponseError) as raised:
                await ObservedProvider(source, journal).generate(request)
            row = journal.rows[-1]
            self.assertIs(raised.exception, failure)
            self.assertNotIn("sensitive rejected text", str(row))
            self.assertEqual(
                row["response_retention"],
                "unavailable" if unavailable else "restricted_evidence",
            )
            capture = storage.save.await_args.kwargs
            self.assertEqual(capture["object_key"], f"{prefix}/{row['id']}.json")
            self.assertEqual(
                await capture["content"].read(128), b"sensitive rejected text"
            )

    async def test_persist_checks_existing_observations_in_one_query(self):
        journal = WorkflowObservations()
        now = datetime.now(UTC).isoformat()
        existing_id, new_id = uuid4(), uuid4()
        journal.rows = [
            {
                "id": str(identity),
                "stage": "build",
                "step": "test",
                "status": "completed",
                "latency_ms": 1,
                "started_at": now,
                "completed_at": now,
            }
            for identity in (existing_id, new_id, new_id)
        ]
        session = SimpleNamespace(
            scalars=AsyncMock(return_value=[existing_id]),
            add=Mock(),
            commit=AsyncMock(),
        )
        await journal.persist(session, uuid4(), uuid4(), uuid4())
        session.scalars.assert_awaited_once()
        session.add.assert_called_once()
        self.assertEqual(session.add.call_args.args[0].id, new_id)

    async def test_failures_and_retries_are_preserved_with_latency_and_null_accuracy(
        self,
    ):
        source = AsyncMock()
        source.generate.side_effect = [
            RuntimeError("not persisted"),
            replace(
                _agent_result(architecture(), "a"),
                cached_input_token_count=7,
                explicit_cache_used=True,
            ),
        ]
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        request = AIRequest(
            system_instruction="private prompt",
            messages=(),
            sources=(),
            response_schema=ArchitectureDesign,
            model="evaluation",
            prompt_version="arch-v1",
            thinking_level="low",
        )
        with self.assertRaises(RuntimeError):
            await provider.generate(request)
        await provider.generate(request)
        self.assertEqual([r["attempt"] for r in journal.rows], [1, 2])
        self.assertEqual([r["status"] for r in journal.rows], ["failed", "completed"])
        self.assertTrue(
            all(r["latency_ms"] >= 0 and r["accuracy"] is None for r in journal.rows)
        )
        self.assertEqual(journal.rows[1]["cached_input_tokens"], 7)
        self.assertTrue(journal.rows[1]["explicit_cache_used"])
        self.assertNotIn("private prompt", str(journal.rows))
        self.assertNotIn("not persisted", str(journal.rows))
        self.assertEqual(canonical_stage("architecture_agent"), "solution_design")
        self.assertEqual(canonical_stage("data_model_agent"), "data_design")
