"""Exercise native control, recovery, budgets and tool permissions."""

import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.agent_run_config import agent_run_config
from core.v1.integrations.gemini import dependency
from core.v1.services.agents.graph.gates import interrupt
from core.v1.services.agents.graph.native import native_graph
from core.v1.services.agents.graph.validation import graph_config
from core.v1.services.agents.runtime.controller import Controller, MemoryStore, Routes
from core.v1.services.agents.runtime.memory import summarize
from core.v1.services.agents.runtime.state import create_context_state
from core.v1.services.agents.runtime.tools import (
    Action,
    Contract,
    Policy,
    Tool,
    ToolSession,
)
from core.v1.services.agents.runtime.transitions import Transition, current_step
from core.v1.services.telemetry.observations import WorkflowObservations
from utils.v1.errors import ConflictError, ProviderUnavailableError


class ControllerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.routes = Routes()
        self.routes.add_edge("__start__", "work")
        self.routes.add_edge("work", "gate")
        self.routes.add_edge("gate", "__end__")

        async def work(state, step):
            self.assertIs(current_step.get(), step)
            step.stream_writer({"kind": "workflow_progress", "stage": "test"})
            return {"owner": step.context}

        async def gate(state, step):
            answer = interrupt({"kind": "decision", "owner": state["owner"]})
            return {"approved": answer["ok"]}

        self.routes.add_node("work", work)
        self.routes.add_node("gate", gate)

    def controller(self, steps=3, seconds=2):
        return Controller(
            self.routes,
            self.store,
            steps=steps,
            seconds=seconds,
            validate=dict,
            describe_error=lambda e: type(e).__name__,
        )

    async def test_parallel_pause_and_resume_from_new_controller(self):
        async def run(owner):
            stream = self.controller().run(owner, "plan", None, owner, initial={})
            events = [event async for event in stream]
            self.assertEqual([m for m, _ in events], ["custom", "updates", "updates"])
            head = await self.store.read(owner)
            self.assertEqual(head.gate, {"kind": "decision", "owner": owner})
            resume = self.controller().run(
                owner, "review", head, owner, answer={"ok": True}
            )
            self.assertEqual(
                [v async for _, v in resume], [{"gate": {"approved": True}}]
            )
            with self.assertRaises(ConflictError):
                await anext(
                    self.controller().run(
                        owner, "stale", head, owner, answer={"ok": False}
                    )
                )
            return (await self.store.read(owner)).values

        actual = await asyncio.gather(*(run(str(i)) for i in range(12)))
        self.assertEqual(
            actual, [{"owner": str(i), "approved": True} for i in range(12)]
        )
        self.assertIsNone(current_step.get())

    async def test_failed_gate_requires_an_authorized_answer_on_restart(self):
        stream = self.controller().run("t", "start", None, "owner", initial={})
        async for _ in stream:
            pass
        head = await self.store.read("t")
        with self.assertRaises(KeyError):
            await anext(self.controller().run("t", "review", head, "owner", answer={}))
        failed = await self.store.read("t")
        self.assertEqual(failed.gate, head.gate)
        self.assertNotEqual(failed.id, head.id)
        with self.assertRaises(ConflictError):
            await anext(self.controller().run("t", "retry", failed, "owner"))
        stream = self.controller().run(
            "t", "review", failed, "owner", answer={"ok": True}
        )
        async for _ in stream:
            pass
        self.assertEqual((await self.store.read("t")).kind, "completed")

    async def test_disconnect_joins_child_and_records_cancellation(self):
        closed = asyncio.Event()

        async def wait(state, step):
            try:
                step.stream_writer({"kind": "chat_delta", "text": "part"})
                await asyncio.Future()
            finally:
                closed.set()

        self.routes.nodes["work"] = wait
        stream = self.controller().run("t", "c", None, None, initial={})
        self.assertEqual((await anext(stream))[0], "custom")
        await stream.aclose()
        self.assertTrue(closed.is_set())
        self.assertEqual((await self.store.read("t")).kind, "cancelled")
        with self.assertRaises(TimeoutError):
            async for _ in self.controller(seconds=0.01).run(
                "t2", "c", None, None, initial={}
            ):
                pass
        self.assertEqual((await self.store.read("t2")).error, "TimeoutError")

    async def test_step_limit_never_runs_next_handler(self):
        with self.assertRaises(TimeoutError):
            async for _ in self.controller(steps=1).run(
                "t", "c", None, None, initial={}
            ):
                pass
        head = await self.store.read("t")
        self.assertEqual((head.node, head.kind), ("gate", "failed"))

    async def test_external_action_requires_reconciliation(self):
        issue = AsyncMock()
        self.routes.nodes["gate"] = issue
        controller = self.controller()
        controller.no_replay = frozenset({"gate"})
        head = Transition(
            kind="advanced", thread="t", node="gate", values={}, command="c"
        )
        await self.store.save(head, None)
        with self.assertRaises(ConflictError):
            await anext(controller.run("t", "retry", head, None))
        issue.assert_not_awaited()

    async def test_reject_scope_change_and_unknown_checkpoint_data(self):
        graph = native_graph(self.store)
        uid = uuid4()
        state = create_context_state(
            operation="chat",
            workspace_id=uid,
            system_id=uid,
            system_version_id=uid,
            actor_id=uid,
            conversation_id=uid,
            correlation_id=uid,
        )
        config = graph_config(state)
        context = SimpleNamespace(correlation_id=uid)
        with self.assertRaises(ValueError):
            await graph.ainvoke(
                {**state, "provider_secret": "no"}, config=config, context=context
            )
        with self.assertRaises(ConflictError):
            await graph.ainvoke(
                {**state, "conversation_id": str(uuid4())},
                config=config,
                context=context,
            )
        self.assertFalse(self.store.rows)

    async def test_routed_invocation_and_manual_edits_fence_the_resolved_head(self):
        from core.v1.services.agents.graph.checkpoints import ThreadRouter

        uid = uuid4()
        state = create_context_state(
            operation="lifecycle",
            workspace_id=uid,
            system_id=uid,
            system_version_id=uid,
            actor_id=uid,
            conversation_id=uid,
            correlation_id=uid,
        )
        config = graph_config(state)
        router = ThreadRouter(Mock(), self.store)
        head = Transition(
            kind="waiting",
            thread=config["configurable"]["thread_id"],
            command="old",
            node="gate",
            values=state,
            gate={"kind": "review"},
        )
        router.resolve = AsyncMock(return_value=(router.native, head))
        config["configurable"]["checkpoint_id"] = "stale"
        with patch.object(
            self.store, "read", side_effect=AssertionError("Duplicate head read")
        ):
            with self.assertRaises(ConflictError):
                await router.aupdate_state(config, {}, as_node="review")
            with self.assertRaises(ConflictError):
                await router.ainvoke(
                    None, config=config, context=SimpleNamespace(correlation_id=uid)
                )
        self.assertFalse(self.store.rows)

    def test_budget_from_previous_worker(self):
        journal = WorkflowObservations([{"input_tokens": 3, "output_tokens": 2}])
        with (
            patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 5),
            self.assertRaises(ProviderUnavailableError) as error,
        ):
            journal.admit_request("node", "next", False)
        self.assertEqual(error.exception.error_code, "agent_token_limit")
        self.assertFalse(error.exception.retryable_generation)

    def test_summary_preserves_traceable_decisions_within_byte_limit(self):
        rows = list(
            enumerate(
                [
                    "Must retain Japanese text 東京",
                    "Never export keys",
                    "Decided to use SSO",
                    "Pending QA",
                    "Verified records",
                    "REQ-901 checks",
                ]
                + ["unrelated"] * 100
            )
        )
        summary = summarize(rows, "records", 768)
        self.assertLessEqual(len(summary.encode()), 768)
        excerpts = [json.loads(line) for line in summary.splitlines()[1:]]
        self.assertEqual([e["text"] for e in excerpts], [text for _, text in rows[:6]])
        self.assertEqual(summarize(rows, "records", 10), "")


