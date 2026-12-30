"""Exercise contention, admission and recovery with independent generated inputs."""

import asyncio
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config.v1.agent_run_config import agent_run_config
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.memory import summarize
from core.v1.services.agents.runtime.tools import (
    Action,
    Contract,
    Policy,
    Tool,
    ToolSession,
)
from core.v1.services.build import coding_agent as agent
from core.v1.services.build.parallel_tasks import IndependentTasks
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture
from tests.review_loop_fixture import fixture
from utils.v1.errors import ProviderUnavailableError


class AdaptiveTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_deadline_releases_expired_waiter(self):
        entered = asyncio.Event()
        release = asyncio.Event()

        async def hold(_):
            entered.set()
            await asyncio.wait_for(release.wait(), 0.3)
            return {}

        fast = AsyncMock(return_value={})
        tools = [
            Tool(
                Policy(
                    name=name,
                    description=name,
                    permission="ok",
                    risk=risk,
                    seconds=seconds,
                ),
                Contract,
                Contract,
                fn,
            )
            for name, risk, seconds, fn in [
                ("hold", "write", 1, hold),
                ("fast", "read", 0.015, fast),
            ]
        ]
        session = ToolSession(
            tools, frozenset({"ok"}), approve=AsyncMock(return_value=True)
        )
        work = asyncio.create_task(session.run([Action(name="hold", arguments={})]))
        await entered.wait()
        action = Action(name="fast", arguments={})
        try:
            with self.assertRaises(TimeoutError):
                await session.run([action])
            fast.assert_not_called()
        finally:
            release.set()
            await work
        [result] = await session.run([action])
        self.assertGreaterEqual(result.elapsed_ms, result.queue_ms)

    async def test_token_contention_and_recovery(self):
        async def generate(req):
            await asyncio.sleep(0.01)
            return replace(
                _agent_result(architecture(), "ok"),
                input_token_count=60,
                output_token_count=20,
            )

        source = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        journal = WorkflowObservations()
        model = ObservedProvider(source, journal)
        request = AIRequest("a", (), (), ArchitectureDesign, "test", "v1", "low")
        with patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 100):
            results = await asyncio.gather(
                model.generate(request),
                model.generate(replace(request, system_instruction="b")),
                return_exceptions=True,
            )
            self.assertEqual(journal.tokens, 80)
            self.assertEqual(
                sum(isinstance(r, ProviderUnavailableError) for r in results), 1
            )
            restored = WorkflowObservations(journal.rows)
            with self.assertRaises(ProviderUnavailableError):
                await ObservedProvider(source, restored).generate(
                    replace(request, system_instruction="c")
                )
            self.assertEqual(source.generate.await_count, 1)
        with patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None):
            await model.generate(replace(request, system_instruction="c"))
            self.assertEqual(journal.tokens, 160)

    def test_late_user_decision(self):
        self.assertIn(
            "Tokyo",
            summarize(
                [(4, "line\n" * 70 + "Decision agreed for Tokyo.")], "scope", 512
            ),
        )

    def test_parallel_keys(self):
        plan, _, _ = fixture(2)
        scope = SimpleNamespace(
            previous=SimpleNamespace(project=SimpleNamespace(tasks=[])),
            completed_task_ids=(),
        )
        for keys, count in [
            (("orders", " Orders "), 1),
            (("src/A.py", "src/a.py"), 2),
            (("file:src/api/", "src/api/routes.py"), 1),
            (("src/api2/routes.py", "src/api/"), 2),
            (("file:src/./api.py", r"src\api.py"), 1),
            (("./scripts//run.sh", "scripts/run.sh"), 1),
        ]:
            tasks = [
                t.model_copy(update={"shared_writes": [key]})
                for t, key in zip(plan.tasks, keys, strict=True)
            ]
            self.assertEqual(len(IndependentTasks(2).launchable(tasks, scope)), count)

    def test_incremental_progress_and_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "coding.json"
            session = agent.CodingSession()
            journal = agent.CodingJournal(path)
            tracker = agent.CodingProgress(session)
            for n in range(96):
                row = agent.CodingObservation(
                    sequence=n,
                    source_sha256=f"{n:064x}",
                    decision="continue",
                    latency_ms=3,
                    observations_json=json.dumps({"patch": "saved"}),
                )
                session.observations.append(row)
                tracker.observe(row)
                journal.save(session)
                self.assertEqual(agent.CodingJournal(path).load(), session)
            self.assertEqual(agent.CodingProgress(session).unchecked, 96)
            self.assertEqual(tracker.stalled, 0)
            page = next(path.parent.rglob("*.page"))
            page.write_text("[]")
            with self.assertRaises(ValueError):
                agent.CodingJournal(path).load()

    def test_progress_intervals_are_task_scoped(self):
        journal = WorkflowObservations()
        for task, status in (("a", "running"), ("b", "running"), ("a", "completed")):
            journal.progress(
                dict(stage="build", step="checking", task_id=task, status=status)
            )
        self.assertEqual(len(journal.steps), 1)
        self.assertEqual(journal.rows[0]["task_id"], "a")

    async def test_task_scoped_limits_survive_recovery(self):
        source = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(architecture(), "ok"))
        )
        request = AIRequest(
            "a",
            (),
            (),
            ArchitectureDesign,
            "test",
            "v1",
            "low",
            recovery_task="TASK-001",
        )
        with patch.object(agent_run_config, "AIAE_BUILD_TASK_MODEL_CALLS", 1):
            journal = WorkflowObservations()
            await ObservedProvider(source, journal).generate(request)
            model = ObservedProvider(source, WorkflowObservations(journal.rows))
            with self.assertRaises(ProviderUnavailableError):
                await model.generate(
                    replace(
                        request,
                        system_instruction="again",
                        recovery_task="TASK-001/qa-1",
                    )
                )
            await model.generate(replace(request, recovery_task="TASK-002"))
        self.assertEqual(source.generate.await_count, 2)

    async def test_budget_waiter_cancellation_and_unknown_usage(self):
        request = AIRequest("a", (), (), ArchitectureDesign, "test", "v1", "low")
        journal = WorkflowObservations()
        with patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 100):
            async with journal.reserve(request, "test"):
                with self.assertRaises(TimeoutError):
                    async with asyncio.timeout(0.01), journal.reserve(request, "test"):
                        self.fail("expired waiter was admitted")
            self.assertEqual(journal._reserved, 0)
            journal = WorkflowObservations(
                [dict(kind="model_request", reserved_tokens=90, status="running")]
            )
            self.assertEqual(
                (journal.tokens, journal.unconfirmed_tokens, journal.unknown_calls),
                (0, 90, 1),
            )
            with self.assertRaises(ProviderUnavailableError):
                async with journal.reserve(
                    replace(request, system_instruction="x" * 100), "test"
                ):
                    self.fail("unconfirmed usage silently released")

    def test_busy_time_excludes_overlap_and_idle(self):
        from core.v1.services.telemetry.metrics import model_activity

        spans = [(0, 10), (5, 15), (6, 7), (17, 21)]
        self.assertEqual(
            model_activity(spans),
            dict(model_busy_ms=19, model_parallel_ms=5, model_peak_concurrency=3),
        )
        self.assertTrue(all(value is None for value in model_activity([]).values()))
        self.assertEqual(
            model_activity([(5, 10), (0, 5), (4, 4), (7, 3)]),
            dict(model_busy_ms=10, model_parallel_ms=0, model_peak_concurrency=1),
        )

    def test_crash_before_journal_head_replace(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "session.json"
            journal = agent.CodingJournal(path)
            rows = [
                agent.CodingObservation(
                    sequence=n,
                    source_sha256="x",
                    decision="continue",
                    observations_json="{}",
                    latency_ms=2,
                )
                for n in range(32)
            ]
            session = agent.CodingSession(observations=rows[:-1])
            journal.save(session)
            session.observations.append(rows[-1])
            with (
                patch(
                    "core.v1.services.build.coding_journal.save_snapshot",
                    side_effect=OSError("interrupted"),
                ),
                self.assertRaises(OSError),
            ):
                journal.save(session)
            self.assertEqual(agent.CodingJournal(path).load().observations, rows[:-1])
            journal.save(session)
            self.assertEqual(agent.CodingJournal(path).load(), session)

    def test_reused_receipt_and_timed_out_check_do_not_reset_edit_window(self):
        tracker = agent.CodingProgress(agent.CodingSession(), unchecked_limit=3)
        for i in range(7):
            source = f"{i:064x}"
            execution = (
                dict(
                    source_sha256=source,
                    exit_code=0,
                    timed_out=i == 4,
                    reused=i == 5,
                    commands=[{"index": 1, "exit_code": 0}],
                )
                if i >= 4
                else {}
            )
            tracker.observe(
                agent.CodingObservation(
                    sequence=i,
                    source_sha256=source,
                    decision="continue",
                    observations_json=json.dumps(
                        {"patch": "saved", "execution": execution}
                    ),
                    latency_ms=1,
                )
            )
            if i == 5:
                self.assertEqual((tracker.unchecked, tracker.stalled), (6, 3))
        self.assertEqual((tracker.unchecked, tracker.stalled), (0, 0))

    def test_oversized_prompt_keeps_a_smaller_feedback_window(self):
        self.assertLessEqual(agent.history_budget(32000, 128000, {}), 16384)

    async def test_recovered_task_time_excludes_other_tasks(self):
        journal = WorkflowObservations(
            [dict(kind="model_request", build_task="TASK-001", latency_ms=2000)]
        )
        request = AIRequest(
            "a",
            (),
            (),
            ArchitectureDesign,
            "test",
            "v1",
            "low",
            recovery_task="TASK-001",
        )
        source = SimpleNamespace(
            generate=AsyncMock(return_value=_agent_result(architecture(), "ok"))
        )
        with patch.object(agent_run_config, "AIAE_BUILD_TASK_MODEL_SECONDS", 1):
            model = ObservedProvider(source, journal)
            with self.assertRaises(ProviderUnavailableError):
                await model.generate(request)
            await model.generate(replace(request, recovery_task="TASK-002"))
        self.assertEqual(source.generate.await_count, 1)

    async def test_explicit_roomy_allowance_preserves_parallelism(self):
        journal = WorkflowObservations()
        request = AIRequest("a", (), (), ArchitectureDesign, "test", "v1", "low")
        with patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 1000000):
            async with (
                asyncio.timeout(0.25),
                journal.reserve(request, "one"),
                journal.reserve(request, "two"),
            ):
                self.assertLessEqual(journal._reserved, 1000000)

    def test_repeated_history_does_not_displace_the_latest_constraint(self):
        text = "Only show domestic accounts\n" * 5000
        result = summarize(
            [(1, text), (2, "Never export Tokyo accounts 東京")], "accounts", 512
        )
        self.assertIn("東京", result)
        self.assertLessEqual(len(result.encode()), 512)
        self.assertEqual(result.count("domestic"), 1)
