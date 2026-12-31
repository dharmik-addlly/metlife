"""Retain actionable review failures without exposing raw provider responses."""

import asyncio
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.structured_response import validation_summary
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.structured_generation import generate_checked
from core.v1.services.lifecycle.execution_service import ExecutionHandle
from core.v1.services.lifecycle.generation_failures import fail_provider, fail_staging
from core.v1.services.prototype.validation import invalid
from core.v1.services.requirements.baseline_contract import (
    StoryDependencyError,
    require_acyclic_story_dependencies,
)
from tests.agent_stream_results import requirements_result
from tests.build_fixture import build_evidence
from tests.test_build import project
from utils.v1.errors import ProviderUnavailableError


class GenerationFailureTests(unittest.IsolatedAsyncioTestCase):
    def test_browser_failure_reports_only_screen_or_step_coordinates(self):
        for detail, summary in (
            (
                "Check the failed actions in their actual demo role and record "
                "context. Provide usable controls, matching sample data, and "
                "visible results. SCR-002 to SCR-002 — PRIVATE_FAILURE",
                "Prototype navigation failed from SCR-002 to SCR-002.",
            ),
            (
                "Business interaction failed. Check 9: PRIVATE_TITLE, "
                "step 12 (click at PRIVATE_SELECTOR): PRIVATE_FAILURE",
                "Prototype browser check 9 failed at step 12 (click).",
            ),
            ("PRIVATE_FAILURE", "The prototype did not pass browser verification."),
        ):
            with self.subTest(summary=summary):
                with self.assertRaises(ProviderUnavailableError) as caught:
                    invalid(detail, browser_check=True)
                self.assertEqual(validation_summary(caught.exception), summary)
                self.assertEqual(caught.exception.detail, detail)

    async def test_cancelled_failure_record_does_not_outlive_its_session(self):
        entered, release = asyncio.Event(), asyncio.Event()
        session = AsyncMock()

        async def writing(*args):
            entered.set()
            await release.wait()

        session.execute.side_effect = writing
        task = asyncio.create_task(fail_staging(session, SimpleNamespace(id=uuid4())))
        try:
            await asyncio.wait_for(entered.wait(), 2)
            for _ in range(2):
                task.cancel()
                await asyncio.sleep(0)
                self.assertFalse(task.done())
        finally:
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await task
        session.commit.assert_awaited_once()

    def test_evidence_pause_exposes_only_consistent_requirement_coordinates(self):
        finding = SimpleNamespace(
            item_key="REQ-005",
            issue="PRIVATE_ISSUE",
            location="/requirements/4/implementation_details/3/detail",
        )
        error = ProviderUnavailableError("provider_invalid_response")
        error.review = SimpleNamespace(findings=[finding])
        self.assertIn("REQ-005 (implementation details)", validation_summary(error))
        self.assertNotIn("PRIVATE_ISSUE", validation_summary(error))
        finding.item_key = "REQ-999"
        self.assertNotIn("REQ-", validation_summary(error))
        finding.location = "/requirements/998/PRIVATE_ISSUE"
        self.assertNotIn("PRIVATE_ISSUE", validation_summary(error))

    async def test_story_failure_keeps_specific_message_and_hides_writer_feedback(self):
        story = requirements_result(uuid4()).output.requirements[0]
        for target, reason in (
            (story.requirement_id, "depend on each other in a loop"),
            ("REQ-999", "missing or repeated prerequisite IDs"),
        ):
            with self.subTest(target=target):
                story.dependencies = [target]
                with self.assertRaises(StoryDependencyError) as caught:
                    require_acyclic_story_dependencies([story])
                error = caught.exception
                error.detail = "PRIVATE_WRITER_PROMPT"
                with (
                    patch(
                        "core.v1.services.lifecycle.generation_failures.ExecutionService.fail",
                        new_callable=AsyncMock,
                    ) as save,
                    self.assertRaises(StoryDependencyError),
                ):
                    await fail_provider(object(), object(), error)
                summary = save.await_args.kwargs["result_summary"]
                self.assertIn(reason, error.message)
                self.assertEqual(json.loads(summary)["message"], error.message)
                self.assertNotIn("PRIVATE_WRITER_PROMPT", summary)

    async def test_nested_review_failure_retains_finding_and_correction(self):
        review = ArtifactQualityReview.model_validate(
            {
                "coverage": [
                    {
                        "evidence": "TC-031 pending operations",
                        "candidate_location": "test_pending_operations.py",
                        "status": "covered",
                        "explanation": "The test exercises a pending save.",
                    }
                ],
                "decision_checks": [],
                "findings": [
                    {
                        "item_key": "TC-031",
                        "location": "test_pending_operations.py",
                        "issue": "Loading feedback is not asserted while saving.",
                        "correction": "Assert that loading feedback is visible.",
                        "evidence": "PRIVATE_CANDIDATE_SOURCE",
                        "severity": "material",
                        "confidence": "high",
                    }
                ],
            }
        )
        failure = QualityReviewError(review)
        request = replace(
            initial_request(build_evidence()), response_schema=type(project())
        )

        def reject(_candidate):
            raise failure

        for attempts, expected_calls in ((1, 1), (3, 2)):
            with self.subTest(attempts=attempts):
                provider = SimpleNamespace(
                    generate=AsyncMock(return_value=SimpleNamespace(output=project()))
                )
                with self.assertRaises(QualityReviewError) as terminal:
                    await generate_checked(
                        provider, request, reject, max_attempts=attempts
                    )
                self.assertIs(terminal.exception, failure)
                self.assertEqual(provider.generate.await_count, expected_calls)
        group = ExceptionGroup("parallel tests", [ExceptionGroup("batch", [failure])])
        # A caller may attach local validation feedback to the exception detail.
        # Recording findings must use the structured review in either case.
        failure.detail = (
            "Integrity: PRIVATE_INTEGRITY_DETAIL\nQuality: " + failure.detail
        )
        handle = ExecutionHandle(uuid4(), uuid4(), "a" * 64)
        with (
            patch(
                "core.v1.services.lifecycle.generation_failures.ExecutionService.fail",
                new_callable=AsyncMock,
            ) as save,
            self.assertRaises(QualityReviewError) as raised,
        ):
            await fail_provider(object(), handle, group)
        self.assertIs(raised.exception, failure)
        saved = save.await_args.kwargs
        self.assertEqual(saved["error_code"], "provider_invalid_response")
        summary = json.loads(saved["result_summary"])
        self.assertEqual(summary["failure_type"], "QualityReviewError")
        finding = summary["review_findings"][0]
        self.assertEqual(finding["item_key"], "TC-031")
        self.assertEqual(finding["location"], "test_pending_operations.py")
        self.assertEqual(
            finding["correction"], "Assert that loading feedback is visible."
        )
        self.assertIn("Retry this step", failure.message)
        self.assertNotIn("TC-031", failure.message)
        self.assertNotIn(finding["issue"], failure.message)
        self.assertNotIn(finding["correction"], failure.message)
        self.assertEqual(str(failure), failure.message)
        self.assertNotIn("PRIVATE_CANDIDATE_SOURCE", saved["result_summary"])
        self.assertNotIn("PRIVATE_INTEGRITY_DETAIL", saved["result_summary"])

    async def test_invalid_reviewer_response_is_distinct_from_a_rejected_candidate(
        self,
    ):
        failure = InvalidReviewResponseError(
            diagnostics={
                "candidate_type": "RequirementsBaselineOutput",
                "attempts": [
                    {
                        "attempt": 3,
                        "issues": [
                            {"code": "candidate_quote_mismatch", "coverage_index": 0}
                        ],
                    }
                ],
            }
        )
        failure.detail = "PRIVATE_PROVIDER_RESPONSE"
        with (
            patch(
                "core.v1.services.lifecycle.generation_failures.ExecutionService.fail",
                new_callable=AsyncMock,
            ) as save,
            self.assertRaises(InvalidReviewResponseError),
        ):
            await fail_provider(object(), object(), failure)
        summary = json.loads(save.await_args.kwargs["result_summary"])
        self.assertEqual(summary["failure_type"], "InvalidReviewResponseError")
        self.assertEqual(summary["review_findings"], [])
        self.assertEqual(summary["review_validation"], failure.diagnostics)
        self.assertIn("AI quality review could not be validated", failure.message)
        self.assertNotIn("PRIVATE_PROVIDER_RESPONSE", str(summary))

    async def test_provider_validation_details_stay_private(self):
        failure = ProviderUnavailableError("provider_invalid_response")
        failure.detail = "PRIVATE_PROVIDER_RESPONSE"
        with (
            patch(
                "core.v1.services.lifecycle.generation_failures.ExecutionService.fail",
                new_callable=AsyncMock,
            ) as save,
            self.assertRaises(ProviderUnavailableError),
        ):
            await fail_provider(object(), object(), failure)
        self.assertEqual(
            save.await_args.kwargs["result_summary"],
            "Generation stopped before a deliverable was saved.",
        )
        self.assertEqual(failure.message, "The AI response could not be validated.")
