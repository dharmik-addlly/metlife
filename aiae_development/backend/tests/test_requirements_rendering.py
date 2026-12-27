"""Validation tests for requirement and test-case rendering."""

import unittest
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.schemas import (
    BusinessUATView,
    RequirementImplementationDetailOutput,
    RequirementOutput,
    RequirementsBaselineOutput,
    RequirementScenarioOutput,
    TestCaseBaselineOutput,
    TestCaseOutput,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.services.requirements.approved_revision import (
    RequirementAddition,
    _check_addition,
)
from core.v1.services.requirements.baseline_contract import (
    require_acyclic_story_dependencies,
    require_business_views,
    scenario_heading_ids,
)
from core.v1.services.requirements.editing import RequirementEdit, _render_edit
from core.v1.services.requirements.rendering import RequirementsRenderer
from core.v1.services.requirements.story_revision import _story
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class RequirementsRenderingTests(unittest.TestCase):
    """Verify complete requirement-to-test traceability."""

    def test_covered_addition_requires_exact_specified_proof_and_no_new_story(self):
        baseline = self._requirement_baseline()
        story = baseline.requirements[0]
        text = RequirementsRenderer.requirements(baseline, self._evidence()).markdown
        proof = dict(
            requirement_id=story.requirement_id,
            evidence=story.acceptance_scenarios[0].then,
        )
        _check_addition(RequirementAddition(requirement=None, covered_by=[proof]), text)
        _check_addition(RequirementAddition(requirement=story, covered_by=[]), text)
        for candidate, proofs in (
            (None, []),
            (story, [proof]),
            (None, [proof, proof]),
            (None, [dict(proof, requirement_id="REQ-999")]),
            (None, [dict(proof, evidence="invented")]),
            (None, [dict(proof, evidence=story.implementation_details[0].detail)]),
        ):
            with (
                self.subTest(proofs=proofs),
                self.assertRaises(ProviderUnavailableError),
            ):
                _check_addition(
                    RequirementAddition(requirement=candidate, covered_by=proofs), text
                )

    def test_story_dependencies_identify_cycles_and_preserve_external_names(self):
        story = self._requirement_baseline().requirements[0]
        invalid = [
            story.model_copy(
                update={"requirement_id": key, "dependencies": dependencies}
            )
            for key, dependencies in (
                ("REQ-001", ["REQ-002"]),
                ("REQ-002", ["REQ-001"]),
                ("REQ-003", ["REQ-003"]),
                ("REQ-004", ["REQ-999", "REQ-002", "REQ-002"]),
                ("REQ-005", ["Mock policy administration service"]),
            )
        ]
        with self.assertRaises(QualityReviewError) as failure:
            require_acyclic_story_dependencies(invalid)
        self.assertEqual(
            set(failure.exception.item_reviews),
            {"REQ-001", "REQ-002", "REQ-003", "REQ-004"},
        )
        self.assertIn("REQ-999", failure.exception.detail)
        self.assertIn("Circular requirement prerequisites", failure.exception.detail)
        require_acyclic_story_dependencies(
            [
                invalid[0].model_copy(update={"dependencies": []}),
                invalid[1],
                invalid[4],
            ]
        )

    def test_browser_reload_is_present_in_the_executable_steps(self):
        case = self._baseline("REQ-001").cases[0]
        case.business_uat = BusinessUATView(
            scenario="A saved record stays visible",
            steps=["Save the record.", "Refresh the page."],
            expected_result="The record stays visible after the page refresh.",
        )
        baseline = TestCaseBaselineOutput(cases=[case])
        with self.assertRaises(ProviderUnavailableError) as rejected:
            require_business_views(baseline)
        self.assertIn("TC-001", rejected.exception.detail)
        self.assertEqual(set(rejected.exception.item_reviews), {"TC-001"})
        for step in (
            "Refresh the access token.",
            "Refresh the session token on the task list page.",
            "Refresh the task list and inspect data on the page.",
            "Reload data.",
            "Refresh /api/session.",
            "Reopen /settings.",
        ):
            case.steps.append(step)
            with self.assertRaises(ProviderUnavailableError):
                require_business_views(baseline)
        for step in (
            "Refresh and reopen /settings.",
            "Reload the current page and verify the same record.",
            "Observe the screen and reload the personal task list page "
            "to verify the session remains usable.",
            "The tester reloads this page and checks the same record.",
            "Reload the page and verify that the same record is listed.",
            "When done, refresh the /campaigns page and inspect the batch.",
            "Reload /jobs/42 screen and check the same job.",
        ):
            with self.subTest(step=step):
                case.steps = [step]
                require_business_views(baseline)

    def test_story_format_requires_user_story_and_scenario_criteria(self) -> None:
        """Accept atomic user-story syntax."""
        RequirementsRenderer._require_story_format(
            "As an advisor, I want to authenticate, so that I can access my work."
        )
        RequirementsRenderer._require_story_format(
            "As operations staff, I want to review leads, so that I can resolve gaps."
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
            self.assertIn(f"· {category} ·", rendered.markdown)

    def test_priority_advice_survives_revisions_until_the_owner_changes_rank(self):
        output = self._requirement_baseline()
        item = output.requirements[0]
        reason = "Sign-in is essential for all restricted work."
        item.priority_recommendation = reason
        evidence = self._evidence()
        rendered = RequirementsRenderer.requirements(output, evidence)
        block = rendered.markdown.split("\n## ")[1]
        restored = _story(block, str(evidence.artifact_id))
        self.assertEqual(restored.priority_recommendation, reason)
        for rank in ("must", "should"):
            edit = RequirementEdit(
                title="Sign in", priority=rank, description=item.description
            )
            edited = _render_edit(
                rendered.markdown, rendered.work_items, rendered.work_items[0], edit
            )
            self.assertEqual(reason in edited.markdown, rank == "must")

    def test_scenario_inventory_uses_headings_owned_by_the_approved_story(self):
        criteria = "\n".join(
            (
                "### REQ-001-SC-01 · Valid outcome",
                "- **Given:** An earlier draft mentioned REQ-001-SC-99.",
                "REQ-001-SC-98: see the old draft for this example.",
                "### REQ-002-SC-01 · Outcome owned by another story",
                "### REQ-001-SC-02: Valid rejection",
            )
        )
        self.assertEqual(
            scenario_heading_ids(criteria, "REQ-001"),
            ("REQ-001-SC-01", "REQ-001-SC-02"),
        )

    def test_requirement_can_have_one_evidenced_acceptance_scenario(self) -> None:
        """Do not force artificial scenario categories onto a simple obligation."""
        output = self._requirement_baseline()
        payload = output.model_dump()
        payload["requirements"][0]["acceptance_scenarios"] = payload["requirements"][0][
            "acceptance_scenarios"
        ][:1]
        output = RequirementsBaselineOutput.model_validate(payload)
        rendered = RequirementsRenderer.requirements(output, self._evidence())
        self.assertEqual(len(rendered.work_items), 1)
        self.assertNotIn("· Boundary ·", rendered.markdown)

    def test_test_case_baseline_rejects_uncovered_requirement(self) -> None:
        """Reject a category-complete baseline that omits a requirement."""
        output = self._baseline(last_requirement_id="REQ-001")

        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(
                output,
                {"REQ-001", "REQ-002"},
                self._scenario_ids("REQ-001", "REQ-002"),
            )

    def test_test_case_baseline_accepts_complete_requirement_coverage(self) -> None:
        """Render when every approved requirement has a valid test reference."""
        output = self._baseline(last_requirement_id="REQ-002")

        rendered = RequirementsRenderer.test_cases(
            output,
            {"REQ-001", "REQ-002"},
            self._scenario_ids("REQ-001", "REQ-002"),
        )

        self.assertEqual(len(rendered.work_items), 12)
        self.assertIn("- **Audience:** business", rendered.markdown)
        self.assertIn("- **Business workflow:** Consent workflow", rendered.markdown)
        self.assertIn("REQ-002", rendered.markdown)
        self.assertLess(len(rendered.message_body), len(rendered.markdown))

    def test_test_case_steps_have_one_numbering_layer(self) -> None:
        output = self._baseline(last_requirement_id="REQ-002")
        output.cases[0].steps = ["1. Open the form", "2) Submit the form"]

        rendered = RequirementsRenderer.test_cases(
            output,
            {"REQ-001", "REQ-002"},
            self._scenario_ids("REQ-001", "REQ-002"),
        )

        self.assertIn("1. Open the form\n2. Submit the form", rendered.markdown)
        self.assertNotIn("1. 1.", rendered.markdown)

    def test_case_categories_do_not_replace_actual_scenario_coverage(self) -> None:
        """Accept relevant checks without a quota, but reject an omitted outcome."""
        output = self._baseline(last_requirement_id="REQ-002")
        output.cases = [output.cases[0]]
        rendered = RequirementsRenderer.test_cases(
            output, {"REQ-001"}, {"REQ-001-SC-01"}
        )
        self.assertEqual(len(rendered.work_items), 1)
        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(
                output, {"REQ-001"}, {"REQ-001-SC-01", "REQ-001-SC-02"}
            )

    def test_generated_case_cannot_claim_two_approved_owners(self):
        output = self._baseline(last_requirement_id="REQ-002")
        output.cases[0].requirement_ids.append("REQ-002")
        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(
                output, {"REQ-001", "REQ-002"}, self._scenario_ids("REQ-001", "REQ-002")
            )

    def test_test_case_baseline_rejects_unknown_scenario_reference(self) -> None:
        output = self._baseline(last_requirement_id="REQ-002")
        output.cases[0].scenario_ids = ["REQ-001-SC-99"]

        with self.assertRaises(ProviderUnavailableError):
            RequirementsRenderer.test_cases(
                output,
                {"REQ-001", "REQ-002"},
                self._scenario_ids("REQ-001", "REQ-002"),
            )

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
                scenario_ids=[f"REQ-001-SC-{min(index, 4):02d}"],
                title=f"{category.title()} case",
                category=category,
                preconditions=["The governed baseline is available."],
                steps=["Execute the governed scenario."],
                expected_result="The expected governed outcome is recorded.",
                mandatory=True,
                audience="business",
                business_workflow="Consent workflow",
            )
            for index, category in enumerate(categories, 1)
        ]
        if last_requirement_id != "REQ-001":
            cases.extend(
                TestCaseOutput(
                    case_id=f"TC-{index:03}",
                    requirement_ids=[last_requirement_id],
                    scenario_ids=[
                        f"{last_requirement_id}-SC-{index - len(categories):02d}"
                    ],
                    title=f"Second story {category} case",
                    category=category,
                    preconditions=["The governed baseline is available."],
                    steps=["Execute the governed scenario."],
                    expected_result="The expected governed outcome is recorded.",
                    mandatory=True,
                    audience="business",
                    business_workflow="Consent workflow",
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
                scenario_id=f"REQ-001-SC-{index:02d}",
                scenario_type=category,
                coverage_status="specified",
                coverage_rationale="The approved authentication behavior covers it.",
                title=f"{category.title()} authentication",
                given="An enterprise user and authentication state exist.",
                when="The user performs the authentication action.",
                then="The documented authentication outcome is observable.",
            )
            for index, category in enumerate(
                ("positive", "negative", "boundary", "edge"), 1
            )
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
    def _scenario_ids(*requirement_ids: str) -> set[str]:
        return {
            f"{requirement_id}-SC-{index:02d}"
            for requirement_id in requirement_ids
            for index in range(1, 5)
        }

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
