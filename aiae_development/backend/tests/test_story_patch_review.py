"""Synthetic evidence and answer regression tests for Business Requirements."""

import json
import re
import unittest
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    ReviewFinding,
)
from core.v1.services.conversation.review_reply import REVIEW_BATCH
from core.v1.services.lifecycle.deliverable import WorkItemDraft
from core.v1.services.requirements.answer_batch import (
    AnswerPlan,
    AnswerReview,
    _close_questions,
    _proofs,
    _targets,
    revise_answers,
    submitted_answers,
)
from core.v1.services.requirements.revision_questions import (
    chat_change_id,
    linked_answer,
)
from core.v1.services.requirements.story_generation import (
    PlannedStory,
    StoryPlan,
    StoryPlanPatch,
    generate_stories,
)
from core.v1.services.requirements.story_review import review_story_patch
from core.v1.services.requirements.story_scope import compact_sources
from model.database.v1 import Artifact, ArtifactChangeRequest
from tests.agent_stream_results import _agent_result, requirements_result
from utils.v1.errors import ConflictError, ProviderUnavailableError


def proof(key, path, text):
    return dict(
        evidence=key,
        status="covered",
        candidate_location=path,
        candidate_quote=text,
        explanation="Evidence checked.",
    )


def verdict(*checks):
    return _agent_result(
        ArtifactQualityReview(coverage=list(checks), decision_checks=[], findings=[]),
        "review",
    )


class PatchReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.provider = AsyncMock()
        self.before = StoryPlan(
            stories=[
                PlannedStory(
                    priority="must",
                    priority_recommendation="Enables the main workflow.",
                    requirement_id=f"REQ-{i:03}",
                    title=f"Story {i}",
                    outcome=f"BR-{i} Apply limit",
                    source_references=["context.md"],
                    unresolved_decisions=[],
                )
                for i in range(1, 5)
            ],
            assumptions=[],
            open_questions=[],
        )
        self.before.stories[2].outcome += " after REQ-002"
        self.after = self.before.model_copy(deep=True)
        self.after.stories[1].outcome += " before midnight"
        initial = verdict(proof("BR-1", "/stories/0/outcome", "BR-1 Apply limit"))
        initial.output.findings.append(
            ReviewFinding(
                item_key="REQ-002",
                location="/stories/1/outcome",
                issue="Missing deadline",
                correction="Preserve midnight cutoff",
                severity="material",
                confidence="high",
                evidence="BR-2 before midnight",
            )
        )
        self.error = QualityReviewError(initial.output)
        self.error.usage = (initial,)

    async def check(self):
        request = AIRequest(
            "Use evidence", (), (), type(self.after), "fake", "test", "high"
        )
        return await review_story_patch(
            self.provider, request, self.before, self.after, self.error, None
        )

    async def test_local_review_includes_dependents_and_preserves_absolute_paths(self):
        self.provider.generate.return_value = verdict(
            proof("FIX-1", "/stories/1/outcome", "before midnight"),
            proof("REQ-002", "/stories/1/outcome", "BR-2 Apply limit"),
            proof("REQ-003", "/stories/2/outcome", "after REQ-002"),
        )
        self.assertIsNotNone(await self.check())
        sent = self.provider.generate.call_args.args[0]
        self.assertEqual(
            json.loads(sent.sources[-1].content)["stories"],
            [
                None,
                self.after.stories[1].model_dump(),
                self.after.stories[2].model_dump(),
                None,
            ],
        )
        self.assertEqual(self.provider.generate.await_count, 1)

    async def test_generation_reviews_only_the_changed_plan_and_neighbors(self):
        async def generate(request):
            if request.response_schema is StoryPlan:
                return _agent_result(self.before, "plan")
            if request.response_schema is StoryPlanPatch:
                return _agent_result(
                    StoryPlanPatch(stories=[self.after.stories[1]]), "patch"
                )
            if request.response_schema is ArtifactQualityReview:
                if not request.recovery:
                    return self.error.usage[0]
                self.assertIsNone(json.loads(request.sources[-1].content)["stories"][0])
                self.assertIn("Missing deadline", request.messages[0].text)
                return verdict(
                    proof("FIX-1", "/stories/1/outcome", "before midnight"),
                    proof("REQ-002", "/stories/1/outcome", "BR-2 Apply limit"),
                    proof("REQ-003", "/stories/2/outcome", "after REQ-002"),
                )
            row = requirements_result(uuid4()).output.requirements[0]
            row.requirement_id = re.search(r"REQ-\d+", request.messages[-1].text)[0]
            for scenario in row.acceptance_scenarios:
                scenario.scenario_id = scenario.scenario_id.replace(
                    "REQ-001", row.requirement_id
                )
            return _agent_result(row, "story")

        self.provider.generate.side_effect = generate
        request = AIRequest("Use evidence", (), (), StoryPlan, "fake", "v1", "medium")
        output = await generate_stories(self.provider, request)
        self.assertEqual(len(output.output.requirements), 4)
        self.assertEqual(self.provider.generate.await_count, 8)

    async def test_wrong_row_cannot_prove_a_repair(self):
        self.provider.generate.return_value = verdict(
            proof("FIX-1", "/stories/2/outcome", "after REQ-002"),
            proof("REQ-002", "/stories/1/outcome", "before midnight"),
            proof("REQ-003", "/stories/2/outcome", "after REQ-002"),
        )
        self.assertIsNone(await self.check())

    async def test_scope_changes_revert_to_full_review(self):
        for field, new in (
            ("outcome", "Apply limit"),
            ("unresolved_decisions", ["Which zone?"]),
            ("source_references", ["other.md"]),
        ):
            old = self.after.stories[1]
            self.after.stories[1] = old.model_copy(update={field: new})
            self.assertIsNone(await self.check())
            self.after.stories[1] = old
        self.error.review.findings[0].location = "StoryPlan"
        self.assertIsNone(await self.check())
        self.provider.generate.assert_not_awaited()

    async def test_written_story_review_preserves_identity_and_decisions(self):
        self.before = requirements_result(uuid4()).output
        first = self.before.requirements[0]
        for i in (2, 3):
            row = first.model_copy(deep=True)
            row.requirement_id = f"REQ-{i:03}"
            for scenario in row.acceptance_scenarios:
                scenario.scenario_id = scenario.scenario_id.replace(
                    "REQ-001", row.requirement_id
                )
            self.before.requirements.append(row)
        self.after = self.before.model_copy(deep=True)
        self.after.requirements[1].description += " Check before midnight."
        path = "/requirements/1/description"
        self.error.review.findings[0].location = path
        self.provider.generate.return_value = verdict(
            proof("FIX-1", path, "Check before midnight."),
            proof("REQ-002", path, "Check before midnight."),
        )
        reply = AIMessage(
            "user",
            "Before midnight.",
            decision_records=((str(uuid4()), "When?", "Before midnight."),),
        )
        request = AIRequest(
            "Use evidence", (reply,), (), type(self.after), "fake", "test", "high"
        )
        self.assertIsNone(
            await review_story_patch(
                self.provider, request, self.before, self.after, self.error, None
            )
        )
        self.provider.generate.assert_not_awaited()
        self.assertIsNotNone(await self.check())
        self.error.review.findings[0].location = "REQ-002.description"
        for baseline in (self.before, self.after):
            for row in baseline.requirements:
                row.description += " See BR-10."
        self.provider.generate.return_value = verdict(
            proof("FIX-1", path, "Check before midnight."),
            *[
                proof(
                    row.requirement_id, f"/requirements/{i}/description", "See BR-10."
                )
                for i, row in enumerate(self.after.requirements)
            ],
        )
        self.assertIsNotNone(await self.check())
        self.error.review.findings[0].location = "REQ-002/acceptance_scenarios/0/then"
        self.error.review.findings.append(
            self.error.review.findings[0].model_copy(
                update={"severity": "minor", "location": "requirements[*]/exclusions"}
            )
        )
        self.assertIsNotNone(await self.check())
        self.error.review.findings[
            0
        ].location = "REQ-002/acceptance_scenarios/0/unknown"
        self.assertIsNone(await self.check())
        self.error.review.findings.pop()
        self.error.review.findings[0].location = "REQ-002.implementation_details[999]"
        self.assertIsNone(await self.check())
        self.error.review.findings[0].location = path
        self.after.requirements[1].dependencies = ["REQ-003"]
        self.assertIsNone(await self.check())
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_appended_boundary_needs_its_own_current_outcome_proof(self):
        from core.v1.services.agents.runtime.quality_review import (
            requirement_references,
        )

        self.before = requirements_result(uuid4()).output
        first = self.before.requirements[0]
        for i in (2, 3):
            row = first.model_copy(deep=True)
            row.requirement_id = f"REQ-{i:03}"
            for item in row.acceptance_scenarios:
                item.scenario_id = item.scenario_id.replace(
                    "REQ-001", row.requirement_id
                )
            self.before.requirements.append(row)
        self.after = self.before.model_copy(deep=True)
        scenarios = self.after.requirements[1].acceptance_scenarios
        root = "/requirements/1"
        path = f"{root}/acceptance_scenarios/{len(scenarios)}/then"
        description = root + "/description"
        ref = next(
            k
            for k, v in requirement_references(self.before).items()
            if v == description
        )
        finding = self.error.review.findings[0]
        finding.location = f"ref:{ref} ({description}); {root}/acceptance_scenarios"
        boundary = scenarios[0].model_copy(
            update=dict(
                scenario_type="boundary",
                scenario_id="REQ-002-SC-99",
                coverage_status="specified",
                then="The deadline excludes completed work.",
            )
        )
        scenarios.append(boundary)
        fixed = proof("FIX-1", path, boundary.then)
        owner = proof("REQ-002", path, boundary.then)
        self.provider.generate.return_value = verdict(fixed, owner)
        self.assertIsNone(await self.check())
        self.provider.generate.return_value = verdict(
            fixed, owner, proof(boundary.scenario_id, path, boundary.then)
        )
        self.assertIsNotNone(await self.check())
        finding.location = finding.location.replace("ref:R", "ref:R0")
        self.assertIsNone(await self.check())
        finding.location = description
        boundary.coverage_status = "decision_required"
        self.assertIsNone(await self.check())

    def test_large_context_preserves_source_register_and_original(self):
        ref = f"[brief.docx | {uuid4()}]"
        text = (
            "# Context Package\n"
            + ("- **Supported:** Verify time. " + ref + "\n") * 400
        )
        text += f"## Source register\n- Source: {ref}\n"
        source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", text
        )
        (compact,) = compact_sources((source,))
        self.assertLess(len(compact.content), len(text))
        self.assertEqual(compact.content.count(ref), 1)
        self.assertEqual(compact.content.count("[source 1]"), 401)
        self.assertEqual(source.content, text)


class AnswerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.story = requirements_result(uuid4()).output.requirements[0]
        self.markdown = (
            "## Assumptions\n\n- A\n\n## Open questions\n\n- Which scope?\n"
            "- REQ-002 Which owner?\n\n## Evidence Source\n\n- Source A\n"
        )
        self.answer = (
            "Question 1 · Business requirements version 1\n"
            "Which scope?\n\nResponse:\nPilot only"
        )

    async def test_only_initiating_saved_turn_is_used(self):
        session = AsyncMock()
        turn = uuid4()
        artifact = Artifact(
            id=uuid4(), system_id=uuid4(), introduced_in_version_id=uuid4()
        )
        change = ArtifactChangeRequest(
            id=chat_change_id(turn), artifact_id=artifact.id, requested_by_id=uuid4()
        )
        session.execute.return_value = [(uuid4(), "old"), (turn, self.answer)]
        self.assertEqual(await linked_answer(session, artifact, change), self.answer)
        change.id = uuid4()
        self.assertIsNone(await linked_answer(session, artifact, change))

    def test_remove_exact_answer_only(self):
        answers = submitted_answers(self.answer, 1, uuid4(), self.markdown)
        result = _close_questions(self.markdown, answers)
        self.assertEqual(result, self.markdown.replace("- Which scope?\n", ""))
        single = self.markdown.replace("- REQ-002 Which owner?\n", "")
        self.assertIn(
            "- None recorded\n\n## Evidence Source",
            _close_questions(single, answers),
        )

    def test_stale_or_unresolved_question_stays_open(self):
        for answer in (
            "",
            self.answer.replace("version 1", "version 2"),
            self.answer.replace("Pilot only", "unknown"),
            self.answer.replace("Which scope?", "Which day?"),
        ):
            with self.subTest(answer=answer), self.assertRaises(ConflictError):
                submitted_answers(answer, 1, uuid4(), self.markdown)
        answers = submitted_answers(self.answer, 1, uuid4(), self.markdown)
        key = self.story.requirement_id
        scenario = self.story.acceptance_scenarios[0]
        scenario.then = "Contact is limited to the pilot."
        review = AnswerReview(
            checks=[
                dict(
                    answer_id=answers[0].id,
                    requirement_id=key,
                    verdict="verified",
                    evidence=scenario.then,
                    issue="",
                )
            ]
        )
        self.assertFalse(_proofs(review, {key: answers}, {key: self.story}))
        scenario.coverage_status = "decision_required"
        self.assertIn(key, _proofs(review, {key: answers}, {key: self.story}))

    def test_every_answer_and_owner_needs_its_own_verified_proof(self):
        batch = REVIEW_BATCH + json.dumps(
            [
                self.answer,
                self.answer.replace("Which scope?", "REQ-002 Which owner?"),
            ]
        )
        artifact = uuid4()
        answers = submitted_answers(batch, 1, artifact, self.markdown)
        self.assertEqual(answers, submitted_answers(batch, 1, artifact, self.markdown))
        with self.assertRaises(ConflictError):
            submitted_answers(batch, 2, artifact, self.markdown)
        owners = {"REQ-001": "one", "REQ-002": "two"}
        plan = AnswerPlan(
            targets=[
                dict(answer_id=answers[0].id, requirement_ids=list(owners)),
                dict(answer_id=answers[1].id, requirement_ids=["REQ-002"]),
            ]
        )
        assigned = _targets(plan, answers, owners)
        self.assertEqual(assigned["REQ-002"], answers)
        with self.assertRaises(ProviderUnavailableError):
            _targets(AnswerPlan(targets=plan.targets[:1]), answers, owners)
        evidence = self.story.implementation_details[0].detail
        checks = [
            dict(
                answer_id=answer.id,
                requirement_id=key,
                verdict="verified",
                evidence=evidence,
                issue="",
            )
            for key, items in assigned.items()
            for answer in items
        ]
        stories = {
            key: self.story.model_copy(update={"requirement_id": key}) for key in owners
        }
        with self.assertRaises(ProviderUnavailableError):
            _proofs(AnswerReview(checks=checks[:-1]), assigned, stories)
        checks[-1]["evidence"] = "absent rule"
        failures = _proofs(AnswerReview(checks=checks), assigned, stories)
        self.assertEqual(list(failures), ["REQ-002"])

    async def test_answer_review_can_route_a_missed_scenario_and_recheck_its_owner(
        self,
    ):
        batch = REVIEW_BATCH + json.dumps(
            [self.answer, self.answer.replace("Which scope?", "REQ-002 Which owner?")]
        )
        answers = submitted_answers(batch, 1, uuid4(), self.markdown)
        a, b = (answer.id for answer in answers)
        keys = ["REQ-001", "REQ-002"]
        drafts = {
            key: WorkItemDraft("story", key, key, "Refunds", rule, ())
            for key, rule in zip(
                keys, ("Approve refunds", "Reject refunds"), strict=True
            )
        }
        existing = (
            "".join(f"## {key} · Refunds\n\nSaved\n\n" for key in keys) + self.markdown
        )
        plan = AnswerPlan(
            targets=[
                dict(answer_id=a, requirement_ids=keys[:1]),
                dict(answer_id=b, requirement_ids=keys[1:]),
            ]
        )
        rule = self.story.implementation_details[0].detail
        first = dict(
            answer_id=a,
            requirement_id=keys[0],
            verdict="verified",
            evidence=rule,
            issue="",
        )
        other = dict(first, answer_id=b, requirement_id=keys[1])
        missed = dict(
            first,
            requirement_id=keys[1],
            verdict="failed",
            evidence="Reject refunds",
            issue="Apply rejection scope",
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(plan, "route"),
            _agent_result(AnswerReview(checks=[first, other, missed]), "review"),
            _agent_result(
                AnswerReview(checks=[other, dict(first, requirement_id=keys[1])]),
                "verify",
            ),
        ]
        writes = []

        async def write(key, text, brief):
            writes.append((key, text, brief))
            story = self.story.model_copy(update={"requirement_id": key}, deep=True)
            story.acceptance_scenarios[0].then = drafts[key].acceptance_criteria
            return (
                text.replace("Saved", "Updated"),
                drafts[key],
                _agent_result(story, key),
            )

        rendered, _ = await revise_answers(
            provider, AsyncMock(), existing, tuple(drafts.values()), answers, write
        )
        route, _, recheck = [
            json.loads(call.args[0].messages[0].text)
            for call in provider.generate.await_args_list
        ]
        self.assertEqual(
            route["stories"][keys[1]]["acceptance_criteria"], "Reject refunds"
        )
        self.assertEqual(recheck["assignments"], {keys[1]: [b, a]})
        self.assertEqual(len(writes), 3)
        self.assertEqual(writes[-1][0], keys[1])
        self.assertIn("Updated", writes[-1][1])
        self.assertIn("Apply rejection scope", writes[-1][2])
        self.assertIn("- None recorded", rendered.markdown)

        # Both answers initially target only the first story. On the last pass,
        # the reviewer finds another owner for the previously verified answer.
        plan.targets[1].requirement_ids = keys[:1]
        provider.generate.side_effect = [
            _agent_result(plan, "route"),
            _agent_result(
                AnswerReview(checks=[first, dict(first, answer_id=b), missed]), "review"
            ),
            _agent_result(
                AnswerReview(
                    checks=[dict(other, answer_id=a), dict(missed, answer_id=b)]
                ),
                "verify",
            ),
        ]
        with self.assertRaises(ProviderUnavailableError) as failure:
            await revise_answers(
                provider, AsyncMock(), existing, tuple(drafts.values()), answers, write
            )
        self.assertIn("Unverified decisions remain", failure.exception.detail)
        self.assertEqual(provider.generate.await_count, 6)

    def test_extra_checks_require_a_real_answer_and_quoted_missing_owner(self):
        answers = submitted_answers(self.answer, 1, uuid4(), self.markdown)
        key = self.story.requirement_id
        proof = dict(
            answer_id=answers[0].id,
            requirement_id=key,
            verdict="verified",
            evidence=self.story.implementation_details[0].detail,
            issue="",
        )
        missed = dict(
            proof,
            requirement_id="REQ-002",
            verdict="failed",
            evidence="Reject refunds",
            issue="Apply scope",
        )
        inventory = {"REQ-002": {"acceptance_criteria": "Reject refunds"}}
        for invalid in (
            dict(missed, requirement_id="REQ-999"),
            dict(missed, answer_id="invented"),
            dict(missed, issue=""),
            dict(missed, verdict="verified"),
            dict(missed, evidence="invented"),
            proof,
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaises(ProviderUnavailableError),
            ):
                _proofs(
                    AnswerReview(checks=[proof, invalid]),
                    {key: answers},
                    {key: self.story},
                    inventory,
                )

    def test_batch_preserves_another_story_with_the_same_question(self):
        markdown = self.markdown.replace(
            "Which scope?", "REQ-001 Which scope?\n- REQ-001 Which owner?"
        )
        batch = REVIEW_BATCH + json.dumps(
            [
                self.answer.replace("Which scope?", q)
                for q in ("REQ-001 Which scope?", "REQ-001 Which owner?")
            ]
        )
        answers = submitted_answers(batch, 1, uuid4(), markdown)
        self.assertEqual(
            _close_questions(markdown, answers),
            self.markdown.replace("- Which scope?\n", ""),
        )
