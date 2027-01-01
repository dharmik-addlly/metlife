"""Exercise isolated Build verifier scheduling with native JUnit evidence."""

import asyncio
import base64
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.build import profile_harness, profile_runner
from core.v1.services.build.runner import image_identity
from core.v1.services.build.schemas import ProjectFile
from model.api.v1.build_runtime import BuildRuntimeProfile, RuntimeCommand
from tests.native_build_fixture import native_project, native_verification


def report(kind, path, names, failures=()):
    """Return the raw native record used by the isolated verifier."""
    cases = "".join(
        f'<testcase name="{name}">'
        + ("<failure/>" if name in failures else "")
        + "</testcase>"
        for name in names
    )
    xml = f"<testsuite>{cases}</testsuite>"
    return "AIAE_NATIVE_REPORT=" + json.dumps(
        {"kind": kind, "path": path, "content": base64.b64encode(xml.encode()).decode()}
    )


class VerifierGroupsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.profile = BuildRuntimeProfile.model_validate(
            json.loads((RUNTIME_PROFILES_DIR / "react-fastapi.json").read_text())[0]
        )
        self.runner = profile_runner.ProfileBuildRunner(self.profile, "sha256:test", 30)
        self.suite = native_verification("python")
        self.names = [f"test_{index}" for index in range(16)]
        self.suite.cases = [
            self.suite.cases[0].model_copy(
                update={"test_id": f"TC-{index:03}", "test_name": name}
            )
            for index, name in enumerate(self.names)
        ]
        self.failures = set()
        self.omit = set()
        self.duplicate = set()
        self.priority = tuple(self.names[:4])
        self.finished = set()
        self.calls = []

    def test_shared_pytest_state_and_order_use_one_native_sequence(self):
        self.assertFalse(profile_runner._requires_shared_runner(self.suite))
        for marker in [
            "@pytest.fixture(scope='module')",
            "@pytest.mark.order(2)",
            "@pytest.mark.dependency(depends=['first'])",
        ]:
            with self.subTest(marker=marker):
                self.suite.files[0].content = marker + "\ndef test_shared(): pass"
                self.assertTrue(profile_runner._requires_shared_runner(self.suite))

    async def run_container(self, command, name, timeout, **kwargs):
        if command[-1] == "checks":
            return (
                0,
                False,
                "\n".join(
                    report("developer", path, [path])
                    for path in self.profile.developer_reports
                ),
            )
        if "/profile_harness.py" not in command:
            return 0, False, ""
        argv = command[command.index("/profile_harness.py") :]
        if not argv[1].startswith("verify") or argv[1] == "verify_imports":
            return 0, False, ""
        # Exercise the actual CLI wiring without launching Docker or pytest.
        with (
            patch.object(profile_harness.sys, "argv", argv),
            patch.object(
                Path, "read_text", return_value=self.profile.model_dump_json()
            ),
            patch.object(profile_harness, "run_verifier") as verify,
        ):
            profile_harness.main()
        policy, selected = verify.call_args.args
        [filename] = policy["acceptance_reports"]
        self.assertTrue(selected, "An empty selection would run the entire suite.")
        self.assertEqual(
            set(verify.call_args.kwargs.get("priority_cases", ())),
            set(selected).intersection(self.priority),
        )
        self.calls.append((name, selected, self.finished.copy()))
        await asyncio.sleep(0)
        self.finished.update(selected)
        records = [key for key in selected if key not in self.omit]
        records.extend(self.duplicate.intersection(selected))
        return (
            int(bool(self.failures.intersection(selected))),
            False,
            report("acceptance", filename, records, self.failures),
        )

    async def check(self, run=None, on_verification=None, remove=None, durations=None):
        with (
            TemporaryDirectory() as directory,
            patch.object(profile_runner, "run_container", run or self.run_container),
            patch.object(
                profile_runner, "remove_container", side_effect=remove
            ) as cleanup,
        ):
            outcome = await self.runner.check(
                native_project("python"),
                self.suite,
                Path(directory),
                0,
                priority_cases=self.priority,
                case_durations=durations,
                on_verification=on_verification,
            )
        self.assertEqual(cleanup.await_count, 2)
        return outcome

    async def test_fixture_repair_reuses_only_matching_developer_evidence(self):
        self.priority = ()
        with (
            TemporaryDirectory() as directory,
            patch.object(profile_runner, "run_container", self.run_container),
            patch.object(profile_runner, "remove_container"),
        ):
            root = Path(directory)
            project = native_project("python")
            self.failures.add(self.names[0])
            prior = await self.runner.check(project, self.suite, root, 0)
            self.assertFalse(prior.passed)
            self.failures.clear()
            self.suite.files[0].content += "\n# revised fixture\n"
            fresh = await self.runner.check(
                project, self.suite, root, 1, developer_receipt=prior
            )
            self.assertTrue(fresh.passed, fresh.log)
            self.assertIn("Reused developer reports from attempt 0", fresh.log)
            self.assertIn("acceptance build", fresh.phase_timings_ms)
            self.assertEqual(len(fresh.executed_test_ids), len(self.names))
            self.assertEqual(fresh.tests_run, len(self.names) + 2)
            for attempt, changes in enumerate(
                (
                    {"image_id": "other"},
                    {"executor_sha256": "other"},
                    {"runtime_sha256": "other"},
                    {"project_sha256": "other"},
                    {"test_reports": {}},
                    {"skipped": 1},
                ),
                2,
            ):
                check = await self.runner.check(
                    project,
                    self.suite,
                    root,
                    attempt,
                    developer_receipt=prior.model_copy(update=changes),
                )
                self.assertTrue(check.passed, check.log)
                self.assertIn("checks", check.phase_timings_ms)

    async def test_slow_eleven_cases_split_on_their_own_timings(self):
        self.suite.cases = self.suite.cases[:11]
        self.priority = tuple(self.names[:11])
        durations = {name: 2.5 for name in self.priority}
        order = []
        secondary_ready = asyncio.Event()

        async def run(command, name, timeout, **kwargs):
            if command[-1] == "checks":
                await asyncio.wait_for(secondary_ready.wait(), 2)
            if command[-1] == "start_acceptance":
                if name.endswith("-secondary"):
                    secondary_ready.set()
                else:
                    order.append("primary")
            return await self.run_container(command, name, timeout, **kwargs)

        result = await self.check(
            run, lambda: order.append("review"), durations=durations
        )
        self.assertTrue(result.passed, result.log)
        self.assertEqual(order, ["review", "primary"])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(len(result.executed_test_ids), 11)

    def test_short_or_unrepresentative_history_keeps_small_suites_serial(self):
        names = self.names[:11]
        self.assertFalse(profile_runner.parallel_acceptance(names, {}))
        self.assertFalse(profile_runner.parallel_acceptance(names, {names[0]: 60}))
        self.assertFalse(
            profile_runner.parallel_acceptance(names, {name: 0.1 for name in names})
        )
        self.assertTrue(
            profile_runner.parallel_acceptance(names, {name: 2.5 for name in names[:6]})
        )

    async def test_offline_setups_overlap_once_after_import_preflight(self):
        imports_done = False
        setups = []
        both = asyncio.Barrier(2)

        async def run(command, name, timeout, **kwargs):
            nonlocal imports_done
            if command[-1] == "verify_imports":
                imports_done = True
            if command[-1] == "setup":
                self.assertTrue(imports_done)
                setups.append(name)
                await asyncio.wait_for(both.wait(), 2)
            return await self.run_container(command, name, timeout, **kwargs)

        result = await self.check(run)
        self.assertTrue(result.passed, result.log)
        primary, secondary = sorted(setups)
        self.assertEqual(secondary, primary + "-secondary")
        self.assertEqual(self.finished, set(self.names))

    async def test_serial_install_policy_and_network_setup_delay_secondary(self):
        async def run(command, name, timeout, **kwargs):
            calls.append((name.endswith("-secondary"), command[-1]))
            if command[-1] == "setup":
                await asyncio.sleep(0)
            return await self.run_container(command, name, timeout, **kwargs)

        for network, parallel in (("bridge", True), ("none", False)):
            with self.subTest(network=network, parallel=parallel):
                calls = []
                self.profile.dependency_network = network
                self.profile.parallel_installs = parallel
                result = await self.check(run)
                self.assertTrue(result.passed, result.log)
                self.assertLess(
                    calls.index((False, "checks")), calls.index((True, "idle"))
                )

    async def test_primary_setup_failure_drains_secondary_before_cleanup(self):
        started = asyncio.Event()
        drained = asyncio.Event()

        async def run(command, name, timeout, **kwargs):
            if command[-1] != "setup":
                return await self.run_container(command, name, timeout, **kwargs)
            if name.endswith("-secondary"):
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    drained.set()
            await asyncio.wait_for(started.wait(), 2)
            return 1, False, "Primary setup failed"

        result = await self.check(run)
        self.assertFalse(result.passed)
        self.assertIn("Primary setup failed", result.log)
        self.assertTrue(drained.is_set())
        self.assertFalse(self.calls)

    async def test_failed_secondary_setup_blocks_acceptance_and_review(self):
        failed = asyncio.Event()

        async def run(command, name, timeout, **kwargs):
            if command[-1] == "setup":
                if name.endswith("-secondary"):
                    failed.set()
                    return 1, False, "Offline install failed"
                await asyncio.wait_for(failed.wait(), 2)
            return await self.run_container(command, name, timeout, **kwargs)

        result = await self.check(
            run, lambda: self.fail("Review started after failure")
        )
        self.assertFalse(result.passed)
        self.assertIn("Secondary setup: Offline install failed", result.log)
        self.assertFalse(self.calls)

    async def test_removals_overlap_and_drain_before_propagating_failure(self):
        both = asyncio.Barrier(2)
        primary_removed = asyncio.Event()

        async def remove(name):
            await asyncio.wait_for(both.wait(), 2)
            if name.endswith("-secondary"):
                raise OSError("Secondary removal failed")
            await asyncio.sleep(0)
            primary_removed.set()

        with self.assertRaisesRegex(OSError, "Secondary removal failed"):
            await self.check(remove=remove)
        self.assertTrue(primary_removed.is_set())

    async def test_cancellation_during_cleanup_waits_for_both_removals(self):
        started = asyncio.Barrier(3)
        release = asyncio.Event()
        removed = set()

        async def remove(name):
            await asyncio.wait_for(started.wait(), 2)
            await release.wait()
            removed.add(name)

        candidate = asyncio.create_task(self.check(remove=remove))
        try:
            await asyncio.wait_for(started.wait(), 2)
            candidate.cancel()
            await asyncio.sleep(0)
            self.assertFalse(candidate.done())
        finally:
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await candidate
        self.assertEqual(len(removed), 2)

    async def test_one_lane_fails_both_finish_affected_group_and_defer_unrelated(self):
        self.failures = {self.priority[0], self.priority[2]}
        started = []
        result = await self.check(on_verification=lambda: started.append(True))
        self.assertFalse(started)
        self.assertFalse(result.passed)
        self.assertCountEqual(result.failed_test_names, self.failures)
        self.assertEqual(result.errors, 0, result.log)
        self.assertNotIn("Native evidence rejected", result.log)
        self.assertIn("Deferred", result.log)
        self.assertEqual(self.finished, set(self.priority))
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(all(not previous for _, _, previous in self.calls))

    async def test_deferred_cases_do_not_excuse_missing_affected_evidence(self):
        self.failures = {self.priority[0]}
        self.omit = {self.priority[1]}
        result = await self.check()
        self.assertFalse(result.passed)
        self.assertGreater(result.errors, 0)
        self.assertIn("Native evidence rejected", result.log)

    async def test_pass_requires_every_case_once_on_the_same_attempt(self):
        started = []
        result = await self.check(
            on_verification=lambda: started.append(set(self.finished))
        )
        self.assertEqual(started, [set(self.priority)])
        self.assertTrue(result.passed, result.log)
        self.assertEqual(len(self.calls), 4)
        self.assertCountEqual(
            [key for _, names, _ in self.calls for key in names], self.names
        )
        for _, _, previous in self.calls[2:]:
            self.assertEqual(previous, set(self.priority))
        self.assertEqual(len(result.executed_test_ids), len(self.names))
        self.assertEqual(
            len(result.test_reports), len(self.profile.developer_reports) + 4
        )

    async def test_missing_priority_case_blocks_remainder_despite_zero_exit(self):
        self.omit = {self.priority[1]}
        started = []
        result = await self.check(on_verification=lambda: started.append(True))
        self.assertFalse(started)
        self.assertFalse(result.passed)
        self.assertEqual(self.finished, set(self.priority))

    async def test_missing_later_case_cannot_pass(self):
        self.omit = {self.names[-1]}
        result = await self.check()
        self.assertFalse(result.passed)
        self.assertEqual(self.finished, set(self.names))

    async def test_duplicate_native_result_cannot_release_the_next_group(self):
        self.duplicate = {self.priority[-1]}
        result = await self.check()
        self.assertFalse(result.passed)
        self.assertEqual(self.finished, set(self.priority))

    async def test_both_groups_share_one_attempt_deadline(self):
        def now():
            return 35 if self.finished else 0

        with patch.object(profile_runner, "perf_counter", now):
            result = await self.check()
        self.assertFalse(result.passed)
        self.assertTrue(result.timed_out)
        self.assertEqual(self.finished, set(self.priority))

    async def test_cancellation_drains_both_verifiers_and_cleans_up_both_servers(self):
        await self.assert_cancellation_drains(
            lambda command, name: "verify_affected" in name
        )

    async def test_cancellation_drains_both_offline_setups(self):
        await self.assert_cancellation_drains(
            lambda command, name: command[-1] == "setup"
        )

    async def assert_cancellation_drains(self, should_pause):
        running = set()
        started = asyncio.Event()

        async def pause(command, name, timeout, **kwargs):
            if not should_pause(command, name):
                return await self.run_container(command, name, timeout, **kwargs)
            running.add(name)
            if len(running) == 2:
                started.set()
            try:
                await asyncio.Event().wait()
            finally:
                running.remove(name)

        with (
            TemporaryDirectory() as directory,
            patch.object(profile_runner, "run_container", pause),
            patch.object(profile_runner, "remove_container") as cleanup,
        ):
            candidate = asyncio.create_task(
                self.runner.check(
                    native_project("python"),
                    self.suite,
                    Path(directory),
                    0,
                    priority_cases=self.priority,
                )
            )
            try:
                await asyncio.wait_for(started.wait(), timeout=2)
            finally:
                candidate.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await candidate
        self.assertFalse(running)
        self.assertEqual(cleanup.await_count, 2)

    async def test_single_priority_failure_never_invokes_an_empty_selector(self):
        self.priority = (self.names[1],)
        self.failures = set(self.priority)
        result = await self.check()
        self.assertFalse(result.passed)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.finished, set(self.priority))

    async def test_no_matching_priority_uses_one_pair_of_verifiers(self):
        self.priority = ("test_unassigned",)
        started = []
        result = await self.check(
            on_verification=lambda: started.append(set(self.finished))
        )
        self.assertEqual(started, [set()])
        self.assertTrue(result.passed, result.log)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.finished, set(self.names))

    async def test_whole_suite_is_affected_and_preserves_all_failures(self):
        self.priority = tuple(self.names)
        self.failures = {self.names[1], self.names[-1]}
        result = await self.check()
        self.assertFalse(result.passed)
        self.assertEqual(len(self.calls), 2)
        self.assertCountEqual(result.failed_test_names, self.failures)
        self.assertEqual(self.finished, set(self.names))

    @unittest.skipUnless(
        os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1",
        "Requires the provisioned local React/FastAPI image",
    )
    async def test_real_http_verifiers_preserve_reports_across_both_groups(self):
        """Exercise real selectors, reset hooks, container mounts and JUnit reports."""
        profile = self.profile
        # Use a small HTTP fixture to exercise the isolated verifier independently
        # of bundling or package installation. Keep its native acceptance command.
        profile.acceptance_server = [
            "python3",
            "-m",
            "http.server",
            "8000",
            "--bind",
            "127.0.0.1",
        ]
        profile.developer_reports = ["backend.xml"]
        profile.commands = [
            RuntimeCommand(
                stage="test",
                argv=[
                    "python3",
                    "-m",
                    "pytest",
                    "tests",
                    "-q",
                    "--junitxml=${DEVELOPER_REPORT}",
                ],
            ),
            *(c for c in profile.commands if c.stage == "acceptance"),
        ]
        settings = BuildConfig(_env_file=None, AIAE_BUILD_AUTO_BUILD_IMAGES=False)
        image = await image_identity(settings, profile.image)
        runner = profile_runner.ProfileBuildRunner(profile, image, 90)
        self.suite.files[0].content = (
            "import os\nfrom urllib.request import urlopen\n"
            + "".join(
                f"\ndef {name}():\n"
                f"    url = os.environ['AIAE_ACCEPTANCE_URL'] + '/{name}.txt'\n"
                "    with urlopen(url, timeout=5) as r:\n"
                f"        assert r.read().strip() == b'{name}'\n"
                for name in self.names
            )
        )
        with TemporaryDirectory() as directory:
            for attempt in range(2):
                project = native_project("python")
                project.files.extend(
                    ProjectFile(
                        path=f"{name}.txt",
                        content="wrong" if not attempt and i == 0 else name,
                    )
                    for i, name in enumerate(self.names)
                )
                reviews = []
                result = await runner.check(
                    project,
                    self.suite,
                    Path(directory),
                    attempt,
                    priority_cases=self.priority,
                    on_verification=lambda reviews=reviews: reviews.append("review"),
                )
                self.assertEqual(reviews, ["review"] if attempt else [])
                if attempt == 0:
                    self.assertFalse(result.passed)
                    self.assertEqual(
                        result.failed_test_names, [self.names[0]], result.log
                    )
                    self.assertEqual(len(result.executed_test_ids), 4, result.log)
                else:
                    self.assertTrue(result.passed, result.log)
                    self.assertEqual(len(result.executed_test_ids), len(self.names))
                    self.assertEqual(len(result.test_reports), 5)

    async def test_visual_review_caches_prototype_renders_using_build_root(self):
        from core.v1.services.build.runner import DockerBuildRunner

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = BuildConfig(_env_file=None, AIAE_BUILD_ROOT=root)
            runner = DockerBuildRunner(
                settings, "sha256:test", self.profile, visual_review=True
            )
            project = native_project("python")
            project.files.append(
                ProjectFile(
                    path="prototype.html", content="<html><body>ok</body></html>"
                )
            )
            payload = json.dumps(
                [
                    {
                        "width": 1200,
                        "height": 800,
                        "prototype": "d1",
                        "application": "a1",
                    },
                    {
                        "width": 390,
                        "height": 844,
                        "prototype": "m1",
                        "application": "a2",
                    },
                ]
            )
            seen_commands = []

            async def fake_run(command, name, timeout, **kwargs):
                seen_commands.append(command)
                if "visual_verify" in command or command[-1] == "visual":
                    return 0, False, payload
                if command[-1] == "checks":
                    return (
                        0,
                        False,
                        "\n".join(
                            report("developer", path, [path])
                            for path in self.profile.developer_reports
                        ),
                    )
                if "verify" in command:
                    return (
                        0,
                        False,
                        report(
                            "acceptance",
                            self.profile.acceptance_reports[0],
                            self.names,
                        ),
                    )
                return 0, False, ""

            with (
                patch.object(profile_runner, "run_container", fake_run),
                patch.object(profile_runner, "remove_container"),
                patch.object(profile_runner, "parallel_acceptance", return_value=False),
            ):
                first = await runner.check(project, self.suite, root / "ws1", 0)
                second = await runner.check(project, self.suite, root / "ws2", 0)
            self.assertTrue(first.passed, first.log)
            self.assertTrue(second.passed, second.log)
            cached = root / "ws2" / "attempt-0" / "prototype-visuals.json"
            self.assertTrue(cached.is_file())
            self.assertTrue(
                any("/prototype-visuals.json" in " ".join(cmd) for cmd in seen_commands)
            )

    def test_mypy_cache_setup_seeds_only_when_cache_absent(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "image"
            seed = image / "mypy-cache"
            seed.mkdir(parents=True)
            (seed / "3.14").mkdir()
            (seed / "3.14" / "fastapi.data.json").write_text("{}")
            target = root / "work-mypy-cache"
            self.assertFalse(
                profile_harness._mypy_cache_setup(["ruff", "check"], target, image)
            )
            self.assertFalse(target.exists())
            argv = ["mypy", "--cache-dir=/work/mypy-cache", "backend"]
            self.assertTrue(profile_harness._mypy_cache_setup(argv, target, image))
            self.assertTrue((target / "3.14" / "fastapi.data.json").is_file())
            self.assertFalse(profile_harness._mypy_cache_setup(argv, target, image))

    def test_pack_build_sources_compacts_data_flow_without_changing_source(self):
        import json
        from uuid import uuid4

        from core.v1.services.agents.runtime.contracts import AIRequest, AISource
        from core.v1.services.build.prompt_context import pack_build_sources
        from core.v1.services.build.verification_generation import VerificationContract
        from tests.test_data_design_lifecycle import flow_result

        graph = flow_result().output
        graph.scenario_paths = [
            graph.scenario_paths[0].model_copy(
                update={"scenario_id": f"REQ-001-SC-{i:02d}"}
            )
            for i in range(1, 31)
        ]
        raw = graph.model_dump_json()
        flow = AISource(
            uuid4(), "flow.json", "data_flow_design", "application/json", raw
        )
        req = AIRequest(
            "Build", (), (flow,), VerificationContract, "model", "v1", "low"
        )
        packed = pack_build_sources(req)
        content = packed.sources[0].content
        assert isinstance(content, str)
        self.assertLess(len(content), len(raw))
        evidence = json.loads(content)["evidence"]
        self.assertIn("routes", evidence["scenario_paths"])
        self.assertEqual(
            len(evidence["scenario_paths"]["scenarios"]), len(graph.scenario_paths)
        )
        self.assertEqual(flow.content, raw)
