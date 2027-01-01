"""Project Conversation starts a revision only for explicit, authorized requests."""

import json
import re
from contextlib import asynccontextmanager, nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase
from uuid import UUID, uuid4

from sqlalchemy import delete, select

from core.v1.api.agents.change_request_api import router as question_router
from core.v1.services.agents.jobs import AgentRunService, AgentRunWorker
from core.v1.services.agents.runtime.quality_review_models import ArtifactQualityReview
from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    RequirementChangeProposalOutput,
    ReviewAnswerOutput,
    ReviewSuggestion,
    SavedAnswerAssessment,
    StageChangeOutput,
)
from core.v1.services.context.artifact_comparison import (
    comparison_request,
    describe_changes,
)
from core.v1.services.context.chat_changes import (
    bind_proposal_selection,
    may_request_change,
    requirement_rename,
)
from core.v1.services.context.package_revision import (
    PackageRevision,
    StatementEdit,
    saved_package,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.services.system import SystemService
from core.v1.services.workspace import AccessService
from model.api.v1.context import ChatAction
from model.api.v1.conversation import StageChangeProposal
from model.api.v1.system import SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    Approval,
    ArtifactChangeRequest,
    ArtifactObject,
    Message,
)
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    _package_result,
    requirements_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import MessageKind, ReviewGate, RoleKey


class ChangeIntentTests(TestCase):
    def test_only_standalone_renames_use_the_title_path(self):
        titles = {"REQ-002": "Administrator password and username setup CLI"}
        self.assertEqual(
            requirement_rename(
                "Administrator password and username setup CLI.  "
                "rename this to admin password and username setup cli",
                titles,
            ),
            ("REQ-002", titles["REQ-002"], "admin password and username setup cli"),
        )
        self.assertEqual(
            requirement_rename('Rename REQ-002 to "Admin setup"', titles),
            ("REQ-002", titles["REQ-002"], "Admin setup"),
        )
        for message in (
            "Rename REQ-002 to Admin setup and require 12 characters",
            'Rename REQ-002 to "Admin setup" and update the password rule',
            "Rename REQ-002 to Admin setup. Change the username policy.",
            "Rename the diagram to Admin setup",
        ):
            self.assertIsNone(requirement_rename(message, titles))
        self.assertIsNone(
            requirement_rename(
                "Rename Administrator password and username setup CLI to Admin setup",
                {**titles, "REQ-003": titles["REQ-002"]},
            )
        )

    def test_redirected_proposal_keeps_its_full_review_scope(self):
        selected = {
            "artifact_id": str(uuid4()),
            "target_id": "SCR-001",
            "revision_mode": "appearance_only",
        }
        redirected = StageChangeProposal(
            artifact_id=uuid4(),
            kind="architecture_design",
            change="Review the requested change.",
        )
        self.assertFalse(bind_proposal_selection(redirected, selected).selection())

    def test_batch_rejects_incomplete_duplicate_or_suggestion_turns(self):
        from core.v1.services.conversation.review_reply import explicit_replies

        first = "Question 1 · Field mapping version 1\nWho?\n\nDiscussion:\nManagers."
        second = "Question 2 · Field mapping version 1\nWhen?\n\nDiscussion:\nTBD"
        stale = second.replace("TBD", "Today.").replace("version 1", "version 2")
        for items in (
            [first, first],
            [first, second],
            [first, stale],
            [first, ""],
            [first, None],
        ):
            self.assertFalse(explicit_replies("Review answers\n" + json.dumps(items)))
        self.assertFalse(
            explicit_replies(
                "Review answers\n"
                + json.dumps([first, second.replace("TBD", "Today.")]),
                suggestion=True,
            )
        )

    def test_redraw_commands_take_precedence_over_incidental_comparison_words(self):
        for message in (
            "Regenerate the actual Data Flow artifact as a new draft version. "
            "Do not simply describe the proposed changes in this conversation.",
            "Please re-create Data Flow with the changes from the latest requirements.",
            "Could you please redraw Data Flow with a different layout in version 2?",
        ):
            with self.subTest(message=message):
                self.assertIsNone(comparison_request(message, "data_design"))
                self.assertTrue(may_request_change(message))

    def test_comparisons_involving_redraws_stay_read_only(self):
        self.assertEqual(
            comparison_request(
                "Compare Data Flow v1 and v3. Do not regenerate it.", "data_design"
            ),
            (["data_flow_design"], [1, 3]),
        )
        self.assertEqual(
            comparison_request("What changed in the latest Data Flow?", "data_design"),
            (["data_flow_design"], ["latest"]),
        )

    def test_version_question_distinguishes_target_from_baseline(self):
        for question, expected in [
            ("What are the new additions/changes made in the version 2?", [2]),
            (
                "Why was the new version created then? "
                "How does it differ from the version 1?",
                [1, "latest"],
            ),
            ("How does v2 differ from v1?", [2, 1]),
            ("What was added in revision 2?", [2]),
            ("What changed since v1?", [1, "latest"]),
            ("What changed in this version?", []),
            ("Why was the new version created then?", []),
            ("Why was version 2 created?", [2]),
        ]:
            with self.subTest(question=question):
                self.assertEqual(
                    comparison_request(question, "context"),
                    (["context_package"], expected),
                )
        self.assertEqual(
            comparison_request(
                "What changed in v2?", "data_design", section="data_flow_design"
            ),
            (["data_flow_design"], [2]),
        )
        for message in (
            "Could you please update Context review with the changes made in v2?",
            "Are animations approved for version 2?",
            "Should I include these additions in the next version?",
            "What changed in the pricing policy?",
        ):
            with self.subTest(message=message):
                self.assertIsNone(comparison_request(message, "context"))

    def test_context_comparison_distinguishes_classification_from_citation_changes(
        self,
    ):
        source = uuid4()
        statement = "# Context Package\n\n## Scope\n\n- **Supported:** Sign up. "
        original = (
            statement + f"[BRD | {source}]\n\n## Source register\n"
            f"\n- Source: [BRD | {source}]"
        )
        compact = (
            statement + "[source 1]\n\n## Source register\n"
            f"\n- Source: [source 1] [BRD | {source}]"
        )
        unchanged = describe_changes(original, compact, kind="context_package")
        self.assertIn("No Context statements", unchanged)
        changed = describe_changes(
            original, compact.replace("Supported", "Assumption"), kind="context_package"
        )
        self.assertIn("assumption: Sign up.", changed)
        self.assertNotIn(str(source), changed)
        legacy = f"# Scope\nSign up. [BRD | {source}]"
        difference = describe_changes(
            legacy,
            legacy.replace("Sign up.", "Sign up and sign in."),
            kind="context_package",
        )
        self.assertIn("sign in.", difference)
        self.assertNotIn(str(source), difference)

    def test_explicit_redraw_requests_can_start_review(self):
        for message in (
            "Recreate the Data Flow with all agent steps.",
            "Please re-create it with the gates we discussed.",
            "Can you regenerate the data flow with each scenario?",
            "Could you please re-generate this diagram?",
            "Redraw the flow with the rejection paths.",
            "Update Data Flow to audit failed consent reads.",
            "Hey, regenerate Data Flow. Do not change the approved requirements.",
            "Hi please redraw Data Flow. Don't edit approved business requirements.",
        ):
            with self.subTest(message=message):
                self.assertTrue(may_request_change(message))

    def test_descriptions_questions_and_opt_outs_do_not_redraw(self):
        for message in (
            "Why don't we have agent flow and all the gates?",
            "describe here also",
            "Can you explain how to recreate the data flow?",
            "Should we regenerate the diagram?",
            "Don't recreate it or add gates.",
            "Never re-generate or replace this diagram.",
            "Recreate the diagram in chat only.",
            "Redraw Data Flow. Do not change approved requirements or the diagram.",
            "Regenerate Data Flow. Don't change approved requirements. Do not save.",
            "Hey, regenerate Data Flow. Don't change the current version.",
            "Regenerate the requirements. Do not change the approved requirements.",
            '"Recreate the flow with all steps."',
        ):
            with self.subTest(message=message):
                self.assertFalse(may_request_change(message))

    def test_qa_tracker_chat_guards(self):
        from core.v1.services.agents.runtime.schemas import StageChangeOutput

        split = StageChangeOutput(
            kind="entity_relationship_design",
            change="Split leads into leads and lead_contacts.",
            requires_mapping_refresh=True,
        )
        self.assertTrue(split.requires_mapping_refresh)
        rename = StageChangeOutput(
            kind="entity_relationship_design",
            change="Rename every table primary key to id.",
            pk_rename_target="id",
        )
        self.assertEqual(rename.pk_rename_target, "id")
        self.assertTrue(
            may_request_change("split the leads table into leads and lead_contacts")
        )


