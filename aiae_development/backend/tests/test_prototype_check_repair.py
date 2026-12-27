"""Only repair a reviewed plan when stronger browser assertions suffice."""

import unittest

from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    DecisionCheck,
    ReviewFinding,
)
from core.v1.services.prototype.application_revision import (
    InvalidApplicationRevisionError,
)
from core.v1.services.prototype.check_repair import (
    apply_check_revision,
    plan_check_targets,
)
from core.v1.services.prototype.schemas import (
    PrototypeBrowserCheck,
    PrototypeBrowserStep,
)
from tests.prototype_fixture import prototype_plan
from tests.test_prototype_drafting import plan_patch


class PrototypeCheckRepairTests(unittest.TestCase):
    def setUp(self):
        self.plan = prototype_plan()
        self.check = PrototypeBrowserCheck(
            title="Confirm selected contact",
            steps=[
                dict(action="click", selector="#review"),
                dict(action="visible", selector="#confirmation"),
                dict(action="text", selector="#status", value="Confirmed"),
            ],
        )
        self.other = PrototypeBrowserCheck(
            title="Cancel review",
            steps=[
                dict(action="click", selector="#cancel"),
                dict(action="visible", selector="#draft"),
            ],
        )
        self.plan.browser_checks = [self.check, self.other]
        self.targets = {self.check.title}
        self.assertion = PrototypeBrowserStep(
            action="text", selector="#contact", value="Selected contact"
        )
        self.finding = ReviewFinding(
            location="reviewed-screen-plan.json -> /evidence/browser_checks/rows/0",
            issue=f"Browser check row 0 ('{self.check.title}') accepts seeded data.",
            evidence="The seeded status already reads Confirmed.",
            correction="Assert the selected contact's identity.",
            severity="material",
            confidence="high",
        )
        self.review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001",
                    candidate_location="/html",
                    candidate_quote="Confirmed",
                    status="covered",
                    explanation="Confirmation is displayed.",
                )
            ],
            decision_checks=[],
            findings=[self.finding],
        )

    def test_indexed_and_packed_rows_identify_unique_titles(self):
        self.assertEqual(plan_check_targets(self.plan, self.review), self.targets)
        second = self.finding.model_copy(
            update=dict(
                location="reviewed-screen-plan.json -> /evidence/browser_checks/1",
                issue=f"Browser check row 1 ('{self.other.title}') misses draft ID.",
                severity="blocker",
            )
        )
        cosmetic = self.finding.model_copy(
            update=dict(location="/html", severity="minor")
        )
        self.review.findings.extend([second, self.finding, cosmetic])
        self.assertEqual(
            plan_check_targets(self.plan, self.review),
            {self.check.title, self.other.title},
        )
        self.review.findings = [cosmetic]
        self.assertEqual(plan_check_targets(self.plan, self.review), set())

    def test_mixed_or_ambiguous_findings_keep_the_full_repair_path(self):
        for change in (
            dict(location="/html -> script"),
            dict(location="/browser_checks/0"),
            dict(location=self.finding.location[:-1] + "9"),
            dict(location=self.finding.location + "/steps/1"),
            dict(issue="Browser check row 0 ('Confirm selected') misses a record."),
            dict(issue="Browser check row 0 ('Confirm selected contact twice') fails."),
            dict(
                issue=f"Browser check row 0 ('{self.other.title}') lacks an assertion."
            ),
            dict(confidence="medium"),
        ):
            with self.subTest(change=change):
                self.review.findings = [
                    self.finding,
                    self.finding.model_copy(update=change),
                ]
                self.assertEqual(plan_check_targets(self.plan, self.review), set())
        self.review.findings = [self.finding]
        self.other.title = self.check.title
        self.assertEqual(plan_check_targets(self.plan, self.review), set())

    def test_unresolved_coverage_or_decisions_cannot_be_repaired_as_checks(self):
        self.review.decision_checks = [
            DecisionCheck(
                pending_decision="Who can confirm?",
                candidate_location="/html",
                candidate_assertion="Any user may confirm.",
                status="conflict",
                explanation="Only the assigned advisor may confirm.",
            )
        ]
        self.assertEqual(plan_check_targets(self.plan, self.review), set())
        self.review.decision_checks = []
        self.review.coverage[0].status = "missing"
        self.assertEqual(plan_check_targets(self.plan, self.review), set())

    def test_insert_passive_assertions_only_and_preserve_the_input(self):
        original = self.plan.model_dump_json()
        revised = self.check.model_copy(deep=True)
        revised.steps[1:1] = [
            self.assertion,
            PrototypeBrowserStep(action="item_text", selector="li", value="Contact"),
            PrototypeBrowserStep(action="count", selector="li", value="1"),
            PrototypeBrowserStep(action="visible", selector="#contact"),
            PrototypeBrowserStep(action="value", selector="#contact-id", value="42"),
        ]
        patch = plan_patch(self.plan, update_checks=[revised])
        result = apply_check_revision(self.plan, patch, self.targets)
        self.assertEqual(result.browser_checks, [revised, self.other])
        self.assertEqual(self.plan.model_dump_json(), original)

    def test_stale_noop_and_out_of_scope_edits_are_rejected(self):
        revised = self.check.model_copy(deep=True)
        revised.steps.append(self.assertion)
        unrelated = self.other.model_copy(deep=True)
        unrelated.steps.append(self.assertion)
        renamed = revised.model_copy(update={"title": "Renamed check"})
        stale = self.plan.model_copy(update={"summary": "An older plan"})
        for patch in (
            plan_patch(stale, update_checks=[revised]),
            plan_patch(self.plan, update_checks=[]),
            plan_patch(self.plan, update_checks=[self.check]),
            plan_patch(self.plan, update_checks=[renamed]),
            plan_patch(self.plan, update_checks=[revised, unrelated]),
            plan_patch(self.plan, update_checks=[revised], title="Rewritten"),
            plan_patch(self.plan, browser_checks=[revised, self.other]),
        ):
            with (
                self.subTest(patch=patch),
                self.assertRaises(InvalidApplicationRevisionError),
            ):
                apply_check_revision(self.plan, patch, self.targets)

    def test_preserve_original_actions_assertions_and_order_without_duplicates(self):
        click, visible, status = self.check.steps
        wait = PrototypeBrowserStep(action="idle_seconds", selector="body", value="5")
        for steps in (
            [click, visible, self.assertion],
            [
                click,
                visible,
                status.model_copy(update={"value": "Con"}),
                self.assertion,
            ],
            [click, status, visible, self.assertion],
            [
                click.model_copy(update={"selector": "#cancel"}),
                visible,
                status,
                self.assertion,
            ],
            [click, wait, visible, status, self.assertion],
            [click, self.other.steps[0], visible, status, self.assertion],
            [click, visible, status, visible],
            [click, visible, status, self.assertion, self.assertion],
        ):
            revised = self.check.model_copy(update={"steps": steps})
            patch = plan_patch(self.plan, update_checks=[revised])
            with (
                self.subTest(steps=steps),
                self.assertRaises(InvalidApplicationRevisionError),
            ):
                apply_check_revision(self.plan, patch, self.targets)
