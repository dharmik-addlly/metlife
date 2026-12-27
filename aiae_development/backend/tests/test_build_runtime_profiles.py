"""Check stack-neutral selection, manifests, native coverage and report integrity."""

import asyncio
import base64
import json
import sys
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from urllib.error import HTTPError
from urllib.request import Request

from pydantic import ValidationError

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.build.model_generation import visual_review_sources
from core.v1.services.build.native_contract import native_evidence
from core.v1.services.build.profile_harness import (
    acceptance_argv,
    capture_review_image,
    launch_review_browser,
)
from core.v1.services.build.profile_runner import ProfileBuildRunner
from core.v1.services.build.prompt_context import native_acceptance_instruction
from core.v1.services.build.runner import DockerBuildRunner
from core.v1.services.build.runtime_selection import (
    initial_request,
    runtime_instruction,
    select_runtime,
)
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.validation import (
    reuse_approved_preview,
    source_contract,
    validate_project,
    validate_suite,
)
from model.api.v1.build_runtime import (
    BuildRuntimeProfile,
    BuildRuntimeSelection,
    RuntimeCommand,
)
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import (
    environment_plan,
    native_profile,
    native_project,
    native_verification,
)
from utils.v1.errors import ConflictError


class RuntimeContractTests(unittest.TestCase):
    def test_multi_profile_planning_and_selection_share_operator_options(self):
        from core.v1.services.build.runtime_selection import _profile_capabilities
        from core.v1.services.delivery_stages.architecture_profile import (
            acceptance_environment,
        )

        paths = [
            RUNTIME_PROFILES_DIR / f
            for f in ("profiles.json", "python-browser.json", "react-fastapi.json")
        ]
        settings = BuildConfig(_env_file=None, AIAE_BUILD_PROFILE_FILES=paths)
        profiles = settings.AIAE_BUILD_PROFILES
        choices = acceptance_environment(profiles)
        self.assertEqual(len(profiles), 5)
        for profile in profiles:
            self.assertIn(profile.id, choices)
            profile.environment["TEST_KEY"] = "private-operator-value"
            profile.managed_files["extra.txt"] = "private-managed-content"
            evidence = _profile_capabilities(profile)
            self.assertEqual(evidence["id"], profile.id)
            self.assertIn("TEST_KEY", evidence["environment_keys"])
            self.assertNotIn("private-operator-value", json.dumps(evidence))
            self.assertNotIn("private-managed-content", json.dumps(evidence))
        with self.assertRaisesRegex(ValidationError, "Duplicate runtime profile ID"):
            BuildConfig(_env_file=None, AIAE_BUILD_PROFILE_FILES=paths * 2)

    def test_http_setup_checks_real_status_and_required_json_state(self):
        from core.v1.services.build import profile_harness

        request = Request(
            "http://127.0.0.1:8000/intake?token=private-value",
            data=b"{}",
            headers={"Authorization": "Bearer private-value"},
        )

        class Reply(BytesIO):
            status = 201

        with (
            patch.dict(
                profile_harness.os.environ,
                {"AIAE_ACCEPTANCE_URL": "http://127.0.0.1:8000"},
            ),
            patch.object(profile_harness, "build_opener") as opener,
        ):
            opener.return_value.open.return_value = Reply(
                b'{"id":"lead-1","status":"active"}'
            )
            result = profile_harness.require_http_setup(
                request,
                201,
                step="Create eligible lead",
                expected_fields={"status": "active"},
            )
            self.assertEqual(result["id"], "lead-1")
            opener.return_value.open.assert_called_once_with(request, timeout=10)

            opener.return_value.open.return_value = Reply(
                b'{"id":"lead-1","status":"private-value"}'
            )
            with self.assertRaisesRegex(
                AssertionError, "required fields: status"
            ) as err:
                profile_harness.require_http_setup(
                    request,
                    201,
                    step="Create eligible lead",
                    expected_fields={"status": "active"},
                )
            self.assertNotIn("private-value", str(err.exception))

            opener.return_value.open.side_effect = HTTPError(
                request.full_url, 403, "private-value", None, None
            )
            with self.assertRaisesRegex(
                AssertionError, "expected HTTP 201, observed HTTP 403"
            ) as err:
                profile_harness.require_http_setup(
                    request, 201, step="Create eligible lead"
                )
            self.assertNotIn("private-value", str(err.exception))
            self.assertNotIn("token=", str(err.exception))

    def test_generated_setup_labels_are_redacted_without_skipping_the_http_check(self):
        from core.v1.services.build import profile_harness

        request = Request("http://127.0.0.1:8000/tasks", data=b"{}")
        with (
            patch.dict(
                profile_harness.os.environ,
                {"AIAE_ACCEPTANCE_URL": "http://127.0.0.1:8000"},
            ),
            patch.object(profile_harness, "build_opener") as opener,
        ):
            for label in (
                "Register test@example.com",
                "Create task 'private'",
                "x" * 200,
            ):
                with self.subTest(label=label):
                    opener.return_value.open.side_effect = HTTPError(
                        request.full_url, 403, "private", None, None
                    )
                    with self.assertRaisesRegex(
                        AssertionError, "expected HTTP 201, observed HTTP 403"
                    ) as err:
                        profile_harness.require_http_setup(request, 201, step=label)
                    self.assertNotIn(label, str(err.exception))
            self.assertEqual(opener.return_value.open.call_count, 3)

    def test_repaired_case_runs_first_without_dropping_regression_cases(self):
        from core.v1.services.build import profile_harness

        selected = ["test_first", "test_g5", "test_last"]
        command = acceptance_argv(
            {"acceptance_filter_args": ["-k", "${TEST_NAMES}"]},
            ["python", "-m", "pytest", "/verification"],
            selected,
            isolated=True,
            priority_cases=("test_g5",),
        )
        items = [SimpleNamespace(name=name) for name in (*selected, "test_other_task")]
        config = SimpleNamespace(hook=Mock())

        def collect(args, *, plugins):
            self.assertIn("--maxfail=1", args)
            before = sys.modules.get("conftest")
            for partition in ("part-001", "part-002"):
                path = Path("/verification") / partition / "test_example.py"
                helper = SimpleNamespace(__file__=str(path.with_name("conftest.py")))
                config.pluginmanager = Mock()
                config.pluginmanager.get_plugin.return_value = helper
                collector = SimpleNamespace(path=path, config=config)
                hook = plugins[0].pytest_make_collect_report(collector)
                next(hook)
                self.assertIs(sys.modules["conftest"], helper)
                hook.close()
                self.assertIs(sys.modules.get("conftest"), before)
            plugins[-1].pytest_collection_modifyitems(config, items)
            return 0

        with (
            patch.object(profile_harness.sys, "argv", command[2:]),
            patch.dict(
                sys.modules,
                {
                    "pytest": SimpleNamespace(
                        main=collect,
                        hookimpl=lambda **_: lambda fn: fn,
                        Module=SimpleNamespace,
                        fixture=lambda fn=None, **_: (
                            fn if fn is not None else lambda f: f
                        ),
                    )
                },
            ),
            self.assertRaises(SystemExit) as finished,
        ):
            profile_harness.main()
        self.assertEqual(finished.exception.code, 0)
        self.assertEqual(
            [item.name for item in items], ["test_g5", "test_first", "test_last"]
        )
        config.hook.pytest_deselected.assert_called_once()

    def test_affected_group_collects_all_failures_before_stopping(self):
        from core.v1.services.build import profile_harness

        command = acceptance_argv(
            {"acceptance_filter_args": ["-k", "${TEST_NAMES}"]},
            ["python", "-m", "pytest", "/verification"],
            ["test_first", "test_second", "test_other"],
            isolated=True,
            priority_cases=("test_first", "test_second"),
        )
        session = SimpleNamespace(shouldfail=False, testsfailed=0)
        config = SimpleNamespace(option=SimpleNamespace(maxfail=1))
        first, second, other = (
            SimpleNamespace(name=name, session=session, config=config)
            for name in ("test_first", "test_second", "test_other")
        )

        def collect(args, *, plugins):
            self.assertIn("--maxfail=1", args)
            group = plugins[-1]

            def run(item, following):
                protocol = group.pytest_runtest_protocol(item, following)
                next(protocol)
                self.assertEqual(config.option.maxfail, 0)
                session.testsfailed += 1
                with self.assertRaises(StopIteration):
                    next(protocol)
                self.assertEqual(config.option.maxfail, 1)

            run(first, second)
            self.assertFalse(session.shouldfail)
            run(second, other)
            self.assertTrue(session.shouldfail)
            self.assertEqual(session.testsfailed, 2)
            return 1

        with (
            patch.object(profile_harness.sys, "argv", command[2:]),
            patch.dict(
                sys.modules,
                {
                    "pytest": SimpleNamespace(
                        main=collect,
                        hookimpl=lambda **_: lambda fn: fn,
                        Module=SimpleNamespace,
                        fixture=lambda fn=None, **_: fn or (lambda f: f),
                    )
                },
            ),
            self.assertRaises(SystemExit),
        ):
            profile_harness.main()

    def test_probe_and_standard_verification_share_read_only_inputs(self):
        runner = ProfileBuildRunner(native_profile("python"), "image", 120)
        for phase in ("verify", "verify_probe", "verify_imports", "visual_verify"):
            with self.subTest(phase=phase):
                command = runner.verifier_command(
                    Path("workspace"), "candidate", "qa", [], phase=phase
                )
                mounts = [arg for arg in command if arg.startswith("type=bind,")]
                self.assertTrue(all(arg.endswith(",readonly") for arg in mounts))
                targets = {arg.split("target=")[1].split(",")[0] for arg in mounts}
                expected = {"/profile_harness.py"}
                expected.add(
                    "/prototype.html" if phase == "visual_verify" else "/verification"
                )
                if phase in {"verify", "verify_probe"}:
                    expected.update({"/runtime.json", "/developer-reports"})
                self.assertEqual(targets, expected)

    def test_verifier_entrypoint_preserves_negative_control_purpose(self):
        from core.v1.services.build import profile_harness

        for phase, negative_control in (("verify", False), ("verify_probe", True)):
            with (
                patch.object(
                    profile_harness.sys, "argv", ["harness", phase, "test_delete"]
                ),
                patch.object(Path, "read_text", return_value="{}"),
                patch.object(profile_harness, "run_verifier") as verify,
            ):
                profile_harness.main()
            verify.assert_called_once_with(
                {}, ["test_delete"], negative_control=negative_control
            )

    def test_negative_control_runs_every_selected_case_after_first_failure(self):
        command = [
            "python",
            "-m",
            "pytest",
            "/verification",
            "--junitxml=/reports/acceptance.xml",
        ]
        profile = {"acceptance_filter_args": ["-k", "${TEST_NAMES}"]}
        selected = ["test_delete_success", "test_delete_pagination"]
        args = acceptance_argv(
            profile, command, selected, isolated=True, negative_control=True
        )
        self.assertIn(json.dumps(selected), args)
        self.assertNotIn("--maxfail=1", args)
        self.assertIn("--maxfail=0", args)
        self.assertIn("--junitxml=/reports/acceptance.xml", args)

    def test_isolated_acceptance_stops_at_first_failure_and_keeps_report(self):
        command = [
            "python",
            "-m",
            "pytest",
            "/verification",
            "--junitxml=/reports/acceptance.xml",
        ]
        profile = {"acceptance_filter_args": ["-k", "${TEST_NAMES}"]}
        for selected in ([], ["test_create_lead"]):
            args = acceptance_argv(profile, command, selected, isolated=True)
            self.assertIn("--maxfail=1", args)
            self.assertIn("--junitxml=/reports/acceptance.xml", args)
        self.assertEqual(acceptance_argv(profile, command, [], isolated=False), command)

    def test_custom_acceptance_selectors_keep_their_configured_arguments(self):
        command = ["node", "--test", "/verification/acceptance.js"]
        profile = {
            "acceptance_filter_args": ["--test-name-pattern=${TEST_NAMES}"],
            "acceptance_filter_joiner": "|",
        }
        self.assertEqual(
            acceptance_argv(profile, command, ["one", "two"], isolated=False),
            [*command, "--test-name-pattern=one|two"],
        )
        self.assertEqual(acceptance_argv(profile, command, [], isolated=False), command)

    def test_runtime_prompt_selects_the_actual_acceptance_boundary(self):
        """Do not present an in-process candidate mount as an HTTP fixture."""
        profile = native_profile("python-pytest")
        in_process = runtime_instruction(profile)
        self.assertIn("## In-process acceptance", in_process)
        self.assertIn("AIAE_PROJECT_DIR", in_process)
        self.assertNotIn("AIAE_ACCEPTANCE_URL", in_process)

        isolated = runtime_instruction(
            profile.model_copy(
                update={
                    "allow_project_commands": False,
                    "acceptance_server": ["/work/venv/bin/python", "app.py"],
                }
            )
        )
        self.assertIn("## Isolated HTTP acceptance", isolated)
        self.assertIn("AIAE_ACCEPTANCE_URL", isolated)
        self.assertIn("AIAE_ACCEPTANCE_DEVELOPER_REPORTS_DIR", isolated)
        self.assertNotIn("## In-process acceptance", isolated)
        self.assertNotIn("AIAE_PROJECT_DIR", isolated)

    def test_independent_review_gets_the_isolated_browser_capability(self):
        """The shared evidence boundary reflects the selected verifier image."""
        for runtime_id in ("react-fastapi", "python-browser"):
            with self.subTest(runtime=runtime_id):
                path = RUNTIME_PROFILES_DIR / f"{runtime_id}.json"
                profile = BuildConfig(
                    AIAE_BUILD_PROFILES_FILE=path,
                    AIAE_BUILD_PROFILES=[],
                ).AIAE_BUILD_PROFILES[0]
                boundary = native_acceptance_instruction(profile)
                self.assertIn("already provisions `playwright.sync_api`", boundary)
                self.assertIn("post-reload UI assertion", boundary)
        self.assertNotIn(
            "playwright.sync_api",
            native_acceptance_instruction(native_profile("python-pytest")),
        )

    def test_verifier_reuses_browser_but_closes_each_test_context(self):
        from core.v1.services.build import profile_harness

        browser = Mock()
        contexts = [Mock(), Mock()]
        browser.new_context.side_effect = contexts
        playwright = Mock()
        playwright.chromium.launch.return_value = browser
        manager = Mock()
        manager.__enter__ = Mock(return_value=playwright)
        manager.__exit__ = Mock(return_value=False)

        def collect(args, *, plugins):
            runner = plugins[0]
            launch = runner._aiae_chromium()
            shared = next(launch)
            for context in contexts:
                fixture = runner.aiae_browser_context(shared, None)
                self.assertIs(next(fixture), context)
                fixture.close()
                context.close.assert_called_once()
            launch.close()
            return 0

        with (
            patch.dict(
                sys.modules,
                {
                    "pytest": SimpleNamespace(
                        main=collect,
                        hookimpl=lambda **_: lambda fn: fn,
                        fixture=lambda fn=None, **_: fn or (lambda f: f),
                    ),
                    "playwright.sync_api": SimpleNamespace(
                        sync_playwright=lambda: manager
                    ),
                },
            ),
            patch.object(sys, "argv", ["profile_harness.py", "pytest"]),
            self.assertRaises(SystemExit) as exit_code,
        ):
            profile_harness._run_pytest("pytest")
        self.assertEqual(exit_code.exception.code, 0)
        playwright.chromium.launch.assert_called_once()
        browser.close.assert_called_once()

    def test_visual_browser_retries_only_a_native_startup_crash_once(self):
        chromium = Mock()
        browser = object()
        crash = RuntimeError("process did exit: exitCode=null, signal=SIGSEGV")
        chromium.launch.side_effect = [crash, browser]
        self.assertIs(launch_review_browser(chromium), browser)
        self.assertEqual(chromium.launch.call_count, 2)
        chromium.reset_mock()
        chromium.launch.side_effect = [crash, crash]
        with self.assertRaisesRegex(RuntimeError, "SIGSEGV"):
            launch_review_browser(chromium)
        self.assertEqual(chromium.launch.call_count, 2)
        chromium.reset_mock()
        chromium.launch.side_effect = RuntimeError("Executable missing")
        with self.assertRaisesRegex(RuntimeError, "Executable missing"):
            launch_review_browser(chromium)
        chromium.launch.assert_called_once()

    def test_visual_capture_retries_only_until_image_fits(self):
        page = Mock()
        fits = b"x" * 65_000
        page.screenshot.side_effect = [b"x" * 65_001, fits, b"unexpected"]
        self.assertEqual(capture_review_image(page, "prototype at 1200×800"), fits)
        self.assertEqual(
            [call.kwargs["quality"] for call in page.screenshot.call_args_list],
            [48, 36],
        )
        page.reset_mock(side_effect=True)
        page.screenshot.return_value = fits
        self.assertEqual(capture_review_image(page, "application at 390×844"), fits)
        page.screenshot.assert_called_once()
        self.assertEqual(page.screenshot.call_args.kwargs["quality"], 48)

    def test_visual_capture_reports_which_image_stayed_oversized(self):
        page = Mock()
        page.screenshot.return_value = b"x" * 65_001
        with self.assertRaisesRegex(RuntimeError, "application at 390×844.*65,000"):
            capture_review_image(page, "application at 390×844")
        self.assertEqual(page.screenshot.call_count, 5)

    def test_visual_sources_require_both_pairs_and_exact_candidate(self):
        image = base64.b64encode(b"\xff\xd8\xfffixture").decode()
        pairs = [
            dict(
                width=width,
                height=height,
                application_path="/login",
                prototype=image,
                application=image,
            )
            for width, height in ((1200, 800), (390, 844))
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "visual-review.json"
            evidence = {"project_sha256": "candidate", "pairs": pairs}
            path.write_text(json.dumps(evidence))
            sources = visual_review_sources(path, "candidate")
            self.assertEqual(len(sources), 4)
            self.assertEqual(
                sources[-1].display_name, "application entry 390x844 at /login"
            )
            self.assertEqual(sources[-1].media_type, "image/jpeg")
            self.assertEqual(visual_review_sources(path, "different candidate"), ())
            del pairs[-1]["application"]
            path.write_text(json.dumps(evidence))
            self.assertEqual(visual_review_sources(path, "candidate"), ())

    def test_verification_cannot_supply_the_subject_application(self):
        suite, profile = native_verification("python"), native_profile("python")
        profile.verification_file_globs = ["test_*.py", "conftest.py"]
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        for path in ("app.py", "README.md", "part-007/app.py"):
            with self.subTest(path=path):
                contaminated = suite.model_copy(
                    update={
                        "files": [*suite.files, ProjectFile(path=path, content="x=1")]
                    }
                )
                with self.assertRaisesRegex(ValueError, "not application source"):
                    validate_suite(
                        contaminated, {"TC-001", "TC-002"}, {"REQ-001"}, profile
                    )
        profile.verification_file_globs.append("**/test_*.py")
        suite.files[0].path = "backend/tests/test_acceptance.py"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        suite.files.append(ProjectFile(path="backend/core/app.py", content="x=1"))
        with self.assertRaisesRegex(ValueError, "not application source"):
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)

    def test_native_verification_paths_match_the_actual_command_target(self):
        suite, profile = native_verification("node"), native_profile("node")
        suite.files[0].path = "tests/test_acceptance.cjs"
        with self.assertRaisesRegex(ValueError, "acceptance command target"):
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        suite.cases[0].test_name = "not_in_the_actual_source"
        with self.assertRaises(ValueError) as rejected:
            validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        self.assertIn("Missing exact executable names", str(rejected.exception))
        self.assertIn("acceptance command target", str(rejected.exception))
        suite.cases[0].test_name = "test_sum"
        profile.commands[-1].argv[-1] = "${VERIFICATION}/tests/*.cjs"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)
        profile.commands[-1].argv[-1] = "${VERIFICATION}/tests"
        validate_suite(suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile)

    def test_non_ui_project_does_not_receive_an_unrelated_html_prototype(self):
        candidate = native_project("node")
        candidate.files.append(ProjectFile(path="prototype.html", content="unneeded"))
        result = reuse_approved_preview(candidate, build_evidence(ui=False))
        self.assertNotIn("prototype.html", {file.path for file in result.files})

    def test_native_sources_and_standards_are_not_forced_into_python(self):
        for path in (
            "src/main.go",
            "src/App.tsx",
            "pom.xml",
            "build.gradle",
            "App.csproj",
            "Cargo.lock",
            "Dockerfile",
            ".env.example",
            ".mvn/wrapper/maven-wrapper.properties",
            ".cargo/config.toml",
        ):
            ProjectFile(path=path, content="example")
        profile = native_profile("node")
        with self.assertRaises(ValidationError):
            native_project("node").model_validate(
                native_project("node").model_dump(exclude={"runtime_id"})
            )
        plan, _ = source_contract(build_evidence())
        validate_project(native_project("node"), plan, profile)
        validate_suite(
            native_verification("node"), {"TC-001", "TC-002"}, {"REQ-001"}, profile
        )
        with self.assertRaises(ValueError):
            validate_project(native_project("node"), plan)
        with self.assertRaises(ValidationError):
            RuntimeCommand(
                stage="build", argv=["npm", "run", "build"], cwd="../outside"
            )

    def test_real_reports_require_each_frozen_case_and_reject_skips_and_empty_suites(
        self,
    ):
        suite, profile = native_verification("node"), native_profile("node")

        def log(acceptance):
            return "\n".join(
                "AIAE_NATIVE_REPORT="
                + json.dumps(
                    dict(
                        kind=kind,
                        path=path,
                        content=base64.b64encode(xml.encode()).decode(),
                    )
                )
                for kind, path, xml in (
                    (
                        "developer",
                        "developer.xml",
                        '<testsuite><testcase name="developer"/></testsuite>',
                    ),
                    ("acceptance", "acceptance.xml", acceptance),
                )
            )

        valid = (
            '<testsuite><testcase name="test_sum"/>'
            '<testcase name="test_precision"/></testsuite>'
        )
        summary, reports = native_evidence(log(valid), suite, profile)
        self.assertEqual(summary["tests_run"], 3)
        self.assertEqual(len(reports), 2)
        skipped = valid.replace(
            'name="test_sum"/>', 'name="test_sum"><skipped/></testcase>'
        )
        self.assertEqual(native_evidence(log(skipped), suite, profile)[0]["skipped"], 1)
        for invalid in (
            "<testsuite/>",
            '<testsuite><testcase name="other"/></testsuite>',
            "<notxml>",
            '<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><testsuite>&x;</testsuite>',
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                native_evidence(log(invalid), suite, profile)
        with self.assertRaises(ValueError):
            native_evidence("", suite, profile)


class RuntimeSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_verifiers_require_both_native_reports_and_cleanup(self):
        profile = BuildRuntimeProfile.model_validate(
            json.loads((RUNTIME_PROFILES_DIR / "react-fastapi.json").read_text())[0]
        )
        suite = native_verification("python")
        suite.cases = [
            suite.cases[0].model_copy(
                update={"test_id": f"TC-{i:03}", "test_name": f"test_{i}"}
            )
            for i in range(12)
        ]
        runner = ProfileBuildRunner(profile, "sha256:test", 30)
        active = set()
        both_started = asyncio.Event()

        def report(kind, path, names):
            xml = "<testsuite>" + "".join(f'<testcase name="{n}"/>' for n in names)
            return "AIAE_NATIVE_REPORT=" + json.dumps(
                {
                    "kind": kind,
                    "path": path,
                    "content": base64.b64encode(
                        (xml + "</testsuite>").encode()
                    ).decode(),
                }
            )

        async def run(command, name, timeout, **kwargs):
            if command[-1] == "checks":
                return (
                    0,
                    False,
                    "\n".join(
                        report("developer", path, [path])
                        for path in profile.developer_reports
                    ),
                )
            if "verify" in command or "verify_secondary" in command:
                active.add(name)
                if len(active) == 2:
                    both_started.set()
                await asyncio.wait_for(both_started.wait(), 2)
                if "verify_secondary" in command:
                    return 0, False, ""
                return 0, False, report("acceptance", "acceptance.xml", command[-6:])
            return 0, False, ""

        with (
            TemporaryDirectory() as directory,
            patch("core.v1.services.build.profile_runner.run_container", run),
            patch("core.v1.services.build.profile_runner.remove_container") as cleanup,
        ):
            result = await runner.check(
                native_project("python"), suite, Path(directory), 0
            )
        self.assertFalse(result.passed)
        self.assertIn("acceptance-2.xml", result.log)
        self.assertEqual(len(active), 2)
        self.assertEqual(cleanup.await_count, 2)

    async def test_preflight_overlaps_idle_start_and_blocks_setup_on_failure(self):
        profile = native_profile("python").model_copy(
            update={"acceptance_server": ["python", "app.py"]}
        )
        started = asyncio.Event()
        calls = []

        async def run(command, name, timeout, **kwargs):
            calls.append(command[-1])
            if command[-1] == "verify_imports":
                await asyncio.wait_for(started.wait(), timeout=2)
                return 1, False, "Missing verification import"
            self.assertEqual(command[-1], "idle")
            started.set()
            return 0, False, ""

        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.profile_runner.run_container", side_effect=run
            ),
            patch("core.v1.services.build.profile_runner.remove_container") as cleanup,
        ):
            result = await ProfileBuildRunner(profile, "image", 120).check(
                native_project("python"), native_verification("python"), Path(tmp), 0
            )
        self.assertCountEqual(calls, ["verify_imports", "idle"])
        self.assertFalse(result.passed)
        self.assertIn("Missing verification import", result.log)
        cleanup.assert_awaited_once()

    async def test_candidate_startup_failure_stops_before_independent_verification(
        self,
    ):
        profile = native_profile("python").model_copy(
            update={"acceptance_server": ["python", "app.py"]}
        )
        failure = "sqlite3.IntegrityError: UNIQUE constraint failed: users.email"
        called = []

        async def run(command, name, timeout, **kwargs):
            called.append(command)
            if command[-1] == "start_acceptance":
                return 1, False, failure
            return 0, False, ""

        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.profile_runner.run_container", side_effect=run
            ),
            patch(
                "core.v1.services.build.profile_runner.remove_container",
                new_callable=AsyncMock,
            ),
        ):
            result = await ProfileBuildRunner(profile, "image", 120).check(
                native_project("python"), native_verification("python"), Path(tmp), 0
            )
        self.assertEqual(result.exit_code, 1)
        self.assertFalse(result.timed_out)
        self.assertIn(failure, result.log)
        self.assertEqual(called[-1][-1], "start_acceptance")
        self.assertNotIn("--detach", called[-1])
        self.assertFalse(result.executed_test_ids)

    async def test_runner_rejects_missing_profile_for_a_named_runtime(self):
        runner = DockerBuildRunner(BuildConfig(_env_file=None), "sha256:fixture")
        with self.assertRaisesRegex(ConflictError, "saved runtime profile"):
            await runner.check(
                native_project("node"), native_verification("node"), Path("."), 0
            )

    async def test_empty_catalogue_stops_before_model_generation(self):
        provider = LifecycleProvider([])
        with self.assertRaisesRegex(ConflictError, "No Build runtime profiles"):
            await select_runtime(
                provider,
                initial_request(build_evidence()),
                BuildConfig(
                    _env_file=None,
                ),
                None,
            )
        self.assertEqual(provider.requests, [])

    async def test_shared_prompts_and_node_contract_do_not_load_fixed_python_rules(
        self,
    ):
        for role in (
            AgentPromptName.BUILD,
            AgentPromptName.BUILD_REPAIR,
            AgentPromptName.BUILD_VERIFICATION,
            AgentPromptName.BUILD_REVIEW,
            AgentPromptName.BUILD_VERIFICATION_REVIEW,
        ):
            prompt = load_agent_prompt(role)
            for fixed_rule in ("python-stdlib", "app.py", "wsgiref", "unittest.mock"):
                self.assertNotIn(fixed_rule, prompt)
        node_contract = runtime_instruction(native_profile("node"))
        self.assertIn("node-npm", node_contract)
        self.assertNotIn("standard-library WSGI", node_contract)
        self.assertNotIn("python-stdlib", node_contract)

    async def test_select_stack_and_block_missing_tools(
        self,
    ):
        evidence = build_evidence()
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id="node-npm",
                        rationale="Approved Node stack",
                        environment_plan=environment_plan(native_profile("node")),
                        blockers=[],
                    ),
                    "runtime",
                )
            ]
        )
        profile = await select_runtime(
            provider,
            initial_request(evidence),
            BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[native_profile("node")]),
            None,
        )
        self.assertEqual(profile.id, "node-npm")
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=None,
                        rationale="Requires an unavailable Java toolchain",
                        blockers=["Provision the approved JDK and Maven image"],
                    ),
                    "blocked",
                )
            ]
        )
        with self.assertRaisesRegex(ConflictError, "JDK"):
            await select_runtime(
                provider,
                initial_request(build_evidence(requirements={"REQ-001": "Use Java."})),
                BuildConfig(
                    _env_file=None, AIAE_BUILD_PROFILES=[native_profile("node")]
                ),
                None,
            )
