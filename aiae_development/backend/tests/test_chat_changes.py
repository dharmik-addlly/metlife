"""Project Conversation starts a revision only for explicit, authorized requests."""

from uuid import UUID

from sqlalchemy import delete, select

from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    RequirementChangeProposalOutput,
    StageChangeOutput,
)
from model.database.v1 import AccessAssignment, AgentRun, ArtifactChangeRequest, Message
from tests.agent_stream_fakes import parse_sse
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    _package_result,
    requirements_result,
)
from tests.requirements_lifecycle_fixture import RequirementsLifecycleCase
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import MessageKind, RoleKey


class ChatChangesTests(RequirementsLifecycleCase):
    async def chat(self, text, *, output=None, thread=None, stage="requirements"):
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
                "stage_key": stage,
                **(
                    {"conversation_id": str(thread)}
                    if thread
                    else {"view_key": PROJECT_CONVERSATION_VIEW_KEY}
                ),
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        event = self._event_data(response, "chat_completed")
        return await self.session.get(Message, UUID(event["chat_message_id"]))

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
        self.provider = LifecycleProvider([_agent_result(changed, "r")])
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
        self.assertEqual(set(await self.session.scalars(changes)), before)

    async def test_do_it_queues_previous_proposal_once(self):
        await self.approve_context()
        self.grant_roles(RoleKey.BUSINESS_OWNER)
        await self.session.commit()
        proposal = await self.chat(
            "Suggest a different minimum for registration.",
            output=self.requirement_change("advisory"),
        )
        self.assertIsNone(proposal.change_run_id)
        reply = await self.chat("do it", thread=proposal.conversation_id)
        self.assertIsNotNone(reply.change_run_id)
        self.assertEqual(self.provider.requests, [])
        repeated = await self.chat("do it", thread=proposal.conversation_id)
        self.assertIsNone(repeated.change_run_id)
        self.assertIn("already started", repeated.body)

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
        reply = await self.chat(
            "Change the password length to 9 characters.",
            output=self.requirement_change(),
        )
        self.assertIsNone(reply.change_run_id)
        self.assertIn("Business Owner or Technical Owner", reply.body)

    async def test_pending_context_is_revised_by_the_same_send(self):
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
        reply = await self.chat(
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

    async def test_do_it_without_a_proposal_asks_for_target(self):
        reply = await self.chat("Do it.")
        self.assertIsNone(reply.change_run_id)
        self.assertIn("Which change should I make?", reply.body)
