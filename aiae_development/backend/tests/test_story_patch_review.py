"""Synthetic evidence and answer regression tests for Business Requirements."""

import json
import re
import unittest
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    ReviewFinding,
)
from core.v1.services.conversation.review_reply import REVIEW_BATCH
from core.v1.services.requirements.revision_questions import (
    chat_change_id,
    close_answered_questions,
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
        self.assertIsNotNone(await self.check())
        self.after.requirements[1].dependencies = ["REQ-003"]
        self.assertIsNone(await self.check())
        self.assertEqual(self.provider.generate.await_count, 1)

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
        result = close_answered_questions(self.markdown, 1, self.answer, self.story)
        self.assertEqual(result, self.markdown.replace("- Which scope?\n", ""))
        single = self.markdown.replace("- REQ-002 Which owner?\n", "")
        self.assertIn(
            "- None recorded\n\n## Evidence Source",
            close_answered_questions(single, 1, self.answer, self.story),
        )

    def test_stale_or_unresolved_question_stays_open(self):
        for answer in (
            None,
            self.answer.replace("version 1", "version 2"),
            self.answer.replace("Pilot only", "unknown"),
            self.answer.replace("Which scope?", "Which day?"),
        ):
            self.assertEqual(
                close_answered_questions(self.markdown, 1, answer, self.story),
                self.markdown,
            )
        self.story.acceptance_scenarios[0].coverage_status = "decision_required"
        self.assertEqual(
            close_answered_questions(self.markdown, 1, self.answer, self.story),
            self.markdown,
        )

    def test_batch_cannot_close_other_stories(self):
        markdown = self.markdown.replace("Which scope?", "REQ-001 Which scope?")
        batch = REVIEW_BATCH + json.dumps(
            [
                self.answer.replace("Which scope?", q)
                for q in ("REQ-001 Which scope?", "REQ-002 Which owner?")
            ]
        )
        self.assertEqual(
            close_answered_questions(markdown, 1, batch, self.story),
            markdown.replace("- REQ-001 Which scope?\n", ""),
        )
