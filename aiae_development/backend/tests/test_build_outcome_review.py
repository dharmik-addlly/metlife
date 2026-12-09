"""Review approval requires complete and correctly anchored source evidence."""

import unittest
from unittest.mock import AsyncMock

from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.runtime_selection import initial_request
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class BuildOutcomeReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_ready_and_wrong_path_cannot_pass_but_only_review_retries(self):
        candidate = project()
        outcome = reviewed_outcome()
        wrong = outcome.model_copy(
            update={
                "path": "README.md",
                "quote": candidate.files[2].content,
            }
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Ready", verdict="ready", outcome_checks=checks
                ),
                "review",
            )
            for checks in ([], [wrong], [outcome])
        ]
        result, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(result.assessment.outcome_checks, [outcome])
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertEqual(
            [request.response_schema for request in requests],
            [CodeReviewAssessment] * 3,
        )
        self.assertIn("Missing: ['TASK-001-OUT-001']", requests[1].messages[-1].text)
        self.assertIn("cite verbatim current source", requests[2].messages[-1].text)

    async def test_missing_outcome_blocks_ready_even_with_no_model_findings(self):
        missing = reviewed_outcome().model_copy(
            update={"status": "missing", "path": None, "quote": None}
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Review",
                verdict="ready",
                outcome_checks=[missing],
            ),
            "review",
        )
        result, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            project(),
            check(),
            verification(),
        )
        self.assertFalse(ready)
        self.assertEqual(result.assessment.findings[0].severity, "medium")
