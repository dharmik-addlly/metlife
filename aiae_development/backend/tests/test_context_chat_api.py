import asyncio
import hashlib
import json
import unittest
from collections.abc import Awaitable, Callable
from dataclasses import replace
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import func, select, update

from core.v1.api.agents.agent_run_api import router as agent_run_router
from core.v1.api.agents.agent_stream_api import router as agent_stream_router
from core.v1.integrations.gemini.dependency import get_agent_stream_provider
from core.v1.services.agents.graph import AgentGraphManager, get_agent_graph
from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.schemas import (
    GroundedChatOutput,
    RequirementChangeProposalOutput,
    ReviewAnswerOutput,
)
from core.v1.services.agents.workflow import AgentWorkflowService
from core.v1.services.auth import get_current_principal
from core.v1.services.context.context_chat_service import ContextChatService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.conversation.message_service import MessageService
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.lifecycle.execution_service import ExecutionService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ChatAction, ContextResponseGenerateRequest
from model.api.v1.conversation import MessageCreateRequest
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
    SourceCategory,
    System,
    SystemVersion,
    WorkItem,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    RoleKey,
    SystemVersionStatus,
)
from utils.v1.errors import AuthorizationError, ConflictError, ProviderUnavailableError


class MemoryStorage:
    def __init__(self, values: dict[str, bytes], session) -> None:
        self.values = values
        self.session = session

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("source bytes were read inside a database transaction")

        async def chunks():
            yield self.values[object_key]

        return chunks()


