"""Native review evidence must quote executable test code and cover original cases."""

import unittest
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.runtime_selection import initial_request
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import verification
from utils.v1.errors import ProviderUnavailableError


class NativeReviewEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_metadata_cannot_substitute_for_executable_assertion_evidence(self):
        suite = verification()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001: GET / succeeds",
                    candidate_location="cases[0]",
                    status="covered",
                    explanation="Metadata claim",
                    candidate_quote=suite.contract,
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(review, "r")
        with self.assertRaises(ProviderUnavailableError):
            await check_verification(
                provider,
                initial_request(build_evidence()),
                suite,
                {"TC-001"},
                {"REQ-001"},
            )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_source_quotation_and_exact_case_coverage_are_accepted(self):
        suite = verification()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001: GET / succeeds",
                    candidate_location="files[0]",
                    status="covered",
                    explanation="Executable assertion",
                    candidate_quote="self.assertEqual(status[0],'200 OK')",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(review, "r")
        await check_verification(
            provider, initial_request(build_evidence()), suite, {"TC-001"}, {"REQ-001"}
        )
        self.assertEqual(provider.generate.await_count, 1)
