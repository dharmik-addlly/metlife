"""Regression checks for incremental Build scheduling and prompt scope."""

import asyncio
import json
import unittest
from threading import Barrier
from types import SimpleNamespace

from core.v1.services.build.coding_agent import _inspected_lines, _recent_tool_results
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    SourceRead,
)
from core.v1.services.build.coding_tools import read_source
from core.v1.services.build.drafting import _review_with_probe
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.profile_harness import _check_groups, _run_group
from core.v1.services.build.runtime_selection import same_runtime
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.source_evidence import INLINE_SOURCE_BUDGET, SourceEvidence
from core.v1.services.build.task_scope import coding_task, missing_task_operations
from core.v1.services.build.validation import source_contract
from core.v1.services.build.verification_strength import _challenge_suite
from core.v1.services.planning.schemas import TaskCriterion
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import project, verification


class ConcurrentReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_call_retains_cached_input_without_inventing_zero(self):
        from dataclasses import replace
        from unittest.mock import AsyncMock

        from core.v1.services.build.runtime_selection import initial_request
        from core.v1.services.build.structured_generation import (
            BuildProvider,
            reported_total,
        )
        from tests.agent_stream_results import _agent_result
        from tests.build_fixture import build_evidence

        request = initial_request(build_evidence())
        provider = AsyncMock()
        meter = BuildProvider(provider, [])
        for count in [None, 0, 8]:
            provider.generate.return_value = replace(
                _agent_result(verification(), "test"), cached_input_token_count=count
            )
            await meter.generate(request)
        counts = [call.cached_input_tokens for call in meter.calls]
        self.assertEqual(counts, [None, 0, 8])
        self.assertIsNone(reported_total(counts[:1]))
        self.assertEqual(reported_total(counts[:2]), 0)
        self.assertEqual(reported_total(counts), 8)

    async def test_review_and_probe_overlap_and_wait_for_both(self):
        started = asyncio.Event()
        approved = asyncio.Event()
        calls = []

        async def probe():
            started.set()
            await approved.wait()
            return ["experiment"]

        async def review():
            await started.wait()
            approved.set()
            return True

        async with asyncio.timeout(2):
            result = await _review_with_probe(
                review, probe, lambda code, msg: calls.append(code)
            )
        self.assertEqual(result, (True, ["experiment"]))
        self.assertEqual(calls, ["code_review_passed", "sensitivity"])

    async def test_rejection_drains_probe_before_returning(self):
        started = asyncio.Event()
        finished = asyncio.Event()

        async def probe():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                finished.set()

        async def review():
            await started.wait()
            return False

        async with asyncio.timeout(2):
            result = await _review_with_probe(review, probe, lambda *_: self.fail())
        self.assertEqual(result, (False, None))
        self.assertTrue(finished.is_set())

    async def test_probe_failure_cannot_become_a_pass(self):
        async def probe():
            raise ValueError("probe failed")

        async def review():
            return True

        with self.assertRaisesRegex(ValueError, "probe failed"):
            await _review_with_probe(review, probe, lambda *_: None)
        self.assertEqual(
            await _review_with_probe(review, None, lambda *_: None), (True, None)
        )


