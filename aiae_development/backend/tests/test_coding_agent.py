"""Exercise model-driven tool choices and source-bound finish/resume boundaries."""

import asyncio
import json
import unittest
from contextlib import nullcontext
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.coding_agent import (
    CodingProgress,
    _coding_request,
    _coding_source,
    _formatter_excerpt,
    _recent_tool_results,
    _repeated_batch,
    _restore_inspected_pages,
    _turn_message,
    code_with_tools,
    rejected_edit_feedback,
)
from core.v1.services.build.coding_contracts import (
    CodingObservation,
    CodingSession,
    CodingTurn,
    EvidenceRead,
    SourceLineEdit,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_tools import (
    check_changed_python,
    read_evidence,
    read_source,
    search_source,
    tool_context,
)
from core.v1.services.build.editing import FileEdit, ProjectRepair
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import ProjectFile, TaskKnowledge
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import RuntimeCommand
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.delivery_stage_results import architecture
from tests.native_build_fixture import native_profile
from tests.test_build import project
from utils.v1.errors import ConflictError


class CodingAgentTests(unittest.IsolatedAsyncioTestCase):
    def test_scoped_inspection_retains_current_anchors_after_large_command_output(self):
        source = project()
        page = read_source(source, SourceRead(path="app.py", line_count=2))
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=i,
                    source_sha256=files_hash(source.files),
                    decision="continue",
                    observations_json=json.dumps(value),
                    latency_ms=0,
                )
                for i, value in enumerate(
                    [{"reads": [page]}, {"execution": {"output": "a" * 3800}}]
                )
            ]
        )
        recent = _recent_tool_results(session, source, budget=4096)
        _restore_inspected_pages(recent, session, source, 4096, required=True)
        turn = _turn_message(
            {"recent_tool_results": recent},
            prefix_bytes=1000,
            target_bytes=1500,
            show_lines=True,
        )
        self.assertEqual(json.loads(turn.text)["inspected_lines"], {"app.py": [[1, 2]]})
        source.files[0].content += "\n"
        recent = _recent_tool_results(session, source, budget=4096)
        _restore_inspected_pages(recent, session, source, 4096, required=True)
        self.assertFalse(
            any(
                read.get("text")
                for row in recent
                for read in row["observations"].get("reads", [])
            )
        )

    def test_long_plan_step_preserves_paths_and_action_within_limits(self):
        paths = [f"src/{n}.py" for n in range(11)]
        step = {"action": "edit", "objective": "Update callers", "paths": paths}
        turn = CodingTurn(decision="continue", plan=[step], commands=[3])
        self.assertEqual([s.paths for s in turn.plan], [paths[:8], paths[8:]])
        self.assertEqual(turn.commands, [3])
        self.assertEqual(step["paths"], paths)
        with self.assertRaises(ValueError):
            CodingTurn(decision="continue", plan=[step] * 5)
        with self.assertRaises(ValueError):
            CodingTurn(decision="continue", plan=[step], reads=[{"path": "a"}] * 13)

    def test_normal_tool_turns_can_omit_narration_but_blockers_need_a_reason(self):
        for decision in ("continue", "finish"):
            self.assertEqual(CodingTurn(decision=decision).rationale, "")
        for reason in ("", "  "):
            with self.assertRaisesRegex(ValueError, "missing input or tool"):
                CodingTurn(decision="blocked", rationale=reason)
        blocked = CodingTurn(decision="blocked", rationale="Missing approved input")
        self.assertEqual(blocked.rationale, "Missing approved input")

    def test_activity_reports_recorded_actions_without_source_or_provider_text(self):
        from core.v1.services.build.coding_agent import coding_activity

        for observed, expected in [
            ({"reads": [{"text": "private"}]}, "Inspecting application files"),
            ({"patch": "saved"}, "Saved application changes"),
            (
                {"patch": "saved", "execution": {"exit_code": 1, "output": "private"}},
                "Developer checks failed",
            ),
            ({"execution": {"exit_code": 0}}, "Selected developer checks passed"),
            ({"tool_error": "private"}, "Correcting a rejected action"),
            ({"already_visible": ["private"]}, "Reusing inspected source"),
        ]:
            message = coding_activity(
                {"sequence": 3, "observations_json": json.dumps(observed)}
            )
            self.assertEqual(message, expected + " · Step 4")

    def test_changing_files_or_error_codes_cannot_mask_a_stalled_repair(self):
        observations = [
            CodingObservation(
                sequence=i,
                decision="continue",
                source_sha256=f"{i:064x}",
                latency_ms=1,
                observations_json=json.dumps(
                    {
                        "patch": True,
                        "execution": {"commands": [{"index": 1, "exit_code": code}]},
                    }
                ),
            )
            for i, code in enumerate([1, 1, 2, 1, 1, 2, 0])
        ]
        progress = CodingProgress(CodingSession())
        self.assertEqual(
            [progress.observe(row) for row in observations],
            [True, True, True, True, False, False, True],
        )

    def test_edits_before_any_failed_check_do_not_exhaust_repair_progress(self):
        observations = [
            CodingObservation(
                sequence=i,
                decision="continue",
                source_sha256=f"{i:064x}",
                latency_ms=1,
                observations_json=json.dumps({"patch": True}),
            )
            for i in range(8)
        ]
        progress = CodingProgress(CodingSession())
        self.assertTrue(all(progress.observe(row) for row in observations))

    def test_mixed_tool_results_keep_one_read_per_snapshot_and_all_outcomes(self):
        page = {"path": "application.py", "text": "business rule " * 100}
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=i,
                    source_sha256=source,
                    decision="continue",
                    latency_ms=1,
                    observations_json=json.dumps(
                        {"reads": [page], "tool_error": f"error {i}"}
                    ),
                )
                for i, source in enumerate(("a", "b", "b"))
            ]
        )
        original = session.model_dump_json()
        rows = [item["observations"] for item in _recent_tool_results(session)]
        self.assertEqual(
            [r["tool_error"] for r in rows], ["error 0", "error 1", "error 2"]
        )
        self.assertEqual(rows[0]["reads"], [page])
        self.assertEqual(rows[1]["reads"], [{"same_read_as_sequence": 2, "index": 0}])
        self.assertEqual(rows[2]["reads"], [page])
        self.assertEqual(session.model_dump_json(), original)

    def test_scenario_columns_keep_rules_and_pending_decisions_verbatim(self):
        heading = "# Requirement Story Baseline\n\n## REQ-001 · Login\n"
        unknown = "### REQ-001-SC-04 · Older format\n- **Then:** unchanged"
        values = [
            [
                f"REQ-001-SC-{index:02} · Permission · Example {index}",
                status,
                'Rule BR-01, "quoted" and \\escaped',
                "利用者がログインした",
                "An administrator changes permission",
                "Deny access without an explicit grant.",
            ]
            for index, status in enumerate(
                ["specified", "decision_required", "specified"], 1
            )
        ]
        text = (
            heading
            + "".join(
                "### {}\n\n- **Coverage status:** {}\n- **Coverage rationale:** {}\n"
                "- **Given:** {}\n- **When:** {}\n- **Then:** {}\n".format(*row)
                for row in values
            )
            + unknown
        )
        source = replace(
            self.request.sources[0], category="requirement_baseline", content=text
        )
        compact = _coding_source(source, {}, scoped_task=True).content
        self.assertLess(len(compact.encode()), len(text.encode()))
        self.assertIn("Coverage status, Coverage rationale, Given, When, Then", compact)
        self.assertEqual(
            [json.loads(line) for line in compact.splitlines() if line.startswith("[")],
            values,
        )
        self.assertTrue(compact.endswith(unknown))
        self.assertEqual(source.content, text)

    def test_prompt_omits_successful_setup_without_hiding_failures_or_changing_journal(
        self,
    ):
        setup = {"index": 0, "stage": "install", "exit_code": 0, "latency_ms": 45}
        lint = {"index": 1, "stage": "lint", "exit_code": 1}
        for failed in [False, True]:
            setup["exit_code"] = int(failed)
            log = (
                "package installation output\n" * 300
                + "AIAE_CODING_COMMAND="
                + json.dumps(setup)
                + "\n"
                + "lint error\nAIAE_CODING_COMMAND="
                + json.dumps(lint)
                + "\n"
            )
            raw = json.dumps(
                {
                    "execution": {
                        "commands": [setup, lint],
                        "exit_code": 1,
                        "output": log,
                    },
                    "reads": [{"text": "preserve current source"}],
                }
            )
            observation = CodingObservation(
                sequence=0,
                decision="continue",
                source_sha256="a",
                latency_ms=1,
                observations_json=raw,
            )
            session = CodingSession(observations=[observation])
            result = _recent_tool_results(session)[0]["observations"]
            self.assertEqual(result["execution"]["commands"], [setup, lint])
            self.assertIn("lint error", result["execution"]["output"])
            self.assertEqual(
                "package installation" in result["execution"]["output"], failed
            )
            self.assertEqual(result["reads"][0]["text"], "preserve current source")
            self.assertEqual(session.observations[0].observations_json, raw)

    def test_prompt_omits_duplicate_command_logs_but_keeps_the_journal(self):
        failure = "frontend/src/ui.tsx(4,3): error TS1000: broken"
        execution = {
            "exit_code": 1,
            "commands": [{"index": 3, "exit_code": 1, "output_excerpt": failure}],
            "output": failure + "\nAIAE_CODING_COMMAND={}\n",
            "diagnostics": [],
        }
        raw = json.dumps({"execution": execution})
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=0,
                    decision="continue",
                    source_sha256="a",
                    latency_ms=1,
                    observations_json=raw,
                )
            ]
        )
        result = _recent_tool_results(session)[0]["observations"]["execution"]
        self.assertNotIn("output", result)
        self.assertEqual(result["commands"][0]["output_excerpt"], failure)
        self.assertEqual(session.observations[0].observations_json, raw)
        execution["diagnostics"] = [{"offset": 0, "exit_code": 0}]
        session.observations[0].observations_json = json.dumps({"execution": execution})
        self.assertIn(
            "output", _recent_tool_results(session)[0]["observations"]["execution"]
        )

    def test_install_marker_after_other_receipts_cannot_hide_diagnostics(self):
        setup = {"index": 0, "stage": "setup", "exit_code": 0}
        log = "warning\n" * 100 + "AIAE_CODING_TEST_FAILURE=problem\n"
        log += "AIAE_CODING_COMMAND=" + json.dumps(setup) + "\n"
        data = {"execution": {"commands": [setup], "output": log}}
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=0,
                    decision="continue",
                    source_sha256="a",
                    latency_ms=1,
                    observations_json=json.dumps(data),
                )
            ]
        )
        self.assertEqual(_recent_tool_results(session)[0]["observations"], data)

    def test_distinct_evidence_pages_count_as_discovery_but_repeats_do_not(self):
        page = {
            "artifact_id": "flow",
            "section": "steps",
            "offset": 0,
            "text": "Approve",
        }
        observations = [
            CodingObservation(
                sequence=index,
                decision="continue",
                source_sha256=None,
                latency_ms=1,
                observations_json=json.dumps({"evidence_reads": [item]}),
            )
            for index, item in enumerate(
                [page, page, {**page, "offset": 6000, "text": "Resume"}]
            )
        ]
        progress = CodingProgress(CodingSession())
        self.assertEqual(
            [progress.observe(row) for row in observations],
            [True, False, True],
        )

    def test_cropped_batch_has_a_complete_line_cursor(self):
        body = "\n".join(f"{i}: " + "x" * 86 for i in range(1, 101))
        pages = [
            dict(path=f"{i}.ts", text=body, start_line=1, total_lines=100)
            for i in range(8)
        ]
        result = json.loads(tool_context(json.dumps({"reads": pages})))
        for read in result["reads"]:
            self.assertEqual(
                read["text"],
                "\n".join(body.splitlines()[: read["next_start_line"] - 1]),
            )
            self.assertTrue(read["truncated"])

    async def test_read_batches_only_request_unseen_current_pages(self):
        first, second = self.source.files[:2]
        read = SourceRead(path=first.path)
        other = SourceRead(path=second.path)
        _, provider, _ = await self.run_agent(
            [
                self.turn(reads=[read]),
                self.turn(reads=[read, other]),
                self.turn(commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        recent = json.loads(provider.requests[2].messages[-1].text)[
            "recent_tool_results"
        ]
        self.assertEqual(
            [r["path"] for item in recent for r in item["observations"]["reads"]],
            [first.path, second.path],
        )
        self.assertEqual(recent[-1]["observations"]["already_visible"], [first.path])

    def test_repeated_inspection_with_one_new_file_and_snapshot_change(self):
        pages = [dict(path=str(i), start_line=1, text="known") for i in range(6)]
        prior = (
            {
                "source_sha256": "before",
                "observations_json": json.dumps({"reads": pages[:5]}),
            },
        )
        fresh = {"reads": pages}
        self.assertTrue(_repeated_batch("before", fresh, prior, CodingSession()))
        self.assertFalse(_repeated_batch("after", fresh, prior, CodingSession()))
        self.assertFalse(
            _repeated_batch("before", {"reads": pages[-2:]}, prior, CodingSession())
        )
        self.assertEqual(fresh["reads"], pages)

    def test_unchanged_file_read_survives_other_file_edits(self):
        page = read_source(self.source, SourceRead(path="app.py"))
        prior = (
            {
                "source_sha256": "before",
                "observations_json": json.dumps({"reads": [page]}),
            },
        )
        self.assertTrue(
            _repeated_batch("after", {"reads": [page]}, prior, CodingSession())
        )
        changed = dict(page, sha256="f" * 64)
        self.assertFalse(
            _repeated_batch("after", {"reads": [changed]}, prior, CodingSession())
        )

    async def test_reuse_only_complete_visible_lines_with_identical_file_bytes(self):
        from core.v1.services.build.coding_agent import _read_batch

        page = read_source(self.source, SourceRead(path="app.py", line_count=3))
        recent = [{"source_sha256": "older", "observations": {"reads": [page]}}]
        read = SourceRead(path="app.py", start_line=2, line_count=2)
        result = {}
        await _read_batch(
            self.source, [read, SourceRead(path="app.py")], recent, result
        )
        self.assertEqual(result.get("already_visible"), ["app.py"])
        self.assertEqual(len(result["reads"]), 1)
        page["partial_line"] = True
        await _read_batch(self.source, [read], recent, result := {})
        self.assertEqual(len(result["reads"]), 1)
        page.pop("partial_line")
        self.source.files[0].content += "# changed"
        await _read_batch(self.source, [read], recent, result := {})
        self.assertEqual(len(result["reads"]), 1)

    async def test_scoped_repair_yields_to_checks_even_after_repeated_edits(self):
        from core.v1.services.build.coding_agent import CodingStalled

        turns = [
            self.turn(
                patch=ProjectRepair(
                    edits=[
                        FileEdit(
                            path="app.py", old_text=f"{i} OK", new_text=f"{i + 1} OK"
                        )
                    ]
                )
            )
            for i in range(200, 203)
        ]
        with self.assertRaisesRegex(CodingStalled, "repair budget"):
            await self.run_agent(turns, repair_turn_limit=2)
        self.assertIn("202 OK", self.commits[-1][0].files[0].content)

    def test_inspection_budget_survives_interleaved_commands(self):
        from core.v1.services.build.coding_agent import inspection_streak

        session = CodingSession()
        for item in [
            {"reads": [{"path": "app.py"}]},
            {"execution": {"exit_code": 0}},
            {"reads": [{"path": "app.py"}]},
        ]:
            session.observations.append(
                CodingObservation(
                    sequence=len(session.observations),
                    decision="continue",
                    latency_ms=1,
                    source_sha256="saved",
                    observations_json=json.dumps(item),
                )
            )
        self.assertEqual(inspection_streak(session, "saved"), 2)
        self.assertEqual(inspection_streak(session, "changed"), 0)

    async def test_repeated_batch_across_attempts_switches_to_repair(self):
        read = SourceRead(path=self.source.files[0].path)
        observed = json.dumps({"reads": [read_source(self.source, read)]})
        prior = [
            {
                "source_sha256": files_hash(self.source.files),
                "observations_json": observed,
            }
        ] * 3
        with self.assertRaisesRegex(ConflictError, "repeated source"):
            await self.run_agent(
                [self.turn(reads=[read])] * 3, prior_observations=prior
            )
        self.assertLessEqual(len(self.commits), 2)

    def test_large_tool_context_is_explicitly_cropped_without_losing_status(self):
        data = {
            "reads": [{"text": "x" * 18000, "truncated": False} for _ in range(12)],
            "searches": [
                {
                    "matches": [{"text": "s" * 800} for _ in range(40)],
                    "truncated": False,
                }
                for _ in range(4)
            ],
            "execution": {
                "output": "z" * 12000,
                "exit_code": 1,
                "commands": [
                    {
                        "index": 4,
                        "exit_code": 1,
                        "output_excerpt": "first site" + "a" * 1700 + "last error",
                    }
                ],
            },
        }
        raw = json.dumps(data)
        compact = tool_context(raw)
        excerpt = json.loads(compact)["execution"]["commands"][0]["output_excerpt"]
        self.assertTrue(excerpt.startswith("first site"))
        self.assertTrue(excerpt.endswith("last error"))
        self.assertLess(len(compact), 40000)
        self.assertEqual(json.loads(compact)["execution"]["exit_code"], 1)
        self.assertTrue(json.loads(compact)["reads"][0]["truncated"])
        self.assertEqual(len(data["reads"][0]["text"]), 18000)

    def setUp(self):
        self.profile = native_profile("python")
        self.index = next(
            i for i, c in enumerate(self.profile.commands) if c.stage == "lint"
        )
        self.indices = [
            i
            for i, c in enumerate(self.profile.commands)
            if c.stage not in {"setup", "install", "acceptance"}
        ]
        self.source = project()
        self.request = initial_request(build_evidence())
        self.commits = []

    def turn(self, **values):
        return CodingTurn(
            decision="continue", rationale="Observe and implement scope", **values
        )

    def result(self, value, indices, timeout, *, diagnostics=None):
        return {
            "source_sha256": files_hash(value.files),
            "exit_code": 0,
            "timed_out": False,
            "commands": [{"index": i, "exit_code": 0} for i in indices],
            "diagnostics": [
                {"offset": i, "exit_code": 0} for i, _ in enumerate(diagnostics or [])
            ],
            "output": "actual command fixture",
        }

    async def run_agent(
        self, turns, source=None, normalize=None, settings=None, **kwargs
    ):
        provider = LifecycleProvider([_agent_result(turn, "tool") for turn in turns])
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            self.journal = Path(directory) / "journal.json"
            value = await code_with_tools(
                provider,
                self.request,
                source or self.source,
                self.profile,
                workspace,
                settings or BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=6),
                self.journal,
                normalize or AsyncMock(side_effect=lambda value: value),
                AsyncMock(),
                lambda value, observation: self.commits.append((value, observation)),
                allowed_tasks={"TASK-001": {"REQ-001"}},
                protected_paths=frozenset({"prototype.html"}),
                **kwargs,
            )
            self.saved = json.loads(self.journal.read_text())
        return value, provider, workspace

    async def test_preflight_surfaces_lifespan_mistake_before_finish(self):
        self.profile.id = "react-fastapi"
        self.source.files.extend(
            [
                ProjectFile(
                    path="backend/fastapi_application.py",
                    content="app = FastAPI(lifespan=boot)",
                ),
                ProjectFile(
                    path="backend/tests/test_client.py",
                    content=(
                        "from fastapi.testclient import TestClient\n"
                        "def test_route():\n"
                        "    client = TestClient(app)\n"
                        "    client.get('/')\n"
                    ),
                ),
            ]
        )
        _, provider, _ = await self.run_agent(
            [
                CodingTurn(decision="finish", commands=self.indices),
            ]
        )
        state = json.loads(provider.requests[0].messages[-1].text)
        self.assertIn("lifespan", state["preflight_issues"][0])
        lines = state["lint_sites"]["backend/tests/test_client.py"]["lines"]
        self.assertIn("client.get", lines["4"])

    async def test_formatter_feedback_includes_the_rejected_source_lines(self):
        file = self.source.files[0].model_copy(
            update={"path": "frontend/src/App.tsx", "content": "line\n" * 100}
        )
        self.source.files.append(file)
        error = "RuntimeError: Frontend formatting failed: frontend/src/App.tsx: "
        failure = error + "Unexpected token (48:19)\n"
        turn = CodingTurn(decision="finish", commands=self.indices)
        _, _, _ = await self.run_agent(
            [turn, turn],
            normalize=AsyncMock(side_effect=[ValueError(failure), self.source]),
        )
        first = json.loads(self.saved["observations"][0]["observations_json"])
        self.assertEqual(first["tool_error"], failure)
        self.assertNotIn("execution", first)
        self.assertIn("48: line", first["reads"][0]["text"])
        self.assertEqual(first["reads"][0]["start_line"], 36)
        self.assertNotIn("61: line", first["reads"][0]["text"])
        self.assertIsNone(_formatter_excerpt(self.source, error + "Bad (101:1)"))
        self.assertIsNone(
            _formatter_excerpt(self.source, failure.replace("App.tsx", "../x.tsx"))
        )

    async def test_reads_and_searches_describe_the_normalized_checked_source(self):
        self.source.files[0].content = "x=1\n"
        formatted = self.source.model_copy(
            update={
                "files": [
                    self.source.files[0].model_copy(update={"content": "x = 1\n"}),
                    *self.source.files[1:],
                ],
            }
        )
        result, _, _ = await self.run_agent(
            [
                CodingTurn(
                    decision="finish",
                    rationale="Inspect and check current bytes",
                    reads=[SourceRead(path="app.py")],
                    searches=[SourceSearch(text="x = 1", paths=["app.py"])],
                    commands=self.indices,
                ),
            ],
            normalize=AsyncMock(return_value=formatted),
        )
        observation = json.loads(self.saved["observations"][0]["observations_json"])
        self.assertIn("x = 1", observation["reads"][0]["text"])
        self.assertEqual(observation["searches"][0]["matches"][0]["text"], "x = 1")
        self.assertEqual(
            observation["execution"]["source_sha256"], files_hash(result.files)
        )

    async def test_interrupted_turn_can_resume_from_saved_journal(self):
        settings = BuildConfig(_env_file=None)
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"

            async def invoke(turns, *, interrupt=False):
                results = [_agent_result(t, "tool") for t in turns]
                provider = LifecycleProvider(results)
                generate = (
                    patch.object(
                        provider, "generate", side_effect=[*results, TimeoutError]
                    )
                    if interrupt
                    else nullcontext()
                )
                with generate:
                    result = await code_with_tools(
                        provider,
                        self.request,
                        self.source,
                        self.profile,
                        workspace,
                        settings,
                        journal,
                        AsyncMock(side_effect=lambda v: v),
                        AsyncMock(),
                        lambda value, observation: None,
                        allowed_tasks={"TASK-001": {"REQ-001"}},
                        protected_paths=frozenset(),
                    )
                return result, provider

            reads = [
                self.turn(
                    reads=[SourceRead(path=self.source.files[0].path, start_line=n)]
                )
                for n in (1, 2)
            ]
            with self.assertRaises(TimeoutError):
                await invoke(reads, interrupt=True)
            result, provider = await invoke(
                [
                    CodingTurn(
                        decision="finish",
                        rationale="Current source checked",
                        commands=self.indices,
                    )
                ]
            )
            self.assertEqual(result, self.source)
            self.assertEqual(len(provider.requests), 1)
            saved = json.loads(journal.read_text())
            self.assertEqual(len(saved["observations"]), 3)
            self.assertEqual(saved["observations"][-1]["sequence"], 2)

    async def test_bad_edits_cannot_reset_the_stall_counter(self):
        turns = []
        for n in range(3):
            turns.extend(
                [
                    self.turn(reads=[SourceRead(path="app.py", start_line=n + 1)]),
                    self.turn(
                        patch=ProjectRepair(
                            edits=[
                                FileEdit(
                                    path="app.py",
                                    old_text=f"missing anchor {n}",
                                    new_text="fixed",
                                )
                            ]
                        )
                    ),
                ]
            )
        turns.append(self.turn(commands=self.indices))
        with self.assertRaisesRegex(ConflictError, "rejected edits to the same file"):
            await self.run_agent(
                turns,
                settings=BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_AGENT_TURNS=16,
                    AIAE_BUILD_AGENT_STALL_TURNS=6,
                ),
            )
        self.assertEqual(self.commits[-1][0], self.source)
        self.assertEqual(self.commits[-1][1]["sequence"], 3)

    def test_coding_indexes_completed_tests_only_for_new_implementation(self):
        request = initial_request(
            build_evidence(
                requirements={"REQ-001": "Register", "REQ-002": "Sign in"},
                cases={"TC-001": "Register", "TC-002": "Sign in"},
            )
        )
        baseline = (
            "## TC-001\n" + "Prior setup. " * 100 + "\n## TC-002\nActive sign-in."
        )
        sources = []
        for source in request.sources:
            if source.category == "implementation_plan":
                plan = json.loads(source.content)
                for number, task in enumerate(plan["plan"]["tasks"], 1):
                    task["test_ids"] = [f"TC-{number:03}"]
                source = replace(source, content=json.dumps(plan))
            if source.category == "test_case_baseline":
                source = replace(source, content=baseline)
            sources.append(source)
        for mode in ("implementation", "revision"):
            scope = replace(
                sources[0],
                artifact_id=uuid4(),
                category="build_task_scope",
                content=json.dumps(
                    dict(
                        task_id="TASK-002",
                        title="Sign in",
                        requirement_ids=["REQ-002"],
                        completed_task_ids=["TASK-001"],
                        active_test_ids=["TC-001", "TC-002"],
                        pending_test_ids=[],
                        mode=mode,
                    )
                ),
            )
            evidence = {}
            scoped = _coding_request(
                replace(request, sources=(*sources, scope)), evidence
            )
            tests = next(
                s for s in scoped.sources if s.category == "test_case_baseline"
            )
            self.assertIn("Active sign-in.", tests.content)
            if mode == "revision":
                self.assertIn("Prior setup.", tests.content)
                continue
            self.assertNotIn("Prior setup.", tests.content)
            page = read_evidence(
                evidence,
                EvidenceRead(artifact_id=str(tests.artifact_id), section="TC-001"),
            )
            self.assertIn("Prior setup.", page["text"])
            self.assertNotIn("TC-002", page["text"])

    def test_completed_examples_are_readable_without_paging_rules_or_active_work(self):
        def story(number, detail, kind="functional"):
            key = f"REQ-{number:03}"
            return (
                f"## {key} · Feature\n- **Type:** {kind}\n"
                "- **Implementation details:**\n- Never merge accounts.\n"
                "### Acceptance scenarios\n"
                f"### {key}-SC-01 · Normal · Example\n- **Then:** {detail}\n"
            )

        prior = story(1, "Earlier interaction. " * 180) + (
            "### REQ-001-SC-02 · Permission · Restricted\n- **Then:** Deny access.\n"
            "### REQ-001-SC-03 · Normal · Pending\n"
            "- **Coverage status:** decision_required\n- **Then:** Await review.\n"
            "- **Exclusions:**\n- No exports.\n"
        )
        remaining = (
            story(2, "Keep the billing limit.", "business")
            + story(3, "Preserve the referenced flow.")
            + story(4, "Follow REQ-003 for the current flow.")
            + story(5, "Audit REQ-001 at final acceptance.", "control")
        )
        stories = "# Requirement Story Baseline\n\n" + prior + remaining
        cases = {f"TC-{i:03}": f"REQ-{i:03}: Verify feature." for i in range(1, 5)}
        request = initial_request(
            build_evidence(
                requirements={f"REQ-{i:03}": f"Feature {i}" for i in range(1, 5)},
                cases=cases,
            )
        )
        sources = {s.category: s for s in request.sources}
        plan = json.loads(sources["implementation_plan"].content)
        for task, key in zip(plan["plan"]["tasks"], cases, strict=True):
            task["test_ids"] = [key]
        original = replace(sources["requirement_baseline"], content=stories)
        scope = replace(
            original,
            artifact_id=uuid4(),
            category="build_task_scope",
            content=json.dumps(
                dict(
                    task_id="TASK-004",
                    title="Feature 4",
                    requirement_ids=["REQ-004"],
                    completed_task_ids=["TASK-001", "TASK-002", "TASK-003"],
                    active_test_ids=list(cases),
                    pending_test_ids=[],
                )
            ),
        )
        request = replace(
            request,
            sources=(
                original,
                replace(sources["implementation_plan"], content=json.dumps(plan)),
                sources["test_case_baseline"],
                scope,
            ),
        )
        evidence = {}
        compact = next(
            s
            for s in _coding_request(request, evidence).sources
            if s.category == "requirement_baseline"
        ).content
        self.assertLess(len(compact), len(stories) // 2)
        self.assertIn(remaining, compact)
        self.assertNotIn("Earlier interaction", compact)
        self.assertIn("Never merge accounts.", compact.split("## REQ-002")[0])
        self.assertIn("Deny access.", compact)
        self.assertIn("Await review.", compact)
        self.assertIn("No exports.", compact)
        index = json.loads(compact.splitlines()[-1])
        self.assertEqual(index["sections"], ["REQ-001"])
        page = read_evidence(
            evidence,
            EvidenceRead(artifact_id=index["artifact_id"], section="REQ-001"),
        )
        self.assertEqual(page["text"], prior)
        revision = replace(
            scope, content=json.dumps({**json.loads(scope.content), "mode": "revision"})
        )
        ambiguous = replace(
            sources["test_case_baseline"],
            content=(
                sources["test_case_baseline"].content.replace("REQ-001:", "Unknown:")
            ),
        )
        for tests, task in (
            (sources["test_case_baseline"], revision),
            (ambiguous, scope),
        ):
            retained = _coding_request(
                replace(request, sources=(*request.sources[:2], tests, task)), {}
            )
            self.assertEqual(
                next(
                    s for s in retained.sources if s.category == "requirement_baseline"
                ).content,
                stories,
            )

    def test_screen_details_are_pageable_even_without_browser_checks(self):
        current = {
            "screen_id": "SCR-001",
            "requirement_ids": ["REQ-001"],
            "fields": [{"label": "Current field"}],
        }
        other = {
            "screen_id": "SCR-002",
            "requirement_ids": ["REQ-002"],
            "route": "/reports",
            "states": ["empty"],
            "fields": [{"label": f"Report field {i}"} for i in range(100)],
            "interactions": [{"label": "Download"}],
        }
        source = replace(
            self.request.sources[0],
            category="html_prototype",
            content=json.dumps({"plan": {"screens": [current, other]}}),
        )
        evidence = {}
        compact = _coding_source(
            source, evidence, scoped_task=True, requirements=frozenset({"REQ-001"})
        )
        self.assertLess(len(compact.content), len(source.content) // 2)
        active, indexed = json.loads(compact.content)["plan"]["screens"]
        self.assertEqual(active, current)
        key = indexed.pop("details_section")
        page = read_evidence(
            evidence, EvidenceRead(artifact_id=str(source.artifact_id), section=key)
        )
        self.assertEqual(indexed | json.loads(page["text"]), other)

    def test_followup_code_keeps_current_coverage_and_can_read_original_style(self):
        css = ".card { color: blue; }" * 200
        coverage = [{"requirement_id": key} for key in ("REQ-001", "REQ-002")]
        source = replace(
            self.request.sources[0],
            category="html_prototype",
            content=json.dumps(
                {"plan": {"coverage": coverage}, "visual_reference_css": css}
            ),
        )
        for existing in (False, True):
            evidence = {}
            result = _coding_source(
                source,
                evidence,
                scoped_task=True,
                requirements=frozenset({"REQ-002"}),
                existing_app=existing,
            )
            data = json.loads(result.content)
            if not existing:
                self.assertEqual(data["visual_reference_css"], css)
                continue
            self.assertNotIn("visual_reference_css", data)
            self.assertEqual(data["plan"]["coverage"], coverage[1:])
            for section, expected in (
                ("visual_reference_css", css),
                ("coverage", coverage),
            ):
                page = read_evidence(
                    evidence,
                    EvidenceRead(artifact_id=data["artifact_id"], section=section),
                )
                self.assertEqual(
                    page["text"] if section != "coverage" else json.loads(page["text"]),
                    expected,
                )

    def test_task_architecture_exposes_neighbor_and_retains_full_evidence(self):
        design = architecture()
        design.coverage[0].node_ids = ["api"]
        view = design.views[0]
        view.nodes[0].evidence = ["source evidence " * 300]
        original = design.model_dump_json()
        source = replace(
            self.request.sources[0], category="architecture_design", content=original
        )
        saved = {}
        scoped = _coding_source(
            source, saved, scoped_task=True, requirements=frozenset({"REQ-001"})
        )
        packet = json.loads(scoped.content)
        self.assertLess(len(scoped.content), len(original))
        current = packet["task_interfaces"][0]
        self.assertEqual({node["node_id"] for node in current["nodes"]}, {"api", "db"})
        self.assertEqual(current["controls"], view.controls)
        self.assertEqual(current["edges"][0]["protocol"], "SQL")
        self.assertEqual(
            saved[str(source.artifact_id)]["views"], json.loads(original)["views"]
        )
        ambiguous = _coding_source(
            source, {}, scoped_task=True, requirements=frozenset({"REQ-999"})
        )
        self.assertNotIn("task_interfaces", json.loads(ambiguous.content))

    def test_scoped_coding_keeps_stack_and_can_fetch_full_views(self):
        architecture = {
            "technology_stack": ["React"],
            "views": [{"title": "flow" * 1400}],
        }
        scope = replace(
            self.request.sources[0],
            artifact_id=uuid4(),
            category="build_task_scope",
            content=json.dumps({"active_test_ids": ["TC-001"]}),
        )
        original = replace(
            self.request,
            sources=tuple(
                replace(s, content=json.dumps(architecture))
                if s.category == "architecture_design"
                else s
                for s in self.request.sources
            )
            + (scope,),
        )
        evidence = {}
        scoped = _coding_request(original, evidence)
        source = next(s for s in scoped.sources if s.category == "architecture_design")
        inline = json.loads(source.content)
        self.assertEqual(inline["technology_stack"], ["React"])
        self.assertNotIn("views", inline)
        page = read_evidence(
            evidence, EvidenceRead(artifact_id=str(source.artifact_id), section="views")
        )
        self.assertEqual(json.loads(page["text"]), architecture["views"])

    async def test_coder_context_compacts_evidence_and_tool_results(self):
        source = self.request.sources[0]
        approved = {
            "steps": [{"text": "日本語  with spaces", "threshold": 0, "optional": None}]
        }
        pretty = json.dumps(approved, indent=4)
        self.request = replace(
            self.request,
            sources=(
                *self.request.sources,
                replace(source, category="data_flow_design", content=pretty),
            ),
        )
        value, provider, _ = await self.run_agent(
            [
                self.turn(reads=[SourceRead(path="app.py")], commands=self.indices),
                self.turn().model_copy(update={"decision": "finish"}),
            ]
        )
        self.assertEqual(value, self.source)
        for request in provider.requests:
            compact = [s for s in request.sources if s.category == "data_flow_design"][
                -1
            ].content
            self.assertLess(len(compact), len(pretty))
            self.assertEqual(json.loads(compact), approved)
        first = self.saved["observations"][0]
        context = json.loads(provider.requests[1].messages[-1].text)
        item = context["recent_tool_results"][0]
        self.assertEqual(context["source_sha256"], files_hash(value.files))
        self.assertEqual(
            context["inventory"],
            {f.path: len(f.content.splitlines()) for f in value.files},
        )
        self.assertEqual(item["observations"], json.loads(first["observations_json"]))
        self.assertNotIn("model_latency_ms", item)
        self.assertEqual(context["successful_developer_commands"], self.indices)

    async def test_large_inventory_keeps_a_stable_base_and_only_sends_deltas(self):
        files = [
            ProjectFile(path=f"backend/services/feature/section_{i}.py", content="pass")
            for i in range(85)
        ]
        self.source.files.extend(files)
        updated = self.source.model_copy(deep=True)
        updated.files.pop()
        updated.files[-1].content = "x = 1\ny = 2\n"
        updated.files.append(ProjectFile(path="new.txt", content=""))
        _, provider, _ = await self.run_agent(
            [
                self.turn(commands=self.indices),
                self.turn().model_copy(update={"decision": "finish"}),
            ],
            normalize=AsyncMock(return_value=updated),
        )
        first, second = provider.requests
        self.assertEqual(first.sources, second.sources)
        base = next(s for s in second.sources if s.category == "coding_inventory")
        self.assertTrue(base.cacheable)
        self.assertLess(len(base.content), sum(len(f.path) for f in files))
        current = {
            f"{d}/{name}" if d else name: n
            for d, items in json.loads(base.content).items()
            for name, n in items.items()
        }
        delta = json.loads(second.messages[-1].text)["inventory"]
        self.assertEqual(delta["remove"], [files[-1].path])
        self.assertEqual(delta["upsert"], {files[-2].path: 2, "new.txt": 0})
        for path in delta["remove"]:
            del current[path]
        current.update(delta["upsert"])
        self.assertEqual(
            current, {f.path: len(f.content.splitlines()) for f in updated.files}
        )

    async def test_coder_requests_only_the_relevant_section_of_large_evidence(self):
        source = replace(
            self.request.sources[0],
            artifact_id=uuid4(),
            category="data_flow_design",
            content=json.dumps(
                {"active_flow": ["承認", "Write once"], "unrelated": "x" * 8000}
            ),
        )
        key = str(source.artifact_id)
        self.request = replace(self.request, sources=(*self.request.sources, source))
        _, provider, _ = await self.run_agent(
            [
                self.turn(
                    evidence_reads=[
                        EvidenceRead(artifact_id=key, section="active_flow")
                    ]
                ),
                CodingTurn(
                    decision="finish",
                    rationale="Verify the mapped flow",
                    commands=self.indices,
                ),
            ]
        )
        data_flow = next(
            s
            for s in provider.requests[0].sources
            if s.artifact_id == source.artifact_id
        ).content
        reference = json.loads(data_flow)
        self.assertEqual(reference["sections"], ["active_flow", "unrelated"])
        self.assertNotIn("Write once", data_flow)
        self.assertIn("Write once", provider.requests[1].messages[-1].text)
        self.assertNotIn("x" * 100, provider.requests[1].messages[-1].text)
        with self.assertRaisesRegex(ValueError, "approved artifact ID"):
            read_evidence({key: source.content}, EvidenceRead(artifact_id=str(uuid4())))

    async def test_old_successful_checks_outlive_the_prompt_history(self):
        self.source.files[0].content = "\n".join(
            f"# {index} " + "x" * 100 for index in range(420)
        )
        value, provider, workspace = await self.run_agent(
            [
                self.turn(commands=self.indices),
                *(
                    self.turn(reads=[SourceRead(path="app.py", start_line=line)])
                    for line in (1, 101, 201, 301)
                ),
                self.turn().model_copy(update={"decision": "finish"}),
            ]
        )
        context = json.loads(provider.requests[-1].messages[-1].text)
        sequences = {item["sequence"] for item in context["recent_tool_results"]}
        self.assertNotIn(0, sequences)
        self.assertEqual(context["successful_developer_commands"], self.indices)
        self.assertEqual(len(self.saved["observations"]), 6)
        self.assertEqual(value, self.source)
        workspace.execute.assert_awaited_once()

    async def test_new_diagnostic_arguments_do_not_count_as_feature_progress(self):
        turns = [
            self.turn(
                diagnostics=[
                    RuntimeCommand(
                        stage="test", cwd=".", argv=["python3", "-c", f"print({n})"]
                    )
                ]
            )
            for n in range(4)
        ]
        with self.assertRaisesRegex(ConflictError, "stalled for 3 turns"):
            await self.run_agent(
                turns,
                settings=BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_AGENT_TURNS=6,
                    AIAE_BUILD_AGENT_STALL_TURNS=3,
                ),
            )
        self.assertEqual(
            sum(observation is not None for _, observation in self.commits), 3
        )

    async def test_new_correction_can_resume_a_stall_without_discarding_observations(
        self,
    ):
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_AGENT_TURNS=6,
            AIAE_BUILD_AGENT_STALL_TURNS=3,
        )
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"

            async def invoke(request, provider):
                return await code_with_tools(
                    provider,
                    request,
                    self.source,
                    self.profile,
                    workspace,
                    settings,
                    journal,
                    AsyncMock(side_effect=lambda v: v),
                    AsyncMock(),
                    lambda *_: None,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset(),
                )

            provider = LifecycleProvider(
                [
                    _agent_result(
                        self.turn(reads=[SourceRead(path="app.py", start_line=n)]), "r"
                    )
                    for n in (1, 2, 3)
                ]
            )
            with self.assertRaisesRegex(ConflictError, "stalled"):
                await invoke(self.request, provider)
            unchanged = LifecycleProvider([])
            with self.assertRaisesRegex(ConflictError, "stalled"):
                await invoke(self.request, unchanged)
            self.assertEqual(len(unchanged.requests), 0)
            corrected = replace(
                self.request,
                messages=(
                    *self.request.messages,
                    AIMessage(
                        role="user",
                        text=(
                            "New diagnosis: execute the provisioned "
                            "developer checks now."
                        ),
                    ),
                ),
            )
            finish = self.turn(commands=self.indices).model_copy(
                update={"decision": "finish"}
            )
            await invoke(corrected, LifecycleProvider([_agent_result(finish, "f")]))
            saved = json.loads(journal.read_text())
            self.assertEqual(len(saved["observations"]), 4)
            self.assertEqual(saved["progress_epoch_start"], 3)

    async def test_long_edit_streak_triggers_checks_and_keeps_working(self):
        turns = [
            self.turn(
                patch=ProjectRepair(
                    edits=[
                        FileEdit(
                            path="app.py", old_text=f"{n - 1} OK", new_text=f"{n} OK"
                        )
                    ]
                )
            )
            for n in range(201, 208)
        ]
        turns.append(
            CodingTurn(decision="finish", rationale="verify", commands=self.indices)
        )
        project, provider, workspace = await self.run_agent(
            turns, settings=BuildConfig(_env_file=None, AIAE_BUILD_AGENT_STALL_TURNS=3)
        )
        self.assertEqual(workspace.execute.await_count, 3)
        self.assertIn("207 OK", project.files[0].content)
        self.assertEqual(len(provider.requests), 8)

    async def test_task_finishes_beyond_the_former_total_turn_ceiling(self):
        settings = BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=2)
        provider = LifecycleProvider(
            [
                _agent_result(
                    self.turn(
                        patch=ProjectRepair(
                            edits=[
                                FileEdit(
                                    path="app.py",
                                    old_text=f"{number - 1} OK",
                                    new_text=f"{number} OK",
                                )
                            ]
                        )
                    ),
                    "tool",
                )
                for number in range(201, 205)
            ]
            + [
                _agent_result(
                    CodingTurn(
                        decision="finish",
                        rationale="Run developer checks on the completed changes.",
                        commands=self.indices,
                    ),
                    "tool",
                )
            ]
        )
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        retained = self.source

        def commit(value, observation):
            nonlocal retained
            retained = value

        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"

            async def run():
                return await code_with_tools(
                    provider,
                    self.request,
                    retained,
                    self.profile,
                    workspace,
                    settings,
                    journal,
                    AsyncMock(side_effect=lambda value: value),
                    AsyncMock(),
                    commit,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset(),
                )

            result = await run()
            self.assertIn("204 OK", result.files[0].content)
            self.assertEqual(len(provider.requests), 5)
            self.assertEqual(len(json.loads(journal.read_text())["observations"]), 5)

    async def test_blind_replacement_is_rejected_before_checks_or_source_changes(self):
        old = self.source.files[0]
        blind = self.turn(
            patch=ProjectRepair(
                replace_files=[old.model_copy(update={"content": "lost behavior"})]
            ),
            commands=self.indices,
        )
        inspected = self.turn(reads=[SourceRead(path=old.path)])
        anchored = self.turn(
            patch=ProjectRepair(
                edits=[
                    FileEdit(
                        path=old.path,
                        old_text=old.content,
                        new_text=old.content + "\n# inspected change\n",
                    )
                ]
            ),
            commands=self.indices,
        ).model_copy(update={"decision": "finish"})
        value, _, workspace = await self.run_agent([blind, inspected, anchored])
        first = self.saved["observations"][0]
        self.assertEqual(first["source_sha256"], files_hash(self.source.files))
        self.assertIn("anchored edits", first["observations_json"])
        self.assertNotIn("lost behavior", value.files[0].content)
        self.assertIn("# inspected change", value.files[0].content)
        self.assertEqual(workspace.execute.await_count, 1)

    async def test_plan_uses_tool_results_and_replans_without_an_extra_call(self):
        path = self.source.files[0].path
        text = self.source.files[0].content
        read = dict(objective="Find application entry", action="inspect", paths=[path])
        patch = dict(objective="Update application", action="edit", paths=[path])
        tests = dict(objective="Check changes", action="check", commands=self.indices)
        turns = [
            self.turn(plan=[read, patch], reads=[SourceRead(path=path)]),
            self.turn(
                plan=[patch, tests],
                patch=ProjectRepair(
                    edits=[
                        FileEdit(path=path, old_text=text, new_text=text + "# update\n")
                    ]
                ),
            ),
            self.turn(
                commands=self.indices, handoff="Use the application entry point."
            ).model_copy(update={"decision": "finish"}),
        ]
        task = self.source.tasks[0]
        note = TaskKnowledge(
            task_id=task.task_id,
            summary="Use the existing application entry.",
            paths=task.paths,
            source_sha256=files_hash(
                [f for f in self.source.files if f.path in task.paths]
            ),
        )
        _, provider, _ = await self.run_agent(turns, project_memory=[note])
        self.assertEqual(len(provider.requests), 3)
        second, third = [json.loads(r.messages[-1].text) for r in provider.requests[1:]]
        self.assertEqual(second["project_memory"][0]["summary"], note.summary)
        self.assertNotIn("project_memory", third)
        self.assertEqual([item["observed"] for item in second["plan"]], [True, False])
        self.assertEqual([item["action"] for item in third["plan"]], ["edit", "check"])
        self.assertEqual([item["observed"] for item in third["plan"]], [True, False])
        resumed = CodingSession.model_validate(self.saved)
        self.assertEqual([step.action for step in resumed.plan], ["edit", "check"])
        self.assertIn("handoff", json.loads(resumed.observations[-1].observations_json))

    async def test_read_search_patch_and_check_share_the_current_source(self):
        path = self.source.files[0].path
        old = self.source.files[0].content
        turn = self.turn(
            reads=[SourceRead(path=path)],
            searches=[SourceSearch(text=old.splitlines()[0])],
            memory="Read the existing implementation",
        )
        patch = ProjectRepair(
            edits=[FileEdit(path=path, old_text=old, new_text=old + "\n# inspected\n")]
        )
        finish = self.turn(patch=patch, commands=self.indices).model_copy(
            update={"decision": "finish"}
        )
        value, provider, workspace = await self.run_agent([turn, finish])
        self.assertIn("# inspected", value.files[0].content)
        self.assertEqual(workspace.execute.await_count, 1)
        context = json.loads(provider.requests[1].messages[-1].text)
        self.assertEqual(context["memory"], "Read the existing implementation")
        self.assertIn("reads", context["recent_tool_results"][0]["observations"])
        self.assertEqual(len(self.saved["observations"]), 2)

    async def test_line_edit_recovers_from_a_stale_edit_and_runs_checks(self):
        path = self.source.files[0].path
        self.source.files[0].content = "mode = 'old'\nmode = 'old'\n"
        read = read_source(self.source, SourceRead(path=path))
        edit = SourceLineEdit(
            path=path,
            sha256=read["sha256"],
            start_line=2,
            end_line=2,
            replacement="mode = 'new'",
        )
        value, _, workspace = await self.run_agent(
            [
                self.turn(
                    line_edits=[edit.model_copy(update={"sha256": "0" * 64})],
                    commands=self.indices,
                ),
                self.turn(reads=[SourceRead(path=path)]),
                self.turn(line_edits=[edit], commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        first = json.loads(self.saved["observations"][0]["observations_json"])
        self.assertIn("Read its current lines and SHA", first["tool_error"])
        self.assertEqual(value.files[0].content, "mode = 'old'\nmode = 'new'\n")
        self.assertEqual(workspace.execute.await_count, 1)

    async def test_bad_python_line_edit_is_rejected_before_saving_or_running_checks(
        self,
    ):
        source = self.source.files[0]
        source.content = (
            "def choose(value):\n    if not value:\n        return 0\n"
            "    return value\n"
        )
        edit = SourceLineEdit(
            path=source.path,
            sha256=read_source(self.source, SourceRead(path=source.path))["sha256"],
            start_line=2,
            end_line=2,
            replacement="",
        )
        normalize = AsyncMock(side_effect=lambda value: value)
        value, provider, workspace = await self.run_agent(
            [
                self.turn(line_edits=[edit], commands=self.indices),
                self.turn(
                    line_edits=[
                        edit.model_copy(update={"replacement": "    if value is None:"})
                    ],
                    commands=self.indices,
                ).model_copy(update={"decision": "finish"}),
            ],
            normalize=normalize,
        )
        first = self.saved["observations"][0]
        self.assertEqual(first["source_sha256"], files_hash(self.source.files))
        self.assertIn(
            f"{source.path}:3:", json.loads(first["observations_json"])["tool_error"]
        )
        feedback = json.loads(provider.requests[1].messages[-1].text)[
            "recent_tool_results"
        ]
        self.assertIn("Fix Python syntax", feedback[0]["observations"]["tool_error"])
        self.assertIn("if value is None:", value.files[0].content)
        normalize.assert_awaited_once()
        workspace.execute.assert_awaited_once()

    def test_syntax_check_skips_unchanged_and_non_python_but_checks_new_files(self):
        self.source.files[0].content = "def broken(:\n"
        candidate = self.source.model_copy(deep=True)
        candidate.files.append(
            ProjectFile(path="frontend/index.js", content="return }")
        )
        check_changed_python(candidate, self.source)
        candidate.files.append(ProjectFile(path="new.py", content="return 1\n"))
        with self.assertRaisesRegex(ValueError, "new.py:1: 'return' outside function"):
            check_changed_python(candidate, self.source)

    async def test_finish_without_execution_does_not_count_as_success(self):
        with self.assertRaisesRegex(ConflictError, "blocked"):
            await self.run_agent(
                [
                    self.turn().model_copy(update={"decision": "finish"}),
                    self.turn().model_copy(
                        update={
                            "decision": "blocked",
                            "rationale": "Required tool unavailable",
                        }
                    ),
                ]
            )
        self.assertIn(
            "successful developer checks", self.commits[-1][1]["observations_json"]
        )

    async def test_patch_invalidates_earlier_success_until_new_checks_execute(self):
        old = self.source.files[0]
        patch = ProjectRepair(
            edits=[
                FileEdit(
                    path=old.path,
                    old_text=old.content,
                    new_text=old.content + "\n# changed\n",
                )
            ]
        )
        _, _, workspace = await self.run_agent(
            [
                self.turn(commands=self.indices),
                self.turn(patch=patch).model_copy(update={"decision": "finish"}),
                self.turn(commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        self.assertEqual(workspace.execute.await_count, 2)
        self.assertIn("tool_error", self.saved["observations"][1]["observations_json"])

    async def test_partial_success_cannot_finish_and_reports_missing_commands(self):
        _, provider, workspace = await self.run_agent(
            [
                self.turn(commands=[self.index]).model_copy(
                    update={"decision": "finish"}
                ),
                self.turn(commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        self.assertEqual(workspace.execute.await_count, 2)
        session_config = json.loads(
            next(
                s
                for s in provider.requests[1].sources
                if s.category == "coding_session_config"
            ).content
        )
        self.assertEqual(session_config["required_finish_commands"], self.indices)
        failure = json.loads(self.saved["observations"][0]["observations_json"])
        self.assertIn("Missing command indices", failure["tool_error"])
        self.assertIn("model_latency_ms", self.saved["observations"][0])
        self.assertEqual(
            self.saved["observations"][0]["rationale"], "Observe and implement scope"
        )

    async def test_diagnostics_cannot_replace_required_developer_checks(self):
        self.profile.allow_project_commands = True
        self.profile.allowed_executables = ["python3"]
        diagnostic = RuntimeCommand(stage="test", argv=["python3", "-V"])
        _, provider, workspace = await self.run_agent(
            [
                self.turn(diagnostics=[diagnostic]).model_copy(
                    update={"decision": "finish"}
                ),
                self.turn(commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        self.assertEqual(workspace.execute.await_count, 2)
        self.assertEqual(
            workspace.execute.await_args_list[0].kwargs["diagnostics"],
            [diagnostic],
        )
        first = json.loads(self.saved["observations"][0]["observations_json"])
        self.assertIn("Missing command indices", first["tool_error"])
        self.assertEqual(first["execution"]["diagnostics"][0]["exit_code"], 0)
        self.assertEqual(len(provider.requests), 2)

    async def test_protected_asset_cannot_be_patched(self):
        self.source.files.append(
            self.source.files[0].model_copy(
                update={"path": "prototype.html", "content": "protected preview"}
            )
        )
        protected = next(f for f in self.source.files if f.path == "prototype.html")
        patch = ProjectRepair(
            edits=[
                FileEdit(
                    path=protected.path, old_text=protected.content, new_text="replaced"
                )
            ]
        )
        with self.assertRaisesRegex(ConflictError, "blocked"):
            await self.run_agent(
                [
                    self.turn(patch=patch),
                    self.turn().model_copy(update={"decision": "blocked"}),
                ]
            )
        self.assertEqual(self.commits[-1][0], self.source)
        self.assertIn("cannot be edited", self.commits[-1][1]["observations_json"])

    async def test_repeated_empty_actions_stop_when_no_progress_is_possible(self):
        with self.assertRaisesRegex(ConflictError, "without progress"):
            await self.run_agent([self.turn(), self.turn(), self.turn()])

    async def test_unchanged_inspections_stop_before_another_model_request(self):
        # Read distinct valid ranges so deduplication does not fire first.
        self.source.files[0].content += "# code\n" * 14
        turns = [
            self.turn(
                reads=[
                    SourceRead(
                        path=self.source.files[0].path, start_line=n, line_count=1
                    )
                ]
            )
            for n in range(1, 14)
        ] + [self.turn(commands=self.indices).model_copy(update={"decision": "finish"})]
        provider = LifecycleProvider([_agent_result(turn, "tool") for turn in turns])
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            with self.assertRaisesRegex(ConflictError, "repeated rejected inspections"):
                await code_with_tools(
                    provider,
                    self.request,
                    self.source,
                    self.profile,
                    workspace,
                    BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=15),
                    journal,
                    AsyncMock(side_effect=lambda value: value),
                    AsyncMock(),
                    lambda value, observation: None,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset(),
                )
            observations = json.loads(journal.read_text())["observations"]
        self.assertIn(
            "inspection_guidance",
            json.loads(provider.requests[3].messages[-1].text),
        )
        self.assertEqual(
            [
                json.loads(request.messages[-1].text)["inspection_only_turns_remaining"]
                for request in provider.requests
            ],
            [3, 2, 1, 0, 0],
        )
        self.assertEqual(len(observations), 5)
        self.assertEqual(len(provider.requests), 5)
        self.assertEqual(workspace.execute.await_count, 0)
        self.assertIn("reads", json.loads(observations[2]["observations_json"]))
        rejected = json.loads(observations[3]["observations_json"])
        self.assertTrue(rejected["inspection_rejected"])
        self.assertNotIn("reads", rejected)

    def test_coder_can_request_deeper_effort_without_changing_model_or_policy(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.build.coding_agent import _next_turn_request

        request = replace(self.request, thinking_level="low")
        proposal = self.turn(next_step_complex=True)
        session = CodingSession(
            observations=[
                CodingObservation(
                    sequence=0,
                    decision="continue",
                    source_sha256=None,
                    observations_json='{"reads":[{}]}',
                    latency_ms=0,
                    next_step_complex=proposal.next_step_complex,
                )
            ]
        )
        with (
            patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_COMPLEX_THINKING_LEVEL", "medium"),
        ):
            selected = _next_turn_request(
                None, request, session, CodingProgress(session)
            )
            self.assertEqual(selected, replace(request, thinking_level="medium"))
            session.progress_epoch_start = 1
            self.assertIs(
                _next_turn_request(None, request, session, CodingProgress(session)),
                request,
            )
            session.progress_epoch_start = 0
            session.observations[0].next_step_complex = False
            for issue in (
                {"tool_error": "read failed"},
                {"repeated_inspection": True},
                {"execution": {"timed_out": True}},
            ):
                session.observations[0].observations_json = json.dumps(
                    {"reads": [{}], **issue}
                )
                self.assertIs(
                    _next_turn_request(
                        None, selected, session, CodingProgress(session)
                    ),
                    selected,
                )
            session.observations[0].observations_json = '{"reads":[{}]}'
            # Failing checks alone do not force medium thinking when the model
            # marks the next step simple or just completed a clean inspection.
            failing = CodingProgress(session)
            failing.failing_commands = (1,)
            self.assertEqual(
                _next_turn_request(None, selected, session, failing).thinking_level,
                "low",
            )
            # Clean inspection stays low even with failing commands when unset;
            # a stalled turn without inspection escalates back to medium.
            session.observations[0].next_step_complex = None
            self.assertEqual(
                _next_turn_request(None, selected, session, failing).thinking_level,
                "low",
            )
            session.observations[0].observations_json = "{}"
            self.assertEqual(
                _next_turn_request(None, selected, session, failing).thinking_level,
                "medium",
            )
        with patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "inherit"):
            self.assertIs(
                _next_turn_request(None, selected, session, CodingProgress(session)),
                selected,
            )

    async def test_adaptive_routine_read_turn_uses_low_thinking(self):
        from config.v1.metiq_config import gemini_config

        self.source.files[0].content += "# code\n" * 6
        read_turn = self.turn(
            reads=[
                SourceRead(path=self.source.files[0].path, start_line=1, line_count=1)
            ]
        )
        finish_turn = self.turn(commands=self.indices).model_copy(
            update={"decision": "finish"}
        )
        req = replace(self.request, thinking_level="medium")
        provider = LifecycleProvider(
            [_agent_result(read_turn, "r1"), _agent_result(finish_turn, "done")]
        )
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with (
            TemporaryDirectory() as directory,
            patch.object(gemini_config, "GEMINI_BUILD_THINKING_LEVEL", "adaptive"),
        ):
            await code_with_tools(
                provider,
                req,
                self.source,
                self.profile,
                workspace,
                BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=15),
                Path(directory) / "journal.json",
                AsyncMock(side_effect=lambda value: value),
                AsyncMock(),
                lambda value, observation: None,
                allowed_tasks={"TASK-001": {"REQ-001"}},
                protected_paths=frozenset(),
            )
        self.assertEqual(
            [r.thinking_level for r in provider.requests], ["medium", "low"]
        )

    async def test_recovery_stops_after_two_rejected_edit_modes_on_the_same_file(self):
        file = self.source.files[0]
        patch = ProjectRepair(
            edits=[FileEdit(path=file.path, old_text=file.content, new_text="x = 2\n")]
        )
        with self.assertRaisesRegex(ConflictError, "repeated rejected edits"):
            await self.run_agent([self.turn(patch=patch)] * 2, recover_edits=True)
        self.assertEqual(len(self.commits), 2)
        self.assertTrue(all(project == self.source for project, _ in self.commits))
        for _, observation in self.commits:
            result = json.loads(observation["observations_json"])
            self.assertEqual(result["rejected_edit_paths"], [file.path])
            self.assertIn("snapshot-bound line_edits", result["tool_error"])

    async def test_repeated_failed_checks_stop_despite_changing_log_timestamps(self):
        count = 0
        original = self.result

        def failure(value, indices, timeout):
            nonlocal count
            count += 1
            result = original(value, indices, timeout)
            result.update(exit_code=1, output=f"Failure; elapsed {count}.42s")
            result["commands"][0]["exit_code"] = 1
            return result

        self.result = failure
        with self.assertRaisesRegex(ConflictError, "without progress"):
            await self.run_agent([self.turn(commands=[self.index]) for _ in range(5)])
        self.assertEqual(count, 3)

    async def test_alternating_reads_and_static_check_failures_trigger_repair(self):
        count = 0
        original = self.result

        def failure(value, indices, timeout):
            nonlocal count
            count += 1
            result = original(value, indices, timeout)
            result.update(
                exit_code=1, output="Static validation rejected current source"
            )
            result["commands"][0]["exit_code"] = 1
            return result

        self.result = failure
        check = self.turn(commands=[self.index])
        inspect = self.turn(reads=[SourceRead(path=self.source.files[0].path)])
        with self.assertRaisesRegex(ConflictError, "repeated static check failures"):
            await self.run_agent([check, inspect] * 5)
        self.assertEqual(count, 3)

    async def test_route_edit_runs_provisioned_frontend_typecheck_first(self):
        self.profile.commands.append(
            RuntimeCommand(
                stage="typecheck",
                cwd="frontend",
                argv=["node", "node_modules/typescript/bin/tsc"],
            )
        )
        self.indices = [
            i
            for i, c in enumerate(self.profile.commands)
            if c.stage not in {"install", "setup", "acceptance"}
        ]
        ts = next(
            i
            for i, c in enumerate(self.profile.commands)
            if c.stage == "typecheck" and c.cwd == "frontend"
        )
        path = "frontend/src/App.tsx"
        self.source.files.append(ProjectFile(path=path, content='navigate("/login");'))
        edit = FileEdit(
            path=path, old_text='navigate("/login");', new_text='navigate("/tasks");'
        )
        _, _, workspace = await self.run_agent(
            [
                self.turn(patch=ProjectRepair(edits=[edit])),
                self.turn(commands=self.indices).model_copy(
                    update={"decision": "finish"}
                ),
            ]
        )
        self.assertEqual(
            [c.args[1] for c in workspace.execute.await_args_list], [[ts], self.indices]
        )

    async def test_alternating_passes_do_not_extend_unedited_task_inspections(self):
        scope = replace(
            self.request.sources[0],
            artifact_id=uuid4(),
            category="build_task_scope",
            content=json.dumps({"active_test_ids": ["TC-001"]}),
        )
        self.request = replace(self.request, sources=(*self.request.sources, scope))
        app = self.source.files[0]
        app.content += "\n" + "# section\n" * 30
        rounds = [
            self.turn(
                reads=[SourceRead(path=app.path, start_line=start, line_count=1)],
                commands=[self.indices[start % 2]],
            )
            for start in range(1, 5)
        ]
        patch = ProjectRepair(
            edits=[FileEdit(path=app.path, old_text="200 OK", new_text="201 OK")]
        )
        edit = self.turn(patch=patch, commands=[self.index])
        finish = CodingTurn(decision="finish", commands=self.indices)
        _, provider, workspace = await self.run_agent([*rounds, edit, finish])
        rows = [json.loads(o["observations_json"]) for o in self.saved["observations"]]
        self.assertTrue(rows[3]["inspection_rejected"])
        self.assertNotIn("execution", rows[3])
        self.assertIn("inspection_guidance", provider.requests[3].messages[-1].text)
        self.assertEqual(rows[4]["patch"], "saved")
        self.assertIn("execution", rows[4])
        self.assertEqual(workspace.execute.await_args.args[1], self.indices)
        self.assertIn("201 OK", workspace.execute.await_args.args[0].files[0].content)

    async def test_failed_checks_cannot_extend_inspection_of_unchanged_source(self):
        scope = replace(
            self.request.sources[0],
            artifact_id=uuid4(),
            category="build_task_scope",
            content=json.dumps({"active_test_ids": ["TC-001"]}),
        )
        self.request = replace(self.request, sources=(*self.request.sources, scope))
        app = self.source.files[0]
        app.content += "\n" + "# section\n" * 30
        passed = self.result

        def execute(value, indices, timeout):
            result = passed(value, indices, timeout)
            if "200 OK" in value.files[0].content:
                result["exit_code"] = result["commands"][0]["exit_code"] = 1
            return result

        self.result = execute
        turns = [
            self.turn(
                reads=[SourceRead(path=app.path, start_line=n, line_count=1)],
                commands=[self.index] if n in (1, 4) else [],
            )
            for n in range(1, 5)
        ]
        edit = FileEdit(path=app.path, old_text="200 OK", new_text="201 OK")
        _, _, workspace = await self.run_agent(
            [
                *turns,
                self.turn(patch=ProjectRepair(edits=[edit])),
                CodingTurn(decision="finish", commands=self.indices),
            ]
        )
        rejected = json.loads(self.saved["observations"][3]["observations_json"])
        self.assertTrue(rejected["inspection_rejected"])
        self.assertEqual(workspace.execute.await_count, 2)
        self.assertEqual(workspace.execute.await_args.args[1], self.indices)

    async def test_search_failure_is_not_a_rejected_edit_on_resume(self):
        turns = [
            self.turn(searches=[SourceSearch(text="test", paths=["missing.py"])]),
            CodingTurn(decision="finish", commands=self.indices),
        ]
        await self.run_agent(turns)
        entry = self.saved["observations"][0]
        result = json.loads(entry["observations_json"])
        self.assertIn("outside the candidate inventory", result["tool_error"])
        self.assertFalse(result["edit_attempted"])
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            for marker in (False, None, True):
                if marker is None:
                    result.pop("edit_attempted")
                elif marker:
                    result.update(edit_attempted=True, tool_error="Missing anchor")
                entry["observations_json"] = json.dumps(result)
                journal.write_text(json.dumps(self.saved))
                self.assertEqual(
                    rejected_edit_feedback(journal), "Missing anchor" if marker else ""
                )

    async def test_reuses_verified_batch_after_another_independent_pass(self):
        turns = [
            self.turn(commands=[self.index]),
            self.turn(commands=self.indices),
            self.turn(commands=[self.index]),
            self.turn().model_copy(update={"decision": "finish"}),
        ]
        _, _, workspace = await self.run_agent(turns)
        self.assertEqual(workspace.execute.await_count, 2)
        reused = json.loads(self.saved["observations"][2]["observations_json"])
        self.assertEqual(reused["previous_passing_check"], 0)

    async def test_ordinary_coding_reuses_only_live_passes_before_finish(self):
        turns = [
            self.turn(commands=self.indices),
            self.turn(reads=[SourceRead(path=self.source.files[0].path)]),
            self.turn(commands=self.indices),
            self.turn(commands=self.indices).model_copy(update={"decision": "finish"}),
        ]
        _, _, workspace = await self.run_agent(turns)
        self.assertEqual(workspace.execute.await_count, 2)
        observed = json.loads(self.saved["observations"][2]["observations_json"])
        self.assertEqual(observed["previous_passing_check"], 0)

    async def test_edit_recovery_reuses_the_last_passing_batch_after_inspection(self):
        turns = [
            self.turn(commands=self.indices),
            self.turn(reads=[SourceRead(path=self.source.files[0].path)]),
            self.turn(commands=self.indices),
            self.turn().model_copy(update={"decision": "finish"}),
        ]
        _, _, workspace = await self.run_agent(turns, recover_edits=True)
        self.assertEqual(workspace.execute.await_count, 1)
        observations = self.saved["observations"]
        reused = json.loads(observations[2]["observations_json"])
        self.assertEqual(reused["previous_passing_check"], 0)
        self.assertNotIn("execution", reused)

    async def test_edit_recovery_runs_changed_batches_and_explicit_finish_checks(self):
        turns = [
            self.turn(commands=self.indices),
            self.turn(commands=[self.index]),
            self.turn(commands=self.indices),
            self.turn(commands=self.indices).model_copy(update={"decision": "finish"}),
        ]
        _, _, workspace = await self.run_agent(turns, recover_edits=True)
        self.assertEqual(workspace.execute.await_count, len(turns))

    async def test_existing_project_cannot_be_replaced_with_a_draft(self):
        with self.assertRaisesRegex(ConflictError, "blocked"):
            await self.run_agent(
                [
                    self.turn(draft=self.source),
                    self.turn().model_copy(update={"decision": "blocked"}),
                ]
            )
        self.assertIn("requires a patch", self.commits[-1][1]["observations_json"])

    def test_reads_and_searches_remain_bounded_and_explicit(self):
        source = self.source.model_copy(deep=True)
        source.files[0].content = "needle\n" * 100
        result = read_source(
            source, SourceRead(path=source.files[0].path, start_line=9, line_count=3)
        )
        self.assertEqual(result["text"], "9: needle\n10: needle\n11: needle")
        self.assertTrue(result["truncated"])
        result = search_source(source, SourceSearch(text="needle"))
        self.assertEqual(len(result["matches"]), 40)
        self.assertTrue(result["truncated"])
        with self.assertRaises(ValueError):
            read_source(source, SourceRead(path="/etc/passwd"))

    async def test_original_request_does_not_embed_full_candidate_source(self):
        _, provider, _ = await self.run_agent(
            [self.turn(commands=self.indices).model_copy(update={"decision": "finish"})]
        )
        text = "\n".join(m.text for m in provider.requests[0].messages)
        self.assertNotIn(self.source.files[0].content, text)
        self.assertIn("inventory", text)

    async def test_truncated_coding_turn_retries_with_smaller_batch_guidance(self):
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
        )

        finish = self.turn(commands=self.indices).model_copy(
            update={"decision": "finish"}
        )
        truncated = StructuredResponseError(
            CodingTurn, "truncated", "visible_text", [], "{}"
        )
        truncated.output_token_count = 7381
        calls = 0

        class TruncatingProvider:
            def __init__(self):
                self.requests = []

            async def generate(self, request):
                nonlocal calls
                self.requests.append(request)
                calls += 1
                if calls == 1:
                    raise truncated
                return _agent_result(finish, "tool")

        provider = TruncatingProvider()
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            value = await code_with_tools(
                provider,
                self.request,
                self.source,
                self.profile,
                workspace,
                BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=6),
                journal,
                AsyncMock(side_effect=lambda v: v),
                AsyncMock(),
                lambda v, obs: self.commits.append((v, obs)),
                allowed_tasks={"TASK-001": {"REQ-001"}},
                protected_paths=frozenset({"prototype.html"}),
            )
            saved = json.loads(journal.read_text())
        self.assertEqual(value, self.source)
        self.assertEqual(calls, 2)
        self.assertIn(
            "output token limit", saved["observations"][0]["observations_json"]
        )
        self.assertIn("7381", saved["observations"][0]["observations_json"])

        always_truncated = AsyncMock(side_effect=truncated)
        with (
            TemporaryDirectory() as directory,
            self.assertRaises(StructuredResponseError),
        ):
            await code_with_tools(
                SimpleNamespace(generate=always_truncated),
                self.request,
                self.source,
                self.profile,
                workspace,
                BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=6),
                Path(directory) / "journal.json",
                AsyncMock(side_effect=lambda v: v),
                AsyncMock(),
                lambda v, obs: None,
                allowed_tasks={"TASK-001": {"REQ-001"}},
                protected_paths=frozenset({"prototype.html"}),
            )
        self.assertEqual(always_truncated.await_count, 3)

    async def test_parallel_expand_runs_after_fullstack_draft(self):
        await self._expand_draft(early=False)

    async def test_parallel_seed_replaces_first_generation_and_keeps_checks(self):
        await self._expand_draft(early=True)

    async def _expand_draft(self, early):
        seed = self.source.model_copy(
            update={
                "files": [
                    ProjectFile(
                        path="backend/fastapi_application.py", content="x = 1\n"
                    ),
                    ProjectFile(
                        path="frontend/src/App.tsx", content="export const A = 1;\n"
                    ),
                ]
            }
        )
        expanded = seed.model_copy(
            update={
                "files": [
                    *seed.files,
                    ProjectFile(path="backend/core/routes.py", content="y = 2\n"),
                ]
            }
        )
        expand = AsyncMock(return_value=expanded)
        draft_turn = self.turn(draft=seed)
        finish_turn = self.turn(commands=self.indices).model_copy(
            update={"decision": "finish"}
        )
        turns = [finish_turn] if early else [draft_turn, finish_turn]
        provider = LifecycleProvider([_agent_result(t, "tool") for t in turns])
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            value = await code_with_tools(
                provider,
                self.request,
                None,
                self.profile,
                workspace,
                BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=6),
                Path(directory) / "journal.json",
                AsyncMock(side_effect=lambda v: v),
                AsyncMock(),
                lambda v, obs: self.commits.append((v, obs)),
                allowed_tasks={"TASK-001": {"REQ-001"}},
                protected_paths=frozenset({"prototype.html"}),
                parallel_expand=expand,
                prepared_draft=asyncio.create_task(asyncio.sleep(0, result=seed))
                if early
                else None,
            )
        self.assertEqual(len(provider.requests), len(turns))
        workspace.execute.assert_awaited_once()
        expand.assert_awaited_once()
        self.assertIn("backend/core/routes.py", {f.path for f in value.files})
