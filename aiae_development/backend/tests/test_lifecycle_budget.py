"""Offline project limits, interrupted operations, and native lifecycle coverage."""

import asyncio
import unittest
from contextlib import asynccontextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.budget import (
    FINAL_NODES,
    LIMITS,
    BudgetExhausted,
    Ledger,
    ProjectBudget,
    input_allowance,
)
from core.v1.services.agents.runtime.contracts import (
    AIRequest,
    AISource,
    request_metrics,
)
from core.v1.services.agents.runtime.controller import Controller, MemoryStore, Routes
from core.v1.services.agents.runtime.recovery import blocked_dependants, progress
from core.v1.services.build.task_generation import (
    _blocked_build,
    _can_retry_source_failure,
)
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture
from tests.test_build_resilience import check
from utils.v1.errors import BuildChecksFailedError


class FakeBudget(ProjectBudget):
    def __init__(self):
        super().__init__(uuid4(), uuid4(), False)
        self.lock = asyncio.Lock()
        self.now = 0.0
        self.ledger = Ledger(started=0.0, authorized_extension=False)

    @asynccontextmanager
    async def locked(self):
        async with self.lock:
            yield self.ledger, self.now


def request(text="test"):
    return AIRequest(text, (), (), ArchitectureDesign, "test", "v1", "low")


