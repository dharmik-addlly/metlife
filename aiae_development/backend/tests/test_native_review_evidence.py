"""Native review evidence must quote executable test code and cover original cases."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from config.v1.build_config import RUNTIME_PROFILES_DIR, BuildConfig
from core.v1.services.agents.runtime.quality_review import _matches_scoped_quote
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.build.model_generation import check_verification
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import PlatformVerificationCase
from core.v1.services.build.verification_integrity import verification_case_citations
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_verification
from tests.test_build import verification
from utils.v1.errors import ProviderUnavailableError


class NativeReviewEvidenceTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_reference_to_another_case_is_rejected_even_with_a_valid_quote(
        self,
    ):
        suite = verification()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="TC-001 GET / succeeds",
                        candidate_location="test_http.py",
                        candidate_quote="self.assertEqual(status[0],'200 OK')",
                        candidate_reference="TC-002/statement/1",
                        status="covered",
                        explanation="Response assertion",
                    )
                ],
                decision_checks=[],
                findings=[],
            ),
            "foreign-reference",
        )
        with self.assertRaises(ProviderUnavailableError):
            await check_verification(
                provider,
                initial_request(build_evidence()),
                suite,
                {"TC-001"},
                {"REQ-001"},
            )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_native_reference_resolves_to_its_own_assertion_without_copying_code(
        self,
    ):
        from core.v1.services.build.verification_integrity import (
            verification_case_references,
        )

        suite = verification()
        references = verification_case_references(suite, {"TC-001"})
        reference = next(
            key
            for key, (_, code) in references["TC-001"].items()
            if "self.assertEqual" in code
        )
        verdict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001 GET / succeeds",
                    candidate_location="test_http.py",
                    status="covered",
                    explanation="The assertion checks the response.",
                    candidate_reference=reference,
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(verdict, "reference")
        await check_verification(
            provider, initial_request(build_evidence()), suite, {"TC-001"}, {"REQ-001"}
        )
        self.assertEqual(provider.generate.await_count, 1)
        self.assertIn(reference, provider.generate.call_args.args[0].system_instruction)

    def test_python_citation_matching_preserves_assertion_values_and_sequence(self):
        source = (
            'assert metrics["total"] == 10\n'
            "wait_for_update()\n"
            'assert label == "Two  spaces"'
        )
        for quote in (
            "assert metrics['total'] == 11",
            "assert metrics['total'] >= 10",
            "assert label == 'Two spaces'",
            "assert metrics['total']==10\nassert label=='Two  spaces'",
        ):
            with self.subTest(quote=quote):
                self.assertFalse(
                    _matches_scoped_quote("test_metrics.py", quote, source)
                )
        self.assertTrue(
            _matches_scoped_quote(
                "test_metrics.py", "assert metrics['total']==10", source
            )
        )
        self.assertFalse(
            _matches_scoped_quote(
                "test_metrics.py",
                'assert text == """a\nb"""',
                '    assert text == """a\n    b"""',
            )
        )

    async def test_equivalent_python_assertion_formatting_needs_one_review(self):
        suite = verification()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="TC-001 GET / succeeds",
                        candidate_location=suite.files[0].path,
                        status="covered",
                        explanation="The test checks the HTTP response.",
                        candidate_quote='self.assertEqual(status[0], "200 OK")',
                    )
                ],
                decision_checks=[],
                findings=[],
            ),
            "review",
        )
        await check_verification(
            provider, initial_request(build_evidence()), suite, {"TC-001"}, {"REQ-001"}
        )
        self.assertEqual(provider.generate.await_count, 1)

    async def test_quote_correction_supplies_only_the_failed_case_body(self):
        suite = verification()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="TC-001 GET / succeeds",
                    candidate_location=suite.files[0].path,
                    status="covered",
                    explanation="The test checks the HTTP response.",
                    candidate_quote="self.assertEqual(status[0], '404 Not Found')",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        corrected = review.model_copy(deep=True)
        corrected.coverage[0].candidate_quote = "self.assertEqual(status[0],'200 OK')"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(review, "invalid"),
            _agent_result(corrected, "corrected"),
        ]
        await check_verification(
            provider, initial_request(build_evidence()), suite, {"TC-001"}, {"REQ-001"}
        )
        correction = provider.generate.call_args.args[0].messages[-1].text
        self.assertIn("test_http.py", correction)
        self.assertIn("self.assertEqual(status[0],'200 OK')", correction)
        self.assertEqual(provider.generate.await_count, 2)

    def test_named_node_case_cannot_cite_trailing_helper_or_sibling(self):
        suite = native_verification("node")
        suite.files[0].content += "\nfunction unrelated() { assert.equal(2, 9); }\n"
        first, last = suite.cases
        citations = verification_case_citations(suite, {first.test_id, last.test_id})
        self.assertIn("sum(1, 2)", citations[first.test_id][1])
        self.assertNotIn("sum(0.1, 0.2)", citations[first.test_id][1])
        self.assertIn("sum(0.1, 0.2)", citations[last.test_id][1])
        self.assertNotIn("assert.equal(2, 9)", citations[last.test_id][1])

    async def test_merged_and_cross_case_evidence_retry_only_the_reviewer(self):
        suite = verification()
        quote_one = "self.assertEqual(status[0],'200 OK')"
        quote_two = "self.assertEqual(status[0],'404 Not Found')"
        suite.files[0].content += (
            " def test_missing(self):\n  status=[]\n"
            "  list(app.application({'PATH_INFO':'/missing'},"
            "lambda s,h:status.append(s)))\n"
            f"  {quote_two}\n"
        )
        suite.cases.append(
            suite.cases[0].model_copy(
                update={
                    "test_id": "TC-002",
                    "test_name": "test_missing",
                }
            )
        )

        def review(entries):
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=ids,
                            candidate_location="test_http.py",
                            status="covered",
                            explanation="Cited the test's result.",
                            candidate_quote=quote,
                        )
                        for ids, quote in entries
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "review",
            )

        provider = AsyncMock()
        provider.generate.side_effect = [
            review([("TC-001 TC-002", quote_one)]),
            review([("TC-001 response", quote_one), ("TC-002 response", quote_one)]),
            review([("TC-001 response", quote_one), ("TC-002 response", quote_two)]),
        ]
        evidence = build_evidence(
            cases={
                "TC-001": "REQ-001: GET / succeeds.",
                "TC-002": "REQ-001: Missing route returns 404.",
            }
        )
        await check_verification(
            provider,
            initial_request(evidence),
            suite,
            {"TC-001", "TC-002"},
            {"REQ-001"},
        )
        self.assertEqual(
            [call.args[0].response_schema for call in provider.generate.call_args_list],
            [ArtifactQualityReview] * 3,
        )
        self.assertIn(
            "cite executable evidence from its own case",
            provider.generate.call_args.args[0].messages[-1].text,
        )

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
                    candidate_location=suite.files[0].path,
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
