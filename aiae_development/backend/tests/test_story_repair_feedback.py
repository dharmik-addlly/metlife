"""Exercise prompt compaction without changing the independent review gate."""

import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import (
    DecisionCheck,
    IndexedReview,
)
from core.v1.services.requirements import story_generation
from tests.agent_stream_results import _agent_result, requirements_result


def failure():
    return QualityReviewError(
        IndexedReview(
            gaps=[
                dict(
                    item_key="REQ-001",
                    location="/requirements/0/implementation_details/0/detail",
                    evidence="Record the original decision on withdrawal.",
                    issue="Missing history",
                    correction="Preserve the original decision.",
                    severity="material",
                    confidence="high",
                    status="missing",
                )
            ],
            matches=[dict(evidence="Another clause", ref="description")],
            decision_checks=[],
        ).expand()
    )


class StoryRepairFeedbackTests(IsolatedAsyncioTestCase):
    async def test_repair_sends_each_gap_once_and_stops_on_repeated_review(self):
        error = failure()
        original = error.review.model_dump_json()
        row = requirements_result(uuid4()).output.requirements[0]
        edited = row.model_copy(deep=True)
        edited.implementation_details[0].detail = "Keep the signed decision."
        proposal = story_generation.StoryRulePatch(
            corrected_detail=edited.implementation_details[0].detail,
            new_details=[],
            acceptance_scenarios=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(proposal, "edited")
        request = AIRequest("Write.", (), (), type(row), "fake", "v1", "medium")
        with (
            patch.object(
                story_generation, "review_artifact", side_effect=[error, failure()]
            ) as review,
            self.assertRaises(QualityReviewError),
        ):
            await story_generation._review_story(
                provider,
                request,
                SimpleNamespace(answer_ids=[]),
                [_agent_result(row, "initial")],
                lambda output: None,
                None,
                None,
            )
        provider.generate.assert_awaited_once()
        self.assertEqual(review.await_count, 2)
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            story_generation.StoryRulePatch,
        )
        self.assertEqual(review.call_args.args[2].requirements, [edited])
        prompt = provider.generate.call_args.args[0].messages[-1].text
        self.assertEqual(prompt.count("Missing history"), 1)
        self.assertEqual(prompt.count("Record the original decision on withdrawal."), 1)
        self.assertIn("Preserve the original decision.", prompt)
        self.assertIn('"coverage_status":"missing"', prompt)
        self.assertNotIn("Another clause", prompt)
        self.assertEqual(error.review.model_dump_json(), original)

    def test_distinct_checks_and_decisions_survive_a_mixed_review(self):
        error = failure()
        first = error.review.coverage[-1]
        extra = [
            first.model_copy(update=change)
            for change in (
                {"candidate_location": "/requirements/1/description"},
                {"explanation": "Separate branch"},
                {"evidence": "Different policy"},
                {"candidate_reference": "another field"},
                {"candidate_quote": "Prior state"},
            )
        ]
        error.review.coverage.extend(extra)
        error.review.decision_checks.append(
            DecisionCheck(
                pending_decision="Confirm access",
                candidate_assertion="Everyone can read.",
                candidate_location="description",
                status="conflict",
                explanation="Unconfirmed access",
            )
        )
        payload = json.loads(story_generation.compact_story_feedback(error))
        self.assertEqual(payload["coverage"], [row.model_dump() for row in extra])
        self.assertEqual(
            payload["decision_checks"], error.review.model_dump()["decision_checks"]
        )
        self.assertEqual(payload["findings"][0]["coverage_status"], "missing")

    def test_never_guesses_between_conflicting_owners(self):
        error = failure()
        finding = error.review.findings[0]
        error.review.findings.append(finding.model_copy(update={"item_key": "REQ-002"}))
        self.assertEqual(
            story_generation.compact_story_feedback(error), error.repair_detail
        )

    async def test_one_rule_and_scenarios_are_repaired_without_replacing_the_story(
        self,
    ):
        row = requirements_result(uuid4()).output.requirements[0]
        old = row.model_copy(deep=True)
        rule = row.implementation_details[0]
        edited = rule.model_copy(update={"detail": "Preserve the decision."})
        scenario = row.acceptance_scenarios[0].model_copy(
            update={"then": "The original decision is still visible."}
        )
        error = failure()
        error.review.findings[0].location = error.review.findings[0].location.replace(
            "/", r"\/"
        )
        error.review.findings.append(
            error.review.findings[0].model_copy(
                update={
                    "location": "/requirements/0/acceptance_scenarios",
                    "issue": "Test history",
                }
            )
        )
        request = AIRequest("Write.", (), (), type(row), "fake", "v1", "medium")
        provider = AsyncMock()
        patch_row = story_generation.StoryRulePatch(
            corrected_detail=edited.detail,
            acceptance_scenarios=[scenario],
            new_details=[],
        )
        provider.generate.return_value = _agent_result(patch_row, "patch")
        with patch.object(
            story_generation,
            "review_artifact",
            side_effect=[error, _agent_result(row, "ok")],
        ) as review:
            result = await story_generation._review_story(
                provider,
                request,
                SimpleNamespace(answer_ids=[]),
                [_agent_result(row, "draft")],
                lambda output: None,
                None,
                None,
            )
        provider.generate.assert_awaited_once()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema,
            story_generation.StoryRulePatch,
        )
        self.assertEqual(review.await_count, 2)
        self.assertEqual(row, old)
        old.implementation_details[0] = edited
        old.acceptance_scenarios[0] = scenario
        self.assertEqual(review.call_args.args[2].requirements, [old])
        self.assertEqual(result.output, old)

    def test_mixed_repair_scope_is_exact_and_preserves_decisions(self):
        from utils.v1.errors import ProviderUnavailableError

        row = requirements_result(uuid4()).output.requirements[0]
        error = failure()
        error.review.findings.append(
            error.review.findings[0].model_copy(
                update={"location": "acceptance_scenarios", "issue": "Test history"}
            )
        )
        scope = story_generation._rule_target(error, row)
        self.assertEqual(scope, story_generation.RuleTarget(0, False))
        rule = row.implementation_details[0]
        scenario = row.acceptance_scenarios[0]
        for location in (
            "/requirements/0/acceptance_scenarios/99999/then",
            "acceptance_scenarios/00/then",
        ):
            with self.subTest(location=location):
                error.review.findings[-1].location = location
                self.assertIsNone(story_generation._rule_target(error, row))
        error.review.findings[-1].location = "acceptance_scenarios"
        patch_row = story_generation.StoryRulePatch(
            corrected_detail="Edited rule",
            acceptance_scenarios=[scenario],
            new_details=[],
        )
        for change in (
            {},
            {"corrected_detail": rule.detail},
            {"acceptance_scenarios": []},
            {"new_details": [rule]},
        ):
            with (
                self.subTest(change=change),
                self.assertRaises(ProviderUnavailableError),
            ):
                patch_row.model_copy(update=change).apply_rule(row, scope)
        edited = scenario.model_copy(update={"then": "New result."})
        patch_row.acceptance_scenarios = [edited]
        with self.assertRaises(ProviderUnavailableError):
            patch_row.model_copy(update={"new_details": [rule]}).apply_rule(row, scope)
        self.assertEqual(
            patch_row.apply_rule(row, scope).implementation_details[0].area, rule.area
        )
        for change in (
            {"item_key": "REQ-002"},
            {"location": "/requirements/1/implementation_details/0/detail"},
            {"location": "/requirements/0/implementation_details/91/detail"},
            {"location": "/requirements/0/implementation_details/00/detail"},
            {"location": "/requirements/0/description"},
            {"severity": "blocker"},
        ):
            with self.subTest(change=change):
                initial = error.review.findings[0]
                error.review.findings[0] = initial.model_copy(update=change)
                self.assertIsNone(story_generation._rule_target(error, row))
                error.review.findings[0] = initial
        rule.status = "decision_required"
        self.assertIsNone(story_generation._rule_target(error, row))

    async def test_fresh_mixed_gap_after_two_repairs_is_rechecked_and_bounded(self):
        row = requirements_result(uuid4()).output.requirements[0]
        scenario = row.acceptance_scenarios[0]
        request = AIRequest("Write.", (), (), type(row), "fake", "v1", "medium")
        late = failure()
        for location, issue in (
            ("/requirements/0/implementation_details", "Missing preconditions"),
            ("/requirements/0/acceptance_scenarios", "No logging example"),
        ):
            late.review.findings.append(
                late.review.findings[0].model_copy(
                    update={"location": location, "issue": issue}
                )
            )
            late.review.coverage.append(
                late.review.coverage[-1].model_copy(
                    update={"candidate_location": location, "explanation": issue}
                )
            )
        target = story_generation._rule_target(late, row)
        self.assertEqual(target, story_generation.RuleTarget(0, True))
        prior = []
        for issue in ("Missing outcome", "Missing threshold"):
            error = failure()
            error.review.findings[0].issue = issue
            error.review.findings[0].location = "acceptance_scenarios"
            error.review.coverage[-1].candidate_location = "acceptance_scenarios"
            prior.append(error)
        new_rule = row.implementation_details[0].model_copy(
            update={"detail": "Confirm first."}
        )
        proposed = story_generation.StoryRulePatch(
            corrected_detail="Preserve earlier states.",
            new_details=[new_rule],
            acceptance_scenarios=[
                scenario.model_copy(update={"then": "History is visible."})
            ],
        )
        from utils.v1.errors import ProviderUnavailableError

        for extra in (
            [],
            [new_rule.model_copy(update={"status": "decision_required"})],
            [row.implementation_details[0]],
        ):
            with self.assertRaises(ProviderUnavailableError):
                proposed.model_copy(update={"new_details": extra}).apply_rule(
                    row, target
                )
        for last in (_agent_result(row, "passed"), failure()):
            provider = AsyncMock()
            provider.generate.side_effect = [
                *(
                    _agent_result(
                        story_generation.StoryScenarioPatch(
                            acceptance_scenarios=[
                                scenario.model_copy(update={"then": text})
                            ]
                        ),
                        "updated",
                    )
                    for text in ("Changed once.", "Changed twice.")
                ),
                _agent_result(proposed, "mixed"),
            ]
            with patch.object(
                story_generation, "review_artifact", side_effect=[*prior, late, last]
            ) as review:
                work = story_generation._review_story(
                    provider,
                    request,
                    SimpleNamespace(answer_ids=[]),
                    [_agent_result(row, "original")],
                    lambda item: None,
                    None,
                    None,
                )
                if isinstance(last, QualityReviewError):
                    with self.assertRaises(QualityReviewError):
                        await work
                else:
                    result = await work
                    self.assertEqual(result.output.implementation_details[-1], new_rule)
                    self.assertEqual(
                        result.output, review.call_args.args[2].requirements[0]
                    )
            self.assertEqual(review.await_count, 4)
            self.assertEqual(provider.generate.await_count, 3)

    async def test_transaction_and_redaction_gaps_travel_together_to_independent_review(
        self,
    ):
        row = requirements_result(uuid4()).output.requirements[0]
        first, second = row.acceptance_scenarios[:2]
        gaps = IndexedReview(
            matches=[],
            decision_checks=[],
            gaps=[
                dict(
                    item_key=row.requirement_id,
                    location=location,
                    issue=issue,
                    evidence=evidence,
                    correction=correction,
                    severity="material",
                    confidence="high",
                    status="missing",
                )
                for location, issue, evidence, correction in (
                    (
                        "/requirements/0/acceptance_scenarios",
                        "Missing atomic receipt and aggregate checks",
                        "Check eligibility and record one receipt in one transaction.",
                        "Test rollback and compare totals with stored receipts.",
                    ),
                    (
                        "/requirements/0/acceptance_scenarios/1/when",
                        "Missing input variants",
                        "Remove personal data from notes, drafts and comments.",
                        "Exercise each input before it reaches the model.",
                    ),
                )
            ],
        )
        rejected = QualityReviewError(gaps.expand())
        receipt = first.model_copy(
            update={
                "then": "The transaction rolls back and the receipt count is unchanged."
            }
        )
        redaction = second.model_copy(
            update={
                "when": "Submit notes, drafts and comments with distinct personal data."
            }
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            story_generation.StoryScenarioPatch(
                acceptance_scenarios=[receipt, redaction]
            ),
            "patch",
        )
        request = AIRequest("Write.", (), (), type(row), "fake", "v1", "medium")
        with (
            patch.object(
                story_generation, "review_artifact", side_effect=[rejected, rejected]
            ) as review,
            self.assertRaises(QualityReviewError),
        ):
            await story_generation._review_story(
                provider,
                request,
                SimpleNamespace(answer_ids=[]),
                [_agent_result(row, "start")],
                lambda out: None,
                None,
                None,
            )
        provider.generate.assert_awaited_once()
        prompt = provider.generate.await_args.args[0].messages[-1].text
        for gap in gaps.gaps:
            self.assertEqual(prompt.count(gap.issue), 1)
        self.assertEqual(review.await_count, 2)
        actual = review.call_args.args[2].requirements[0]
        self.assertEqual(
            actual.acceptance_scenarios,
            [receipt, redaction, *row.acceptance_scenarios[2:]],
        )
        self.assertEqual(actual.implementation_details, row.implementation_details)
