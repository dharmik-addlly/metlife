"""Real Docker checks for reuse, source integrity and complete process cleanup."""

import asyncio
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from core.v1.services.build.coding_agent import _lint_context
from core.v1.services.build.coding_tools import tool_context
from core.v1.services.build.coding_workspace import CodingWorkspace, lint_locations
from core.v1.services.build.schemas import BuildProject
from model.api.v1.build_runtime import BuildRuntimeProfile, RuntimeCommand


def coding_profile() -> BuildRuntimeProfile:
    """Provision tiny standard-library commands; this is a tool fixture only."""
    return BuildRuntimeProfile(
        id="coding-fixture",
        image="python:3.14-slim",
        description="Standard library coding workspace fixture",
        instructions="Run the configured fixture checks; no application template.",
        required_files=["sample.py"],
        developer_test_globs=["test_*.py"],
        commands=[
            RuntimeCommand(
                stage="setup",
                argv=[
                    "python3",
                    "-c",
                    "from pathlib import Path; p=Path('/work/install-count'); "
                    "p.write_text(str(int(p.read_text())+1) if p.exists() else '1')",
                ],
            ),
            RuntimeCommand(
                stage="lint",
                argv=["python3", "-c", "from sample import value; assert value()==7"],
            ),
            RuntimeCommand(
                stage="build", argv=["python3", "-m", "compileall", "-q", "."]
            ),
            RuntimeCommand(
                stage="test",
                argv=[
                    "python3",
                    "-c",
                    "from pathlib import Path; "
                    "assert Path('/work/install-count').read_text()=='1'; "
                    "assert not list(Path('/verification').iterdir())",
                ],
            ),
            RuntimeCommand(
                stage="acceptance",
                argv=["python3", "-c", "raise RuntimeError('Must remain independent')"],
            ),
        ],
    )


def coding_project() -> BuildProject:
    """Supply a bounded fixture whose bytes must remain host-authoritative."""
    return BuildProject(
        title="Source integrity fixture",
        runtime_id="coding-fixture",
        files=[dict(path="sample.py", content="def value(): return 7\n")],
        tasks=[
            dict(
                task_id="TASK-001",
                requirement_ids=["REQ-001"],
                paths=["sample.py"],
                explanation="Exercise tools",
            )
        ],
        limitations=["Not a generated-application quality benchmark"],
    )


class LintFeedbackTests(unittest.TestCase):
    def test_type_errors_and_test_failures_share_current_line_anchors(self):
        project = coding_project()
        file = project.files[0]
        file.path = "frontend/src/ui.tsx"
        file.content = "first\nsecond\nthird\nfourth"
        sites = lint_locations(
            [
                "src/ui.tsx(2,4): error TS2322: type mismatch",
                "src/ui.tsx(2,5): error TS2345: argument mismatch",
                "backend/server.py:15: error: bad call [arg-type]",
                "backend/tests/test_api.py:31: AssertionError",
                "../outside.py:12: error: private",
            ],
            cwd="frontend",
        )
        self.assertEqual(sites["frontend/src/ui.tsx"], [2])
        self.assertNotIn("frontend/../outside.py", sites)
        self.assertEqual(
            lint_locations(
                [
                    "backend/server.py:15: error: bad call [arg-type]",
                    "backend/tests/test_api.py:31: AssertionError",
                ]
            ),
            {"backend/server.py": [15], "backend/tests/test_api.py": [31]},
        )
        checks = [
            {
                "commands": [
                    {"index": 1, "exit_code": 1, "lint_locations": sites},
                    {"index": 2, "exit_code": 1, "lint_locations": {file.path: [4]}},
                ]
            }
        ]
        found = _lint_context(project, checks)[file.path]
        self.assertEqual(
            found["lines"], {1: "first", 2: "second", 3: "third", 4: "fourth"}
        )
        self.assertEqual(found["commands"], [1, 2])

    def test_only_current_issues_reference_actual_project_lines(self):
        sites = lint_locations(
            [
                "  --> backend/main.py:1:4",
                "/work/project/frontend/src/App.tsx",
                "  36:18  error  Unexpected type",
            ]
        )
        self.assertEqual(sites, {"backend/main.py": [1], "frontend/src/App.tsx": [36]})
        source = coding_project()
        source.files[0].path = "backend/main.py"
        checks = [{"commands": [{"index": 4, "lint_locations": sites, "exit_code": 1}]}]
        found = _lint_context(source, checks)
        self.assertEqual(set(found), {"backend/main.py"})
        self.assertEqual(found["backend/main.py"]["lines"][1], "def value(): return 7")
        checks.append({"commands": [{"index": 4, "exit_code": 0}]})
        self.assertFalse(_lint_context(source, checks))