class Number(Contract):
    n: int


class ToolTests(unittest.IsolatedAsyncioTestCase):
    def tool(self, handler, risk="read", retries=0, seconds=1):
        return Tool(
            Policy(
                name="a",
                risk=risk,
                permission="p",
                description="fixture",
                retries=retries,
                seconds=seconds,
            ),
            Number,
            Number,
            handler,
        )

    async def test_preflight_rejects_whole_batch(self):
        handler = AsyncMock()
        session = ToolSession([self.tool(handler)], frozenset({"p"}))
        action = Action(name="a", arguments={"n": 1})
        with self.assertRaises(PermissionError):
            await session.run([action, Action(name="unknown", arguments={})])
        with self.assertRaises(ValidationError):
            await session.run([action, Action(name="a", arguments={"n": "1"})])
        with self.assertRaises(PermissionError):
            await ToolSession([self.tool(handler)], frozenset()).run([action])
        handler.assert_not_awaited()

    async def test_approved_write_does_not_retry_and_checks_output(self):
        handler = AsyncMock(side_effect=TimeoutError())
        approve = AsyncMock(return_value=False)
        action = Action(name="a", arguments={"n": 7})
        session = ToolSession(
            [self.tool(handler, "write", 2)], frozenset({"p"}), approve=approve
        )
        with self.assertRaises(PermissionError):
            await session.run([action])
        handler.assert_not_awaited()
        approve.return_value = True
        with self.assertRaises(TimeoutError):
            await session.run([action])
        approve.assert_awaited_with(action)
        handler.assert_awaited_once()
        handler.side_effect = None
        handler.return_value = {"n": "wrong"}
        with self.assertRaises(ValidationError):
            await session.run([action])

    async def test_timeout_cancels_the_active_tool_and_releases_session(self):
        stopped = asyncio.Event()

        async def block(arg):
            try:
                await asyncio.Future()
            finally:
                stopped.set()

        tool = self.tool(block, seconds=0.03)
        session = ToolSession([tool], frozenset({"p"}))
        with self.assertRaises(TimeoutError):
            await session.run([Action(name="a", arguments={"n": 1})])
        self.assertTrue(stopped.is_set())
        self.assertEqual(await session.run([]), [])

    async def test_retry_order_and_parallel_limit(self):
        active = peak = 0
        failed = False

        async def handler(arg):
            nonlocal active, peak, failed
            if arg.n == 5 and not failed:
                failed = True
                raise ConnectionError()
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return {"n": arg.n}

        session = ToolSession(
            [self.tool(handler, retries=1)], frozenset({"p"}), parallelism=2
        )
        result = await session.run(
            [Action(name="a", arguments={"n": i}) for i in range(6)]
        )
        self.assertEqual([item.output["n"] for item in result], list(range(6)))
        self.assertEqual(result[5].attempts, 2)
        self.assertEqual(peak, 2)


class ProviderSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_installed_factory_is_selected_and_closed_for_each_workflow(self):
        factory = AsyncMock(side_effect=[AsyncMock(), AsyncMock()])
        entry = Mock()
        entry.load.return_value = factory
        self.addCleanup(dependency._provider_factory.cache_clear)
        with (
            patch.object(agent_run_config, "AIAE_AGENT_PROVIDER", "example"),
            patch.object(dependency, "entry_points", return_value=[entry]) as lookup,
        ):
            providers = []
            for _ in range(2):
                stream = dependency.get_ai_provider()
                provider = await anext(stream)
                providers.append(provider)
                await stream.aclose()
                provider.aclose.assert_awaited_once()
            self.assertIsNot(*providers)
            lookup.assert_called_once_with(group="aiae.providers", name="example")

    async def test_missing_or_ambiguous_provider_fails_closed(self):
        with patch.object(agent_run_config, "AIAE_AGENT_PROVIDER", "missing"):
            for matches in ([], [Mock(), Mock()]):
                with (
                    patch.object(dependency, "entry_points", return_value=matches),
                    self.assertRaises(ProviderUnavailableError),
                ):
                    await anext(dependency.get_ai_provider())
