"""Verify cheaper failure handling retains real source and QA boundaries."""

import json
import unittest
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.build_config import BuildConfig
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.checkpoint import BuildCheckpoint, save_snapshot
from core.v1.services.build.coding_agent import CodingStalled
from core.v1.services.build.coding_contracts import (
    CodingTurn,
    SourceLineEdit,
    SourceRead,
    SourceSearch,
)
from core.v1.services.build.diagnosis import (
    DiagnosedRepair,
    _browser_launch_failure,
    diagnose_failure,
    reject_repeated_source_failure,
    source_gate_failure,
)
from core.v1.services.build.drafting import (
    _prepare_verification,
    _reusable_build_check,
    _review_retry_feedback,
    _run_build_checks,
    can_repair_verification,
    draft_build,
)
from core.v1.services.build.editing import DiagnosedSourceEdits, ProjectRepair
from core.v1.services.build.model_generation import review_feedback
from core.v1.services.build.native_contract import (
    _fastapi_response_unions,
    profile_hash,
)
from core.v1.services.build.prompt_context import (
    runtime_instruction,
    verification_context,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import (
    BuildBundle,
    BuildDiagnosis,
    BuildReview,
    ProjectFile,
    ReadinessAssessment,
    ReadinessDecision,
    VerificationRevision,
)
from core.v1.services.build.task_scope import RequestedSourceChange, TaskBuildScope
from core.v1.services.build.validation import (
    files_hash,
    input_manifest,
    reuse_approved_preview,
    source_contract,
)
from core.v1.services.build.verification_generation import (
    coding_context,
    prototype_context,
    verification_checkpoint,
    verification_policy,
)
from core.v1.services.planning.schemas import TestPrerequisite
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import (
    ProfiledBuildProvider,
    build_test_profile,
    profiled_project,
    project_repair,
)
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check
from utils.v1.errors import BuildChecksFailedError, ProviderUnavailableError


def gate_failure():
    result = check(passed=False)
    result.tests_run = 0
    result.log = 'AIAE_STEP_RESULT={"stage":"lint","exit_code":1}\n'
    return result


class BuildEfficiencyTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_developer_assertion_requires_exact_checked_source(self):
        source = project()
        path = "backend/tests/test_users.py"
        source.files.append(
            ProjectFile(
                path=path, content="def test_session():\n    assert status == 401\n"
            )
        )
        report = (
            '<testsuite><testcase name="test_session"><failure>'
            f"&gt; assert status == 401\nE assert 200 == 401\n{path}:2: AssertionError"
            "</failure></testcase></testsuite>"
        )
        failed = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "exit_code": 1,
                "failed_test_names": [],
                "failures": 1,
                "timed_out": False,
                "test_reports": {"developer/backend.xml": report},
            }
        )
        provider = AsyncMock()
        request = initial_request(build_evidence())
        local = await diagnose_failure(
            provider, request, source, failed, verification()
        )
        provider.generate.assert_not_awaited()
        self.assertEqual(local.affected_paths, [path])
        self.assertIn("200 == 401", local.evidence)
        provider.generate.return_value = _agent_result(local, "fallback")
        for change in (
            {"project_sha256": "a" * 64},
            {"test_reports": {"acceptance/report.xml": report}},
            {"test_reports": {"developer/backend.xml": report.replace(":2:", ":1:")}},
        ):
            provider.generate.reset_mock()
            await diagnose_failure(
                provider,
                request,
                source,
                failed.model_copy(update=change),
                verification(),
            )
            provider.generate.assert_awaited_once()

    async def test_retry_applies_saved_diagnosis_before_any_new_check(self):
        evidence = build_evidence()
        profile = build_test_profile()
        before = reuse_approved_preview(profiled_project(500), evidence)
        after = reuse_approved_preview(profiled_project(), evidence)
        suite = verification()
        failed = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(before.files),
                "verification_sha256": files_hash(suite.files),
                "runtime_sha256": profile_hash(profile),
                "executor_sha256": "fixture-executor",
                "log": "FastAPIError while constructing the route",
            }
        )
        previous = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_failed",
            project=before,
            verification=suite,
            checks=[failed],
            runtime=profile,
            diagnoses=[
                BuildDiagnosis(
                    category="application",
                    explanation="Correct the route.",
                    evidence="Startup failed.",
                    affected_paths=["app.py"],
                )
            ],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
        )
        drafting = "core.v1.services.build.drafting."
        variants = (
            (before, "checks_failed", False),
            (after, "checks_passed", False),
            (after, "checks_passed", True),
            (after, "checks_passed", "named_case"),
        )
        for candidate, expected, use_gate in variants:
            prior_check = (
                failed.model_copy(
                    update={
                        "tests_run": 0,
                        "log": 'AIAE_STEP_RESULT={"stage":"lint","exit_code":1}',
                    }
                )
                if use_gate is True
                else failed
            )
            if use_gate == "named_case":
                prior_check = failed.model_copy(
                    update={
                        "failed_test_names": [suite.cases[0].test_name],
                        "tests_run": 1,
                    }
                )
            with (
                self.subTest(expected=expected, use_gate=use_gate),
                TemporaryDirectory() as temp,
                patch(
                    drafting + "previous_build",
                    return_value=previous.model_copy(update={"checks": [prior_check]}),
                ),
                patch(
                    drafting + "image_identity", AsyncMock(return_value=failed.image_id)
                ),
                patch(
                    drafting + "executor_identity", return_value=failed.executor_sha256
                ),
                patch(
                    drafting + "_prepare_verification",
                    AsyncMock(return_value=(suite, [])),
                ),
                patch(
                    drafting + "code_with_tools", AsyncMock(return_value=candidate)
                ) as coder,
                patch(
                    drafting + "repair_diagnosed_source",
                    AsyncMock(return_value=candidate),
                ) as focused,
                patch(
                    drafting + "DockerBuildRunner.check",
                    AsyncMock(return_value=check()),
                ) as native,
                patch(drafting + "_review_build_attempt", AsyncMock(return_value=True)),
            ):
                result = await draft_build(
                    ProfiledBuildProvider([]),
                    evidence,
                    BuildConfig(
                        _env_file=None,
                        AIAE_BUILD_PROFILES=[profile],
                        AIAE_BUILD_ROOT=Path(temp),
                        AIAE_BUILD_AGENT_ENABLED=True,
                        AIAE_BUILD_VERIFICATION_PROBES=0,
                    ),
                )
                if use_gate:
                    coder.assert_not_awaited()
                    focused.assert_awaited_once()
                    self.assertEqual(focused.await_args.args[3], {"app.py"})
                else:
                    focused.assert_not_awaited()
                    coder.assert_awaited_once()
                self.assertEqual(result.output.status, expected)
                self.assertEqual(result.output.checks[0], prior_check)
                if candidate is before:
                    native.assert_not_awaited()
                else:
                    native.assert_awaited_once()
                    self.assertEqual(native.await_args.args[0].files, after.files)
                    self.assertEqual(native.await_args.args[1].files, suite.files)

    async def test_followup_task_checks_inherited_source_before_coding(self):
        await self._followup_task(missing=False)

    async def test_new_operation_is_patched_before_the_first_cumulative_check(self):
        await self._followup_task(missing=True)

    async def _followup_task(self, missing):
        evidence = build_evidence(
            requirements={"REQ-001": "Open a workspace.", "REQ-002": "List records."},
            cases={
                "TC-001": "REQ-001: Open the workspace.",
                "TC-002": "REQ-002: List records.",
            },
        )
        plan, _ = source_contract(evidence)
        plan.plan.tasks[0].test_ids = ["TC-001"]
        plan.plan.tasks[1].test_ids = ["TC-002"]
        plan.plan.tasks[1].depends_on = ["TASK-001"]
        plan.test_dependencies = [
            TestPrerequisite(
                test_id="TC-001",
                test_quote="Open the workspace.",
                required_task_ids=["TASK-001"],
                reason="Workspace entry",
            ),
            TestPrerequisite(
                test_id="TC-002",
                test_quote="List records.",
                required_task_ids=["TASK-001", "TASK-002"],
                reason="Record list",
            ),
        ]
        approved_plan = plan.model_dump_json()
        evidence = replace(
            evidence,
            additional=tuple(
                replace(
                    row,
                    source=replace(row.source, content=approved_plan),
                    checksum_sha256=sha256(approved_plan.encode()).hexdigest(),
                )
                if row.source.category == "implementation_plan"
                else row
                for row in evidence.additional
            ),
        )
        source = reuse_approved_preview(profiled_project(), evidence)
        profile = build_test_profile()
        suite = verification()
        suite.files[0].content += "\ndef test_records():\n    assert len([1]) == 1\n"
        suite.cases.append(
            suite.cases[0].model_copy(
                update={
                    "test_id": "TC-002",
                    "requirement_ids": ["REQ-002"],
                    "test_name": "test_records",
                }
            )
        )
        _, first_task = TaskBuildScope(
            task=plan.plan.tasks[0], completed_task_ids=()
        ).constrain(plan, {"TC-001", "TC-002"})
        previous = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=source,
            verification=suite,
            runtime=profile,
            checks=[check().model_copy(update={"executed_test_ids": ["TC-001"]})],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
            task_execution=first_task,
        )
        scope = TaskBuildScope(
            task=plan.plan.tasks[1], completed_task_ids=("TASK-001",), previous=previous
        )

        async def review(_provider, _request, state, *_args, **_kwargs):
            state.reviews.append(
                BuildReview(
                    attempt=0,
                    project_sha256=files_hash(state.project.files),
                    assessment=CodeReviewAssessment(
                        summary="Existing route verified",
                        verdict="ready",
                        outcome_checks=[
                            reviewed_outcome().model_copy(
                                update={"outcome_id": "TASK-002-OUT-001"}
                            ),
                        ],
                    ),
                )
            )
            return True

        drafting = "core.v1.services.build.drafting."
        patched = source.model_copy(deep=True)
        patched.tasks.append(
            patched.tasks[0].model_copy(
                update={
                    "task_id": "TASK-002",
                    "paths": ["app.py"],
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        patched.files[0].content += "\n# Record list implemented\n"
        with (
            TemporaryDirectory() as temp,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "_prepare_verification", AsyncMock(return_value=(suite, []))
            ),
            patch(
                drafting + "missing_task_operations",
                return_value=["GET /api/records"] if missing else [],
            ) as operations,
            patch(
                drafting + "repair_project", AsyncMock(return_value=patched)
            ) as repair,
            patch(drafting + "code_with_tools", AsyncMock()) as coder,
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as native,
            patch(drafting + "_review_build_attempt", side_effect=review),
        ):
            result = await draft_build(
                ProfiledBuildProvider([]),
                evidence,
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_ROOT=Path(temp),
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
                task_scope=scope,
            )
        coder.assert_not_awaited()
        native.assert_awaited_once()
        self.assertEqual(native.await_args.kwargs["case_ids"], {"TC-001", "TC-002"})
        operations.assert_called_once_with(previous, suite, {"TC-002"})
        if missing:
            repair.assert_awaited_once()
            request = repair.await_args.args[1]
            self.assertIn("GET /api/records", request.messages[-1].text)
            self.assertEqual(result.output.project.files, patched.files)
            self.assertEqual(native.await_args.args[0].files, patched.files)
        else:
            repair.assert_not_awaited()
            self.assertEqual(result.output.project.files, source.files)
        self.assertEqual(result.output.project.tasks[-1].paths, ["app.py"])
        self.assertEqual(result.output.project.tasks[-1].task_id, "TASK-002")
        self.assertEqual(
            [task.task_id for task in previous.project.tasks], ["TASK-001"]
        )

    def test_browser_launch_crash_retries_only_without_application_failures(self):
        report = (
            '<testcase name="test_browser"><failure>'
            "TargetClosedError: BrowserType.launch: browser exited with SIGSEGV"
            "</failure></testcase>"
        )
        result = check(passed=False).model_copy(
            update={
                "acceptance_boundary": "isolated_http",
                "test_reports": {
                    "acceptance/report.xml": f"<testsuite>{report}</testsuite>"
                },
            }
        )
        diagnosis = _browser_launch_failure(result)
        self.assertIsNotNone(diagnosis)
        self.assertEqual(diagnosis.category, "transient")
        result.test_reports["acceptance/report.xml"] = (
            f"<testsuite>{report}"
            '<testcase name="test_api"><failure>Expected 401, got 200</failure>'
            "</testcase>"
            "</testsuite>"
        )
        self.assertIsNone(_browser_launch_failure(result))

    def test_qa_repair_budget_counts_actual_changes_to_each_diagnosed_file(self):
        settings = BuildConfig(
            _env_file=None,
            AIAE_BUILD_QA_REPAIR_ENABLED=True,
            AIAE_BUILD_QA_REPAIR_LIMIT=3,
        )
        paths = [f"part-{n:03d}/test_fixture.py" for n in (5, 8, 13, 14, 15)]
        first, repeated, disputed, fresh, other = paths

        def revision(changed_paths, task_id="TASK-008"):
            return VerificationRevision(
                previous_sha256="before",
                revised_sha256="after",
                changed_paths=changed_paths,
                explanation="Reviewed fixture correction",
                task_id=task_id,
            )

        history = [
            revision([first, repeated, disputed, other]),
            revision([repeated]),
            revision([repeated]),
            revision([fresh], task_id="TASK-005"),
        ]

        def can_repair(affected, config=settings, task_id="TASK-008"):
            return can_repair_verification(
                history, task_id, config, ["verification/" + path for path in affected]
            )

        self.assertTrue(can_repair([disputed, fresh]))
        self.assertFalse(can_repair([repeated]))
        self.assertFalse(can_repair([repeated, fresh]))
        self.assertFalse(can_repair([]))
        self.assertFalse(
            can_repair(
                [fresh],
                settings.model_copy(update={"AIAE_BUILD_QA_REPAIR_ENABLED": False}),
            )
        )
        self.assertFalse(
            can_repair(
                [fresh], settings.model_copy(update={"AIAE_BUILD_QA_REPAIR_LIMIT": 0})
            )
        )
        history.extend([revision(["verification/" + disputed]), revision([disputed])])
        self.assertFalse(can_repair([disputed]))
        history.extend(
            [revision([fresh], task_id=None), revision([fresh], task_id=None)]
        )
        self.assertFalse(can_repair([fresh], task_id=None))

    async def test_verifier_import_preflight_sends_exact_test_file_to_repair(self):
        suite = verification()
        path = suite.files[0].path
        result = check(passed=False).model_copy(
            update={
                "exit_code": 3,
                "log": "\nPhase: verification preflight\nAIAE_VERIFIER_MISSING_IMPORTS="
                + json.dumps({path: ["requests"]}),
            }
        )
        provider = SimpleNamespace(generate=AsyncMock())
        diagnosis = await diagnose_failure(
            provider, initial_request(build_evidence()), project(), result, suite
        )
        self.assertEqual(diagnosis.category, "verification")
        self.assertEqual(diagnosis.affected_paths, [f"verification/{path}"])
        self.assertIn("requests", diagnosis.evidence)
        provider.generate.assert_not_awaited()

    async def test_verified_cache_avoids_rechecking_stale_inherited_suite(self):
        request = initial_request(build_evidence())
        previous = SimpleNamespace(
            verification=verification(),
            verification_policy_sha256="old-policy",
            verification_revisions=[],
        )
        refreshed = previous.verification.model_copy(deep=True)
        refreshed.files[0].content += "\n# independently reviewed update\n"
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.check_verification",
                new_callable=AsyncMock,
            ) as review,
        ):
            root = Path(directory)
            cache = verification_checkpoint(
                request, None, root / "verification-cache", "image"
            )
            save_snapshot(cache, refreshed)
            suite, revisions = await _prepare_verification(
                SimpleNamespace(),
                request,
                None,
                previous,
                BuildConfig(AIAE_BUILD_ROOT=root),
                "image",
                {"TC-001"},
                {"REQ-001"},
                lambda *_: None,
                None,
            )
        self.assertEqual(suite, refreshed)
        self.assertEqual(revisions, [])
        review.assert_not_awaited()

    async def test_repair_runs_one_regression_and_preserves_active_scope(self):
        suite = verification()
        suite.cases.append(
            suite.cases[0].model_copy(
                update={"test_id": "TC-002", "test_name": "test_other"}
            )
        )
        previous = check(passed=False, names=(suite.cases[0].test_name,))
        state = BuildCheckpoint(
            workspace_key=uuid4().hex, project=profiled_project(), checks=[previous]
        )
        full_pass = check().model_copy(
            update={"executed_test_ids": ["TC-001", "TC-002"]}
        )
        runner = SimpleNamespace(profile=None, check=AsyncMock(return_value=full_pass))
        with TemporaryDirectory() as directory:
            args = (
                state,
                runner,
                suite,
                Path(directory),
                {"TC-001", "TC-002"},
                lambda *_: None,
            )
            await _run_build_checks(*args)
        runner.check.assert_awaited_once()
        self.assertEqual(
            runner.check.call_args.kwargs, {"case_ids": {"TC-001", "TC-002"}}
        )
        self.assertEqual(state.checks, [previous, full_pass])

    async def test_rejected_inherited_suite_is_replaced_for_same_baseline_cases(self):
        request = initial_request(build_evidence())
        previous = SimpleNamespace(
            verification=verification(),
            verification_policy_sha256="old-policy",
            verification_revisions=[],
        )
        refreshed = previous.verification.model_copy(deep=True)
        rejection = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="TC-001",
                        candidate_location="test_home",
                        status="missing",
                        explanation="The test omits the approved outcome.",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        with (
            TemporaryDirectory() as directory,
            patch(
                "core.v1.services.build.drafting.check_verification",
                new_callable=AsyncMock,
                side_effect=rejection,
            ),
            patch(
                "core.v1.services.build.drafting.draft_verification",
                new_callable=AsyncMock,
                return_value=refreshed,
            ) as draft,
        ):
            suite, revisions = await _prepare_verification(
                SimpleNamespace(),
                request,
                None,
                previous,
                BuildConfig(AIAE_BUILD_ROOT=Path(directory)),
                "test-image",
                {"TC-001"},
                {"REQ-001"},
                lambda *_: None,
                None,
            )
        self.assertIs(suite, refreshed)
        self.assertEqual(revisions, [])
        self.assertEqual(draft.await_args.args[2:4], ({"TC-001"}, {"REQ-001"}))

    async def test_prior_failed_bundle_repairs_new_file_with_full_history(self):
        suite = verification()
        request = initial_request(build_evidence())
        profile = build_test_profile()
        target = suite.files[0].path
        diagnosis = BuildDiagnosis(
            category="verification",
            explanation="Fixture failed",
            evidence="The fixture used in this case cannot establish its premise.",
            affected_paths=["verification/" + target],
        )
        historical = VerificationRevision(
            task_id="active",
            previous_sha256="before",
            revised_sha256="after",
            changed_paths=["different/test_http.py"],
            explanation="Previous correction",
        )
        repaired = suite.model_copy(deep=True)
        corrected = historical.model_copy(update={"changed_paths": [target]})
        previous = SimpleNamespace(
            status="checks_failed",
            blocking_reason=None,
            project=project(),
            checks=[
                check(passed=False).model_copy(
                    update={
                        "project_sha256": files_hash(project().files),
                        "verification_sha256": files_hash(suite.files),
                    }
                )
            ],
            verification=suite,
            verification_policy_sha256=verification_policy(request, suite, profile),
            verification_revisions=[historical],
            diagnoses=[diagnosis],
        )
        with (
            TemporaryDirectory() as folder,
            patch(
                "core.v1.services.build.drafting.revise_verification",
                AsyncMock(return_value=(repaired, corrected)),
            ) as repair,
        ):
            settings = BuildConfig(
                AIAE_BUILD_ROOT=Path(folder),
                AIAE_BUILD_QA_REPAIR_ENABLED=True,
                AIAE_BUILD_QA_REPAIR_LIMIT=1,
            )
            args = (
                object(),
                request,
                profile,
                previous,
                settings,
                "image",
                {"TC-001"},
                {"REQ-001"},
                lambda *_: None,
                "previous-id",
            )
            updated, history = await _prepare_verification(*args, task_id="active")
            self.assertIs(updated, repaired)
            self.assertEqual(history[:-1], [historical])
            self.assertEqual(history[-1].previous_artifact_id, "previous-id")
            previous.verification_revisions = history
            _, history_again = await _prepare_verification(*args, task_id="active")
            self.assertEqual(history_again[:-1], history)
            self.assertEqual(repair.await_count, 2)
            previous.project.files[0].content += "# after failed check"
            retained, _ = await _prepare_verification(*args, task_id="active")
            self.assertIs(retained, suite)
            self.assertEqual(repair.await_count, 2)

    async def test_inherited_review_repairs_the_reported_test_file(self):
        evidence = build_evidence()
        request = initial_request(evidence)
        suite = verification()
        suite.files[0].path = "part-000/test_http.py"
        previous = BuildBundle(
            prompt_version="fixture",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=project(),
            verification=suite,
            verification_policy_sha256="old-policy",
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
        )
        file = suite.files[0].path
        repaired = suite.model_copy(deep=True)
        repaired.files[0].content += "\n# Corrected test\n"
        revision = VerificationRevision(
            previous_sha256="old",
            revised_sha256="new",
            changed_paths=[file],
            explanation="Assert the approved result.",
        )
        earlier_repairs = [
            revision.model_copy(update={"task_id": task_id})
            for task_id in (None, "TASK-001", "TASK-003")
        ]
        earlier_repairs.extend(
            revision.model_copy(
                update={"task_id": "TASK-009", "changed_paths": ["other/test_api.py"]}
            )
            for _ in range(3)
        )
        previous.verification_revisions = earlier_repairs
        rejection = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="TC-001",
                        candidate_location=f"{file}:test_home",
                        status="missing",
                        explanation="Assert the approved result.",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        path = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(
                path + "check_verification", AsyncMock(side_effect=rejection)
            ) as review,
            patch(
                path + "revise_verification",
                AsyncMock(return_value=(repaired, revision)),
            ) as repair,
            patch(path + "draft_verification", AsyncMock()) as redraft,
        ):
            result, revisions = await _prepare_verification(
                SimpleNamespace(),
                request,
                build_test_profile(),
                previous,
                BuildConfig(
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_QA_REPAIR_ENABLED=True,
                    AIAE_BUILD_QA_REPAIR_LIMIT=3,
                ),
                "test-image",
                {"TC-001"},
                {"REQ-001"},
                lambda *_: None,
                "prior-artifact",
                task_id="TASK-009",
                task_test_ids={"TC-001"},
            )
        self.assertIs(result, repaired)
        self.assertEqual(revisions[:-1], earlier_repairs)
        self.assertEqual(revisions[-1].previous_artifact_id, "prior-artifact")
        self.assertEqual(revisions[-1].task_id, "TASK-009")
        self.assertEqual(review.await_args.kwargs["review_case_ids"], {"TC-001"})
        self.assertTrue(review.await_args.kwargs["partitions_reviewed"])
        self.assertEqual(
            repair.await_args.args[2].diagnoses[-1].affected_paths,
            [f"verification/{file}"],
        )
        redraft.assert_not_awaited()

    def test_runtime_prompt_preserves_setting_names_and_masks_credentials(self):
        profile = build_test_profile()
        profile.environment.update(
            JWT_SECRET="fixture-value",
            RESET_TOKEN_TTL_SECONDS="20",
            SESSION_TTL_SECONDS="20",
        )
        instruction = runtime_instruction(profile)
        self.assertIn("JWT_SECRET", instruction)
        self.assertNotIn("fixture-value", instruction)
        self.assertIn('"SESSION_TTL_SECONDS": "20"', instruction)
        self.assertIn('"RESET_TOKEN_TTL_SECONDS": "20"', instruction)

    def test_feature_context_keeps_shared_rules_and_only_cumulative_active_cases(self):
        request = initial_request(build_evidence())
        baseline = next(
            s for s in request.sources if s.category == "test_case_baseline"
        )
        text = "## TC-001\nCreate a request.\n## TC-002\nApprove a request."
        baseline = replace(baseline, content=text)
        scope = replace(
            baseline,
            artifact_id=uuid4(),
            category="build_task_scope",
            content=json.dumps(
                {"active_test_ids": ["TC-001"], "pending_test_ids": ["TC-002"]}
            ),
        )
        request = replace(
            request,
            sources=tuple(
                baseline if s.category == "test_case_baseline" else s
                for s in request.sources
            )
            + (scope,),
        )
        scoped = coding_context(request)
        current = next(
            s.content for s in scoped.sources if s.category == "test_case_baseline"
        )
        self.assertIn("Create a request.", current)
        self.assertNotIn("Approve a request.", current)
        self.assertEqual(baseline.content, text)
        from core.v1.services.build.prompt_context import repair_context

        categories = {
            "repository_baseline",
            "data_flow_design",
            "data_mapping_feasibility",
        }
        repair = repair_context(
            replace(
                request,
                sources=(
                    *request.sources,
                    *(replace(baseline, category=category) for category in categories),
                ),
            )
        )
        self.assertFalse(
            categories.intersection(source.category for source in repair.sources)
        )
        self.assertEqual(
            next(
                s.content for s in repair.sources if s.category == "test_case_baseline"
            ),
            current,
        )
        self.assertEqual(
            next(s for s in scoped.sources if s.category == "requirement_baseline"),
            next(s for s in request.sources if s.category == "requirement_baseline"),
        )
        invalid_scope = replace(
            scope, content=json.dumps({"active_test_ids": ["TC-999"]})
        )
        with self.assertRaises(ValueError):
            coding_context(
                replace(request, sources=(*request.sources[:-1], invalid_scope))
            )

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

    def test_visual_reference_reaches_coding_and_review_without_simulation_code(self):
        css = ":root{--surface:#f3f3f0} @media(max-width:40rem){.layout{display:block}}"
        html = (
            "<!doctype html><html><head>"
            "<!-- <style>.commented{color:red}</style> -->"
            f"<style>{css}</style>"
            "<script>const pasted = '<style>.script{color:red}</style>';</script>"
            "</head><body>SIMULATION_ONLY</body></html>"
        )
        request = initial_request(build_evidence(html=html))

        def preview_context(current):
            source = next(s for s in current.sources if s.category == "html_prototype")
            self.assertNotIn("SIMULATION_ONLY", source.content)
            self.assertNotIn(".script", source.content)
            self.assertNotIn(".commented", source.content)
            return json.loads(source.content)

        coding = coding_context(request)
        self.assertEqual(preview_context(coding)["visual_reference_css"], css)
        journey = preview_context(coding)["plan"]["journeys"][0]
        self.assertEqual(journey["screen_ids"], ["SCR-001"])
        self.assertEqual(coding_context(coding), coding)
        review = verification_context(request, include_visual_reference=True)
        self.assertEqual(preview_context(review)["visual_reference_css"], css)
        self.assertEqual(
            preview_context(verification_context(request))["plan"]["journeys"],
            [journey],
        )
        self.assertNotIn(
            "visual_reference_css", preview_context(verification_context(review))
        )
        nonvisual = initial_request(build_evidence(html=html, ui=False))
        self.assertNotIn(
            "visual_reference_css", preview_context(coding_context(nonvisual))
        )

    async def test_diagnosis_can_read_frozen_source_without_sending_the_full_suite(
        self,
    ):
        suite = verification()
        test_file = suite.files[0]
        test_file.content += "\n" + "# helper context\n" * 1000
        decisive_line = "    assert result.owner == approved_owner"
        test_file.content += decisive_line + "\n"
        line = len(test_file.content.splitlines())
        protected_path = "verification/" + test_file.path

        async def generate(request):
            data = dict(
                category="verification",
                explanation="The frozen assertion compares the wrong owner.",
                evidence="Observed assertion in the failed fixture.",
                affected_paths=[protected_path],
            )
            if provider.generate.await_count == 1:
                self.assertNotIn(decisive_line, request.messages[-1].text)
                data["source_requests"] = {
                    "reads": [
                        {"path": protected_path, "start_line": line, "line_count": 1},
                    ]
                }
            else:
                self.assertIn(decisive_line, request.messages[-1].text)
            return _agent_result(
                request.response_schema.model_validate(data), "diagnosis"
            )

        provider = SimpleNamespace(generate=AsyncMock(side_effect=generate))
        diagnosis = await diagnose_failure(
            provider,
            initial_request(build_evidence()),
            project(),
            check(passed=False),
            suite,
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(diagnosis.affected_paths, [protected_path])
        self.assertNotIn("source_requests", diagnosis.model_dump())

    async def test_unknown_failure_gets_one_evidence_checked_reassessment(self):
        log = "app.py:3: missing required argument"
        failed = check(passed=False).model_copy(update={"log": log, "test_reports": {}})
        for quote, expected in ((log, "application"), ("invented error", "unknown")):
            provider = AsyncMock()
            provider.generate.side_effect = [
                _agent_result(
                    BuildDiagnosis(
                        category="unknown",
                        explanation="Unclear cause.",
                        evidence="Runner failed.",
                    ),
                    "first",
                ),
                _agent_result(
                    BuildDiagnosis(
                        category="application",
                        explanation="The required argument was omitted.",
                        evidence=quote,
                        affected_paths=["app.py"],
                    ),
                    "second",
                ),
            ]
            result = await diagnose_failure(
                provider,
                initial_request(build_evidence()),
                project(),
                failed,
                verification(),
            )
            self.assertEqual(result.category, expected)
            self.assertEqual(provider.generate.await_count, 2)
            self.assertTrue(provider.generate.call_args.args[0].recovery)

    def test_relative_compiler_path_includes_route_definition_and_use(self):
        from core.v1.services.build.source_evidence import SourceEvidence

        source = project()
        app = source.files[0].model_copy(
            update={
                "path": "frontend/src/App.tsx",
                "content": 'type RoutePath = "/login";\n'
                + "// filler\n" * 88
                + 'navigate("/tasks");\n',
            }
        )
        source.files.append(app)
        message = (
            "src/App.tsx(90,18): error TS2345: Argument of type "
            "'\"/tasks\"' is not assignable to parameter of type 'RoutePath'."
        )
        context = json.loads(
            SourceEvidence(source).initial_context((), diagnostics=message)
        )
        excerpts = [p["text"] for p in context["excerpts"] if p["path"] == app.path]
        self.assertIn('navigate("/tasks")', "\n".join(excerpts))
        self.assertIn("type RoutePath", "\n".join(excerpts))

    def test_eslint_diagnostic_points_to_exact_line_with_container_prefix(self):
        from core.v1.services.build.source_evidence import SourceEvidence

        source = project()
        source.files.append(
            source.files[0].model_copy(
                update={
                    "path": "frontend/src/App.tsx",
                    "content": "// top\n" * 138 + "if (loading) {}",
                }
            )
        )
        excerpts = json.loads(
            SourceEvidence(source).initial_context(
                (),
                diagnostics=(
                    "/work/project/frontend/src/App.tsx\n"
                    "  139:11  error  Unnecessary conditional"
                ),
            )
        )["excerpts"]
        self.assertIn("139: if (loading)", excerpts[0]["text"])

    def test_relative_compiler_paths_never_bind_to_an_ambiguous_file(self):
        from core.v1.services.build.source_evidence import SourceEvidence

        source = project()
        for root in ("left", "right"):
            source.files.append(
                source.files[0].model_copy(
                    update={
                        "path": root + "/src/App.tsx",
                        "content": "export const x = 1",
                    }
                )
            )
        excerpts = json.loads(
            SourceEvidence(source).initial_context(
                (), diagnostics="src/App.tsx(2,3): error TS2322: mismatch"
            )
        )["excerpts"]
        self.assertFalse(any(p["path"].endswith("App.tsx") for p in excerpts))

    async def test_cached_gate_fix_is_revalidated_on_reuse(self):
        candidate, after = profiled_project(500), profiled_project()
        failed = gate_failure().model_copy(
            update={
                "project_sha256": files_hash(candidate.files),
                "executor_sha256": "same-executor",
            }
        )
        patch_value = project_repair(candidate, after)
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            DiagnosedRepair(
                category="application",
                explanation="Invalid status",
                evidence="Executed lint diagnostic",
                affected_paths=["app.py"],
                repair=patch_value,
            ),
            "repair",
        )
        validate = AsyncMock()
        build_evidence_fixed, suite = build_evidence(), verification()
        with TemporaryDirectory() as directory:
            for _ in range(2):
                await diagnose_failure(
                    provider,
                    initial_request(build_evidence_fixed),
                    candidate,
                    failed,
                    suite,
                    cache_root=Path(directory),
                    check_repair=validate,
                )
        self.assertEqual(provider.generate.await_count, 1)
        self.assertEqual(validate.await_count, 2)
        self.assertEqual(validate.await_args.args[0], patch_value)
        sent = {s.category for s in provider.generate.await_args.args[0].sources}
        self.assertFalse(
            sent & {"html_prototype", "synthetic_dataset", "test_case_baseline"}
        )
        self.assertIn("requirement_baseline", sent)

    async def test_reuses_diagnosis_only_for_identical_failure(
        self,
    ):
        candidate = project()
        request = initial_request(build_evidence())
        failed = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(candidate.files),
                "executor_sha256": "executor-fingerprint",
                "log": (
                    "app.py:3: invalid source\n"
                    'AIAE_STEP_RESULT={"exit_code":1,"latency_ms":10}'
                ),
            }
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            BuildDiagnosis(
                category="application",
                explanation="Invalid source.",
                evidence="The check reported app.py:3.",
                affected_paths=["app.py"],
            ),
            "diagnosis",
        )
        with TemporaryDirectory() as directory:

            async def assess(result):
                return await diagnose_failure(
                    provider,
                    request,
                    candidate,
                    result,
                    verification(),
                    cache_root=Path(directory),
                )

            first = await assess(failed)
            retry = failed.model_copy(
                update={
                    "attempt": 2,
                    "latency_ms": 30,
                    "log": failed.log.replace('"latency_ms":10', '"latency_ms":20'),
                }
            )
            self.assertEqual(await assess(retry), first)
            self.assertEqual(provider.generate.await_count, 1)
            await assess(
                retry.model_copy(update={"log": "app.py:4: different failure"})
            )
            self.assertEqual(provider.generate.await_count, 2)
            await assess(retry.model_copy(update={"executor_sha256": "new-runtime"}))
            self.assertEqual(provider.generate.await_count, 3)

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
        self.assertTrue(issubclass(sent.response_schema, DiagnosedRepair))
        self.assertIn("DiagnosedRepair", sent.system_instruction)
        self.assertNotIn("Return only BuildDiagnosis", sent.system_instruction)
        self.assertNotIn("return only ProjectRepair", sent.system_instruction)
        self.assertNotIn(verification().files[0].content, sent.messages[-1].text)

    async def test_confirmed_playwright_selector_defect_routes_to_qa_repair(self):
        suite = verification()
        name = suite.cases[0].test_name
        selector = "text=verify, text=check email"
        suite.files[
            0
        ].content = f"def {name}(page):\n    page.wait_for_selector({selector!r})\n"
        result = check(passed=False)
        result.failed_test_names = [name]
        result.log = f'Playwright TimeoutError: waiting for locator("{selector}")'
        provider = SimpleNamespace(generate=AsyncMock())
        diagnosis = await diagnose_failure(
            provider, initial_request(build_evidence()), project(), result, suite
        )
        self.assertEqual(diagnosis.category, "verification")
        self.assertEqual(
            diagnosis.affected_paths, [f"verification/{suite.files[0].path}"]
        )
        provider.generate.assert_not_awaited()

    async def test_diagnosis_sees_the_reviewed_reason_for_the_executed_fixture(self):
        suite = verification()
        result = check(passed=False, names=[suite.cases[0].test_name])
        result.verification_sha256 = files_hash(suite.files)
        change = VerificationRevision(
            previous_sha256="previous",
            revised_sha256=result.verification_sha256,
            changed_paths=[suite.files[0].path],
            explanation="Verify that the receipt belongs to the selected record.",
        )
        diagnosis = BuildDiagnosis(
            category="application",
            explanation="Wrong receipt",
            evidence="The result belongs to another record.",
            affected_paths=["app.py"],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=diagnosis))
        )
        for sha, expected in [(result.verification_sha256, True), ("obsolete", False)]:
            change.revised_sha256 = sha
            await diagnose_failure(
                provider,
                initial_request(build_evidence()),
                project(),
                result,
                suite,
                verification_revision=change,
            )
            sent = provider.generate.call_args.args[0]
            self.assertEqual(
                any(change.explanation in m.text for m in sent.messages), expected
            )

    async def test_source_gate_diagnosis_repairs_once_then_reexecutes_real_gate(self):
        before, after = profiled_project(500), profiled_project()
        provider = ProfiledBuildProvider(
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
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "review",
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
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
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
        self.assertTrue(any(issubclass(schema, DiagnosedRepair) for schema in schemas))
        self.assertNotIn(ProjectRepair, schemas)

    async def test_saved_source_invalid_under_current_rules_is_repaired_before_checks(
        self,
    ):
        after = profiled_project()
        before = after.model_copy(deep=True)
        before.files[
            0
        ].content += '\nimport os\nmodel = os.getenv("VERTEX_MODEL", "retired")\n'
        provider = ProfiledBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(project_repair(before, after), "repair"),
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
        drafting = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "_recover_build_attempt",
                return_value=(
                    Path(directory) / ("a" * 64 + ".json"),
                    BuildCheckpoint(
                        workspace_key=uuid4().hex, phase="checks", project=before
                    ),
                    "b" * 64,
                ),
            ),
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=False,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        runner.assert_awaited_once()
        self.assertEqual(runner.await_args.args[0].files[0], after.files[0])

    async def test_timed_out_coding_turn_checks_saved_candidate(self):
        await self._check_saved_candidate(TimeoutError("Coding timed out."))

    async def test_stall_without_rejected_edits_checks_saved_candidate(self):
        await self._check_saved_candidate(CodingStalled("No new check outcomes."))

    async def _check_saved_candidate(self, error):
        candidate = profiled_project()
        provider = ProfiledBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "q",
                ),
            ]
        )

        async def save_and_stop(*args, **_kwargs):
            retain_source = args[-1]
            retain_source(candidate, None)
            raise error

        drafting = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "code_with_tools", AsyncMock(side_effect=save_and_stop)
            ) as coder,
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        coder.assert_awaited_once()
        runner.assert_awaited_once()
        self.assertEqual(runner.await_args.args[0].files[0], candidate.files[0])
        self.assertEqual(result.output.status, "checks_passed")

    async def test_stalled_repair_falls_back_to_anchored_edit_and_real_checks(self):
        await self._check_stalled_repair(saved_edit=False)

    async def test_stalled_repair_checks_an_unexecuted_saved_edit_first(self):
        await self._check_stalled_repair(saved_edit=True)

    async def test_truncated_repair_rechecks_anchored_changes_to_diagnosed_files(self):
        await self._check_stalled_repair(saved_edit=False, truncated=True)

    async def test_repeated_repair_rechecks_anchored_changes_to_diagnosed_files(self):
        await self._check_stalled_repair(saved_edit=False, repeated=True)

    def test_large_repairs_use_paged_source_but_host_assets_do_not_count(self):
        from core.v1.services.build.drafting import _review_patch_fits
        from core.v1.services.build.schemas import ProjectFile

        source = project()
        source.files.append(ProjectFile(path="prototype.html", content="x" * 300_000))
        self.assertTrue(_review_patch_fits(source))
        source.files.append(ProjectFile(path="other.py", content="x" * 300_000))
        self.assertFalse(_review_patch_fits(source))

    def test_review_patch_requires_current_passing_check_and_open_evidence(self):
        from core.v1.services.build.drafting import (
            _pending_review,
            _review_patch_feedback,
        )

        source, suite = project(), verification()
        checked = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
            }
        )
        outcome = reviewed_outcome()
        review = BuildReview(
            attempt=checked.attempt,
            project_sha256=checked.project_sha256,
            assessment=CodeReviewAssessment(
                summary="Reload fails",
                verdict="needs_attention",
                outcome_checks=[
                    outcome,
                    outcome.model_copy(
                        update={
                            "outcome_id": "TASK-001-OUT-002",
                            "status": "missing",
                            "path": None,
                            "quote": None,
                            "rationale": "No direct entry point.",
                        }
                    ),
                ],
            ),
        )
        state = BuildCheckpoint(
            workspace_key=uuid4().hex,
            phase="coding",
            project=source,
            checks=[checked],
            reviews=[review],
            feedback=review.assessment.model_dump_json(),
        )
        self.assertEqual(_pending_review(state, suite, None), review)
        message = _review_patch_feedback(review)
        self.assertIn("TASK-001-OUT-002", message)
        self.assertNotIn(outcome.outcome_id, message)
        for changes in (
            {"requires_fresh_check": True},
            {"project": project(500)},
            {"feedback": "another repair"},
            {"checks": [checked.model_copy(update={"attempt": 2})]},
            {"checks": [checked.model_copy(update={"exit_code": 1})]},
        ):
            self.assertIsNone(
                _pending_review(state.model_copy(update=changes), suite, None)
            )
        suite.files[0].content += "# changed"
        self.assertIsNone(_pending_review(state, suite, None))

    async def test_review_patch_checks_changed_source_and_requests_fresh_review(self):
        await self._check_stalled_repair(saved_edit=False, review=True)

    async def test_repeated_repair_rechecks_current_code_review_findings(self):
        await self._check_stalled_repair(saved_edit=False, repeated=True, review=True)

    async def _check_stalled_repair(
        self, *, saved_edit, truncated=False, repeated=False, review=False
    ):
        before, after = profiled_project(500), profiled_project()
        results = iter([check(passed=review), check()])

        async def execute(project, *args, **kwargs):
            return next(results).model_copy(
                update={
                    "project_sha256": files_hash(project.files),
                    "verification_sha256": files_hash(args[0].files),
                }
            )

        turns = 0

        async def code(*args, **kwargs):
            nonlocal turns
            turns += 1
            if turns == 1:
                return before
            if saved_edit:
                args[-1](after, None)
            raise CodingStalled("Inspections stalled.")

        class RecordingProvider(ProfiledBuildProvider):
            async def generate(self, request):
                if (truncated or repeated) and request.response_schema is ProjectRepair:
                    self.requests.append(request)
                    if truncated:
                        raise ProviderUnavailableError("provider_output_truncated")
                    return _agent_result(ProjectRepair(), "same unmodified source")
                return await super().generate(request)

        patch_value = project_repair(before, after)
        blocked_review = _agent_result(
            CodeReviewAssessment(
                summary="The entry route returns an error.",
                verdict="needs_attention",
                outcome_checks=[
                    reviewed_outcome().model_copy(
                        update={"status": "missing", "path": None, "quote": None}
                    )
                ],
                findings=[
                    dict(
                        severity="high",
                        path=before.files[0].path,
                        evidence="The entry route returns 500.",
                        recommendation="Return the approved successful response.",
                    )
                ],
            ),
            "blocked review",
        )
        provider = RecordingProvider(
            [
                _agent_result(verification(), "qa"),
                *([blocked_review] if review else []),
                *(
                    []
                    if saved_edit
                    else [
                        _agent_result(
                            DiagnosedSourceEdits(edits=patch_value.edits)
                            if truncated or repeated
                            else patch_value,
                            "repair",
                        )
                    ]
                ),
                _agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "q",
                ),
            ]
        )
        drafting = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "code_with_tools",
                AsyncMock(side_effect=code),
            ),
            patch(
                drafting + "DockerBuildRunner.check",
                AsyncMock(side_effect=execute),
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        self.assertEqual(result.output.status, "checks_passed")
        if review:
            self.assertEqual(
                turns, 1, "Repair a checked finding before reopening the coding loop"
            )
            self.assertEqual(runner.await_count, 2)
            self.assertNotEqual(
                runner.await_args_list[0].args[0].files, runner.await_args.args[0].files
            )
            self.assertEqual(len(result.output.reviews), 2)
        if truncated or repeated:
            repairs = [
                r
                for r in provider.requests
                if r.response_schema in {ProjectRepair, DiagnosedSourceEdits}
            ]
            self.assertEqual(
                [r.response_schema for r in repairs],
                [ProjectRepair] * (2 if repeated else 1) + [DiagnosedSourceEdits],
            )
            for request in repairs:
                scope = "Implement all approved tasks within the current"
                self.assertIn(scope, request.system_instruction)
                self.assertFalse(
                    any(scope in message.text for message in request.messages)
                )
            file_payload = json.loads(
                repairs[-1].messages[-1].text.split("diagnosis:\n", 1)[1]
            )
            self.assertEqual(file_payload, [before.files[0].model_dump()])
            self.assertEqual(
                runner.await_args.args[0].files[1:],
                runner.await_args_list[0].args[0].files[1:],
            )
            self.assertEqual(result.output.verification.files, verification().files)
        self.assertEqual(
            [call.args[0].files[0] for call in runner.await_args_list],
            [before.files[0], after.files[0]],
        )

    def test_passing_revision_reuse_requires_exact_checked_scope_and_bytes(self):
        profile = build_test_profile()
        source, suite = profiled_project(), verification()
        previous_check = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "runtime_sha256": profile_hash(profile),
                "executor_sha256": "fixture-executor",
                "executed_test_ids": ["TC-001"],
            }
        )
        previous = SimpleNamespace(
            status="checks_passed", project=source, checks=[previous_check]
        )
        path = "core.v1.services.build.drafting.executor_identity"
        with patch(path, return_value="fixture-executor"):
            args = (previous, suite, profile, previous_check.image_id)
            self.assertIs(
                _reusable_build_check(*args, {"TC-001"}, passing_revision=True),
                previous_check,
            )
            self.assertIsNone(
                _reusable_build_check(
                    *args, {"TC-001", "TC-002"}, passing_revision=True
                )
            )
            suite.files[0].content += "\n# Changed verification"
            self.assertIsNone(
                _reusable_build_check(*args, {"TC-001"}, passing_revision=True)
            )

    def test_source_repair_cannot_cycle_back_to_failed_bytes(self):
        before = gate_failure().model_copy(
            update={
                "runtime_sha256": "runtime",
                "executor_sha256": "executor",
                "project_sha256": "first-source",
            }
        )
        current = before.model_copy(update={"project_sha256": "second-source"})
        history = [before, current]
        with self.assertRaisesRegex(ValueError, "restores the exact source"):
            reject_repeated_source_failure("first-source", current, history)
        reject_repeated_source_failure("third-source", current, history)
        reject_repeated_source_failure(
            "first-source",
            current.model_copy(update={"image_id": "new-image"}),
            history,
        )
        before.timed_out = True
        reject_repeated_source_failure("first-source", current, history)

    def test_failed_source_gate_reuse_requires_same_planned_scope(self):
        profile = build_test_profile()
        source, suite = profiled_project(), verification()
        failed = check(passed=False).model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "runtime_sha256": profile_hash(profile),
                "executor_sha256": "fixture-executor",
                "tests_run": 0,
                "test_reports": {},
                "executed_test_ids": [],
                "log": 'AIAE_STEP_RESULT={"stage":"typecheck","exit_code":1}',
            }
        )
        prior = SimpleNamespace(
            status="checks_failed",
            project=source,
            checks=[failed],
            task_execution=SimpleNamespace(active_test_ids=["TC-001"]),
            diagnoses=[SimpleNamespace(category="application")],
        )
        with patch(
            "core.v1.services.build.drafting.executor_identity",
            return_value="fixture-executor",
        ):
            args = (prior, suite, profile, failed.image_id)
            self.assertIs(_reusable_build_check(*args, {"TC-001"}), failed)
            self.assertIsNone(_reusable_build_check(*args, {"TC-002"}))
            failed.tests_run = 5
            failed.errors = 6
            failed.log = "FastAPIError: Invalid args for response field"
            self.assertIs(_reusable_build_check(*args, {"TC-001"}), failed)
            self.assertIsNone(_reusable_build_check(*args, {"TC-002"}))
            failed.timed_out = True
            self.assertIsNone(_reusable_build_check(*args, {"TC-001"}))

    def test_fastapi_response_union_is_caught_without_starting_the_application(self):
        source = (
            "from fastapi.responses import FileResponse, JSONResponse\n"
            "@app.get('/example')\n"
            "def example() -> FileResponse | JSONResponse:\n"
            "    return JSONResponse({})\n"
        )
        path = "backend/application.py"
        self.assertIn("response_model=None", _fastapi_response_unions(path, source)[0])
        self.assertFalse(
            _fastapi_response_unions(
                path, source.replace("'/example'", "'/example', response_model=None")
            )
        )

    def test_failed_build_review_retries_only_its_exact_checked_source(self):
        prior_check = check()
        assessment = CodeReviewAssessment(
            summary="Restrict the isolated endpoint to test runs.",
            verdict="needs_attention",
        )
        review = BuildReview(
            attempt=prior_check.attempt,
            project_sha256=prior_check.project_sha256,
            assessment=assessment,
        )
        previous = SimpleNamespace(status="checks_failed", reviews=[review])
        feedback = _review_retry_feedback(previous, prior_check)
        self.assertIn(assessment.summary, feedback)
        self.assertEqual(_review_retry_feedback(previous, None), "")
        self.assertEqual(
            _review_retry_feedback(
                previous, prior_check.model_copy(update={"attempt": review.attempt + 1})
            ),
            "",
        )
        review.project_sha256 = "different-source"
        self.assertEqual(_review_retry_feedback(previous, prior_check), "")

    async def test_recovered_fixture_must_pass_current_review_before_coding(self):
        baseline = verification()
        revised = baseline.model_copy(deep=True)
        revised.files[0].content += "\n# Independently repaired setup"
        recovered = BuildCheckpoint(
            workspace_key=uuid4().hex, project=profiled_project(), verification=revised
        )
        prefix = "core.v1.services.build.drafting."
        rejected = ValueError("Retain the required negative outcome")
        with (
            TemporaryDirectory() as directory,
            patch(prefix + "image_identity", AsyncMock(return_value="sha256:fixed")),
            patch(
                prefix + "_prepare_verification", AsyncMock(return_value=(baseline, []))
            ),
            patch(
                prefix + "_recover_build_attempt",
                return_value=(Path(directory) / "state", recovered, "b" * 64),
            ),
            patch(
                prefix + "check_verification", AsyncMock(side_effect=rejected)
            ) as review,
            patch(prefix + "code_with_tools", AsyncMock()) as coder,
            patch(prefix + "DockerBuildRunner.check", AsyncMock()) as runner,
        ):
            with self.assertRaisesRegex(
                ValueError, "Retain the required negative outcome"
            ):
                await draft_build(
                    ProfiledBuildProvider([]),
                    build_evidence(),
                    BuildConfig(
                        _env_file=None,
                        AIAE_BUILD_ROOT=Path(directory),
                        AIAE_BUILD_PROFILES=[build_test_profile()],
                        AIAE_BUILD_AGENT_ENABLED=True,
                    ),
                )
            self.assertIs(review.await_args.args[2], recovered.verification)
            coder.assert_not_awaited()
            runner.assert_not_awaited()
            self.assertIsNone(recovered.verification_policy_sha256)

    async def test_changed_review_starts_from_failed_draft_and_requalifies_it(self):
        evidence = replace(
            build_evidence(),
            review_messages=(
                AIMessage(
                    role="user",
                    text="Correct the test setup, preserving the application.",
                ),
            ),
        )
        plan, _ = source_contract(evidence)
        task = plan.plan.tasks[0]
        profile = build_test_profile()
        delivered = reuse_approved_preview(profiled_project(500), evidence)
        saved = reuse_approved_preview(profiled_project(), evidence)
        suite = verification()
        prior = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=delivered,
            verification=suite,
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
            runtime=profile,
        )
        fixture = suite.model_copy(deep=True)
        fixture.files[0].content += "\n# Retain the reviewed setup.\n"
        decision = ReadinessDecision(
            decision_id="DEC-001",
            disposition="deferred",
            rationale="The approved scope placed this control on hold.",
        )
        prior_readiness = ReadinessAssessment(decisions=[decision])
        current_readiness = ReadinessAssessment(
            decisions=[
                decision.model_copy(
                    update={"rationale": "The control remains on hold."}
                )
            ]
        )
        failed = prior.model_copy(
            update={
                "status": "checks_failed",
                "project": saved,
                "verification": fixture,
                "verification_policy_sha256": "old-feedback-policy",
                "readiness_assessment": prior_readiness,
            }
        )
        seed_id = str(uuid4())
        scope = TaskBuildScope(
            task,
            (task.task_id,),
            previous=prior,
            revision_fingerprint="updated",
            revision_seed=(seed_id, failed),
        )
        prefix = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as temp,
            patch(
                prefix + "assess_readiness", AsyncMock(return_value=current_readiness)
            ),
            patch(prefix + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                prefix + "_prepare_verification", AsyncMock(return_value=(fixture, []))
            ) as prepare,
            patch(prefix + "code_with_tools", AsyncMock(return_value=saved)) as coder,
            patch(
                prefix + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as native,
            patch(
                prefix + "_review_build_attempt", AsyncMock(return_value=True)
            ) as reviewer,
        ):
            result = await draft_build(
                ProfiledBuildProvider([]),
                evidence,
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_ROOT=Path(temp),
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
                task_scope=scope,
            )
        self.assertEqual(prepare.await_args.args[3].verification, fixture)
        self.assertIsNone(prepare.await_args.args[3].verification_policy_sha256)
        coder.assert_not_awaited()
        native.assert_awaited_once()
        self.assertEqual(result.output.project.files, saved.files)
        self.assertEqual(result.output.verification.files, fixture.files)
        reviewer.assert_awaited_once()
        self.assertEqual(reviewer.await_args.args[5], evidence.review_messages)
        self.assertEqual(
            result.output.task_execution.revision_seed_artifact_id, seed_id
        )
        self.assertEqual(result.output.status, "checks_passed")

    async def test_finished_source_revision_cannot_pass_on_original_frozen_product(
        self,
    ):
        note = "Correct the route response."
        evidence = replace(
            build_evidence(), review_messages=(AIMessage(role="user", text=note),)
        )
        plan, _ = source_contract(evidence)
        task = plan.plan.tasks[0]
        profile = build_test_profile()
        before = reuse_approved_preview(profiled_project(500), evidence)
        after = reuse_approved_preview(profiled_project(), evidence)
        previous = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=before,
            verification=verification(),
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
            runtime=profile,
        )
        guard = RequestedSourceChange(files_hash(before.files), note)
        prefix = "core.v1.services.build.drafting."
        for label, original, change, patch_result in [
            ("unmodified product", before, guard, project_repair(before, after)),
            ("fixture work only", before, None, None),
            ("sibling already corrected product", after, guard, None),
            (
                "metadata-only product repair",
                before,
                guard,
                ProjectRepair(limitations=["recorded note"]),
            ),
        ]:
            with self.subTest(case=label), TemporaryDirectory() as temp:
                old = previous.model_copy(update={"project": original})
                scope = TaskBuildScope(
                    task,
                    tuple(t.task_id for t in plan.plan.tasks),
                    previous=old,
                    revision_fingerprint="review",
                    requested_source_change=change,
                )
                provider = ProfiledBuildProvider(
                    [_agent_result(patch_result, "p")] * 3 if patch_result else []
                )
                with (
                    patch(
                        prefix + "image_identity", AsyncMock(return_value="sha256:test")
                    ),
                    patch(
                        prefix + "_prepare_verification",
                        AsyncMock(return_value=(old.verification, [])),
                    ),
                    patch(prefix + "code_with_tools", AsyncMock(return_value=original)),
                    patch(
                        prefix + "DockerBuildRunner.check",
                        AsyncMock(return_value=check()),
                    ) as runner,
                    patch(
                        prefix + "_review_build_attempt", AsyncMock(return_value=True)
                    ) as reviewer,
                ):
                    job = draft_build(
                        provider,
                        evidence,
                        BuildConfig(
                            _env_file=None,
                            AIAE_BUILD_PROFILES=[profile],
                            AIAE_BUILD_AGENT_ENABLED=True,
                            AIAE_BUILD_ROOT=Path(temp),
                            AIAE_BUILD_VERIFICATION_PROBES=0,
                        ),
                        task_scope=scope,
                    )
                    if label == "metadata-only product repair":
                        with self.assertRaisesRegex(
                            BuildChecksFailedError, "still open"
                        ):
                            await job
                        runner.assert_not_awaited()
                        reviewer.assert_not_awaited()
                    else:
                        result = await job
                        self.assertEqual(result.output.status, "checks_passed")
                        self.assertEqual(
                            result.output.project.files,
                            after.files if patch_result else original.files,
                        )
                        reviewer.assert_awaited_once()
                    patches = [
                        r
                        for r in provider.requests
                        if r.response_schema is ProjectRepair
                    ]
                    self.assertEqual(bool(patches), patch_result is not None)
                    if patches:
                        self.assertIn(note, patches[0].messages[-1].text)

    async def test_unchanged_stalled_revision_repairs_source_before_rechecking(self):
        evidence = replace(
            build_evidence(),
            review_messages=(
                AIMessage(role="user", text="Correct the route response."),
            ),
        )
        profile = build_test_profile()
        before, after = profiled_project(500), profiled_project()
        previous = BuildBundle(
            prompt_version="unit",
            inputs=input_manifest(evidence),
            status="checks_passed",
            project=before,
            verification=verification(),
            checks=[check()],
            model_calls=0,
            latency_ms=0,
            workspace_key=uuid4().hex,
            runtime=profile,
        )
        drafting = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "previous_build", return_value=previous),
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "_prepare_verification",
                AsyncMock(return_value=(previous.verification, [])),
            ),
            patch(
                drafting + "code_with_tools",
                AsyncMock(side_effect=CodingStalled("Repeated inspection")),
            ),
            patch(drafting + "repair_project", AsyncMock(return_value=after)) as repair,
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as runner,
            patch(drafting + "_review_build_attempt", AsyncMock(return_value=True)),
        ):
            await draft_build(
                ProfiledBuildProvider([]),
                evidence,
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        repair.assert_awaited_once()
        runner.assert_awaited_once()
        self.assertEqual(runner.await_args.args[0].files[0], after.files[0])

    async def test_stalled_edit_recovery_repairs_incomplete_source_then_tests_it(self):
        before, after = profiled_project(500), profiled_project()
        before.tasks[0].paths = ["absent.py"]
        stale = CodingTurn(
            decision="continue",
            rationale="Apply an obsolete anchor",
            patch=ProjectRepair(
                edits=[dict(path="app.py", old_text="stale source", new_text="fix")]
            ),
        )
        repair = project_repair(before, after).model_copy(update={"tasks": after.tasks})
        provider = ProfiledBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(
                    CodingTurn(
                        decision="continue",
                        rationale="Carry forward source",
                        draft=before,
                    ),
                    "draft",
                ),
                *[_agent_result(stale, "stale") for _ in range(5)],
                _agent_result(repair, "targeted repair"),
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
        drafting = "core.v1.services.build.drafting."
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[build_test_profile()],
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
            )
        runner.assert_awaited_once()
        self.assertEqual(runner.await_args.args[0].files[0], after.files[0])
        self.assertEqual(result.output.status, "checks_passed")
        request = next(
            r for r in provider.requests if r.response_schema is ProjectRepair
        )
        self.assertIn("Anchor occurs 0 times", request.messages[-1].text)
        self.assertIn("snapshot-bound line_edits", request.messages[-1].text)
        self.assertIn("source paths do not match", request.messages[-1].text)

    async def test_rejected_edits_recover_before_first_independent_check(self):
        before, after = profiled_project(500), profiled_project()
        source = before.files[0]
        profile = build_test_profile()
        commands = [
            index
            for index, command in enumerate(profile.commands)
            if command.stage not in {"setup", "install", "acceptance"}
        ]
        stale = CodingTurn(
            decision="continue",
            rationale="Try an obsolete source anchor",
            patch=ProjectRepair(
                edits=[
                    {
                        "path": source.path,
                        "old_text": "obsolete anchor",
                        "new_text": "x = 1",
                    }
                ]
            ),
        )
        provider = ProfiledBuildProvider(
            [
                _agent_result(verification(), "qa"),
                _agent_result(
                    CodingTurn(
                        decision="continue", rationale="Draft source", draft=before
                    ),
                    "draft",
                ),
                *[_agent_result(stale, "stale edit") for _ in range(2)],
                _agent_result(stale, "invalid recovery edit"),
                *[
                    _agent_result(
                        CodingTurn(
                            decision="continue",
                            rationale="Locate the correct source for the repair",
                            reads=[
                                SourceRead(
                                    path=source.path, start_line=4, line_count=1
                                ),
                            ],
                            searches=[SourceSearch(text=label)],
                        ),
                        "read",
                    )
                    for label in (
                        "route",
                        "response",
                        "status",
                        "error",
                        "500",
                        "def",
                        "return",
                    )
                ],
                _agent_result(
                    CodingTurn(
                        decision="finish",
                        rationale="Edit exact current line and check",
                        line_edits=[
                            SourceLineEdit(
                                path=source.path,
                                sha256=sha256(source.content.encode()).hexdigest(),
                                start_line=4,
                                end_line=4,
                                replacement=after.files[0].content.splitlines()[3],
                            ),
                        ],
                        commands=commands,
                    ),
                    "recovery",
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

        async def developer_checks(candidate, indices, _timeout):
            self.assertEqual(candidate.files[0], after.files[0])
            return {
                "source_sha256": files_hash(candidate.files),
                "exit_code": 0,
                "commands": [{"index": index, "exit_code": 0} for index in indices],
            }

        drafting = "core.v1.services.build.drafting."
        progress = []
        with (
            TemporaryDirectory() as directory,
            patch(drafting + "image_identity", AsyncMock(return_value="sha256:test")),
            patch(
                drafting + "CodingWorkspace.execute",
                AsyncMock(side_effect=developer_checks),
            ) as execute,
            patch(
                drafting + "DockerBuildRunner.check", AsyncMock(return_value=check())
            ) as runner,
        ):
            result = await draft_build(
                provider,
                build_evidence(),
                BuildConfig(
                    _env_file=None,
                    AIAE_BUILD_PROFILES=[profile],
                    AIAE_BUILD_AGENT_ENABLED=True,
                    AIAE_BUILD_ROOT=Path(directory),
                    AIAE_BUILD_VERIFICATION_PROBES=0,
                ),
                progress.append,
            )
        execute.assert_awaited_once()
        runner.assert_awaited_once()
        self.assertEqual(runner.await_args.args[0].files[0], after.files[0])
        self.assertEqual(result.output.status, "checks_passed")
        self.assertIn(
            "Recovering the edit against the saved files before testing",
            [item["message"] for item in progress],
        )
        recovery_requests = [
            r
            for r in provider.requests
            if "The previous coding window stopped" in r.system_instruction
        ]
        self.assertEqual(len(recovery_requests), 9)
        self.assertIn("Anchor occurs 0 times", recovery_requests[0].messages[-2].text)
        self.assertIn(
            "snapshot-bound line_edits", recovery_requests[1].messages[-1].text
        )
