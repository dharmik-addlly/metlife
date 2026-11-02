"""Validation tests for requirement and test-case rendering."""

import unittest
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.schemas import (
    RequirementImplementationDetailOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    RequirementScenarioOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
)
from core.v1.services.requirements.evidence_service import ApprovedEvidence
from core.v1.services.requirements.rendering import RequirementsRenderer
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class RequirementsRenderingTests(unittest.TestCase):
    """Verify complete requirement-to-test traceability."""

    def test_story_format_requires_user_story_and_scenario_criteria(self) -> None:
        """Accept atomic user-story syntax."""
        RequirementsRenderer._require_story_format(
            "As an advisor, I want to authenticate, so that I can access my work."
        )

    def test_story_format_rejects_prose_and_non_scenario_criteria(self) -> None:
        """Reject requirement prose that is not an implementation story."""
        invalid = (
            "The system authenticates advisors.",
            "As an advisor, authenticate before accessing work.",
        )
        for description in invalid:
            with (
                self.subTest(description=description),
                self.assertRaises(ProviderUnavailableError),
            ):
                RequirementsRenderer._require_story_format(description)

    def test_requirement_story_renders_details_and_all_core_scenarios(self) -> None:
        """Render implementation decisions and per-story scenario coverage."""
        output = self._requirement_baseline()

        rendered = RequirementsRenderer.requirements(output, self._evidence())

        self.assertIn("Identity Security (decision required)", rendered.markdown)
        for category in ("Positive", "Negative", "Boundary", "Edge"):
            self.assertIn(f"### {category} ·", rendered.markdown)

    def test_requirement_story_rejects_duplicate_core_scenario_category(self) -> None:
        """Reject four scenarios when they do not cover all four core types."""
        output = self._requirement_baseline()
        output.requirements[0].acceptance_scenarios[-1].scenario_type = "positive"

        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.requirements(output, self._evidence())

    def test_test_case_baseline_rejects_uncovered_requirement(self) -> None:
        """Reject a category-complete baseline that omits a requirement."""
        output = self._baseline(last_requirement_id="REQ-001")

        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(output, {"REQ-001", "REQ-002"})

    def test_test_case_baseline_accepts_complete_requirement_coverage(self) -> None:
        """Render when every approved requirement has a valid test reference."""
        output = self._baseline(last_requirement_id="REQ-002")

        rendered = RequirementsRenderer.test_cases(
            output,
            {"REQ-001", "REQ-002"},
        )

        self.assertEqual(len(rendered.work_items), 12)
        self.assertIn("REQ-002", rendered.markdown)
        self.assertLess(len(rendered.message_body), len(rendered.markdown))

    def test_test_case_baseline_rejects_missing_category_for_one_story(self) -> None:
        """Reject global category coverage when one story lacks an edge case."""
        output = self._baseline(last_requirement_id="REQ-002")
        output.cases = [
            case
            for case in output.cases
            if not (case.requirement_ids == ["REQ-002"] and case.category == "edge")
        ]

        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(output, {"REQ-001", "REQ-002"})

    def test_detailed_artifact_can_exceed_conversation_message_limit(self) -> None:
        """Keep full detail in the artifact and a compact conversation summary."""
        rendered = RequirementsRenderer._finish(
            ["x" * 12_000],
            [],
            title="Detailed baseline",
        )

        self.assertGreater(len(rendered.markdown), 10_000)
        self.assertLess(len(rendered.message_body), 10_000)

    @staticmethod
    def _baseline(last_requirement_id: str) -> TestCaseBaselineOutput:
        """Build one valid case for every required category."""
        categories = (
            "positive",
            "negative",
            "boundary",
            "edge",
            "failure",
            "consent",
            "permission",
            "recovery",
        )
        cases = [
            TestCaseOutput(
                case_id=f"TC-{index:03}",
                requirement_ids=["REQ-001"],
                title=f"{category.title()} case",
                category=category,
                preconditions=["The governed baseline is available."],
                steps=["Execute the governed scenario."],
                expected_result="The expected governed outcome is recorded.",
                mandatory=True,
            )
            for index, category in enumerate(categories, 1)
        ]
        if last_requirement_id != "REQ-001":
            cases.extend(
                TestCaseOutput(
                    case_id=f"TC-{index:03}",
                    requirement_ids=[last_requirement_id],
                    title=f"Second story {category} case",
                    category=category,
                    preconditions=["The governed baseline is available."],
                    steps=["Execute the governed scenario."],
                    expected_result="The expected governed outcome is recorded.",
                    mandatory=True,
                )
                for index, category in enumerate(
                    ("positive", "negative", "boundary", "edge"),
                    len(categories) + 1,
                )
            )
        return TestCaseBaselineOutput(cases=cases)

    @staticmethod
    def _requirement_baseline() -> RequirementsBaselineOutput:
        scenarios = [
            RequirementScenarioOutput(
                scenario_type=category,
                title=f"{category.title()} authentication",
                given="An enterprise user and authentication state exist.",
                when="The user performs the authentication action.",
                then="The documented authentication outcome is observable.",
            )
            for category in ("positive", "negative", "boundary", "edge")
        ]
        return RequirementsBaselineOutput(
            requirements=[
                RequirementOutput(
                    requirement_id="REQ-001",
                    title="Enterprise authentication",
                    description=(
                        "As an enterprise user, I want to authenticate, so that I can "
                        "access authorized work."
                    ),
                    requirement_type="functional",
                    priority="must",
                    implementation_details=[
                        RequirementImplementationDetailOutput(
                            area="identity_security",
                            detail=(
                                "Select the approved identity provider and SSO "
                                "protocol."
                            ),
                            status="decision_required",
                        )
                    ],
                    dependencies=[],
                    acceptance_scenarios=scenarios,
                    exclusions=[],
                    source_references=["approved-context"],
                )
            ]
        )

    @staticmethod
    def _evidence() -> ApprovedEvidence:
        artifact_id = UUID("00000000-0000-0000-0000-000000000001")
        return ApprovedEvidence(
            system_version_id=UUID("00000000-0000-0000-0000-000000000002"),
            artifact_id=artifact_id,
            object_id=UUID("00000000-0000-0000-0000-000000000003"),
            checksum_sha256="0" * 64,
            classification=ArtifactClassification.INTERNAL,
            fingerprint="fingerprint",
            source=AISource(
                artifact_id=artifact_id,
                display_name="context.md",
                category="context_package",
                media_type="text/markdown",
                content="Approved context",
            ),
            review_messages=(),
            prior=None,
        )


if __name__ == "__main__":
    unittest.main()
