import asyncio
import hashlib
import unittest
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from core.v1.ai.contracts import AIRequest, AIResult
from core.v1.ai.schemas import ContextPackageOutput
from core.v1.services.auth import AuthService
from core.v1.services.context.context_approval_service import ContextApprovalService
from core.v1.services.context.context_package_service import ContextPackageService
from core.v1.services.context.generated_artifact_service import (
    GeneratedArtifactService,
)
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import SourceContextBuilder
from core.v1.services.context.understanding_service import UnderstandingService
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.artifact_storage import StoredArtifactObject
from model.api.v1.context import (
    ContextPackageDecisionRequest,
    ContextPackageGenerateRequest,
)
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    System,
    SystemVersion,
    User,
    Workspace,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ContextDecision,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    QuestionAnswerMode,
    RoleKey,
)
from utils.v1.errors import AuthorizationError, ConflictError


class MemoryStorage:
    def __init__(self, session) -> None:
        self.session = session
        self.values: dict[str, bytes] = {}
        self.deleted: list[str] = []

    async def save(self, *, object_key: str, content, content_type: str):
        if self.session.in_transaction():
            raise AssertionError("storage write occurred inside a transaction")
        data = bytearray()
        while chunk := await content.read(1024):
            data.extend(chunk)
        value = bytes(data)
        self.values[object_key] = value
        return StoredArtifactObject(
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(value).hexdigest(),
            content_type=content_type,
            size_bytes=len(value),
        )

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("storage read occurred inside a transaction")

        async def chunks():
            yield self.values[object_key]

        return chunks()

    async def delete(self, object_key: str) -> None:
        self.deleted.append(object_key)
        self.values.pop(object_key, None)


class PackageProvider:
    def __init__(self, session) -> None:
        self.session = session
        self.requests: list[AIRequest] = []

    async def generate(self, request: AIRequest) -> AIResult:
        if self.session.in_transaction():
            raise AssertionError("provider call occurred inside a transaction")
        self.requests.append(request)
        markdown = """# Context Package

## Goal
Nurture eligible leads.

## Scope
India dormant-lead revival.

## Journeys
Dormant revival.

## Sources and fields
Approved lead file and propensity score.

## Channels
Email.

## Rules
Use approved consent rules.

## Handoff
Send qualified leads to the assigned team.

## Measures
Response and conversion.

## Assumptions
Channel connection remains pending.

## Open items
Confirm campaign tool.
"""
        return AIResult(
            output=ContextPackageOutput(markdown=markdown),
            provider="fake-provider",
            model="gemini-test",
            input_token_count=23,
            output_token_count=19,
            latency_ms=8,
            response_hash="d" * 64,
        )

    async def aclose(self) -> None:
        return None


class ContextPackageTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"package-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system = await self.session.get(System, created.id)
        assert self.system is not None
        self.system_id = self.system.id
        self.system.current_stage = LifecycleStage.CONTEXT
        self.conversation = Conversation(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=created.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(self.conversation)
        await self.session.commit()
        self.version_id = self.conversation.system_version_id
        self.storage = MemoryStorage(self.session)
        await self._add_current_understanding()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_package_creates_pending_data_owner_approval(self) -> None:
        provider = PackageProvider(self.session)
        response = await self._generate_package(provider)

        approval = await self.session.get(Approval, response.approval_id)
        artifact = await self.session.get(Artifact, response.artifact_id)
        self.assertIsNotNone(approval)
        self.assertIsNotNone(artifact)
        assert approval is not None
        self.assertEqual(approval.status, ApprovalStatus.PENDING)
        self.assertEqual(approval.gate_key, "context")
        self.assertEqual(approval.subject_type, "context_package")
        self.assertEqual(approval.subject_id, response.artifact_id)
        self.assertEqual(approval.required_role_key, RoleKey.DATA_OWNER)
        self.assertEqual(approval.evidence_artifact_id, response.artifact_id)
        self.assertIn("## Source register", response.message.body)
        self.assertIn(str(self.understanding_artifact.id), response.message.body)
        provider_text = "\n".join(
            message.text for message in provider.requests[0].messages
        )
        self.assertIn("FORMAL ANSWER", provider_text)
        self.assertIn("REVIEWED UNDERSTANDING", provider_text)
        self.assertNotIn("Create an India dormant-lead journey", provider_text)

    async def test_workspace_admin_cannot_approve_without_data_owner_role(self) -> None:
        package = await self._generate_package()

        with self.assertRaises(AuthorizationError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

        approval = await self.session.get(Approval, package.approval_id)
        assert approval is not None
        self.assertEqual(approval.status, ApprovalStatus.PENDING)

    async def test_new_package_is_rejected_while_approval_is_pending(self) -> None:
        first = await self._generate_package()

        with self.assertRaisesRegex(ConflictError, "awaiting review"):
            await self._generate_package()

        packages = int(
            await self.session.scalar(
                select(func.count(Artifact.id)).where(
                    Artifact.system_id == self.system.id,
                    Artifact.kind == "context_package",
                )
            )
            or 0
        )
        self.assertEqual(packages, 1)
        self.assertIsNotNone(await self.session.get(Artifact, first.artifact_id))

    async def test_database_failure_removes_staged_package_bytes(self) -> None:
        with (
            patch.object(
                GeneratedArtifactService,
                "add_models",
                side_effect=RuntimeError("database write failed"),
            ),
            self.assertRaisesRegex(RuntimeError, "database write failed"),
        ):
            await self._generate_package()

        self.assertEqual(len(self.storage.deleted), 1)
        execution = await self.session.scalar(
            select(Execution)
            .where(
                Execution.system_id == self.system_id,
                Execution.run_type == "context_package",
            )
            .order_by(Execution.started_at.desc())
        )
        assert execution is not None
        self.assertEqual(execution.status, "failed")
        self.assertEqual(execution.error_code, "persistence_failed")

    async def test_approve_advances_stage_atomically(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()

        response = await self._decide(
            package.artifact_id,
            ContextDecision.APPROVE,
            comment="Context is complete.",
        )

        await self.session.refresh(self.system)
        await self.session.refresh(self.conversation)
        approval = await self.session.get(Approval, package.approval_id)
        assert approval is not None
        self.assertEqual(response.status, ApprovalStatus.APPROVED)
        self.assertEqual(self.system.current_stage, LifecycleStage.REQUIREMENTS)
        self.assertEqual(self.conversation.status, ConversationStatus.RESOLVED)
        self.assertEqual(approval.approver_id, self.principal.user_id)
        self.assertIsNotNone(approval.decided_at)

    async def test_request_changes_reopens_context(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        self.conversation.status = ConversationStatus.RESOLVED
        self.conversation.resolution_summary = "Earlier review"
        self.conversation.resolved_at = datetime.now(UTC)
        await self.session.commit()

        response = await self._decide(
            package.artifact_id,
            ContextDecision.REQUEST_CHANGES,
            comment="Confirm the campaign tool.",
        )

        await self.session.refresh(self.conversation)
        self.assertEqual(response.status, ApprovalStatus.CHANGES_REQUESTED)
        self.assertEqual(response.current_stage, LifecycleStage.CONTEXT)
        self.assertEqual(self.conversation.status, ConversationStatus.OPEN)
        comment = await self.session.scalar(
            select(Message).where(
                Message.conversation_id == self.conversation.id,
                Message.body == "Confirm the campaign tool.",
            )
        )
        self.assertIsNotNone(comment)
        self.assertIsNotNone(await self.session.get(Artifact, package.artifact_id))

    async def test_old_or_stale_package_cannot_be_decided(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        self.session.add(
            Message(
                id=uuid4(),
                conversation_id=self.conversation.id,
                sender_id=self.principal.user_id,
                sender_type=MessageSenderType.USER,
                sequence_no=100,
                body="Use a different campaign rule.",
                message_kind=MessageKind.COMMENT,
            )
        )
        await self.session.commit()

        with self.assertRaises(ConflictError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

    async def test_older_package_cannot_be_decided(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()
        newer = Artifact(
            id=uuid4(),
            system_id=self.system.id,
            introduced_in_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            kind="context_package",
            ingestion_method="generated",
            original_filename="context-package.md",
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=2,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add(newer)
        await self.session.commit()

        with self.assertRaisesRegex(ConflictError, "newest"):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)

    async def test_repeated_decision_is_rejected(self) -> None:
        package = await self._generate_package()
        await self._grant_data_owner()

        first = await self._decide(package.artifact_id, ContextDecision.APPROVE)
        self.assertEqual(first.status, ApprovalStatus.APPROVED)
        with self.assertRaises(ConflictError):
            await self._decide(package.artifact_id, ContextDecision.APPROVE)
        count = int(
            await self.session.scalar(
                select(func.count(Approval.id)).where(
                    Approval.id == package.approval_id,
                    Approval.status == ApprovalStatus.APPROVED,
                )
            )
            or 0
        )
        self.assertEqual(count, 1)

    async def _generate_package(self, provider: PackageProvider | None = None):
        return await ContextPackageService.generate(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            ContextPackageGenerateRequest(),
            provider or PackageProvider(self.session),
            self.storage,
            uuid4(),
        )

    async def _decide(
        self,
        artifact_id: UUID,
        decision: ContextDecision,
        comment: str | None = None,
    ):
        return await ContextApprovalService.decide(
            self.session,
            self.principal,
            self.system.id,
            self.conversation.id,
            ContextPackageDecisionRequest(
                package_artifact_id=artifact_id,
                decision=decision,
                comment=comment,
            ),
            uuid4(),
        )

    async def _grant_data_owner(self) -> None:
        self.session.add(
            AccessAssignment(
                id=uuid4(),
                user_id=self.principal.user_id,
                workspace_id=None,
                system_id=self.system.id,
                role_key=RoleKey.DATA_OWNER,
                is_primary=True,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()

    async def _add_current_understanding(self) -> None:
        initial = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_id=self.principal.user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=1,
            body="Create an India dormant-lead journey.",
            message_kind=MessageKind.COMMENT,
        )
        self.session.add(initial)
        await self.session.commit()
        sources = await SourceContextBuilder().build(
            self.session,
            self.principal,
            self.system.id,
            self.version_id,
            self.storage,
        )
        clarification = Execution(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=self.version_id,
            run_type="context_clarification",
            agent_key="clarification_agent",
            step_key="context.clarification",
            status="succeeded",
            input_hash=InputFingerprint.build(sources, [initial]),
            thread_id=str(self.conversation.id),
            checkpoint_id=str(uuid4()),
            provider_key="fake-provider",
            model_name="gemini-test",
            prompt_version="clarification-v1",
            correlation_id=uuid4(),
            completed_at=datetime.now(UTC),
        )
        question = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=2,
            body="Which journey is in scope?",
            message_kind=MessageKind.CLARIFICATION_QUESTION,
            generated_by_execution_id=clarification.id,
            question_batch_id=UUID(clarification.checkpoint_id),
            question_topic="journey",
            question_reason="Needed for scope.",
            question_answer_mode=QuestionAnswerMode.FREE_TEXT,
            is_required=True,
        )
        answer = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_id=self.principal.user_id,
            reply_to_message_id=question.id,
            sender_type=MessageSenderType.USER,
            sequence_no=3,
            body="Dormant revival",
            message_kind=MessageKind.CLARIFICATION_ANSWER,
            question_batch_id=question.question_batch_id,
        )
        self.session.add_all([clarification, question, answer])
        await self.session.commit()
        grounding = await UnderstandingService._load_grounding(
            self.session, self.conversation.id
        )
        understanding_execution = Execution(
            id=uuid4(),
            system_id=self.system.id,
            system_version_id=self.version_id,
            run_type="context_understanding",
            agent_key="understanding_agent",
            step_key="context.understanding",
            status="succeeded",
            input_hash=InputFingerprint.build(sources, grounding.records),
            thread_id=str(self.conversation.id),
            provider_key="fake-provider",
            model_name="gemini-test",
            prompt_version="understanding-v1",
            correlation_id=uuid4(),
            completed_at=datetime.now(UTC),
        )
        understanding = Message(
            id=uuid4(),
            conversation_id=self.conversation.id,
            sender_type=MessageSenderType.AGENT,
            sequence_no=4,
            body="# Understanding\n\n## Journeys\n\n- Dormant revival.",
            message_kind=MessageKind.UNDERSTANDING,
            generated_by_execution_id=understanding_execution.id,
        )
        understanding_execution.checkpoint_id = str(understanding.id)
        artifact = Artifact(
            id=uuid4(),
            system_id=self.system.id,
            introduced_in_version_id=self.version_id,
            created_by_id=self.principal.user_id,
            kind="understanding",
            ingestion_method="generated",
            original_filename="context-understanding.md",
            media_type="text/markdown",
            file_extension=".md",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        data = understanding.body.encode()
        object_key = f"generated/{uuid4()}.md"
        self.storage.values[object_key] = data
        artifact_object = ArtifactObject(
            id=uuid4(),
            artifact_id=artifact.id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=uuid4().hex,
            checksum_sha256=hashlib.sha256(data).hexdigest(),
            content_type="text/markdown",
            size_bytes=len(data),
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        understanding_execution.output_artifact_id = artifact.id
        self.session.add_all(
            [understanding_execution, understanding, artifact, artifact_object]
        )
        await self.session.commit()
        self.understanding_artifact = artifact


class ContextDecisionConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        suffix = uuid4().hex
        self.config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"package-lock-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            seed = await FoundationSeedService.seed(session, self.config)
            await SourceCategorySeedService.seed(session)
            self.principal = await AuthService(self.config).resolve_current_principal(
                session
            )
            created = await SystemService.create(
                session,
                self.principal,
                SystemCreateRequest(
                    system_key=f"package-lock-{suffix[:8]}",
                    market_code="IN",
                    lifecycle_template_key="aiae-standard",
                    owners=[],
                ),
                uuid4(),
            )
            system = await session.get(System, created.id)
            assert system is not None
            system.current_stage = LifecycleStage.CONTEXT
            conversation = Conversation(
                id=uuid4(),
                system_id=system.id,
                system_version_id=created.working_version_id,
                created_by_id=self.principal.user_id,
                stage_key=LifecycleStage.CONTEXT,
                view_key="clarification",
                status=ConversationStatus.OPEN,
            )
            session.add(conversation)
            await session.commit()

            helper = ContextPackageTests()
            helper.session = session
            helper.principal = self.principal
            helper.system = system
            helper.system_id = system.id
            helper.conversation = conversation
            helper.version_id = conversation.system_version_id
            helper.storage = MemoryStorage(session)
            await helper._add_current_understanding()
            package = await helper._generate_package()
            await helper._grant_data_owner()

            self.workspace_id = seed.workspace_id
            self.user_id = seed.user_id
            self.system_id = system.id
            self.version_id = conversation.system_version_id
            self.conversation_id = conversation.id
            self.package_id = package.artifact_id
            self.approval_id = package.approval_id

    async def asyncTearDown(self) -> None:
        async with AsyncSession(self.engine) as session:
            await session.execute(
                delete(AuditEvent).where(AuditEvent.workspace_id == self.workspace_id)
            )
            await session.execute(
                delete(Approval).where(Approval.system_id == self.system_id)
            )
            await session.execute(
                delete(Message).where(Message.conversation_id == self.conversation_id)
            )
            await session.execute(
                delete(Execution).where(Execution.system_id == self.system_id)
            )
            await session.execute(
                delete(ArtifactObject).where(
                    ArtifactObject.artifact_id.in_(
                        select(Artifact.id).where(Artifact.system_id == self.system_id)
                    )
                )
            )
            await session.execute(
                delete(Artifact).where(Artifact.system_id == self.system_id)
            )
            await session.execute(
                delete(Conversation).where(Conversation.system_id == self.system_id)
            )
            await session.execute(
                delete(AccessAssignment).where(
                    (AccessAssignment.workspace_id == self.workspace_id)
                    | (AccessAssignment.system_id == self.system_id)
                )
            )
            await session.execute(
                update(System)
                .where(System.id == self.system_id)
                .values(working_version_id=None, live_version_id=None)
            )
            await session.execute(
                delete(SystemVersion).where(SystemVersion.system_id == self.system_id)
            )
            await session.execute(delete(System).where(System.id == self.system_id))
            await session.execute(
                delete(Workspace).where(Workspace.id == self.workspace_id)
            )
            await session.execute(delete(User).where(User.id == self.user_id))
            await session.commit()
        await self.engine.dispose()

    async def test_concurrent_decisions_allow_exactly_one_success(self) -> None:
        ready = asyncio.Event()

        async def decide():
            await ready.wait()
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                return await ContextApprovalService.decide(
                    session,
                    self.principal,
                    self.system_id,
                    self.conversation_id,
                    ContextPackageDecisionRequest(
                        package_artifact_id=self.package_id,
                        decision=ContextDecision.APPROVE,
                    ),
                    uuid4(),
                )

        tasks = [asyncio.create_task(decide()), asyncio.create_task(decide())]
        ready.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)

        successes = [item for item in results if not isinstance(item, BaseException)]
        conflicts = [item for item in results if isinstance(item, ConflictError)]
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(conflicts), 1)
        async with AsyncSession(self.engine) as session:
            approval = await session.get(Approval, self.approval_id)
            assert approval is not None
            self.assertEqual(approval.status, ApprovalStatus.APPROVED)


if __name__ == "__main__":
    unittest.main()