class InspectingProvider:
    def __init__(
        self,
        session,
        result: AIResult | None = None,
        *,
        error: BaseException | None = None,
        during_generate: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.session = session
        self.result = result
        self.error = error
        self.during_generate = during_generate
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        if self.session.in_transaction():
            raise AssertionError("provider was called inside a database transaction")
        self.requests.append(request)
        if self.during_generate is not None:
            await self.during_generate()
        if self.error is not None:
            raise self.error
        if self.result is None:
            raise AssertionError("provider result was not configured")
        return self.result

    async def aclose(self) -> None:
        return None


class ContextChatServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal: CurrentPrincipal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"context-chat-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, created.id)
        assert self.system is not None
        self.system.current_stage = LifecycleStage.CONTEXT
        self.conversation = Conversation(
            system_id=self.system.id,
            system_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="conversation",
            status=ConversationStatus.OPEN,
        )
        self.session.add(self.conversation)
        await self.session.flush()
        self.human_message = await self._add_message(
            sequence_no=1,
            body="What channels are approved?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
            commit=False,
        )
        await self.session.commit()
        self.system_id = self.system.id
        self.version_id = self.conversation.system_version_id
        self.conversation_id = self.conversation.id
        self.storage_values: dict[str, bytes] = {}
        self.storage = MemoryStorage(self.storage_values, self.session)

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_side_chat_grounds_response_in_exact_version(self) -> None:
        source, _ = await self._add_source(
            b"Approved channels are email and SMS.",
            filename="india-channels.txt",
        )
        other_version = SystemVersion(
            system_id=self.system_id,
            version_no=2,
            based_on_id=self.version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.flush()
        await self._add_source(
            b"Other-version secret",
            filename="other-version.txt",
            version_id=other_version.id,
        )
        await self._add_message(
            sequence_no=2,
            body="Which channels are approved?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        question = (await self._messages())[-1]
        await self._add_message(
            sequence_no=3,
            body="Email",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=4,
            body="Understanding: Email is currently supported.",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.UNDERSTANDING,
        )
        await self._add_message(
            sequence_no=5,
            body="Which channels can we use now?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "The approved channels are email and SMS.",
                [f"india-channels.txt | {source.id}"],
            ),
        )
        correlation_id = uuid4()

        response = await self._respond(provider, correlation_id=correlation_id)

        request = provider.requests[0]
        self.assertEqual(request.response_schema, GroundedChatOutput)
        self.assertEqual(
            request.system_instruction,
            load_agent_prompt(AgentPromptName.CONTEXT_CHAT),
        )
        self.assertEqual(request.prompt_version, "context-chat-v18")
        self.assertEqual(
            [item.display_name for item in request.sources],
            ["india-channels.txt"],
        )
        self.assertEqual(
            [item.text for item in request.messages][-4:],
            [
                "Which channels are approved?",
                "Formal clarification answer\n"
                "Question: Which channels are approved?\n"
                "Answer: Email",
                "Current Understanding\nUnderstanding: Email is currently supported.",
                "Which channels can we use now?",
            ],
        )
        self.assertIn(f"[india-channels.txt | {source.id}]", response.body)
        self.assertEqual(response.reply_to_message_id, self._latest_human_id)
        self.assertEqual(response.message_kind, MessageKind.AGENT_RESPONSE)
        self.assertEqual(response.sender_type, MessageSenderType.AGENT)
        execution = await self._latest_execution()
        self.assertEqual(execution.status, "succeeded")
        self.assertEqual(execution.run_type, "context_chat")
        self.assertEqual(execution.agent_key, "clarification_agent")
        self.assertEqual(execution.step_key, "context.chat")
        self.assertEqual(execution.prompt_version, "context-chat-v18")
        self.assertEqual(execution.thread_id, str(self.conversation_id))
        self.assertEqual(execution.correlation_id, correlation_id)
        self.assertEqual(execution.provider_key, "fake-provider")
        self.assertEqual(execution.model_name, "gemini-test")
        self.assertEqual(execution.input_token_count, 21)
        self.assertEqual(execution.output_token_count, 13)
        self.assertEqual(execution.latency_ms, 7)
        self.assertEqual(execution.output_hash, "b" * 64)
        self.assertEqual(execution.checkpoint_id, str(response.id))
        self.assertIsNotNone(execution.completed_at)
        self.assertEqual(response.generated_by_execution_id, execution.id)
        self.assertNotIn("approved channels", execution.result_summary or "")
        count = await self._agent_response_count()
        self.assertEqual(count, 1)

    async def test_chat_response_requires_the_worker_to_still_own_its_run(self):
        self.session.info["agent_run_claim"] = (uuid4(), "lost-worker", 1)
        provider = InspectingProvider(
            self.session, self._result("No source was found.")
        )
        with self.assertRaises(ConflictError):
            await self._respond(provider)
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_side_chat_states_when_evidence_is_missing(self) -> None:
        provider = InspectingProvider(
            self.session,
            self._result("The answer may be WhatsApp."),
        )

        response = await self._respond(provider)

        self.assertIn("couldn’t verify", response.body.casefold())
        self.assertNotIn("whatsapp", response.body.casefold())

    async def test_chat_explains_aiae_without_project_citations(self) -> None:
        await self._add_message(
            sequence_no=2,
            body="What is AIAE?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        answer = "AIAE stands for AI-first Agentic Engineering."
        provider = InspectingProvider(
            self.session, self._result(answer, evidence_basis="conversation")
        )

        reply = await self._respond(provider)

        self.assertEqual(reply.body, answer)
        self.assertEqual(provider.requests[0].sources, ())
        self.assertIn(answer, provider.requests[0].system_instruction)

    async def test_chat_keeps_greetings_and_follow_ups_without_citations(self) -> None:
        first_turn = await self._add_message(
            sequence_no=2,
            body="hello",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        greeting = "Hi! What would you like to work through together?"
        first_reply = await self._respond(
            InspectingProvider(
                self.session,
                self._result(greeting, evidence_basis="conversation"),
            )
        )
        self.assertEqual(first_reply.body, greeting)
        self.assertEqual(first_reply.reply_to_message_id, first_turn.id)

        await self._add_message(
            sequence_no=4,
            body="Help me write a clearer acceptance criterion.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        advice = "Sure. Tell me what action the user takes and what result you expect."
        provider = InspectingProvider(
            self.session,
            self._result(advice, evidence_basis="conversation"),
        )
        reply = await self._respond(provider)
        self.assertEqual(reply.body, advice)
        self.assertEqual(provider.requests[0].messages[-2].text, greeting)

    async def test_chat_redirects_unrelated_question_after_project_discussion(self):
        await self._add_message(
            sequence_no=2,
            body="How do I review test cases?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        await self._respond(
            InspectingProvider(
                self.session,
                self._result(
                    "Open Test Cases to review the checks.",
                    evidence_basis="conversation",
                ),
            )
        )
        await self._add_message(
            sequence_no=4,
            body="Who is Narendra Modi?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        reply = await self._respond(
            InspectingProvider(
                self.session,
                self._result("An unrelated biography.", evidence_basis="out_of_scope"),
            )
        )
        self.assertIn("I can help with this project", reply.body)
        self.assertNotIn("biography", reply.body)

    async def test_document_claim_without_valid_citation_is_not_persisted(
        self,
    ) -> None:
        await self._add_source(
            b"Approved channel is email.",
            filename="approved-channels.txt",
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "WhatsApp is approved.",
                ["unrelated-file.txt | 00000000-0000-0000-0000-000000000000"],
            ),
        )

        response = await self._respond(provider)

        self.assertIn("couldn’t verify", response.body.casefold())
        self.assertNotIn("whatsapp", response.body.casefold())

    async def test_authoritative_grounding_survives_history_limit(self) -> None:
        question = await self._add_message(
            sequence_no=2,
            body="Which channel is approved?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        await self._add_message(
            sequence_no=3,
            body="Email",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=4,
            body="Old understanding",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.UNDERSTANDING,
        )
        await self._add_message(
            sequence_no=5,
            body="Email is the approved channel.",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.UNDERSTANDING,
        )
        for sequence_no in range(6, 51):
            await self._add_message(
                sequence_no=sequence_no,
                body=f"Chat turn {sequence_no}",
                sender_type=MessageSenderType.USER,
                kind=MessageKind.COMMENT,
                commit=False,
            )
        await self.session.commit()
        provider = InspectingProvider(
            self.session,
            self._result(
                "Email is approved.",
                evidence_basis="formal_records",
            ),
        )

        await self._respond(provider)

        texts = [item.text for item in provider.requests[0].messages]
        self.assertEqual(len(texts), 42)
        self.assertIn(
            "Formal clarification answer\n"
            "Question: Which channel is approved?\n"
            "Answer: Email",
            texts,
        )
        self.assertIn(
            "Current Understanding\nEmail is the approved channel.",
            texts,
        )
        self.assertNotIn("Old understanding", texts)
        self.assertEqual(sum("Answer: Email" in text for text in texts), 1)

    async def test_corrected_answer_supersedes_earlier_answer(self) -> None:
        question = await self._add_message(
            sequence_no=2,
            body="Which channel is approved?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        await self._add_message(
            sequence_no=3,
            body="SMS",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=4,
            body="Email",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=5,
            body="What is the final approved channel?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "Email is approved.",
                evidence_basis="formal_records",
            ),
        )

        await self._respond(provider)

        texts = [item.text for item in provider.requests[0].messages]
        self.assertIn("Answer: Email", "\n".join(texts))
        self.assertNotIn("Answer: SMS", "\n".join(texts))

    async def test_formal_record_answer_does_not_require_document_citation(
        self,
    ) -> None:
        await self._add_source(
            b"This unrelated file describes owner names.",
            filename="owners.txt",
        )
        question = await self._add_message(
            sequence_no=2,
            body="Which channel is approved?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        await self._add_message(
            sequence_no=3,
            body="Email",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=4,
            body="Which channel did we approve?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )

        response = await self._respond(
            InspectingProvider(
                self.session,
                self._result(
                    "Email is approved.",
                    evidence_basis="formal_records",
                ),
            )
        )

        self.assertEqual(response.body, "Email is approved.")

    async def test_authoritative_grounding_change_rejects_stale_response(
        self,
    ) -> None:
        question = await self._add_message(
            sequence_no=2,
            body="Which channel is approved?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        answer = await self._add_message(
            sequence_no=3,
            body="SMS",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        await self._add_message(
            sequence_no=4,
            body="Which channel is approved now?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )

        async def correct_answer() -> None:
            await self.session.execute(
                update(Message).where(Message.id == answer.id).values(body="Email")
            )
            await self.session.commit()

        provider = InspectingProvider(
            self.session,
            self._result(
                "SMS is approved.",
                evidence_basis="formal_records",
            ),
            during_generate=correct_answer,
        )

        with self.assertRaisesRegex(ConflictError, "changed"):
            await self._respond(provider)

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "stale_input")
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_side_chat_cannot_change_form_or_stage(self) -> None:
        question = await self._add_message(
            sequence_no=2,
            body="Which journey is required?",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.CLARIFICATION_QUESTION,
        )
        answer = await self._add_message(
            sequence_no=3,
            body="Dormant revival",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
            reply_to_message_id=question.id,
        )
        latest = await self._add_message(
            sequence_no=4,
            body="Who approves this context?",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        before_approval_count = await self.session.scalar(
            select(func.count(Approval.id)).where(Approval.system_id == self.system_id)
        )

        await self._respond(
            InspectingProvider(
                self.session,
                self._result("The Data Owner approves the Context Package."),
            )
        )

        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        await self.session.refresh(question)
        await self.session.refresh(answer)
        self.assertEqual(self.system.current_stage, LifecycleStage.CONTEXT)
        self.assertEqual(self.conversation.status, ConversationStatus.OPEN)
        self.assertEqual(question.body, "Which journey is required?")
        self.assertEqual(answer.body, "Dormant revival")
        self.assertEqual(latest.body, "Who approves this context?")
        self.assertEqual(
            await self.session.scalar(
                select(func.count(Approval.id)).where(
                    Approval.system_id == self.system_id
                )
            ),
            before_approval_count,
        )

    async def test_project_chat_continues_after_the_lifecycle_stage_advances(self):
        self.conversation.view_key = PROJECT_CONVERSATION_VIEW_KEY
        self.system.current_stage = LifecycleStage.REQUIREMENTS
        await self.session.commit()
        accepted = await MessageService.create(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            MessageCreateRequest(body="What phase is this project in?"),
            uuid4(),
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "The project is in Requirements.", evidence_basis="formal_records"
            ),
        )
        reply = await self._respond(provider)
        self.assertEqual(reply.reply_to_message_id, accepted.id)
        self.assertIn("Requirements", reply.body)
        request = provider.requests[0]
        self.assertNotIn("Current stage: requirements", request.system_instruction)
        self.assertIn("Current stage: requirements", request.messages[0].text)
        self.assertEqual(request.messages[0].role, "user")
        self.assertEqual(self.system.current_stage, LifecycleStage.REQUIREMENTS)

    async def test_project_chat_suggests_from_unanswered_questions_in_formal_thread(
        self,
    ):
        batch_id = uuid4()
        question = "Who may allow a due date before the creation date?"
        self.session.add(
            Message(
                conversation_id=self.conversation_id,
                sender_type=MessageSenderType.AGENT,
                sequence_no=2,
                message_kind=MessageKind.CLARIFICATION_QUESTION,
                body=question,
                suggested_answers_text="Administrators only",
                question_batch_id=batch_id,
                is_required=True,
            )
        )
        project_chat = Conversation(
            system_id=self.system_id,
            system_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key=PROJECT_CONVERSATION_VIEW_KEY,
            status=ConversationStatus.OPEN,
        )
        self.session.add(project_chat)
        await self.session.flush()
        turn = await MessageService.create(
            self.session,
            self.principal,
            self.system_id,
            project_chat.id,
            MessageCreateRequest(body="Suggest answers for clarification questions"),
            uuid4(),
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "Suggested answer for the owner to confirm: administrators only.",
                evidence_basis="formal_records",
            ),
        )
        reply = await ContextChatService.respond(
            self.session,
            self.principal,
            self.system_id,
            project_chat.id,
            turn.id,
            ContextResponseGenerateRequest(),
            provider,
            self.storage,
            uuid4(),
        )
        request = provider.requests[0]
        self.assertIn("0 of 1", request.messages[0].text)
        self.assertIn(
            f"Question: {question}\nStatus: unanswered\n"
            "Suggested options: Administrators only",
            "\n".join(message.text for message in request.messages),
        )
        self.assertEqual(reply.body, provider.result.output.answer)
        self.assertIsNone(
            await self.session.scalar(
                select(Message.id).where(
                    Message.question_batch_id == batch_id,
                    Message.message_kind == MessageKind.CLARIFICATION_ANSWER,
                )
            )
        )

    async def test_project_chat_uses_saved_outputs_from_other_stages(self):
        self.conversation.view_key = PROJECT_CONVERSATION_VIEW_KEY
        self.conversation.stage_key = LifecycleStage.DATA_DESIGN
        self.system.current_stage = LifecycleStage.BUILD
        body = "TC-01 checks that a suspended account cannot sign in."
        padding = "TC-00 verifies a lead export.\n" * 2_000
        artifact, _ = await self._add_source(
            (padding + body).encode(), filename="test-cases.txt"
        )
        artifact.kind = "test_case_baseline"
        await self.session.commit()
        accepted = await MessageService.create(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            MessageCreateRequest(body="Which test covers a suspended account?"),
            uuid4(),
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "TC-01 covers suspended accounts.",
                evidence_basis="documents",
                source_references=["test-cases.txt"],
            ),
        )
        reply = await self._respond(provider)
        self.assertEqual(reply.reply_to_message_id, accepted.id)
        self.assertIn("TC-01 covers suspended accounts.", reply.body)
        self.assertIn(str(artifact.id), reply.body)
        excerpt = next(
            source.content
            for source in provider.requests[0].sources
            if source.artifact_id == artifact.id
        )
        self.assertIn(body, excerpt)
        self.assertLessEqual(len(excerpt.encode()), 22_000)

    async def test_large_flow_keeps_complete_routes_in_chat(self):
        self.conversation.view_key = PROJECT_CONVERSATION_VIEW_KEY
        self.conversation.stage_key = LifecycleStage.DATA_DESIGN
        self.system.current_stage = LifecycleStage.DATA_DESIGN
        steps = [
            {
                "step_id": f"STEP-{n:03d}",
                "name": f"Process {n}",
                "actor": f"Agent {n}",
                "rules": ["入力" * 300],
                "transitions": [
                    {"condition": f"Approved {n}", "to_step_id": f"STEP-{n + 1:03d}"}
                ]
                if n < 25
                else [],
            }
            for n in range(1, 26)
        ]
        artifact, _ = await self._add_source(
            json.dumps({"start_step_id": "STEP-001", "steps": steps}).encode(),
            filename="data-flow.json",
        )
        artifact.kind = "data_flow_design"
        await self.session.commit()
        await MessageService.create(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            MessageCreateRequest(body="Describe the flow here."),
            uuid4(),
        )
        provider = InspectingProvider(
            self.session,
            self._result(
                "Flow overview.",
                evidence_basis="documents",
                source_references=["data-flow.json"],
            ),
        )
        await self._respond(provider)
        excerpt = next(
            source.content
            for source in provider.requests[0].sources
            if source.artifact_id == artifact.id
        )
        self.assertLessEqual(len(excerpt.encode()), 22_000)
        for step in steps:
            self.assertIn(step["step_id"], excerpt)
            self.assertIn(step["actor"], excerpt)
            for edge in step["transitions"]:
                self.assertIn(edge["condition"], excerpt)

    async def test_compare_exact_saved_data_flow_versions_without_model(self):
        self.conversation.view_key = PROJECT_CONVERSATION_VIEW_KEY
        self.conversation.stage_key = LifecycleStage.BUILD
        self.system.current_stage = LifecycleStage.BUILD
        ids = {}
        for revision, rule in enumerate(
            ("Never dispatch", "Hold", "Release at 08:00"), 1
        ):
            artifact, _ = await self._add_source(
                json.dumps(
                    {
                        "steps": [
                            {"step_id": "STEP-007", "name": "Dispatch", "rules": [rule]}
                        ]
                    }
                ).encode(),
                filename="data-flow.json",
            )
            artifact.kind = "data_flow_design"
            artifact.artifact_revision = revision
            ids[revision] = artifact.id
            await self.session.commit()
        accepted = await MessageService.create(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            MessageCreateRequest(
                body="cmpare dataflow version 1 and version 3 nad tell me different"
            ),
            uuid4(),
        )
        provider = InspectingProvider(self.session)
        reply = await self._respond(provider)
        self.assertEqual(reply.reply_to_message_id, accepted.id)
        self.assertIn("Release at 08:00", reply.body)
        self.assertIn("Never dispatch", reply.body)
        self.assertIn(f"Data flow · Version 1 | {ids[1]}", reply.body)
        self.assertNotIn(str(ids[2]), reply.body)
        self.assertIn(f"Data flow · Version 3 | {ids[3]}", reply.body)
        self.assertEqual(provider.requests, [])

    async def test_context_scope_conflict_cannot_queue_requirement_change(self) -> None:
        self.conversation.view_key = "project-conversation:context_package"
        for kind, content in (
            ("context_package", b"# Context\nIn-app notifications are out of scope."),
            ("requirement_baseline", b"# Requirements"),
        ):
            artifact, _ = await self._add_source(content, filename=f"{kind}.md")
            artifact.kind = kind
        await self.session.commit()
        await self._add_message(
            sequence_no=2,
            body="Add in-app notifications.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        output = self._result(
            "In-app notifications are excluded. Confirm whether to change the scope.",
            evidence_basis="conversation",
        )
        output.output.requirement_change = RequirementChangeProposalOutput(
            requirement_id="NEW", change="Add in-app notifications."
        )
        output.output.change_intent = "apply"
        output.output.change_blocked = True
        reply = await self._respond(InspectingProvider(self.session, output))
        self.assertIn("Confirm whether to change the scope.", reply.body)
        self.assertIsNone(reply.requirement_change)
        self.assertIsNone(reply.stage_change)
        self.assertIsNone(reply.change_run_id)

    async def test_context_revision_questions_read_saved_statements_without_model(self):
        self.conversation.view_key = "project-conversation:context_package"
        source, note = uuid4(), uuid4()
        base = (
            "# Context Package\n\n## Purpose and Pilot Scope\n\n"
            f"- **Supported:** Sign up and manage tasks. [BRD | {source}]\n"
        )
        extra = (
            "- **Supported:** Add animations and button hover effects on Sign Up, "
            f"Sign In and My Tasks. [Conversation note | {note}]\n"
        )
        register = f"\n## Source register\n\n- Source: [BRD | {source}]"
        ids = []
        for revision, content in enumerate(
            (
                base + register,
                base
                + extra
                + register
                + f"\n- Project note: [Conversation note | {note}]",
                base
                + extra
                + register
                + f"\n- Project note: [Conversation note | {uuid4()}]",
            ),
            1,
        ):
            artifact, _ = await self._add_source(
                content.encode(), filename="context.md"
            )
            artifact.kind = "context_package"
            artifact.artifact_revision = revision
            ids.append(artifact.id)
            await self.session.commit()
        provider = InspectingProvider(self.session)
        for question, first, last in (
            ("what are the new additions/changes made in the version 2?", 1, 2),
            (
                "why was the new version created then? "
                "how does it differ from the version 1?",
                1,
                3,
            ),
            ("What changed in v3?", 2, 3),
        ):
            await MessageService.create(
                self.session,
                self.principal,
                self.system_id,
                self.conversation_id,
                MessageCreateRequest(body=question),
                uuid4(),
            )
            reply = await self._respond(provider)
            self.assertIsNone(reply.change_run_id)
            text, _, references = reply.body.partition("Sources:")
            for revision in (first, last):
                self.assertIn(
                    f"Context review · Version {revision} | {ids[revision - 1]}",
                    references,
                )
            self.assertNotIn(str(source), text)
            self.assertNotIn(str(note), text)
            if first == 1:
                self.assertIn("Purpose and Pilot Scope", text)
                self.assertIn("animations and button hover effects", text)
            else:
                self.assertIn("No Context statements", text)
                self.assertIn("source", text)
        self.assertEqual(provider.requests, [])

    async def test_context_change_proposes_context_revision_before_requirements(
        self,
    ) -> None:
        self.conversation.view_key = "project-conversation:context_package"
        artifact, _ = await self._add_source(b"# Context", filename="context.md")
        artifact.kind = "context_package"
        baseline, _ = await self._add_source(b"# Requirements", filename="req.md")
        baseline.kind = "requirement_baseline"
        await self.session.commit()
        await self._add_message(
            sequence_no=2,
            body="Add in-app notifications.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        output = self._result(
            "I can propose a scope change.", evidence_basis="conversation"
        )
        output.output.requirement_change = RequirementChangeProposalOutput(
            requirement_id="NEW", change="Add in-app notifications."
        )
        output.output.change_intent = "apply"
        reply = await self._respond(InspectingProvider(self.session, output))
        self.assertIsNone(reply.requirement_change)
        self.assertIsNone(reply.change_run_id)
        self.assertEqual(reply.stage_change.kind, "context_package")
        self.assertEqual(reply.stage_change.artifact_id, artifact.id)

    async def test_chat_suggests_a_change_without_editing_requirements(self) -> None:
        self.conversation.view_key = PROJECT_CONVERSATION_VIEW_KEY
        self.conversation.stage_key = LifecycleStage.REQUIREMENTS
        self.system.current_stage = LifecycleStage.REQUIREMENTS
        artifact, _ = await self._add_source(
            b"# Requirements", filename="requirements.md"
        )
        artifact.kind = "requirement_baseline"
        item = WorkItem(
            system_version_id=self.version_id,
            item_revision=1,
            item_type="requirement",
            item_key="REQ-001",
            title="Registration",
            description="Minimum length is 12 characters.",
            acceptance_criteria="Reject shorter passwords.",
            status="draft",
        )
        self.session.add(item)
        await self.session.commit()
        await self._add_message(
            sequence_no=2,
            body="Change REQ-001 to a minimum of eight characters.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        result = self._result(
            "I can propose that change to REQ-001.", evidence_basis="conversation"
        )
        proposal = RequirementChangeProposalOutput(
            requirement_id="REQ-001", change="Require at least 8 characters."
        )
        provider = InspectingProvider(
            self.session,
            replace(
                result,
                output=result.output.model_copy(
                    update={"requirement_change": proposal}
                ),
            ),
        )

        reply = await self._respond(provider)
        self.assertEqual(reply.requirement_change.artifact_id, artifact.id)
        self.assertEqual(reply.requirement_change.revision, artifact.artifact_revision)
        self.assertEqual(
            (await self.session.get(Message, reply.id)).requirement_change["title"],
            "Registration",
        )
        await self.session.refresh(item)
        self.assertEqual(item.description, "Minimum length is 12 characters.")

    async def test_chat_attachment_invalidates_prior_generation(self) -> None:
        source_builder = SourceContextBuilder()
        original_sources = await source_builder.build(
            self.session,
            self.principal,
            self.system_id,
            self.version_id,
            self.storage,
        )
        original_messages = await self._messages()
        original_hash = InputFingerprint.build(original_sources, original_messages)
        prior_execution = Execution(
            system_id=self.system_id,
            system_version_id=self.version_id,
            run_type="context_understanding",
            agent_key="understanding_agent",
            step_key="context.understanding",
            status="succeeded",
            input_hash=original_hash,
            thread_id=str(self.conversation_id),
            correlation_id=uuid4(),
        )
        self.session.add(prior_execution)
        await self.session.commit()
        attachment_message = await self._add_message(
            sequence_no=2,
            body="Use the attached meeting notes too.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        await self._add_source(
            b"The meeting selected dormant revival.",
            filename="meeting-notes.txt",
            origin_message_id=attachment_message.id,
        )

        await self._respond(
            InspectingProvider(
                self.session,
                self._result("Dormant revival is in the meeting notes."),
            )
        )

        current_sources = await source_builder.build(
            self.session,
            self.principal,
            self.system_id,
            self.version_id,
            self.storage,
        )
        current_messages = [
            message
            for message in await self._messages()
            if message.message_kind != MessageKind.AGENT_RESPONSE
        ]
        self.assertNotEqual(
            prior_execution.input_hash,
            InputFingerprint.build(current_sources, current_messages),
        )

    async def test_side_chat_rejects_stale_response(self) -> None:
        async def add_new_turn() -> None:
            await self._add_message(
                sequence_no=2,
                body="The evidence changed while you were answering.",
                sender_type=MessageSenderType.USER,
                kind=MessageKind.COMMENT,
            )

        provider = InspectingProvider(
            self.session,
            self._result("Old answer"),
            during_generate=add_new_turn,
        )

        with self.assertRaisesRegex(ConflictError, "changed"):
            await self._respond(provider)

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "stale_input")
        self.assertNotIn("Old answer", execution.result_summary or "")
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_side_chat_answers_only_the_accepted_human_message(self) -> None:
        accepted_message_id = self.human_message.id
        await self._add_message(
            sequence_no=2,
            body="A newer request is already waiting.",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.COMMENT,
        )
        provider = InspectingProvider(self.session, self._result("Wrong answer"))

        with self.assertRaisesRegex(ConflictError, "changed"):
            await ContextChatService.respond(
                self.session,
                self.principal,
                self.system_id,
                self.conversation_id,
                accepted_message_id,
                ContextResponseGenerateRequest(),
                provider,
                self.storage,
                uuid4(),
            )

        self.assertEqual(provider.requests, [])
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_repeated_response_without_new_human_comment_is_rejected(
        self,
    ) -> None:
        provider = InspectingProvider(
            self.session,
            self._result("No evidence available."),
        )
        await self._respond(provider)

        with self.assertRaisesRegex(ConflictError, "human comment"):
            await ContextChatService.respond(
                self.session,
                self.principal,
                self.system_id,
                self.conversation_id,
                self._latest_human_id,
                ContextResponseGenerateRequest(artifact_ids=[uuid4()]),
                provider,
                self.storage,
                uuid4(),
            )

        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(await self._agent_response_count(), 1)

    async def test_older_decision_is_recalled_once_without_promoting_questions(self):
        decision = "Decision to keep the original audit log."
        for sequence_no in range(2, 47):
            await self._add_message(
                sequence_no=sequence_no,
                body=decision if sequence_no == 2 else f"Turn {sequence_no}",
                sender_type=MessageSenderType.USER,
                kind=MessageKind.COMMENT,
                commit=False,
            )
        await self.session.commit()
        provider = InspectingProvider(self.session, self._result("Unavailable."))

        await self._respond(provider)

        texts = [m.text for m in provider.requests[0].messages]
        self.assertEqual(sum(text.count(decision) for text in texts), 1)
        self.assertIn("Advisory history", texts[0])
        self.assertNotIn("What channels are approved?", texts[0])
        self.assertEqual(texts[-1], "Turn 46")

    async def test_side_chat_uses_latest_forty_messages_in_chronological_order(
        self,
    ) -> None:
        for sequence_no in range(2, 47):
            await self._add_message(
                sequence_no=sequence_no,
                body=f"Turn {sequence_no}",
                sender_type=MessageSenderType.USER,
                kind=MessageKind.COMMENT,
                commit=False,
            )
        await self.session.commit()
        provider = InspectingProvider(self.session, self._result("Unavailable."))

        await self._respond(provider)

        messages = provider.requests[0].messages
        self.assertEqual(len(messages), 40)
        self.assertEqual(messages[0].text, "Turn 7")
        self.assertEqual(messages[-1].text, "Turn 46")

    async def test_long_prior_turn_does_not_block_follow_up_or_lose_evidence(self):
        history = [
            ("Current policy", MessageSenderType.AGENT, MessageKind.UNDERSTANDING),
            ("長" * 100, MessageSenderType.USER, MessageKind.COMMENT),
            ("Prior reply", MessageSenderType.AGENT, MessageKind.AGENT_RESPONSE),
            ("Which roles?", MessageSenderType.USER, MessageKind.COMMENT),
        ]
        for i, (body, sender, kind) in enumerate(history, start=2):
            await self._add_message(
                sequence_no=i, body=body, sender_type=sender, kind=kind
            )
        provider = InspectingProvider(self.session, self._result("Unavailable."))
        with patch(
            "core.v1.services.context.context_chat_service.gemini_config.GEMINI_MAX_GROUNDING_BYTES",
            200,
        ):
            await self._respond(provider)
        self.assertEqual(
            [m.text for m in provider.requests[0].messages],
            ["Current Understanding\nCurrent policy", "Which roles?"],
        )
        self.assertIn("長" * 100, [m.body for m in await self._messages()])

    async def test_provider_failure_is_safe_and_persists_no_agent_message(self) -> None:
        provider = InspectingProvider(
            self.session,
            error=RuntimeError("private provider payload"),
        )

        with self.assertRaises(ProviderUnavailableError) as raised:
            await self._respond(provider)

        execution = await self._latest_execution()
        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_unavailable")
        self.assertNotIn("private provider payload", execution.result_summary or "")
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_provider_cancellation_terminalizes_execution(self) -> None:
        provider = InspectingProvider(
            self.session,
            error=asyncio.CancelledError(),
        )

        with self.assertRaises(asyncio.CancelledError):
            await self._respond(provider)

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "provider_unavailable")
        self.assertIsNotNone(execution.completed_at)
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_persistence_failure_terminalizes_execution(self) -> None:
        provider = InspectingProvider(self.session, self._result("Unavailable."))

        with (
            patch.object(
                ExecutionService,
                "complete",
                side_effect=RuntimeError("forced persistence failure"),
            ),
            self.assertRaisesRegex(RuntimeError, "forced persistence failure"),
        ):
            await self._respond(provider)

        execution = await self._latest_execution()
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "persistence_failed")
        self.assertIsNotNone(execution.completed_at)
        self.assertNotIn("forced persistence failure", execution.result_summary or "")
        self.assertEqual(await self._agent_response_count(), 0)

    async def test_response_queries_are_bounded_for_large_history(self) -> None:
        for sequence_no in range(2, 32):
            await self._add_message(
                sequence_no=sequence_no,
                body=f"Question {sequence_no}",
                sender_type=MessageSenderType.USER,
                kind=MessageKind.COMMENT,
                commit=False,
            )
        await self.session.commit()
        self.reset_statement_count()

        await self._respond(
            InspectingProvider(self.session, self._result("Unavailable."))
        )

        self.assertLessEqual(self.executed_statements, 20)

    async def test_stream_route_starts_and_continues_one_conversation(self) -> None:
        self.session.add(
            AccessAssignment(
                user_id=self.principal.user_id,
                system_id=self.system_id,
                role_key=RoleKey.DATA_OWNER,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        provider = InspectingProvider(self.session, self._result("Unavailable."))
        app = FastAPI()
        app.include_router(agent_stream_router, prefix="/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_agent_stream_provider] = lambda: provider
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        graph = AgentGraphManager(checkpointer=InMemorySaver())
        await graph.connect()
        app.dependency_overrides[get_agent_graph] = lambda: graph
        transport = ASGITransport(app=app)

        try:
            async with AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                started = await client.post(
                    f"/systems/{self.system_id}/agent-stream",
                    json={
                        "action": "chat",
                        "message": "What information is missing?",
                    },
                )
                started_events = self._parse_sse(started.text)
                conversation_id = UUID(str(started_events[0][1]["conversation_id"]))
                continued = await client.post(
                    f"/systems/{self.system_id}/agent-stream",
                    json={
                        "action": "chat",
                        "conversation_id": str(conversation_id),
                        "message": "Use the uploaded BRD as well.",
                    },
                )
        finally:
            await graph.disconnect()

        self.assertEqual(started.status_code, 200)
        self.assertEqual(continued.status_code, 200)
        self.assertEqual(
            [name for name, _ in started_events if name != "workflow_observation"],
            ["conversation_started", "message_accepted", "chat_completed"],
        )
        self.assertEqual(
            [
                name
                for name, _ in self._parse_sse(continued.text)
                if name != "workflow_observation"
            ],
            ["message_accepted", "chat_completed"],
        )
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(conversation.system_version_id, self.version_id)
        messages = list(
            (
                await self.session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.sequence_no)
                )
            ).all()
        )
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[0].body, "What information is missing?")
        self.assertEqual(messages[2].body, "Use the uploaded BRD as well.")

    async def test_requirements_chat_records_an_attached_answer(self) -> None:
        answer = (
            "Only in-app notifications are required for task reminders. "
            "No external notification integrations, email delivery, SMS, "
            "or third-party notification services are required.\n\n"
            "All task assignment, upcoming due-date, overdue, and task status "
            "notifications will be delivered through the application's "
            "internal notification system."
        )
        question = (
            "Question 1 · Business requirements version 1\n"
            "Which channels should deliver task reminders?"
        )
        view_key = "project-conversation:requirement_baseline"
        payload = {
            "action": "chat",
            "section_kind": "requirement_baseline",
            "stage_key": "requirements",
            "view_key": view_key,
            "message": f"{question}\n\nDiscussion:\n{answer}",
        }
        result = self._result(answer, evidence_basis="conversation")
        result.output.review_answer = ReviewAnswerOutput(
            source="user", text="Use only in-app notifications. No email or SMS."
        )
        app = FastAPI()
        app.include_router(agent_run_router, prefix="/systems")
        app.include_router(agent_stream_router, prefix="/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        provider = InspectingProvider(self.session, result)
        app.dependency_overrides[get_agent_stream_provider] = lambda: provider
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        graph = AgentGraphManager(checkpointer=InMemorySaver())
        await graph.connect()
        app.dependency_overrides[get_agent_graph] = lambda: graph
        try:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                with self.assertRaisesRegex(AuthorizationError, "different section"):
                    await client.post(
                        f"/systems/{self.system_id}/agent-runs",
                        json={
                            **payload,
                            "view_key": "project-conversation:context_package",
                        },
                    )
                queued = await client.post(
                    f"/systems/{self.system_id}/agent-runs", json=payload
                )
                self.assertEqual(queued.status_code, 202, queued.text)
                reply = await client.post(
                    f"/systems/{self.system_id}/agent-stream", json=payload
                )
        finally:
            await graph.disconnect()

        self.assertEqual(reply.status_code, 200, reply.text)
        events = self._parse_sse(reply.text)
        self.assertIn("chat_completed", [name for name, _ in events], reply.text)
        conversation_id = UUID(str(events[0][1]["conversation_id"]))
        conversation = await self.session.get(Conversation, conversation_id)
        assert conversation is not None
        self.assertEqual(conversation.view_key, view_key)
        self.assertEqual(conversation.stage_key, LifecycleStage.REQUIREMENTS)
        saved_answer = await self.session.scalar(
            select(Message.review_answer_body).where(
                Message.conversation_id == conversation_id,
                Message.sender_type == MessageSenderType.USER,
            )
        )
        self.assertEqual(saved_answer, f"{question}\n\nResponse:\n{answer}")

    async def test_failed_first_chat_setup_leaves_no_hidden_conversation(self) -> None:
        class FailingGraph:
            async def prepare_stream(self, _state, _runtime):
                raise RuntimeError("graph setup failed")

        before = int(
            await self.session.scalar(select(func.count(Conversation.id))) or 0
        )
        with self.assertRaisesRegex(RuntimeError, "graph setup failed"):
            await AgentWorkflowService.prepare_stream(
                session=self.session,
                principal=self.principal,
                system_id=self.system_id,
                payload=ChatAction(
                    action="chat",
                    message="Start a new conversation.",
                ),
                provider=InspectingProvider(
                    self.session,
                    self._result("Unavailable."),
                ),
                storage=self.storage,
                graph=FailingGraph(),
                correlation_id=uuid4(),
            )

        after = int(await self.session.scalar(select(func.count(Conversation.id))) or 0)
        self.assertEqual(after, before)

    @staticmethod
    def _parse_sse(body: str) -> list[tuple[str, dict[str, object]]]:
        events: list[tuple[str, dict[str, object]]] = []
        for frame in body.strip().split("\n\n"):
            lines = frame.splitlines()
            events.append(
                (
                    lines[0].removeprefix("event: "),
                    json.loads(lines[1].removeprefix("data: ")),
                )
            )
        return events

    @property
    def _latest_human_id(self) -> UUID:
        return getattr(self, "latest_human_id", self.human_message.id)

    async def _respond(
        self,
        provider: AIProvider,
        *,
        correlation_id: UUID | None = None,
    ):
        messages = await self._messages()
        human_comments = [
            item
            for item in messages
            if item.sender_type == MessageSenderType.USER
            and item.message_kind == MessageKind.COMMENT
        ]
        if human_comments:
            self.latest_human_id = human_comments[-1].id
        return await ContextChatService.respond(
            self.session,
            self.principal,
            self.system_id,
            self.conversation_id,
            self._latest_human_id,
            ContextResponseGenerateRequest(),
            provider,
            self.storage,
            correlation_id or uuid4(),
        )

    async def _add_message(
        self,
        *,
        sequence_no: int,
        body: str,
        sender_type: MessageSenderType,
        kind: MessageKind,
        reply_to_message_id: UUID | None = None,
        commit: bool = True,
    ) -> Message:
        message = Message(
            conversation_id=self.conversation.id,
            sender_id=(
                self.principal.user_id
                if sender_type == MessageSenderType.USER
                else None
            ),
            reply_to_message_id=reply_to_message_id,
            sender_type=sender_type,
            sequence_no=sequence_no,
            body=body,
            message_kind=kind,
        )
        self.session.add(message)
        if commit:
            await self.session.commit()
        else:
            await self.session.flush()
        return message

    async def _add_source(
        self,
        content: bytes,
        *,
        filename: str,
        version_id: UUID | None = None,
        origin_message_id: UUID | None = None,
    ) -> tuple[Artifact, ArtifactObject]:
        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert category is not None
        artifact = Artifact(
            system_id=self.system_id,
            introduced_in_version_id=version_id or self.version_id,
            origin_message_id=origin_message_id,
            source_category_id=category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename=filename,
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add(artifact)
        await self.session.flush()
        object_id = uuid4()
        object_key = f"memory/{object_id}/{filename}"
        self.storage_values[object_key] = content
        artifact_object = ArtifactObject(
            id=object_id,
            artifact_id=artifact.id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=str(object_id),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            content_type="text/plain",
            size_bytes=len(content),
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        self.session.add(artifact_object)
        await self.session.commit()
        return artifact, artifact_object

    async def _messages(self) -> list[Message]:
        return list(
            (
                await self.session.scalars(
                    select(Message)
                    .where(Message.conversation_id == self.conversation_id)
                    .order_by(Message.sequence_no, Message.id)
                )
            ).all()
        )

    async def _latest_execution(self) -> Execution:
        execution = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.thread_id == str(self.conversation_id),
                Execution.run_type == "context_chat",
            )
            .order_by(Execution.started_at.desc(), Execution.id.desc())
        )
        assert execution is not None
        return execution

    async def _agent_response_count(self) -> int:
        return int(
            await self.session.scalar(
                select(func.count(Message.id)).where(
                    Message.conversation_id == self.conversation_id,
                    Message.message_kind == MessageKind.AGENT_RESPONSE,
                )
            )
            or 0
        )

    @staticmethod
    def _result(
        answer: str,
        source_references: list[str] | None = None,
        *,
        evidence_basis: str | None = None,
    ) -> AIResult:
        return AIResult(
            output=GroundedChatOutput(
                answer=answer,
                source_references=source_references or [],
                evidence_basis=(
                    evidence_basis or ("documents" if source_references else "none")
                ),
            ),
            provider="fake-provider",
            model="gemini-test",
            input_token_count=21,
            output_token_count=13,
            latency_ms=7,
            response_hash="b" * 64,
        )
