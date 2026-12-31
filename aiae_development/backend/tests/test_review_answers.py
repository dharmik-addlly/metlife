"""Verify review-answer history is read-only and scoped to saved human inputs."""

import json
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.conversation.review_questions import (
    has_recorded_answer,
    saved_questions,
)
from core.v1.services.lifecycle import decision_context, review_answers
from utils.v1.errors import NotFoundError, ProviderUnavailableError


class ReviewAnswerTests(unittest.IsolatedAsyncioTestCase):
    def test_context_conflict_keeps_wording_and_drops_only_evidence_suffix(self):
        issue = "Unresolved conflict: Can [deadline] be blank under TD-03?"
        answer = f"[Conversation answer | {uuid4()}]"
        markdown = (
            "# Context Package\n\n## Task management\n\n"
            "- **Supported:** The field is required. [source 1]\n"
            f"- **Open item:** {issue} [source 2] {answer} [source 1]\n"
            "- **Open item:** Which label &#x5B;source 1] [source 2]\n\n"
            "## Source register\n\n"
            f"- Source: [source 1] [Rules | {uuid4()}]\n"
            f"- Formal answer: {answer}\n"
            f"- Project note: [source 2] [Conversation note | {uuid4()}]"
        )
        first, second = saved_questions("context_package", 4, markdown.encode())
        self.assertEqual(
            first.bind("Keep the rule."),
            f"Question 1 · Context review version 4\n{issue}\n\nDiscussion:\n"
            "Keep the rule.",
        )
        self.assertEqual(second.label, "Question 2")
        self.assertEqual(second.text, "Which label [source 1]")

    def test_legacy_context_questions_and_answers_preserve_bracketed_text(self):
        issue = "Keep [source 7] in [notes] or use [UTC]?"
        raw = (
            f"- **Open item:** {issue} [source 1] [Rules | {uuid4()}] [source 2]\n"
            "- **Open item:** Confirm the display value [UTC]\n"
        ).encode()
        first, second = saved_questions("context_package", 2, raw)
        self.assertEqual(first.text, issue)
        self.assertEqual(second.text, "Confirm the display value [UTC]")

        def recorded(text, title="Context review"):
            body = f"Question 1 · {title} version 1\n{text}\n\nResponse:\nUTC"
            return [{"body": body}]

        self.assertTrue(has_recorded_answer(first, recorded(issue)))
        self.assertTrue(has_recorded_answer(first, recorded(issue + " [source 2]")))
        self.assertFalse(has_recorded_answer(first, recorded(issue + " [other]")))
        self.assertFalse(
            has_recorded_answer(first, recorded(issue + " [source 2]", "Data flow"))
        )

    def test_document_signoff_is_not_an_open_application_decision(self):
        status = (
            "Has the draft Todo_Application_BRD.docx received formal approval "
            "(name, date, and signature) from both the Business Owner and the "
            "Project Representative?"
        )
        decisions = [
            "Who approves a task deletion?",
            "Should the app block publishing until the BRD is signed?",
            "Has the BRD been approved, and which fields must be stored?",
        ]
        raw = json.dumps({"unresolved_questions": [status, *decisions]}).encode()
        for kind in ("data_source_catalog", "data_mapping_feasibility"):
            notes = saved_questions(kind, 2, raw)
            self.assertEqual([note.text for note in notes], decisions)
            self.assertEqual(notes[0].label, "Question 2")
        md = (
            "## Open questions\n- Formal approval (name, date, and signature) of "
            "the draft Business Requirements Document from both the Business Owner "
            "and the Project Representative is required to confirm agreement with "
            "the scope, capabilities, rules, and acceptance criteria."
        )
        self.assertEqual(saved_questions("requirement_baseline", 1, md.encode()), ())

    async def asyncSetUp(self):
        self.system_id = uuid4()
        self.artifact_id = uuid4()
        self.principal = SimpleNamespace(user_id=uuid4())
        self.artifact = SimpleNamespace(
            kind="data_mapping_feasibility",
            artifact_revision=1,
            introduced_in_version_id=uuid4(),
        )
        self.session = AsyncMock()

    async def test_history_includes_saved_chat_feedback_and_decision_comments(self):
        self.artifact.kind = "data_flow_design"
        now = datetime.now(UTC)
        body = "Question 1 · Field mapping version 1\nPort?\n\nResponse:\n2080"
        conversation_id = uuid4()
        self.session.execute.side_effect = [
            [
                (uuid4(), body, now, conversation_id, "data_design"),
                (
                    uuid4(),
                    body.replace("2080", "yes apply this for this open question"),
                    now + timedelta(minutes=1),
                    conversation_id,
                    "data_design",
                ),
            ],
            [(uuid4(), body, now + timedelta(seconds=1))],
            [(uuid4(), body, now + timedelta(seconds=2))],
        ]
        with patch.object(
            review_answers,
            "_visible_artifact",
            new=AsyncMock(return_value=self.artifact),
        ) as visible:
            records = await review_answers.list_review_answers(
                self.session, self.principal, self.system_id, self.artifact_id
            )
        visible.assert_awaited_once_with(
            self.session, self.principal, self.system_id, self.artifact_id
        )
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0]["body"], body)
        self.assertGreater(records[0]["created_at"], records[1]["created_at"])
        self.assertEqual(records[2]["conversation_id"], str(conversation_id))
        self.assertEqual(records[2]["stage_key"], "data_design")
        self.assertNotIn("conversation_id", records[1])
        query = self.session.execute.call_args_list[0].args[0].compile()
        self.assertIn(self.system_id, query.params.values())
        self.assertIn(self.artifact.introduced_in_version_id, query.params.values())
        self.assertNotIn("conversations.stage_key =", str(query))
        self.assertIn("user", query.params.values())
        self.assertIn("messages.sender_type =", str(query))
        self.assertIn(
            "Field mapping version ", " ".join(map(str, query.params.values()))
        )
        feedback = self.session.execute.call_args_list[1].args[0].compile()
        self.assertIn(self.system_id, feedback.params.values())
        self.assertIn(self.artifact.introduced_in_version_id, feedback.params.values())
        self.assertNotIn("artifact_change_requests.artifact_id =", str(feedback))
        decisions = self.session.execute.call_args_list[2].args[0].compile()
        self.assertIn(self.system_id, decisions.params.values())
        self.assertIn(self.artifact.introduced_in_version_id, decisions.params.values())
        self.session.commit.assert_not_awaited()
        self.session.flush.assert_not_awaited()

    async def test_unauthorized_artifact_is_rejected_before_reading_history(self):
        with (
            patch.object(
                review_answers,
                "_visible_artifact",
                new=AsyncMock(side_effect=NotFoundError("Not visible")),
            ),
            self.assertRaises(NotFoundError),
        ):
            await review_answers.list_review_answers(
                self.session, self.principal, self.system_id, self.artifact_id
            )
        self.session.execute.assert_not_awaited()

    async def test_unsupported_artifact_has_no_review_answers(self):
        self.artifact.kind = "source_document"
        with patch.object(
            review_answers,
            "_visible_artifact",
            new=AsyncMock(return_value=self.artifact),
        ):
            self.assertEqual(
                await review_answers.list_review_answers(
                    self.session, self.principal, self.system_id, self.artifact_id
                ),
                [],
            )
        self.session.execute.assert_not_awaited()


class DecisionContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_checkpoint_uses_only_answers_available_at_its_start(self):
        cutoff = datetime.now(UTC)
        session = AsyncMock()
        session.execute.return_value = []
        saved = [
            {
                "id": str(uuid4()),
                "created_at": (cutoff + timedelta(seconds=offset)).isoformat(),
                "body": "Question 1 · ER diagram version 1\nRetention?\n\nResponse:\n"
                + answer,
            }
            for offset, answer in ((-1, "Keep it."), (1, "Restrict deletion."))
        ]
        with patch.object(
            decision_context, "load_project_review_answers", return_value=saved
        ):
            [message] = await decision_context.load_decision_messages(
                session, uuid4(), uuid4(), as_of=cutoff
            )
        self.assertEqual(
            message.decision_records, ((saved[0]["id"], "Retention?", "Keep it."),)
        )
        self.assertIn(
            cutoff, session.execute.await_args.args[0].compile().params.values()
        )

    async def test_clarification_preserves_reply_identity_language_and_flags(self):
        now = datetime.now(UTC)
        session = AsyncMock()
        batch = uuid4()
        q1, q2, q3 = (str(uuid4()) for _ in range(3))
        ids = [uuid4() for _ in range(3)]
        attachment = uuid4()
        text = "Who may approve this?"
        session.execute.return_value = [
            (ids[0], now, text, "未定", q1, True, batch, False, None),
            (
                uuid4(),
                now - timedelta(days=1),
                text,
                "Old",
                q1,
                True,
                batch,
                False,
                None,
            ),
            (ids[1], now, text, "Not sure", q2, True, batch, True, None),
            (ids[2], now, text, "Attached", q3, False, batch, False, [attachment]),
        ]
        with patch.object(
            decision_context, "load_project_review_answers", return_value=[]
        ):
            (evidence,) = await decision_context.load_decision_messages(
                session, uuid4(), uuid4(), for_clarification=True
            )
        rows = json.loads(evidence.text.splitlines()[-1])
        by_question = {row["question_id"]: row for row in rows}
        self.assertEqual(set(by_question), {q1, q2, q3})
        self.assertEqual(by_question[q1]["answer"], "未定")
        self.assertFalse(by_question[q1]["answer_not_sure"])
        self.assertTrue(by_question[q2]["answer_not_sure"])
        self.assertEqual(by_question[q3]["attachment_ids"], [str(attachment)])
        self.assertEqual({row["batch_id"] for row in rows}, {str(batch)})
        self.assertEqual({r[0] for r in evidence.decision_records}, set(map(str, ids)))
        self.assertFalse(evidence.questions_with_replies)

    def test_clarification_never_prioritizes_replies_by_english_keywords(self):
        records = [("1", str(uuid4()), "確認", "証" * 1000) for _ in range(18)]
        (message,) = decision_context._clarification_evidence(records, {})
        self.assertGreater(len(message.text.encode()), 48_000)
        self.assertEqual(len(message.decision_records), len(records))

    async def test_uses_latest_substantive_answer_and_ignores_non_answers(self):
        session = AsyncMock()
        system_id, version_id = uuid4(), uuid4()
        now = datetime.now(UTC)
        partial_answer = "Three days. Calendar or business days is still undecided."
        question = "How soon are reminders sent?"
        base = "Question 1 · Field mapping version 1\n{}\n\nResponse:\n{}"
        saved = [
            {
                "id": str(uuid4()),
                "created_at": stamp.isoformat(),
                "body": base.format(text, answer),
            }
            for stamp, text, answer in (
                (now - timedelta(minutes=1), question, "Twenty-four hours."),
                (now, question.upper(), partial_answer),
                (now, "Who can approve this?", "Not sure."),
            )
        ]
        revised_question = str(uuid4())
        session.execute.return_value = [
            (uuid4(), now, "Which market is in scope?", "Japan", str(uuid4()), True),
            (
                uuid4(),
                now,
                "Where is the answer?",
                "Answer provided in attached document.",
                str(uuid4()),
                True,
            ),
            (
                uuid4(),
                now,
                "Who approves exceptions?",
                "Not sure.",
                revised_question,
                True,
            ),
            (
                uuid4(),
                now - timedelta(minutes=1),
                "Who approves exceptions?",
                "Operations lead.",
                revised_question,
                True,
            ),
        ]
        with patch.object(
            decision_context, "load_project_review_answers", return_value=saved
        ) as load:
            (message,) = await decision_context.load_decision_messages(
                session, system_id, version_id
            )
        load.assert_awaited_once_with(session, system_id, version_id)
        query = session.execute.call_args.args[0].compile()
        self.assertIn(system_id, query.params.values())
        self.assertIn(version_id, query.params.values())
        records = json.loads(message.text[message.text.index("[\n") :])
        self.assertCountEqual(
            [(record["question"], record["answer"]) for record in records],
            [
                (question.upper(), partial_answer),
                ("Which market is in scope?", "Japan"),
            ],
        )
        self.assertIn("ask only for the missing or conflicting detail", message.text)
        self.assertCountEqual(
            message.questions_with_replies,
            [question.upper(), "Which market is in scope?"],
        )

    async def test_required_and_linked_replies_outlive_newer_optional_notes(self):
        session = AsyncMock()
        now = datetime.now(UTC)
        older = now - timedelta(days=1)
        note = uuid4()
        session.execute.return_value = [
            (note, now, "Color?", "青" * 16_000, str(uuid4()), False),
            (uuid4(), older, "Where?", "日本", str(uuid4()), True),
            (uuid4(), older, "TASK-004 action?", "Archive", str(uuid4()), False),
            (uuid4(), older, "Deletion?", "Must log", str(uuid4()), False),
            (uuid4(), older, "Policy?", "Team only", str(uuid4()), None),
            (uuid4(), now, "Policy?", "Own only", str(uuid4()), False),
            (uuid4(), older, "Label?", "List", str(uuid4()), False),
        ]
        included = []
        with patch.object(
            decision_context, "load_project_review_answers", return_value=[]
        ):
            (message,) = await decision_context.load_decision_messages(
                session, uuid4(), uuid4(), included_answers=included
            )
        self.assertIn("is_required", str(session.execute.call_args.args[0]))
        self.assertLessEqual(len(message.text.encode()), 48_000)
        self.assertIn(str(note), message.text)
        self.assertIn("Optional reply omitted", message.text)
        self.assertNotIn("青", message.text)
        self.assertNotIn("Color?", message.questions_with_replies)
        self.assertCountEqual(
            included,
            [
                ("Where?", "日本"),
                ("TASK-004 action?", "Archive"),
                ("Deletion?", "Must log"),
                ("Policy?", "Own only"),
                ("Label?", "List"),
            ],
        )
        self.assertEqual(included, [(q, a) for _, q, a in message.decision_records])

    def test_compact_encoding_retains_all_decisions_before_excluding_any(self):
        records = [(str(uuid4()), f"Question {i}?", "記録" * 8) for i in range(400)]
        result = decision_context._decision_message(records, {records[-1][0]})
        self.assertEqual(result.decision_records, tuple(records))
        self.assertLessEqual(len(result.text.encode()), 48_000)
        payload = json.loads(result.text[result.text.index('{"fields"') :])
        self.assertEqual(payload["records"], [list(row) for row in records])

    async def test_required_overflow_cannot_publish_partial_answers(self):
        session = AsyncMock()
        session.execute.return_value = [
            (uuid4(), datetime.now(UTC), "Required?", "証" * 16_000, str(uuid4()), True)
        ]
        included = []
        with (
            patch.object(
                decision_context, "load_project_review_answers", return_value=[]
            ),
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await decision_context.load_decision_messages(
                session, uuid4(), uuid4(), included_answers=included
            )
        self.assertEqual(caught.exception.error_code, "source_evidence_too_dense")
        self.assertEqual(included, [])

    async def test_no_extra_message_without_usable_answers(self):
        session = AsyncMock()
        session.execute.return_value = []
        with patch.object(
            decision_context, "load_project_review_answers", return_value=[]
        ):
            messages = await decision_context.load_decision_messages(
                session, uuid4(), uuid4()
            )
        self.assertEqual(messages, ())
