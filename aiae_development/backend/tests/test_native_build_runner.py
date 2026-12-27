"""Exercise generic toolchain repair, dependency failures and network isolation."""

import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from config.v1.build_config import BuildConfig
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.schemas import BuildDiagnosis
from model.api.v1.build_runtime import BuildRuntimeSelection, RuntimeCommand
from model.api.v1.code_change import BuildOutcomeCheck, CodeReviewAssessment
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import project_repair
from tests.native_build_fixture import (
    environment_plan,
    native_profile,
    native_project,
    native_verification,
)


@unittest.skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Enable real container tests and provision aiae-toolchains:build",
)
class NativeBuildContainerTests(unittest.IsolatedAsyncioTestCase):
    async def test_static_failures_collect_other_diagnostics_and_block_execution(self):
        profile = native_profile("python")
        profile.commands = [
            command
            for command in profile.commands
            if command.stage in {"setup", "install"}
        ] + [
            RuntimeCommand(stage="lint", argv=["python3", "-c", "raise SystemExit(1)"]),
            RuntimeCommand(
                stage="typecheck", argv=["python3", "-c", "print('STATIC_DIAGNOSTIC')"]
            ),
            RuntimeCommand(
                stage="test", argv=["python3", "-c", "print('MUST_NOT_EXECUTE')"]
            ),
        ]
        settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=120)
        image = await image_identity(settings, profile.image)
        with TemporaryDirectory() as directory:
            result = await DockerBuildRunner(settings, image, profile).check(
                native_project("python"),
                native_verification("python"),
                Path(directory),
                0,
            )
        self.assertFalse(result.passed)
        self.assertIn("STATIC_DIAGNOSTIC", result.log)
        self.assertNotIn("Missing native", result.log)
        self.assertNotIn("MUST_NOT_EXECUTE", result.log)
        self.assertEqual(result.executed_test_ids, [])

    async def test_task_selector_keeps_future_cases_pending_and_quality_failures_block(
        self,
    ):
        profile, suite = native_profile("python"), native_verification("python")
        profile.acceptance_filter_args = ["-k", "${TEST_NAMES}"]
        suite.cases[1].test_name = "test_newer_invalid_version"
        suite.files[0].content = (
            suite.files[0]
            .content.replace("test_invalid_version", suite.cases[1].test_name)
            .replace("newer('not a version', '1.0')", "newer('2.0', '1.0')")
        )
        settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=120)
        image = await image_identity(settings, profile.image)
        runner = DockerBuildRunner(settings, image, profile)
        with TemporaryDirectory() as tmp:
            first = await runner.check(
                native_project("python"), suite, Path(tmp), 0, case_ids={"TC-001"}
            )
            self.assertTrue(first.passed, first.log)
            self.assertEqual(first.executed_test_ids, ["TC-001"])
            final = await runner.check(
                native_project("python"),
                suite,
                Path(tmp),
                1,
                case_ids={"TC-001", "TC-002"},
            )
            self.assertFalse(final.passed)
            self.assertIn(suite.cases[1].test_name, final.failed_test_names)
            broken = native_project("python")
            broken.files[0].content = "invalid syntax (\n"
            blocked = await runner.check(
                broken, suite, Path(tmp), 2, case_ids={"TC-001"}
            )
            self.assertFalse(blocked.passed)
            self.assertEqual(blocked.executed_test_ids, [])

    async def test_operator_filter_runs_only_the_selected_negative_control_case(self):
        from defusedxml.ElementTree import fromstring

        profile = native_profile("python")
        profile.acceptance_filter_args = ["-k", "${TEST_NAMES}"]
        candidate = native_project("python")
        candidate.files[0].content = candidate.files[0].content.replace(
            "Version(left) > Version(right)", "Version(left) < Version(right)"
        )
        # The control's incidental unused import must not mask its real failure.
        # Baseline/task builds still stop at failed source quality gates.
        candidate.files[0].content += "\nimport os\n"
        suite = native_verification("python")
        suite.cases = [case for case in suite.cases if case.test_name == "test_newer"]
        settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=120)
        image = await image_identity(settings, profile.image)
        with TemporaryDirectory() as tmp:
            result = await DockerBuildRunner(settings, image, profile).check(
                candidate, suite, Path(tmp), 0, negative_control=True
            )
        names = {
            case.get("name")
            for path, raw in result.test_reports.items()
            if path.startswith("acceptance/")
            for case in fromstring(raw).iter("testcase")
        }
        self.assertEqual(names, {"test_newer"})
        self.assertEqual(result.failed_test_names, ["test_newer"])
        self.assertIn("F401", result.log)

    async def test_negative_control_collects_acceptance_after_developer_failure(self):
        profile = native_profile("node")
        settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=120)
        image = await image_identity(settings, profile.image)
        with TemporaryDirectory() as tmp:
            result = await DockerBuildRunner(settings, image, profile).check(
                native_project("node", broken=True),
                native_verification("node"),
                Path(tmp),
                0,
                negative_control=True,
            )
        self.assertEqual(result.purpose, "negative_control")
        self.assertFalse(result.passed)
        self.assertTrue(result.failed_test_names)
        self.assertTrue(
            any(path.startswith("acceptance/") for path in result.test_reports)
        )

    async def test_native_repair_keeps_the_ai_environment_and_frozen_acceptance(self):
        profile, suite = native_profile("node"), native_verification("node")
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=profile.id,
                        rationale="Approved Node toolchain",
                        blockers=[],
                        environment_plan=environment_plan(profile),
                    ),
                    "env",
                ),
                _agent_result(suite, "qa"),
                _agent_result(native_project("node", broken=True), "bad"),
                _agent_result(
                    BuildDiagnosis(
                        category="application",
                        explanation="The generated sum returns zero.",
                        evidence="Actual developer arithmetic assertion failed.",
                        affected_paths=["src/math.cjs"],
                    ),
                    "diagnosis",
                ),
                _agent_result(
                    project_repair(
                        native_project("node", broken=True), native_project("node")
                    ),
                    "fixed",
                ),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Verified decimal addition in the repaired module.",
                        verdict="ready",
                        outcome_checks=[
                            BuildOutcomeCheck(
                                outcome_id="TASK-001-OUT-001",
                                status="supported",
                                path="src/math.cjs",
                                quote="new Decimal(a).plus(b).toNumber()",
                                rationale="Both inputs use decimal addition.",
                            )
                        ],
                    ),
                    "review",
                ),
            ]
        )
        with TemporaryDirectory() as directory:
            result = await draft_build(
                provider,
                build_evidence(
                    {"REQ-001": "Use Node decimal arithmetic through sum(a,b)."},
                    {
                        "TC-001": "REQ-001: sum(1,2) is 3",
                        "TC-002": "REQ-001: sum(0.1,0.2) is 0.3",
                    },
                ),
                BuildConfig(
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_PROFILES_FILE=None,
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_REPAIRS=1,
                ),
            )
        bundle = result.output
        self.assertEqual(bundle.status, "checks_passed")
        self.assertFalse(bundle.checks[0].passed)
        self.assertIn("test_developer_sum", bundle.checks[0].log)
        self.assertTrue(bundle.checks[1].passed)
        self.assertIsNotNone(bundle.runtime.provisioning_sha256)
        self.assertEqual(
            bundle.checks[0].runtime_sha256, bundle.checks[1].runtime_sha256
        )
        self.assertEqual(
            bundle.checks[0].verification_sha256, bundle.checks[1].verification_sha256
        )

    async def test_setup_network_is_detached_before_checks_and_no_host_secret_is_passed(
        self,
    ):
        from unittest.mock import patch

        profile = native_profile("node")
        profile.dependency_network = "bridge"
        profile.commands.insert(
            0,
            RuntimeCommand(
                stage="setup",
                argv=[
                    "python3",
                    "-c",
                    "import socket; "
                    "socket.create_connection(('1.1.1.1',443),timeout=5).close()",
                ],
            ),
        )
        profile.commands.insert(
            3,
            RuntimeCommand(
                stage="lint",
                argv=[
                    "python3",
                    "-c",
                    "import os, pathlib; "
                    "assert 'AIAE_TEST_HOST_SECRET' not in os.environ; "
                    "assert os.getuid()==65534; "
                    "assert pathlib.Path('/project/package.json').read_text(); "
                    "routes=pathlib.Path('/proc/net/route').read_text(); "
                    "routes=routes.splitlines()[1:]; "
                    "assert not any(line.split()[1]=='00000000' for line in routes)",
                ],
            ),
        )
        with (
            TemporaryDirectory() as directory,
            patch.dict(os.environ, {"AIAE_TEST_HOST_SECRET": "not-for-container"}),
        ):
            settings = BuildConfig()
            result = await DockerBuildRunner(
                settings, await image_identity(settings, profile.image), profile
            ).check(
                native_project("node"), native_verification("node"), Path(directory), 0
            )
        self.assertTrue(result.passed, result.log)
        self.assertIn("disconnect dependency network", result.log)

    async def test_missing_dependency_fails_before_build_and_timeout_cleans_up(self):
        profile = native_profile("node")
        candidate = native_project("node")
        package = next(file for file in candidate.files if file.path == "package.json")
        package.content = package.content.replace('"10.6.0"', '"0.0.0"')
        with TemporaryDirectory() as directory:
            settings = BuildConfig()
            image = await image_identity(settings, profile.image)
            result = await DockerBuildRunner(settings, image, profile).check(
                candidate, native_verification("node"), Path(directory), 0
            )
        self.assertFalse(result.passed)
        self.assertIn("npm", result.log)
        self.assertNotIn("Phase: checks", result.log)
        profile.commands[0] = RuntimeCommand(
            stage="setup", argv=["python3", "-c", "import time; time.sleep(30)"]
        )
        with TemporaryDirectory() as directory:
            settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=1)
            result = await DockerBuildRunner(settings, image, profile).check(
                native_project("node"), native_verification("node"), Path(directory), 0
            )
        self.assertTrue(result.timed_out)
        self.assertFalse(result.passed)
