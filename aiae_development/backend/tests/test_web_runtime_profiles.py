"""Verify new runtime selection and optional real offline TypeScript compilation."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from config.v1.build_config import BuildConfig
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.runner import DockerBuildRunner, image_identity
from core.v1.services.build.runtime_selection import initial_request, select_runtime
from core.v1.services.build.schemas import BuildDiagnosis
from model.api.v1.build_runtime import BuildRuntimeSelection
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import project_repair
from tests.native_build_fixture import environment_plan
from tests.web_runtime_fixture import (
    smoke_profile,
    smoke_project,
    smoke_suite,
    web_profile,
)


class WebRuntimeSelectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_web_stack_uses_an_explicit_provisioned_profile(self):
        for identifier in ("typescript-node", "react-typescript", "nextjs-typescript"):
            with self.subTest(identifier=identifier):
                profile = web_profile(identifier)
                provider = LifecycleProvider(
                    [
                        _agent_result(
                            BuildRuntimeSelection(
                                profile_id=identifier,
                                rationale="Explicit project stack",
                                environment_plan=environment_plan(profile),
                                blockers=[],
                            ),
                            "runtime",
                        )
                    ]
                )
                selected = await select_runtime(
                    provider,
                    initial_request(build_evidence()),
                    BuildConfig(_env_file=None, AIAE_BUILD_PROFILES=[profile]),
                    None,
                )
                self.assertEqual(selected.id, identifier)
                self.assertEqual(selected.image, "aiae-web-toolchains:build")
                self.assertTrue(
                    any(command.stage == "typecheck" for command in selected.commands)
                )
                self.assertEqual(selected.dependency_network, "none")


@unittest.skipUnless(
    os.environ.get("AIAE_WEB_SMOKE_IMAGE") and os.environ.get("AIAE_WEB_SMOKE_FIXTURE"),
    "Provide an offline compiler image and real npm fixture lockfile",
)
class WebRuntimeContainerTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, kind, **changes):
        profile = smoke_profile()
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_TIMEOUT_SECONDS=120,
            AIAE_BUILD_AUTO_BUILD_IMAGES=False,
        )
        with TemporaryDirectory() as directory:
            return await DockerBuildRunner(
                settings, await image_identity(settings, profile.image), profile
            ).check(
                smoke_project(kind, **changes), smoke_suite(kind), Path(directory), 0
            )

    async def test_real_typescript_compilation_and_behavior(self):
        result = await self.check("typescript")
        self.assertTrue(result.passed, result.log)
        self.assertEqual(result.tests_run, 3)

    async def test_real_react_tsx_compilation_rendering_and_escaping(self):
        result = await self.check("react")
        self.assertTrue(result.passed, result.log)
        self.assertEqual(result.tests_run, 3)

    async def test_type_errors_are_not_treated_as_successful_transpilation(self):
        result = await self.check("typescript", type_error=True)
        self.assertFalse(result.passed)
        self.assertIn("TS2322", result.log)

    async def test_typescript_failure_repair_preserves_frozen_tests(self):
        profile, suite = smoke_profile(), smoke_suite("typescript")
        bad, good = (
            smoke_project("typescript", broken=True),
            smoke_project("typescript"),
        )
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=profile.id,
                        rationale="Explicit TypeScript fixture",
                        environment_plan=environment_plan(profile),
                        blockers=[],
                    ),
                    "runtime",
                ),
                _agent_result(suite, "verification"),
                _agent_result(bad, "candidate"),
                _agent_result(
                    BuildDiagnosis(
                        category="application",
                        explanation="sum returns zero",
                        evidence="The actual developer assertion failed.",
                        affected_paths=["src/math.ts"],
                    ),
                    "diagnosis",
                ),
                _agent_result(project_repair(bad, good), "repair"),
                _agent_result(
                    CodeReviewAssessment(summary="Reviewed", verdict="ready"), "review"
                ),
            ]
        )
        with TemporaryDirectory() as directory:
            result = await draft_build(
                provider,
                build_evidence(
                    {"REQ-001": "TypeScript sum(a,b) returns their numeric sum."},
                    {"TC-001": "REQ-001: sum(2,3)=5", "TC-002": "REQ-001: sum(-2,2)=0"},
                ),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_TIMEOUT_SECONDS=120,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_REPAIRS=1,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        bundle = result.output
        self.assertFalse(bundle.checks[0].passed)
        self.assertTrue(bundle.checks[1].passed)
        self.assertEqual(
            bundle.checks[0].verification_sha256, bundle.checks[1].verification_sha256
        )
        self.assertEqual(
            bundle.checks[0].runtime_sha256, bundle.checks[1].runtime_sha256
        )