class ChatChangesTests(RequirementsLifecycleCase):
    async def confirm(self, text, **options):
        """Simulate a model accepting the previous proposal without rewriting it."""
        return await self.chat(
            text,
            output=GroundedChatOutput(
                answer="I’ll use the saved proposal.",
                evidence_basis="conversation",
                change_intent="confirm_previous",
            ),
            **options,
        )

    async def chat(
        self,
        text,
        *,
        output=None,
        thread=None,
        stage="requirements",
        section_kind=None,
        intent=None,
        review_artifact=None,
        review_kind="requirement_baseline",
        change_selection=None,
    ):
        self.provider = LifecycleProvider(
            [
                _agent_result(
                    output
                    or GroundedChatOutput(
                        answer="I can suggest the change.",
                        evidence_basis="conversation",
                    ),
                    "c",
                )
            ]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "message": text,
                **(change_selection or {}),
                "stage_key": stage,
                **({"section_kind": section_kind} if section_kind else {}),
                **({"review_intent": intent} if intent else {}),
                **(
                    {"review_artifact_id": str(review_artifact)}
                    if review_artifact
                    else {}
                ),
                **(
                    {"conversation_id": str(thread)}
                    if thread
                    else {
                        "view_key": (
                            f"{PROJECT_CONVERSATION_VIEW_KEY}:{review_kind}"
                            if review_artifact
                            else PROJECT_CONVERSATION_VIEW_KEY
                        )
                    }
                ),
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        return await self.session.get(Message, UUID(event["chat_message_id"]))

    async def test_long_chat_message_reaches_storage_and_provider_intact(self):
        message = (
            "Explain the following workflow.\n" + "承認の流れ\n" * 2000 + "End of flow."
        )
        reply = await self.chat(message)
        saved = await self.session.get(Message, reply.reply_to_message_id)
        self.assertEqual(saved.body, message)
        self.assertEqual(self.provider.requests[-1].messages[-1].text, message)

    @staticmethod
    def requirement_change(intent="apply"):
        return GroundedChatOutput(
            answer="The requirement would change.",
            evidence_basis="conversation",
            change_intent=intent,
            requirement_change=RequirementChangeProposalOutput(
                requirement_id="REQ-001",
                change="Set the minimum length to 9 characters.",
            ),
        )

    async def test_attached_review_answer_does_not_start_requirement_revision(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        reply = await self.chat(
            "Question 3 · Field mapping version 1\nWhich threshold should we use?"
            "\n\nResponse:\nSet the due-soon window to the next 72 hours.",
            output=self.requirement_change(),
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIsNone(reply.requirement_change)

    async def test_durable_chat_closes_the_question_only_after_a_decision(self):
        def baseline(context_id):
            result = requirements_result(context_id)
            return [
                replace(
                    result,
                    output=result.output.model_copy(
                        update={"open_questions": ["Who can archive a task?"]}
                    ),
                )
            ]

        await self.approve_context(baseline)
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        question = (
            "Question 1 · Business requirements version 1\nWho can archive a task?"
        )
        answer = "Only managers can archive a task."
        completion = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )

        @asynccontextmanager
        async def fixture_session():
            yield self.session

        class QueueFixtureWorker(AgentRunWorker):
            async def _record_event(self, _run_id, _event_type, _payload):
                # This rollback-only fixture shares the workflow session. The
                # real worker uses a separate session for outbox writes.
                return None

        async def send(text, output, thread=None):
            self.provider = LifecycleProvider([_agent_result(output, "c")])
            submitted = await AgentRunService.submit(
                self.session,
                self.principal,
                self.system.id,
                ChatAction(
                    action="chat",
                    conversation_id=thread,
                    stage_key="requirements",
                    view_key=PROJECT_CONVERSATION_VIEW_KEY if not thread else None,
                    section_kind="requirement_baseline",
                    review_artifact_id=UUID(
                        completion["requirement_baseline_artifact_id"]
                    ),
                    message=text,
                ),
                uuid4(),
            )
            worker = QueueFixtureWorker(
                SimpleNamespace(session=fixture_session),
                self.graph,
                lambda: nullcontext(self.provider),
                self.storage,
                worker_id="chat-test",
                lease_seconds=120,
                poll_seconds=0.01,
            )
            self.assertTrue(await worker.run_once())
            run = await self.session.get(AgentRun, submitted.id)
            assert run is not None
            await self.session.refresh(run)
            self.assertEqual(run.status, "completed", run.error_code)
            return run.conversation_id

        thread = await send(
            "Who should be able to archive tasks?",
            GroundedChatOutput(
                answer=f"Question: Who can archive a task?\nSuggested answer: {answer}",
                evidence_basis="conversation",
            ),
        )
        assert thread is not None
        await send(
            answer,
            GroundedChatOutput(
                answer=answer,
                evidence_basis="conversation",
                review_answer=ReviewAnswerOutput(
                    source="user", text=answer, question_ref=1
                ),
            ),
            thread,
        )
        messages = (
            await self.session.scalars(
                select(Message)
                .where(Message.conversation_id == thread)
                .order_by(Message.sequence_no)
            )
        ).all()
        self.assertFalse(messages[0].review_answer_body)
        self.assertEqual(
            messages[-2].review_answer_body, f"{question}\n\nResponse:\n{answer}"
        )
        self.assertEqual(messages[-1].body, "Answer saved.")

    async def test_batch_answers_share_one_review_but_reach_later_stages_separately(
        self,
    ):
        from core.v1.services.build.decisions import prior_owner_replies
        from core.v1.services.lifecycle.decision_context import load_decision_messages
        from core.v1.services.lifecycle.review_answers import list_review_answers

        questions = ["Who may archive tasks?", "When do sessions expire?"]
        answers = ["Only managers can archive.", "After one hour of inactivity."]

        def baseline(context_id):
            result = requirements_result(context_id)
            return [
                replace(
                    result,
                    output=result.output.model_copy(
                        update={"open_questions": questions}
                    ),
                )
            ]

        await self.approve_context(baseline)
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        artifact = UUID(
            self._event_data(
                self.requirements_started_response, "requirements_completed"
            )["requirement_baseline_artifact_id"]
        )
        items = [
            f"Question {i} · Business requirements version 1\n{q}\n\nDiscussion:\n{a}"
            for i, (q, a) in enumerate(zip(questions, answers, strict=True), 1)
        ]
        reply = await self.chat(
            "Review answers\n" + json.dumps(items),
            intent="answer",
            review_artifact=artifact,
        )
        self.assertEqual(reply.body, "Answers saved.")
        self.assertEqual(len(self.provider.requests), 1)
        saved = await list_review_answers(
            self.session, self.principal, self.system.id, artifact
        )
        self.assertCountEqual(
            [row["body"] for row in saved],
            [item.replace("Discussion:", "Response:") for item in items],
        )
        version_id = self.system.working_version_id
        messages = await load_decision_messages(
            self.session, self.system.id, version_id
        )
        for answer in answers:
            self.assertIn(answer, messages[0].text)
        prior = await prior_owner_replies(
            self.session, self.system.id, version_id, self.system.workspace_id
        )
        self.assertEqual(len({row.id for row in prior}), 2)
        self.assertCountEqual([row.answer for row in prior], answers)

    async def test_plain_chat_matches_one_saved_question_without_an_attachment(self):
        questions = [
            "Which roles can archive tasks?",
            "How many days ahead count as due soon?",
        ]

        def baseline(context_id):
            result = requirements_result(context_id)
            return [
                replace(
                    result,
                    output=result.output.model_copy(
                        update={"open_questions": questions}
                    ),
                )
            ]

        await self.approve_context(baseline)
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        completion = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        artifact = completion["requirement_baseline_artifact_id"]
        user_text = "Only managers can archive tasks."
        decision = GroundedChatOutput(
            answer="Managers can archive tasks.",
            evidence_basis="conversation",
            review_answer=ReviewAnswerOutput(
                source="user", text=user_text, question_ref=1
            ),
        )
        for message, ref in (
            ("Can you suggest who should archive tasks?", 1),
            (user_text, 999),
        ):
            output = decision.model_copy(
                update={
                    "review_answer": decision.review_answer.model_copy(
                        update={"question_ref": ref}
                    )
                }
            )
            reply = await self.chat(message, output=output, review_artifact=artifact)
            user_turn = await self.session.get(Message, reply.reply_to_message_id)
            self.assertFalse(user_turn.review_answer_body)
        reply = await self.chat(user_text, output=decision, review_artifact=uuid4())
        user_turn = await self.session.get(Message, reply.reply_to_message_id)
        self.assertFalse(user_turn.review_answer_body)
        self.assertNotIn(
            '"question_ref": 1, "question":',
            "\n".join(m.text for m in self.provider.requests[-1].messages),
        )
        reply = await self.chat(user_text, output=decision, review_artifact=artifact)
        request = self.provider.requests[-1]
        self.assertNotIn(questions[0], request.system_instruction)
        self.assertEqual(request.messages[0].role, "user")
        self.assertIn(user_text, request.messages[-1].text)
        prompt = request.messages[0].text
        self.assertIn(
            '"question_ref": 1, "question": "Which roles can archive tasks?"', prompt
        )
        self.assertIn(
            '"question_ref": 2, "question": "How many days ahead count as due soon?"',
            prompt,
        )
        user_turn = await self.session.get(Message, reply.reply_to_message_id)
        self.assertEqual(user_turn.body, user_text)
        self.assertEqual(
            user_turn.review_answer_body,
            f"Question 1 · Business requirements version 1\n{questions[0]}"
            f"\n\nResponse:\n{user_text}",
        )
        self.assertEqual(reply.body, "Answer saved.")
        self.assertIsNone(reply.change_run_id)
        await self.chat(
            "How long should the due-soon window be?", review_artifact=artifact
        )
        next_prompt = self.provider.requests[-1].messages[0].text
        self.assertNotIn('"question_ref": 1, "question":', next_prompt)
        self.assertIn('"question_ref": 2, "question":', next_prompt)

    async def test_unverified_prerequisite_gets_an_editable_proposal_only(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        question = "Are access, billing and endpoint approval confirmed?"
        decision = "Use offline mode until all prerequisites are verified."
        suggestion = await self.chat(
            f"Question 2 · Data flow version 1\n{question}\n\nDiscussion:\n"
            "Suggest one answer to this question.",
            output=ReviewSuggestion(
                evidence_basis="conversation",
                proposed_answer=decision.replace(" until", "\nuntil"),
                reason="This keeps offline testing available.",
            ),
            intent="suggest",
        )
        request = self.provider.requests[-1]
        self.assertIs(request.response_schema, ReviewSuggestion)
        self.assertIn("When evidence is incomplete", request.system_instruction)
        self.assertEqual(
            suggestion.body,
            f"Question: {question}\nSuggested answer: {decision}\n\n"
            "Reason: This keeps offline testing available.",
        )
        original = await self.session.get(Message, suggestion.reply_to_message_id)
        self.assertIsNone(original.review_answer_body)
        self.assertIsNone(suggestion.change_run_id)

    async def test_questions_form_suggestion_does_not_save_and_answer_does(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        question = (
            "Question 3 · Field mapping version 1\nWhich threshold should we use?"
        )
        advisory = self.requirement_change()
        advisory.review_answer = ReviewAnswerOutput(
            source="user", text="Use the next three days."
        )
        suggestion = await self.chat(
            f"{question}\n\nDiscussion:\nSuggest one answer to this question.",
            output=advisory,
            intent="suggest",
        )
        original = await self.session.get(Message, suggestion.reply_to_message_id)
        self.assertIsNone(original.review_answer_body)
        self.assertIsNone(suggestion.change_run_id)
        answer = "Show tasks due within the next three days."
        saved = await self.chat(
            f"{question}\n\nDiscussion:\n{answer}",
            intent="answer",
            thread=suggestion.conversation_id,
        )
        recorded = await self.session.get(Message, saved.reply_to_message_id)
        self.assertEqual(
            recorded.review_answer_body, f"{question}\n\nResponse:\n{answer}"
        )
        self.assertEqual(saved.body, "Answer saved.")
        self.assertEqual(self.provider.requests, [])
        self.assertIsNone(saved.change_run_id)
        next_reply = await self.chat("Explain why.", thread=saved.conversation_id)
        self.assertNotEqual(next_reply.body, "Answer saved.")

    async def test_requirements_answer_reports_saved_when_no_revision_starts(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        question = (
            "Question 1 · Business requirements version 1\n"
            "How should advisors record consent before scheduling contact?"
        )
        answer = "Advisors must record written consent."
        response = await self.chat(
            f"{question}\n\nDiscussion:\n{answer}",
            output=self.requirement_change(intent="advisory"),
            intent="answer",
        )
        self.assertEqual(response.body, "Answer saved.")
        self.assertIsNone(response.change_run_id)
        user_turn = await self.session.get(Message, response.reply_to_message_id)
        self.assertEqual(
            user_turn.review_answer_body, f"{question}\n\nResponse:\n{answer}"
        )

    async def test_requirements_review_answer_queues_one_revision(self):
        prompt = "How should advisors record consent before scheduling contact?"

        def baseline(context_id):
            result = requirements_result(context_id)
            result.output.open_questions = [prompt, "Which timezone applies?"]
            return [result]

        context_id = await self.approve_context(baseline)
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        base = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        question = (
            "Question 1 · Business requirements version 1\n"
            "How should advisors record consent before scheduling contact?"
        )
        answer = "Advisors must record written consent. Verbal consent is not enough."
        output = self.requirement_change()
        output.requirement_change.change = answer
        reply = await self.chat(
            f"{question}\n\nDiscussion:\n{answer}", output=output, intent="answer"
        )
        self.assertEqual(reply.body, "Answer saved. I’ll update REQ-001.")
        user = await self.session.get(Message, reply.reply_to_message_id)
        self.assertEqual(user.review_answer_body, f"{question}\n\nResponse:\n{answer}")
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.action, "start_requirements")
        feedback = await self.session.scalar(
            select(ArtifactChangeRequest.comment).where(
                ArtifactChangeRequest.artifact_id
                == UUID(base["requirement_baseline_artifact_id"])
            )
        )
        self.assertEqual(feedback, f"REQ-001 · {answer}")

        repeated = await self.confirm("do it", thread=reply.conversation_id)
        self.assertIsNone(repeated.change_run_id)
        self.assertEqual(repeated.body, "That change is queued.")
        changed = (
            requirements_result(context_id)
            .output.requirements[0]
            .model_copy(update={"title": "Require written consent"})
        )
        from core.v1.services.requirements.answer_batch import AnswerPlan, AnswerReview

        changed.implementation_details[0].detail = answer
        self.provider = LifecycleProvider([_agent_result(changed, "r")])
        generate = self.provider.generate

        async def review_answer(request):
            if request.response_schema is AnswerPlan:
                key = next(iter(json.loads(request.messages[-1].text)["answers"]))
                return _agent_result(
                    AnswerPlan(
                        targets=[{"answer_id": key, "requirement_ids": ["REQ-001"]}]
                    ),
                    "map",
                )
            if request.response_schema is AnswerReview:
                key = next(iter(json.loads(request.messages[-1].text)["answers"]))
                return _agent_result(
                    AnswerReview(
                        checks=[
                            {
                                "answer_id": key,
                                "requirement_id": "REQ-001",
                                "verdict": "verified",
                                "evidence": answer,
                                "issue": "",
                            }
                        ]
                    ),
                    "check",
                )
            return await generate(request)

        self.provider.generate = review_answer
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=run.request_payload
        )
        revised = self._event_data(response, "requirements_completed")
        updated = next(
            data.decode()
            for data in self.storage.values.values()
            if b"## REQ-001 " in data and b"Require written consent" in data
        )
        self.assertNotIn(prompt, updated)
        self.assertIn("- Which timezone applies?", updated)
        self.assertNotEqual(
            revised["requirement_baseline_artifact_id"],
            base["requirement_baseline_artifact_id"],
        )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_requirements_approval"
        )

    async def test_unbound_or_advisory_requirements_replies_do_not_queue(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        for version, answer, intent, target, recorded in (
            ("version 2", "Use written consent.", "apply", "REQ-001", True),
            (
                "working draft based on version 1",
                "Use written consent.",
                "apply",
                "REQ-001",
                True,
            ),
            ("version 1", "Use written consent.", "apply", "REQ-999", True),
            ("version 1", "Use written consent.", "advisory", "REQ-001", True),
            ("version 1", "Use written consent.", "apply", "NEW", True),
            (
                "version 1",
                "Use written consent. Do not update the requirement.",
                "apply",
                "REQ-001",
                True,
            ),
            ("version 1", "Suggest an answer", "apply", "REQ-001", False),
        ):
            with self.subTest(
                version=version, answer=answer, intent=intent, target=target
            ):
                question = (
                    f"Question 1 · Business requirements {version}\n"
                    "How should advisors record consent?"
                )
                reply = await self.chat(
                    f"{question}\n\nDiscussion:\n{answer}",
                    output=GroundedChatOutput(
                        answer="Understood.",
                        evidence_basis="conversation",
                        change_intent=intent,
                        review_answer={
                            "source": "user",
                            "text": "Use written consent.",
                        },
                        requirement_change={
                            "requirement_id": target,
                            "change": "Use written consent.",
                        },
                    ),
                )
                self.assertIsNone(reply.change_run_id)
                self.assertIsNone(reply.requirement_change)
                user = await self.session.get(Message, reply.reply_to_message_id)
                self.assertEqual(bool(user.review_answer_body), recorded)

    async def test_legacy_response_requires_a_relevant_decision(self):
        await self.approve_context()
        context = "Question 4 · Field mapping version 1\nHow long is a session?"
        wrong = context + "\n\nResponse:\nFlag tasks due within 24 hours."
        reply = await self.chat(
            wrong,
            output=GroundedChatOutput(
                answer="That threshold applies to tasks. How long is a session?",
                evidence_basis="conversation",
            ),
        )
        user = await self.session.get(Message, reply.reply_to_message_id)
        self.assertEqual(user.body, wrong)
        self.assertEqual(user.review_answer_body, "")
        answer = "Sessions expire after 24 hours."
        reply = await self.chat(
            answer,
            thread=reply.conversation_id,
            output=GroundedChatOutput(
                answer="Understood.",
                evidence_basis="conversation",
                review_answer={"source": "user", "text": answer},
            ),
        )
        user = await self.session.get(Message, reply.reply_to_message_id)
        self.assertEqual(user.review_answer_body, context + "\n\nResponse:\n" + answer)

    async def test_accept_review_recommendation_in_natural_language(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        context = "Question 3 · Field mapping version 1\nWhat counts as due soon?"
        rule = "An unfinished task due within the next 24 hours."
        for phrase, attached in (("sounds good to me", True), ("use it", False)):
            first = await self.chat(
                context + "\n\nDiscussion:\nsuggest anything",
                output=GroundedChatOutput(
                    answer="Question: What counts as due soon?\nSuggested answer: "
                    + rule,
                    evidence_basis="conversation",
                ),
            )
            self.assertIsNone(
                (
                    await self.session.get(Message, first.reply_to_message_id)
                ).review_answer_body
            )
            text = context + "\n\nDiscussion:\n" + phrase if attached else phrase
            reply = await self.chat(
                text,
                thread=first.conversation_id,
                output=GroundedChatOutput(
                    answer="Understood.",
                    evidence_basis="conversation",
                    review_answer={"source": "recommendation", "text": rule},
                ),
            )
            user = await self.session.get(Message, reply.reply_to_message_id)
            self.assertEqual(user.body, text)
            self.assertEqual(
                user.review_answer_body, context + "\n\nResponse:\n" + rule
            )
            self.assertEqual(reply.body, "Answer saved. " + rule)
            self.assertIsNone(reply.change_run_id)

    async def test_unresolved_choice_keeps_question_open(self):
        await self.approve_context()
        context = (
            "Question 3 · Field mapping version 1\nWhat counts as due soon?"
            "\n\nDiscussion:\n"
        )
        first = await self.chat(
            context + "suggest options",
            output=GroundedChatOutput(
                answer="Choose 24 hours or 3 days.",
                evidence_basis="conversation",
            ),
        )
        for decision in (None, {"source": "recommendation", "text": "7 days"}):
            reply = await self.chat(
                context + "apply it",
                thread=first.conversation_id,
                output=GroundedChatOutput(
                    answer="Which window should I use?",
                    evidence_basis="conversation",
                    review_answer=decision,
                ),
            )
            self.assertIsNone(
                (
                    await self.session.get(Message, reply.reply_to_message_id)
                ).review_answer_body
            )
            self.assertIsNone(reply.change_run_id)

    async def test_send_queues_a_new_requirement_version_without_an_apply_step(self):
        context_id = await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        base = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        reply = await self.chat(
            "The password must be at least 9 characters.",
            output=self.requirement_change(),
        )
        self.assertEqual(reply.body, "I’ll update REQ-001.")
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.action, "start_requirements")
        feedback = await self.session.scalar(
            select(ArtifactChangeRequest).where(
                ArtifactChangeRequest.artifact_id
                == UUID(base["requirement_baseline_artifact_id"]),
            )
        )
        self.assertTrue(feedback.comment.startswith("REQ-001 · "))
        result = requirements_result(context_id)
        changed = result.output.requirements[0].model_copy(
            update={"title": "Require a nine-character password"}
        )
        wrong_id = changed.model_copy(update={"requirement_id": "REQ-099"})
        self.provider = LifecycleProvider(
            [_agent_result(wrong_id, "r"), _agent_result(changed, "r")]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=run.request_payload
        )
        version = self._event_data(response, "requirements_completed")
        self.assertNotEqual(
            version["requirement_baseline_artifact_id"],
            base["requirement_baseline_artifact_id"],
        )
        self.assertEqual(
            parse_sse(response.text)[-1][0], "waiting_for_requirements_approval"
        )

    async def test_questions_do_not_apply_even_when_model_marks_them_actionable(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        changes = select(ArtifactChangeRequest.id)
        before = set(await self.session.scalars(changes))
        reply = await self.chat(
            "What if passwords should be 9 characters?",
            output=self.requirement_change(),
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIsNotNone(reply.requirement_change)
        self.assertIn("Proposed change", reply.body)
        self.assertEqual(set(await self.session.scalars(changes)), before)

    async def test_do_it_queues_previous_proposal_once(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        base = self._event_data(
            self.requirements_started_response, "requirements_completed"
        )
        artifact_id = base["requirement_baseline_artifact_id"]
        proposal = await self.chat(
            "Suggest a different minimum for registration.",
            output=self.requirement_change("advisory"),
            section_kind="requirement_baseline",
            change_selection={
                "change_artifact_id": str(artifact_id),
                "target_id": "REQ-001",
            },
        )
        self.assertIsNone(proposal.change_run_id)
        self.assertEqual(proposal.requirement_change["target_id"], "REQ-001")
        reply = await self.confirm("do it", thread=proposal.conversation_id)
        self.assertIsNotNone(reply.change_run_id)
        feedback = await self.session.scalar(
            select(ArtifactChangeRequest).where(
                ArtifactChangeRequest.artifact_id == UUID(str(artifact_id))
            )
        )
        self.assertEqual(feedback.revision_scope["target_id"], "REQ-001")
        self.assertEqual(len(self.provider.requests), 1)
        repeated = await self.confirm("do it", thread=proposal.conversation_id)
        self.assertIsNone(repeated.change_run_id)
        self.assertEqual("That change is queued.", repeated.body)
        # Older conversations already contain this acknowledgement after a failed run.
        repeated.body = "I already started that change. Its status is shown above."
        run = await self.session.get(AgentRun, reply.change_run_id)
        run.status = "failed"
        await self.session.commit()
        retry = await self.confirm("yes apply this", thread=proposal.conversation_id)
        self.assertIsNotNone(retry.change_run_id, retry.body)
        self.assertNotEqual(retry.change_run_id, run.id)
        second = await self.session.get(AgentRun, retry.change_run_id)
        self.assertEqual(second.conversation_id, run.conversation_id)
        feedback = list(
            await self.session.scalars(
                select(ArtifactChangeRequest.id).where(
                    ArtifactChangeRequest.artifact_id
                    == UUID(reply.requirement_change["artifact_id"])
                )
            )
        )
        self.assertEqual(len(feedback), 1)
        repeated_again = await self.confirm("use it", thread=proposal.conversation_id)
        self.assertIsNone(repeated_again.change_run_id)
        self.assertEqual(repeated_again.body, "That change is queued.")
        # Chat may still link the failed attempt after a retry from Requirements.
        retry.change_run_id = run.id
        second.status = "waiting_human"
        await self.session.commit()
        waiting = await self.confirm("do it", thread=proposal.conversation_id)
        self.assertIsNone(waiting.change_run_id)
        self.assertEqual(waiting.body, "That change is waiting for review.")

    async def test_send_can_queue_approved_context_from_the_same_chat(self):
        base = await self.approve_context()
        reply = await self.chat(
            "Update the Context package to record lead consent.",
            output=GroundedChatOutput(
                answer="I’ll prepare that Context change.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(
                    kind="context_package",
                    change="Record consent before lead follow-up.",
                ),
            ),
        )
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.action, "refresh_context")
        self.assertEqual(run.request_payload["base_artifact_id"], str(base))

    async def test_viewer_intent_does_not_queue_requirement_revision(self):
        await self.approve_context()
        await self.session.execute(
            delete(AccessAssignment).where(
                AccessAssignment.system_id == self.system.id,
                AccessAssignment.user_id == self.principal.user_id,
                AccessAssignment.role_key.in_(
                    (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
                ),
            )
        )
        await self.session.commit()
        reply = await self.client.post(
            f"/systems/{self.system.id}/agent-stream",
            json={
                "action": "chat",
                "stage_key": "requirements",
                "view_key": "project-conversation:requirement_baseline",
                "section_kind": "requirement_baseline",
                "message": "Question 1 · Business requirements version 1\n"
                "What is the minimum password length?\n\nDiscussion:\n9 characters.",
            },
        )
        self.assertEqual(reply.status_code, 403, reply.text)
        self.assertIn("read-only", reply.text)

    async def _assign_single_reviewer(self, gates=ReviewGate):
        member = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                email=f"{uuid4().hex}@example.com",
                password=uuid4().hex,
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        project = await SystemService.update(
            self.session,
            self.principal,
            self.system.id,
            SystemUpdateRequest(
                review_gate_approvers={gate: [member.user_id] for gate in gates}
            ),
            uuid4(),
        )
        self.assertEqual(
            {x.role_key for x in project.owners if x.user_id == member.user_id},
            {RoleKey.REVIEWER},
        )
        return self.principal.model_copy(
            update={
                "user_id": member.user_id,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

    async def _confirm_context_change(self, confirmation="do it"):
        change = (
            "Include click animations and button hover effects on the Sign Up, "
            "Sign In, and My Tasks screens."
        )
        proposal = await self.chat(
            change,
            stage="context",
            section_kind="context_package",
            output=GroundedChatOutput(
                answer="Only a Data Owner can request this change.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(kind="context_package", change=change),
            ),
        )
        self.assertIsNone(proposal.change_run_id)
        self.assertIn("to draft this version for review.", proposal.body)
        self.assertNotIn("Only a Data Owner", proposal.body)
        reply = await self.confirm(
            confirmation,
            stage="context",
            section_kind="context_package",
            thread=proposal.conversation_id,
        )
        self.assertIsNotNone(reply.change_run_id, reply.body)
        self.assertEqual(len(self.provider.requests), 1)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.created_by_id, self.principal.user_id)
        return run

    async def test_model_confirms_exact_context_proposal_once(self):
        original = await self.draft_context()
        self.principal = await self._assign_single_reviewer()
        change = (
            "Add a nullable start_time and deadline in the create task process. "
            "Warn about overlapping timeframes. Add transitions, hover effects "
            "and long press to confirm."
        )
        proposal = await self.chat(
            "Request changes to Context review: " + change,
            stage="context",
            section_kind="context_package",
            output=GroundedChatOutput(
                answer="I can revise the Context package.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(
                    kind="context_package",
                    change="Add a nullable start_time alongside deadline.",
                ),
            ),
        )
        self.assertIsNone(proposal.change_run_id)
        self.assertIn(change, proposal.body)
        reply = await self.confirm(
            "apply", stage="context", thread=proposal.conversation_id
        )
        self.assertIsNotNone(reply.change_run_id, reply.body)
        (request,) = self.provider.requests
        self.assertIn("confirm_previous", request.system_instruction)
        self.assertEqual(request.messages[-1].text, "apply")
        self.assertEqual(request.messages[-2].text, proposal.body)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.request_payload["package_artifact_id"], str(original))
        self.assertEqual(run.request_payload["comment"], change)
        self.assertTrue(run.request_payload["revise_after_request"])
        repeated = await self.confirm(
            "do it", stage="context", thread=proposal.conversation_id
        )
        self.assertIsNone(repeated.change_run_id)
        self.assertEqual(repeated.body, "That change is queued.")

    async def test_advisory_reply_does_not_confirm_a_proposal_by_word_match(self):
        await self.draft_context()
        proposal = await self.chat(
            "Suggest a change to scope.",
            stage="context",
            output=GroundedChatOutput(
                answer="Consider changing scope.",
                evidence_basis="conversation",
                stage_change=StageChangeOutput(
                    kind="context_package", change="Add a scope note."
                ),
            ),
        )
        reply = await self.chat(
            "apply", stage="context", thread=proposal.conversation_id
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIsNone(reply.stage_change)
        self.assertEqual(len(self.provider.requests), 1)

    async def test_linked_context_confirmation_uses_the_same_proposal_once(self):
        original = await self.draft_context()
        self.principal = await self._assign_single_reviewer()
        run = await self._confirm_context_change(
            "Request changes to Context review: do it"
        )
        self.assertEqual(run.request_payload["package_artifact_id"], str(original))
        self.assertIn("hover effects", run.request_payload["comment"])

    async def test_linked_context_confirmation_cannot_apply_a_requirements_proposal(
        self,
    ):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        proposal = await self.chat(
            "Suggest a different minimum for registration.",
            output=self.requirement_change("advisory"),
        )
        reply = await self.confirm(
            "Request changes to Context review: do it", thread=proposal.conversation_id
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIn("Which change should I make?", reply.body)
        self.assertEqual(len(self.provider.requests), 1)

    async def test_single_reviewer_can_confirm_pending_context_revision(self):
        async def read_package(artifact_id):
            stored = await self.session.scalar(
                select(ArtifactObject).where(ArtifactObject.artifact_id == artifact_id)
            )
            return await ArtifactEvidenceService.read_verified(self.storage, stored)

        original = await self.draft_context()
        original_bytes = await read_package(original)
        before = saved_package(original_bytes.decode())
        scope = next(s for s in before.sections if s.heading == "Scope")
        old = scope.statements[0]
        self.principal = await self._assign_single_reviewer()
        run = await self._confirm_context_change()
        self.assertEqual(run.action, "decide_context_package")
        self.assertEqual(run.request_payload["package_artifact_id"], str(original))
        change = run.request_payload["comment"]
        self.assertIn("click animations and button hover effects", change)
        addition = (
            "Sign Up, Sign In, and My Tasks buttons show click animations "
            "and button hover effects."
        )
        self.provider = LifecycleProvider([])
        generate = self.provider.generate
        edits = []
        reviewed_changes = []

        async def revise(request):
            if request.response_schema is not PackageRevision:
                result = await generate(request)
                if isinstance(result.output, ArtifactQualityReview):
                    for check in result.output.coverage:
                        if check.evidence == "CONTEXT-CHANGE":
                            i = before.sections.index(scope)
                            j = len(scope.statements)
                            check.candidate_location = (
                                f"/sections/{i}/statements/{j}/text"
                            )
                            check.candidate_quote = addition
                            reviewed_changes.append(check)
                return result
            note = next(
                m.text
                for m in request.messages
                if change in m.text and "[Conversation note |" in m.text
            )
            note_id = re.search(r"\[Conversation note \| ([0-9a-f-]+)\]", note)[1]
            # The first answer silently adds a citation to unchanged prose.
            # Only the second answer actually adds the requested behavior.
            edit = StatementEdit(
                heading=scope.heading,
                old_text=None if edits else old.text,
                statement=old.model_copy(
                    update={
                        "text": addition if edits else old.text,
                        "source_references": [note_id]
                        if edits
                        else [*old.source_references, note_id],
                    }
                ),
            )
            edits.append(edit)
            return _agent_result(PackageRevision(edits=[edit]), "edit")

        self.provider.generate = revise
        response = await self._stream(run.request_payload)
        self.assertIn("waiting_for_approval", response.text)
        revised = UUID(
            self._event_data(response, "context_package_completed")[
                "context_package_artifact_id"
            ]
        )
        self.assertNotEqual(revised, original)
        self.assertEqual(await read_package(original), original_bytes)
        after = saved_package((await read_package(revised)).decode())
        updated_scope = next(s for s in after.sections if s.heading == "Scope")
        self.assertEqual(updated_scope.statements[-1].text, addition)
        self.assertEqual(len(edits), 2)
        self.assertEqual(len(reviewed_changes), 1)
        self.assertEqual(updated_scope.statements.pop(), edits[1].statement)
        self.assertEqual(after, before)
        pending = await self.session.scalar(
            select(Approval).where(Approval.subject_id == revised)
        )
        self.assertEqual(pending.status, "pending")
        self.assertEqual(pending.reviewer_ids, [str(self.principal.user_id)])

        summary = await self.chat(
            "What are the new additions/changes made in the version 2?",
            stage="context",
            section_kind="context_package",
            review_kind="context_package",
            review_artifact=revised,
        )
        self.assertIn(addition, summary.body)
        self.assertIsNone(summary.change_run_id)
        reason = await self.chat(
            "Why was the new version created then? "
            "How does it differ from the version 1?",
            stage="context",
            section_kind="context_package",
            review_kind="context_package",
            review_artifact=revised,
        )
        self.assertIn("requested changes to v1 before v2 was saved", reason.body)
        self.assertIn(addition, reason.body)
        self.assertEqual(self.provider.requests, [])

    async def test_single_reviewer_can_confirm_approved_context_refresh(self):
        original = await self.approve_context()
        self.principal = await self._assign_single_reviewer()
        run = await self._confirm_context_change()
        self.assertEqual(run.action, "refresh_context")
        self.assertEqual(run.request_payload["base_artifact_id"], str(original))
        self.provider = LifecycleProvider(
            [_package_result("updated interaction design")]
        )
        response = await self.client.post(
            f"/systems/{self.system.id}/agent-stream", json=run.request_payload
        )
        self.assertIn("waiting_for_approval", response.text)

    async def test_unassigned_data_owner_cannot_queue_context_from_other_section(self):
        original = await self.draft_context()
        reviewer = await self._assign_single_reviewer([ReviewGate.CONTEXT])
        reply = await self.chat(
            "Update the Context package to record consent.",
            output=GroundedChatOutput(
                answer="I’ll prepare that Context change.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(
                    kind="context_package", change="Record consent before follow-up."
                ),
            ),
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIn("read-only", reply.body)
        approval = await self.session.scalar(
            select(Approval).where(Approval.subject_id == original)
        )
        self.assertEqual(approval.status, "pending")
        self.assertEqual(approval.reviewer_ids, [str(reviewer.user_id)])

    async def test_pending_context_revision_runs_after_confirmation(self):
        started = await self._stream({"action": "start_context"})
        question = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.message_kind == MessageKind.CLARIFICATION_QUESTION,
            )
        )
        answered = await self._stream(
            {
                "action": "submit_answers",
                "question_batch_id": self._event_data(
                    started, "clarification_completed"
                )["question_batch_id"],
                "answers": [
                    {"question_id": str(question.id), "custom_answer": "India"}
                ],
            }
        )
        original = self._event_data(answered, "context_package_completed")[
            "context_package_artifact_id"
        ]
        proposal = await self.chat(
            "Update the Context package to make the scope explicit.",
            stage="context",
            output=GroundedChatOutput(
                answer="I’ll revise the scope.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(
                    kind="context_package", change="Make the scope explicit."
                ),
            ),
        )
        self.assertIsNone(proposal.change_run_id)
        self.assertIn("to draft this version for review.", proposal.body)
        reply = await self.confirm(
            "do it", stage="context", thread=proposal.conversation_id
        )
        self.assertIsNotNone(reply.change_run_id, reply.body)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertEqual(run.action, "decide_context_package")
        self.provider = LifecycleProvider([_package_result("revised scope")])
        response = await self._stream(run.request_payload)
        self.assertIn("waiting_for_approval", response.text)
        revised = self._event_data(response, "context_package_completed")[
            "context_package_artifact_id"
        ]
        self.assertNotEqual(revised, original)

    async def test_answer_effect_routes_one_verified_change_and_honors_no_change(self):
        self.app.include_router(question_router, prefix="/systems")
        artifact = await self.draft_context()
        result = await self.client.get(f"/systems/{self.system.id}/review-questions")
        group = next(
            g for g in result.json()["groups"] if g["kind"] == "context_package"
        )
        note = group["notes"][0]
        question = f"{note['label']} · Context review version 1\n{note['text']}"

        async def save(effect, answer):
            return await self.chat(
                f"{question}\n\nDiscussion:\n{answer}",
                stage="context",
                intent="answer",
                review_artifact=artifact,
                review_kind="context_package",
                output=SavedAnswerAssessment(
                    effect=effect,
                    evidence_basis="conversation",
                    answer="Checked against the current scope.",
                ),
            )

        first = await save("already_reflected", "Keep the existing consent rule.")
        self.assertIsNone(first.change_run_id)
        self.assertIn("already covers", first.body)
        self.assertIs(self.provider.requests[0].response_schema, SavedAnswerAssessment)
        second = await save("update", "Expire consent after 30 minutes.")
        self.assertIsNotNone(second.change_run_id, second.body)
        run = await self.session.get(AgentRun, second.change_run_id)
        self.assertEqual(run.action, "decide_context_package")
        self.assertIn("30 minutes", run.request_payload["comment"])
        self.assertTrue(run.request_payload["revise_after_request"])

    async def test_project_questions_can_open_and_revise_a_pending_context_question(
        self,
    ):
        self.app.include_router(question_router, prefix="/systems")
        artifact_id = await self.draft_context()
        url = f"/systems/{self.system.id}/review-questions"
        before = await self.client.get(url)
        self.assertEqual(before.status_code, 200, before.text)
        item = next(
            group
            for group in before.json()["groups"]
            if group["kind"] == "context_package"
        )
        note = item["notes"][0]
        self.assertEqual(item["artifact_id"], str(artifact_id))
        linked_question = f"{note['label']} · Context review version 1\n{note['text']}"
        reply = await self.chat(
            f"{linked_question}\n\nDiscussion:\nApply the saved data rules to consent.",
            stage="context",
            intent="answer",
            review_artifact=artifact_id,
            review_kind="context_package",
            output=GroundedChatOutput(
                answer="The answer changes the current scope.",
                evidence_basis="conversation",
                change_intent="apply",
                stage_change=StageChangeOutput(
                    kind="context_package",
                    change="Apply the saved data rules to consent.",
                ),
            ),
        )
        self.assertTrue(reply.body.startswith("Answer saved."), reply.body)
        run = await self.session.get(AgentRun, reply.change_run_id)
        self.assertIsNotNone(run)
        self.assertEqual(run.action, "decide_context_package")
        self.assertEqual(run.request_payload["decision"], "request_changes")
        after = await self.client.get(url)
        self.assertEqual(after.status_code, 200, after.text)
        self.assertEqual(
            after.json()["answers"][0]["body"],
            f"{linked_question}\n\nResponse:\nApply the saved data rules to consent.",
        )
        self.assertIn("revised Context package", after.json()["answers"][0]["outcome"])
        self.provider = LifecycleProvider([_package_result("revised consent scope")])
        revised = await self._stream(run.request_payload)
        current = self._event_data(revised, "context_package_completed")
        self.assertNotEqual(current["context_package_artifact_id"], str(artifact_id))
        self.assertIn("waiting_for_approval", revised.text)

    async def test_do_it_without_a_proposal_asks_for_target(self):
        reply = await self.confirm("Do it.")
        self.assertIsNone(reply.change_run_id)
        self.assertIn("Which change should I make?", reply.body)
