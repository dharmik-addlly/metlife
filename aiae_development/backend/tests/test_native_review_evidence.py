"""Native review evidence must quote executable test code and cover original cases."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import PlatformVerificationCase
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import verification
from utils.v1.errors import ProviderUnavailableError


class NativeReviewEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_controller_mapping_does_not_require_native_test_quotes(self):
        suite = verification()
        suite.platform_cases.append(
            PlatformVerificationCase(
                test_id="TC-002",
                requirement_ids=["REQ-001"],
                capability="git.tests_required",
                rationale="Reject publishing after a failed gate.",
            )
        )
        profile = BuildConfig(
            _env_file=None,
            AIAE_BUILD_PROFILES_FILE=RUNTIME_PROFILES_DIR / "react-fastapi.json",
        ).AIAE_BUILD_PROFILES[0]
        request = initial_request(build_evidence())
        request = replace(
            request,
            sources=tuple(
                replace(
                    source, content=str(source.content) + "\nTC-002: REQ-001: Gate."
                )
                if source.category == "test_case_baseline"
                else source
                for source in request.sources
            ),
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001: GET / succeeds",
                    candidate_location=suite.files[0].path,
                    status="covered",
                    explanation="The native assertion verifies the response.",
                    candidate_quote="self.assertEqual(status[0],'200 OK')",
                ),
                dict(
                    evidence="TC-002: Refuse publishing after a failed gate",
                    candidate_location="TC-002",
                    status="covered",
                    explanation="The mapped controller gate checks delivery.",
                ),
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(review, "r")
        await check_verification(
            provider, request, suite, {"TC-001", "TC-002"}, {"REQ-001"}, profile
        )
        self.assertEqual(provider.generate.await_count, 1)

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
