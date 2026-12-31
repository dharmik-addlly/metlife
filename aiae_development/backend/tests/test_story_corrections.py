"""Exercise prior proof reuse without trusting edits, ownership or missing checks."""

import hashlib
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import CoverageCheck
from core.v1.services.requirements.generation_service import (
    _checkpoint_digest,
    _consequence_checks,
    _fixed_story_inputs,
    _saved_story_repair,
)
from core.v1.services.requirements.story_review import story_corrections
from tests.agent_stream_results import _agent_result, requirements_result


class StoryCorrectionTests(TestCase):
    def setUp(self):
        ref = f"[brief.md | {uuid4()}]"
        context = (
            "# Context Package\n\n## Actions\n\n"
            + "".join(
                f"- **Supported:** Rule {i} must be checked. {ref}\n"
                for i in range(1, 16)
            )
            + f"\n## Source register\n\n- Source: {ref}"
        )
        source = AISource(
            uuid4(), "brief.md", "context_package", "text/markdown", context
        )
        base = requirements_result(source.artifact_id)
        self.before = base.output
        self.request = AIRequest(
            "Review.", (), (source,), type(self.before), "fixture", "test", "medium"
        )
        _, self.required = _consequence_checks(self.request, set())
        self.assertEqual(len(self.required), 15)
        first = self.before.requirements[0]
        for i in (2, 3):
            story = first.model_copy(deep=True)
            story.requirement_id = f"REQ-{i:03d}"
            story.dependencies = [first.requirement_id]
            story.description = f"Check the conditions for operation {i}."
            for j, scenario in enumerate(story.acceptance_scenarios, 1):
                scenario.scenario_id = f"{story.requirement_id}-SC-{j:02d}"
            self.before.requirements.append(story)
        self.after = self.before.model_copy(deep=True)
        self.after.requirements[0].acceptance_scenarios[0].then = "No action is taken."
        self.path = "/requirements/0/acceptance_scenarios/0/then"
        self.failure = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    CoverageCheck(
                        evidence=f"CHECK_{n}",
                        candidate_location=f"/requirements/{n % 3}/description",
                        candidate_quote=self.before.requirements[n % 3].description,
                        status="covered",
                        explanation="Confirmed.",
                    )
                    for n in range(1, 16)
                ],
                decision_checks=[],
                findings=[
                    dict(
                        item_key="REQ-001",
                        location=self.path,
                        issue="Wrong outcome.",
                        evidence="Rule 3",
                        correction="Check blocked behavior.",
                        confidence="high",
                        severity="blocker",
                    )
                ],
            )
        )
        self.failure.usage = (base,)

    def plan(self):
        return story_corrections(self.before, self.after, self.failure, self.required)

    def test_rejected_checkpoint_restores_only_the_exact_draft_for_repair(self):
        pending = {
            "key": "review",
            "verified": False,
            "draft": self.before.model_dump(mode="json"),
            "rejection": self.failure.review.model_dump(mode="json"),
        }
        pending["digest"] = _checkpoint_digest(pending)
        saved, failure = _saved_story_repair(pending, self.before, "review")
        self.assertEqual(saved.output, self.before)
        self.assertEqual(set(failure.item_reviews), {"REQ-001"})
        self.assertEqual(failure.review.findings, self.failure.review.findings)
        self.assertEqual(
            _saved_story_repair(pending, self.after, "review"), (None, None)
        )
        self.assertEqual(
            _saved_story_repair(pending, self.before, "other"), (None, None)
        )
        pending["rejection"]["findings"][0]["correction"] = "Changed"
        self.assertEqual(
            _saved_story_repair(pending, self.before, "review"), (None, None)
        )

    def test_rule_citation_rechecks_only_the_new_example_with_fresh_outcome_proof(self):
        failure = self.failure
        failure.rejected_candidate_hash = hashlib.sha256(
            self.before.model_dump_json().encode()
        ).hexdigest()
        failure.challenge_scope = "same-context"
        primary = failure.review.model_copy(update={"findings": []}, deep=True)
        for index, story in enumerate(self.before.requirements):
            primary.coverage.append(
                CoverageCheck(
                    evidence=story.requirement_id,
                    candidate_location=f"/requirements/{index}/description",
                    candidate_quote=story.description,
                    status="covered",
                    explanation="Confirmed.",
                )
            )
        failure.verified_primary = primary
        rule = "/requirements/0/implementation_details/0"
        target = "/requirements/0/acceptance_scenarios"
        finding = failure.review.findings[0]
        finding.location = rule
        finding.correction = f"Add a scenario in {target} for missing consent."
        finding.severity = "material"
        failure.review.coverage.append(
            CoverageCheck(
                evidence=finding.evidence,
                candidate_location=rule,
                status="missing",
                explanation="Missing example.",
            )
        )
        self.after = self.before.model_copy(deep=True)
        cases = self.after.requirements[0].acceptance_scenarios
        path = f"{target}/{len(cases)}"
        new = cases[0].model_copy(
            update={"scenario_id": "REQ-001-SC-99", "then": "Keep the request pending."}
        )
        cases.append(new)
        delta = self.plan()
        self.assertEqual(delta.challenge_rows, (path,))
        self.assertEqual(delta.edits, {new.scenario_id: (path + "/then", "")})
        self.assertEqual(len(delta.retained), len(self.required))
        for bad in (
            f"Add a scenario in {target} and change /requirements/1/description.",
            "Add a scenario in /requirements/1/acceptance_scenarios.",
        ):
            finding.correction = bad
            self.assertIsNone(self.plan())

    def test_resumed_counterexample_keeps_only_verified_unchanged_proofs(self):
        self.failure.rejected_candidate_hash = hashlib.sha256(
            self.before.model_dump_json().encode()
        ).hexdigest()
        self.failure.review.findings[0].severity = "material"
        primary = self.failure.review.model_copy(update={"findings": []}, deep=True)
        for index, story in enumerate(self.before.requirements):
            primary.coverage.append(
                CoverageCheck(
                    evidence=story.requirement_id,
                    candidate_location=f"/requirements/{index}/description",
                    candidate_quote=story.description,
                    status="covered",
                    explanation="Confirmed.",
                )
            )
        self.failure.verified_primary = primary

        pending = {
            "key": "review",
            "verified": False,
            "draft": self.before.model_dump(mode="json"),
            "rejection": self.failure.review.model_dump(mode="json"),
            "verified_primary": primary.model_dump(mode="json"),
        }
        pending["digest"] = _checkpoint_digest(pending)
        _, restored = _saved_story_repair(pending, self.before, "review")
        self.assertEqual(restored.verified_primary, primary)
        delta = story_corrections(
            self.before, self.after, restored, self.required, resumed=True
        )
        self.assertEqual(len(delta.retained), 10)
        pending["verified_primary"]["coverage"][0]["candidate_quote"] = "Changed"
        self.assertEqual(
            _saved_story_repair(pending, self.before, "review"), (None, None)
        )

        def plan():
            return story_corrections(
                self.before, self.after, self.failure, self.required, resumed=True
            )

        delta = plan()
        self.assertEqual(len(delta.retained), 10)
        self.assertEqual(delta.challenge_rows, (self.path.rpartition("/")[0],))
        self.assertEqual(delta.edits["EDIT-1"][0], self.path)
        self.assertIsNone(delta.visible)
        prior_edit = CoverageCheck(
            evidence="EDIT-1",
            candidate_location=self.path,
            candidate_quote=self.before.requirements[0].acceptance_scenarios[0].then,
            status="covered",
            explanation="Confirmed.",
        )
        primary.coverage.append(prior_edit)
        self.assertEqual(plan(), delta)
        with patch.object(prior_edit, "candidate_quote", "Old value"):
            self.assertIsNone(plan())
        primary.coverage.append(prior_edit)
        self.assertIsNone(plan())
        primary.coverage = primary.coverage[:-2]
        case = self.before.requirements[1].acceptance_scenarios[0]
        added = CoverageCheck(
            evidence=case.scenario_id,
            candidate_location="/requirements/1/acceptance_scenarios/0/then",
            candidate_quote=case.then,
            status="covered",
            explanation="Confirmed.",
        )
        primary.coverage.append(added)
        self.assertEqual(plan(), delta)
        with patch.object(added, "evidence", "REQ-002-SC-99"):
            self.assertIsNone(plan())
        with patch.object(added, "evidence", "REQ-003-SC-01"):
            self.assertIsNone(plan())
        primary.coverage.pop()
        with patch.object(primary.coverage[0], "candidate_quote", "Stale"):
            self.assertIsNone(plan())
        with patch.object(self.failure, "rejected_candidate_hash", "Stale"):
            self.assertIsNone(plan())
        with patch.object(self.after.requirements[1], "dependencies", []):
            self.assertIsNone(plan())
        with patch.object(primary, "coverage", primary.coverage[:-1]):
            self.assertIsNone(plan())
        with patch.object(primary, "findings", self.failure.review.findings):
            self.assertIsNone(plan())
        with patch.object(
            self.failure.review.findings[0], "location", "/requirements/1"
        ):
            self.assertIsNone(plan())
        self.after = self.before.model_copy(deep=True)
        self.after.requirements[0].implementation_details[
            0
        ].detail = "Check the precise condition."
        self.failure.review.findings[
            0
        ].location = "/requirements/0/implementation_details/0/detail"
        rule = plan()
        self.assertEqual(len(rule.retained), 10)
        self.assertFalse(rule.challenge_rows)
        self.assertEqual(
            rule.edits["EDIT-1"][0], self.failure.review.findings[0].location
        )
        self.after.requirements[0].implementation_details[0].area = "Changed scope"
        self.assertIsNone(plan())
        del self.failure.verified_primary
        self.assertIsNone(plan())

    def test_reuses_only_unchanged_owner_proofs_and_keeps_full_evidence(self):
        work = self.plan()
        self.assertEqual(len(work.retained), 10)
        scoped, pending = _consequence_checks(
            self.request, set(), retained=set(work.retained)
        )
        self.assertEqual(pending, {f"CHECK_{i}" for i in range(3, 16, 3)})
        self.assertEqual(work.edits["EDIT-1"][0], self.path)
        for n in range(1, 16):
            self.assertIn(f"Rule {n} must be checked.", scoped.sources[0].content)
            self.assertEqual(f"[CHECK_{n}]" in scoped.sources[0].content, n % 3 == 0)

    def test_appended_detail_requires_a_bound_gap_and_a_fresh_field_proof(self):
        story = self.after.requirements[0]
        index = len(story.implementation_details)
        story.implementation_details.append(
            story.implementation_details[0].model_copy(
                update={"detail": "A stopped run requires a reason."}
            )
        )
        self.failure.rejected_candidate_hash = hashlib.sha256(
            self.before.model_dump_json().encode()
        ).hexdigest()
        labelled, _ = _consequence_checks(self.request, set())

        def plan():
            return story_corrections(
                self.before, self.after, self.failure, self.required, labelled=labelled
            )

        self.assertIsNone(plan())
        self.failure.review.findings[
            0
        ].location = "/requirements/0/implementation_details"
        work = plan()
        path = f"/requirements/0/implementation_details/{index}/detail"
        self.assertEqual(work.edits["EDIT-1"], (path, ""))
        self.assertEqual(work.edits["EDIT-2"][0], self.path)
        self.assertEqual(len(work.retained), 10)
        fresh = self.failure.review.model_copy(update={"findings": []}, deep=True)
        fresh.coverage.append(
            CoverageCheck(
                evidence="EDIT-2",
                status="covered",
                candidate_location=self.path,
                candidate_quote="No action is taken.",
                explanation="Rechecked.",
            )
        )
        result = _agent_result(fresh, "review")
        self.assertIsNone(work.verified(result))
        fresh.coverage.append(
            CoverageCheck(
                evidence="EDIT-1",
                status="covered",
                candidate_location=path,
                candidate_quote=story.implementation_details[index].detail,
                explanation="Rechecked.",
            )
        )
        self.assertIsNotNone(work.verified(result))
        with patch.object(self.failure, "rejected_candidate_hash", "stale"):
            self.assertIsNone(plan())
        story.dependencies = ["REQ-002"]
        self.assertIsNone(plan())

    def test_changed_authority_or_unproven_edits_force_full_review(self):
        original = self.after.model_copy(deep=True)
        story = self.after.requirements[0]
        for name, value in (
            ("dependencies", ["REQ-003"]),
            ("title", "Reassigned"),
            ("source_references", [str(uuid4())]),
        ):
            with self.subTest(field=name):
                self.after.requirements[0] = story.model_copy(update={name: value})
                self.assertIsNone(self.plan())
        self.after = original
        self.after.requirements[0].acceptance_scenarios[
            0
        ].coverage_status = "decision_required"
        self.assertIsNone(self.plan())
        self.after.requirements[0].acceptance_scenarios[0].coverage_status = "specified"
        self.after.requirements[2].implementation_details[
            0
        ].detail = "An unrequested change."
        self.assertIsNone(self.plan())

    def test_formal_answers_require_fresh_checks_even_on_unchanged_owners(self):
        key = str(uuid4())
        record = (key, "Who can inspect the result?", "Only the assigned reviewer.")
        messages = (
            AIMessage("user", "Generate."),
            AIMessage("user", "Recorded reply", decision_records=(record,)),
        )
        request = replace(self.request, messages=messages)
        self.assertTrue(_fixed_story_inputs(messages))
        labelled, required = _consequence_checks(request, {key})
        proof = self.failure.review.coverage[0].model_copy(update={"evidence": key})
        self.failure.review.coverage.append(proof)
        work = story_corrections(
            self.before, self.after, self.failure, required, labelled=labelled
        )
        self.assertNotIn(key, work.retained)
        focused, pending = _consequence_checks(
            request, {key}, retained=set(work.retained)
        )
        self.assertEqual(pending, required - work.retained.keys())
        self.assertIn(key, pending)
        self.assertIn(messages[1], focused.messages)
        proof.status = "conflict"
        self.assertIsNone(
            story_corrections(
                self.before, self.after, self.failure, required, labelled=labelled
            )
        )

    def test_notes_or_ambiguous_replies_prevent_reuse(self):
        start = AIMessage("user", "Generate.")
        record = (str(uuid4()), "Which users?", "Assigned users.")
        reply = AIMessage("user", "Recorded", decision_records=(record,))
        self.assertTrue(_fixed_story_inputs((start,)))
        for extra in (
            AIMessage("user", "A new condition"),
            reply,
            replace(reply, decision_records=(("CHECK_1", record[1], record[2]),)),
            replace(reply, decision_records=((str(uuid4()), record[1], " "),)),
        ):
            with self.subTest(extra=extra):
                self.assertFalse(_fixed_story_inputs((start, reply, extra)))

    def test_recovered_citation_rechecks_shared_owners_and_every_source_occurrence(
        self,
    ):
        source = self.request.sources[0]
        text = source.content.replace("Rule 1 ", "Rule 1 (EX-17) ").replace(
            "Rule 4 ", "Rule 4 (EX-17) "
        )
        labelled, required = _consequence_checks(
            replace(self.request, sources=(replace(source, content=text),)), set()
        )
        for doc in (self.before, self.after):
            doc.requirements[2].implementation_details[0].detail += " See EX-17."
        self.after.requirements[0].acceptance_scenarios[0].then += " See EX-17."
        self.assertIsNone(self.plan())
        plan = story_corrections(
            self.before, self.after, self.failure, required, labelled=labelled
        )
        self.assertEqual(set(plan.retained), {"CHECK_7", "CHECK_10", "CHECK_13"})

    def test_missing_or_internal_citation_cannot_be_treated_as_a_source_link(self):
        source = self.request.sources[0]
        text = source.content.replace("Rule 1 ", "Rule 1 (REQ-003, TC-002) ")
        labelled, required = _consequence_checks(
            replace(self.request, sources=(replace(source, content=text),)), set()
        )
        for token in ("EX-88", "REQ-003", "REQ-003-SC-01", "TC-002"):
            with self.subTest(token=token):
                self.after.requirements[0].acceptance_scenarios[
                    0
                ].then = f"See {token}."
                self.assertIsNone(
                    story_corrections(
                        self.before,
                        self.after,
                        self.failure,
                        required,
                        labelled=labelled,
                    )
                )

    def test_missing_duplicate_or_stale_prior_proof_cannot_be_reused(self):
        rows = self.failure.review.coverage
        old = rows.pop()
        self.assertIsNone(self.plan())
        rows.extend([old, old])
        self.assertIsNone(self.plan())
        rows.pop()
        rows[0].candidate_quote = "Stale proof"
        self.assertNotIn("CHECK_1", self.plan().retained)
        rows[1].status = "conflict"
        self.assertNotIn("CHECK_2", self.plan().retained)

    def test_findings_invalidate_otherwise_unchanged_proofs_and_drop_old_handles(self):
        self.failure.review.findings[0].evidence = "Conflicts with CHECK_1."
        prior = self.failure.review.coverage[1]
        prior.candidate_reference = "R0000000000-1"
        plan = self.plan()
        self.assertNotIn("CHECK_1", plan.retained)
        self.assertIsNone(plan.retained["CHECK_2"].candidate_reference)
        self.assertIsNotNone(prior.candidate_reference)

    def second_gap(self):
        self.path = "/requirements/0/implementation_details/0/detail"
        old = self.before.requirements[0].implementation_details[0].detail
        self.after = self.before.model_copy(deep=True)
        new = old + " Log rejected requests."
        self.after.requirements[0].implementation_details[0].detail = new
        first = self.failure.review
        first.findings[0].location = self.path
        first.findings[0].evidence = "CHECK_6: Missing audit."
        first.coverage[2].candidate_location = self.path
        first.coverage[2].candidate_quote = old
        work = self.plan()
        review = first.model_copy(deep=True)
        review.coverage = [
            p for p in review.coverage if p.evidence not in work.retained
        ]
        gap = review.coverage[0]
        self.assertEqual(gap.evidence, "CHECK_3")
        gap.status, gap.candidate_quote = "missing", None
        review.findings[0].evidence = "CHECK_3: Missing limit."
        for i, row in enumerate(self.after.requirements):
            review.coverage.append(
                first.coverage[2].model_copy(
                    update={
                        "evidence": row.requirement_id,
                        "candidate_location": f"/requirements/{i}/description",
                        "candidate_quote": row.description,
                    }
                )
            )
        review.coverage.append(
            first.coverage[2].model_copy(
                update={"evidence": "EDIT-1", "candidate_quote": new}
            )
        )
        error = QualityReviewError(review)
        error.usage = (_agent_result(review, "second"),)
        error.rejected_candidate_hash = hashlib.sha256(
            self.after.model_dump_json().encode()
        ).hexdigest()
        return work, error

    def test_second_repair_keeps_exact_proofs_and_rechecks_the_changed_owner(self):
        work, error = self.second_gap()
        retained = work.followup_proofs(error, self.after, self.required)
        self.assertEqual(len(retained), 10)
        final = self.after.model_copy(deep=True)
        final.requirements[0].implementation_details[0].detail += " Enforce a limit."
        self.assertIsNone(story_corrections(self.after, final, error, self.required))
        next_review = story_corrections(
            self.after, final, error, self.required, carried=retained
        )
        self.assertEqual(set(next_review.retained), set(work.retained))
        self.assertEqual(next_review.edits["EDIT-1"][0], self.path)
        self.assertNotIn("CHECK_3", next_review.retained)
        self.assertEqual(len(error.review.coverage), 9)

    def test_unproven_or_nonlocal_followup_cannot_reuse_earlier_proofs(self):
        work, error = self.second_gap()
        rows = error.review.coverage
        for obj, field, value in (
            (error, "rejected_candidate_hash", "stale"),
            (error, "usage", ()),
            (error.review, "coverage", rows + [rows[1]]),
            (error.review, "coverage", rows[:-1]),
            (error.review, "findings", error.review.findings * 2),
            (error.review.findings[0], "item_key", "REQ-002"),
            (error.review.findings[0], "evidence", "CHECK_6: Same unresolved gap."),
            (rows[0], "status", "conflict"),
            (rows[0], "candidate_location", "/requirements/1/description"),
            (rows[1], "evidence", "CHECK_999"),
            (rows[1], "status", "missing"),
            (rows[-1], "candidate_quote", "Old value"),
            (rows[-1], "candidate_location", "/requirements/2/description"),
            (work.retained["CHECK_1"], "candidate_quote", "Stale"),
        ):
            with self.subTest(field=field), patch.object(obj, field, value):
                self.assertFalse(work.followup_proofs(error, self.after, self.required))

    def test_requires_fresh_proof_at_the_changed_field_before_merging(self):
        plan = self.plan()
        fresh = ArtifactQualityReview(
            coverage=[
                p
                for p in self.failure.review.coverage
                if p.evidence not in plan.retained
            ],
            decision_checks=[],
            findings=[],
        )
        result = _agent_result(fresh, "review")
        self.assertIsNone(plan.verified(result))
        proof = CoverageCheck(
            evidence="EDIT-1",
            candidate_location="/requirements/2/description",
            candidate_quote="No action is taken.",
            status="covered",
            explanation="Updated.",
        )
        result.output.coverage.append(proof)
        self.assertIsNone(plan.verified(result))
        proof.candidate_location = self.path
        merged = plan.verified(result)
        self.assertEqual(len(merged.output.coverage), 16)
        self.assertEqual(len(result.output.coverage), 6)
        self.assertEqual(merged.input_token_count, result.input_token_count)
        self.assertNotEqual(merged.response_hash, result.response_hash)
        fresh_proof = plan.retained["CHECK_1"].model_copy(update={"explanation": "New"})
        result.output.coverage.append(fresh_proof)
        merged = plan.verified(result)
        self.assertEqual(len(merged.output.coverage), 16)
        self.assertIn(fresh_proof, merged.output.coverage)
