import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from config.v1.database_config import db_config
from config.v1.foundation_config import FoundationConfig
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.system import SystemService
from model.api.v1.conversation import (
    ConversationCreateRequest,
    ConversationStatusUpdateRequest,
    MessageCreateRequest,
)
from model.api.v1.system import SystemCreateRequest, SystemUpdateRequest
from model.api.v1.workspace import WorkspaceMemberCreateRequest
from model.database.v1 import (
    AccessAssignment,
    Artifact,
    AuditEvent,
    Conversation,
    Message,
    NotificationOutbox,
    System,
    SystemVersion,
    User,
    Workspace,
)
from tests.foundation_fakes import (
    FoundationDatabaseTestCase,
    enable_database_maintenance,
)
from utils.v1.connections import get_db
from utils.v1.constant import PROJECT_CONVERSATION_VIEW_KEY
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    AssignmentStatus,
    ConversationStatus,
    LifecycleStage,
    RoleKey,
)
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class ConversationServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await self._create_context_system()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_create_context_conversation_for_exact_version(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        correlation_id = uuid4()
        created = await ConversationService.create(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            ConversationCreateRequest(
                stage_key=LifecycleStage.CONTEXT,
                view_key="source-review",
            ),
            correlation_id,
        )

        stored = await self.session.get(Conversation, created.id)
        audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.subject_id == created.id,
                AuditEvent.event_type == "conversation.created",
            )
        )
        self.assertIsNotNone(stored)
        self.assertIsNotNone(audit)
        assert stored is not None
        assert audit is not None
        self.assertEqual(stored.system_id, self.system.id)
        self.assertEqual(stored.system_version_id, self.system.working_version_id)
        self.assertEqual(stored.created_by_id, self.principal.user_id)
        self.assertIsNotNone(stored.created_at)
        self.assertEqual(created.status, ConversationStatus.OPEN)
        self.assertEqual(audit.correlation_id, correlation_id)

        other = await self._create_context_system()
        with self.assertRaisesRegex(NotFoundError, "Conversation not found"):
            await ConversationService.create(
                self.session,
                self.principal,
                self.system.id,
                other.working_version_id,
                ConversationCreateRequest(stage_key=LifecycleStage.CONTEXT),
                uuid4(),
            )

    async def test_create_current_locks_the_working_version_pointer(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        self.reset_statement_count()
        created = await ConversationService.create_current(
            self.session,
            self.principal,
            self.system.id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="context-chat",
            correlation_id=uuid4(),
        )

        stored = await self.session.get(Conversation, created.id)
        assert stored is not None
        self.assertEqual(stored.system_version_id, self.system.working_version_id)
        version_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM SYSTEM_VERSIONS" in statement and "FOR NO KEY UPDATE" in statement
        )
        system_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FOR UPDATE OF SYSTEMS" in statement
        )
        self.assertLess(version_lock_index, system_lock_index)

    async def test_create_requires_current_lifecycle_stage(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        with self.assertRaises(BadRequestError):
            await ConversationService.create(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                ConversationCreateRequest(stage_key=LifecycleStage.REQUIREMENTS),
                uuid4(),
            )

    async def test_hidden_conversation_returns_not_found(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        created = await self._create_conversation()
        other = await self._create_context_system()
        outsider = await self._add_system_member(other.id, RoleKey.REVIEWER)
        outside_workspace = outsider.model_copy(update={"workspace_id": uuid4()})

        cases = (
            (self.system.id, uuid4(), outsider),
            (self.system.id, created.id, outsider),
            (other.id, created.id, outsider),
            (self.system.id, created.id, outside_workspace),
        )
        for system_id, conversation_id, principal in cases:
            with (
                self.subTest(system_id=system_id, conversation_id=conversation_id),
                self.assertRaisesRegex(NotFoundError, "Conversation not found"),
            ):
                await ConversationService.get_visible(
                    self.session,
                    principal,
                    system_id,
                    conversation_id,
                )

    async def test_project_conversation_can_start_on_any_stage(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        system_id = self.system.id
        await self.session.execute(
            update(System)
            .where(System.id == system_id)
            .values(current_stage=LifecycleStage.REQUIREMENTS)
        )
        await self.session.commit()
        for stage in (LifecycleStage.CONTEXT, LifecycleStage.BUILD):
            created = await ConversationService.create_current(
                self.session,
                self.principal,
                system_id,
                stage_key=stage,
                view_key=PROJECT_CONVERSATION_VIEW_KEY,
                correlation_id=uuid4(),
            )
            self.assertEqual(created.stage_key, stage)

        with self.assertRaisesRegex(BadRequestError, "current stage"):
            await ConversationService.create_current(
                self.session,
                self.principal,
                system_id,
                stage_key=LifecycleStage.BUILD,
                view_key="source-review",
                correlation_id=uuid4(),
            )

    async def test_resolve_and_reopen_conversation(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        created = await self._create_conversation()
        resolved = await ConversationService.change_status(
            self.session,
            self.principal,
            self.system.id,
            created.id,
            ConversationStatusUpdateRequest(
                status=ConversationStatus.RESOLVED,
                resolution_summary="Evidence reviewed and gaps recorded.",
            ),
            uuid4(),
        )
        self.assertEqual(resolved.status, ConversationStatus.RESOLVED)
        self.assertIsNotNone(resolved.resolved_at)
        self.assertEqual(
            resolved.resolution_summary,
            "Evidence reviewed and gaps recorded.",
        )

        reopened = await ConversationService.change_status(
            self.session,
            self.principal,
            self.system.id,
            created.id,
            ConversationStatusUpdateRequest(status=ConversationStatus.OPEN),
            uuid4(),
        )
        self.assertEqual(reopened.status, ConversationStatus.OPEN)
        self.assertIsNone(reopened.resolved_at)
        self.assertIsNone(reopened.resolution_summary)

        events = set(
            (
                await self.session.scalars(
                    select(AuditEvent.event_type).where(
                        AuditEvent.subject_id == created.id
                    )
                )
            ).all()
        )
        self.assertIn("conversation.resolved", events)
        self.assertIn("conversation.reopened", events)
        with self.assertRaises(BadRequestError):
            await ConversationService.change_status(
                self.session,
                self.principal,
                self.system.id,
                created.id,
                ConversationStatusUpdateRequest(status=ConversationStatus.OPEN),
                uuid4(),
            )

    async def test_status_requires_owner_role_and_current_stage(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        created = await self._create_conversation()
        reviewer = await self._add_system_member(
            self.system.id,
            RoleKey.REVIEWER,
        )
        owner = await self._add_system_member(
            self.system.id,
            RoleKey.DATA_OWNER,
        )
        request = ConversationStatusUpdateRequest(
            status=ConversationStatus.RESOLVED,
            resolution_summary="Reviewed.",
        )

        with self.assertRaises(AuthorizationError):
            await ConversationService.change_status(
                self.session,
                reviewer,
                self.system.id,
                created.id,
                request,
                uuid4(),
            )

        resolved = await ConversationService.change_status(
            self.session,
            owner,
            self.system.id,
            created.id,
            request,
            uuid4(),
        )
        self.assertEqual(resolved.status, ConversationStatus.RESOLVED)

        system = await self.session.get(System, self.system.id)
        assert system is not None
        system.current_stage = LifecycleStage.REQUIREMENTS
        await self.session.commit()
        with self.assertRaises(ConflictError):
            await ConversationService.change_status(
                self.session,
                owner,
                self.system.id,
                created.id,
                ConversationStatusUpdateRequest(status=ConversationStatus.OPEN),
                uuid4(),
            )

    async def test_conversations_are_newest_first_and_paginated(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        first = await self._create_conversation(view_key="first")
        second = await self._create_conversation(view_key="second")
        third = await self._create_conversation(view_key="third")
        baseline = datetime(2026, 1, 1, tzinfo=UTC)
        timestamps = {
            first.id: baseline + timedelta(days=3),
            second.id: baseline + timedelta(days=1),
            third.id: baseline + timedelta(days=2),
        }
        for conversation_id, created_at in timestamps.items():
            stored = await self.session.get(Conversation, conversation_id)
            assert stored is not None
            stored.created_at = created_at
        await self.session.commit()

        page = await ConversationService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=2,
            offset=0,
        )
        next_page = await ConversationService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=2,
            offset=2,
        )

        self.assertEqual(page.total, 3)
        self.assertEqual([item.id for item in page.items], [first.id, third.id])
        self.assertEqual([item.id for item in next_page.items], [second.id])

    async def test_conversation_lists_use_fixed_query_counts(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        for index in range(4):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(body=f"Message {index}"),
                uuid4(),
            )

        self.reset_statement_count()
        await ConversationService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=1,
            offset=0,
        )
        one_conversation_count = self.executed_statements
        self.reset_statement_count()
        await ConversationService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=3,
            offset=0,
        )
        many_conversation_count = self.executed_statements

        self.reset_statement_count()
        await MessageService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            limit=1,
            offset=0,
        )
        one_message_count = self.executed_statements
        self.reset_statement_count()
        await MessageService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            limit=4,
            offset=0,
        )
        many_message_count = self.executed_statements

        self.assertEqual(one_conversation_count, many_conversation_count)
        self.assertLessEqual(one_conversation_count, 3)
        self.assertEqual(one_message_count, many_message_count)
        self.assertLessEqual(one_message_count, 4)

    async def test_messages_link_artifacts_and_list_oldest_first(self) -> None:
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        artifact = await self._create_artifact(self.system.working_version_id)
        reviewer = await self._add_system_member(
            self.system.id,
            RoleKey.REVIEWER,
        )
        self.reset_statement_count()
        first = await MessageService.create(
            self.session,
            reviewer,
            self.system.id,
            conversation.id,
            MessageCreateRequest(
                body="  Please include the linked evidence.  ",
                artifact_ids=[artifact.id],
            ),
            uuid4(),
        )
        version_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM SYSTEM_VERSIONS" in statement and "FOR NO KEY UPDATE" in statement
        )
        conversation_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FOR UPDATE OF CONVERSATIONS" in statement
        )
        self.assertLess(version_lock_index, conversation_lock_index)
        second = await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            MessageCreateRequest(body="Second message"),
            uuid4(),
        )
        page = await MessageService.list_visible(
            self.session,
            reviewer,
            self.system.id,
            conversation.id,
            limit=10,
            offset=0,
        )

        await self.session.refresh(artifact)
        self.assertEqual(first.body, "Please include the linked evidence.")
        self.assertEqual(first.artifact_ids, [artifact.id])
        self.assertEqual(artifact.origin_message_id, first.id)
        self.assertEqual(first.sequence_no, 1)
        self.assertEqual(second.sequence_no, 2)
        self.assertEqual([item.id for item in page.items], [first.id, second.id])
        self.assertEqual(page.total, 2)

    async def test_message_rechecks_cached_conversation_status_after_lock(self):
        from core.v1.services.conversation.message_service import MessageService

        thread = await self._create_conversation()
        cached = await self.session.get(Conversation, thread.id)
        await self.session.execute(
            update(Conversation)
            .where(Conversation.id == thread.id)
            .values(
                status=ConversationStatus.RESOLVED,
                resolved_at=datetime.now(UTC),
                resolution_summary="Closed during the request.",
            )
            .execution_options(synchronize_session=False)
        )
        self.assertEqual(cached.status, ConversationStatus.OPEN)
        with self.assertRaises(ConflictError):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                thread.id,
                MessageCreateRequest(body="Late message"),
                uuid4(),
            )

    async def test_message_rejects_closed_or_cross_system_artifacts(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        other = await self._create_context_system()
        hidden_artifact = await self._create_artifact(
            other.working_version_id,
            other.id,
        )
        with self.assertRaisesRegex(NotFoundError, "Source artifact not found"):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(
                    body="Do not leak the artifact.",
                    artifact_ids=[hidden_artifact.id],
                ),
                uuid4(),
            )

        await ConversationService.change_status(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            ConversationStatusUpdateRequest(
                status=ConversationStatus.RESOLVED,
                resolution_summary="Complete.",
            ),
            uuid4(),
        )
        with self.assertRaises(ConflictError):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(body="Too late."),
                uuid4(),
            )

    async def test_message_rejects_artifact_from_different_version(self) -> None:
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        other_version = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            based_on_id=self.system.working_version_id,
            status="draft",
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.commit()
        artifact = await self._create_artifact(other_version.id)

        with self.assertRaisesRegex(NotFoundError, "Source artifact not found"):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(
                    body="Reject a same-system artifact from another version.",
                    artifact_ids=[artifact.id],
                ),
                uuid4(),
            )

    async def test_message_rejects_artifact_already_linked_to_message(self) -> None:
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        artifact = await self._create_artifact(self.system.working_version_id)
        first = await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            MessageCreateRequest(body="First link.", artifact_ids=[artifact.id]),
            uuid4(),
        )

        with self.assertRaisesRegex(
            ConflictError,
            "already linked to another message",
        ):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(body="Second link.", artifact_ids=[artifact.id]),
                uuid4(),
            )

        await self.session.refresh(artifact)
        message_count = await self.session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == conversation.id
            )
        )
        self.assertEqual(artifact.origin_message_id, first.id)
        self.assertEqual(message_count, 1)

    async def test_message_failure_rolls_back_artifact_message_and_audit(self) -> None:
        from core.v1.services.conversation.message_service import MessageService

        conversation = await self._create_conversation()
        artifact = await self._create_artifact(self.system.working_version_id)
        audit_count_before = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.system_id == self.system.id,
                AuditEvent.event_type == "conversation.message_created",
            )
        )

        with (
            patch.object(
                self.session,
                "commit",
                AsyncMock(side_effect=RuntimeError("injected commit failure")),
            ),
            self.assertRaisesRegex(RuntimeError, "injected commit failure"),
        ):
            await MessageService.create(
                self.session,
                self.principal,
                self.system.id,
                conversation.id,
                MessageCreateRequest(
                    body="This transaction must disappear.",
                    artifact_ids=[artifact.id],
                ),
                uuid4(),
            )

        await self.session.refresh(artifact)
        message_count = await self.session.scalar(
            select(func.count(Message.id)).where(
                Message.conversation_id == conversation.id
            )
        )
        audit_count_after = await self.session.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.system_id == self.system.id,
                AuditEvent.event_type == "conversation.message_created",
            )
        )
        self.assertIsNone(artifact.origin_message_id)
        self.assertEqual(message_count, 0)
        self.assertEqual(audit_count_after, audit_count_before)

    def test_messages_and_resolution_summaries_cannot_be_blank(self) -> None:
        for body in ("", "   "):
            with self.subTest(length=len(body)), self.assertRaises(ValidationError):
                MessageCreateRequest(body=body)
        with self.assertRaises(ValidationError):
            ConversationStatusUpdateRequest(status=ConversationStatus.RESOLVED)

    async def _create_context_system(self):
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        return await SystemService.update(
            self.session,
            self.principal,
            created.id,
            SystemUpdateRequest(current_stage=LifecycleStage.CONTEXT),
            uuid4(),
        )

    async def _create_conversation(self, view_key: str | None = None):
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )

        return await ConversationService.create(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            ConversationCreateRequest(
                stage_key=LifecycleStage.CONTEXT,
                view_key=view_key,
            ),
            uuid4(),
        )

    async def _add_system_member(self, system_id: UUID, role: RoleKey):
        from core.v1.services.workspace import AccessService

        suffix = uuid4().hex
        member = await AccessService.add_workspace_member(
            self.session,
            self.principal,
            WorkspaceMemberCreateRequest(
                password="Workspace test password!42",
                tenant_id=f"tenant-{suffix}",
                object_id=f"object-{suffix}",
                email=f"member-{suffix}@metlife.com",
                role_key=RoleKey.REVIEWER,
            ),
            uuid4(),
        )
        self.session.add(
            AccessAssignment(
                user_id=member.user_id,
                workspace_id=None,
                system_id=system_id,
                role_key=role,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        user = await self.session.get(User, member.user_id)
        assert user is not None
        return self.principal.model_copy(
            update={
                "user_id": user.id,
                "tenant_id": user.tenant_id,
                "object_id": user.object_id,
                "email": user.email,
                "workspace_role": RoleKey.REVIEWER,
                "is_workspace_admin": False,
            }
        )

    async def _create_artifact(
        self,
        version_id: UUID,
        system_id: UUID | None = None,
    ) -> Artifact:
        artifact = Artifact(
            system_id=system_id or self.system.id,
            introduced_in_version_id=version_id,
            origin_message_id=None,
            source_category_id=None,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename="evidence.txt",
            media_type="text/plain",
            file_extension=".txt",
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=1,
            classification=ArtifactClassification.INTERNAL,
        )
        self.session.add(artifact)
        await self.session.commit()
        return artifact


class ConcurrentMessageTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(db_config.get_database_url())
        suffix = uuid4().hex
        self.config = FoundationConfig(
            _env_file=None,
            AIAE_WORKSPACE_KEY=f"concurrency-{suffix}",
            DEV_IDENTITY_TENANT_ID=f"tenant-{suffix}",
            DEV_IDENTITY_OBJECT_ID=f"object-{suffix}",
            DEV_IDENTITY_EMAIL=f"admin-{suffix}@dev.metlife.com",
        )
        async with AsyncSession(self.engine, expire_on_commit=False) as session:
            seed = await FoundationSeedService.seed(session, self.config)
            from core.v1.services.auth import AuthService
            from core.v1.services.conversation.conversation_service import (
                ConversationService,
            )

            self.principal = await AuthService(self.config).resolve_current_principal(
                session
            )
            created = await SystemService.create(
                session,
                self.principal,
                SystemCreateRequest(
                    system_key=f"system-{suffix[:8]}",
                    market_code="IN",
                    lifecycle_template_key="aiae-standard",
                    owners=[],
                ),
                uuid4(),
            )
            self.system = await SystemService.update(
                session,
                self.principal,
                created.id,
                SystemUpdateRequest(current_stage=LifecycleStage.CONTEXT),
                uuid4(),
            )
            self.conversation = await ConversationService.create(
                session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                ConversationCreateRequest(stage_key=LifecycleStage.CONTEXT),
                uuid4(),
            )
            self.workspace_id = seed.workspace_id
            self.user_id = seed.user_id

    async def asyncTearDown(self) -> None:
        async with AsyncSession(self.engine) as session:
            await enable_database_maintenance(session)
            await session.execute(
                delete(NotificationOutbox).where(
                    NotificationOutbox.workspace_id == self.workspace_id
                )
            )
            await session.execute(
                delete(AuditEvent).where(AuditEvent.workspace_id == self.workspace_id)
            )
            await session.execute(
                delete(Message).where(Message.conversation_id == self.conversation.id)
            )
            await session.execute(
                delete(Conversation).where(Conversation.system_id == self.system.id)
            )
            await session.execute(
                delete(AccessAssignment).where(
                    (AccessAssignment.workspace_id == self.workspace_id)
                    | (AccessAssignment.system_id == self.system.id)
                )
            )
            await session.execute(
                update(System)
                .where(System.id == self.system.id)
                .values(working_version_id=None)
            )
            await session.execute(
                delete(SystemVersion).where(SystemVersion.system_id == self.system.id)
            )
            await session.execute(delete(System).where(System.id == self.system.id))
            await session.execute(
                delete(Workspace).where(Workspace.id == self.workspace_id)
            )
            await session.execute(delete(User).where(User.id == self.user_id))
            await session.commit()
        await self.engine.dispose()

    async def test_concurrent_messages_receive_unique_sequences(self) -> None:
        from core.v1.services.conversation.message_service import MessageService

        ready = asyncio.Event()

        async def create_message(body: str):
            await ready.wait()
            async with AsyncSession(self.engine, expire_on_commit=False) as session:
                return await MessageService.create(
                    session,
                    self.principal,
                    self.system.id,
                    self.conversation.id,
                    MessageCreateRequest(body=body),
                    uuid4(),
                )

        tasks = [
            asyncio.create_task(create_message("First concurrent message")),
            asyncio.create_task(create_message("Second concurrent message")),
        ]
        ready.set()
        results = await asyncio.gather(*tasks)

        self.assertEqual({result.sequence_no for result in results}, {1, 2})


class ConversationRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        created = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.system = await SystemService.update(
            self.session,
            self.principal,
            created.id,
            SystemUpdateRequest(current_stage=LifecycleStage.CONTEXT),
            uuid4(),
        )
        self.app = self._application()

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_two_read_routes_return_conversations_and_messages(self) -> None:
        from core.v1.services.conversation.conversation_service import (
            ConversationService,
        )
        from core.v1.services.conversation.message_service import MessageService

        conversation = await ConversationService.create(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            ConversationCreateRequest(
                stage_key=LifecycleStage.CONTEXT,
                view_key="context-review",
            ),
            uuid4(),
        )
        await MessageService.create(
            self.session,
            self.principal,
            self.system.id,
            conversation.id,
            MessageCreateRequest(body="What evidence is missing?"),
            uuid4(),
        )

        async with AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        ) as client:
            listed = await client.get(f"/api/v1/systems/{self.system.id}/conversations")
            loaded = await client.get(
                f"/api/v1/systems/{self.system.id}/conversations/{conversation.id}"
            )

        for response in (listed, loaded):
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["success"])
        self.assertEqual(listed.json()["data"]["items"][0]["id"], str(conversation.id))
        version_id = str(self.system.working_version_id)
        self.assertEqual(
            listed.json()["data"]["items"][0]["system_version_id"], version_id
        )
        self.assertEqual(loaded.json()["data"]["system_version_id"], version_id)
        self.assertEqual(
            loaded.json()["data"]["messages"]["items"][0]["body"],
            "What evidence is missing?",
        )

    async def test_conversation_router_exposes_exactly_two_read_routes(self) -> None:
        paths = {
            (path, method.upper())
            for path, operations in self.app.openapi()["paths"].items()
            for method in operations
        }
        self.assertEqual(
            paths,
            {
                (
                    "/api/v1/systems/{system_id}/conversations",
                    "GET",
                ),
                (
                    "/api/v1/systems/{system_id}/conversations/{conversation_id}",
                    "GET",
                ),
            },
        )

    def _application(self) -> FastAPI:
        from core.v1.api.conversation.conversation_api import (
            router as conversation_router,
        )
        from core.v1.services.auth import get_current_principal
        from fastapi_application import domain_error_handler
        from utils.v1.errors import DomainError

        app = FastAPI()
        app.add_exception_handler(DomainError, domain_error_handler)
        app.include_router(conversation_router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        return app


if __name__ == "__main__":
    unittest.main()
