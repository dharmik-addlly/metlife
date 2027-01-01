"""Record actual failed and successful requests without claiming business accuracy."""

import asyncio
import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.runtime.concurrency import gather_ordered, run_independent
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    defer_preparation,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import ModelSlots
from core.v1.services.agents.runtime.quality_review_models import (
    IndexedReview,
    ReviewCoveragePatch,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.agents.runtime.transitions import Step, current_step
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    canonical_stage,
    record_build_reuse,
    record_mapping_validation,
    record_preparation_reuse,
    record_review_reuse,
    workflow_slots,
)
from model.database.v1 import Execution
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
    async def test_fallback_cost_and_planning_preparation_attribution(self):
        source = AISource(
            uuid4(),
            "flow",
            "data_flow_design",
            "application/json",
            "private π",
            scope_fallback="flow_scope",
        )
        request = AIRequest(
            "Review", (), (source,), ArchitectureDesign, "test", "v1", "low"
        )
        client = AsyncMock()
        client.generate.return_value = _agent_result(architecture(), "ok")
        journal = WorkflowObservations()
        with (
            current_step.set(Step(None, "data_sources_agent", lambda _: None, None)),
            preparation_scope.set("prepare_planning_outcomes"),
        ):
            await ObservedProvider(client, journal).generate(request)
        row = journal.rows[-1]
        self.assertEqual(row["execution_stage"], "data_design")
        self.assertEqual(row["consuming_stage"], "planning")
        self.assertEqual(
            row["evidence_fallbacks"],
            [{"reason": "flow_scope", "bytes": len(source.content.encode())}],
        )
        self.assertNotIn(source.content, json.dumps(row))

    def test_stalled_opening_learns_a_lower_bound_only_for_comparable_work(self):
        request = AIRequest("Draft", (), (), ArchitectureDesign, "test", "v1", "low")
        journal = WorkflowObservations()
        row = dict(
            stage="generation",
            step="ArchitectureDesign",
            model="test",
            thinking_level="low",
            source_bytes=1000,
            message_bytes=0,
            instruction_bytes=5,
            prompt_version="v1",
            route="local",
        )
        stall = dict(
            row,
            id="stall",
            kind="model_request",
            status="failed",
            error_code="provider_timeout",
            timeout_origin="first_frame",
            latency_ms=120100,
            first_response_limit_ms=120000,
        )
        journal._record_timing(stall)
        for fields in (
            {"model": "new"},
            {"thinking_level": "high"},
            {"source_bytes": 50000},
            {"prompt_version": "v2"},
            {"route": "alternate"},
        ):
            other = row | fields
            journal.deadline(request, other)
            self.assertNotIn("expected_first_frame_ms", other)
        retry = row.copy()
        journal.deadline(replace(request, timeout_seconds=300), retry)
        self.assertGreater(retry["expected_first_frame_ms"], 120000)
        self.assertLessEqual(retry["expected_first_frame_ms"], 300000)
        shorter = row.copy()
        journal.deadline(replace(request, timeout_seconds=45), shorter)
        self.assertLessEqual(shorter.get("expected_first_frame_ms", 0), 45000)
        for i in range(5):
            journal._record_timing(
                dict(
                    row,
                    kind="model_request",
                    id=str(i),
                    status="completed",
                    first_frame_ms=4000,
                    latency_ms=9000,
                )
            )
        journal._record_timing(
            dict(
                row,
                kind="model_request",
                id="missing-size",
                status="completed",
                message_bytes=None,
                first_frame_ms=100000,
                latency_ms=120000,
            )
        )
        journal.deadline(request, row)
        self.assertEqual(row["expected_first_frame_ms"], 5000)

    def test_slow_stream_and_slow_opening_are_independent(self):
        request = AIRequest("Draft", (), (), ArchitectureDesign, "test", "v1", "low")
        row = dict(
            stage="generation",
            step="ArchitectureDesign",
            model="test",
            thinking_level="low",
            source_bytes=12,
            message_bytes=0,
            instruction_bytes=5,
        )
        journal = WorkflowObservations()
        journal._record_timing(
            dict(
                row,
                kind="model_request",
                id="stall",
                status="failed",
                error_code="provider_timeout",
                timeout_origin="idle",
                latency_ms=150000,
                idle_limit_ms=90000,
            )
        )
        journal.deadline(request, row)
        self.assertGreater(row["expected_frame_gap_ms"], 90000)
        self.assertNotIn("expected_first_frame_ms", row)
        journal._record_timing(
            dict(
                row,
                kind="model_request",
                id="opening",
                status="failed",
                error_code="provider_timeout",
                timeout_origin="first_frame",
                latency_ms=120000,
                first_response_limit_ms=120000,
            )
        )
        row.pop("expected_frame_gap_ms")
        journal.deadline(request, row)
        self.assertGreater(row["expected_frame_gap_ms"], 90000)
        self.assertGreater(row["expected_first_frame_ms"], 120000)

    def test_large_story_does_not_inherit_shorter_peer_opening_limit(self):
        journal = WorkflowObservations()
        request = AIRequest("Draft", (), (), ArchitectureDesign, "test", "v1", "low")
        row = dict(
            kind="model_request",
            stage="requirements",
            step="RequirementOutput",
            model="test",
            status="completed",
            thinking_level="low",
            source_bytes=20784,
            message_bytes=12723,
            instruction_bytes=6000,
        )
        for i in range(5):
            journal._record_timing(
                dict(
                    row,
                    id=str(i),
                    source_bytes=12000,
                    latency_ms=20000,
                    first_frame_ms=10000,
                )
            )
        journal.deadline(request, row)
        self.assertNotIn("expected_first_frame_ms", row)
        other = row | {"step": "NewResponseType"}
        for i in range(5):
            journal._record_timing(
                dict(
                    other,
                    id=f"other-{i}",
                    source_bytes=12000,
                    message_bytes=21507,
                    latency_ms=20000,
                    first_frame_ms=10000,
                )
            )
        journal.deadline(request, other)
        self.assertNotIn("expected_first_frame_ms", other)
        for i in range(5):
            journal._record_timing(
                dict(row, id=f"large-{i}", latency_ms=50000, first_frame_ms=32000)
            )
        journal.deadline(request, row)
        self.assertEqual(row["expected_first_frame_ms"], 40000)

    async def test_exact_schema_retry_uses_safe_feedback_once_across_worker_resume(
        self,
    ):
        request = AIRequest("check", (), (), ReviewCoveragePatch, "test", "v1", "low")
        with self.assertRaises(StructuredResponseError) as bad:
            parse_response(
                '{"corrections":"private draft","missing_coverage":[]}',
                ReviewCoveragePatch,
            )
        source = AsyncMock()
        ok = _agent_result(
            ReviewCoveragePatch(corrections=[], missing_coverage=[]), "valid"
        )
        source.generate.side_effect = [bad.exception, ok, ok, ok, ok]
        journal = WorkflowObservations()
        with self.assertRaises(StructuredResponseError):
            await ObservedProvider(source, journal).generate(request)
        self.assertEqual(source.generate.await_count, 1)
        resumed = WorkflowObservations(journal.rows)
        provider = ObservedProvider(source, resumed)
        await provider.generate(replace(request, recovery_task="other"))
        await provider.generate(replace(request, system_instruction="different input"))
        await provider.generate(request)
        await provider.generate(request)
        sent = [call.args[0] for call in source.generate.await_args_list]
        self.assertEqual([len(r.messages) for r in sent], [0, 0, 0, 1, 0])
        self.assertIn("corrections", sent[3].messages[-1].text)
        self.assertIn("list_type", sent[3].messages[-1].text)
        self.assertIn('"expected":"array"', sent[3].messages[-1].text)
        self.assertNotIn("private draft", str(sent[3].messages))
        self.assertTrue(sent[3].recovery)
        row = resumed.rows[2]
        self.assertEqual(row["input_hash"], journal.rows[0]["input_hash"])
        self.assertNotEqual(row["retry_input_hash"], row["input_hash"])

    async def test_resumed_feedback_cannot_cross_schema_or_bypass_retry_limits(self):
        provider = AsyncMock()
        request = AIRequest("review", (), (), ReviewCoveragePatch, "test", "v1", "low")
        with self.assertRaises(StructuredResponseError) as caught:
            parse_response(
                '{"corrections":[],"missing_coverage":[],"secret-field":"private"}',
                ReviewCoveragePatch,
            )
        provider.generate.side_effect = caught.exception
        journal = WorkflowObservations()
        with patch.object(agent_run_config, "AIAE_IDENTICAL_DEFECT_LIMIT", 2):
            for _ in range(2):
                with self.assertRaises(StructuredResponseError):
                    await ObservedProvider(provider, journal).generate(request)
            retry = provider.generate.await_args.args[0]
            self.assertNotIn("secret-field", str(retry.messages))
            self.assertNotIn("private", str(retry.messages))
            self.assertIn("extra_forbidden", str(retry.messages))
            with self.assertRaisesRegex(ProviderUnavailableError, "identical defects"):
                await ObservedProvider(
                    provider, WorkflowObservations(journal.rows)
                ).generate(request)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_validation_feedback_stays_in_its_own_stage(self):
        nodes = (
            "clarification_agent",
            "context_package_agent",
            "requirements_agent",
            "data_sources_agent",
            "data_mapping_agent",
            "data_flow_agent",
            "data_model_agent",
            "architecture_agent",
            "test_cases_agent",
            "prototype_agent",
            "synthetic_data_agent",
            "planning_agent",
            "build_agent",
            "final_tests_agent",
            "handover_agent",
        )
        request = AIRequest("review", (), (), ReviewCoveragePatch, "test", "v1", "low")
        journal = WorkflowObservations()
        source = AsyncMock()
        observed = ObservedProvider(source, journal)
        source.generate.side_effect = StructuredResponseError(
            ReviewCoveragePatch, "json", "Bad JSON", raw="private draft"
        )
        for node in nodes:
            with (
                current_step.set(Step(None, node, lambda _: None, None)),
                self.assertRaises(StructuredResponseError),
            ):
                await observed.generate(request)
            self.assertFalse(source.generate.await_args.args[0].messages)
        source.generate.side_effect = None
        source.generate.return_value = _agent_result(
            ReviewCoveragePatch(corrections=[], missing_coverage=[]), "ok"
        )
        resumed = ObservedProvider(source, WorkflowObservations(journal.rows))
        for node in nodes:
            with current_step.set(Step(None, node, lambda _: None, None)):
                await resumed.generate(request)
            messages = source.generate.await_args.args[0].messages
            self.assertEqual(len(messages), 1)
            self.assertIn("invalid JSON", messages[0].text)
            self.assertNotIn("private draft", messages[0].text)
        self.assertEqual(source.generate.await_count, len(nodes) * 2)

    async def test_repeated_defect_stops_only_identical_recovery_on_resume(self):
        request = AIRequest("check", (), (), IndexedReview, "test", "v1", "low")
        review = IndexedReview(
            gaps=[
                dict(
                    status="missing",
                    issue="Missing owner",
                    location="/requirements/0",
                    evidence="CHECK_1",
                    correction="Assign an owner",
                    severity="material",
                    confidence="high",
                )
            ],
            matches=[dict(evidence="CHECK_2", ref="P0")],
            decision_checks=[],
        )
        source = AsyncMock()
        source.generate.return_value = _agent_result(review, "review")
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        await provider.generate(request)
        review.gaps[0].issue = "Owner is absent"
        review.gaps[0].correction = "Identify the responsible role"
        await provider.generate(replace(request, recovery=True))
        self.assertEqual(journal.rows[-1]["review_items"], 2)
        self.assertEqual(journal.rows[-1]["covered_items"], 1)
        self.assertNotIn("Missing owner", json.dumps(journal.rows))
        self.assertNotIn("Owner is absent", json.dumps(journal.rows))
        resumed = ObservedProvider(source, WorkflowObservations(journal.rows))
        with self.assertRaisesRegex(ProviderUnavailableError, "identical defects"):
            await resumed.generate(replace(request, recovery=True))
        self.assertEqual(source.generate.await_count, 2)
        await resumed.generate(
            replace(request, system_instruction="Changed candidate", recovery=True)
        )
        self.assertEqual(source.generate.await_count, 3)

    def test_reuse_is_recorded_without_a_provider_call_or_token_charge(self):
        events = []
        journal = WorkflowObservations()
        with current_step.set(Step(None, "requirements_agent", events.append, None)):
            record_preparation_reuse("requirements")
        journal.progress(events[0])
        journal.progress(events[0])
        self.assertEqual(len(journal.rows), 1)
        self.assertEqual(journal.rows[0]["kind"], "reuse")
        self.assertEqual(journal.tokens, 0)
        self.assertEqual(canonical_stage("prepare_context"), "context")

    def test_build_reuse_counts_actual_skips_and_deduplicates_stream_replay(self):
        events, journal = [], WorkflowObservations()
        with current_step.set(Step(None, "build_agent", events.append, None)):
            record_build_reuse("verification_group")
            record_build_reuse("developer_checks", test_execution=True)
        for event in events * 2:
            journal.progress(event)
        self.assertEqual(
            [r["kind"] for r in journal.rows],
            [
                "model_dispatch_reused",
                "test_execution_reused",
            ],
        )
        self.assertEqual(journal.tokens, 0)

    def test_mapping_validation_records_only_rule_codes_without_charging_tokens(self):
        events, journal = [], WorkflowObservations()
        with current_step.set(Step(None, "data_mapping_agent", events.append, None)):
            record_mapping_validation(
                frozenset({"unavailable_binding", "mapping_owner"})
            )
        journal.progress(events[0])
        row = journal.rows[0]
        self.assertEqual(row["kind"], "local_validation")
        self.assertEqual(
            row["validation_rules"], ["mapping_owner", "unavailable_binding"]
        )
        self.assertEqual(journal.tokens, 0)

    def test_review_cache_recheck_is_distinct_from_prompt_cache_usage(self):
        events, journal = [], WorkflowObservations()
        with current_step.set(Step(None, "requirements_agent", events.append, None)):
            record_review_reuse(equivalent=False)
            record_review_reuse(equivalent=True)
        for event in events * 2:
            journal.progress(event)
        self.assertEqual(
            [r["step"] for r in journal.rows], ["exact_review", "equivalent_review"]
        )
        self.assertTrue(all(r["kind"] == "model_dispatch_reused" for r in journal.rows))
        self.assertEqual(journal.tokens, 0)

    async def test_worker_drains_only_admitted_calls_and_records_their_usage(self):
        started, release = asyncio.Event(), asyncio.Event()
        pending = PendingPreparations()
        journal = WorkflowObservations()
        request = AIRequest("Review", (), (), ArchitectureDesign, "test", "v1", "low")

        async def generate(request):
            started.set()
            await release.wait()
            return _agent_result(architecture(), "ok")

        source = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        provider = ObservedProvider(source, journal)

        async def prepare():
            with preparation_scope.set("prepare_build_contract"):
                await provider.generate(request)
                await provider.generate(request)

        with pending_preparations.set(pending):
            task = asyncio.create_task(prepare(), name="prepare_build_contract")
            await asyncio.wait_for(started.wait(), 2)
            self.assertTrue(defer_preparation(task))
            release.set()
            await journal.drain(pending, completed=True)
        self.assertEqual(
            [r["kind"] for r in journal.rows], ["model_request", "preparation_drain"]
        )
        self.assertEqual(journal.rows[1]["active_at_start"], 1)
        self.assertEqual(journal.rows[1]["mode"], "join")
        self.assertNotIn("input_tokens", journal.rows[1])
        self.assertTrue(task.cancelled())
        self.assertEqual(source.generate.await_count, 1)
        self.assertEqual(len(pending.events), 1)
        self.assertIs(pending.events[0]["observation"], journal.rows[0])
        self.assertEqual(journal.rows[0]["status"], "completed")
        self.assertTrue(journal.rows[0]["background"])
        self.assertGreater(journal.tokens, 0)

    async def test_failed_workflow_cancels_preparation_and_waits_for_cleanup(self):
        started = asyncio.Event()
        cleaned = asyncio.Event()

        async def prepare():
            try:
                started.set()
                await asyncio.Future()
            finally:
                await asyncio.sleep(0)
                cleaned.set()

        pending = PendingPreparations()
        with pending_preparations.set(pending):
            task = asyncio.create_task(prepare(), name="prepare_planning_tasks")
            await started.wait()
            self.assertTrue(defer_preparation(task))
            journal = WorkflowObservations()
            await journal.drain(pending, completed=False)
            await journal.drain(pending, completed=False)
        self.assertEqual(len(journal.rows), 1)
        self.assertEqual(journal.rows[0]["mode"], "cancel")
        self.assertEqual(journal.tokens, 0)
        self.assertTrue(cleaned.is_set())

    async def test_file_lookups_do_not_shorten_diagnosis_after_timeout(self):
        from core.v1.services.agents.runtime.contracts import AIMessage
        from core.v1.services.build.schemas import BuildDiagnosis
        from core.v1.services.build.source_evidence import _evidence_schema

        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "ok")
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        request = AIRequest(
            "Diagnose",
            (),
            (),
            _evidence_schema(BuildDiagnosis),
            "test",
            "v1",
            "medium",
            timeout_seconds=180,
        )

        def turn(i, count):
            return replace(
                request,
                messages=tuple(
                    AIMessage("user", f"read {i} {n}") for n in range(count)
                ),
            )

        for i in range(6):
            await provider.generate(turn(i, 1))
            journal.rows[-1]["latency_ms"] = 7000
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 30)
        for i in range(5):
            await provider.generate(turn(i, 2))
            journal.rows[-1]["latency_ms"] = 40000
        source.generate.side_effect = ProviderUnavailableError("provider_timeout")
        with self.assertRaises(ProviderUnavailableError):
            await provider.generate(turn(5, 2))
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 50)
        source.generate.side_effect = None
        await provider.generate(turn(6, 1))
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 30)
        await provider.generate(turn(6, 2))
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 180)
        # A single quick recovery must not reinstate the expired estimate.
        journal.rows[-1]["latency_ms"] = 24000
        for i in range(7, 11):
            await provider.generate(turn(i, 2))
            self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 180)
            journal.rows[-1]["latency_ms"] = 48000
        await provider.generate(turn(11, 2))
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 60)

    async def test_fast_outcome_reviews_do_not_shorten_full_source_reviews(self):
        from core.v1.services.agents.runtime.contracts import AIMessage
        from model.api.v1.code_change import CodeReviewAssessment

        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "ok")
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        request = AIRequest(
            "Check one outcome",
            (),
            (),
            CodeReviewAssessment,
            "test",
            "v1",
            "medium",
            timeout_seconds=200,
        )
        for i in range(5):
            await provider.generate(
                replace(request, messages=(AIMessage("user", f"case {i}"),))
            )
            journal.rows[-1]["latency_ms"] = 24000
        await provider.generate(replace(request, system_instruction="Check all source"))
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 200)
        await provider.generate(request)
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 30)

    async def test_flow_reviews_do_not_inherit_mapping_or_other_review_deadlines(self):
        from core.v1.services.agents.runtime.contracts import AIMessage
        from core.v1.services.agents.runtime.quality_review_models import (
            ArtifactQualityReview,
        )

        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "ok")
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        request = AIRequest(
            "permission",
            (),
            (),
            ArtifactQualityReview,
            "test",
            "v1",
            "medium",
            timeout_seconds=240,
        )
        node = "core.v1.services.telemetry.observations._active_node"
        with patch(node, return_value="data_mapping"):
            for i in range(5):
                await provider.generate(
                    replace(request, messages=(AIMessage("user", f"case {i}"),))
                )
                journal.rows[-1]["latency_ms"] = 32000
            await provider.generate(request)
            self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 40)
            for other in (
                replace(request, system_instruction="validation"),
                replace(request, prompt_version="v2"),
            ):
                await provider.generate(other)
                self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 240)
        with patch(node, return_value="data_flow"):
            await provider.generate(request)
        self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], 240)

    @patch(
        "core.v1.services.telemetry.observations.gemini_config.GEMINI_REQUEST_TIMEOUT_SECONDS",
        600,
    )
    async def test_adaptive_timeout_uses_only_comparable_completed_requests(self):
        request = AIRequest("draft", (), (), ArchitectureDesign, "custom", "v1", "low")
        sample = {
            "kind": "model_request",
            "status": "completed",
            "stage": "generation",
            "step": "ArchitectureDesign",
            "model": request.model,
            "thinking_level": "low",
            "instruction_bytes": 5,
        }
        rows = [
            dict(sample, id=str(uuid4()), latency_ms=seconds * 1000)
            for seconds in (10, 20, 30, 40, 80)
        ]
        rows.append(dict(sample, id=str(uuid4()), latency_ms=500000, model="other"))
        rows.append(dict(sample, id=str(uuid4()), latency_ms=1, provider="saved-draft"))
        session = AsyncMock()
        session.scalars.return_value = Mock()
        session.scalars.return_value.all.return_value = [
            json.dumps(row) for row in reversed(rows)
        ]
        journal = WorkflowObservations()
        await journal.load_timings(session, uuid4(), uuid4())
        self.assertEqual(journal.rows, [])
        self.assertEqual(journal.tokens, 0)
        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "ok")
        provider = ObservedProvider(source, journal)
        for call, expected in (
            (replace(request, model="unknown"), 600),
            (replace(request, thinking_level="high"), 600),
            (replace(request, system_instruction="much larger context"), 600),
            (replace(request, timeout_seconds=17), 17),
            (request, 100),
        ):
            await provider.generate(call)
            hard = call.timeout_seconds or 600
            self.assertEqual(source.generate.await_args.args[0].timeout_seconds, hard)
            self.assertEqual(journal.rows[-1]["timeout_seconds"], hard)
            self.assertEqual(journal.rows[-1]["soft_timeout_seconds"], expected)

        source.generate.side_effect = [
            ProviderUnavailableError("provider_timeout"),
            source.generate.return_value,
        ]
        with self.assertRaises(ProviderUnavailableError):
            await provider.generate(replace(request, system_instruction="retry"))
        await provider.generate(
            replace(request, system_instruction="retry", recovery=True)
        )
        recovered = source.generate.await_args.args[0].timeout_seconds
        self.assertGreater(recovered, 590)
        self.assertLessEqual(recovered, 600)

    @patch(
        "core.v1.services.telemetry.observations.gemini_config.GEMINI_REQUEST_TIMEOUT_SECONDS",
        240,
    )
    def test_parallel_qa_uses_slow_tail_and_respects_explicit_deadline(self):
        journal = WorkflowObservations()
        request = AIRequest(
            "Write tests",
            (),
            (),
            ArchitectureDesign,
            "model",
            "v1",
            "low",
            recovery_task="TASK-001/qa-0123456789abcdef",
        )
        row = dict(
            kind="model_request",
            stage="build",
            step="VerificationSuite",
            model=request.model,
            status="completed",
            thinking_level="low",
            source_bytes=100,
            message_bytes=10,
            instruction_bytes=11,
        )
        for i in range(19):
            journal._record_timing(dict(row, id=str(i), latency_ms=44000))
        self.assertEqual(journal.deadline(request, row), 77)
        self.assertNotIn("median_fits_stage", row)
        benchmark = dict(row, stage_remaining_ms=35000)
        self.assertEqual(journal.deadline(request, benchmark), 77)
        self.assertEqual(benchmark["matched_requests"], 19)
        self.assertEqual(benchmark["median_request_ms"], 44000)
        self.assertFalse(benchmark["median_fits_stage"])
        journal._record_timing(dict(row, id="slow", latency_ms=67000))
        self.assertEqual(journal.deadline(request, row), 84)
        self.assertEqual(
            journal.deadline(replace(request, timeout_seconds=35), row), 35
        )
        self.assertEqual(
            journal.deadline(replace(request, recovery_task=None), row), 55
        )

    async def test_recovered_history_keeps_overlapping_timeout_last(self):
        request = AIRequest(
            "Repair",
            (),
            (),
            ArchitectureDesign,
            "custom",
            "v1",
            "low",
            timeout_seconds=180,
        )
        rows = [
            dict(
                id=str(uuid4()),
                kind="model_request",
                status="completed",
                step="ArchitectureDesign",
                stage="generation",
                model=request.model,
                thinking_level="low",
                instruction_bytes=6,
                latency_ms=5000,
            )
            for _ in range(6)
        ]
        rows.append(
            dict(
                rows[-1],
                id=str(uuid4()),
                status="failed",
                error_code="provider_timeout",
                latency_ms=30000,
            )
        )
        journal = WorkflowObservations(rows)
        session = AsyncMock()
        session.scalars.return_value = Mock()
        # The durable query is capped. Its newest record is also the last
        # recovery event, while the older fast samples appear only in recovery.
        session.scalars.return_value.all.return_value = [json.dumps(rows[-1])]
        await journal.load_timings(session, uuid4(), uuid4())
        source = AsyncMock()
        source.generate.return_value = _agent_result(architecture(), "ok")
        await ObservedProvider(source, journal).generate(request)
        self.assertEqual(journal.rows[-1]["timeout_seconds"], 180)

    async def test_independent_generation_retries_only_interrupted_member(self):
        source = AsyncMock()
        request = AIRequest("peer", (), (), ArchitectureDesign, "test", "v1", "low")
        started, recovered = asyncio.Event(), asyncio.Event()

        async def send(current):
            if current.system_instruction == "peer":
                started.set()
                await recovered.wait()
            elif current.recovery:
                recovered.set()
            else:
                await started.wait()
                raise ProviderUnavailableError("provider_unavailable")
            return _agent_result(architecture(), "ok")

        source.generate.side_effect = send
        provider = ObservedProvider(source, WorkflowObservations())
        with patch(
            "core.v1.services.agents.runtime.model_work.uniform", return_value=0
        ):
            results = await asyncio.wait_for(
                asyncio.gather(
                    provider.generate(request),
                    provider.generate(request),
                    provider.generate(
                        replace(request, system_instruction="interrupted")
                    ),
                ),
                2,
            )
        self.assertEqual(source.generate.await_count, 3)
        self.assertIsNot(results[0].output, results[1].output)
        self.assertEqual(sum(r.input_token_count for r in results), 24)
        rows = provider.journal.rows
        self.assertEqual(sum(r["repeated_input"] for r in rows), 1)
        self.assertEqual([r["status"] for r in rows].count("failed"), 1)
        self.assertTrue(rows[-1]["recovery"])

    async def test_last_interrupted_call_retries_without_replaying_finished_peer(self):
        for code in ("provider_unavailable", "provider_timeout"):
            with self.subTest(code=code):
                request = AIRequest(
                    "slow", (), (), ArchitectureDesign, "test", "v1", "low"
                )
                started, release = asyncio.Event(), asyncio.Event()
                source = AsyncMock()
                provider = ObservedProvider(source, WorkflowObservations())

                async def send(current, started=started, release=release, code=code):
                    if current.system_instruction == "slow" and not current.recovery:
                        started.set()
                        await release.wait()
                        raise ProviderUnavailableError(code)
                    return _agent_result(architecture(), "ok")

                source.generate.side_effect = send
                with patch(
                    "core.v1.services.agents.runtime.model_work.uniform", return_value=0
                ):
                    last = asyncio.create_task(provider.generate(request))
                    await asyncio.wait_for(started.wait(), 2)
                    await provider.generate(replace(request, system_instruction="fast"))
                    release.set()
                    await asyncio.wait_for(last, 2)
                self.assertEqual(
                    [
                        (c.args[0].system_instruction, c.args[0].recovery)
                        for c in source.generate.await_args_list
                    ],
                    [("slow", False), ("fast", False), ("slow", True)],
                )
                self.assertEqual(len(provider.journal.rows), 3)
                self.assertEqual(provider.journal.recovery_calls["generation"], 1)
                # A completed batch cannot sponsor a later, standalone request.
                source.generate.side_effect = ProviderUnavailableError(code)
                with self.assertRaises(ProviderUnavailableError):
                    await provider.generate(
                        replace(request, system_instruction="later")
                    )
                self.assertEqual(source.generate.await_count, 4)

    async def test_repaired_review_batch_retries_only_first_frame_timeout(self):
        request = AIRequest(
            "slow",
            (),
            (),
            IndexedReview,
            "test",
            "v1",
            "medium",
            recovery=True,
            recovery_task="story-coverage",
        )
        started, release = asyncio.Event(), asyncio.Event()
        response = _agent_result(
            IndexedReview(matches=[], gaps=[], decision_checks=[]), "ok"
        )
        attempts = []

        async def send(current):
            if current.system_instruction == "slow":
                attempts.append(current.timeout_seconds)
                if len(attempts) == 1:
                    started.set()
                    await release.wait()
                    failure = ProviderUnavailableError("provider_timeout")
                    failure.first_frame_timeout = True
                    raise failure
            return response

        provider = ObservedProvider(
            SimpleNamespace(generate=send), WorkflowObservations()
        )
        with patch(
            "core.v1.services.agents.runtime.model_work.uniform", return_value=0
        ):
            async with asyncio.timeout(2):
                slow = asyncio.create_task(provider.generate(request))
                await started.wait()
                await provider.generate(replace(request, system_instruction="fast"))
                release.set()
                await slow
        rows = provider.journal.rows
        self.assertEqual(len(rows), 3)
        self.assertEqual([row["transport_attempt"] for row in rows], [1, 1, 2])
        logical = [row["logical_request_id"] for row in rows]
        self.assertTrue(all(logical))
        self.assertEqual(logical[0], logical[2])
        self.assertNotEqual(logical[0], logical[1])
        self.assertEqual(rows[0]["input_hash"], rows[2]["input_hash"])
        self.assertEqual(rows[0]["error_code"], "provider_timeout")
        self.assertTrue(all(row["recovery"] for row in rows))

    async def test_split_eligible_review_returns_first_stall_to_the_caller(self):
        source = AsyncMock()
        failure = ProviderUnavailableError("provider_timeout")
        failure.first_frame_timeout = True
        started, release = asyncio.Event(), asyncio.Event()

        async def send(current):
            if current.system_instruction == "review":
                started.set()
                await release.wait()
                raise failure
            return _agent_result(
                IndexedReview(matches=[], gaps=[], decision_checks=[]), "ok"
            )

        source.generate.side_effect = send
        provider = ObservedProvider(source, WorkflowObservations())
        request = AIRequest(
            "review",
            (),
            (),
            IndexedReview,
            "test",
            "v1",
            "medium",
            split_on_first_frame_timeout=True,
        )
        with patch(
            "core.v1.services.agents.runtime.model_work.uniform", return_value=0
        ):
            slow = asyncio.create_task(provider.generate(request))
            await asyncio.wait_for(started.wait(), 2)
            await provider.generate(replace(request, system_instruction="peer"))
            release.set()
            with self.assertRaises(ProviderUnavailableError) as stopped:
                await slow
        self.assertTrue(stopped.exception.retry_locally)
        self.assertEqual(source.generate.await_count, 2)

    async def test_only_isolated_first_frame_stall_keeps_healthy_model_capacity(self):
        from config.v1.metiq_config import gemini_config

        request = AIRequest(
            "slow", (), (), ArchitectureDesign, "test", "v1", "low", recovery=True
        )
        for peers, model, first, stalls, expected in (
            (3, "test", True, 1, 4),
            (2, "test", True, 1, 2),
            (3, "different", True, 1, 2),
            (3, "test", False, 1, 2),
            (3, "test", True, 2, 2),
        ):
            with self.subTest(peers=peers, model=model, first=first, stalls=stalls):
                started, release = asyncio.Queue(), asyncio.Event()

                async def send(current, started=started, release=release, first=first):
                    if current.system_instruction.startswith("slow"):
                        started.put_nowait(None)
                        await release.wait()
                        failure = ProviderUnavailableError("provider_timeout")
                        failure.first_frame_timeout = first
                        raise failure
                    return _agent_result(architecture(), "ok")

                with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4):
                    provider = ObservedProvider(
                        SimpleNamespace(generate=send), WorkflowObservations()
                    )
                async with asyncio.timeout(3):
                    tasks = [
                        asyncio.create_task(
                            provider.generate(
                                replace(request, system_instruction=f"slow{i}")
                            )
                        )
                        for i in range(stalls)
                    ]
                    for _ in tasks:
                        await started.get()
                    for index in range(peers):
                        await provider.generate(
                            replace(
                                request, model=model, system_instruction=f"peer{index}"
                            )
                        )
                    release.set()
                    for task in tasks:
                        with self.assertRaises(ProviderUnavailableError):
                            await task
                    await provider.generate(replace(request, system_instruction="next"))
                self.assertEqual(
                    provider.journal.rows[-1]["concurrency_limit"], expected
                )
                self.assertEqual(len(provider.journal.rows), peers + stalls + 1)

    async def test_late_timeout_respects_deadlines_recovery_and_task_boundaries(self):
        base = AIRequest("slow", (), (), ArchitectureDesign, "test", "v1", "low")
        for request in (
            replace(base, timeout_seconds=2),
            replace(base, recovery=True),
            replace(base, recovery_task="TASK-001"),
        ):
            with self.subTest(request=request):
                started, release = asyncio.Event(), asyncio.Event()

                async def send(current, started=started, release=release):
                    if current.system_instruction == "slow":
                        started.set()
                        await release.wait()
                        raise ProviderUnavailableError("provider_timeout")
                    return _agent_result(architecture(), "ok")

                source = AsyncMock()
                source.generate.side_effect = send
                provider = ObservedProvider(source, WorkflowObservations())
                last = asyncio.create_task(provider.generate(request))
                await asyncio.wait_for(started.wait(), 2)
                await provider.generate(replace(base, system_instruction="peer"))
                release.set()
                with self.assertRaises(ProviderUnavailableError):
                    await asyncio.wait_for(last, 2)
                self.assertEqual(source.generate.await_count, 2)

    async def test_no_extra_retries_for_rejected_responses_and_quota(self):
        for code in (
            "provider_quota",
            "provider_invalid_response",
            "provider_authentication",
        ):
            source = AsyncMock()
            source.generate.side_effect = ProviderUnavailableError(code)
            provider = ObservedProvider(source, WorkflowObservations())
            request = AIRequest("a", (), (), ArchitectureDesign, "test", "v1", "low")
            results = await asyncio.gather(
                provider.generate(request),
                provider.generate(replace(request, system_instruction="b")),
                return_exceptions=True,
            )
            self.assertEqual([e.error_code for e in results], [code, code])
            self.assertEqual(source.generate.await_count, 2)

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

    async def test_foreground_precedes_queued_preparation_at_both_limits(self):
        from config.v1.metiq_config import gemini_config

        async def check_priority(shared):
            entered = asyncio.Event()
            release = asyncio.Event()
            order = []

            async def generate(request):
                order.append(request.system_instruction)
                entered.set()
                await release.wait()
                return _agent_result(architecture(), "ok")

            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1):
                provider = ObservedProvider(
                    SimpleNamespace(generate=generate), WorkflowObservations()
                )
                other = ObservedProvider(provider.provider, WorkflowObservations())
            request = AIRequest("call", (), (), ArchitectureDesign, "test", "v1", "low")
            async with asyncio.timeout(2):
                with workflow_slots.set(shared):
                    with preparation_scope.set("prepare_synthetic_data"):
                        running = asyncio.create_task(provider.generate(request))
                        await entered.wait()
                        waiting = asyncio.create_task(
                            provider.generate(
                                replace(request, system_instruction="background")
                            )
                        )
                        await asyncio.sleep(0)
                    foreground = other if shared else provider
                    urgent = asyncio.create_task(
                        foreground.generate(
                            replace(request, system_instruction="review")
                        )
                    )
                    await asyncio.sleep(0)
                    await asyncio.sleep(0)
                    release.set()
                    await asyncio.gather(running, waiting, urgent)
            self.assertEqual(order, ["call", "review", "background"])
            if shared:
                self.assertEqual(shared.active, 0)

        await check_priority(None)
        await check_priority(ModelSlots(1))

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
        interrupted = first.journal.rows[-1]
        self.assertEqual(interrupted["status"], "failed")
        self.assertEqual(interrupted["error_code"], "request_cancelled")
        self.assertIsNone(interrupted.get("input_tokens"))
        self.assertNotIn("error_code", second.journal.rows[-1])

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

        with patch.object(agent_run_config, "AIAE_STAGE_RECOVERY_LIMIT", 2):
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

    async def test_persist_keeps_full_prompt_versions_and_distinct_bounded_keys(self):
        journal = WorkflowObservations()
        now = datetime.now(UTC).isoformat()
        base = "story-check-v1-" + "a" * 64
        first = base + "-corrections-v1"
        second = base + "-corrections-v2"
        versions = [None, base, base + "a", first, second, first]
        journal.rows = [
            {
                "id": str(uuid4()),
                "stage": "requirements",
                "step": "IndexedReview",
                "status": "completed",
                "latency_ms": 1,
                "started_at": now,
                "completed_at": now,
                "prompt_version": version,
            }
            for version in versions
        ]
        saved = []
        session = SimpleNamespace(
            scalars=AsyncMock(return_value=[]), add=saved.append, commit=AsyncMock()
        )
        await journal.persist(session, uuid4(), uuid4(), uuid4())
        keys = [record.prompt_version for record in saved]
        self.assertEqual(keys[:3], versions[:3])
        for key in keys[3:]:
            self.assertLessEqual(len(key), Execution.prompt_version.type.length)
        self.assertNotEqual(keys[3], keys[4])
        self.assertEqual(keys[3], keys[5])
        self.assertEqual(
            [json.loads(record.result_summary)["prompt_version"] for record in saved],
            versions,
        )
        session.commit.assert_awaited_once()

    async def test_persist_propagates_commit_failure(self):
        failure = RuntimeError("commit failed")
        session = SimpleNamespace(commit=AsyncMock(side_effect=failure))
        with self.assertRaises(RuntimeError) as raised:
            await WorkflowObservations().persist(session, uuid4(), uuid4(), uuid4())
        self.assertIs(raised.exception, failure)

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
