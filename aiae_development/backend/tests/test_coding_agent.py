"""Exercise model-driven tool choices and source-bound finish/resume boundaries."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.coding_agent import code_with_tools, continue_coding
from core.v1.services.build.coding_contracts import (
    CodingTurn,
    SourceLineEdit,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.coding_tools import (
    check_changed_python,
    read_source,
    search_source,
    tool_context,
)
from core.v1.services.build.editing import FileEdit, ProjectRepair
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.validation import files_hash
from model.api.v1.build_runtime import RuntimeCommand
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile
from tests.test_build import project
from utils.v1.errors import ConflictError


class CodingAgentTests(unittest.IsolatedAsyncioTestCase):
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
                "commands": [{"index": 4, "exit_code": 1}],
            },
        }
        raw = json.dumps(data)
        compact = tool_context(raw)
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

    async def test_retry_has_a_new_bounded_turn_budget_and_retains_journal(self):
        settings = BuildConfig(_env_file=None, AIAE_BUILD_AGENT_TURNS=2)
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"

            async def invoke(turns):
                provider = LifecycleProvider([_agent_result(t, "tool") for t in turns])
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
            with self.assertRaisesRegex(ConflictError, "budget exhausted"):
                await invoke(reads)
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

    async def test_progressing_task_continues_from_journal_automatically(self):
        settings = BuildConfig(
            _env_file=None, AIAE_BUILD_AGENT_TURNS=2, AIAE_BUILD_AGENT_WINDOWS=2
        )
        turns = [
            self.turn(commands=[self.index]),
            self.turn(reads=[SourceRead(path=self.source.files[0].path)]),
        ] + [
            CodingTurn(
                decision="finish",
                rationale="Developer checks pass",
                commands=self.indices,
            )
        ]
        provider = LifecycleProvider([_agent_result(turn, "tool") for turn in turns])
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            continued = []

            async def run():
                return await code_with_tools(
                    provider,
                    self.request,
                    self.source,
                    self.profile,
                    workspace,
                    settings,
                    journal,
                    AsyncMock(side_effect=lambda value: value),
                    AsyncMock(),
                    lambda value, observation: None,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset(),
                )

            result = await continue_coding(run, journal, settings, continued.append)
            self.assertEqual(result, self.source)
            self.assertEqual(continued, [2])
            self.assertEqual(len(json.loads(journal.read_text())["observations"]), 3)

    async def test_window_without_saved_progress_does_not_retry(self):
        settings = BuildConfig(_env_file=None, AIAE_BUILD_AGENT_WINDOWS=3)
        run = AsyncMock(side_effect=TimeoutError)
        with TemporaryDirectory() as directory, self.assertRaises(TimeoutError):
            await continue_coding(
                run, Path(directory) / "journal.json", settings, lambda _: None
            )
        self.assertEqual(run.await_count, 1)

    async def test_read_only_window_does_not_receive_another_budget(self):
        settings = BuildConfig(
            _env_file=None, AIAE_BUILD_AGENT_TURNS=2, AIAE_BUILD_AGENT_WINDOWS=3
        )
        turns = [
            self.turn(reads=[SourceRead(path="app.py", start_line=n)])
            for n in (1, 2, 3)
        ]
        provider = LifecycleProvider([_agent_result(t, "tool") for t in turns])
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"

            async def run():
                return await code_with_tools(
                    provider,
                    self.request,
                    self.source,
                    self.profile,
                    AsyncMock(),
                    settings,
                    journal,
                    AsyncMock(side_effect=lambda v: v),
                    AsyncMock(),
                    lambda *_: None,
                    allowed_tasks={"TASK-001": {"REQ-001"}},
                    protected_paths=frozenset(),
                )

            with self.assertRaisesRegex(ConflictError, "no source change"):
                await continue_coding(run, journal, settings, lambda _: None)
            self.assertEqual(len(provider.requests), 2)
            self.assertEqual(len(json.loads(journal.read_text())["observations"]), 2)

    async def test_bad_edits_cannot_reset_the_inspection_progress_budget(self):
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
        with self.assertRaisesRegex(ConflictError, "stalled for 6 turns"):
            await self.run_agent(
                turns,
                settings=BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_AGENT_TURNS=16,
                    AIAE_BUILD_AGENT_STALL_TURNS=6,
                ),
            )
        self.assertEqual(self.commits[-1][0], self.source)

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

    async def test_new_correction_can_resume_a_stall_without_resetting_total_turns(
        self,
    ):
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_AGENT_TURNS=6,
            AIAE_BUILD_AGENT_WINDOWS=2,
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

    async def test_total_turn_ceiling_survives_a_new_request(self):
        settings = BuildConfig(
            _env_file=None, AIAE_BUILD_AGENT_TURNS=2, AIAE_BUILD_AGENT_WINDOWS=2
        )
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

            with self.assertRaisesRegex(ConflictError, "budget exhausted"):
                await continue_coding(run, journal, settings, lambda _: None)
            self.assertEqual(len(provider.requests), 4)
            with self.assertRaisesRegex(ConflictError, "budget exhausted"):
                await continue_coding(run, journal, settings, lambda _: None)
            self.assertEqual(len(provider.requests), 4)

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
        self.assertIn("reads", context["recent_tool_results"][0]["observations_json"])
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
        self.assertIn("Fix Python syntax", feedback[0]["observations_json"])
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
        context = json.loads(provider.requests[1].messages[-1].text)
        self.assertEqual(context["required_finish_commands"], self.indices)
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

    async def test_repeated_empty_actions_stop_without_spending_the_full_budget(self):
        with self.assertRaisesRegex(ConflictError, "without progress"):
            await self.run_agent([self.turn(), self.turn(), self.turn()])

    async def test_unchanged_inspections_stop_before_another_model_request(self):
        turns = [
            self.turn(reads=[SourceRead(path=self.source.files[0].path, start_line=n)])
            for n in range(1, 14)
        ] + [self.turn(commands=self.indices).model_copy(update={"decision": "finish"})]
        provider = LifecycleProvider([_agent_result(turn, "tool") for turn in turns])
        workspace = AsyncMock()
        workspace.execute.side_effect = self.result
        with TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            with self.assertRaisesRegex(ConflictError, "stalled for 12 turns"):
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
            json.loads(provider.requests[6].messages[-1].text),
        )
        self.assertEqual(len(observations), 12)
        self.assertEqual(len(provider.requests), 12)
        self.assertEqual(workspace.execute.await_count, 0)
        self.assertIn("reads", json.loads(observations[5]["observations_json"]))
        rejected = json.loads(observations[6]["observations_json"])
        self.assertTrue(rejected["inspection_rejected"])
        self.assertNotIn("reads", rejected)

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