@unittest.skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1",
    "Enable Docker tool integration checks",
)
class CodingWorkspaceTests(unittest.IsolatedAsyncioTestCase):
    async def test_prewarm_starts_only_idle_controller_then_reuses_it(self):
        with TemporaryDirectory() as root:
            workspace = CodingWorkspace(
                coding_profile(), "python:3.14-slim", Path(root)
            )
            try:
                workspace.prewarm(30)
                code, expired, _ = await workspace.start(30)
                self.assertEqual((code, expired), (0, False))
                self.assertFalse(workspace.prepared)
                self.assertFalse((Path(root) / "project/coding-input.json").exists())
                result = await workspace.execute(coding_project(), [1], 30)
                self.assertEqual(result["exit_code"], 0)
                self.assertTrue(workspace.prepared)
            finally:
                await workspace.close()

    async def test_parallel_checks_keep_diagnostics_in_command_order(self):
        profile = coding_profile()
        profile.parallel_static_checks = True
        profile.commands[1].argv[-1] = (
            "from pathlib import Path; import time; "
            "deadline = time.monotonic() + 3\n"
            "while not Path('/work/ready').exists():\n"
            "    assert time.monotonic() < deadline\n"
            "    time.sleep(0.01)\n"
            "print('backend diagnostic'); raise SystemExit(2)"
        )
        profile.commands.insert(
            2,
            RuntimeCommand(
                stage="lint",
                cwd="frontend",
                argv=[
                    "python3",
                    "-c",
                    "from pathlib import Path; Path('/work/ready').touch(); "
                    "print('frontend diagnostic'); raise SystemExit(3)",
                ],
            ),
        )
        source = coding_project()
        source.files.append(
            source.files[0].model_copy(update={"path": "frontend/app.py"})
        )
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(source, [1, 2, 3], 30)
            finally:
                await workspace.close()
        self.assertEqual(result["exit_code"], 2, result)
        self.assertEqual([row["index"] for row in result["commands"]], [0, 1, 2])
        self.assertEqual(
            [row["output_excerpt"] for row in result["commands"][1:]],
            ["backend diagnostic\n", "frontend diagnostic\n"],
        )

    async def test_repeated_developer_suite_starts_with_setup_data(self):
        profile = coding_profile()
        profile.commands[0].argv[-1] += (
            "; import os; (Path(os.environ['AIAE_DATA_DIR']) / 'seed').touch()"
        )
        profile.commands[3].argv[-1] = (
            "import os; from pathlib import Path; "
            "data = Path(os.environ['AIAE_DATA_DIR']); "
            "assert (data / 'seed').exists(); "
            "assert Path('/work/install-count').read_text() == '1'; "
            "(data / 'test-record').touch(exist_ok=False)"
        )
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                for _ in range(2):
                    result = await workspace.execute(coding_project(), [3], 30)
                    self.assertEqual(result["exit_code"], 0, result["output"])
                self.assertEqual(workspace.counter, 2)
            finally:
                await workspace.close()

    async def test_quality_failures_are_collected_without_running_build(self):
        profile = coding_profile()
        profile.commands = [
            profile.commands[0],
            RuntimeCommand(
                stage="lint",
                argv=[
                    "python3",
                    "-c",
                    "print('python-lint-failure'); raise SystemExit(2)",
                ],
            ),
            RuntimeCommand(
                stage="typecheck",
                argv=[
                    "python3",
                    "-c",
                    "print('typescript-type-failure'); raise SystemExit(3)",
                ],
            ),
            RuntimeCommand(
                stage="lint", argv=["python3", "-c", "print('remaining-lint-passed')"]
            ),
            RuntimeCommand(
                stage="build", argv=["python3", "-c", "print('build-must-not-run')"]
            ),
        ]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                source = coding_project()
                indices = [1, 2, 3, 4]
                result = await workspace.execute(source, indices, 30)
                self.assertEqual(result["exit_code"], 2, result)
                self.assertEqual([r["index"] for r in result["commands"]], [0, 1, 2, 3])
                self.assertIn("python-lint-failure", result["output"])
                self.assertIn("typescript-type-failure", result["output"])
                self.assertIn("remaining-lint-passed", result["output"])
                self.assertNotIn("build-must-not-run", result["output"])
                repeated = await workspace.execute(source, indices, 30)
                self.assertTrue(repeated["reused"])
                self.assertEqual(workspace.counter, 1)
                self.assertEqual(repeated["output_sha256"], result["output_sha256"])
                subset = await workspace.execute(source, [2], 30)
                self.assertTrue(subset["reused"])
                self.assertEqual(subset["exit_code"], 3)
                self.assertEqual(subset["commands"], [result["commands"][2]])
                self.assertEqual(workspace.counter, 1)
                source.files[0].content += "\n# new source snapshot\n"
                changed = await workspace.execute(source, indices, 30)
                self.assertEqual(workspace.counter, 2)
                self.assertNotEqual(changed["source_sha256"], result["source_sha256"])
            finally:
                await workspace.close()

    async def test_each_failed_command_retains_diagnostics_after_combined_log_crop(
        self,
    ):
        profile = coding_profile()
        profile.commands = [
            profile.commands[0],
            *[
                RuntimeCommand(
                    stage=stage,
                    argv=[
                        "python3",
                        "-c",
                        f"print('{stage}-first\\n' + 'x'*20000 + "
                        f"'\\n{stage}-last'); raise SystemExit(2)",
                    ],
                )
                for stage in ("lint", "typecheck")
            ],
        ]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [1, 2], 30)
                self.assertNotIn("lint-first", result["output"])
                large_context = json.dumps(
                    {
                        "execution": result,
                        "reads": [{"text": "z" * 18000, "truncated": False}],
                    }
                )
                compact = json.loads(tool_context(large_context))["execution"]
                for record in compact["commands"]:
                    if not record["exit_code"]:
                        continue
                    self.assertIn(record["stage"] + "-first", record["output_excerpt"])
                    self.assertIn(record["stage"] + "-last", record["output_excerpt"])
                    self.assertLess(len(record["output_excerpt"]), 1800)
            finally:
                await workspace.close()

    async def test_failed_setup_never_runs_quality_checks(self):
        profile = coding_profile()
        profile.commands[0] = RuntimeCommand(
            stage="install",
            argv=[
                "python3",
                "-c",
                "print('dependency-install-failed'); raise SystemExit(4)",
            ],
        )
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [1, 2], 30)
                self.assertEqual(result["exit_code"], 4, result)
                self.assertEqual([r["index"] for r in result["commands"]], [0])
                self.assertFalse(workspace.prepared)
                self.assertFalse(workspace.started)
            finally:
                await workspace.close()

    async def test_quiet_junit_failure_reaches_the_coding_observation(self):
        profile = coding_profile()
        profile.developer_reports = ["developer.xml"]
        profile.commands[3].argv = [
            "python3",
            "-c",
            "from pathlib import Path; "
            "Path('/work/reports/developer.xml').write_text("
            "'<testsuite><testcase><failure>Expected a visible control; received none'"
            "'</failure></testcase></testsuite>'); "
            "raise SystemExit(1)",
        ]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [3], 30)
                self.assertEqual(result["exit_code"], 1)
                self.assertIn("AIAE_CODING_TEST_FAILURE=", result["output"])
                self.assertIn(
                    "Expected a visible control; received none", result["output"]
                )
            finally:
                await workspace.close()

    async def test_four_projects_execute_concurrently_without_shared_source_or_state(
        self,
    ):
        """Equal source paths in concurrent jobs must retain separate values/state."""
        with TemporaryDirectory() as directory:

            async def execute(number):
                profile = coding_profile()
                source = coding_project()
                source.files[0].content = f"def value(): return {number}\n"
                profile.commands[1].argv = [
                    "python3",
                    "-c",
                    "from sample import value; from pathlib import Path; "
                    f"assert value() == {number}; "
                    "p=Path('/work/project-isolation'); "
                    "assert not p.exists(); p.write_text('created'); "
                    "print('project-check-passed')",
                ]
                workspace = CodingWorkspace(
                    profile, profile.image, Path(directory) / str(number)
                )
                try:
                    result = await workspace.execute(source, [1], 30)
                    self.assertEqual(result["exit_code"], 0, result["output"])
                    self.assertIn("project-check-passed", result["output"])
                    return workspace.name
                finally:
                    await workspace.close()

            names = await asyncio.gather(*(execute(n) for n in range(4)))
            self.assertEqual(len(set(names)), 4)

    async def test_dependency_network_is_detached_before_first_developer_command(self):
        profile = coding_profile()
        profile.dependency_network = "bridge"
        profile.commands[1].argv = [
            "python3",
            "-c",
            "from pathlib import Path; "
            "assert not any(line.split()[1]=='00000000' "
            "for line in Path('/proc/net/route').read_text().splitlines()[1:])",
        ]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [1], 20)
                self.assertEqual(result["exit_code"], 0, result["output"])
            finally:
                await workspace.close()

    async def test_reuse_preserves_setup_and_never_mounts_acceptance_implementation(
        self,
    ):
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(
                coding_profile(), "python:3.14-slim", Path(directory)
            )
            try:
                first = await workspace.execute(coding_project(), [1, 2, 3], 20)
                second = await workspace.execute(coding_project(), [1, 2, 3], 20)
                self.assertEqual(first["exit_code"], 0, first)
                self.assertEqual(second["exit_code"], 0, second)
                self.assertEqual([r["index"] for r in second["commands"]], [1, 2, 3])
                with self.assertRaisesRegex(ValueError, "developer commands"):
                    await workspace.execute(coding_project(), [4], 20)
            finally:
                await workspace.close()

    async def test_dynamic_diagnostic_runs_under_the_provisioned_policy(self):
        profile = coding_profile()
        profile.allow_project_commands = True
        profile.allowed_executables = ["python3"]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            diagnostic = RuntimeCommand(
                stage="lint",
                argv=["python3", "-c", "from sample import value; assert value()==7"],
            )
            try:
                result = await workspace.execute(
                    coding_project(), [], 30, diagnostics=[diagnostic]
                )
                self.assertEqual(result["exit_code"], 0, result)
                self.assertEqual(result["diagnostics"][0]["offset"], 0)
                self.assertEqual(result["diagnostics"][0]["exit_code"], 0)
                self.assertTrue(workspace.started)
                failed = await workspace.execute(
                    coding_project(),
                    [],
                    30,
                    diagnostics=[
                        RuntimeCommand(
                            stage="test", argv=["python3", "-c", "raise SystemExit(7)"]
                        )
                    ],
                )
                self.assertEqual(failed["exit_code"], 7)
                self.assertTrue(workspace.started)
                reused = await workspace.execute(
                    coding_project(), [], 30, diagnostics=[diagnostic]
                )
                self.assertEqual(reused["exit_code"], 0)
                self.assertTrue(workspace.prepared)
                with self.assertRaisesRegex(ValueError, "provisioned tool policy"):
                    await workspace.execute(
                        coding_project(), [], 30, diagnostics=[diagnostic] * 5
                    )
                with self.assertRaisesRegex(ValueError, "provisioned tool policy"):
                    await workspace.execute(
                        coding_project(),
                        [],
                        30,
                        diagnostics=[
                            RuntimeCommand(stage="lint", argv=["/bin/sh", "-c", "true"])
                        ],
                    )
                with self.assertRaisesRegex(ValueError, "provisioned tool policy"):
                    await workspace.execute(
                        coding_project(),
                        [],
                        30,
                        diagnostics=[
                            RuntimeCommand(stage="acceptance", argv=["python3", "-V"])
                        ],
                    )
            finally:
                await workspace.close()

    async def test_command_side_source_edit_is_rejected_and_container_removed(self):
        profile = coding_profile()
        profile.commands[1].argv = [
            "python3",
            "-c",
            "from pathlib import Path; Path('sample.py').write_text('corrupted')",
        ]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [1], 20)
                self.assertNotEqual(result["exit_code"], 0)
                self.assertIn("Command-side edits rejected", result["output"])
                self.assertFalse(workspace.started)
            finally:
                await workspace.close()

    async def test_timeout_kills_container_and_cannot_be_a_success(self):
        profile = coding_profile()
        profile.commands[1].argv = ["python3", "-c", "while True: pass"]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                result = await workspace.execute(coding_project(), [1], 1)
                self.assertTrue(result["timed_out"])
                self.assertFalse(workspace.started)
            finally:
                await workspace.close()

    async def test_cancellation_removes_the_whole_warm_container(self):
        profile = coding_profile()
        profile.commands[1].argv = ["python3", "-c", "while True: pass"]
        with TemporaryDirectory() as directory:
            workspace = CodingWorkspace(profile, profile.image, Path(directory))
            try:
                task = asyncio.create_task(workspace.execute(coding_project(), [1], 20))
                await asyncio.sleep(0.7)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await task
            finally:
                await workspace.close()
            process = await asyncio.create_subprocess_exec(
                "docker",
                "inspect",
                workspace.name,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            self.assertNotEqual(await process.wait(), 0)
