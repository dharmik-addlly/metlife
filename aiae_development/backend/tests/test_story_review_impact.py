"""Exercise dependency-based review with synthetic evidence and stored verdicts."""

import hashlib
import json
from functools import partial
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    IndexedReview,
    QualityReviewError,
    _candidate_locations,
    review_artifact,
)
from core.v1.services.requirements.generation_service import (
    _check_story_corrections,
    _consequence_checks,
    _stop_story_repairs,
)
from core.v1.services.requirements.story_checks import local_review_reasons
from core.v1.services.requirements.story_generation import PlannedStory, StoryPlan
from core.v1.services.requirements.story_review import (
    _connected,
    _scope,
    story_corrections,
    story_review_instruction,
)
from tests.agent_stream_results import _agent_result, requirements_result
from tests.test_story_patch_review import proof, verdict


class LocalReviewTests(TestCase):
    def test_incomplete_or_unmapped_examples_always_need_review(self):
        row = requirements_result(uuid4()).output.requirements[0]
        row.requirement_type = "functional"
        story = PlannedStory(
            requirement_id=row.requirement_id,
            title=row.title,
            outcome="Verify BR-23.",
            priority="must",
            priority_recommendation=None,
            source_references=row.source_references,
            unresolved_decisions=[],
        )
        plan = StoryPlan(stories=[story], assumptions=[], open_questions=[])
        reasons = partial(local_review_reasons, story, row, plan, {})
        scenario = row.acceptance_scenarios[0]
        scenario.coverage_rationale = "Covers BR-23."
        self.assertIn("unmapped_rule", reasons())
        scenario.then = "Deny access under BR-23."
        self.assertFalse(reasons())
        for obj, field, value, risk in (
            (scenario, "when", " ", "incomplete_coverage"),
            (scenario, "coverage_status", "decision_required", "exception"),
            (scenario, "scenario_type", "permission", "exception"),
            (story, "answer_ids", ["A-1"], "decision"),
            (story, "related_story_ids", ["REQ-002"], "dependency"),
            (story, "source_references", [], "unbound_evidence"),
            (plan, "assumptions", ["Unconfirmed scope."], "unsettled_scope"),
            (row, "dependencies", ["REQ-002"], "dependency"),
            (row, "requirement_type", "control", "control"),
        ):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertIn(risk, reasons())
        row.acceptance_scenarios.append(scenario)
        self.assertIn("incomplete_coverage", reasons())
        row.acceptance_scenarios.pop()
        second = story.model_copy(
            update={
                "requirement_id": "REQ-002",
                "outcome": "Open a record.",
                "related_story_ids": ["REQ-001"],
            }
        )
        third = story.model_copy(
            update={
                "requirement_id": "REQ-003",
                "outcome": "Read history.",
                "related_story_ids": ["REQ-002"],
            }
        )
        plan.stories.extend([second, third])
        self.assertIn("dependency", reasons())
        self.assertEqual(_connected(plan.stories, {0}), {0, 1, 2})
        self.assertEqual(_connected(plan.stories, {2}), {0, 1, 2})


