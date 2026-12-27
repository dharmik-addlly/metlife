"""Protect repair context bounds while retaining exact execution diagnostics."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.model_generation import check_feedback, generate_checked
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildCheck
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile, profiled_project
from tests.test_build import project, reviewed_outcome
from utils.v1.errors import ProviderUnavailableError, SavedBuildRepairError


class RepairFeedbackTests(unittest.IsolatedAsyncioTestCase):
    async def test_prior_suite_is_a_draft_and_must_pass_new_checks_and_review(self):
        from tests.test_build import verification

        candidate = verification()
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )
        provider = SimpleNamespace(generate=AsyncMock())
        check = AsyncMock()
        review = AsyncMock()
        with self.assertRaisesRegex(ValueError, "independent review"):
            await generate_checked(
                provider, request, check, initial_candidate=candidate
            )
        review.side_effect = ProviderUnavailableError("provider_timeout")
        with self.assertRaises(ProviderUnavailableError):
            await generate_checked(
                provider, request, check, review=review, initial_candidate=candidate
            )
        check.assert_awaited_once_with(candidate)
        review.assert_awaited_once_with(candidate, request)
        provider.generate.assert_not_awaited()

    def test_verification_repair_budget_follows_exact_case_group(self):
        from core.v1.services.agents.runtime.quality_review import candidate_contract_id
        from core.v1.services.build.schemas import VerificationSuite
        from core.v1.services.build.structured_generation import _recovery_task

        task = "TASK-001"
        draft = replace(
            initial_request(build_evidence(cases={"TC-001": "REQ-001: login"})),
            response_schema=VerificationSuite,
        )
        other = replace(
            initial_request(build_evidence(cases={"TC-002": "REQ-001: logout"})),
            response_schema=VerificationSuite,
        )
        contract = replace(
            draft.sources[0],
            category="candidate_contract",
            artifact_id=candidate_contract_id(VerificationSuite),
        )
        review = replace(
            draft,
            sources=(*draft.sources, contract),
            response_schema=ArtifactQualityReview,
            recovery=True,
        )
        scope = _recovery_task(task, draft)
        self.assertNotEqual(scope, task)
        self.assertEqual(scope, _recovery_task(task, review))
        self.assertNotEqual(scope, _recovery_task(task, other))
        unrelated = replace(draft, response_schema=ArtifactQualityReview)
        self.assertEqual(task, _recovery_task(task, unrelated))

    async def test_wrong_schema_response_retries_without_losing_original_error(self):
        from pydantic import BaseModel

        class WrongSchema(BaseModel):
            unrelated: str = "Wrong provider output"

        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=WrongSchema()))
        )
        request = initial_request(build_evidence())
        with self.assertRaises(ProviderUnavailableError):
            await generate_checked(provider, request, lambda _: None)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_identical_rejected_output_stops_without_a_third_paid_request(self):
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=project()))
        )
        with self.assertRaises(ProviderUnavailableError):
            await generate_checked(
                provider,
                replace(
                    initial_request(build_evidence()), response_schema=type(project())
                ),
                lambda _: (_ for _ in ()).throw(ValueError("Same unresolved defect")),
            )
        self.assertEqual(provider.generate.await_count, 2)

    async def test_provider_format_retry_preserves_prior_controller_corrections(self):
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    SimpleNamespace(output=project()),
                    ProviderUnavailableError("provider_invalid_response"),
                    ProviderUnavailableError("provider_invalid_response"),
                    SimpleNamespace(output=project()),
                ]
            )
        )
        calls = 0

        def validate(value):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise ValueError("Preserve the exact approved scope")

        request = replace(
            initial_request(build_evidence()), response_schema=type(project())
        )
        await generate_checked(provider, request, validate, max_attempts=4)
        final = provider.generate.call_args.args[0]
        self.assertNotIn("Preserve the exact approved scope", final.system_instruction)
        self.assertEqual(
            sum(
                m.text.count("Preserve the exact approved scope")
                for m in final.messages
                if m.role == "user"
            ),
            1,
        )
        self.assertEqual(
            sum("The provider rejected" in msg.text for msg in final.messages), 1
        )

    async def test_unfinished_draft_resumes_with_real_candidate_and_all_corrections(
        self,
    ):
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=project()))
        )
        request = replace(
            initial_request(build_evidence()), response_schema=type(project())
        )
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "part.repair.json"
            with self.assertRaises(ProviderUnavailableError):
                await generate_checked(
                    provider,
                    request,
                    lambda _: (_ for _ in ()).throw(ValueError("focus assertion")),
                    repair_checkpoint=checkpoint,
                )
            self.assertTrue(checkpoint.exists())
            await generate_checked(
                provider, request, lambda _: None, repair_checkpoint=checkpoint
            )
            resumed = provider.generate.call_args.args[0]
            self.assertNotIn("focus assertion", resumed.system_instruction)
            self.assertIn("focus assertion", resumed.messages[-1].text)
            self.assertEqual(
                json.loads(resumed.messages[-2].text), project().model_dump()
            )
            self.assertFalse(checkpoint.exists())

    async def test_repeated_rejection_after_worker_restart_stops_on_first_reply(self):
        candidate = project()
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=candidate))
        )
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )

        def reject(value):
            raise ValueError("missing acceptance check")

        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "part.repair.json"
            checkpoint.write_text(
                json.dumps(
                    {
                        "candidate": candidate.model_dump(),
                        "corrections": ["missing acceptance check"],
                    }
                )
            )
            with self.assertRaises(ProviderUnavailableError) as failure:
                await generate_checked(
                    provider, request, reject, repair_checkpoint=checkpoint
                )
            self.assertIsNotNone(failure.exception.rejected_build_checkpoint)
        provider.generate.assert_awaited_once()

    async def test_repeated_review_rejection_keeps_findings_and_retry_identity(self):
        candidate = project()
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=candidate))
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001",
                    candidate_location="app.py",
                    status="missing",
                    explanation="The required outcome is absent.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="TC-001",
                    location="app.py",
                    issue="Missing outcome",
                    evidence="No code implements the approved outcome.",
                    correction="Implement the approved outcome.",
                    severity="material",
                    confidence="high",
                )
            ],
        )

        async def reject(*_):
            raise QualityReviewError(review)

        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "part.repair.json"
            identities = []
            for _ in range(2):
                with self.assertRaises(QualityReviewError) as failure:
                    await generate_checked(
                        provider,
                        request,
                        lambda _: None,
                        review=reject,
                        repair_checkpoint=checkpoint,
                    )
                self.assertEqual(failure.exception.detail, review.model_dump_json())
                identities.append(failure.exception.rejected_build_checkpoint)

        self.assertIsNotNone(identities[0])
        self.assertEqual(identities[0], identities[1])
        self.assertEqual(provider.generate.await_count, 3)

    async def test_durable_source_repair_requeues_only_for_new_feedback(self):
        candidate = project()
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=candidate))
        )
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )

        def reject(value):
            raise ValueError("unresolved source edit")

        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "source.repair.json"
            options = dict(
                repair_checkpoint=checkpoint, resume_source_repair=True, max_attempts=1
            )
            with self.assertRaises(SavedBuildRepairError):
                await generate_checked(provider, request, reject, **options)
            self.assertEqual(
                json.loads(checkpoint.read_text())["candidate"], candidate.model_dump()
            )
            with self.assertRaises(ProviderUnavailableError) as repeated:
                await generate_checked(provider, request, reject, **options)
            self.assertFalse(repeated.exception.recoverable)
            self.assertEqual(provider.generate.await_count, 2)

    async def test_old_exhausted_checkpoint_can_still_receive_a_valid_repair(self):
        candidate = project()
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=candidate))
        )
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "source.repair.json"
            checkpoint.write_text(
                json.dumps(
                    {
                        "candidate": candidate.model_dump(),
                        "corrections": ["Check approved scope"] * 12,
                        "provider_failures": 40,
                        "provider_feedback": "Use the requested response format",
                    }
                )
            )
            result = await generate_checked(
                provider, request, lambda _: None, repair_checkpoint=checkpoint
            )
            self.assertEqual(result, candidate)
            self.assertFalse(checkpoint.exists())
            resumed = provider.generate.call_args.args[0]
            self.assertEqual(
                sum(m.text.count("Check approved scope") for m in resumed.messages), 1
            )
            self.assertIn("requested response format", resumed.messages[-1].text)
            provider.generate.assert_awaited_once()

    async def test_interrupted_legacy_write_can_resume_and_validate_a_new_reply(self):
        candidate = project()
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=candidate))
        )
        request = replace(
            initial_request(build_evidence()), response_schema=type(candidate)
        )
        with TemporaryDirectory() as directory:
            checkpoint = Path(directory) / "part.repair.json"
            checkpoint.write_text('{"candidate":')
            result = await generate_checked(
                provider, request, lambda value: None, repair_checkpoint=checkpoint
            )
            self.assertEqual(result, candidate)
            self.assertFalse(checkpoint.exists())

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
        last = requests[-1]
        self.assertEqual(last.messages[-1].role, "user")
        for defect in ("defect-1", "defect-2"):
            self.assertNotIn(defect, last.system_instruction)
            self.assertEqual(last.messages[-1].text.count(defect), 1)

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
    async def test_diagnosed_test_defect_is_repaired_without_another_build_command(
        self,
    ):
        from unittest.mock import patch

        from config.v1.build_config import BuildConfig
        from core.v1.services.build.drafting import draft_build
        from core.v1.services.build.schemas import BuildDiagnosis, VerificationRevision
        from model.api.v1.build_runtime import BuildRuntimeSelection
        from model.api.v1.code_change import CodeReviewAssessment
        from tests.agent_stream_results import LifecycleProvider, _agent_result
        from tests.test_build import verification

        original = verification()
        revised = original.model_copy(deep=True)
        revised.files[0].content += "\n# Corrected fixture setup\n"
        revision = VerificationRevision(
            previous_sha256="old",
            revised_sha256="new",
            changed_paths=[original.files[0].path],
            explanation="Correct fixture setup",
        )
        provider = LifecycleProvider(
            [
                _agent_result(
                    BuildRuntimeSelection(
                        profile_id=build_test_profile().id,
                        rationale="Compatible fixture",
                        blockers=[],
                    ),
                    "environment",
                ),
                _agent_result(original, "qa"),
                _agent_result(profiled_project(), "source"),
                _agent_result(
                    BuildDiagnosis(
                        category="verification",
                        explanation="Fixture error",
                        evidence="Collection failure",
                        affected_paths=["verification/" + original.files[0].path],
                    ),
                    "diagnosis",
                ),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "review",
                ),
            ]
        )

        def check(index):
            return BuildCheck(
                attempt=index,
                runtime_id=build_test_profile().id,
                project_sha256="source",
                verification_sha256="old" if index == 0 else "new",
                image_id="sha256:fixed",
                exit_code=1 if index == 0 else 0,
                timed_out=False,
                tests_run=1,
                failures=0,
                errors=1 if index == 0 else 0,
                skipped=0,
                log="Collection failure" if index == 0 else "Passed",
                latency_ms=1,
            )

        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.image_identity",
                AsyncMock(return_value="sha256:fixed"),
            ),
            patch(
                "core.v1.services.build.drafting.DockerBuildRunner.check",
                AsyncMock(side_effect=[check(0), check(1)]),
            ) as runner,
            patch(
                "core.v1.services.build.drafting.revise_verification",
                AsyncMock(return_value=(revised, revision)),
            ) as repair,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_QA_REPAIR_ENABLED=True,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                    AIAE_BUILD_REPAIRS=0,
                    AIAE_BUILD_ROOT=Path(directory),
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        self.assertEqual(result.output.verification_revisions, [revision])
        repair.assert_awaited_once()
        self.assertEqual(runner.await_count, 2)
        self.assertEqual(
            runner.call_args_list[0].args[0], runner.call_args_list[1].args[0]
        )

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
        from tests.build_runtime_fixture import ProfiledBuildProvider, project_repair
        from tests.test_build import verification

        provider = ProfiledBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(profiled_project(500), "bad-1"),
                _agent_result(
                    project_repair(profiled_project(500), profiled_project(501)),
                    "bad-2",
                ),
                _agent_result(
                    project_repair(profiled_project(501), profiled_project()), "fixed"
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

        def check(index):
            return BuildCheck(
                runtime_id=build_test_profile().id,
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
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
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
    def test_repeated_assertion_rejects_changed_or_invalid_evidence(self):
        from core.v1.services.build.diagnosis import repeated_verification_failure
        from core.v1.services.build.schemas import VerificationRevision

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
                "acceptance/report.xml": (
                    '<testsuite><testcase name="race">'
                    '<failure message="lock"/></testcase></testsuite>'
                )
            },
        )
        first = BuildCheck(**value)
        second = first.model_copy(update={"attempt": 1, "verification_sha256": "v2"})
        same = first.model_copy(update={"attempt": 2, "verification_sha256": "v3"})
        revisions = [
            VerificationRevision(
                previous_sha256=before,
                revised_sha256=after,
                changed_paths=["test_race.py"],
                explanation="Correct setup",
            )
            for before, after in (("frozen", "v2"), ("v2", "v3"))
        ]

        def repeated(latest):
            return repeated_verification_failure(
                [first, second, latest], revisions, None
            )

        self.assertTrue(repeated(same))
        changed = same.model_copy(
            update={
                "test_reports": {
                    "acceptance/report.xml": (
                        '<testsuite><testcase name="different">'
                        '<failure message="lock"/></testcase></testsuite>'
                    )
                }
            }
        )
        self.assertFalse(repeated(changed))
        invalid = same.model_copy(
            update={"test_reports": {"acceptance/report.xml": "<invalid"}}
        )
        self.assertFalse(repeated(invalid))
        self.assertFalse(
            repeated(same.model_copy(update={"project_sha256": "changed"}))
        )
