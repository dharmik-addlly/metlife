import hashlib
import unittest
from collections.abc import Awaitable, Callable
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from config.v1.database import get_db
from core.v1.ai.contracts import AIProvider, AIRequest, AIResult
from core.v1.ai.dependencies import get_ai_provider
from core.v1.ai.schemas import GroundedChatOutput
from core.v1.api.context.context_chat_api import router as context_chat_router
from core.v1.services.auth import get_current_principal
from core.v1.services.context.context_chat_service import ContextChatService
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.context import ContextResponseGenerateRequest
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactObject,
    Conversation,
    Execution,
    Message,
    SourceCategory,
    System,
    SystemVersion,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    SystemVersionStatus,
)
from utils.v1.errors import ConflictError, ProviderUnavailableError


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
        error: Exception | None = None,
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
            body="Email",
            sender_type=MessageSenderType.USER,
            kind=MessageKind.CLARIFICATION_ANSWER,
        )
        await self._add_message(
            sequence_no=3,
            body="Understanding: Email is currently supported.",
            sender_type=MessageSenderType.AGENT,
            kind=MessageKind.UNDERSTANDING,
        )
        await self._add_message(
            sequence_no=4,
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

        response = await self._respond(provider)

        request = provider.requests[0]
        self.assertEqual(request.response_schema, GroundedChatOutput)
        self.assertEqual(request.prompt_version, "context-chat-v1")
        self.assertEqual(
            [item.display_name for item in request.sources],
            ["india-channels.txt"],
        )
        self.assertEqual(
            [item.text for item in request.messages][-3:],
            [
                "Email",
                "Understanding: Email is currently supported.",
                "Which channels can we use now?",
            ],
        )
        self.assertIn(f"[india-channels.txt | {source.id}]", response.body)
        self.assertEqual(response.reply_to_message_id, self._latest_human_id)
        self.assertEqual(response.message_kind, MessageKind.AGENT_RESPONSE)
        self.assertEqual(response.sender_type, MessageSenderType.AGENT)
        execution = await self._latest_execution()
        self.assertEqual(execution.status, "succeeded")
        self.assertEqual(response.generated_by_execution_id, execution.id)
        self.assertNotIn("approved channels", execution.result_summary or "")
        count = await self._agent_response_count()
        self.assertEqual(count, 1)

    async def test_side_chat_states_when_evidence_is_missing(self) -> None:
        provider = InspectingProvider(
            self.session,
            self._result("The answer may be WhatsApp."),
        )

        response = await self._respond(provider)

        self.assertIn("unavailable", response.body.casefold())
        self.assertNotIn("whatsapp", response.body.casefold())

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

        self.assertIn("unavailable", response.body.casefold())
        self.assertNotIn("whatsapp", response.body.casefold())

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
                ContextResponseGenerateRequest(artifact_ids=[uuid4()]),
                provider,
                self.storage,
                uuid4(),
            )

        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(await self._agent_response_count(), 1)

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

        self.assertLessEqual(self.executed_statements, 14)

    async def test_route_uses_standard_response_envelope(self) -> None:
        provider = InspectingProvider(self.session, self._result("Unavailable."))
        app = FastAPI()
        app.include_router(context_chat_router, prefix="/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_ai_provider] = lambda: provider
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        transport = ASGITransport(app=app)

        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                f"/systems/{self.system_id}/conversations/"
                f"{self.conversation_id}/responses",
                json={},
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            set(response.json()),
            {"success", "message", "data", "status_code"},
        )
        self.assertEqual(response.json()["status_code"], 201)
        self.assertEqual(response.json()["data"]["message_kind"], "agent_response")

    @property
    def _latest_human_id(self) -> UUID:
        return getattr(self, "latest_human_id", self.human_message.id)

    async def _respond(self, provider: AIProvider):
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
            ContextResponseGenerateRequest(),
            provider,
            self.storage,
            uuid4(),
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
    ) -> AIResult:
        return AIResult(
            output=GroundedChatOutput(
                answer=answer,
                source_references=source_references or [],
            ),
            provider="fake-provider",
            model="gemini-test",
            input_token_count=21,
            output_token_count=13,
            latency_ms=7,
            response_hash="b" * 64,
        )
