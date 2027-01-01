"""Concurrency, isolation, model policy and memory regression checks."""

import asyncio
import json
import unittest
from contextlib import AsyncExitStack
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import UUID

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.agents.runtime.tools import (
    Action,
    Contract,
    Policy,
    Tool,
    ToolSession,
)
from core.v1.services.build import drafting
from core.v1.services.build.coding_agent import _recent_tool_results
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    EvidenceRead,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_memory import ToolHistory
from core.v1.services.build.coding_tools import read_source, search_source
from core.v1.services.build.inspection import inspect_batch
from core.v1.services.requirements.story_generation import (
    _routine_draft,
    generate_chunk,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from tests.test_coding_workspace import coding_project
from utils.v1.errors import ProviderUnavailableError


class Keys(Contract):
    keys: list[str]
    label: str


class SchedulingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.started = asyncio.Queue()
        self.release = asyncio.Event()
        self.approve = AsyncMock(return_value=True)

        async def dispatch(item):
            self.started.put_nowait(item.label)
            if item.label.startswith("hold"):
                await self.release.wait()
            return item.model_dump()

        self.session = ToolSession(
            [
                Tool(
                    Policy(
                        name=name,
                        risk=risk,
                        permission="p",
                        description="test",
                        seconds=2,
                    ),
                    Keys,
                    Keys,
                    dispatch,
                    None if name == "global" else lambda req: frozenset(req.keys),
                )
                for name, risk in [
                    ("write", "write"),
                    ("read", "read"),
                    ("global", "execute"),
                ]
            ],
            frozenset({"p"}),
            approve=self.approve,
            parallelism=2,
        )

    def launch(self, name, label, *keys):
        task = asyncio.create_task(
            self.session.run(
                [Action(name=name, arguments=dict(keys=list(keys), label=label))]
            )
        )
        self.addCleanup(task.cancel)
        return task

    async def next_label(self):
        return await asyncio.wait_for(self.started.get(), 1)

    async def test_disjoint_write_runs_while_reverse_key_order_waits(self):
        first = self.launch("write", "hold-first", "a", "b")
        self.assertEqual(await self.next_label(), "hold-first")
        same = self.launch("write", "shared", "b", "a")
        other = self.launch("write", "other", "c")
        self.assertEqual(await self.next_label(), "other")
        await other
        self.assertEqual(self.approve.await_count, 2)
        self.release.set()
        await asyncio.gather(first, same)
        self.assertEqual(await self.next_label(), "shared")

    async def test_queued_writer_cannot_be_starved_by_later_reads(self):
        first = self.launch("read", "hold-read", "x")
        await self.next_label()
        writer = self.launch("global", "global-write")
        late = self.launch("read", "later", "y")
        await asyncio.sleep(0)
        self.assertTrue(self.started.empty())
        self.release.set()
        await asyncio.gather(first, writer, late)
        self.assertEqual(
            [await self.next_label(), await self.next_label()],
            ["global-write", "later"],
        )

    async def test_cancelled_waiter_releases_blocked_reader(self):
        first = self.launch("read", "hold-read", "x")
        await self.next_label()
        writer = self.launch("write", "waiting", "x")
        second = self.launch("read", "reader", "x")
        await asyncio.sleep(0)
        self.assertTrue(self.started.empty())
        writer.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await writer
        self.assertEqual(await self.next_label(), "reader")
        self.release.set()
        await asyncio.gather(first, second)
        self.approve.assert_not_awaited()

    async def test_shared_capacity_limits_concurrent_batches(self):
        tasks = [self.launch("read", f"hold-{n}", str(n)) for n in range(5)]
        await self.next_label()
        await self.next_label()
        self.assertTrue(self.started.empty())
        self.release.set()
        await asyncio.gather(*tasks)

    async def test_read_burst_does_not_wake_every_waiter_for_each_release(self):
        waits = 0
        original = asyncio.Event.wait

        async def count(waiter):
            nonlocal waits
            waits += 1
            return await original(waiter)

        async def lookup(item):
            await asyncio.sleep(0)
            return item.model_dump()

        self.session.tools["read"] = replace(self.session.tools["read"], handler=lookup)
        actions = [
            Action(name="read", arguments=dict(keys=[], label=str(i)))
            for i in range(32)
        ]
        with patch.object(asyncio.Event, "wait", count):
            rows = await self.session.run(actions)
        self.assertEqual([r.output["label"] for r in rows], [str(i) for i in range(32)])
        self.assertLessEqual(waits, len(actions))

    async def test_cancel_after_grant_transfers_slot_without_running_cancelled_tool(
        self,
    ):
        self.session.parallelism = 1
        first = self.launch("read", "hold-first")
        await self.next_label()
        queued = self.launch("read", "cancelled")
        last = self.launch("read", "last")
        await asyncio.sleep(0)
        self.release.set()
        asyncio.get_running_loop().call_soon(queued.cancel)
        await first
        with self.assertRaises(asyncio.CancelledError):
            await queued
        await asyncio.wait_for(last, 0.5)
        self.assertEqual(await self.next_label(), "last")
        self.assertTrue(self.started.empty())

    async def test_bad_resource_rejects_entire_batch(self):
        with self.assertRaises(ValueError):
            await self.session.run(
                [
                    Action(name="read", arguments={"keys": [key], "label": key})
                    for key in ("x", " ")
                ]
            )
        self.assertTrue(self.started.empty())

    async def test_mixed_reads_preserve_order_and_exact_source(self):
        project = coding_project()
        page = SourceRead(path="sample.py")
        search = SourceSearch(text="value")
        self.assertEqual(
            await inspect_batch(project, [page, search]),
            [read_source(project, page), search_source(project, search)],
        )
        with self.assertRaises(PermissionError):
            await inspect_batch(project, [page, EvidenceRead(artifact_id="outside")])

    async def test_actual_preflight_overlaps_and_stops_at_the_join(self):
        started, selected = asyncio.Event(), asyncio.Event()
        request = AIRequest(
            "test",
            (),
            (AISource(UUID(int=1), "cases", "test_case_baseline", "text/plain", ""),),
            RequirementOutput,
            "base",
            "v1",
            "medium",
        )
        scope = SimpleNamespace(
            task=SimpleNamespace(task_id="TASK-001"),
            previous=None,
            revision_fingerprint=None,
            completed_task_ids=(),
        )
        full_plan = SimpleNamespace(test_dependencies=[])

        async def prepare(*args):
            started.set()
            await selected.wait()
            raise ValueError("audit refused")

        async def choose(*args, **kwargs):
            await started.wait()
            selected.set()
            return object()

        async with AsyncExitStack() as stack:
            mocks = dict(
                initial_request=lambda _: request,
                _repository_request=lambda *_: (request, None, None),
                open_build_decisions=lambda _: [],
                source_contract=lambda *_, active_task_ids: (full_plan, set()),
                deferred_acceptance_cases=lambda *_: {},
                assess_readiness=AsyncMock(return_value=None),
                _readiness_request=lambda *_: request,
                _task_plan=prepare,
                select_runtime=choose,
                image_identity=AsyncMock(),
            )
            stack.enter_context(patch.multiple(drafting, **mocks))
            stack.enter_context(
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2)
            )
            with self.assertRaisesRegex(ValueError, "audit refused"):
                await asyncio.wait_for(
                    drafting._draft_build(
                        AsyncMock(),
                        SimpleNamespace(additional=[]),
                        SimpleNamespace(AIAE_BUILD_ROOT=Path(".")),
                        None,
                        stack,
                        task_scope=scope,
                        replacement_base_sha=None,
                        replacement_seed=None,
                    ),
                    1,
                )
            mocks["image_identity"].assert_not_awaited()


class MemoryAndModelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.request = AIRequest(
            "draft",
            (),
            (
                AISource(
                    UUID(int=1),
                    "story",
                    "context",
                    "text/plain",
                    "Approved short story",
                ),
            ),
            RequirementOutput,
            "base",
            "v1",
            "medium",
        )

    async def test_small_story_keeps_design_reasoning_and_cache_is_model_scoped(
        self,
    ):
        provider = AsyncMock()
        output = requirements_result(UUID(int=1)).output.requirements[0]
        result = _agent_result(output, "r")
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_response"),
            result,
            result,
        ]
        options = dict(
            routine=True, storage=MemoryArtifactStorage(), checkpoint_scope="scope"
        )
        with (
            patch.object(gemini_config, "GEMINI_ROUTINE_MODEL", "small"),
            patch.object(gemini_config, "GEMINI_ROUTINE_THINKING_LEVEL", "low"),
        ):
            await generate_chunk(provider, self.request, **options)
            await generate_chunk(provider, self.request, **options)
            self.assertEqual(provider.generate.await_count, 2)
            with patch.object(gemini_config, "GEMINI_ROUTINE_MODEL", "other"):
                await generate_chunk(provider, self.request, **options)
        calls = [c.args[0] for c in provider.generate.await_args_list]
        self.assertEqual(
            [(r.model, r.thinking_level) for r in calls],
            [("small", "medium"), ("base", "medium"), ("other", "medium")],
        )
        self.assertTrue(calls[1].recovery)

    def test_routine_test_case_writer_can_still_use_low_reasoning(self):
        request = replace(self.request, response_schema=TestCaseBaselineOutput)
        with patch.object(gemini_config, "GEMINI_ROUTINE_THINKING_LEVEL", "low"):
            self.assertEqual(_routine_draft(request).thinking_level, "low")
            larger = replace(
                request,
                sources=(
                    replace(
                        request.sources[0],
                        content="x" * (gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES + 10),
                    ),
                ),
            )
            self.assertEqual(_routine_draft(larger).thinking_level, "low")

    def test_draft_policy_can_be_disabled_without_changing_other_routes(self):
        with (
            patch.object(gemini_config, "GEMINI_ROUTINE_MODEL", None),
            patch.object(gemini_config, "GEMINI_ROUTINE_THINKING_LEVEL", "inherit"),
        ):
            self.assertEqual(_routine_draft(self.request), self.request)
        with patch.object(gemini_config, "GEMINI_ROUTINE_MODEL", "small"):
            unrelated = replace(self.request, response_schema=Keys)
            self.assertIs(_routine_draft(unrelated), unrelated)

    def test_adaptive_policy_preserves_high_large_binary_and_recovery_requests(self):
        source = self.request.sources[0]
        with patch.object(gemini_config, "GEMINI_ROUTINE_MODEL", "small"):
            for request in (
                replace(self.request, thinking_level="high"),
                replace(self.request, recovery=True),
                replace(self.request, sources=(replace(source, content=b"binary"),)),
                replace(
                    self.request,
                    sources=(
                        replace(
                            source,
                            content="x" * gemini_config.GEMINI_EVIDENCE_CHUNK_BYTES,
                        ),
                    ),
                ),
            ):
                self.assertIs(_routine_draft(request), request)

    def test_replay_rechecks_file_identity_and_budget_and_cannot_mutate_cache(self):
        history = ToolHistory()
        project = coding_project()
        project.files[0].content = "line\n" * 350
        page = read_source(project, SourceRead(path="sample.py", line_count=200))
        raw = json.dumps({"reads": [page]})
        observation = CodingObservation(
            sequence=1,
            source_sha256="saved",
            decision="continue",
            observations_json=raw,
            latency_ms=0,
        )
        session = CodingSession(observations=[observation])

        def current(limit):
            return _recent_tool_results(
                session, project, history=history, budget=limit
            )[0]["observations"]

        current(5000)["reads"].clear()
        self.assertEqual(current(5000)["reads"], [page])
        self.assertLess(len(current(900)["reads"][0]["text"]), len(page["text"]))
        project.files[0].content = "changed"
        self.assertEqual(current(5000)["reads"], [{"superseded_read": "sample.py"}])
        self.assertEqual(session.observations[0].observations_json, raw)
