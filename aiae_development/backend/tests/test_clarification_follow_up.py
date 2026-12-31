"""Local follow-up routing and exact evidence scope, without provider or database."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIResult, AISource
from core.v1.services.agents.runtime.schemas import (
    ClarificationBatchOutput,
    ClarificationDecisionOutput,
    ClarificationQuestionOutput,
    ContextPackageOutput,
)
from core.v1.services.context.clarification_follow_up import (
    ATTACHED_ANSWER,
    focused_request,
    record_inputs,
    resolved,
)
from core.v1.services.context.clarification_service import ClarificationService
from core.v1.services.context.context_records import save_clarification_record
from core.v1.services.context.package_revision import answer_revision_request
from core.v1.services.context.provisional_cases import result_tables
from core.v1.services.context.source_context_builder import SourceContext
from core.v1.services.context.source_extractors import label_untrusted_text
from model.api.v1.context import ClarificationAnswerItem, ClarificationAnswersRequest
from model.database.v1 import Message
from tests.agent_stream_fakes import MemoryArtifactStorage
from utils.v1.enum import (
    ArtifactClassification,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
)


class ClarificationFollowUpTests(unittest.IsolatedAsyncioTestCase):
    def test_local_route_only_for_validated_explicit_selections(self):
        chosen = ClarificationAnswerItem(question_id=uuid4(), selected_answers=["X"])
        for fields, expect in (
            ({"selected_answers": ["A", "B"]}, False),
            (
                {
                    "selected_answers": ["A"],
                    "selection_condition": "Assigned cases only",
                },
                True,
            ),
            ({"custom_answer": "A"}, True),
            ({"not_sure": True}, True),
            ({"artifact_ids": [uuid4()]}, True),
        ):
            other = ClarificationAnswerItem(question_id=uuid4(), **fields)
            request = ClarificationAnswersRequest(
                question_batch_id=uuid4(), answers=[chosen, other]
            )
            self.assertEqual(
                ClarificationService.needs_follow_up(
                    request, single_optional_question=False
                ),
                expect,
            )

    def setUp(self):
        self.batch = uuid4()
        self.storage = MemoryArtifactStorage()
        text = "\n".join(
            ["irrelevant"] * 100
            + ["Only on weekdays", "A lead must be assigned", "except during shutdown"]
            + ["unrelated"] * 100
        )
        self.source = AISource(
            uuid4(),
            "rules.txt",
            "business_rules",
            "text/plain",
            label_untrusted_text(text),
        )
        self.context = SourceContext(
            uuid4(),
            "version",
            (self.source.artifact_id,),
            (self.source,),
            (),
            (),
            ArtifactClassification.INTERNAL,
            (),
        )
        self.prompt = ClarificationQuestionOutput(
            topic="Assignment",
            question="Who may assign?",
            reason="A role is needed",
            required=True,
            answer_mode=QuestionAnswerMode.FREE_TEXT,
            source_references=[
                f"@{str(self.source.artifact_id)[:8]} :: A lead must be assigned"
            ],
        )
        self.question = ClarificationService._question_message(
            uuid4(),
            uuid4(),
            self.batch,
            1,
            self.prompt,
            {str(self.source.artifact_id): "rules.txt"},
        )
        self.answer = Message(
            id=uuid4(),
            reply_to_message_id=self.question.id,
            body="Team leader",
            question_batch_id=self.batch,
            sender_type=MessageSenderType.USER,
            message_kind=MessageKind.CLARIFICATION_ANSWER,
            answer_not_sure=False,
        )
        self.messages = [self.question, self.answer]
        self.decisions = (
            AIMessage(
                "user",
                "All decisions",
                decision_records=(
                    (str(self.answer.id), self.question.body, self.answer.body),
                ),
            ),
        )

    async def save(self):
        question = ClarificationService._question_response(self.question)
        self.assertEqual(
            question.source_references,
            [f"[{self.source.display_name} | {self.source.artifact_id}]"],
        )
        items, quotes = record_inputs(self.context, [self.prompt], [question])
        await save_clarification_record(
            self.storage, self.context, items, quotes=quotes
        )

    async def focused(self):
        request = ClarificationService._provider_request(
            self.context, self.messages, self.decisions, after_batch_id=self.batch
        )
        return await focused_request(
            self.storage,
            self.context,
            self.batch,
            self.messages,
            self.decisions,
            request,
        )

    async def test_selects_exact_evidence_with_neighbors_and_keeps_untrusted_label(
        self,
    ):
        await self.save()
        scoped = await self.focused()
        self.assertIsNotNone(scoped)
        self.assertEqual(scoped.messages, self.decisions)
        content = scoped.sources[0].content
        self.assertIn("BEGIN SOURCE DATA", content)
        self.assertIn(
            "Only on weekdays\nA lead must be assigned\nexcept during shutdown", content
        )
        self.assertLess(len(content), len(self.source.content))
        self.assertIn("unrelated", self.source.content)
        self.assertFalse(scoped.sources[0].cacheable)

    async def test_uncited_upload_retains_its_full_content_alongside_cited_passages(
        self,
    ):
        extra = replace(
            self.source,
            artifact_id=uuid4(),
            display_name="checks.txt",
            content=label_untrusted_text(
                "A separate intervention occurs after approval."
            ),
        )
        self.context = replace(
            self.context,
            sources=(self.source, extra),
            selected_artifact_ids=(self.source.artifact_id, extra.artifact_id),
        )
        await self.save()
        scoped = await self.focused()
        self.assertIsNotNone(scoped)
        self.assertLess(len(scoped.sources[0].content), len(self.source.content))
        self.assertEqual(scoped.sources[1], extra)

    async def test_unbound_stale_or_ambiguous_evidence_uses_full_request(self):
        self.assertIsNone(await self.focused())
        for reference in ["irrelevant", "missing quote", ""]:
            self.prompt.source_references = [
                f"@{str(self.source.artifact_id)[:8]} :: {reference}"
            ]
            await self.save()
            self.assertIsNone(await self.focused())
        self.prompt.source_references = [
            f"@{str(self.source.artifact_id)[:8]} :: A lead must be assigned"
        ]
        await self.save()
        self.answer.answer_not_sure = True
        self.assertIsNone(await self.focused())
        self.answer.answer_not_sure = False
        self.context = replace(self.context, state_hash="changed")
        self.assertIsNone(await self.focused())

    async def _workbook(self, extra=""):
        text = (
            "Worksheet: Guidance\nRow 1\tOnly on weekdays\n\n"
            "Worksheet: Checks\nRow 1\tKeep the existing assignment\n"
            "Row 2\tCase ID\tAction\tExpected result\tVerdict\n"
            "Row 3\tC1\tA lead must be assigned\tApply C2\n"
            "Row 4\tC2\tAssignment\tTeam receives it\n"
            + "\n".join(
                f"Row {n}\tC{n}\tOther action\tNo changes" for n in range(5, 60)
            )
            + extra
        )
        self.source = replace(
            self.source,
            category="data_sample",
            display_name="checks.xlsx",
            content=label_untrusted_text(text),
        )
        self.context = replace(self.context, sources=(self.source,))
        self.question = ClarificationService._question_message(
            uuid4(),
            uuid4(),
            self.batch,
            1,
            self.prompt,
            {str(self.source.artifact_id): self.source.display_name},
        )
        self.answer.reply_to_message_id = self.question.id
        self.messages = [self.question, self.answer]
        await self.save()

    async def test_worksheet_retains_headers_notes_and_linked_cases(self):
        await self._workbook()
        scoped = await self.focused()
        content = scoped.sources[0].content
        for line in (
            "Only on weekdays",
            "Keep the existing assignment",
            "Case ID",
            "A lead must be assigned",
            "Team receives it",
            "END SOURCE DATA",
        ):
            self.assertIn(line, content)
        self.assertNotIn("Other action", content)
        self.assertFalse(scoped.sources[0].cacheable)
        self.assertLess(len(content), len(self.source.content))

    async def test_ambiguous_or_multiline_worksheet_uses_complete_evidence(self):
        for suffix in ("\nRow 60\tC1\tOther\tNo changes", "\nContinued cell text"):
            await self._workbook(suffix)
            self.assertIsNone(await self.focused())

    async def test_revision_only_omits_already_preserved_examples(self):
        await self._workbook()
        request = ClarificationService._provider_request(
            self.context, self.messages, self.decisions, after_batch_id=self.batch
        )
        (package,) = result_tables(request.sources).values()
        questions = {self.question.id: self.question.body}

        async def revise(draft: ContextPackageOutput):
            return await answer_revision_request(
                request, draft, self.storage, self.context, questions
            )

        scoped = await revise(package)
        self.assertNotIn("Other action", scoped.sources[0].content)
        self.assertIn("A lead must be assigned", scoped.sources[0].content)
        self.assertEqual(len(package.sections[0].statements), 57)
        package.sections[0].statements.pop()
        self.assertEqual(await revise(package), request)

    def test_partial_or_uncited_review_requires_full_evidence(self):
        decision = ClarificationDecisionOutput(
            question_id=str(self.question.id), status="resolved"
        )
        result = ClarificationBatchOutput(decision_reviews=[decision])
        ids = {str(self.question.id)}
        self.assertTrue(resolved(result, ids, {str(self.source.artifact_id)}))
        for updates in [
            {"status": "partial"},
            {"status": "conflicting"},
            {"status": "unknown"},
            {"resolution_evidence_ids": [str(uuid4())]},
        ]:
            result.decision_reviews = [decision.model_copy(update=updates)]
            self.assertFalse(resolved(result, ids, {str(self.source.artifact_id)}))
        result.decision_reviews = []
        self.assertFalse(resolved(result, ids, set()))

    def test_mixed_review_keeps_cross_answer_conflicts_and_missing_open_answers(self):
        choice, written = str(uuid4()), str(uuid4())
        output = ClarificationBatchOutput(
            decision_reviews=[
                ClarificationDecisionOutput(question_id=written, status="resolved")
            ]
        )
        self.assertTrue(
            resolved(output, {choice, written}, set(), exact_questions={choice})
        )
        output.decision_reviews.append(
            ClarificationDecisionOutput(question_id=choice, status="conflicting")
        )
        self.assertFalse(
            resolved(output, {choice, written}, set(), exact_questions={choice})
        )
        output.decision_reviews = []
        self.assertFalse(
            resolved(output, {choice, written}, set(), exact_questions={choice})
        )

    async def test_attachment_placeholder_preserves_full_evidence(self):
        await self.save()
        self.answer.body = ATTACHED_ANSWER
        self.decisions = (
            AIMessage(
                "user",
                "uploaded",
                decision_records=(
                    (str(self.answer.id), self.question.body, self.answer.body),
                ),
            ),
        )
        self.assertIsNone(await self.focused())

    async def test_later_note_disables_narrowing(self):
        await self.save()
        self.messages.append(Message(id=uuid4(), body="The project scope has changed."))
        self.assertIsNone(await self.focused())

    def test_different_passages_do_not_duplicate_the_same_question(self):
        refs = [f"@{str(self.source.artifact_id)[:8]} :: except during shutdown"]
        second = self.prompt.model_copy(
            update={"required": False, "source_references": refs}
        )
        (question,) = ClarificationService._new_questions([second, self.prompt])
        self.assertTrue(question.required)
        self.assertEqual(
            question.source_references, [*refs, *self.prompt.source_references]
        )

    async def test_wider_review_keeps_decisions_and_accounts_for_both_calls(self):
        await self.save()
        calls = []

        async def generate(request):
            calls.append(request)
            review = ClarificationDecisionOutput(
                question_id=str(self.question.id),
                status="unknown" if len(calls) == 1 else "resolved",
            )
            return AIResult(
                ClarificationBatchOutput(decision_reviews=[review]),
                "test",
                "test",
                10,
                3,
                17,
                str(len(calls)),
            )

        full = ClarificationService._provider_request(
            self.context, self.messages, self.decisions, after_batch_id=self.batch
        )
        result = await ClarificationService._generate_batch(
            SimpleNamespace(generate=generate),
            full,
            self.context,
            self.storage,
            self.batch,
            self.messages,
            self.decisions,
        )
        initial, wider = calls
        self.assertNotEqual(initial.sources, full.sources)
        self.assertNotIn(str(self.batch), initial.system_instruction)
        self.assertIn("question_id", initial.system_instruction)
        self.assertIn("questions=[]", initial.system_instruction)
        self.assertLess(len(initial.system_instruction), len(full.system_instruction))
        self.assertEqual(wider.system_instruction, full.system_instruction)
        self.assertEqual(initial.messages, wider.messages)
        self.assertEqual(wider.sources, full.sources)
        self.assertTrue(wider.recovery)
        self.assertEqual(result.output.decision_reviews[0].status, "resolved")
        self.assertEqual(
            (
                result.input_token_count,
                result.output_token_count,
                result.latency_ms,
                result.response_hash,
            ),
            (20, 6, 34, "2"),
        )