class IncrementalBuildTests(unittest.TestCase):
    def test_coding_prompt_retains_exact_outcome_links_without_repeating_text(self):
        plan, _ = source_contract(build_evidence())
        task = plan.plan.tasks[0]
        outcomes = [
            "Return the approved record with its version after saving.",
            "Prevent stale changes and keep the user's local edits.",
        ]
        task.acceptance_criteria = outcomes
        task.source_criteria = [
            TaskCriterion(
                requirement_id=task.requirement_ids[0],
                source_quote="Édition",
                acceptance_criteria=outcomes[::-1],
            )
        ]
        original = task.model_dump_json()
        compact = coding_task(task)
        self.assertLess(len(compact), len(original))
        self.assertEqual(task.model_dump_json(), original)
        brief = json.loads(compact)
        link = brief["source_criteria"][0]
        self.assertEqual(link["source_quote"], "Édition")
        self.assertEqual(link["requirement_id"], task.requirement_ids[0])
        indexes = link["acceptance_criteria_indexes_zero_based"]
        self.assertEqual(
            [brief["acceptance_criteria"][i] for i in indexes], outcomes[::-1]
        )
        task.source_criteria[0].acceptance_criteria.append("Additional evidence")
        self.assertEqual(coding_task(task), task.model_dump_json())

    def test_nested_routes_resolve_aliased_mounts_without_running_source(self):
        suite = verification(
            "def test_home():\n"
            '    client.get("/api/v1/tasks")\n'
            '    client.post("/api/v1/tasks")\n'
        )
        suite.contract = "GET and POST /api/v1/tasks"
        source = project()
        root = ProjectFile(
            path="backend/api/router.py",
            content=(
                "from .tasks import router as tasks_router\n"
                'api = APIRouter(prefix="/api")\n'
                'api.include_router(tasks_router, prefix="/v1")\n'
            ),
        )
        source.files.extend(
            [
                root,
                ProjectFile(
                    path="backend/api/tasks.py",
                    content=(
                        'router = APIRouter(prefix="/tasks")\n'
                        '@router.get("")\n'
                        "async def show(): pass\n"
                    ),
                ),
            ]
        )
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )
        self.assertEqual(
            missing_task_operations(previous, suite, {"TC-001"}), ["POST /api/v1/tasks"]
        )
        root.content += "api.include_router(api)\n"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])

    def test_numbered_snapshot_respects_cap_and_omits_assets(self):
        source = project()
        source.files.append(
            ProjectFile(path="prototype.html", content="private prototype" * 9000)
        )
        small = SourceEvidence(source, inline_budget=INLINE_SOURCE_BUDGET)
        self.assertIn("4| start(", small.initial_context([]))
        self.assertNotIn("private prototype", small.inline_source)
        limit = len(small.inline_source) - 1
        self.assertFalse(SourceEvidence(source, inline_budget=limit).inline_source)
        self.assertFalse(SourceEvidence(source).inline_source)

    def test_route_hint_only_for_new_cases_with_approved_operations(self):
        suite = verification(
            "def test_home():\n"
            '    client.get(f"/api/items/{key}")\n'
            '    client.delete(f"/api/items/{key}")\n'
            '    client.post("/api/unapproved")\n'
        )
        suite.contract = "GET and DELETE /api/items/{id}"
        source = project()
        routes = ProjectFile(
            path="backend/api.py",
            content=(
                'items = APIRouter(prefix="/api/items")\n'
                '@items.get("/{item_id}")\n'
                "async def show(item_id): pass\n"
            ),
        )
        source.files.append(routes)
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )
        self.assertEqual(
            missing_task_operations(previous, suite, {"TC-001"}),
            ["DELETE /api/items/{parameter}"],
        )
        self.assertEqual(missing_task_operations(previous, suite, set()), [])
        routes.content += '@items.delete("/{item_id}")\ndef remove(item_id): pass\n'
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])
        routes.content = "register_all_routes(app)"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])
        routes.content = "invalid Python"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])

    def test_scheduling_change_preserves_source_but_invalidates_checks(self):
        original = build_test_profile()
        new = original.model_copy(
            update={
                "build_cpus": 2,
                "parallel_installs": True,
                "parallel_static_checks": True,
                "verification_batch_size": 5,
            }
        )
        previous = SimpleNamespace(runtime=original)
        self.assertTrue(same_runtime(previous, new))
        self.assertNotEqual(profile_hash(original), profile_hash(new))
        self.assertFalse(
            same_runtime(previous, new.model_copy(update={"commands": []}))
        )

    def test_project_cpu_limit_is_bounded_and_opt_in(self):
        from pathlib import Path

        from core.v1.services.build.profile_runner import ProfileBuildRunner

        profile = build_test_profile()
        for cpus in (1, 2):
            configured = profile.model_copy(update={"build_cpus": cpus})
            cmd = ProfileBuildRunner(configured, "image", 60).command(
                Path("project"), "test"
            )
            self.assertIn(f"--cpus={cpus}", cmd)
        self.assertNotIn("build_cpus", profile.model_dump())
        with self.assertRaises(ValueError):
            type(profile).model_validate({**profile.model_dump(), "build_cpus": 3})

    def test_install_parallelism_is_opt_in_and_respects_setup_and_failures(self):
        commands = [
            dict(stage=stage, cwd=directory)
            for stage, directory in [
                ("setup", "."),
                ("install", "."),
                ("install", "frontend"),
                ("install", "frontend"),
                ("lint", "frontend"),
                ("test", "."),
            ]
        ]
        self.assertEqual(
            list(_check_groups(commands, True)), [[cmd] for cmd in commands]
        )
        groups = list(_check_groups(commands, True, parallel_installs=True))
        self.assertEqual([len(g) for g in groups], [1, 2, 1, 1, 1])
        barrier = Barrier(2, timeout=2)

        def run(cmd):
            barrier.wait()
            return 3 if cmd["cwd"] == "frontend" else 0

        self.assertEqual(_run_group(groups[1], run), [0, 3])

    def test_independent_static_checks_overlap_and_keep_failure_order(self):
        commands = [
            dict(stage=stage, cwd=path)
            for stage, path in (
                ("install", "."),
                ("lint", "."),
                ("lint", "frontend"),
                ("typecheck", "."),
                ("build", "frontend"),
                ("test", "."),
            )
        ]
        groups = list(_check_groups(commands, True))
        self.assertEqual([len(group) for group in groups], [1, 3, 1, 1])
        self.assertEqual(
            list(_check_groups(commands, False)), [[cmd] for cmd in commands]
        )
        rendezvous = Barrier(2, timeout=3)

        def execute(cmd):
            if cmd["stage"] == "lint":
                rendezvous.wait()
                return 1 if cmd["cwd"] == "." else 0
            self.assertEqual(rendezvous.n_waiting, 0)
            return 2

        self.assertEqual(_run_group(groups[1], execute), [1, 0, 2])

    def test_inspection_memory_invalidates_changed_pages_and_keeps_journal(self):
        source = project()
        read = read_source(source, SourceRead(path="app.py", line_count=2))
        saved = json.dumps({"reads": [read]})
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=1,
                    source_sha256="old",
                    decision="read",
                    observations_json=saved,
                    latency_ms=0,
                )
            ]
        )
        self.assertEqual(_inspected_lines(session, source), {"app.py": [[1, 2]]})
        source.files[1].content += "\n"
        self.assertEqual(
            _recent_tool_results(session, source)[0]["observations"]["reads"], [read]
        )
        source.files[0].content += "\n"
        self.assertEqual(_inspected_lines(session, source), {})
        self.assertEqual(
            _recent_tool_results(session, source)[0]["observations"]["reads"],
            [{"superseded_read": "app.py"}],
        )
        self.assertEqual(session.observations[0].observations_json, saved)

    def test_challenge_prompt_limits_partitions_without_changing_executable_suite(self):
        suite = verification()
        suite.files[0].path = "part-000/test_http.py"
        suite.files.extend(
            suite.files[0].model_copy(update={"path": path, "content": "# helper"})
            for path in ("part-000/helper.py", "shared.py", "part-001/test_other.py")
        )
        original = suite.model_dump_json()
        self.assertEqual(
            [file.path for file in _challenge_suite(suite).files],
            ["part-000/test_http.py", "part-000/helper.py", "shared.py"],
        )
        self.assertEqual(suite.model_dump_json(), original)
        suite.cases[0].test_name = "test_unknown"
        self.assertIs(_challenge_suite(suite), suite)
