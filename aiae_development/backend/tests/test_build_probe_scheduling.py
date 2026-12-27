"""Keep fault tests bound to the exact checked candidate during a repair."""

import asyncio
import json
import unittest
from types import SimpleNamespace

from config.v1.build_config import RUNTIME_PROFILES_DIR
from core.v1.services.build.checkpoint import BuildCheckpoint
from core.v1.services.build.drafting import (
    _can_overlap_probe,
    _probe_suite,
    _review_with_probe,
)
from core.v1.services.build.native_contract import profile_hash
from core.v1.services.build.schemas import BuildCheck, BuildReview
from core.v1.services.build.validation import executor_identity, files_hash
from model.api.v1.build_runtime import BuildRuntimeProfile
from model.api.v1.code_change import CodeReviewFinding
from tests.test_build import project, reviewed_outcome, verification


class ProbeSchedulingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        profile = BuildRuntimeProfile.model_validate(
            json.loads((RUNTIME_PROFILES_DIR / "react-fastapi.json").read_text())[0]
        )
        self.runner = SimpleNamespace(profile=profile, image_id="pinned")
        self.suite = verification()
        candidate = project()
        self.check = BuildCheck(
            attempt=2,
            project_sha256=files_hash(candidate.files),
            verification_sha256=files_hash(self.suite.files),
            image_id=self.runner.image_id,
            runtime_id=profile.id,
            runtime_sha256=profile_hash(profile),
            executor_sha256=executor_identity(),
            acceptance_boundary="isolated_http",
            executed_test_ids=["TC-001"],
            test_reports={"acceptance/one.xml": '<testcase name="test_home"/>'},
            exit_code=0,
            tests_run=1,
            failures=0,
            errors=0,
            skipped=0,
            timed_out=False,
            log="",
            latency_ms=1,
        )
        self.source = BuildReview(
            attempt=-1,
            project_sha256=self.check.project_sha256,
            evidence_sha256="b" * 64,
            assessment=dict(
                verdict="ready", summary="Checked", outcome_checks=[reviewed_outcome()]
            ),
        )
        self.state = BuildCheckpoint(
            workspace_key="a" * 32,
            project=candidate,
            verification=self.suite,
            checks=[self.check],
            reviews=[
                BuildReview(
                    attempt=1,
                    project_sha256="older",
                    assessment=dict(verdict="needs_attention", summary="Repair"),
                )
            ],
        )

    def test_prefer_current_owner_without_losing_deferred_or_replayed_cases(self):
        original = self.suite.cases[0]
        inherited = original.model_copy(
            update={"test_id": "TC-002", "requirement_ids": ["REQ-002"]}
        )
        later = original.model_copy(
            update={"test_id": "TC-003", "requirement_ids": ["REQ-001"]}
        )
        self.suite.cases = [original, inherited, later]
        task = SimpleNamespace(
            requirement_ids=original.requirement_ids,
            test_ids=[original.test_id, inherited.test_id],
        )
        scope = SimpleNamespace(task=task, previous=None)
        preferred = _probe_suite(self.suite, scope)
        self.assertEqual(preferred.cases, [original])
        self.assertEqual(preferred.files, self.suite.files)
        self.assertEqual(self.suite.cases, [original, inherited, later])
        scope.previous = SimpleNamespace(status="checks_failed")
        self.assertEqual(_probe_suite(self.suite, scope).cases, [original, inherited])
        scope.previous = None
        task.requirement_ids = ["REQ-003"]
        self.assertEqual(_probe_suite(self.suite, scope).cases, [original, inherited])
        self.assertIs(_probe_suite(self.suite, None), self.suite)

    def allowed(self):
        return _can_overlap_probe(
            self.state, self.runner, self.suite, {"TC-001"}, self.source
        )

    def test_fresh_clean_review_allows_repaired_candidate_only(self):
        self.assertTrue(self.allowed())
        self.state.reviews[0].attempt = self.check.attempt
        self.assertFalse(self.allowed())
        self.state.reviews[0].attempt = 1
        self.source = None
        self.assertFalse(self.allowed())
        self.state.reviews.clear()
        self.assertTrue(self.allowed())

    def test_stale_or_incomplete_native_evidence_defers_probe(self):
        for key, value in (
            ("project_sha256", "old"),
            ("verification_sha256", "old"),
            ("executor_sha256", "old"),
            ("image_id", "old"),
            ("runtime_sha256", "old"),
            ("runtime_id", "other"),
            ("executed_test_ids", ["TC-002"]),
            ("test_reports", {}),
            ("exit_code", 1),
            ("timed_out", True),
            ("skipped", 1),
        ):
            with self.subTest(key=key):
                self.state.checks = [self.check.model_copy(update={key: value})]
                self.assertFalse(self.allowed())
        self.state.checks = [self.check]
        self.state.verification = verification("changed")
        self.assertFalse(self.allowed())

    def test_negative_or_stale_source_review_never_starts_a_probe(self):
        original = self.source
        for key, value in (
            ("project_sha256", "other"),
            ("attempt", 2),
            ("evidence_sha256", None),
        ):
            with self.subTest(key=key):
                self.source = original.model_copy(update={key: value})
                self.assertFalse(self.allowed())
        self.source = original
        self.source.assessment.findings.append(
            CodeReviewFinding(
                severity="medium", path="app.py", evidence="gap", recommendation="fix"
            )
        )
        self.assertFalse(self.allowed())
        self.source.assessment.findings.clear()
        self.source.assessment.outcome_checks[0].status = "missing"
        self.assertFalse(self.allowed())
        self.source.assessment.outcome_checks.clear()
        self.assertFalse(self.allowed())
        self.source.assessment.outcome_checks.append(reviewed_outcome())
        self.source.assessment.verdict = "needs_attention"
        self.state.reviews.clear()
        self.assertFalse(self.allowed())

    async def test_cancelling_review_waits_for_running_probe_cleanup(self):
        started = asyncio.Event()
        drained = asyncio.Event()

        async def probe():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                drained.set()

        async def review():
            await asyncio.Event().wait()

        async with asyncio.timeout(2):
            task = asyncio.create_task(
                _review_with_probe(
                    review, probe if self.allowed() else None, lambda *_: self.fail()
                )
            )
            await started.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(drained.is_set())
