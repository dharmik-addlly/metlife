"""Keep unresolved findings when execution policy invalidates review receipts."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from core.v1.services.build.checkpoint import (
    BuildCheckpoint,
    NativeReceiptOrigin,
    recover_checkpoint,
    save_snapshot,
    save_source_reference,
    source_reference_path,
)
from core.v1.services.build.schemas import BuildReview
from core.v1.services.build.validation import files_hash
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class PendingReviewRecoveryTests(unittest.TestCase):
    """Negative observations survive without inheriting approval authority."""

    def saved(self):
        source, suite = project(), verification()
        measured = check().model_copy(
            update={
                "project_sha256": files_hash(source.files),
                "verification_sha256": files_hash(suite.files),
            }
        )
        finding = CodeReviewFinding(
            severity="high",
            path="removed_service.py",
            evidence="Direct decision omitted assignment",
            recommendation="Verify direct and batch decision entry points",
        )
        pending = BuildReview(
            attempt=2,
            project_sha256=measured.project_sha256,
            assessment=CodeReviewAssessment(
                verdict="needs_attention",
                summary="An unresolved permission issue",
                findings=[finding, finding.model_copy(update={"severity": "low"})],
                outcome_checks=[reviewed_outcome()],
            ),
            evidence_sha256="old-evidence",
            visual_sha256="old-visual",
            revision_contract_sha256="old-contract",
            correction_checks=[{"criterion_id": "COR-1", "status": "resolved"}],
            outcome_basis={"TASK-001-OUT-001": "old-basis"},
            reused_outcome_ids=["TASK-001-OUT-001"],
        )
        ready = BuildReview(
            attempt=1,
            project_sha256=measured.project_sha256,
            assessment=CodeReviewAssessment(
                verdict="ready",
                summary="Earlier correction reviewed",
                outcome_checks=[reviewed_outcome()],
            ),
        )
        return BuildCheckpoint(
            workspace_key="a" * 32,
            agent_run_id=uuid4(),
            phase="assessment",
            attempt=2,
            project=source,
            verification=suite,
            checks=[measured],
            reviews=[pending.model_copy(update={"attempt": 0}), ready, pending],
            pending_review_sha256="old-policy",
        )

    def assert_advisory(self, state, original):
        self.assertEqual(state.checks, [])
        self.assertEqual(len(state.reviews), 1)
        advisory = state.reviews[0]
        self.assertEqual(advisory.attempt, -1)
        self.assertEqual(advisory.assessment.verdict, "needs_attention")
        self.assertEqual(
            advisory.assessment.findings, [original.reviews[-1].assessment.findings[0]]
        )
        self.assertEqual(advisory.project_sha256, original.reviews[-1].project_sha256)
        self.assertEqual(advisory.assessment.outcome_checks, [])
        self.assertEqual(advisory.correction_checks, [])
        self.assertEqual(advisory.outcome_basis, {})
        self.assertEqual(advisory.reused_outcome_ids, [])
        for field in ("evidence_sha256", "visual_sha256", "revision_contract_sha256"):
            self.assertIsNone(getattr(advisory, field))
        self.assertIsNone(state.pending_review_sha256)
        self.assertIn("Direct decision omitted assignment", state.feedback)
        self.assertIn("current", state.feedback)

    def test_source_policy_change_keeps_findings_without_proof(self):
        original = self.saved()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            prior = root / "resume" / ("a" * 64 + ".json")
            current = prior.with_name("b" * 64 + ".json")
            reference = source_reference_path(root, {"scope": "approved-input"})
            save_snapshot(prior, original)
            save_source_reference(reference, prior)
            recovered = recover_checkpoint(current, None, reference)
            self.assert_advisory(recovered, original)
            self.assertIsNone(recovered.native_receipt_origin)
            self.assertEqual(recovered.project, original.project)
            self.assertEqual(recovered.phase, "coding")
            self.assertEqual(
                BuildCheckpoint.model_validate_json(prior.read_bytes()), original
            )
            save_snapshot(current, recovered)
            self.assertEqual(recover_checkpoint(current, None, reference), recovered)

    def test_command_reclaim_keeps_only_negative_obligations(self):
        original = self.saved()
        with TemporaryDirectory() as temp:
            root = Path(temp)
            prior = root / "resume" / ("a" * 64 + ".json")
            current = prior.with_name("b" * 64 + ".json")
            reference = source_reference_path(root, {"scope": "command"})
            save_snapshot(prior, original)
            save_source_reference(reference, prior)
            recovered = recover_checkpoint(
                current,
                None,
                reference,
                reviewed_qa=(original.verification, []),
                source_command_id=original.agent_run_id,
            )
            self.assert_advisory(recovered, original)
            self.assertTrue(recovered.requires_fresh_check)
            self.assertIsNone(recovered.native_receipt_origin)
            self.assertEqual(recovered.phase, "checks")

    def test_executor_change_cannot_reuse_previous_approvals(self):
        original = self.saved()
        original.native_receipt_origin = NativeReceiptOrigin(
            checkpoint_name="c" * 64 + ".json",
            sha256="d" * 64,
        )
        with TemporaryDirectory() as temp:
            root = Path(temp)
            prior, current = root / "prior.json", root / "current.json"
            save_snapshot(prior, original)
            recovered = recover_checkpoint(current, prior)
            self.assert_advisory(recovered, original)
            self.assertTrue(recovered.requires_fresh_check)
            self.assertIsNone(recovered.native_receipt_origin)
            self.assertEqual(recovered.workspace_key, original.workspace_key)

    def test_completed_review_does_not_reopen_historical_findings(self):
        original = self.saved()
        original.reviews = original.reviews[:2]
        with TemporaryDirectory() as temp:
            root = Path(temp)
            prior = root / "resume" / ("a" * 64 + ".json")
            current = prior.with_name("b" * 64 + ".json")
            reference = source_reference_path(root, {"scope": "approved-input"})
            save_snapshot(prior, original)
            save_source_reference(reference, prior)
            recovered = recover_checkpoint(current, None, reference)
            self.assertEqual(recovered.reviews, [])
            self.assertEqual(recovered.checks, [])
            self.assertIsNone(recovered.native_receipt_origin)
