"""Protect repair context bounds while retaining exact execution diagnostics."""

import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.v1.services.build.model_generation import check_feedback, generate_checked
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildCheck
from tests.build_fixture import build_evidence
from tests.test_build import project


class RepairFeedbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_structural_repairs_keep_only_latest_candidate_and_feedback(self):
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=project()))
        )
        attempts = []

        def validate(value):
            attempts.append(value)
            if len(attempts) < 3:
                raise ValueError(f"defect-{len(attempts)}")

        request = initial_request(build_evidence())
        request = replace(request, response_schema=type(project()))
        await generate_checked(provider, request, validate)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual([len(r.messages) for r in requests], [1, 3, 3])
        self.assertIn("defect-2", requests[-1].messages[-1].text)
        self.assertNotIn("defect-1", requests[-1].messages[-1].text)

    def test_xml_is_retained_once_and_runtime_failure_is_not_lost(self):
        result = BuildCheck(
            runtime_id="python-stdlib",
            attempt=0,
            project_sha256="a",
            verification_sha256="b",
            image_id="sha256:x",
            exit_code=1,
            timed_out=False,
            tests_run=1,
            failures=1,
            errors=0,
            skipped=0,
            log=(
                "actual assertion failure\n"
                "AIAE_NATIVE_REPORT=encoded-copy\ncleanup done"
            ),
            latency_ms=1,
            test_reports={"acceptance/report.xml": "<failure>actual defect</failure>"},
        )
        text = check_feedback(result)
        value = json.loads(text)
        self.assertIn("actual assertion failure", value["log"])
        self.assertIn("cleanup done", value["log"])
        self.assertNotIn("encoded-copy", text)
        self.assertEqual(value["test_reports"], result.test_reports)
        self.assertEqual(value["failures"], 1)


class CaseOwnershipTests(unittest.TestCase):
    def test_known_requirement_cannot_be_substituted_for_original_case_owner(self):
        from core.v1.services.build.verification_integrity import validate_case_links
        from tests.test_build import verification

        evidence = build_evidence()
        source = replace(
            evidence.source,
            category="test_case_baseline",
            content=(
                "## TC-001 · Example\n\n- **Requirements:** REQ-001\n"
                "- **Scenarios:** REQ-001-SC-01\n"
            ),
        )
        suite = verification()
        validate_case_links(suite, (source,))
        suite.cases[0].requirement_ids = ["REQ-002"]
        with self.assertRaisesRegex(ValueError, "TC-001"):
            validate_case_links(suite, (source,))


class BuildLoopContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_execution_repairs_retain_latest_source_without_growing_history(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from config.v1.build_config import BuildConfig
        from core.v1.services.build.drafting import draft_build
        from core.v1.services.build.editing import ProjectRepair
        from core.v1.services.build.schemas import BuildProject
        from model.api.v1.code_change import CodeReviewAssessment
        from tests.agent_stream_results import _agent_result
        from tests.build_runtime_fixture import LegacyBuildProvider, project_repair
        from tests.test_build import verification

        provider = LegacyBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(project(500), "bad-1"),
                _agent_result(project_repair(project(500), project(501)), "bad-2"),
                _agent_result(project_repair(project(501), project()), "fixed"),
                _agent_result(
                    CodeReviewAssessment(summary="Reviewed", verdict="ready"), "r"
                ),
            ]
        )

        def check(index):
            return BuildCheck(
                runtime_id="python-stdlib",
                attempt=index,
                project_sha256=str(index),
                verification_sha256="frozen",
                image_id="sha256:fixed",
                exit_code=1 if index < 2 else 0,
                timed_out=False,
                tests_run=1,
                failures=1 if index < 2 else 0,
                errors=0,
                skipped=0,
                log=f"diagnostic-{index}",
                latency_ms=1,
            )

        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.drafting.image_identity",
                AsyncMock(return_value="sha256:fixed"),
            ),
            patch(
                "core.v1.services.build.drafting.DockerBuildRunner.check",
                AsyncMock(side_effect=[check(0), check(1), check(2)]),
            ),
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    AIAE_BUILD_BUILTIN_RUNTIME_ENABLED=True,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                    AIAE_BUILD_ROOT=Path(tmp),
                    AIAE_BUILD_REPAIRS=2,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        coding = [
            r
            for r in provider.requests
            if r.response_schema in {BuildProject, ProjectRepair}
        ]
        self.assertEqual([len(r.messages) for r in coding], [1, 3, 3])
        self.assertIn("diagnostic-1", coding[-1].messages[-1].text)
        self.assertNotIn("diagnostic-0", coding[-1].messages[-1].text)
        self.assertEqual(
            {c.verification_sha256 for c in result.output.checks}, {"frozen"}
        )


class RepeatedFailureTests(unittest.TestCase):
    def test_same_case_triggers_diagnosis_but_new_or_invalid_evidence_does_not(self):
        from core.v1.services.build.model_generation import repeated_failures

        value = dict(
            runtime_id="python-stdlib",
            attempt=0,
            project_sha256="a",
            verification_sha256="frozen",
            image_id="x",
            exit_code=1,
            timed_out=False,
            tests_run=1,
            failures=1,
            errors=0,
            skipped=0,
            log="failed",
            latency_ms=1,
            test_reports={
                "developer/report.xml": (
                    '<testsuite><testcase name="race">'
                    "<failure>lock</failure></testcase></testsuite>"
                )
            },
        )
        first = BuildCheck(**value)
        same = first.model_copy(update={"attempt": 1, "project_sha256": "changed"})
        self.assertTrue(repeated_failures(first, same))
        changed = same.model_copy(
            update={
                "test_reports": {
                    "developer/report.xml": (
                        '<testsuite><testcase name="different">'
                        "<failure/></testcase></testsuite>"
                    )
                }
            }
        )
        self.assertFalse(repeated_failures(first, changed))
        invalid = same.model_copy(update={"test_reports": {"bad": "<invalid"}})
        self.assertFalse(repeated_failures(first, invalid))
