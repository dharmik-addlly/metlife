"""Reject correction closure without complete, current-source evidence."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.build.correction_review import (
    CorrectionCheck,
    CorrectionCriteria,
    CorrectionCriterion,
    CorrectionEvidence,
    CorrectiveReview,
    correction_criteria,
    reconcile_corrections,
)
from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import TaskBuildExecution
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class CorrectionReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_launch_comment_cannot_promote_pending_tests_to_corrections(self):
        request = initial_request(build_evidence())
        baseline = next(
            s for s in request.sources if s.category == "test_case_baseline"
        )
        metadata = TaskBuildExecution(
            task_id="TASK-001",
            title="First task",
            requirement_ids=["REQ-001"],
            completed_task_ids=[],
            active_test_ids=["TC-001"],
            pending_test_ids=["TC-002"],
        )
        request = replace(
            request,
            sources=tuple(
                replace(s, content=s.content + "\n## TC-002\nPending workflow.")
                if s is baseline
                else s
                for s in request.sources
            )
            + (
                replace(
                    baseline,
                    artifact_id=uuid4(),
                    category="build_task_scope",
                    content=metadata.model_dump_json(),
                ),
            ),
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(
                    CodeReviewAssessment(
                        summary="Reviewed",
                        verdict="ready",
                        findings=[],
                        outcome_checks=[reviewed_outcome()],
                    ),
                    "scope-review",
                )
            )
        )
        with patch(
            "core.v1.services.build.correction_review.correction_criteria", AsyncMock()
        ) as corrections:
            _, ready = await review_candidate(
                provider,
                request,
                project(),
                check(),
                verification(),
                review_messages=(AIMessage(role="user", text="Build all features."),),
            )
        corrections.assert_not_awaited()
        self.assertTrue(ready)
        sent = provider.generate.call_args.args[0]
        self.assertIn("Build all features.", [m.text for m in sent.messages])
        self.assertNotIn(
            "Pending workflow.",
            next(s.content for s in sent.sources if s.category == "test_case_baseline"),
        )

    def test_display_indentation_anchors_to_actual_consecutive_source_lines(self):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Fix",
                    obligation="Fix behavior",
                )
            ]
        )
        actual = candidate.files[0].content.splitlines()[2:4]
        citation = CorrectionEvidence(
            path="app.py", quote="\n".join(line.strip() for line in actual)
        )
        assessment = CorrectiveReview(
            summary="Source reviewed",
            verdict="ready",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="resolved",
                    rationale="Actual code",
                    evidence=[citation],
                )
            ],
        )
        reconcile_corrections(assessment, criteria, candidate)
        self.assertEqual(citation.quote, "\n".join(actual))
        citation.quote = "\n".join(reversed(actual))
        with self.assertRaisesRegex(ValueError, "exact current source"):
            reconcile_corrections(assessment, criteria, candidate)

    async def test_correction_review_withholds_passing_counts_and_unrelated_context(
        self,
    ):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Portable setup",
                    obligation="Commands must run from the checkout",
                )
            ]
        )
        assessment = CorrectiveReview(
            summary="Needs correction",
            verdict="needs_attention",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="open",
                    rationale="Inspect setup",
                    evidence=[
                        CorrectionEvidence(
                            path="README.md",
                            quote=candidate.files[2].content[:30],
                        )
                    ],
                )
            ],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=_agent_result(assessment, "correction-review")
            )
        )
        result = check()
        result.log = "UNRELATED_PASS_HALO"
        with patch(
            "core.v1.services.build.correction_review.correction_criteria",
            AsyncMock(return_value=criteria),
        ):
            _, ready = await review_candidate(
                provider,
                initial_request(build_evidence()),
                candidate,
                result,
                verification(),
                review_messages=(AIMessage(role="user", text="Portable setup"),),
            )
        self.assertFalse(ready)
        request = provider.generate.call_args.args[0]
        self.assertNotIn("UNRELATED_PASS_HALO", str(request.messages))
        self.assertTrue(
            all(
                s.category
                in {"requirement_baseline", "build_task_scope", "html_prototype"}
                for s in request.sources
            )
        )
        self.assertIn("counterexamples", request.messages[0].text)

    async def test_ready_revision_requires_separate_correction_and_outcome_checks(self):
        candidate = project()
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Fix the behavior",
                    obligation="Fix the behavior",
                )
            ]
        )
        correction = CorrectiveReview(
            summary="Correction checked",
            verdict="ready",
            correction_checks=[
                CorrectionCheck(
                    criterion_id="COR-001",
                    status="resolved",
                    rationale="Verified current source",
                    evidence=[CorrectionEvidence(path="app.py", line_start=1)],
                )
            ],
        )
        outcomes = CodeReviewAssessment(
            summary="Outcomes checked",
            verdict="ready",
            outcome_checks=[reviewed_outcome()],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    _agent_result(correction, "correction-review"),
                    _agent_result(outcomes, "outcome-review"),
                ]
            )
        )
        with patch(
            "core.v1.services.build.correction_review.correction_criteria",
            AsyncMock(return_value=criteria),
        ):
            review, ready = await review_candidate(
                provider,
                initial_request(build_evidence()),
                candidate,
                check(),
                verification(),
                review_messages=(AIMessage(role="user", text="Fix the behavior"),),
            )
        self.assertTrue(ready)
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in requests],
            [CorrectiveReview, CodeReviewAssessment],
        )
        self.assertEqual(review.assessment.outcome_checks, [reviewed_outcome()])
        self.assertEqual(
            review.correction_checks[0]["evidence"][0]["quote"],
            candidate.files[0].content.splitlines()[0].strip(),
        )

    async def test_catalog_binds_json_escaped_feedback_to_original_literal_bytes(self):
        detail = 'POST returned {"price":1.0} for a boolean input'
        feedback = (AIMessage(role="user", text=json.dumps({"detail": detail})),)
        value = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote=detail,
                    obligation="Reject a boolean price before persistence",
                )
            ]
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=value))
        )
        with TemporaryDirectory() as directory:
            result = await correction_criteria(
                provider,
                initial_request(build_evidence()),
                feedback,
                root=Path(directory),
            )
        self.assertIn(result.criteria[0].feedback_quote, feedback[0].text)
        self.assertEqual(result.criteria[0].feedback_quote, json.dumps(detail)[1:-1])

    async def test_catalog_rejects_invented_feedback_and_caches_exact_obligations(self):
        valid = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Keep routes thin",
                    obligation="Move data operations to the service boundary",
                )
            ]
        )
        invalid = valid.model_copy(deep=True)
        invalid.criteria[0].feedback_quote = "Invented obligation"
        provider = SimpleNamespace(
            generate=AsyncMock(
                side_effect=[
                    SimpleNamespace(output=invalid),
                    SimpleNamespace(output=valid),
                ]
            )
        )
        request = initial_request(build_evidence())
        feedback = (AIMessage(role="user", text="Keep routes thin"),)
        with TemporaryDirectory() as directory:
            for _ in range(2):
                value = await correction_criteria(
                    provider,
                    request,
                    feedback,
                    root=Path(directory),
                )
                self.assertEqual(value, valid)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIn("COR-001", provider.generate.call_args.args[0].messages[-1].text)
        self.assertEqual(
            provider.generate.call_args.args[0].max_output_tokens,
            request.max_output_tokens,
        )
        self.assertFalse(provider.generate.call_args.args[0].sources)
        self.assertNotIn(
            project().model_dump_json(),
            provider.generate.call_args.args[0].messages[0].text,
        )

    async def test_missing_or_fabricated_source_evidence_cannot_close_a_correction(
        self,
    ):
        candidate = project()
        file = candidate.files[0]
        criteria = CorrectionCriteria(
            criteria=[
                CorrectionCriterion(
                    criterion_id="COR-001",
                    feedback_quote="Correction",
                    obligation="Fix behavior",
                )
            ]
        )
        assessment = CorrectiveReview(
            summary="Reviewed candidate", verdict="ready", correction_checks=[]
        )
        with self.assertRaisesRegex(ValueError, "every exact correction"):
            reconcile_corrections(assessment, criteria, candidate)
        check = CorrectionCheck(
            criterion_id="COR-001",
            status="resolved",
            rationale="Fixed in source",
            evidence=[CorrectionEvidence(path=file.path, quote="invented source")],
        )
        assessment.correction_checks = [check]
        with self.assertRaisesRegex(ValueError, "exact current source"):
            reconcile_corrections(assessment, criteria, candidate)
        check.evidence[0].quote = file.content[:60]
        self.assertEqual(
            reconcile_corrections(assessment, criteria, candidate).verdict, "ready"
        )
        check.status = "open"
        check.rationale = "A required correction still needs implementation"
        outcome = reconcile_corrections(assessment, criteria, candidate)
        self.assertEqual(outcome.verdict, "needs_attention")
        self.assertEqual(outcome.findings[0].severity, "medium")
