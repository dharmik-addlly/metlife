"""Execute real isolated builds, repair failures and enforce review limits."""

import os
import shutil
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from config.v1.build_config import BuildConfig
from core.v1.services.build import BuildReader
from core.v1.services.build.diagnosis import DiagnosedRepair
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import ProfiledBuildProvider as LifecycleProvider
from tests.build_runtime_fixture import (
    build_test_profile,
    profiled_project,
    project_repair,
)
from tests.test_build import project, reviewed_outcome, verification


@unittest.skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Set AIAE_RUN_CONTAINER_TESTS=1 with the configured Docker image installed",
)
class BuildContainerTests(unittest.IsolatedAsyncioTestCase):
    async def test_negative_control_is_detected_by_actual_frozen_acceptance(self):
        from core.v1.services.build.verification_strength import VerificationChallenges

        plan = VerificationChallenges(
            experiments=[
                dict(
                    title="Wrong HTTP status",
                    expected_test_ids=["TC-001"],
                    edits=[dict(path="app.py", old_text="200 OK", new_text="500 OK")],
                )
            ]
        )
        provider = LifecycleProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(profiled_project(), "code"),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "review",
                ),
                _agent_result(plan, "negative-control"),
            ]
        )
        with TemporaryDirectory() as tmp:
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_ROOT=Path(tmp),
                    AIAE_BUILD_REPAIRS=0,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        self.assertTrue(result.output.checks[-1].passed)
        experiment = result.output.verification_experiments[0]
        self.assertTrue(experiment.detected)
        self.assertIn("test_home", experiment.check.failed_test_names)
        self.assertIn("200 OK", result.output.project.files[0].content)
        self.assertIn("500 OK", experiment.mutant.files[0].content)

    async def test_actual_failure_is_repaired_without_changing_verification(self):
        provider = LifecycleProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(profiled_project(500), "bad"),
                _agent_result(
                    project_repair(profiled_project(500), profiled_project()), "fixed"
                ),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "r",
                ),
            ]
        )
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(
                _env_file=None,
                AIAE_BUILD_PROFILES=[build_test_profile()],
                AIAE_BUILD_AGENT_ENABLED=False,
                AIAE_BUILD_VERIFICATION_PROBES=0,
                AIAE_BUILD_ROOT=Path(tmp),
                AIAE_BUILD_REPAIRS=1,
            )
            result = await draft_build(provider, build_evidence(), settings)
            bundle = result.output
            self.assertFalse(bundle.checks[0].passed)
            self.assertTrue(bundle.checks[1].passed)
            self.assertIn(
                "Successfully installed",
                bundle.checks[1].log,
            )
            self.assertEqual(
                bundle.checks[0].verification_sha256,
                bundle.checks[1].verification_sha256,
            )
            self.assertIn("500 OK", provider.requests[-2].messages[-1].text)
            with ZipFile(BytesIO(BuildReader.source_zip(bundle))) as archive:
                self.assertIn("project/app.py", archive.namelist())
                self.assertIn("build-summary.json", archive.namelist())
                self.assertNotIn("build-evidence.json", archive.namelist())
                self.assertNotIn("verification/test_http.py", archive.namelist())
                self.assertNotIn(".git", archive.namelist())
            with ZipFile(BytesIO(BuildReader.qa_zip(bundle))) as archive:
                self.assertIn("verification/test_http.py", archive.namelist())
                self.assertIn("build-evidence.json", archive.namelist())
                self.assertNotIn("project/app.py", archive.namelist())

    async def test_exhausted_repairs_stay_failed(self):
        provider = LifecycleProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(profiled_project(500), "bad"),
            ]
        )
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(
                _env_file=None,
                AIAE_BUILD_PROFILES=[build_test_profile()],
                AIAE_BUILD_AGENT_ENABLED=False,
                AIAE_BUILD_VERIFICATION_PROBES=0,
                AIAE_BUILD_ROOT=Path(tmp),
                AIAE_BUILD_REPAIRS=0,
            )
            result = await draft_build(provider, build_evidence(), settings)
            self.assertEqual(result.output.status, "checks_failed")
            self.assertEqual(len(result.output.checks), 1)

    async def test_development_standard_failure_is_repaired_without_weakening_tests(
        self,
    ):
        candidate = profiled_project()
        candidate.files[0].content = candidate.files[0].content.replace(
            "[b'ok']", "[missing]"
        )
        provider = LifecycleProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(candidate, "lint-defect"),
                _agent_result(
                    DiagnosedRepair(
                        category="application",
                        explanation="The route returns an undefined name.",
                        evidence="Ruff reported F821 for missing in app.py.",
                        affected_paths=["app.py"],
                        repair=project_repair(candidate, profiled_project()),
                    ),
                    "fixed",
                ),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "r",
                ),
            ]
        )
        with TemporaryDirectory() as tmp:
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                    AIAE_BUILD_ROOT=Path(tmp),
                    AIAE_BUILD_REPAIRS=1,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        self.assertIn("Undefined name", result.output.checks[0].log)
        self.assertTrue(result.output.checks[1].passed)
        self.assertEqual(
            result.output.checks[0].verification_sha256,
            result.output.checks[1].verification_sha256,
        )

    async def test_timeout_terminates_container_and_never_passes(self):
        with TemporaryDirectory() as tmp:
            settings = BuildConfig(AIAE_BUILD_TIMEOUT_SECONDS=1)
            runner = DockerBuildRunner(
                settings, await image_identity(settings, "python:3.14-slim")
            )
            stuck = project()
            stuck.files[
                0
            ].content = '"""Exercise the execution time limit."""\nwhile True: pass\n'
            result = await runner.check(stuck, verification(), Path(tmp), 0)
            self.assertTrue(result.timed_out)
            self.assertFalse(result.passed)

    async def test_code_review_can_block_a_passing_test_suite(self):
        from model.api.v1.code_change import CodeReviewFinding

        review = CodeReviewAssessment(
            summary="Unsafe HTML",
            verdict="ready",
            findings=[
                CodeReviewFinding(
                    severity="high",
                    path="app.py",
                    evidence="Unescaped user text",
                    recommendation="Escape user content",
                )
            ],
        )
        provider = LifecycleProvider(
            [
                _agent_result(verification(), "q"),
                _agent_result(profiled_project(), "c"),
                _agent_result(review, "r"),
            ]
        )
        with TemporaryDirectory() as tmp:
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                    AIAE_BUILD_ROOT=Path(tmp),
                    AIAE_BUILD_REPAIRS=0,
                ),
            )
            self.assertTrue(result.output.checks[-1].passed)
            self.assertEqual(result.output.status, "checks_failed")
            self.assertEqual(
                result.output.reviews[-1].assessment.verdict, "needs_attention"
            )

    async def test_container_cannot_write_source_or_receive_host_secrets(self):
        from unittest.mock import patch

        content = """import unittest, os, socket, sys
from pathlib import Path
class Isolation(unittest.TestCase):
 def test_home(self):
  self.assertNotEqual(sys.prefix, sys.base_prefix)
  self.assertNotIn('AIAE_TEST_HOST_SECRET',os.environ)
  for p in ['/project/app.py','/verification/test_http.py']:
   with self.assertRaises(OSError):Path(p).write_text('changed')
  with self.assertRaises(OSError):socket.create_connection(('1.1.1.1',80),timeout=.2)
"""
        with (
            TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"AIAE_TEST_HOST_SECRET": "not-for-container"}),
        ):
            settings = BuildConfig()
            runner = DockerBuildRunner(
                settings, await image_identity(settings, "python:3.14-slim")
            )
            result = await runner.check(project(), verification(content), Path(tmp), 0)
            self.assertTrue(result.passed, result.log)

    async def test_dependency_install_and_standard_failures_block_application_execution(
        self,
    ):
        with TemporaryDirectory() as tmp:
            settings = BuildConfig()
            runner = DockerBuildRunner(
                settings, await image_identity(settings, "python:3.14-slim")
            )
            candidate = project()
            candidate.files[-1].content = "--index-url https://example.invalid\n"
            candidate.files[0].content += "raise RuntimeError('APP_EXECUTED')\n"
            result = await runner.check(candidate, verification(), Path(tmp), 0)
            self.assertFalse(result.passed)
            self.assertEqual(result.tests_run, 0)
            self.assertIn("Development standards failed", result.log)
            self.assertNotIn("APP_EXECUTED", result.log)
