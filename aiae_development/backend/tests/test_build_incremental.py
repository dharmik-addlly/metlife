"""Regression checks for incremental Build scheduling and prompt scope."""

import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace

from core.v1.services.build.coding_agent import (
    _inspected_lines,
    _recent_tool_results,
    _reconcile_write,
    _record_write,
    _repeated_batch,
)
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
    SourceRead,
)
from core.v1.services.build.coding_tools import read_source
from core.v1.services.build.drafting import _finish_validator, _review_with_probe
from core.v1.services.build.native_contract import acceptance_durations, profile_hash
from core.v1.services.build.profile_harness import _check_groups, _run_group
from core.v1.services.build.profile_runner import _acceptance_lanes
from core.v1.services.build.runtime_selection import same_runtime
from core.v1.services.build.schemas import BuildReview, ProjectFile
from core.v1.services.build.source_evidence import INLINE_SOURCE_BUDGET, SourceEvidence
from core.v1.services.build.task_scope import (
    coding_task,
    missing_route_declarations,
    missing_task_operations,
)
from core.v1.services.build.validation import files_hash, source_contract
from core.v1.services.build.verification_strength import _challenge_suite
from core.v1.services.planning.schemas import TaskCriterion
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile
from tests.test_build import project, verification


class ConcurrentReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_untouched_review_target_warns_once_on_matching_source(self):
        from unittest.mock import AsyncMock

        app = project()
        changed = app.model_copy(deep=True)
        changed.files[1].content += "\n# Updated test\n"
        review = BuildReview(
            attempt=1,
            project_sha256=files_hash(app.files),
            assessment={
                "summary": "Missing permission check",
                "verdict": "needs_attention",
                "findings": [
                    {
                        "severity": "high",
                        "path": "app.py",
                        "evidence": "Missing guard",
                        "recommendation": "Check permissions",
                    }
                ],
            },
        )
        validate = AsyncMock()
        inputs = (validate, build_test_profile(), verification(), set())
        guard = _finish_validator(*inputs, reviewed=app, review=review)
        with self.assertRaisesRegex(ValueError, "unchanged files: app.py"):
            await guard(changed)
        await guard(changed)
        self.assertEqual(validate.await_count, 2)
        await _finish_validator(*inputs, reviewed=changed, review=review)(changed)
        await _finish_validator(*inputs, reviewed=app, review=review)(project(403))

    async def test_route_warning_only_once_and_validation_still_runs(self):
        from unittest.mock import AsyncMock

        profile = build_test_profile().model_copy(update={"id": "react-fastapi"})
        suite = verification("def test_home():\n    client.post('/api/items')\n")
        suite.contract = "POST /api/items"
        app = project()
        app.files.append(
            ProjectFile(
                path="backend/api.py",
                content='@router.get("/api/items")\ndef read(): pass\n',
            )
        )
        validate = AsyncMock()
        guard = _finish_validator(validate, profile, suite, {"TC-001"})
        with self.assertRaisesRegex(ValueError, "POST /api/items"):
            await guard(app)
        await guard(app)
        self.assertEqual(validate.await_count, 2)
        self.assertIs(_finish_validator(validate, profile, suite, set()), validate)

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
    def test_parallel_acceptance_balances_native_times_and_keeps_priority(self):
        times = acceptance_durations(
            {
                "acceptance/acceptance.xml": (
                    '<testsuite><testcase name="slow" time="8"/>'
                    '<testcase name="fast" time="2"/></testsuite>'
                ),
                "acceptance/acceptance-2.xml": (
                    '<testsuite><testcase name="medium" time="5"/>'
                    '<testcase name="retry" time="1"/></testsuite>'
                ),
                "developer/backend.xml": (
                    '<testsuite><testcase name="fast" time="99"/></testsuite>'
                ),
            }
        )
        names = ["slow", "fast", "medium", "retry"]
        first, second = _acceptance_lanes(names, ("retry",), times)
        self.assertEqual(first, ["slow"])
        self.assertEqual(second, ["retry", "fast", "medium"])
        self.assertCountEqual(first + second, names)
        self.assertEqual(_acceptance_lanes(names, (), None), (names[::2], names[1::2]))

    def test_resume_only_records_confirmed_write_once_without_passing_checks(self):
        source = project()
        turn = CodingTurn(decision="finish", rationale="save", draft=source)
        with TemporaryDirectory() as root:
            path = Path(root) / "journal.json"
            _record_write(CodingSession(), path, source, turn)
            saved = path.read_bytes()
        session = CodingSession.model_validate_json(saved)
        _reconcile_write(session, source)
        _reconcile_write(session, source)
        (result,) = session.observations
        self.assertEqual(result.decision, "continue")
        self.assertEqual(
            set(json.loads(result.observations_json)), {"draft", "interrupted"}
        )
        source.files[0].content += "\n"
        for other in (source, None):
            stale = CodingSession.model_validate_json(saved)
            _reconcile_write(stale, other)
            self.assertFalse(stale.observations)
            self.assertIsNone(stale.pending_write)

    def test_repeat_detection_handles_shifted_typescript_pages_and_changes(self):
        source = project()
        source.files = [ProjectFile(path="app.ts", content="a\nb\nc\nd\n")]
        page = read_source(source, SourceRead(path="app.ts", line_count=3))
        prior = (
            {
                "source_sha256": "old",
                "observations_json": json.dumps({"reads": [page]}),
            },
        )

        def repeated(start):
            read = read_source(
                source, SourceRead(path="app.ts", start_line=start, line_count=2)
            )
            return _repeated_batch("current", {"reads": [read]}, prior, CodingSession())

        self.assertTrue(repeated(2))
        self.assertFalse(repeated(3))
        source.files[0].content += "e\n"
        self.assertFalse(repeated(2))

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
        for directive in (
            "from . import tasks as feature",
            "from backend.api import tasks as feature",
        ):
            with self.subTest(directive=directive):
                root.content = (
                    f"{directive}\n"
                    'api = APIRouter(prefix="/api")\n'
                    'api.include_router(feature.router, prefix="/v1")\n'
                )
                self.assertEqual(
                    missing_task_operations(previous, suite, {"TC-001"}),
                    ["POST /api/v1/tasks"],
                )
        known = root.content
        root.content += "api.include_router(resolve().router)\n"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])
        root.content = known + "api.include_router(api)\n"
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
        self.assertEqual(
            missing_route_declarations(source, suite, {"TC-001"}),
            ["DELETE /api/items/{parameter}"],
        )
        self.assertEqual(missing_route_declarations(source, suite, set()), [])
        routes.content += '@items.delete("/{item_id}")\ndef remove(item_id): pass\n'
        self.assertEqual(missing_route_declarations(source, suite, {"TC-001"}), [])
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])
        routes.content = "register_all_routes(app)"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])
        routes.content = "invalid Python"
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])

    def test_focus_hints_preserve_public_keyboard_controls_only(self):
        suite = verification(
            "def test_home():\n"
            """    field = page.locator("[data-field='next_action']")\n"""
            "    field.focus()\n"
            """    page.locator("[data-action='open-detail']").first.press('Enter')\n"""
            """    page.locator("[data-field='private']").is_visible()\n"""
            """    page.locator("[data-field='unlisted']").focus()\n"""
            """    other = page.locator("[data-field='stale']")\n"""
            "    other = unknown\n"
            "    other.focus()\n"
        )
        suite.contract = (
            """[data-field="next_action"] [data-action="open-detail"] """
            """[data-field="private"] [data-field="stale"]"""
        )
        source = project()
        source.files.append(
            ProjectFile(path="frontend/src/App.tsx", content="<main />")
        )
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )
        self.assertEqual(
            missing_task_operations(previous, suite, {"TC-001"}),
            ["[data-action='open-detail']", "[data-field='next_action']"],
        )

    def test_only_positive_actions_on_contracted_controls_hint_new_work(self):
        suite = verification(
            "def test_home():\n"
            '    page.locator("#existing").click()\n'
            '    page.locator("#delete").click()\n'
            '    page.locator("#unlisted").click()\n'
            '    assert page.locator("#private").count() == 0\n'
        )
        suite.contract = "Controls #existing, #delete and #private"
        source = project()
        source.files.append(
            ProjectFile(path="frontend/src/App.tsx", content='<button id="existing" />')
        )
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )
        self.assertEqual(
            missing_task_operations(previous, suite, {"TC-001"}), ["#delete"]
        )
        self.assertEqual(missing_task_operations(previous, suite, set()), [])

    def test_contracted_attributes_and_named_developer_checks_hint_coding_first(self):
        suite = verification(
            "def test_home(assert_developer_result):\n"
            """    page.locator("[data-action='return-g1']").click()\n"""
            """    page.locator("[name='query']").fill('abc')\n"""
            """    page.locator("[data-testid='unlisted']").check()\n"""
            """    assert page.locator("[data-testid='gone']").count() == 0\n"""
            """    assert_developer_result("backend.xml", "test_invalid_draft")\n"""
        )
        suite.contract = (
            """[data-action="return-g1"], [name='query'], [data-testid='gone']"""
        )
        source = project()
        component = ProjectFile(
            path="frontend/src/App.tsx", content='<input name="query"/>'
        )
        source.files.append(component)
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )
        self.assertEqual(
            missing_task_operations(previous, suite, {"TC-001"}),
            ["[data-action='return-g1']", "backend.xml: test_invalid_draft"],
        )
        self.assertEqual(missing_task_operations(previous, suite, {"TC-002"}), [])
        component.content += '<button data-action="return-g1"/>'
        source.files.append(
            ProjectFile(
                path="backend/tests/test_draft.py",
                content="def test_invalid_draft(): pass\n",
            )
        )
        self.assertEqual(missing_task_operations(previous, suite, {"TC-001"}), [])

    def test_existing_routes_can_lack_a_required_collection_transition(self):
        source = project()
        source.files.extend(
            [
                ProjectFile(
                    path="backend/models.py",
                    content='class Alert:\n    __tablename__ = "alerts"\n',
                ),
                ProjectFile(
                    path="backend/api.py",
                    content=(
                        'router = APIRouter(prefix="/api/items")\n'
                        '@router.put("/{item_id}")\n'
                        "def edit(item_id): return update_item(item_id)\n"
                    ),
                ),
                ProjectFile(
                    path="backend/services/items.py",
                    content="def update_item(item_id): save(item_id)\n"
                    "def close_item(item_id): save(item_id)\n",
                ),
            ]
        )
        suite = verification(
            "def test_home():\n"
            '    old = before["alerts"][0]\n'
            '    client.put(f"/api/items/{item_id}")\n'
            '    assert after["alerts"] == []\n'
            '    new = later["alerts"][0]\n'
        )
        suite.contract = "PUT /api/items/{id}"
        previous = SimpleNamespace(
            project=source, runtime=SimpleNamespace(id="react-fastapi")
        )

        def hints():
            return missing_task_operations(previous, suite, {"TC-001"})

        self.assertEqual(len(hints()), 1)
        self.assertIn("update_item", hints()[0])
        suite.files[0].content = suite.files[0].content.replace(
            'client.put(f"/api/items/{item_id}")',
            """page.locator("button[data-action='close-item']").click()""",
        )
        self.assertIn("close_item", hints()[0])
        source.files[-1].content += "def close_item(item_id): pass\n"
        self.assertEqual(hints(), [])
        source.files[-1].content = "def close_item(item_id): db.delete(Alert)\n"
        self.assertEqual(hints(), [])
        source.files[-1].content = "def close_item(item_id): save(item_id)\n"
        suite.files[0].content = suite.files[0].content.replace(
            'assert after["alerts"] == []', 'assert after["alerts"]'
        )
        self.assertEqual(hints(), [])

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

    def test_acceptance_waits_for_all_developer_reports(self):
        commands = [
            dict(stage="build", cwd="."),
            dict(stage="test", cwd="backend"),
            dict(stage="test", cwd="frontend"),
            dict(stage="acceptance", cwd="."),
        ]
        self.assertEqual(
            list(_check_groups(commands, False)), [[cmd] for cmd in commands]
        )
        self.assertEqual(
            list(_check_groups(commands, True, parallel_tests=True)),
            [commands[:1], commands[1:3], commands[3:]],
        )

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
                ("test", "frontend"),
            )
        ]
        groups = list(_check_groups(commands, True))
        self.assertEqual([len(group) for group in groups], [1, 3, 1, 1, 1])
        groups = list(_check_groups(commands, True, parallel_tests=True))
        self.assertEqual([len(group) for group in groups], [1, 3, 1, 2])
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
        self.assertEqual(
            _inspected_lines(_recent_tool_results(session, source)),
            {"app.py": [[1, 2]]},
        )
        source.files[1].content += "\n"
        self.assertEqual(
            _recent_tool_results(session, source)[0]["observations"]["reads"], [read]
        )
        source.files[0].content += "\n"
        self.assertEqual(_inspected_lines(_recent_tool_results(session, source)), {})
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
