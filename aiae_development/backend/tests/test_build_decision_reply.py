"""Regression coverage for answering Build decisions in an ordinary chat message."""

from unittest import TestCase
from uuid import uuid4

from sqlalchemy import select

from core.v1.api.agents.lifecycle_api import router as lifecycle_router
from core.v1.services.agents.jobs.store import AgentRunStore
from core.v1.services.build.decision_reply import match_build_reply
from model.database.v1 import AgentRun, AgentRunEvent, Conversation, Message
from tests.build_lifecycle_fixture import BuildLifecycleCase

PASSWORD = (
    "Password storage encryption standards, session idle timeout duration, maximum "
    "failed attempt lockout limits, and account recovery policies for "
    "application-managed user accounts require formal security governance decisions."
)
GOVERNANCE = (
    "Password storage encryption standards, session idle timeouts, maximum failed "
    "attempt lockout limits, and account recovery policies remain open security "
    "governance decisions."
)
TELEMETRY = "What telemetry and APM tools should be used to monitor response times?"
BASELINE = (
    "Use Argon2id for password hashing, a 30-minute session idle timeout, and "
    "a 15-minute lockout after 5 failed login attempts. Use verified email for "
    "account recovery."
)
SCOPE_CHANGE = (
    r"3\. **Account Lockout and Rate Limiting (TC-004):** Include lockout "
    "and rate-limiting checks in the implementation plan."
)
NUMBERED_REPLY = (
    rf"1\. **Password and Account Security:** {BASELINE}"
    "\n\n"
    r"2\. **Security Governance:** Adopt the same security baseline: 30-minute idle "
    "timeout, 15-minute lockout after 5 attempts, and verified email-based recovery."
    "\n\n" + SCOPE_CHANGE
)


class BuildDecisionMatchingTests(TestCase):
    def test_pasted_sections_bind_by_topic_not_order_and_preserve_scope_change(self):
        questions = {"telemetry": TELEMETRY, "governance": GOVERNANCE, "pw": PASSWORD}
        self.assertEqual(
            match_build_reply(NUMBERED_REPLY, questions, questions),
            (True, {"pw": BASELINE, "governance": BASELINE}, [SCOPE_CHANGE]),
        )

    def test_question_or_scope_request_stays_ordinary_chat(self):
        questions = {"monitoring": TELEMETRY}
        for message in (
            "1. Which monitoring tool should we choose?",
            "1. Update the approved test plan.",
            "Can you compare the monitoring tools?",
        ):
            with self.subTest(message=message):
                self.assertEqual(
                    match_build_reply(message, questions, questions), (False, {}, [])
                )

    def test_conflicting_replies_do_not_overwrite_one_another(self):
        questions = {"governance": GOVERNANCE, "pw": PASSWORD}
        message = NUMBERED_REPLY.replace("30-minute idle", "60-minute idle")
        _, saved, unsaved = match_build_reply(message, questions, questions)
        self.assertEqual(saved, {"governance": BASELINE, "pw": BASELINE})
        self.assertEqual(len(unsaved), 2)
        self.assertIn("60-minute", unsaved[0])
        message = f"1. {BASELINE}\n1. Use a 60-minute session idle timeout."
        _, saved, unsaved = match_build_reply(message, questions, questions)
        self.assertEqual(saved, {})
        self.assertEqual(len(unsaved), 2)

    def test_plain_decision_can_answer_a_matching_open_item(self):
        questions = {"telemetry": TELEMETRY, "pw": PASSWORD, "governance": GOVERNANCE}
        self.assertEqual(
            match_build_reply(BASELINE, questions, questions),
            (True, {"pw": BASELINE, "governance": BASELINE}, []),
        )
        self.assertEqual(
            match_build_reply(BASELINE, questions, {"telemetry": TELEMETRY}),
            (False, {}, []),
        )


class BuildDecisionReplyTests(BuildLifecycleCase):
    open_build_question = PASSWORD
    additional_build_questions = (GOVERNANCE, TELEMETRY)

    async def test_bulk_reply_persists_and_resumes_only_after_final_answer(self):
        self.app.include_router(lifecycle_router, prefix="/systems")
        url = f"/systems/{self.system.id}/build/decisions"
        loaded = await self.client.get(url)
        self.assertEqual(loaded.status_code, 200, loaded.text)
        data = loaded.json()
        scope_key = data["scope_key"]
        by_text = {row["question"]: row["id"] for row in data["decisions"]}
        run = AgentRun(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            action="start_build",
            request_payload={"action": "start_build"},
            request_hash="0" * 64,
            status="waiting_human",
            current_stage="build",
            correlation_id=uuid4(),
            error_code="build_decision_required",
        )
        self.session.add(run)
        await self.session.flush()
        await AgentRunStore.append(
            self.session,
            run,
            "build_decision_required",
            {"scope_key": scope_key, "decision_ids": list(by_text.values())},
        )
        await self.session.commit()

        async def send(message, seen_key=scope_key, status=200):
            response = await self.client.post(
                url + "/reply", json={"scope_key": seen_key, "message": message}
            )
            self.assertEqual(response.status_code, status, response.text)
            return response.json()

        await send(NUMBERED_REPLY, "build-decisions-0000000000000000", 409)
        self.assertFalse((await send("What are the Build decisions?"))["handled"])
        recorded = await send(NUMBERED_REPLY)
        self.assertEqual(recorded["matched_count"], 2)
        self.assertFalse(recorded["resumed"])
        self.assertEqual(recorded["unsaved_parts"], [SCOPE_CHANGE])
        self.assertEqual(recorded["blocking_decision_ids"], [by_text[TELEMETRY]])
        await self.session.refresh(run)
        self.assertEqual(run.status, "waiting_human")

        position = next(
            i
            for i, row in enumerate(data["decisions"], 1)
            if row["id"] == by_text[TELEMETRY]
        )
        final = f"{position}. Use the team's existing telemetry service."
        self.assertTrue((await send(final))["resumed"])
        self.assertFalse((await send(final))["resumed"])
        await self.session.refresh(run)
        self.assertEqual(run.status, "queued")
        events = await self.session.scalars(
            select(AgentRunEvent).where(
                AgentRunEvent.run_id == run.id,
                AgentRunEvent.event_type == "build_resumed",
            )
        )
        self.assertEqual(len(list(events)), 1)
        messages = await self.session.scalars(
            select(Message)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.system_id == self.system.id,
                Message.question_topic.in_(by_text.values()),
            )
        )
        self.assertCountEqual(
            [(message.question_topic, message.body) for message in messages],
            [
                (by_text[PASSWORD], BASELINE),
                (by_text[GOVERNANCE], BASELINE),
                (by_text[TELEMETRY], "Use the team's existing telemetry service."),
            ],
        )
