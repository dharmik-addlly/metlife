"""Regression checks for Build optimizations on isolated, synthetic inputs."""

import asyncio
import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.contracts import output_progress
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.build.coding_contracts import CodingTurn, SourceRead, SourceSearch
from core.v1.services.build.coding_tools import SourceIndex, read_source, search_source
from core.v1.services.build.coding_workspace import CodingWorkspace
from core.v1.services.build.editing import FileEdit, _generate_local_edit
from core.v1.services.build.inspection import inspect_batch
from core.v1.services.build.structured_generation import BuildProvider, generate_checked
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    execution_profile,
    select_adaptive_request,
)
from scripts.benchmark_build_requests import fixture
from tests.agent_stream_results import _agent_result
from tests.test_coding_workspace import coding_profile, coding_project
from tests.test_gemini_provider import FakeCandidate, FakeResponse
from utils.v1.errors import ProviderUnavailableError


class LatencyTests(unittest.IsolatedAsyncioTestCase):
    @patch.object(gemini_config, "GEMINI_ROUTINE_THINKING_LEVEL", "low")
    async def test_nested_plan_correction_retains_constraints_and_approved_edits(self):
        request = replace(
            fixture()[2], response_schema=CodingTurn, thinking_level="medium"
        )
        client = AsyncMock()
        original = {
            "decision": "continue",
            "plan": [{"action": "check", "objective": "x" * 161}],
            "commands": [2],
        }

        async def generate(req):
            if req.response_schema is CodingTurn:
                parse_response(json.dumps(original), CodingTurn)
            self.assertEqual(set(req.response_schema.model_fields), {"plan"})
            self.assertEqual(req.thinking_level, "low")
            with self.assertRaises(StructuredResponseError):
                parse_response(
                    json.dumps({"plan": original["plan"]}), req.response_schema
                )
            result = parse_response(
                '{"plan":[{"action":"check","objective":"Test output"}]}',
                req.response_schema,
            )
            return _agent_result(result, "ok")

        client.generate.side_effect = generate
        output = await generate_checked(
            client, request, lambda _: None, editable_notes=frozenset({"plan"})
        )
        self.assertEqual(output.commands, [2])
        self.assertEqual(output.plan[0].objective, "Test output")
        self.assertEqual(client.generate.await_count, 2)

    async def test_oversized_note_retries_only_the_note_and_revalidates_the_action(
        self,
    ):
        request = replace(fixture()[2], response_schema=CodingTurn)
        data = dict(
            decision="continue",
            handoff="x" * 601,
            memory="other private notes",
            commands=[1],
            patch={
                "edits": [dict(path="app.py", old_text="a", new_text="private patch")]
            },
        )
        calls = []

        async def generate(req):
            calls.append(req)
            if len(calls) == 1:
                parse_response(json.dumps(data), CodingTurn)
            self.assertFalse(req.sources)
            self.assertTrue(req.recovery)
            self.assertNotIn("private", str(req.messages))
            self.assertEqual(set(req.response_schema.model_fields), {"handoff"})
            corrected = parse_response('{"handoff":"smaller"}', req.response_schema)
            return _agent_result(corrected, "ok")

        client = AsyncMock()
        client.generate.side_effect = generate
        validate = AsyncMock()
        result = await generate_checked(
            client, request, validate, editable_notes=frozenset({"handoff"})
        )
        self.assertEqual(
            result, CodingTurn.model_validate(data | {"handoff": "smaller"})
        )
        validate.assert_awaited_once_with(result)
        self.assertEqual(len(calls), 2)

    async def test_rejected_note_correction_keeps_the_original_actions_local(self):
        request = replace(fixture()[2], response_schema=CodingTurn)
        client = AsyncMock()

        async def generate(req):
            attempt = client.generate.await_count
            if attempt == 1:
                parse_response(
                    json.dumps(
                        dict(decision="continue", commands=[1], handoff="x" * 601)
                    ),
                    CodingTurn,
                )
            self.assertFalse(req.sources)
            self.assertEqual(set(req.response_schema.model_fields), {"handoff"})
            if attempt == 2:
                parse_response(
                    '{"handoff":"small", "commands":[3]}', req.response_schema
                )
            return _agent_result(req.response_schema(handoff="fixed"), "repaired")

        client.generate.side_effect = generate
        result = await generate_checked(
            client, request, lambda _: None, editable_notes=frozenset({"handoff"})
        )
        self.assertEqual(result.commands, [1])
        self.assertEqual(result.handoff, "fixed")
        self.assertEqual(client.generate.await_count, 3)

    @patch.object(agent_run_config, "AIAE_CORRECTION_ATTEMPTS", 1)
    async def test_note_repair_cannot_add_commands_or_exceed_attempt_budget(self):
        request = replace(fixture()[2], response_schema=CodingTurn)
        client = AsyncMock()
        calls = []

        async def generate(req):
            calls.append(req)
            if len(calls) == 1:
                parse_response(
                    json.dumps(dict(decision="continue", handoff="x" * 601)), CodingTurn
                )
            parse_response('{"handoff":"small", "commands":[3]}', req.response_schema)

        client.generate.side_effect = generate
        validate = AsyncMock()
        with self.assertRaises(StructuredResponseError):
            await generate_checked(
                client, request, validate, editable_notes=frozenset({"handoff"})
            )
        self.assertEqual(len(calls), 1)
        calls.clear()
        with self.assertRaises(StructuredResponseError):
            await generate_checked(
                client,
                request,
                validate,
                editable_notes=frozenset({"handoff"}),
                max_attempts=2,
            )
        self.assertEqual(len(calls), 2)
        validate.assert_not_awaited()

    def test_adaptive_choices_learn_failure_cost_within_the_same_route(self):
        request = replace(
            fixture()[2], response_schema=CodingTurn, thinking_level="low"
        )
        alternative = replace(request, thinking_level="medium")
        journal = WorkflowObservations()
        provider = BuildProvider(ObservedProvider(AsyncMock(), journal), [])

        def observe(current, latency, error=None, **changes):
            profile = payload_components(current)
            journal._record_timing(
                dict(
                    **profile,
                    request_bytes=sum(profile.values()),
                    input_tokens=sum(profile.values()) // 2,
                    output_tokens=3000,
                    model=current.model,
                    step="CodingTurn",
                    thinking_level=current.thinking_level,
                    stage="generation",
                    prompt_version=current.prompt_version,
                    kind="model_request",
                    status="failed" if error else "completed",
                    error_code=error,
                    latency_ms=latency,
                    id=str(len(journal._timings)),
                    **changes,
                )
            )

        for _ in range(6):
            observe(request, 8000)
            observe(alternative, 2000, "provider_invalid_response")
            observe(alternative, 50, provider="saved-draft")
        self.assertIs(select_adaptive_request(provider, request, alternative), request)
        for _ in range(8):
            observe(request, 120000, "provider_timeout")
            observe(alternative, 2000)
        self.assertIs(
            select_adaptive_request(provider, request, alternative), alternative
        )
        profile = execution_profile(provider, alternative)
        self.assertAlmostEqual(profile.bytes_per_token, 2, places=2)
        self.assertEqual(profile.output_tokens, 3000)
        for unseen in (
            replace(request, model="unseen"),
            replace(request, prompt_version="v-next"),
            replace(request, system_instruction="new" * 200000),
        ):
            self.assertIsNone(execution_profile(provider, unseen).bytes_per_token)
            self.assertIs(
                select_adaptive_request(provider, unseen, alternative), unseen
            )

    async def test_known_bad_optional_model_is_bypassed_without_extra_calls(self):
        request = replace(
            fixture()[2], response_schema=FileEdit, sources=(), thinking_level="medium"
        )
        source = AsyncMock()
        result = _agent_result(
            FileEdit(path="app.py", old_text="a", new_text="b"), "ok"
        )
        source.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_request"),
            result,
            result,
        ]
        provider = ObservedProvider(source, WorkflowObservations())
        with (
            patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_BUILD_ROUTINE_MODEL", "fast-edit"),
        ):
            await _generate_local_edit(provider, request)
            await _generate_local_edit(provider, request)
        self.assertEqual(
            [call.args[0].model for call in source.generate.await_args_list],
            ["fast-edit", request.model, request.model],
        )

    async def test_only_adaptive_local_edits_take_the_routine_model(self):
        request = replace(
            fixture()[2], response_schema=FileEdit, sources=(), thinking_level="medium"
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_invalid_request"),
            "ok",
        ]
        with (
            patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_BUILD_ROUTINE_MODEL", "fast-edit"),
        ):
            self.assertEqual(await _generate_local_edit(provider, request), "ok")
            first, fallback = [
                call.args[0] for call in provider.generate.await_args_list
            ]
            self.assertEqual((first.model, first.thinking_level), ("fast-edit", "low"))
            self.assertEqual(fallback, request)
            provider.generate.side_effect = ProviderUnavailableError("provider_timeout")
            with self.assertRaises(ProviderUnavailableError):
                await _generate_local_edit(provider, request)
            self.assertEqual(provider.generate.await_count, 3)
            provider.generate.side_effect = None
            high = replace(request, thinking_level="high")
            await _generate_local_edit(provider, high)
            provider.generate.assert_awaited_with(high)

    async def test_source_index_reuses_unchanged_files_and_drops_deleted_paths(self):
        project = coding_project()
        sample = project.files[0]
        project.files.append(sample.model_copy(update={"path": "other.py"}))
        index = SourceIndex(project)
        read = SourceRead(path="sample.py")
        search = SourceSearch(text="return")
        page = read_source(project, read)
        self.assertEqual(
            await inspect_batch(index, [read, search]),
            [page, search_source(project, search)],
        )
        sample.content = "return 2\r\nreturn 3\n"
        updated = SourceIndex(project, index)
        self.assertIs(index.files["other.py"], updated.files["other.py"])
        self.assertEqual(read_source(index, read), page)
        self.assertEqual(read_source(updated, read), read_source(project, read))
        self.assertEqual(updated.inventory(), {"sample.py": 2, "other.py": 1})
        project.files.pop()
        with self.assertRaises(ValueError):
            search_source(
                SourceIndex(project, updated),
                SourceSearch(text="a", paths=["other.py"]),
            )

    async def test_partial_output_is_counted_per_call_without_exposing_text(self):
        events = []
        request = replace(fixture()[2], response_schema=CodingTurn)

        class Interrupted:
            async def generate(self, request):
                async def frames():
                    yield FakeResponse(
                        None, text="private", candidates=[FakeCandidate()]
                    )
                    await asyncio.sleep(0)
                    yield FakeResponse(
                        None, text=" payload", candidates=[FakeCandidate()]
                    )
                    raise ConnectionError

                await GeminiAIProvider._collect_stream(frames(), CodingTurn, None)

        async def stream(task_id):
            provider = BuildProvider(
                Interrupted(), [], task_id=task_id, progress=events.append
            )
            with self.assertRaises(ConnectionError):
                await provider.generate(request)
            self.assertIsNone(output_progress.get())

        await asyncio.gather(stream("TASK-001"), stream("TASK-002"))
        self.assertEqual([row["task_id"] for row in events], ["TASK-001", "TASK-002"])
        for event in events:
            self.assertEqual(event["step"], "coding_output")
            self.assertIn("7 characters", event["message"])
            self.assertNotIn("private", str(event))

    async def test_warmup_starts_once_without_running_or_staging_source(self):
        with TemporaryDirectory() as tmp:
            workspace = CodingWorkspace(coding_profile(), "fixture", Path(tmp))
            module = "core.v1.services.build.coding_workspace."
            with (
                patch(
                    module + "run_container", AsyncMock(return_value=(0, False, ""))
                ) as run,
                patch(module + "remove_container", AsyncMock()) as remove,
            ):
                workspace.prewarm(30)
                workspace.prewarm(30)
                await workspace.start(30)
                run.assert_awaited_once()
                self.assertFalse(workspace.prepared)
                self.assertFalse((Path(tmp) / "project/coding-input.json").exists())
                await workspace.close()
                remove.assert_awaited_once_with(workspace.name)

    async def test_failed_prewarm_does_not_poison_the_first_requested_check(self):
        with TemporaryDirectory() as tmp:
            workspace = CodingWorkspace(coding_profile(), "fixture", Path(tmp))
            module = "core.v1.services.build.coding_workspace."
            with (
                patch(
                    module + "run_container",
                    AsyncMock(
                        side_effect=[(1, False, "startup failed"), (0, False, "")]
                    ),
                ) as launch,
                patch(module + "remove_container", AsyncMock()) as remove,
            ):
                workspace.prewarm(30)
                try:
                    self.assertEqual(await workspace.start(30), (0, False, ""))
                    self.assertEqual(launch.await_count, 2)
                    remove.assert_awaited_once_with(workspace.name)
                finally:
                    await workspace.close()

    async def test_close_cancels_and_drains_unclaimed_warmup(self):
        started = asyncio.Event()
        ended = asyncio.Event()

        async def launch(*args, **kwargs):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                ended.set()

        with TemporaryDirectory() as tmp:
            workspace = CodingWorkspace(coding_profile(), "fixture", Path(tmp))
            module = "core.v1.services.build.coding_workspace."
            with (
                patch(module + "run_container", launch),
                patch(module + "remove_container", AsyncMock()) as remove,
            ):
                workspace.prewarm(30)
                await asyncio.wait_for(started.wait(), 1)
                await asyncio.wait_for(workspace.close(), 1)
                self.assertTrue(ended.is_set())
                remove.assert_awaited_once_with(workspace.name)
