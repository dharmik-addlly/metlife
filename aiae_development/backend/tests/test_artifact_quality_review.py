"""Material defects block candidates before business approval."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    ReviewFinding,
    review_artifact,
)
from core.v1.services.agents.runtime.schemas import GroundedChatOutput
from tests.agent_stream_results import requirements_result


class QualityReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_baseline_receives_one_complete_review(self):
        candidate = requirements_result(uuid4()).output
        request = AIRequest(
            "Generate", (), (), type(candidate), "test", "v1", None, "low"
        )
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Fixture",
                    candidate_location="REQ-001",
                    status="covered",
                    explanation="Grounded behavior",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            clear, "fake", "test", 1, 1, 1, "a" * 64
        )
        approved = AISource(
            uuid4(),
            "approved",
            "requirement_baseline",
            "text/plain",
            "Current approved outcome",
        )
        old = AISource(
            uuid4(),
            "old",
            "prior_html_prototype",
            "application/json",
            "obsolete broken implementation",
        )
        request = replace(request, sources=(approved, old))
        await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 1)
        sent = provider.generate.call_args.args[0]
        self.assertNotIn(
            "prior_html_prototype", {source.category for source in sent.sources}
        )
        contract = next(
            source for source in sent.sources if source.category == "candidate_contract"
        )
        self.assertIn(type(candidate).__name__, contract.content)
        self.assertIn(
            "requirement_baseline", {source.category for source in sent.sources}
        )
        await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 2)
        changed = candidate.model_copy(deep=True)
        changed.requirements[0].description += " Changed behavior."
        await review_artifact(provider, request, changed)
        self.assertEqual(provider.generate.call_count, 3)

    async def test_story_conflict_blocks_even_when_baseline_review_passes(self):
        candidate = requirements_result(uuid4()).output
        request = AIRequest(
            "Generate stories", (), (), type(candidate), "test", "v1", None, "low"
        )
        conflict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Permission remains unknown",
                    candidate_location="REQ-001",
                    status="covered",
                    explanation="The capability is present",
                )
            ],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="REQ-001 boundary",
                    issue="Executes without approved policy",
                    evidence="Permission remains unknown",
                    correction="Keep approval pending",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            conflict, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 1)
        sent = provider.generate.call_args.args[0]
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v11")
        self.assertIn("Decisions and behavioral correctness", sent.system_instruction)
        self.assertIn('"requirement_id"', sent.sources[-1].content)
        self.assertEqual(set(caught.exception.item_reviews), {"REQ-001"})

    async def test_scoped_repair_receives_only_its_own_review_evidence(self):
        candidate = requirements_result(uuid4()).output
        second = candidate.requirements[0].model_copy(
            update={"requirement_id": "REQ-002"}
        )
        candidate.requirements.append(second)
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="First source",
                    candidate_location="REQ-001",
                    status="missing",
                    explanation="First gap",
                ),
                dict(
                    evidence="Second source",
                    candidate_location="REQ-002",
                    status="missing",
                    explanation="Second gap",
                ),
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        request = AIRequest(
            "Generate", (), (), type(candidate), "test", "v1", None, "low"
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        scoped = caught.exception.item_reviews
        self.assertEqual(set(scoped), {"REQ-001", "REQ-002"})
        self.assertEqual(
            [check.evidence for check in scoped["REQ-001"].coverage], ["First source"]
        )
        self.assertEqual(
            [finding.issue for finding in scoped["REQ-002"].findings], ["Second gap"]
        )

    async def test_review_sees_exact_evidence_candidate_and_blocks_material_defect(
        self,
    ):
        source = AISource(
            uuid4(),
            "policy.md",
            "context_package",
            "text/plain",
            "Consent meaning is unknown.",
        )
        request = AIRequest(
            "Do not choose an unknown policy.",
            (AIMessage("user", "Generate"),),
            (source,),
            GroundedChatOutput,
            "test",
            "v1",
            None,
            "low",
        )
        candidate = GroundedChatOutput(
            answer="False means permission.", evidence_basis="documents"
        )
        review = ArtifactQualityReview(
            decision_checks=[],
            coverage=[
                dict(
                    evidence="Consent meaning is unknown.",
                    candidate_location="answer",
                    status="conflict",
                    explanation="The candidate chooses a value.",
                )
            ],
            findings=[
                ReviewFinding(
                    location="answer",
                    issue="Invented consent interpretation",
                    evidence="Consent meaning is unknown.",
                    correction="Leave the interpretation open.",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        self.assertIn("Leave the interpretation open", caught.exception.detail)
        review_request = provider.generate.call_args.args[0]
        self.assertEqual(review_request.sources[0], source)
        self.assertEqual(
            review_request.sources[-1].content, candidate.model_dump_json()
        )

    async def test_no_material_finding_returns_without_changing_candidate(self):
        request = AIRequest(
            "Generate", (), (), GroundedChatOutput, "test", "v1", None, "low"
        )
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                decision_checks=[],
                coverage=[
                    dict(
                        evidence="Fixture evidence",
                        candidate_location="fixture",
                        status="covered",
                        explanation="Fixture covers its evidence",
                    )
                ],
                findings=[],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )
        await review_artifact(provider, request, candidate)
        self.assertEqual(candidate.answer, "Unknown")

    async def test_minor_or_low_confidence_findings_are_advisory(self):
        request = AIRequest(
            "Generate", (), (), GroundedChatOutput, "test", "v1", None, "low"
        )
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Fixture",
                        candidate_location="answer",
                        status="covered",
                        explanation="Correctly preserves uncertainty",
                    )
                ],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        location="answer",
                        issue="Wording could be clearer",
                        evidence="No correctness defect",
                        correction="Use plainer wording",
                        severity="minor",
                        confidence="high",
                    ),
                    ReviewFinding(
                        location="answer",
                        issue="Possible hidden issue",
                        evidence="Ambiguous signal",
                        correction="Review manually",
                        severity="material",
                        confidence="low",
                    ),
                ],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )

        await review_artifact(provider, request, candidate)

    async def test_focus_is_a_reviewer_instruction(self):
        request = AIRequest(
            "Generate", (), (), GroundedChatOutput, "test", "v1", None, "low"
        )
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Fixture",
                        candidate_location="answer",
                        status="covered",
                        explanation="Checked",
                    )
                ],
                decision_checks=[],
                findings=[],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )

        await review_artifact(
            provider, request, candidate, focus="Inspect each contact decision record"
        )

        sent = provider.generate.call_args.args[0]
        self.assertIn("Inspect each contact decision record", sent.system_instruction)
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v11-focused")
