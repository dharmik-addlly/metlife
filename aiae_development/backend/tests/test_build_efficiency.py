"""Verify cheaper failure handling retains real source and QA boundaries."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config.v1.build_config import BuildConfig
from core.v1.services.build.diagnosis import (
    DiagnosedRepair,
    diagnose_failure,
    source_gate_failure,
)
from core.v1.services.build.drafting import draft_build
from core.v1.services.build.editing import ProjectRepair
from core.v1.services.build.model_generation import review_feedback
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.verification_generation import prototype_context
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import LegacyBuildProvider, project_repair
from tests.test_build import project, verification
from tests.test_build_resilience import check
from utils.v1.errors import ProviderUnavailableError


def gate_failure():
    result = check(passed=False)
    result.tests_run = 0
    result.log = 'AIAE_STEP_RESULT={"stage":"lint","exit_code":1}\n'
    return result


class BuildEfficiencyTests(unittest.IsolatedAsyncioTestCase):
    def test_passing_review_context_retains_case_identity_without_report_noise(self):
        result = check()
        result.log = "Install noise\nAIAE_STEP_RESULT=invalid\n"
        result.test_reports = {
            "acceptance/report.xml": (
                '<testsuite><testcase name="test_home"/></testsuite>'
            )
        }
        data = json.loads(review_feedback(result))
        self.assertNotIn("Install noise", str(data))
        self.assertEqual(
            data["native_reports"]["acceptance/report.xml"]["executed_cases"][0][
                "name"
            ],
            "test_home",
        )
        self.assertEqual(len(data["log_sha256"]), 64)
        self.assertEqual(result.log, "Install noise\nAIAE_STEP_RESULT=invalid\n")

    def test_source_fast_path_never_claims_test_or_timeout_failures(self):
        result = gate_failure()
        self.assertTrue(source_gate_failure(result))
        for changed in (
            result.model_copy(update={"tests_run": 1}),
            result.model_copy(update={"timed_out": True}),
            result.model_copy(update={"test_reports": {"acceptance.xml": "<x/>"}}),
            result.model_copy(update={"log": "Unstructured diagnostic"}),
        ):
            self.assertFalse(source_gate_failure(changed))

    def test_context_keeps_design_plan_and_all_business_sources(self):
        request = initial_request(
            build_evidence(
                html="<!doctype html><html><body>"
                + "SIMULATION_SENTINEL" * 8
                + "</body></html>"
            )
        )
        compact = prototype_context(request)
        self.assertEqual(
            [s.category for s in compact.sources], [s.category for s in request.sources]
        )
        for old, new in zip(request.sources, compact.sources, strict=True):
            if old.category == "html_prototype":
                self.assertNotIn("SIMULATION_SENTINEL", new.content)
                self.assertEqual(
                    json.loads(old.content)["plan"]["design_guidance"],
                    json.loads(new.content)["plan"]["design_guidance"],
                )
            else:
                self.assertEqual(old, new)

    async def test_non_application_diagnosis_cannot_smuggle_a_source_patch(self):
        result = DiagnosedRepair(
            category="environment",
            explanation="Tool missing",
            evidence="No tool",
            affected_paths=[],
            repair=project_repair(project(500), project()),
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=result))
        )
        validate = AsyncMock()
        with self.assertRaises(ProviderUnavailableError):
            await diagnose_failure(
                provider,
                initial_request(build_evidence()),
                project(500),
                gate_failure(),
                verification(),
                check_repair=validate,
            )
        validate.assert_not_awaited()
        sent = provider.generate.call_args.args[0]
        self.assertNotIn(verification().files[0].content, sent.messages[-1].text)

    async def test_source_gate_diagnosis_repairs_once_then_reexecutes_real_gate(self):
        before, after = project(500), project()
        provider = LegacyBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(before, "code"),
                _agent_result(
                    DiagnosedRepair(
                        category="application",
                        explanation="Wrong source status",
                        evidence="Executed lint diagnostic",
                        affected_paths=["app.py"],
                        repair=project_repair(before, after),
                    ),
                    "diagnosis-and-repair",
                ),
                _agent_result(
                    CodeReviewAssessment(summary="Reviewed", verdict="ready"), "review"
                ),
            ]
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.image_identity",
                AsyncMock(return_value="sha256:test"),
            ),
            patch(
                "core.v1.services.build.drafting.DockerBuildRunner.check",
                AsyncMock(side_effect=[gate_failure(), check()]),
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_REPAIRS=1,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        self.assertEqual(runner.await_count, 2)
        self.assertEqual(runner.call_args_list[0].args[0].files[0], before.files[0])
        self.assertEqual(runner.call_args_list[1].args[0].files[0], after.files[0])
        schemas = [r.response_schema for r in provider.requests]
        self.assertIn(DiagnosedRepair, schemas)
        self.assertNotIn(ProjectRepair, schemas)