class CorrectionImpactTests(IsolatedAsyncioTestCase):
    def setUp(self):
        source_id = uuid4()
        baseline = requirements_result(source_id)
        self.before = baseline.output
        template = self.before.requirements.pop()
        template.requirement_type = "functional"
        for n in range(1, 14):
            row = template.model_copy(deep=True)
            row.requirement_id = f"REQ-{n:03}"
            row.description = f"View operation {n}."
            for scenario in row.acceptance_scenarios:
                scenario.scenario_id = scenario.scenario_id.replace(
                    "REQ-001", row.requirement_id
                )
            self.before.requirements.append(row)
        rows = self.before.requirements
        rows[4].dependencies = ["REQ-001"]
        rows[5].dependencies = ["REQ-005"]
        for row in rows[5:7]:
            row.description += " Apply BR-42."
        self.after = self.before.model_copy(deep=True)
        ref = f"[brief.md | {uuid4()}]"
        source = AISource(
            source_id,
            "context.md",
            "context_package",
            "text/markdown",
            "# Context Package\n\n## Operations\n\n"
            + "".join(f"- **Supported:** Rule {i} applies. {ref}\n" for i in range(26))
            + f"\n## Source register\n\n- Source: {ref}",
        )
        answers = tuple(
            (str(uuid4()), f"Who can view {i}?", "Assigned reviewer.") for i in range(5)
        )
        self.answers = {a[0] for a in answers}
        self.request = AIRequest(
            "Review.",
            (
                AIMessage("user", "Review baseline."),
                AIMessage("user", "Confirmed replies.", decision_records=answers),
            ),
            (source,),
            type(self.before),
            "fixture",
            "test",
            "medium",
        )
        self.labelled, self.required = _consequence_checks(self.request, self.answers)
        checks = []
        findings = []
        for i, row in enumerate(rows):
            path = f"/requirements/{i}/description"
            for key in (row.requirement_id, f"CHECK_{2 * i + 1}", f"CHECK_{2 * i + 2}"):
                checks.append(proof(key, path, row.description))
            if i < 4:
                scenario = self.after.requirements[i].acceptance_scenarios[0]
                scenario.given = f"Operation {i} exists."
                scenario.then = f"Access to operation {i} is denied."
                if i < 3:
                    scenario.when = f"A user opens operation {i}."
                findings.append(
                    dict(
                        item_key=row.requirement_id,
                        location=f"/requirements/{i}/acceptance_scenarios/0/then",
                        issue="Wrong local outcome.",
                        correction="Check outcome.",
                        severity="material",
                        confidence="high",
                        evidence=f"CHECK_{2 * i + 1}",
                    )
                )
        for key in self.answers:
            checks.append(
                proof(key, "/requirements/7/description", rows[7].description)
            )
        self.error = QualityReviewError(
            ArtifactQualityReview(
                coverage=checks, findings=findings, decision_checks=[]
            )
        )
        self.error.rejected_candidate_hash = hashlib.sha256(
            self.before.model_dump_json().encode()
        ).hexdigest()
        self.error.usage = (baseline,)

    def test_semantic_budget_blocks_repeated_defects_and_bounds_escalation(self):
        repeated = QualityReviewError(self.error.review)
        repeated.rejected_candidate_hash = self.error.rejected_candidate_hash
        self.assertTrue(_stop_story_repairs(repeated, self.error, 1, True))
        self.assertFalse(repeated.retryable_generation)
        revised = QualityReviewError(self.error.review)
        revised.rejected_candidate_hash = "changed"
        self.assertFalse(_stop_story_repairs(revised, self.error, 1, True))
        self.assertTrue(_stop_story_repairs(revised, self.error, 2, True))
        self.assertFalse(revised.retryable_generation)

    def test_large_review_reserves_final_repair_for_verified_scenario_edits(self):
        self.assertFalse(
            _stop_story_repairs(self.error, None, 0, True, large_baseline=True)
        )
        self.assertTrue(
            _stop_story_repairs(self.error, None, 1, True, large_baseline=True)
        )
        scoped = QualityReviewError(self.error.review.model_copy(deep=True))
        scoped.verified_primary = scoped.review.model_copy(update={"findings": []})
        scoped.item_reviews = {"REQ-001": scoped.unresolved}
        self.assertFalse(
            _stop_story_repairs(scoped, None, 1, True, large_baseline=True)
        )
        scoped.review.findings[
            0
        ].location = "/requirements/0/implementation_details/0/detail"
        self.assertTrue(_stop_story_repairs(scoped, None, 1, True, large_baseline=True))

    def corrections(self):
        return story_corrections(
            self.before, self.after, self.error, self.required, labelled=self.labelled
        )

    def test_shared_policy_reopens_both_owners_even_without_a_dependency(self):
        rows = self.before.requirements
        self.assertNotIn(9, _connected(rows, {0}))
        readers = ((24, rows[0].requirement_id), (24, rows[9].requirement_id))
        self.assertIn(9, _connected(rows, {0}, readers))
        work = story_corrections(
            self.before,
            self.after,
            self.error,
            self.required,
            labelled=self.labelled,
            rule_owners=readers,
        )
        self.assertIn(rows[9].requirement_id, work.visible)
        self.assertNotIn("CHECK_19", work.retained)

    async def review(self, reviewer, changes):
        return await _check_story_corrections(
            reviewer, self.request, self.after, changes, self.answers, "medium", []
        )

    async def test_eleven_fields_follow_transitive_dependencies_and_all_answers(self):
        field, visible, _ = _scope(self.before, self.after, self.error)
        self.assertEqual(field, "requirements")
        self.assertEqual(visible, set(range(7)))
        work = self.corrections()
        self.assertEqual(len(work.edits), 11)
        self.assertEqual(set(work.visible.values()), set(range(8)))
        self.assertFalse(work.retained.keys() & {f"CHECK_{i}" for i in range(1, 17)})
        self.assertTrue({f"CHECK_{i}" for i in range(17, 27)} <= work.retained.keys())
        fields = _candidate_locations(self.after.model_dump())
        fresh = [
            p for p in self.error.review.coverage if p.evidence not in work.retained
        ]
        patches = [
            proof(key, path, fields[path]) for key, (path, _) in work.edits.items()
        ]
        provider = AsyncMock()
        provider.generate.return_value = verdict(*fresh, *patches)
        run = partial(
            review_artifact,
            provider,
            review_instruction=story_review_instruction(single=False),
            require_candidate_quotes=True,
            include_generation_contract=False,
            storage=None,
        )
        result = await self.review(run, work)
        provider.generate.assert_awaited_once()
        sent = provider.generate.call_args.args[0]
        visible = json.loads(sent.sources[-1].content)["requirements"]
        self.assertEqual(visible[8:], [None] * 5)
        compact = json.loads(sent.sources[-1].content)
        self.assertEqual(
            compact["source_references_for_all_requirements"],
            self.after.requirements[0].source_references,
        )
        for row in visible[:8]:
            for detail in row["implementation_details"]:
                detail.setdefault("status", "specified")
            for scenario in row["acceptance_scenarios"]:
                scenario.setdefault("coverage_status", "specified")
            row["source_references"] = compact["source_references_for_all_requirements"]
        self.assertEqual(visible[:8], self.after.model_dump()["requirements"][:8])
        expected = (
            self.required
            | work.edits.keys()
            | {r.requirement_id for r in self.before.requirements}
        )
        self.assertCountEqual([p.evidence for p in result.output.coverage], expected)
        for invalid in (fresh[:-1], [*fresh, fresh[-1]]):
            incomplete = AsyncMock(return_value=verdict(*invalid, *patches))
            self.assertIsNone(await self.review(incomplete, work))

    def test_scenario_recheck_retains_exact_rules_but_reopens_affected_examples(self):
        self.error.verified_primary = self.error.review.model_copy(
            update={"findings": []}, deep=True
        )
        self.error.challenge_scope = "verified"
        row = self.error.verified_primary.coverage[1]
        row.candidate_location = "/requirements/0/acceptance_scenarios/0/then"
        row.candidate_quote = self.before.requirements[0].acceptance_scenarios[0].then
        changes = self.corrections()
        self.assertIn("CHECK_2", changes.retained)
        self.assertNotIn("CHECK_1", changes.retained)
        self.assertFalse(self.answers & changes.retained.keys())
        self.assertEqual(len(changes.challenge_rows), 4)
        row.candidate_quote = "stale"
        self.assertIsNone(self.corrections())

    def test_counterexample_rechecks_linked_owners_after_rule_change(self):
        self.after = self.before.model_copy(deep=True)
        self.after.requirements[0].implementation_details[0].detail = "New condition."
        finding = self.error.review.findings[0]
        finding.location = "/requirements/0/implementation_details/0/detail"
        self.error.review.findings = [finding]
        self.error.verified_primary = self.error.review.model_copy(
            update={"findings": []}
        )
        changes = self.corrections()
        self.assertFalse(changes.challenge_rows)
        # REQ-001 -> REQ-005 -> REQ-006 -> shared BR-42 with REQ-007.
        self.assertFalse(
            changes.retained.keys() & {"CHECK_1", "CHECK_9", "CHECK_11", "CHECK_13"}
        )
        self.assertIn("CHECK_17", changes.retained)
        self.assertFalse(self.answers & changes.retained.keys())

    async def test_large_corrected_projection_uses_only_visible_story_pointers(self):
        for candidate in (self.before, self.after):
            candidate.requirements[0].description += " Relevant context." * 1100
        self.error.rejected_candidate_hash = hashlib.sha256(
            self.before.model_dump_json().encode()
        ).hexdigest()
        for check in self.error.review.coverage:
            if check.candidate_location == "/requirements/0/description":
                check.candidate_quote = self.before.requirements[0].description
        changes = self.corrections()
        self.assertEqual(set(changes.visible.values()), set(range(8)))
        provider = AsyncMock()
        run = partial(
            review_artifact,
            provider,
            review_instruction=story_review_instruction(single=False),
            require_candidate_quotes=True,
            include_generation_contract=False,
            parallel_story_check=True,
            retry_invalid_response=False,
        )
        matches = [
            dict(evidence=p.evidence, ref=p.candidate_location)
            for p in self.error.review.coverage
            if p.evidence not in changes.retained
        ]
        matches.extend(
            dict(evidence=key, ref=path) for key, (path, _) in changes.edits.items()
        )

        def response(rows):
            return _agent_result(
                IndexedReview(gaps=[], matches=rows, decision_checks=[]), "proof"
            )

        provider.generate.return_value = response(matches)
        result = await self.review(run, changes)
        sent = provider.generate.call_args.args[0]
        self.assertIs(sent.response_schema, IndexedReview)
        self.assertEqual(
            len(result.output.coverage), len(matches) + len(changes.retained)
        )
        self.assertNotIn("REQ-013", sent.messages[-1].text)
        for bad in (matches[:-1], [*matches, matches[0]]):
            provider.generate.return_value = response(bad)
            self.assertIsNone(await self.review(run, changes))
        hidden = [dict(matches[0], ref="P12"), *matches[1:]]
        provider.generate.return_value = response(hidden)
        self.assertIsNone(await self.review(run, changes))

    async def test_appended_examples_require_fresh_bound_proofs(self):
        story = self.after.requirements[0]
        old = story.acceptance_scenarios[0]
        for i in (8, 9):
            story.acceptance_scenarios.append(
                old.model_copy(
                    update={
                        "scenario_id": f"REQ-001-SC-{i:02}",
                        "scenario_type": "boundary",
                        "then": f"Outcome {i}",
                    }
                )
            )
        changes = self.corrections()
        last = len(story.acceptance_scenarios) - 1
        self.assertEqual(
            changes.edits["REQ-001-SC-09"][0],
            f"/requirements/0/acceptance_scenarios/{last}/then",
        )
        self.assertNotIn("REQ-005", changes.retained)
        self.assertIn("REQ-011", changes.retained)
        story.acceptance_scenarios[-1].scenario_id = "REQ-001-SC-08"
        self.assertIsNone(self.corrections())

    async def test_stale_hidden_owner_proof_requires_complete_review(self):
        changes = self.corrections()
        reviewer = AsyncMock()
        self.after.requirements[10].description += " Changed after scope selection."
        self.assertIsNone(await self.review(reviewer, changes))
        reviewer.assert_not_awaited()

    def test_weak_or_stale_evidence_never_hides_rows(self):
        with patch.object(self.error, "rejected_candidate_hash", "old"):
            self.assertIsNone(self.corrections().visible)
        owner = next(p for p in self.error.review.coverage if p.evidence == "REQ-011")
        with patch.object(owner, "candidate_quote", "Wrong owner"):
            self.assertIsNone(self.corrections().visible)
        decision = self.error.review.coverage[-1]
        with patch.object(decision, "status", "conflict"):
            self.assertIsNone(self.corrections())
        self.required.remove(decision.evidence)
        self.assertIsNone(self.corrections())

    async def test_withdrawal_conflict_cannot_inherit_clean_owner_proof(self):
        scenario = self.after.requirements[10].acceptance_scenarios[0]
        scenario.given = "Approved at 23:00 JST, consent withdrawn at 07:59 JST."
        scenario.when = "Release is retried at 08:00 JST."
        scenario.then = "Send despite withdrawal and erase approval history."
        self.assertIsNone(self.corrections())
        finding = self.error.review.findings[0].model_copy(
            update={
                "item_key": "REQ-011",
                "location": "/requirements/10/acceptance_scenarios/0/then",
                "issue": "Release after withdrawal.",
                "severity": "blocker",
                "correction": (
                    "Cancel across all enquiries immediately, deny retry "
                    "and preserve history."
                ),
                "evidence": "CHECK_21",
            }
        )
        self.error.review.findings.append(finding)
        work = self.corrections()
        self.assertIsNone(work.visible)
        self.assertNotIn("CHECK_21", work.retained)
        reviewer = AsyncMock(side_effect=self.error)
        with self.assertRaises(QualityReviewError):
            await self.review(reviewer, work)
        self.assertIsNone(reviewer.call_args.kwargs["review_rows"])
        self.assertTrue(
            self.answers <= reviewer.call_args.kwargs["required_coverage_ids"]
        )