class BudgetTests(unittest.IsolatedAsyncioTestCase):
    def test_reserve_totals_and_hard_limits(self):
        self.assertEqual(sum(p.calls for p in LIMITS.values()), 50)
        self.assertEqual(sum(p.incoming for p in LIMITS.values()), 600000)
        self.assertEqual(sum(p.outgoing for p in LIMITS.values()), 100000)
        ledger = Ledger(started=0.0, authorized_extension=True)

        def call(i, *, repair=False, node="build_agent"):
            return ledger.reserve(str(i), node, "scope", str(i), repair, 2, 10, 0.0)

        for i in range(32):
            self.assertEqual(call(i).pool, "primary")
        with self.assertRaises(BudgetExhausted):
            call(32)
        for i in range(32, 42):
            self.assertEqual(call(i, repair=True).pool, "recovery")
        with self.assertRaises(BudgetExhausted):
            call(42, repair=True)
        ledger.verified["TASK-001"] = str(uuid4())
        ledger.last_progress = 0.0
        for i in range(42, 46):
            self.assertEqual(call(i).pool, "extension")
        with self.assertRaises(BudgetExhausted):
            call(46)
        for i in range(46, 50):
            self.assertEqual(call(i, node="post_build_tests_agent").pool, "final")
        with self.assertRaises(BudgetExhausted):
            call(50, node="final_tests_agent")

    async def test_extension_requires_new_progress_across_replays(self):
        budget = FakeBudget()
        budget.ledger.authorized_extension = True
        budget.now = 22 * 60
        await budget.checkpoint("first", "id1")
        self.assertTrue(budget.ledger.may_extend(budget.now))
        budget.now += 240
        await budget.checkpoint("first", "id1")
        with self.assertRaises(BudgetExhausted):
            await budget.remaining("build_agent")
        self.assertGreater(await budget.remaining("final_tests_agent"), 0)

    def test_time_reserve_and_restart(self):
        ledger = Ledger(started=0.0, authorized_extension=False)
        ledger.reserve("a", "build", "scope", "a", False, 367000, 68000, 0.0)
        ledger = Ledger.model_validate_json(ledger.model_dump_json())
        with self.assertRaises(BudgetExhausted):
            ledger.reserve("b", "build", "scope", "b", False, 1, 1, 0.0)
        with self.assertRaises(BudgetExhausted):
            ledger.remaining("build_agent", 26 * 60)
        self.assertEqual(ledger.remaining("final_tests_agent", 26 * 60), 600)
        with self.assertRaises(BudgetExhausted):
            ledger.remaining("final_tests_agent", 36 * 60)
        ledger.verified["TASK-001"] = "receipt"
        with self.assertRaises(BudgetExhausted):
            ledger.remaining("build_agent", 26 * 60)

    async def test_parallel_requests_restart_and_reconciliation(self):
        budget = FakeBudget()
        active = asyncio.Event()
        release = asyncio.Event()

        async def send(current):
            self.assertTrue(request_metrics.get()["project_budget"])
            self.assertEqual(current.max_output_tokens, 16384)
            active.set()
            await release.wait()
            request_metrics.get()["reasoning_tokens"] = 41
            return _agent_result(architecture(), "passed")

        provider = SimpleNamespace(generate=AsyncMock(side_effect=send))
        journal = WorkflowObservations()
        journal.budget = budget
        observed = ObservedProvider(provider, journal)
        first = asyncio.create_task(observed.generate(request("a" * 220000)))
        await asyncio.wait_for(active.wait(), 2)
        reserved = list(budget.ledger.charges.values())[0]
        self.assertGreater(reserved.incoming, 220000)
        self.assertFalse(reserved.settled)
        # Another worker cannot spend the outstanding allowance.
        second = WorkflowObservations()
        second.budget = FakeBudget()
        second.budget.ledger = budget.ledger
        with self.assertRaises(BudgetExhausted):
            await ObservedProvider(provider, second).generate(request("b" * 220000))
        release.set()
        result = await first
        self.assertEqual(reserved.incoming, result.input_token_count)
        self.assertEqual(reserved.outgoing, result.output_token_count + 41)
        self.assertTrue(reserved.settled)
        await ObservedProvider(provider, second).generate(request("b" * 220000))
        self.assertEqual(provider.generate.await_count, 2)

    async def test_failed_deadline_does_not_hold_a_budget_reservation(self):
        journal = WorkflowObservations()
        journal.budget = FakeBudget()
        provider = SimpleNamespace(generate=AsyncMock())
        with (
            patch.object(journal, "deadline", side_effect=TimeoutError),
            self.assertRaises(TimeoutError),
        ):
            await ObservedProvider(provider, journal).generate(request())
        provider.generate.assert_not_awaited()
        self.assertTrue(next(iter(journal.budget.ledger.charges.values())).settled)

    async def test_live_sibling_gets_full_allowance_after_reconciliation(self):
        budget = FakeBudget()
        request_a = replace(request(), max_output_tokens=60000)
        row = dict(id="first", recovery=False, recovery_scope="s", input_hash="a")
        second = dict(row, id="second", input_hash="b")
        await budget.admit(row, "build_agent", request_a)
        pending = asyncio.create_task(budget.admit(second, "build_agent", request_a))
        await asyncio.sleep(0)
        self.assertFalse(pending.done())
        self.assertEqual(list(budget.ledger.charges), ["first"])
        await budget.settle(dict(row, input_tokens=10, output_tokens=100))
        charge, _ = await asyncio.wait_for(pending, 1)
        self.assertEqual(charge.outgoing, 60000)
        await budget.settle(second)
        self.assertFalse(charge.settled)

    async def test_unknown_usage_stays_charged_and_no_replay_after_restart(self):
        budget = FakeBudget()
        provider = SimpleNamespace(generate=AsyncMock(side_effect=TimeoutError))
        for _ in range(4):
            journal = WorkflowObservations()
            journal.budget = budget
            with self.assertRaises(TimeoutError):
                await ObservedProvider(provider, journal).generate(
                    replace(request(), max_output_tokens=128)
                )
            budget.ledger = Ledger.model_validate_json(budget.ledger.model_dump_json())
        self.assertTrue(all(not c.settled for c in budget.ledger.charges.values()))
        self.assertEqual(sum(c.outgoing for c in budget.ledger.charges.values()), 512)
        with self.assertRaises(BudgetExhausted):
            await ObservedProvider(provider, journal).generate(
                replace(request(), max_output_tokens=128)
            )
        self.assertEqual(provider.generate.await_count, 4)

    def test_actual_overrun_blocks_further_work_and_unmetered_media_is_refused(self):
        ledger = Ledger(started=0.0, authorized_extension=False)
        ledger.reserve("x", "build", "scope", "q", False, 100, 20, 0.0)
        ledger.reconcile(
            dict(id="x", input_tokens=80, output_tokens=10, provider_total_tokens=110)
        )
        self.assertEqual(ledger.charges["x"].outgoing, 30)
        with self.assertRaises(BudgetExhausted):
            ledger.reserve("y", "build", "s", "x", False, 2, 2, 0.0)
        with self.assertRaises(BudgetExhausted):
            input_allowance(
                replace(
                    request(),
                    sources=(
                        AISource(uuid4(), "a", "b", "application/pdf", b"compressed"),
                    ),
                )
            )

    async def test_cutoff_and_resume_at_each_lifecycle_boundary(self):
        names = (
            "clarification_agent",
            "context_package_agent",
            "requirements_agent",
            "data_sources_agent",
            "data_mapping_agent",
            "data_flow_agent",
            "data_model_agent",
            "architecture_agent",
            "test_cases_agent",
            "executable_tests",
            "prototype_agent",
            "synthetic_data_agent",
            "planning_agent",
            "build_agent",
            "final_tests_agent",
            "handover_agent",
        )
        routes = Routes()
        calls = []

        async def handler(state, step):
            calls.append(step.name)
            if len(calls) == cutoff:
                if fault == "interrupt":
                    raise asyncio.CancelledError()
                budget = step.context.budget
                if fault == "elapsed":
                    budget.now = 36 * 60
                else:
                    pool = "final" if step.name in FINAL_NODES else "primary"
                    limit = LIMITS[pool]
                    budget.ledger.reserve(
                        "spent",
                        step.name,
                        "scope",
                        "a",
                        False,
                        limit.incoming,
                        10,
                        budget.now,
                    )
            if len(calls) >= cutoff and fault != "interrupt":
                budget = step.context.budget
                budget.ledger.reserve(
                    "more", step.name, "scope", "b", False, 10, 10, budget.now
                )
            return {step.name: "checked"}

        for name in names:
            routes.add_node(name, handler)
        for start, end in zip(("__start__", *names), (*names, "__end__"), strict=True):
            routes.add_edge(start, end)

        def controller(store):
            return Controller(
                routes,
                store,
                steps=20,
                seconds=10,
                validate=dict,
                describe_error=lambda exc: type(exc).__name__,
            )

        for cutoff in range(1, len(names) + 1):
            for fault in ("interrupt", "elapsed", "spent"):
                with self.subTest(cutoff=cutoff, fault=fault):
                    calls.clear()
                    store = MemoryStore()
                    context = SimpleNamespace(budget=FakeBudget())
                    error = (
                        asyncio.CancelledError
                        if fault == "interrupt"
                        else BudgetExhausted
                    )
                    with self.assertRaises(error):
                        async for _ in controller(store).run(
                            "t", "first", None, context, initial={}
                        ):
                            pass
                    head = await store.read("t")
                    self.assertEqual(
                        head.kind, "cancelled" if fault == "interrupt" else "failed"
                    )
                    self.assertEqual(set(head.values), set(names[: cutoff - 1]))
                    self.assertEqual(head.node, names[cutoff - 1])
                    saved = context.budget.ledger.model_dump_json()
                    context.budget.ledger = Ledger.model_validate_json(saved)
                    if fault == "interrupt":
                        async for _ in controller(store).run(
                            "t", "resume", head, context
                        ):
                            pass
                        self.assertEqual((await store.read("t")).kind, "completed")
                        self.assertEqual(calls, [*names[:cutoff], *names[cutoff - 1 :]])
                    else:
                        with self.assertRaises(BudgetExhausted):
                            async for _ in controller(store).run(
                                "t", "retry", head, context
                            ):
                                pass
                        self.assertEqual((await store.read("t")).values, head.values)
                        self.assertEqual(context.budget.ledger.model_dump_json(), saved)

    async def test_project_timeout_during_local_work_preserves_checkpoint(self):
        async def work(state, step):
            await asyncio.Event().wait()

        routes, store = Routes(), MemoryStore()
        routes.add_node("build_agent", work)
        routes.add_edge("__start__", "build_agent")
        routes.add_edge("build_agent", "__end__")
        controller = Controller(
            routes,
            store,
            steps=2,
            seconds=2,
            validate=dict,
            describe_error=lambda exc: type(exc).__name__,
        )
        budget = FakeBudget()
        budget.now = 26 * 60 - 0.02
        with self.assertRaises(BudgetExhausted):
            async for _ in controller.run(
                "t",
                "first",
                None,
                SimpleNamespace(budget=budget),
                initial={"saved": True},
            ):
                pass
        head = await store.read("t")
        self.assertEqual(head.error, "BudgetExhausted")
        self.assertEqual(head.values, {"saved": True})

    def test_failed_auth_blocks_ownership_and_transitive_dependants(self):
        graph = {
            "editing": ["ownership"],
            "ownership": ["login"],
            "login": [],
            "help": [],
        }
        self.assertEqual(blocked_dependants(graph, {"login"}), {"ownership", "editing"})
        tasks = [SimpleNamespace(task_id=k, depends_on=v) for k, v in graph.items()]
        error = BuildChecksFailedError("failed")
        result = _blocked_build(tasks, {"login": (0, error)}, ["help"], "receipt")
        self.assertEqual(result.build_gaps["blocked_tasks"], ["editing", "ownership"])
        self.assertEqual(result.build_gaps["checked_tasks"], ["help"])
        self.assertEqual(result.build_gaps["outcome"], "blocked")

    def test_reduced_count_with_regression_does_not_buy_another_attempt(self):
        self.assertEqual(progress({"a", "b"}, {"c"}), "regressed")
        before = check(passed=False, names=["a", "b"])
        current = check(passed=False, names=["c"])
        current.project_sha256 = "changed"
        bundle = SimpleNamespace(
            checks=[before, current],
            verification_revisions=[],
            diagnoses=[SimpleNamespace(category="application")],
        )
        self.assertFalse(_can_retry_source_failure(bundle))
        current.failed_test_names = ["a"]
        self.assertTrue(_can_retry_source_failure(bundle))
        current.skipped = 1
        self.assertFalse(_can_retry_source_failure(bundle))
