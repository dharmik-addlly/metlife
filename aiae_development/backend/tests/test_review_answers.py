"""Verify review-answer history is read-only and scoped to saved human inputs."""

import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.lifecycle import review_answers
from utils.v1.errors import NotFoundError


class ReviewAnswerTests(unittest.IsolatedAsyncioTestCase):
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
