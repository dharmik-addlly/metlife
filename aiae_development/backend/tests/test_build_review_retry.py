"""Keep an actual passing execution scoped to its candidate and open assessment."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
)
from core.v1.services.build.drafting import (
    _can_reuse_reviewed_execution,
    _prior_native_check,
    _review_build_attempt,
    _run_build_checks,
)
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildReview
from core.v1.services.build.validation import files_hash
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.build_runtime_fixture import build_test_profile, profiled_project
from tests.test_build import reviewed_outcome, verification
from tests.test_build_resilience import check


class BuildReviewRetryTests(unittest.IsolatedAsyncioTestCase):
    def reviewed_run(self):
        source, suite, profile = (
            profiled_project(),
            verification(),
            build_test_profile(),
        )
        receipt = check().model_copy(
            update={
                "attempt": 12,
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
                "runtime_sha256": profile_hash(profile),
                "executed_test_ids": ["TC-001"],
                "executor_sha256": "executor",
                "test_reports": {
                    "acceptance/result.xml": (
                        '<testsuite><testcase name="test_home"/></testsuite>'
                    )
                },
            }
        )
        ready = BuildReview(
            attempt=12,
            project_sha256=receipt.project_sha256,
            assessment=CodeReviewAssessment(
                summary="Ready", verdict="ready", outcome_checks=[reviewed_outcome()]
            ),
        )
        opened = ready.model_copy(
            update={
                "assessment": CodeReviewAssessment(
                    verdict="needs_attention",
                    summary="Check the documented error path",
                    findings=[
                        dict(
                            path="app.py",
                            severity="medium",
                            evidence="Unchecked response",
                            recommendation="Verify the failure",
                        )
                    ],
                )
            }
        )
        state = BuildCheckpoint(
            workspace_key=uuid4().hex,
            project=source,
            verification=suite,
            checks=[receipt],
            reviews=[ready, opened],
        )
        runner = SimpleNamespace(
            profile=profile,
            image_id=receipt.image_id,
            visual_review=True,
            check=AsyncMock(),
        )
        return state, runner, ready

    async def test_noop_retry_reuses_execution_and_reassesses_open_review(self):
        state, runner, ready = self.reviewed_run()
        receipt, suite, opened, profile = (
            state.checks[-1],
            state.verification,
            state.reviews[-1],
            runner.profile,
        )
        with (
            TemporaryDirectory() as temp,
            patch(
                "core.v1.services.build.drafting.executor_identity",
                return_value="executor",
            ),
        ):
            work = Path(temp)
            save_snapshot(work / "check-12.json", receipt)
            save_snapshot(work / "review-12.json", opened)
            await _run_build_checks(state, runner, suite, work, None, lambda *_: None)
            runner.check.assert_not_awaited()
            self.assertEqual(state.checks, [receipt])
            provider = AsyncMock()
            provider.generate.return_value = _agent_result(
                opened.assessment.model_copy(
                    update={"outcome_checks": [reviewed_outcome()]}
                ),
                "open",
            )
            self.assertFalse(
                await _review_build_attempt(
                    provider,
                    initial_request(build_evidence()),
                    state,
                    suite,
                    profile,
                    (),
                    work,
                    lambda: None,
                )
            )
            self.assertIn(
                "Unchecked response",
                "\n".join(m.text for m in provider.generate.call_args.args[0].messages),
            )
            self.assertEqual(
                BuildReview.model_validate_json((work / "review-12.json").read_text()),
                opened,
            )
            self.assertTrue((work / "review-12-assessment-3.json").is_file())
            self.assertEqual(state.reviews[-1].assessment.verdict, "needs_attention")
            self.assertFalse((work / "attempt-13").exists())

            args = (state, runner, suite, work, None)
            for attr, value in {
                "project_sha256": "other",
                "verification_sha256": "other",
                "executed_test_ids": [],
                "runtime_sha256": "other",
                "executor_sha256": None,
                "image_id": "other",
                "exit_code": 1,
                "purpose": "negative_control",
                "test_reports": {},
            }.items():
                with self.subTest(field=attr):
                    state.checks = [receipt.model_copy(update={attr: value})]
                    self.assertFalse(_can_reuse_reviewed_execution(*args))
            state.checks = [receipt]
            self.assertFalse(
                _can_reuse_reviewed_execution(state, runner, suite, work, {"TC-002"})
            )
            state.requires_fresh_check = True
            self.assertFalse(_can_reuse_reviewed_execution(*args))
            state.requires_fresh_check = False
            alternate_suite = suite.model_copy(deep=True)
            alternate_suite.cases[0].test_name = "test_different_behavior"
            self.assertFalse(
                _can_reuse_reviewed_execution(
                    state, runner, alternate_suite, work, None
                )
            )
            provider.generate.return_value = _agent_result(ready.assessment, "ready")
            self.assertTrue(
                await _review_build_attempt(
                    provider,
                    initial_request(build_evidence()),
                    state,
                    suite,
                    profile,
                    (),
                    work,
                    lambda: None,
                )
            )
            self.assertEqual(provider.generate.await_count, 2)
            state.reviews.append(opened)
            (work / "check-12.json").write_text("{}")
            self.assertFalse(_can_reuse_reviewed_execution(*args))

    async def test_recovered_source_can_reuse_only_its_pinned_raw_receipt(self):
        old, runner, _ = self.reviewed_run()
        old.verification_policy_sha256 = "review-policy"
        old.pending_review_sha256 = "older-review-input"
        suite, receipt, opened = old.verification, old.checks[-1], old.reviews[-1]
        with (
            TemporaryDirectory() as tmp,
            patch(
                "core.v1.services.build.drafting.executor_identity",
                return_value="executor",
            ),
        ):
            root = Path(tmp)
            prior = root / "resume" / ("a" * 64 + ".json")
            current = prior.with_name("b" * 64 + ".json")
            reference = root / "source-resume" / ("c" * 64 + ".json")
            original = root / old.workspace_key
            save_snapshot(prior, old)
            save_snapshot(original / "check-12.json", receipt)
            save_source_reference(reference, prior)

            def recovered():
                fresh = recover_checkpoint(
                    current, None, reference, reviewed_qa=(suite, [])
                )
                self.assertNotEqual(fresh.workspace_key, old.workspace_key)
                self.assertEqual((fresh.checks, fresh.reviews), ([], []))
                fresh.verification = suite
                fresh.verification_policy_sha256 = old.verification_policy_sha256
                return fresh

            fresh = recovered()
            workspace = root / fresh.workspace_key
            await _run_build_checks(
                fresh, runner, suite, workspace, {"TC-001"}, lambda *_: None
            )
            runner.check.assert_not_awaited()
            self.assertEqual(fresh.checks, [receipt])
            self.assertEqual(
                (workspace / "check-12.json").read_bytes(),
                (original / "check-12.json").read_bytes(),
            )
            self.assertEqual(fresh.reviews, [opened])
            self.assertIsNone(fresh.native_receipt_origin)
            with patch(
                "core.v1.services.build.drafting.review_candidate",
                new_callable=AsyncMock,
                return_value=(opened, False),
            ) as assess:
                self.assertFalse(
                    await _review_build_attempt(
                        None,
                        initial_request(build_evidence()),
                        fresh,
                        suite,
                        runner.profile,
                        (),
                        workspace,
                        lambda: None,
                    )
                )
            self.assertEqual(assess.await_args.kwargs["prior_assessment"], opened)

            def eligible(current_state):
                return _prior_native_check(
                    current_state,
                    runner,
                    suite,
                    root / current_state.workspace_key,
                    {"TC-001"},
                )

            for key, value in (
                ("requires_fresh_check", True),
                ("verification_policy_sha256", "different"),
            ):
                changed = recovered()
                setattr(changed, key, value)
                self.assertIsNone(eligible(changed))
            changed = recovered()
            changed.project.files[0].content += "\n# changed source"
            self.assertIsNone(eligible(changed))
            changed = recovered()
            prior.write_text(prior.read_text() + "\n")
            self.assertIsNone(eligible(changed))
            save_snapshot(prior, old)
            (original / "check-12.json").unlink()
            self.assertIsNone(eligible(changed))
