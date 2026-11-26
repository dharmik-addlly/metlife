"""A reviewed replacement can retract an unsupported earlier claim."""

import unittest
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.understanding_service import UnderstandingService
from tests.agent_stream_results import _package_result, _understanding_result


class ReviewReplacementTests(unittest.IsolatedAsyncioTestCase):
    async def test_understanding_uses_reviewed_replacement_without_old_claims(self):
        initial = _understanding_result("Unapproved default is required")
        reviewed = _understanding_result("The default requires a decision")
        with (
            patch.object(UnderstandingService, "_provider_request"),
            patch.object(
                UnderstandingService,
                "_request_markdown",
                new=AsyncMock(side_effect=[(initial, "draft"), (reviewed, "reviewed")]),
            ),
            patch.object(
                UnderstandingService, "_render_markdown", return_value="reviewed"
            ),
        ):
            result, _ = await UnderstandingService._generate_markdown(
                None, None, None, (), ()
            )
        self.assertEqual(result.output, reviewed.output)
        self.assertNotIn(
            "Unapproved default is required", result.output.model_dump_json()
        )

    async def test_context_uses_reviewed_replacement_without_old_claims(self):
        initial = _package_result("review")
        reviewed = _package_result("review")
        initial.output.sections[0].statements[0].text = "Unapproved default is required"
        reviewed.output.sections[0].statements[
            0
        ].text = "The default requires a decision"
        request = AIRequest(
            system_instruction="Review source facts",
            messages=(),
            sources=(),
            response_schema=ContextPackageOutput,
            model="test",
            prompt_version="test",
            max_output_tokens=None,
            thinking_level="low",
        )
        finding = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="The default requires a decision",
                        candidate_location="Goal",
                        status="conflict",
                        explanation="The draft makes the default mandatory",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        with (
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                new=AsyncMock(side_effect=[finding, reviewed]),
            ),
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(
                ContextPackageService,
                "_request_markdown",
                new=AsyncMock(return_value=(initial, "draft")),
            ),
            patch(
                "core.v1.services.context.context_package_service.revise_package",
                new=AsyncMock(return_value=reviewed),
            ),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="reviewed"
            ),
        ):
            result, _ = await ContextPackageService._generate_markdown(
                None, None, None, None, ()
            )
        self.assertEqual(result.output, reviewed.output)
        self.assertNotIn(
            "Unapproved default is required", result.output.model_dump_json()
        )

    async def test_context_repairs_a_focused_coverage_finding(self):
        candidate = _package_result("review")
        repaired = _package_result("review")
        repaired.output.sections[0].statements[0].text = "Retention remains undecided"
        request = AIRequest(
            system_instruction="Review source facts",
            messages=(),
            sources=(),
            response_schema=ContextPackageOutput,
            model="test",
            prompt_version="test",
            max_output_tokens=None,
            thinking_level="low",
        )
        finding = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="The source leaves retention undecided",
                        candidate_location="Open items",
                        status="missing",
                        explanation="Retention decision omitted",
                    )
                ],
                decision_checks=[],
                findings=[],
            )
        )
        review = AsyncMock(side_effect=[finding, repaired])
        targeted = AsyncMock(return_value=repaired)
        generation = AsyncMock(
            side_effect=[
                (candidate, "draft"),
                (repaired, "fixed"),
            ]
        )
        with (
            patch.object(
                ContextPackageService, "_provider_request", return_value=request
            ),
            patch.object(ContextPackageService, "_request_markdown", new=generation),
            patch(
                "core.v1.services.context.context_package_service.revise_package",
                new=targeted,
            ),
            patch.object(
                ContextPackageService, "_render_markdown", return_value="fixed"
            ),
            patch(
                "core.v1.services.context.context_package_service.review_artifact",
                new=review,
            ),
        ):
            result, _ = await ContextPackageService._generate_markdown(
                None, None, None, None, ()
            )
        self.assertEqual(result.output, repaired.output)
        self.assertIn("retention", targeted.call_args.args[3])
        self.assertEqual(review.await_count, 2)

    def test_generated_context_can_exceed_chat_message_length(self):
        from types import SimpleNamespace
        from uuid import uuid4

        from core.v1.services.agents.runtime.contracts import AISource

        source_id = uuid4()
        source = AISource(
            source_id, "rules.md", "general_document", "text/plain", "Evidence"
        )
        context = SimpleNamespace(sources=(source,))
        understanding = SimpleNamespace(artifact=SimpleNamespace(id=uuid4()))
        result = _package_result("long")
        for section in result.output.sections:
            for statement in section.statements:
                statement.source_references = [str(source_id)]
        text = "A material supported requirement. " * 500
        result.output.sections[0].statements[0].text = text
        markdown = ContextPackageService._render_markdown(
            result, context, understanding, ()
        )
        self.assertGreater(len(markdown), 10_000)
        self.assertIn(text.strip(), markdown)
