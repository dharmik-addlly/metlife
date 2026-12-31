"""Verify independent worksheet obligations and scoped proof completeness."""

import asyncio
from dataclasses import replace
from functools import partial
from hashlib import sha256
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    IndexedReview,
    ReviewFinding,
)
from core.v1.services.requirements.generation_service import _consequence_checks
from core.v1.services.requirements.story_coverage import (
    EarlyDomainReviews,
    _merge_overlapping_domains,
    _resolve_unowned_gaps,
    _restore_checks,
    _review_messages,
    _unchanged_case_proofs,
    _worksheet_checks,
    review_domains,
    verify_cases,
    verify_worksheet_review,
)
from core.v1.services.requirements.story_review import counterexample_corrections
from tests.agent_stream_results import requirements_result
from tests.test_story_patch_review import proof, verdict
from utils.v1.errors import ProviderUnavailableError


class StoryCoverageTests(IsolatedAsyncioTestCase):
    def setUp(self):
        uid = uuid4()
        self.candidate = requirements_result(uid).output
        rows = [f"Rule {i}." for i in range(64)]
        rows.append("T09: Action: Cancel at 07:59 · Expected: No send at 08:00.")
        text = (
            "# Context Package\n\n## Rules\n\n"
            + "".join(f"- **Supported:** {row} [source 1]\n" for row in rows)
            + f"\n## Source register\n\n- Source: [source 1] [brief | {uid}]"
        )
        source = AISource(uid, "ctx", "context_package", "text/markdown", text)
        request = AIRequest(
            "Review", (), (source,), type(self.candidate), "test", "v1", "low"
        )
        self.original = request
        self.request, self.keys = _consequence_checks(request, set())

    async def test_early_groups_reuse_exact_owners_and_recheck_changed_stories(self):
        story = self.candidate.requirements[0]
        for n in range(2, 9):
            self.candidate.requirements.append(
                story.model_copy(update={"requirement_id": f"REQ-{n:03}"}, deep=True)
            )
        rows = self.candidate.requirements
        rows[7].acceptance_scenarios[0].given = "T09 begins."
        ids = tuple(row.requirement_id for row in rows)
        owners = tuple((n, ids[0]) for n in range(4, 32)) + tuple(
            (n, ids[7]) for n in range(32, 70)
        )
        seen = []

        async def reviewer(part, candidate, **kwargs):
            visible = kwargs["review_rows"]
            seen.append(visible)
            keys = kwargs["required_coverage_ids"]
            i = min(visible["requirements"]) if visible else 0
            if kwargs["story_case_keys"]:
                scenario = candidate.requirements[i].acceptance_scenarios[0]
                return verdict(
                    *(
                        proof(
                            k,
                            f"/requirements/{i}/acceptance_scenarios/0/given",
                            scenario.given,
                        )
                        for k in keys
                    )
                )
            return verdict(
                *(
                    proof(
                        k,
                        f"/requirements/{i}/description",
                        candidate.requirements[i].description,
                    )
                    for k in keys
                )
            )

        for changed in (False, True):
            seen.clear()
            early = EarlyDomainReviews(reviewer, self.request, self.keys)
            self.addAsyncCleanup(early.aclose)
            early.offer(ids, owners, {row.requirement_id: row for row in rows[:4]})
            await asyncio.sleep(0)
            self.assertEqual(seen, [{"requirements": {0}}])
            final = self.candidate.model_copy(deep=True)
            if changed:
                final.requirements[0].description += " A new condition."
            checked = await review_domains(
                reviewer, self.request, final, self.keys, owners, early=early
            )
            self.assertEqual(seen.count({"requirements": {0}}), 1 + changed)
            self.assertIn(None, seen)
            self.assertEqual(
                {row.evidence for row in checked.output.coverage},
                self.keys | set(ids) | {"T09"},
            )

    def test_individual_cells_and_timed_sequence(self):
        self.assertEqual(len(self.keys), 67)
        self.assertTrue({"CHECK_65", "CHECK_65_1", "CHECK_65_2"} <= self.keys)
        scenario = self.candidate.requirements[0].acceptance_scenarios[0]
        scenario.given = "T09 starts at 07:59."
        scenario.then = "No send."
        path = "/requirements/0/acceptance_scenarios/0/then"
        with self.assertRaises(QualityReviewError):
            verify_cases(
                self.request, self.candidate, verdict(proof("T09", path, scenario.then))
            )
        scenario.then = "No send at 08:00:00."
        verify_cases(
            self.request, self.candidate, verdict(proof("T09", path, scenario.then))
        )
        with self.assertRaises(QualityReviewError):
            verify_cases(
                self.request,
                self.candidate,
                verdict(proof("CHECK_65_2", "/requirements/0/description", "A label")),
            )

    async def test_misplaced_citations_are_rechecked_without_rewriting_scenarios(self):
        story = self.candidate.requirements[0]
        self.candidate.requirements.append(
            story.model_copy(
                update={"requirement_id": "REQ-002", "acceptance_scenarios": []}
            )
        )
        scenario = story.acceptance_scenarios[0]
        scenario.given = "T09 starts at 07:59."
        scenario.then = "No send at 08:00."
        keys = {"T09", "CHECK_65", "CHECK_65_1", "CHECK_65_2"}
        original = verdict(
            proof("CHECK_1", "/requirements/0/description", story.description),
            *(
                proof(key, "/requirements/0/description", story.description)
                for key in keys
            ),
        )
        provider = AsyncMock()
        review = partial(
            review_artifact,
            provider,
            require_candidate_quotes=True,
            retry_invalid_response=False,
        )

        async def check(ref):
            provider.generate.return_value = replace(
                original,
                output=IndexedReview(
                    matches=[dict(evidence=key, ref=ref) for key in keys],
                    gaps=[],
                    decision_checks=[],
                ),
            )
            return await verify_worksheet_review(
                review, self.request, self.candidate, original
            )

        result = await check("T0.0")
        self.assertEqual(result.output.coverage[0], original.output.coverage[0])
        self.assertEqual(len(result.output.coverage), 5)
        verify_cases(self.request, self.candidate, result)
        with self.assertRaises(InvalidReviewResponseError):
            await check("T0.1")
        provider.generate.reset_mock()
        scenario.then = "No send."
        with self.assertRaises(QualityReviewError):
            await check("T0.0")
        provider.generate.assert_not_awaited()

    def test_exact_outcomes_require_their_own_scenario_and_behavioral_verdict(self):
        scenario = self.candidate.requirements[0].acceptance_scenarios[0]
        scenario.given = "T09 starts at 07:59."
        scenario.then = "Route: S3\nConfidence: 0.92\nShow the result."
        inventory = {
            "T09": "- **Supported:** T09: Route: S3 · Confidence: 0.92 · "
            "Expected: Show the result. [source 1] "
            "[CHECK_1_1,CHECK_1_2,CHECK_1_3] [CHECK_1]"
        }
        bindings = dict.fromkeys(
            ("T09", "CHECK_1", "CHECK_1_1", "CHECK_1_2", "CHECK_1_3"), "T09"
        )
        derived = _worksheet_checks(self.candidate, bindings, inventory)
        self.assertEqual(set(derived), {"T09", "CHECK_1_1", "CHECK_1_2"})
        other = scenario.model_copy(update={"given": "Another enquiry", "then": "T09"})
        self.candidate.requirements[0].acceptance_scenarios.append(other)
        self.assertFalse(_worksheet_checks(self.candidate, bindings, inventory))
        self.candidate.requirements[0].acceptance_scenarios.pop()
        path = "/requirements/0/acceptance_scenarios/0/then"
        review = verdict(
            proof("CHECK_1", path, scenario.then),
            proof("CHECK_1_3", path, scenario.then),
        ).output
        _restore_checks(review, derived)
        self.assertCountEqual([item.evidence for item in review.coverage], bindings)
        self.assertEqual(review.coverage[-1].candidate_quote, scenario.then)
        review = verdict(
            proof("CHECK_1", path, scenario.then),
            proof("CHECK_1_3", path, scenario.then),
        ).output
        review.coverage[-1].status = "missing"
        _restore_checks(review, derived)
        self.assertEqual(
            next(row.status for row in review.coverage if row.evidence == "T09"),
            "missing",
        )
        review = verdict(proof("CHECK_1", path, scenario.then)).output
        review.coverage[0].status = "conflict"
        _restore_checks(review, derived)
        self.assertTrue(all(row.status == "conflict" for row in review.coverage))
        scenario.then = "Route: S3. Confidence: 0.92. Show the result."
        self.assertEqual(
            set(_worksheet_checks(self.candidate, bindings, inventory)), set(derived)
        )
        scenario.then = "Route: S3. Confidence: 0.921. Route: S1."
        self.assertEqual(
            set(_worksheet_checks(self.candidate, bindings, inventory)), {"T09"}
        )
        scenario.then = "Route: S3\nConfidence: 0.60\nShow the result."
        self.assertNotIn(
            "CHECK_1_2", _worksheet_checks(self.candidate, bindings, inventory)
        )
        scenario.then = "Route: S3\nRoute: S1\nConfidence: 0.92"
        self.assertNotIn(
            "CHECK_1_1", _worksheet_checks(self.candidate, bindings, inventory)
        )
        scenario.given += " T10"
        self.assertFalse(
            _worksheet_checks(self.candidate, bindings, {**inventory, "T10": ""})
        )

    def test_shared_fixture_needs_one_exact_complete_result_and_its_own_verdict(self):
        story = self.candidate.requirements[0]
        original = story.acceptance_scenarios[0]
        original.given = "Fixture T09 is ready."
        original.then = "State: Ready | Outcome: Save the result."
        later = original.model_copy(
            update={
                "scenario_id": "REQ-001-SC-90",
                "then": "The record remains visible.",
            }
        )
        story.acceptance_scenarios.append(later)
        inventory = {
            "T09": "- **Supported:** T09: State: Ready · Outcome: Save the result. "
            "[source 1] [CHECK_1_1,CHECK_1_2] [CHECK_1]"
        }
        bindings = dict.fromkeys(("T09", "CHECK_1", "CHECK_1_1", "CHECK_1_2"), "T09")
        derived = _worksheet_checks(self.candidate, bindings, inventory)
        self.assertEqual(derived.keys(), {"T09", "CHECK_1_1", "CHECK_1_2"})
        other = verdict(
            proof("CHECK_1", "/requirements/0/acceptance_scenarios/1/then", later.then)
        ).output
        with self.assertRaises(InvalidReviewResponseError):
            _restore_checks(other, derived)
        later.then = original.then
        self.assertFalse(_worksheet_checks(self.candidate, bindings, inventory))
        later.then = "The record remains visible."
        original.then += " The state can change."
        self.assertFalse(_worksheet_checks(self.candidate, bindings, inventory))

    def test_overlapping_rule_groups_keep_every_reader_and_verdict(self):
        groups = [({1: {"A"}}, {0, 1}), ({2: {"B"}}, {1, 2}), ({3: {"C"}}, {3})]
        _merge_overlapping_domains(groups, ["one", "two", "three"], ["s"] * 4)
        self.assertEqual(groups, [({1: {"A"}, 2: {"B"}}, {0, 1, 2}), ({3: {"C"}}, {3})])
        full = [({1: {"A"}}, {0, 1}), ({2: {"B"}}, {1, 2})]
        _merge_overlapping_domains(full, ["one", "two"], ["s"] * 3)
        self.assertEqual(len(full), 2)

    def test_case_reuse_requires_unchanged_scenario_and_policy(self):
        old = self.candidate.model_copy(deep=True)
        story = old.requirements[0]
        scenario = story.acceptance_scenarios[0]
        scenario.given = "T09 starts at 07:59."
        scenario.then = "No send at 08:00."
        story.acceptance_scenarios.append(
            scenario.model_copy(
                update={"scenario_id": "REQ-001-SC-99", "given": "T10 begins."}
            )
        )
        new = old.model_copy(deep=True)
        new.requirements[0].acceptance_scenarios[-1].then = "Keep the draft."
        keys = {"T09", "CHECK_65", "CHECK_65_1", "CHECK_65_2"}
        review = verdict(
            *(
                proof(key, "/requirements/0/acceptance_scenarios/0/then", scenario.then)
                for key in keys
            )
        )
        lines = self.request.sources[0].content.splitlines()
        number = next(i for i, line in enumerate(lines, 1) if "T09:" in line)

        def retained(readers=None):
            return _unchanged_case_proofs(
                (self.request, review.output),
                self.request,
                old,
                new,
                {number: keys, number + 1: {"T10"}},
                [*lines[:number], "- **Supported:** T10: Test"],
                keys,
                readers=readers,
            )

        self.assertEqual(set(retained()), {number})
        independent = story.model_copy(deep=True)
        independent.requirement_id = "REQ-002"
        for index, row in enumerate(independent.acceptance_scenarios, 1):
            row.scenario_id = f"REQ-002-SC-{index:02d}"
            row.given = "Separate operation."
        old.requirements.append(independent)
        new.requirements.append(independent.model_copy(deep=True))
        new.requirements[1].acceptance_scenarios[0].then = "One more check."
        self.assertEqual(set(retained()), {number})
        new.requirements[1].implementation_details[0].detail += " New condition."
        self.assertFalse(retained())
        self.assertEqual(set(retained({number: {0}})), {number})
        self.assertFalse(retained({number: {0, 1}}))
        new.requirements[1].dependencies.append("REQ-001")
        self.assertFalse(retained({number: {0}}))
        new.requirements[1].dependencies = independent.dependencies.copy()
        new.requirements[1].acceptance_scenarios[0].given = "T09 starts again."
        self.assertFalse(retained({number: {0, 1}}))
        new.requirements.pop()
        old.requirements.pop()
        added = scenario.model_copy(
            update={"scenario_id": "REQ-001-SC-100", "given": "New independent input."}
        )
        new.requirements[0].acceptance_scenarios.append(added)
        self.assertEqual(set(retained()), {number})
        added.given = "New outcome for T09."
        self.assertFalse(retained())
        new.requirements[0].acceptance_scenarios.pop()
        new.requirements[0].description += " Policy changed."
        self.assertFalse(retained())
        new.requirements[0].description = story.description
        new.requirements[0].acceptance_scenarios[0].then = "Send at 08:00."
        self.assertFalse(retained())

    def test_counterexample_retry_reuses_only_unchanged_worksheet_rows(self):
        source = self.original.sources[0]
        source = replace(
            source,
            content=source.content.replace(
                "\n## Source register",
                "- **Supported:** T10: Action: Stop · Expected: No send. [source 1]\n"
                "\n## Source register",
            ),
        )
        labelled, required = _consequence_checks(
            replace(self.original, sources=(source,)), {"T09", "T10"}
        )
        before = self.candidate
        story = before.requirements[0]
        story.acceptance_scenarios[1].given = "T10 begins."
        first = story.acceptance_scenarios[0]
        first.given = "T09 starts at 07:59."
        first.then = "No send at 08:00."
        for i in (2, 3):
            other = story.model_copy(deep=True)
            other.requirement_id = f"REQ-{i:03d}"
            for j, example in enumerate(other.acceptance_scenarios, 1):
                example.scenario_id = f"{other.requirement_id}-SC-{j:02d}"
                example.given = "Another operation."
            before.requirements.append(other)
        after = before.model_copy(deep=True)
        after.requirements[0].acceptance_scenarios[1].then = "Block this action."
        checks = {"T09", "CHECK_65", "CHECK_65_1", "CHECK_65_2"}
        proofs = [
            proof(key, "/requirements/0/acceptance_scenarios/0/then", first.then)
            for key in checks
        ]
        proofs.extend(
            proof(
                key, "/requirements/1/description", before.requirements[1].description
            )
            for key in required - checks
        )
        proofs.extend(
            proof(s.requirement_id, f"/requirements/{i}/description", s.description)
            for i, s in enumerate(before.requirements)
        )
        primary = verdict(*proofs).output
        finding = ReviewFinding(
            item_key=story.requirement_id,
            location="/requirements/0/acceptance_scenarios/1/then",
            evidence="A missing condition",
            issue="Missing guard",
            correction="Block this action.",
            severity="material",
            confidence="high",
        )
        failure = QualityReviewError(primary.model_copy(update={"findings": [finding]}))
        failure.verified_primary = primary
        failure.rejected_candidate_hash = sha256(
            before.model_dump_json().encode()
        ).hexdigest()

        def retained():
            return counterexample_corrections(
                before, after, failure, required, labelled=labelled
            ).retained.keys()

        self.assertTrue(checks <= retained())
        after.requirements[0].acceptance_scenarios[0].given += " Another input."
        self.assertFalse(checks & retained())

    def test_repair_feedback_is_scoped_only_to_the_requested_obligations(self):
        review = verdict(
            proof("CHECK_1", "/requirements/0/description", "One"),
            proof("CHECK_2", "/requirements/0/description", "Two"),
        ).output
        for row in review.coverage:
            row.status = "missing"
        full = replace(
            self.request,
            messages=(
                AIMessage("user", "Recheck each prior finding"),
                *self.request.messages,
            ),
        )
        messages = _review_messages(
            full, (self.request, review), {"CHECK_1"}, set(), {"CHECK_1", "CHECK_2"}
        )
        self.assertIn("CHECK_1", messages[0].text)
        self.assertNotIn("CHECK_2", messages[0].text)
        self.assertEqual(messages[-1], self.request.messages[-1])
        review.coverage[1].evidence = "Unbound reference"
        self.assertEqual(
            _review_messages(full, (self.request, review), {"CHECK_1"}, set()),
            full.messages,
        )

    def test_changed_approval_messages_cannot_reuse_a_worksheet_request(self):
        previous = verdict(
            proof("CHECK_1", "/requirements/0/description", "One")
        ).output
        request = replace(
            self.request,
            messages=(
                AIMessage("user", "Apply a different grant."),
                *self.request.messages,
            ),
        )
        self.assertEqual(
            _review_messages(
                request, (self.request, previous), {"CHECK_1"}, {"CHECK_1"}
            ),
            request.messages,
        )

    def test_counterexample_prose_follows_the_story_owner(self):
        note = AIMessage(
            "user",
            'Recheck each prior finding:\n{"coverage":[],"decision_checks":[],'
            '"findings":[{"evidence":"A missing condition","item_key":"REQ-001"}]}',
        )
        request = replace(self.request, messages=(note, *self.request.messages))
        keys = {"CHECK_1", "REQ-001"}
        self.assertEqual(
            _review_messages(request, None, {"CHECK_1"}, set(), keys),
            self.request.messages,
        )
        self.assertIn(
            "A missing condition",
            _review_messages(request, None, {"REQ-001"}, set(), keys)[0].text,
        )

    def test_resume_limits_feedback_and_preserves_derived_case_obligations(self):
        note = AIMessage(
            "user",
            'Recheck each prior finding:\n{"coverage":[{"evidence":"T09"}],'
            '"findings":[{"evidence":"CHECK_1"}],"decision_checks":[]}',
        )
        request = replace(self.request, messages=(note, *self.request.messages))
        keys = {"T09", "CHECK_65", "CHECK_1"}
        messages = _review_messages(
            request, None, {"CHECK_65"}, set(), keys, {"T09": ("CHECK_65", "", "")}
        )
        self.assertIn("CHECK_65", messages[0].text)
        self.assertNotIn("CHECK_1", messages[0].text)
        self.assertEqual(
            _review_messages(request, None, {"CHECK_1"}, set(), {"CHECK_1"}),
            request.messages,
        )

    async def test_unowned_rule_is_checked_against_all_stories_on_resume(self):
        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        self.candidate.requirements.append(
            story.model_copy(update={"requirement_id": "REQ-002"})
        )
        note = AIMessage(
            "user",
            'Recheck each prior finding:\n{"coverage":[],"decision_checks":[],'
            '"findings":[{"evidence":"CHECK_1","item_key":null}]}',
        )
        request = replace(self.request, messages=(note, *self.request.messages))
        seen = []

        async def reviewer(part, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            if "CHECK_1" in ids:
                seen.append(kwargs["review_rows"])
                self.assertIn("[CHECK_1]", part.sources[0].content)
            return verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )

        await review_domains(
            reviewer,
            request,
            self.candidate,
            self.keys,
            tuple((i, story.requirement_id) for i in range(5, 28)),
        )
        self.assertEqual(seen, [None])

    async def test_unowned_gap_requires_exact_proof_from_full_candidate(self):
        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        self.candidate.requirements.append(
            story.model_copy(update={"requirement_id": "REQ-002"})
        )
        owners = tuple((i, story.requirement_id) for i in range(5, 28))
        calls = []

        async def reviewer(part, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            result = verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )
            if "CHECK_1" in ids:
                calls.append(kwargs["review_rows"])
                if kwargs["review_rows"]:
                    row = next(
                        v for v in result.output.coverage if v.evidence == "CHECK_1"
                    )
                    row.status = "missing"
                    result.output.findings.append(
                        ReviewFinding(
                            item_key=None,
                            location="/requirements",
                            issue="Missing",
                            evidence="CHECK_1",
                            correction="Restore the rule",
                            severity="material",
                            confidence="high",
                        )
                    )
                    error = QualityReviewError(result.output)
                    error.usage = (result,)
                    raise error
                self.assertEqual(ids, {"CHECK_1"})
                self.assertIn("[CHECK_1]", part.sources[0].content)
                result.output.coverage[
                    0
                ].candidate_location = "/requirements/1/description"
                if len(calls) > 2:
                    result.output.coverage[0].candidate_quote = "Unverified."
            return result

        checked = await review_domains(
            reviewer, self.request, self.candidate, self.keys, owners
        )
        self.assertEqual(calls, [{"requirements": {0}}, None])
        self.assertEqual(
            sum(r.evidence == "CHECK_1" for r in checked.output.coverage), 1
        )
        with self.assertRaises(QualityReviewError):
            await review_domains(
                reviewer, self.request, self.candidate, self.keys, owners
            )

    async def test_mixed_review_rechecks_only_unassigned_gaps(self):
        path = "/requirements/0/description"
        value = self.candidate.requirements[0].description
        previous = verdict(*(proof(key, path, value) for key in sorted(self.keys)))
        findings = []
        for row in previous.output.coverage:
            if row.evidence not in {"CHECK_1", "CHECK_2", "CHECK_5"}:
                continue
            missing = row.evidence != "CHECK_2"
            row.status = "missing" if missing else "conflict"
            row.candidate_location = "/requirements" if missing else path
            findings.append(
                ReviewFinding(
                    item_key=None if missing else "REQ-001",
                    location=row.candidate_location,
                    issue="Unproven requirement",
                    evidence=row.evidence,
                    correction="Verify the requirement.",
                    severity="material" if missing else "blocker",
                    confidence="high",
                )
            )
        previous.output.findings = findings
        rejected = QualityReviewError(previous.output)
        rejected.usage = (previous,)
        fresh = verdict(*(proof(key, path, value) for key in ("CHECK_1", "CHECK_5")))
        reviewer = AsyncMock(return_value=fresh)

        async def resolve():
            return await _resolve_unowned_gaps(
                reviewer, self.request, self.candidate, [rejected], self.keys, 0
            )

        results = await resolve()
        reviewer.assert_awaited_once()
        self.assertEqual(
            reviewer.call_args.kwargs["required_coverage_ids"], {"CHECK_1", "CHECK_5"}
        )
        self.assertIsNone(reviewer.call_args.kwargs["review_rows"])
        self.assertEqual(results[0].review.findings, [findings[1]])
        self.assertEqual(results[0].review.findings[0].severity, "blocker")
        self.assertEqual(results[0].usage, (previous,))
        self.assertCountEqual(
            [
                r.evidence
                for r in results[0].review.coverage + results[1].output.coverage
            ],
            self.keys,
        )
        self.assertEqual(len(rejected.review.findings), 3)
        # Fresh recheck may confirm an omission and identify its owner.
        fresh.output.coverage[0].status = "missing"
        fresh.output.findings = [
            findings[0].model_copy(update={"item_key": "REQ-001", "location": path})
        ]
        assigned = QualityReviewError(fresh.output)
        assigned.usage = (fresh,)
        reviewer.side_effect = assigned
        results = await resolve()
        self.assertEqual(results[0].review.findings, [findings[1]])
        self.assertIs(results[1], assigned)
        self.assertCountEqual(
            [
                r.evidence
                for r in results[0].review.coverage + results[1].review.coverage
            ],
            self.keys,
        )
        reviewer.side_effect = None
        fresh.output.coverage[0].status = "covered"
        fresh.output.findings = []
        fresh.output.coverage[0].candidate_quote = "Unverified."
        self.assertEqual(await resolve(), [rejected])
        reviewer.reset_mock()
        findings[0].severity = "blocker"
        findings[-1].severity = "blocker"
        self.assertEqual(await resolve(), [rejected])
        reviewer.assert_not_awaited()

    async def test_rejected_partition_preserves_other_completed_reviews(self):
        import asyncio

        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        finished = []

        async def reviewer(request, candidate, **kwargs):
            if kwargs["story_case_keys"]:
                raise InvalidReviewResponseError()
            await asyncio.sleep(0)
            finished.append(True)
            return verdict(
                *(
                    proof(key, "/requirements/0/description", story.description)
                    for key in kwargs["required_coverage_ids"]
                )
            )

        with self.assertRaises(InvalidReviewResponseError) as failure:
            await review_domains(
                reviewer,
                self.request,
                self.candidate,
                self.keys,
                tuple((i, story.requirement_id) for i in range(5, 28)),
            )
        self.assertEqual(finished, [True])
        self.assertEqual(len(failure.exception.usage), 1)

    async def test_first_frame_stall_splits_only_the_unfinished_domain(self):
        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        calls = []
        completed = []

        async def reviewer(part, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            calls.append(ids)
            if "CHECK_1" in ids and len(ids) > 16 and not part.recovery:
                error = ProviderUnavailableError("provider_timeout")
                error.first_frame_timeout = True
                error.retry_locally = True
                raise error
            completed.extend(ids)
            return verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )

        result = await review_domains(
            reviewer,
            self.request,
            self.candidate,
            self.keys,
            tuple((i, story.requirement_id) for i in range(5, 28)),
        )
        self.assertCountEqual(completed, self.keys | {"REQ-001", "T09"})
        self.assertEqual(len(result.output.coverage), len(completed))
        self.assertEqual(len(calls), 4)
        self.assertEqual(len(calls[1]), 65)
        self.assertEqual(sorted(map(len, calls[-2:])), [32, 33])

    async def test_global_answer_check_keeps_direct_and_aliased_statements(self):
        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        self.candidate.requirements.append(
            story.model_copy(update={"requirement_id": "REQ-002"})
        )
        first, second = str(uuid4()), str(uuid4())
        source = self.original.sources[0]
        direct = f"[Conversation answer | {first}]"
        text = source.content.replace("Rule 0. [source 1]", f"Queue it. {direct}")
        text = text.replace("Rule 1. [source 1]", "Require assignment. [source 2]")
        text += (
            f"\n- Formal answer: {direct}\n"
            f"- Formal answer: [source 2] [Conversation answer | {second}]\n"
        )
        request, keys = _consequence_checks(
            replace(self.original, sources=(replace(source, content=text),)),
            {first, second},
        )
        seen = []

        async def reviewer(part, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            seen.extend(ids)
            if first in ids:
                self.assertIn(second, ids)
                body = part.sources[0].content.partition("## Source register")[0]
                self.assertIn(f"Queue it. {direct}", body)
                self.assertIn("Require assignment. [source 2]", body)
                self.assertNotIn("[CHECK_1]", body)
                self.assertNotIn("[CHECK_2]", body)
                self.assertNotIn("Rule 2.", body)
            return verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )

        owners = tuple((i, story.requirement_id) for i in range(5, 28))
        await review_domains(reviewer, request, self.candidate, keys, owners)
        self.assertCountEqual(seen, keys | {"REQ-001", "REQ-002", "T09"})

    async def test_partition_requires_every_key_once(self):
        story = self.candidate.requirements[0]
        story.acceptance_scenarios[0].given = "T09"
        owners = tuple((i, story.requirement_id) for i in range(5, 28))
        seen = []

        async def reviewer(request, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            seen.extend(ids)
            return verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )

        result = await review_domains(
            reviewer, self.request, self.candidate, self.keys, owners
        )
        self.assertCountEqual(seen, self.keys | {"REQ-001", "T09"})
        self.assertEqual(len(result.output.coverage), len(seen))

        async def incomplete(request, candidate, **kwargs):
            result = await reviewer(request, candidate, **kwargs)
            return replace(
                result,
                output=result.output.model_copy(
                    update={"coverage": result.output.coverage[1:]}
                ),
            )

        with self.assertRaises(InvalidReviewResponseError):
            await review_domains(
                incomplete, self.request, self.candidate, self.keys, owners
            )

    async def test_large_single_story_keeps_cases_atomic_and_reuses_clean_prompts(self):
        story = self.candidate.requirements[0]
        cases = [f"T{i:02}" for i in range(10, 34)]
        source = self.original.sources[0]
        rows = "".join(
            f"- **Supported:** {case}: Action: Open · Expected: Ready [source 1]\n"
            for case in cases
        )
        request, keys = _consequence_checks(
            replace(
                self.original,
                sources=(
                    replace(
                        source,
                        content=source.content.replace(
                            "\n\n## Source register",
                            "\n" + rows + "\n## Source register",
                        ),
                    ),
                ),
            ),
            set(),
        )
        cases.append("T09")
        story.acceptance_scenarios[0].given = " ".join(cases)
        calls = []

        async def reviewer(part, candidate, **kwargs):
            ids = kwargs["required_coverage_ids"]
            bindings = kwargs["story_case_keys"]
            calls.append((ids, bindings, part.messages))
            return verdict(
                *(
                    proof(k, "/requirements/0/description", story.description)
                    for k in ids
                )
            )

        owners = ((5, story.requirement_id),)
        result = await review_domains(reviewer, request, self.candidate, keys, owners)
        self.assertCountEqual(
            [key for ids, _, _ in calls for key in ids],
            keys | set(cases) | {story.requirement_id},
        )
        batches = [bindings for _, bindings, _ in calls if bindings]
        self.assertGreater(len(batches), 1)
        for case in cases:
            self.assertEqual(
                [
                    list(batch.values()).count(case)
                    for batch in batches
                    if case in batch
                ],
                [4],
            )
        calls.clear()
        updated = replace(
            request,
            messages=(
                *request.messages[:-1],
                AIMessage("user", "Recheck each prior finding"),
                request.messages[-1],
            ),
        )
        result.output.coverage[0].status = "missing"
        failed = result.output.coverage[0].evidence
        await review_domains(
            reviewer,
            updated,
            self.candidate,
            keys,
            owners,
            previous=(request, result.output),
        )
        for ids, _, messages in calls:
            if failed in ids:
                self.assertIn(failed, messages[-2].text)
                self.assertEqual(messages[-1], request.messages[-1])
            else:
                self.assertEqual(messages, request.messages)
