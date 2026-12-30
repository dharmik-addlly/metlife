"""A scenario proposal can replace the writer call, never the next review."""

import json
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.quality_review import QualityReviewError
from core.v1.services.agents.runtime.quality_review_models import ReviewCoveragePatch
from core.v1.services.requirements import story_generation as stories
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from utils.v1.errors import ProviderUnavailableError


class StoryScenarioReviewTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.provider = AsyncMock()
        self.storage = MemoryArtifactStorage()
        self.validate = Mock()
        self.answer = str(uuid4())
        self.row = requirements_result(uuid4()).output.requirements[0]
        cases = self.row.acceptance_scenarios
        for index in range(5, 12):
            cases.append(
                cases[0].model_copy(update={"scenario_id": f"REQ-001-SC-{index:02d}"})
            )
        self.edit = cases[1].model_copy(
            update={
                "given": "Consent was withdrawn before scheduling.",
                "then": "No contact is scheduled.",
            }
        )
        self.corrected = self.row.model_copy(deep=True)
        self.corrected.acceptance_scenarios[1] = self.edit
        self.proposal = stories.StoryScenarioReview(
            matches=[dict(evidence=self.answer, ref="D0.0")],
            gaps=[
                dict(
                    item_key=self.row.requirement_id,
                    location="/requirements/0/acceptance_scenarios/1/then",
                    evidence="REQ-001-SC-02 Contact requires active consent.",
                    issue="No explicit outcome after withdrawal.",
                    correction="Assert that contact is blocked.",
                    severity="material",
                    confidence="high",
                    status="missing",
                )
            ],
            decision_checks=[],
            acceptance_scenarios=[self.edit],
        )
        self.passed = stories.StoryScenarioReview(
            matches=[
                *self.proposal.matches,
                dict(
                    evidence=self.edit.scenario_id,
                    ref="/requirements/0/acceptance_scenarios/1/then",
                ),
            ],
            gaps=[],
            decision_checks=[],
        )

        self._exercise_all_rules(self.proposal)

    async def review(self):
        draft = replace(
            _agent_result(self.row, "cached-draft"),
            input_token_count=0,
            output_token_count=0,
        )
        return await stories._review_story(
            self.provider,
            AIRequest("Write.", (), (), type(self.row), "fake", "v1", "medium"),
            SimpleNamespace(answer_ids=[self.answer]),
            [draft],
            self.validate,
            self.storage,
            "draft",
            propose_scenarios=True,
        )

    async def test_short_outcome_coordinates_bind_to_exact_then_fields(self):
        for match in self.proposal.matches:
            if match.evidence.startswith("TEST_"):
                match.ref = "T0.1"
        self.passed.matches[-1].ref = "T0.1"
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(result.output, self.corrected)
        self.assertEqual(self.provider.generate.await_count, 2)
        self.assertIn(
            "T0.", self.provider.generate.await_args_list[0].args[0].system_instruction
        )

    def test_short_refs_do_not_resolve_malformed_or_inexact_indices(self):
        for ref in ("T0.01", "T0.", "T-1.0", "T1.1/then", "T0.1x"):
            self.passed.matches[-1].ref = ref
            check = self.passed.expand(pointers=True).coverage[-1]
            self.assertEqual(check.candidate_reference, ref)

    async def test_proposal_rechecks_the_exact_story_and_replays_without_calls(self):
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "pass"),
        ]
        original = self.row.model_dump()
        result = await self.review()
        self.assertEqual(result.output, self.corrected)
        self.assertEqual(self.row.model_dump(), original)
        self.validate.assert_any_call(self.corrected)
        self.assertEqual(
            (result.input_token_count, result.output_token_count), (24, 16)
        )
        first, second = [c.args[0] for c in self.provider.generate.await_args_list]
        self.assertIs(first.response_schema, stories.StoryScenarioReview)
        self.assertIs(second.response_schema, stories.StoryScenarioReview)
        self.assertIn(self.edit.scenario_id, str(second.messages))
        self.assertIn("TEST_0", str(first.messages))
        self.assertNotIn("TEST_0", str(second.messages))
        for request, expected in ((first, self.row), (second, self.corrected)):
            candidate = json.loads(request.sources[-1].content)
            self.assertEqual(
                candidate["requirements"], [expected.model_dump(mode="json")]
            )
        replay = await self.review()
        self.assertEqual(replay.output, result.output)
        self.assertEqual((replay.input_token_count, replay.output_token_count), (0, 0))
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_repeated_gap_still_rejects_the_proposed_edit(self):
        self.provider.generate.return_value = _agent_result(self.proposal, "gap")
        with self.assertRaises(QualityReviewError):
            await self.review()
        self.assertEqual(self.provider.generate.await_count, 2)

    def _test_subject_gap(self):
        self.proposal.matches = [
            m for m in self.proposal.matches if not m.evidence.startswith("TEST_0 ")
        ]
        gap = self.proposal.gaps[0]
        gap.item_key = "TEST_0"
        gap.evidence = "TEST_0: No outcome after withdrawal."
        self._exercise_all_rules()

    async def test_single_story_test_subject_uses_proposal_and_rechecks_rules(self):
        self._test_subject_gap()
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.passed, "pass"),
        ]
        self.assertEqual((await self.review()).output, self.corrected)
        first, second = [c.args[0] for c in self.provider.generate.await_args_list]
        self.assertIs(second.response_schema, stories.StoryScenarioReview)
        self.assertEqual(first.thinking_level, second.thinking_level)
        self.assertIn("TEST_0", str(second.messages))
        self.assertIn(self.edit.scenario_id, str(second.messages))
        self.assertIn(self.answer, str(second.messages))

    async def test_mismatched_or_foreign_test_subject_requires_full_repair(self):
        self._test_subject_gap()
        self.proposal.gaps[0].item_key = "TEST_12345"
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.corrected, "writer"),
            _agent_result(self.passed, "pass"),
        ]
        self.assertEqual((await self.review()).output, self.corrected)
        self.assertIs(
            self.provider.generate.await_args_list[1].args[0].response_schema,
            stories.RequirementOutput,
        )

    def test_ambiguous_or_incomplete_verdict_cannot_scope_a_test_subject(self):
        self._test_subject_gap()

        def subjects(proposal, *, incomplete=False):
            review = proposal.expand(pointers=True)
            if incomplete:
                review.coverage.pop(0)
            error = QualityReviewError(review)
            error.usage = (_agent_result(proposal, "gap"),)
            return stories._local_test_subjects(error, self.row)

        self.assertEqual(subjects(self.proposal), {"TEST_0"})
        self.assertFalse(subjects(self.proposal, incomplete=True))
        duplicate = self.proposal.model_copy(deep=True)
        duplicate.matches.append(
            duplicate.matches[0].model_copy(update={"evidence": "TEST_0 covered"})
        )
        self.assertFalse(subjects(duplicate))
        self.proposal.gaps[0].status = "conflict"
        self.assertFalse(subjects(self.proposal))

    def _rule_gap(self):
        self.proposal.gaps.append(
            self.proposal.gaps[0].model_copy(
                update={
                    "location": "/requirements/0/implementation_details/0/detail",
                    "issue": "The rule omits the scheduling check.",
                    "evidence": "Check consent before scheduling.",
                }
            )
        )
        self.proposal.corrected_index = 0
        self.proposal.corrected_detail = "Check consent before scheduling."
        self.passed.matches.append(
            self.passed.matches[0].model_copy(
                update={"evidence": "RULE_0 Consent before scheduling", "ref": "D0.0"}
            )
        )

    def _exercise_all_rules(self, review=None, *, added=0):
        review = review or self.passed
        for i in range(len(self.row.implementation_details) + added):
            review.matches.append(
                self.passed.matches[1].model_copy(
                    update={"evidence": f"TEST_{i} Scheduled contact is blocked."}
                )
            )

    async def test_rule_and_example_share_one_proposal_with_independent_proof(self):
        self._rule_gap()
        self._exercise_all_rules()
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(
            result.output.implementation_details[0].detail,
            self.proposal.corrected_detail,
        )
        self.assertEqual(
            result.output.acceptance_scenarios, self.corrected.acceptance_scenarios
        )
        first, second = [c.args[0] for c in self.provider.generate.await_args_list]
        self.assertIn("RULE_0", str(second.messages))
        self.assertIn(self.answer, str(second.messages))
        self.assertIn(self.edit.scenario_id, str(second.messages))
        self.assertIn(self.proposal.gaps[-1].issue, str(second.messages))
        self.assertIn("TEST_0", str(second.messages))
        self.assertEqual(first.thinking_level, second.thinking_level)
        self.assertEqual((await self.review()).output, result.output)
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_wrong_rule_target_falls_back_to_scoped_writer(self):
        self._rule_gap()
        self._exercise_all_rules()
        self.proposal.corrected_index = 1
        patch = stories.StoryRulePatch(
            corrected_detail="Independent writer correction.",
            new_details=[],
            acceptance_scenarios=[self.edit],
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(patch, "writer"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(
            result.output.implementation_details[0].detail, patch.corrected_detail
        )
        writer, second = [c.args[0] for c in self.provider.generate.await_args_list[1:]]
        self.assertIs(writer.response_schema, stories.StoryRulePatch)
        self.assertIn("RULE_0", str(second.messages))

    async def test_negative_coverage_cannot_certify_an_edited_rule(self):
        self._rule_gap()
        self.passed.matches.pop()
        self.passed.gaps.append(
            self.proposal.gaps[-1].model_copy(
                update={
                    "evidence": "RULE_0 The rule is still missing.",
                    "severity": "minor",
                }
            )
        )
        self._exercise_all_rules()
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.passed, "unproven"),
        ]
        with self.assertRaises(QualityReviewError):
            await self.review()

    async def test_owned_scenario_id_on_mixed_gap_avoids_rewriting_the_story(self):
        self._rule_gap()
        self.proposal.gaps[0].item_key = self.edit.scenario_id
        self._exercise_all_rules()
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.passed, "verified"),
        ]
        self.assertEqual(
            (await self.review()).output.acceptance_scenarios[1], self.edit
        )
        self.assertEqual(self.provider.generate.await_count, 2)
        for key, location in (
            ("REQ-001-SC-01", "/requirements/0/acceptance_scenarios/1/then"),
            ("REQ-002-SC-02", "/requirements/0/acceptance_scenarios/1/then"),
            (self.edit.scenario_id, "/requirements/0/acceptance_scenarios"),
            (self.edit.scenario_id, "/requirements/0/acceptance_scenarios/99/then"),
            (None, "/requirements/0/acceptance_scenarios/1/then"),
        ):
            with self.subTest(key=key, location=location):
                self.proposal.gaps[0].item_key = key
                self.proposal.gaps[0].location = location
                err = QualityReviewError(self.proposal.expand(pointers=True))
                self.assertIsNone(stories._rule_target(err, self.row))

    async def test_rule_proposal_cannot_expand_a_scenario_only_finding(self):
        self._exercise_all_rules()
        self._rule_gap()
        self.proposal.gaps.pop()
        self.passed.matches.pop()
        patch = stories.StoryScenarioPatch(acceptance_scenarios=[self.edit])
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "wrong scope"),
            _agent_result(patch, "writer"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(result.output, self.corrected)
        self.assertIs(
            self.provider.generate.await_args_list[1].args[0].response_schema,
            stories.StoryScenarioPatch,
        )

    async def test_rule_proof_must_point_to_exact_detail(self):
        self._rule_gap()
        self.passed.matches[-1].ref = "/requirements/0/description"
        correction = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=2,
                    evidence=self.passed.matches[-1].evidence,
                    candidate_location="/requirements/0/implementation_details/0/detail",
                    candidate_quote=self.proposal.corrected_detail,
                    status="covered",
                    explanation="Matched",
                )
            ],
            missing_coverage=[],
        )
        self._exercise_all_rules()
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(self.passed, "misbound"),
            _agent_result(correction, "proof"),
        ]
        result = await self.review()
        self.assertEqual(
            result.output.implementation_details[0].detail,
            self.proposal.corrected_detail,
        )
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema,
            ReviewCoveragePatch,
        )

    async def test_rule_text_cannot_substitute_for_executable_coverage(self):
        self._rule_gap()
        self._exercise_all_rules()
        proof = self.passed.matches[3]
        proof.ref = "D0.0"
        corrected = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=3,
                    evidence=proof.evidence,
                    candidate_location="/requirements/0/acceptance_scenarios/1/then",
                    candidate_quote=self.edit.then,
                    status="covered",
                    explanation="Matched",
                )
            ],
            missing_coverage=[],
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "rule-only"),
            _agent_result(corrected, "proof"),
        ]
        result = await self.review()
        self.assertEqual(result.output.acceptance_scenarios[1], self.edit)
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema,
            ReviewCoveragePatch,
        )

        repair = self.provider.generate.await_args.args[0]
        self.assertFalse(repair.sources)
        prompt = repair.messages[-1].text
        self.assertIn("/requirements/0/acceptance_scenarios/1/then", prompt)
        self.assertNotIn("/implementation_details/", prompt)
        self.assertNotIn("/given", prompt)

    async def test_missing_rules_are_appended_and_verified_without_full_rewrite(self):
        missing = self.proposal.gaps[0].model_copy(
            update={
                "location": "/requirements/0/implementation_details",
                "issue": "Missing permission history",
                "evidence": "Preserve history.",
            }
        )
        self.proposal.gaps.append(missing)
        self._exercise_all_rules(added=1)
        extra = self.row.implementation_details[0].model_copy(
            update={"detail": "Preserve permission history."}
        )
        proposal = stories.StoryRulePatch(
            corrected_detail=None, new_details=[extra], acceptance_scenarios=[self.edit]
        )
        index = len(self.row.implementation_details)
        self.passed.matches.append(
            self.passed.matches[0].model_copy(
                update={"evidence": f"RULE_{index}", "ref": f"D0.{index}"}
            )
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "gap"),
            _agent_result(proposal, "append"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(
            result.output.implementation_details,
            [*self.row.implementation_details, extra],
        )
        self.assertEqual(
            result.output.acceptance_scenarios, self.corrected.acceptance_scenarios
        )
        _, writer, reviewer = [
            x.args[0] for x in self.provider.generate.await_args_list
        ]
        self.assertIs(writer.response_schema, stories.StoryRulePatch)
        self.assertIn("to null", writer.messages[-1].text)
        self.assertIn(extra.detail, reviewer.sources[-1].content)
        scope = stories.RuleTarget(None, True)
        for change in (
            {"corrected_detail": "Overwrite"},
            {"new_details": []},
            {"new_details": [extra, extra]},
            {"acceptance_scenarios": []},
        ):
            with (
                self.subTest(change=change),
                self.assertRaises(ProviderUnavailableError),
            ):
                proposal.model_copy(update=change).apply_rule(self.row, scope)
        missing.status = "conflict"
        self.assertIsNone(
            stories._rule_target(
                QualityReviewError(self.proposal.expand(pointers=True)), self.row
            )
        )

    async def test_full_repair_adding_proof_can_use_last_bounded_recheck(self):
        first = self.proposal.model_copy(deep=True)
        first.gaps[0].location = "/requirements/0/description"
        first.gaps[0].issue = "Description lacks scope."
        second = first.model_copy(deep=True)
        second.gaps[0].issue = "A second condition needs evidence."
        revised = self.row.model_copy(
            update={"description": self.row.description + " Scope."}
        )
        expanded = revised.model_copy(deep=True)
        expanded.acceptance_scenarios.append(
            self.edit.model_copy(
                update={"scenario_id": "REQ-001-SC-12", "given": "The request is new."}
            )
        )
        self.provider.generate.side_effect = [
            _agent_result(first, "first"),
            _agent_result(revised, "revised"),
            _agent_result(second, "second"),
            _agent_result(expanded, "expanded"),
            _agent_result(self.proposal, "third"),
            _agent_result(self.passed, "independent"),
        ]
        result = await self.review()
        self.assertEqual(result.output.acceptance_scenarios[1], self.edit)
        self.assertEqual(
            result.output.acceptance_scenarios[-1], expanded.acceptance_scenarios[-1]
        )
        final = self.provider.generate.await_args.args[0]
        self.assertIs(final.response_schema, stories.IndexedReview)
        self.assertIn(self.edit.scenario_id, str(final.messages))

    async def test_bad_cached_proposal_is_discarded_before_retry(self):
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "pass"),
            _agent_result(self.proposal, "fresh"),
        ]
        await self.review()
        key = next(
            k for k, b in self.storage.values.items() if json.loads(b).get("gaps")
        )
        self.storage.values[key] = b'{"gaps": "invalid"}'
        self.assertEqual((await self.review()).output, self.corrected)
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_incomplete_first_verdict_cannot_use_fast_verification(self):
        self._exercise_all_rules()
        self.proposal.matches.append(
            self.proposal.matches[0].model_copy(
                update={"evidence": "Another rule", "ref": "D0.999"}
            )
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "partial"),
            _agent_result(
                stories.StoryScenarioPatch(acceptance_scenarios=[self.edit]), "writer"
            ),
            _agent_result(self.passed, "pass"),
        ]
        self.assertEqual((await self.review()).output, self.corrected)
        self.assertIs(
            self.provider.generate.await_args_list[1].args[0].response_schema,
            stories.StoryScenarioPatch,
        )

    async def test_later_proposal_preserves_unresolved_scenario_ids(self):
        second = self.proposal.model_copy(deep=True)
        second.gaps[0].issue = "Another outcome needs proof."
        other = self.row.acceptance_scenarios[2].model_copy(
            update={"then": "No notification is sent."}
        )
        second.acceptance_scenarios = [other]
        self.passed.matches.append(
            self.passed.matches[-1].model_copy(
                update={
                    "evidence": other.scenario_id,
                    "ref": "/requirements/0/acceptance_scenarios/2/then",
                }
            )
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(second, "more"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(result.output.acceptance_scenarios[1:3], [self.edit, other])
        final = self.provider.generate.await_args.args[0]
        for row in (self.edit, other):
            self.assertIn(row.scenario_id, str(final.messages))

    async def test_wrong_owner_falls_back_to_independent_scenario_writer(self):
        self._exercise_all_rules()
        self.proposal.acceptance_scenarios = [
            self.edit.model_copy(update={"scenario_id": "REQ-002-SC-02"})
        ]
        patch = stories.StoryScenarioPatch(acceptance_scenarios=[self.edit])
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(patch, "writer"),
            _agent_result(self.passed, "pass"),
        ]
        result = await self.review()
        self.assertEqual(result.output, self.corrected)
        first, writer, last = [
            c.args[0] for c in self.provider.generate.await_args_list
        ]
        self.assertIs(first.response_schema, stories.StoryScenarioReview)
        self.assertIs(writer.response_schema, stories.StoryScenarioPatch)
        self.assertIs(last.response_schema, stories.StoryScenarioReview)
        self.assertIn("TEST_0", str(last.messages))

    async def test_sibling_scenario_cannot_prove_an_edited_outcome(self):
        await self._check_bad_outcome("/requirements/0/acceptance_scenarios/0/then")

    async def test_preconditions_cannot_prove_an_edited_outcome(self):
        await self._check_bad_outcome("/requirements/0/acceptance_scenarios/1/given")

    async def _check_bad_outcome(self, path):
        proof = self.passed.matches[1]
        correction = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=1,
                    evidence=proof.evidence,
                    candidate_location=proof.ref,
                    candidate_quote=self.edit.then,
                    status="covered",
                    explanation="Matched",
                )
            ],
            missing_coverage=[],
        )
        proof.ref = path
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "borrowed"),
            _agent_result(correction, "fix"),
        ]
        result = await self.review()
        self.assertEqual(result.output, self.corrected)
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema,
            ReviewCoveragePatch,
        )

    async def test_proof_of_an_edit_cannot_stand_in_for_an_added_scenario(self):
        added = self.edit.model_copy(
            update={
                "scenario_id": "REQ-001-SC-12",
                "given": "Consent expires while scheduling.",
                "then": "Scheduling is refused.",
            }
        )
        self.proposal.acceptance_scenarios.append(added)
        correction = ReviewCoveragePatch(
            corrections=[],
            missing_coverage=[
                dict(
                    evidence=added.scenario_id,
                    candidate_location="/requirements/0/acceptance_scenarios/11/then",
                    candidate_quote=added.then,
                    status="covered",
                    explanation="Expiration prevents scheduling.",
                )
            ],
        )
        self.provider.generate.side_effect = [
            _agent_result(self.proposal, "proposal"),
            _agent_result(self.passed, "incomplete"),
            _agent_result(correction, "missing"),
        ]
        result = await self.review()
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema,
            ReviewCoveragePatch,
        )
        self.assertEqual(
            result.output.acceptance_scenarios,
            [*self.corrected.acceptance_scenarios, added],
        )
