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
    _retain_source_findings,
    _review_build_attempt,
    _run_build_checks,
)
from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.outcome_review import open_repair_outcomes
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
    def test_failed_execution_preserves_only_current_negative_early_review(self):
        state, _, ready = self.reviewed_run()
        opened = state.reviews.pop().model_copy(update={"attempt": -1})
        state.reviews.clear()
        state.checks[-1] = state.checks[-1].model_copy(update={"exit_code": 1})
        for ignored in (
            None,
            ready.model_copy(update={"attempt": -1}),
            opened.model_copy(update={"project_sha256": "different"}),
            opened.model_copy(update={"attempt": 1}),
        ):
            _retain_source_findings(state, ignored)
            self.assertEqual(state.reviews, [])
        _retain_source_findings(state, opened)
        _retain_source_findings(state, opened)
        self.assertEqual(state.reviews, [opened])
        self.assertTrue(open_repair_outcomes(tuple(state.reviews), state.project))

    async def test_ready_review_cannot_omit_an_unresolved_repair(self):
        state, runner, ready = self.reviewed_run()
        opened = state.reviews[-1]
        state.project.files[0].content += "\n# unrelated\n"
        receipt = state.checks[-1].model_copy(
            update={
                "attempt": 13,
                "project_sha256": files_hash(state.project.files),
            }
        )
        repair_id = next(iter(open_repair_outcomes((opened,), state.project)))
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(ready.assessment, "omitted"),
            _agent_result(
                CodeReviewAssessment(
                    summary="The earlier finding is still open",
                    verdict="needs_attention",
                    outcome_checks=[
                        dict(
                            outcome_id=repair_id,
                            status="missing",
                            path="app.py",
                            rationale="The error path is still unchecked",
                        )
                    ],
                ),
                "open",
            ),
        ]
        review, approved = await review_candidate(
            provider,
            initial_request(build_evidence()),
            state.project,
            receipt,
            state.verification,
            runner.profile,
            repair_reviews=(opened,),
        )
        self.assertFalse(approved)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertTrue(
            any(f.evidence.startswith(repair_id) for f in review.assessment.findings)
        )
        self.assertIn(
            "Unchecked response",
            "\n".join(
                m.text for m in provider.generate.await_args_list[0].args[0].messages
            ),
        )

    async def test_repair_resolution_uses_the_existing_review_call(self):
        state, runner, ready = self.reviewed_run()
        opened = state.reviews[-1]
        repair_id = next(iter(open_repair_outcomes((opened,), state.project)))
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ready.assessment.model_copy(
                update={
                    "outcome_checks": [
                        reviewed_outcome(),
                        reviewed_outcome().model_copy(update={"outcome_id": repair_id}),
                    ]
                }
            ),
            "resolved",
        )
        review, approved = await review_candidate(
            provider,
            initial_request(build_evidence()),
            state.project,
            state.checks[-1],
            state.verification,
            runner.profile,
            repair_reviews=(opened,),
        )
        self.assertTrue(approved)
        self.assertEqual(provider.generate.await_count, 1)
        self.assertEqual(open_repair_outcomes((opened, review), state.project), {})

    def test_open_repairs_survive_partial_review_and_allow_indirect_fixes(self):
        state, _, _ = self.reviewed_run()
        opened = state.reviews[-1]
        first = opened.assessment.findings[0]
        second = first.model_copy(update={"evidence": "Second independent defect"})
        opened = opened.model_copy(
            update={
                "assessment": opened.assessment.model_copy(
                    update={"findings": [first, second]},
                )
            }
        )
        catalog = open_repair_outcomes((opened,), state.project)
        self.assertEqual(len(catalog), 2)
        first_id = next(iter(catalog))
        resolved = reviewed_outcome().model_copy(update={"outcome_id": first_id})
        partial = opened.model_copy(
            update={
                "assessment": CodeReviewAssessment(
                    summary="One fix checked",
                    verdict="needs_attention",
                    outcome_checks=[resolved],
                )
            }
        )
        remaining = open_repair_outcomes((opened, partial), state.project)
        self.assertEqual(set(remaining), set(catalog) - {first_id})
        stale = partial.model_copy(
            update={
                "assessment": partial.assessment.model_copy(
                    update={
                        "outcome_checks": [resolved.model_copy(update={"quote": None})]
                    },
                )
            }
        )
        self.assertEqual(len(open_repair_outcomes((opened, stale), state.project)), 2)
        contradictory = partial.model_copy(
            update={
                "assessment": partial.assessment.model_copy(
                    update={
                        "findings": [
                            first.model_copy(
                                update={
                                    "evidence": f"{first_id}: Still open",
                                }
                            )
                        ]
                    },
                )
            }
        )
        self.assertEqual(
            len(open_repair_outcomes((opened, contradictory), state.project)), 2
        )
        changed = state.project.model_copy(deep=True)
        changed.files[0].content += "\n# Later repair\n"
        self.assertEqual(len(open_repair_outcomes((opened, partial), changed)), 2)
        state.project.files[0].path = "moved.py"
        moved = open_repair_outcomes((opened,), state.project)
        self.assertEqual(next(iter(moved.values()))["paths"], ["moved.py"])

    async def test_changed_source_keeps_open_findings_for_the_next_review(self):
        state, runner, ready = self.reviewed_run()
        opened = state.reviews[-1]
        state.project.files[0].content += "\n# An unrelated edit\n"
        state.checks.append(
            state.checks[-1].model_copy(
                update={
                    "attempt": 13,
                    "project_sha256": files_hash(state.project.files),
                }
            )
        )
        with (
            TemporaryDirectory() as temp,
            patch(
                "core.v1.services.build.drafting.review_candidate",
                new_callable=AsyncMock,
                return_value=(ready, True),
            ) as review,
        ):
            await _review_build_attempt(
                None,
                initial_request(build_evidence()),
                state,
                state.verification,
                runner.profile,
                (),
                Path(temp),
                lambda: None,
            )
        self.assertIsNone(review.await_args.kwargs["prior_assessment"])
        self.assertIn(opened, review.await_args.kwargs.get("repair_reviews", ()))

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
                opened.assessment,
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
            repair_id = next(iter(open_repair_outcomes((opened,), state.project)))
            resolved = reviewed_outcome().model_copy(update={"outcome_id": repair_id})
            provider.generate.return_value = _agent_result(
                ready.assessment.model_copy(
                    update={
                        "outcome_checks": [reviewed_outcome(), resolved],
                    }
                ),
                "ready",
            )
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
                self.assertEqual(fresh.checks, [])
                self.assertEqual(len(fresh.reviews), 1)
                advisory = fresh.reviews[0]
                self.assertEqual(advisory.attempt, -1)
                self.assertEqual(
                    advisory.assessment.findings, opened.assessment.findings
                )
                self.assertEqual(advisory.assessment.outcome_checks, [])
                self.assertIsNone(advisory.evidence_sha256)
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
            self.assertEqual(len(fresh.reviews), 2)
            self.assertEqual(fresh.reviews[-1], opened)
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
            for key, value in (("attempt", 0), ("evidence_sha256", "old-proof")):
                changed = recovered()
                setattr(changed.reviews[0], key, value)
                self.assertIsNone(eligible(changed))
            changed = recovered()
            changed.reviews[0].assessment.outcome_checks = [reviewed_outcome()]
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
