import asyncio
import unittest
import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from starlette.datastructures import Headers, UploadFile

from config.v1.artifact_storage_config import ArtifactStorageConfig
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.lifecycle.generated_artifact_service import (
    GeneratedArtifactMetadata,
    GeneratedArtifactService,
)
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import SystemCreateRequest, SystemOwnerInput
from model.database.v1 import (
    AccessAssignment,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Message,
    SourceCategory,
    System,
    SystemVersion,
    User,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.connections import get_db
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
    UserStatus,
)
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class ForcedArtifactCommitFailure(RuntimeError):
    pass


class ArtifactUploadServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await self._create_system()
        self.temporary_directory = TemporaryDirectory()
        self.storage_root = Path(self.temporary_directory.name)
        self.storage = LocalArtifactStorage(
            ArtifactStorageConfig(
                _env_file=None,
                ARTIFACT_STORAGE_ROOT=self.storage_root,
                MAX_ARTIFACT_SIZE_BYTES=1024,
                ARTIFACT_STREAM_CHUNK_BYTES=4,
            )
        )

    async def asyncTearDown(self) -> None:
        self.temporary_directory.cleanup()
        await self.close_foundation_database()

    async def test_upload_writes_artifact_object_and_correlated_audit(self) -> None:
        correlation_id = uuid4()
        content = b"business requirement content"

        response = await self._upload(
            content=content,
            correlation_id=correlation_id,
        )

        artifact = await self.session.get(Artifact, response.id)
        artifact_object = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == response.id)
        )
        audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.subject_id == response.id,
                AuditEvent.event_type == "artifact.uploaded",
            )
        )
        self.assertIsNotNone(artifact)
        self.assertIsNotNone(artifact_object)
        self.assertIsNotNone(audit)
        assert artifact is not None
        assert artifact_object is not None
        assert audit is not None
        self.assertEqual(artifact.kind, "source_document")
        self.assertEqual(artifact.ingestion_method, "upload")
        self.assertEqual(artifact.original_filename, "requirements.pdf")
        self.assertEqual(artifact.file_extension, ".pdf")
        self.assertEqual(artifact.scan_status, ArtifactScanStatus.CLEAN)
        self.assertEqual(
            artifact.extraction_status,
            ArtifactExtractionStatus.PENDING,
        )
        self.assertEqual(artifact.artifact_revision, 1)
        self.assertEqual(
            artifact_object.storage_status,
            ArtifactStorageStatus.AVAILABLE,
        )
        self.assertEqual(artifact_object.size_bytes, len(content))
        self.assertEqual(
            artifact_object.checksum_sha256,
            response.current_object.checksum_sha256,
        )
        self.assertEqual(audit.correlation_id, correlation_id)
        self.assertEqual(audit.user_id, self.principal.user_id)
        scan_audit = await self.session.scalar(
            select(AuditEvent).where(
                AuditEvent.subject_id == response.id,
                AuditEvent.event_type == "artifact.scan_passed",
            )
        )
        self.assertIsNotNone(scan_audit)
        self.assertEqual(
            (self.storage_root / artifact_object.object_key).read_bytes(),
            content,
        )

    async def test_upload_rejects_unsafe_content_before_storage(self) -> None:
        with self.assertRaisesRegex(BadRequestError, "Executable content"):
            await self._upload(content=b"MZ" + b"unsafe executable")

        self.assertEqual(self._stored_files(), [])

    async def test_upload_defaults_to_working_version_and_internal_classification(
        self,
    ) -> None:
        response = await self._upload()

        self.assertEqual(
            response.introduced_in_version_id,
            self.system.working_version_id,
        )
        self.assertEqual(response.classification, ArtifactClassification.INTERNAL)

    async def test_upload_links_same_version_human_message(self) -> None:
        message = await self._create_attachment_message(
            self.system.working_version_id,
        )
        self.reset_statement_count()

        response = await self._upload(origin_message_id=message.id)

        artifact = await self.session.get(Artifact, response.id)
        assert artifact is not None
        self.assertEqual(artifact.origin_message_id, message.id)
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
        project_lock_index = next(
            index
            for index, statement in enumerate(self.executed_sql)
            if "FROM SYSTEMS" in statement and "FOR UPDATE" in statement
        )
        self.assertLess(version_lock_index, project_lock_index)
        self.assertLess(project_lock_index, conversation_lock_index)

    async def _assert_upload_interrupted(self, change, error):
        original_save = self.storage.save

        async def save_and_change(**kwargs):
            saved = await original_save(**kwargs)
            await self.session.execute(
                change.execution_options(synchronize_session=False)
            )
            return saved

        with (
            patch.object(self.storage, "save", side_effect=save_and_change),
            self.assertRaises(error),
        ):
            await self._upload()
        self.assertEqual(self._stored_files(), [])
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(Artifact.system_id == self.system.id)
            )
        )

    async def test_upload_rechecks_assignment_after_storage(self):
        await self._assert_upload_interrupted(
            update(AccessAssignment)
            .where(
                AccessAssignment.system_id == self.system.id,
                AccessAssignment.user_id == self.principal.user_id,
            )
            .values(status=AssignmentStatus.REVOKED),
            AuthorizationError,
        )

    async def test_upload_rechecks_category_after_storage(self):
        await self._assert_upload_interrupted(
            update(SourceCategory)
            .where(SourceCategory.category_key == "business_requirements")
            .values(active=False),
            BadRequestError,
        )

    async def test_upload_rechecks_reviewers_after_storage(self):
        await self._assert_upload_interrupted(
            update(System)
            .where(System.id == self.system.id)
            .values(review_gate_approvers={"context": [str(uuid4())]}),
            AuthorizationError,
        )

    async def test_upload_refuses_implicit_target_if_working_version_changes(self):
        successor = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            based_on_id=self.system.working_version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(successor)
        await self.session.commit()
        await self._assert_upload_interrupted(
            update(System)
            .where(System.id == self.system.id)
            .values(working_version_id=successor.id),
            ConflictError,
        )

    async def test_attachment_rechecks_conversation_after_storage_interleaving(
        self,
    ) -> None:
        message = await self._create_attachment_message(
            self.system.working_version_id,
        )
        conversation = await self.session.get(Conversation, message.conversation_id)
        assert conversation is not None
        original_save = self.storage.save

        async def save_then_resolve(**kwargs):
            stored = await original_save(**kwargs)
            conversation.status = ConversationStatus.RESOLVED
            conversation.resolved_at = datetime.now(UTC)
            await self.session.flush()
            return stored

        self.reset_statement_count()
        with (
            patch.object(self.storage, "save", side_effect=save_then_resolve),
            self.assertRaisesRegex(NotFoundError, "Attachment message not found"),
        ):
            await self._upload(origin_message_id=message.id)

        self.assertEqual(self._stored_files(), [])
        self.assertTrue(
            any(
                "FOR UPDATE OF CONVERSATIONS" in statement
                for statement in self.executed_sql
            )
        )

    async def test_cross_version_attachment_is_hidden(self) -> None:
        other_version = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            based_on_id=self.system.working_version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.commit()
        message = await self._create_attachment_message(other_version.id)

        with self.assertRaisesRegex(NotFoundError, "Attachment message not found"):
            await self._upload(origin_message_id=message.id)

        self.assertEqual(self._stored_files(), [])

    async def test_attachment_requires_open_human_message(self) -> None:
        closed = await self._create_attachment_message(
            self.system.working_version_id,
            status=ConversationStatus.RESOLVED,
        )
        agent = await self._create_attachment_message(
            self.system.working_version_id,
            sender_type=MessageSenderType.AGENT,
        )

        message_ids = (closed.id, agent.id)
        for message_id in message_ids:
            with (
                self.subTest(message_id=message_id),
                self.assertRaisesRegex(NotFoundError, "Attachment message not found"),
            ):
                await self._upload(origin_message_id=message_id)

        self.assertEqual(self._stored_files(), [])

    async def test_attachment_message_from_another_system_is_hidden(self) -> None:
        other_system = await self._create_system()
        conversation = Conversation(
            system_id=other_system.id,
            system_version_id=other_system.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(conversation)
        await self.session.flush()
        message = Message(
            conversation_id=conversation.id,
            sender_id=self.principal.user_id,
            reply_to_message_id=None,
            generated_by_execution_id=None,
            sender_type=MessageSenderType.USER,
            sequence_no=1,
            body="Cross-system evidence must remain hidden.",
            message_kind=MessageKind.COMMENT,
        )
        self.session.add(message)
        await self.session.commit()

        with self.assertRaisesRegex(NotFoundError, "Attachment message not found"):
            await self._upload(origin_message_id=message.id)

        self.assertEqual(self._stored_files(), [])

    async def test_upload_rejects_inactive_or_unknown_category(self) -> None:
        from model.database.v1 import SourceCategory

        category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "business_requirements"
            )
        )
        assert category is not None
        category.active = False
        await self.session.commit()

        with self.assertRaisesRegex(BadRequestError, "category"):
            await self._upload()
        with self.assertRaisesRegex(BadRequestError, "category"):
            await self._upload(source_category_key="unknown")

    async def test_upload_rejects_extension_not_allowed_for_category(self) -> None:
        with self.assertRaisesRegex(BadRequestError, "extension"):
            await self._upload(filename="requirements.exe")

        self.assertEqual(self._stored_files(), [])

    async def test_business_requirements_accepts_requested_document_formats(
        self,
    ) -> None:
        formats = {
            "requirements.pdf": b"%PDF-1.7\nApproved requirement",
            "requirements.docx": self._minimal_docx(),
            "requirements.md": b"# Approved requirement",
            "requirements.html": b"<h1>Approved requirement</h1>",
        }

        for filename, content in formats.items():
            with self.subTest(filename=filename):
                uploaded = await self._upload(filename=filename, content=content)
                self.assertEqual(
                    uploaded.file_extension,
                    Path(filename).suffix,
                )

    async def test_business_rules_documents_keep_their_own_category(self) -> None:
        response = await self._upload(
            filename="eligibility.csv",
            content=b"age,eligible\n18,true\n",
            source_category_key="business_rules",
        )

        self.assertEqual(response.source_category.category_key, "business_rules")
        self.assertEqual(response.source_category.label, "Business rules")
        self.assertEqual(
            response.introduced_in_version_id, self.system.working_version_id
        )

    async def test_upload_rejects_version_from_another_system(self) -> None:
        other_system = await self._create_system()

        with self.assertRaisesRegex(BadRequestError, "version"):
            await self._upload(system_version_id=other_system.working_version_id)

    async def test_removal_requires_own_project_and_context_editor(self):
        uploaded = await self._upload()
        viewer = await self._system_member_principal(RoleKey.REVIEWER)
        with self.assertRaises(AuthorizationError):
            await ArtifactService.remove(
                self.session, viewer, self.system.id, uploaded.id, uuid4()
            )
        with self.assertRaises(NotFoundError):
            await ArtifactService.remove(
                self.session, self.principal, uuid4(), uploaded.id, uuid4()
            )
        self.assertEqual(
            (
                await ArtifactService.get_visible(
                    self.session, self.principal, self.system.id, uploaded.id
                )
            ).id,
            uploaded.id,
        )

    async def test_upload_rejects_read_only_system_role(self) -> None:
        reviewer = await self._system_member_principal(RoleKey.REVIEWER)

        with self.assertRaises(AuthorizationError):
            await self._upload(principal=reviewer)

    async def test_upload_hides_missing_and_inaccessible_system(self) -> None:
        outsider = await self._user_principal()

        with self.assertRaisesRegex(NotFoundError, "System not found"):
            await self._upload(system_id=uuid4())
        with self.assertRaisesRegex(NotFoundError, "System not found"):
            await self._upload(principal=outsider)

    async def test_database_failure_deletes_stored_object(self) -> None:
        message = await self._create_attachment_message(
            self.system.working_version_id,
        )
        message_id = message.id
        before = await self.session.scalar(select(func.count(Artifact.id)))

        with (
            patch.object(
                self.session,
                "commit",
                new=AsyncMock(side_effect=ForcedArtifactCommitFailure("commit failed")),
            ),
            self.assertRaises(ForcedArtifactCommitFailure),
        ):
            await self._upload(origin_message_id=message_id)

        after = await self.session.scalar(select(func.count(Artifact.id)))
        self.assertEqual(after, before)
        self.assertEqual(self._stored_files(), [])

    async def test_committed_upload_survives_a_lost_commit_acknowledgement(self):
        commit = self.session.commit

        async def commit_then_disconnect():
            await commit()
            raise ForcedArtifactCommitFailure("commit response lost")

        with patch.object(self.session, "commit", side_effect=commit_then_disconnect):
            saved = await self._upload()
        obj = await self.session.scalar(
            select(ArtifactObject)
            .join(Artifact)
            .where(Artifact.system_id == self.system.id)
        )
        self.assertEqual(obj.artifact_id, saved.id)
        self.assertEqual(self._stored_files()[0].read_bytes(), b"requirements")

    async def test_repeated_cancellation_drains_rollback_and_discards_unowned_upload(
        self,
    ):
        rollback = self.session.rollback
        started, release = asyncio.Event(), asyncio.Event()

        async def delayed_rollback():
            started.set()
            await release.wait()
            await rollback()

        with (
            patch.object(self.session, "commit", side_effect=asyncio.CancelledError),
            patch.object(self.session, "rollback", side_effect=delayed_rollback),
        ):
            upload = asyncio.create_task(self._upload())
            await asyncio.wait_for(started.wait(), timeout=5)
            upload.cancel()
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await upload

        self.assertEqual(self._stored_files(), [])
        self.assertIsNone(
            await self.session.scalar(
                select(Artifact.id).where(Artifact.system_id == self.system.id)
            )
        )

    async def test_unknown_commit_retains_bytes_when_rollback_fails(self) -> None:
        with (
            patch.object(
                self.session,
                "commit",
                new=AsyncMock(side_effect=ForcedArtifactCommitFailure("commit failed")),
            ),
            patch.object(
                self.session,
                "rollback",
                new=AsyncMock(side_effect=RuntimeError("rollback failed")),
            ),
            self.assertLogs(
                "core.v1.services.source.artifact_service",
                level="ERROR",
            ),
            self.assertRaisesRegex(ForcedArtifactCommitFailure, "commit failed"),
        ):
            await self._upload()

        self.assertEqual(self._stored_files()[0].read_bytes(), b"requirements")

    async def _create_system(self):
        return await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.DATA_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )

    async def _upload(
        self,
        *,
        content: bytes = b"requirements",
        filename: str = "requirements.pdf",
        source_category_key: str = "business_requirements",
        system_id: UUID | None = None,
        system_version_id: UUID | None = None,
        principal: CurrentPrincipal | None = None,
        correlation_id: UUID | None = None,
        origin_message_id: UUID | None = None,
    ):
        return await ArtifactService.upload(
            self.session,
            principal or self.principal,
            system_id or self.system.id,
            self._file(filename, content),
            source_category_key,
            system_version_id,
            ArtifactClassification.INTERNAL,
            correlation_id or uuid4(),
            self.storage,
            origin_message_id=origin_message_id,
        )

    async def _create_attachment_message(
        self,
        version_id: UUID,
        *,
        status: ConversationStatus = ConversationStatus.OPEN,
        sender_type: MessageSenderType = MessageSenderType.USER,
    ) -> Message:
        conversation = Conversation(
            system_id=self.system.id,
            system_version_id=version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=status,
        )
        self.session.add(conversation)
        await self.session.flush()
        message = Message(
            conversation_id=conversation.id,
            sender_id=(
                self.principal.user_id
                if sender_type is MessageSenderType.USER
                else None
            ),
            reply_to_message_id=None,
            generated_by_execution_id=None,
            sender_type=sender_type,
            sequence_no=1,
            body="Please review the attached requirements.",
            message_kind=MessageKind.COMMENT,
            question_batch_id=None,
            question_topic=None,
            question_reason=None,
            question_answer_mode=None,
            question_source_references_text=None,
            suggested_answers_text=None,
            is_required=None,
        )
        self.session.add(message)
        await self.session.commit()
        return message

    async def _system_member_principal(self, role: RoleKey) -> CurrentPrincipal:
        principal = await self._user_principal()
        self.session.add(
            AccessAssignment(
                user_id=principal.user_id,
                workspace_id=None,
                system_id=self.system.id,
                role_key=role,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
        return principal

    async def _user_principal(self) -> CurrentPrincipal:
        suffix = uuid4().hex
        user = User(
            tenant_id=f"tenant-{suffix}",
            object_id=f"object-{suffix}",
            email=f"member-{suffix}@metlife.com",
            status=UserStatus.ACTIVE,
        )
        self.session.add(user)
        await self.session.flush()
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

    @staticmethod
    def _file(filename: str, content: bytes) -> UploadFile:
        return UploadFile(
            BytesIO(content),
            filename=filename,
            headers=Headers({"content-type": "application/pdf"}),
        )

    @staticmethod
    def _minimal_docx() -> bytes:
        output = BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "<Types />")
            archive.writestr("word/document.xml", "<document />")
        return output.getvalue()

    def _stored_files(self) -> list[Path]:
        return [path for path in self.storage_root.rglob("*") if path.is_file()]


class ArtifactUploadRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.DATA_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )
        self.temporary_directory = TemporaryDirectory()
        self.storage = LocalArtifactStorage(
            ArtifactStorageConfig(
                _env_file=None,
                ARTIFACT_STORAGE_ROOT=Path(self.temporary_directory.name),
                MAX_ARTIFACT_SIZE_BYTES=1024,
                ARTIFACT_STREAM_CHUNK_BYTES=4,
            )
        )

    async def asyncTearDown(self) -> None:
        self.temporary_directory.cleanup()
        await self.close_foundation_database()

    async def test_upload_route_accepts_multipart_and_returns_standard_contract(
        self,
    ) -> None:
        from core.v1.api.source.artifact_api import router
        from core.v1.services.auth import get_current_principal

        app = FastAPI()
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage

        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            response = await client.post(
                f"/api/v1/systems/{self.system.id}/artifacts",
                files={
                    "file": (
                        "requirements.pdf",
                        b"route upload content",
                        "application/pdf",
                    )
                },
                data={"source_category_key": "business_requirements"},
                headers={"X-Request-ID": str(uuid4())},
            )

        body = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(body["success"], True)
        self.assertEqual(body["message"], "Source uploaded.")
        self.assertEqual(body["status_code"], 201)
        self.assertEqual(body["data"]["original_filename"], "requirements.pdf")
        self.assertEqual(
            body["data"]["source_category"]["category_key"],
            "business_requirements",
        )


class ArtifactReadServiceTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await self._create_system()
        self.temporary_directory = TemporaryDirectory()
        self.storage_root = Path(self.temporary_directory.name)
        self.storage = LocalArtifactStorage(
            ArtifactStorageConfig(
                _env_file=None,
                ARTIFACT_STORAGE_ROOT=self.storage_root,
                MAX_ARTIFACT_SIZE_BYTES=1024,
                ARTIFACT_STREAM_CHUNK_BYTES=4,
            )
        )

    async def asyncTearDown(self) -> None:
        self.temporary_directory.cleanup()
        await self.close_foundation_database()

    async def test_list_returns_only_system_artifacts_with_fixed_query_count(
        self,
    ) -> None:
        first = await self._upload(filename="first.pdf", content=b"first")
        second = await self._upload(filename="second.pdf", content=b"second")
        other_system = await self._create_system()
        await self._upload(
            system_id=other_system.id,
            filename="other.pdf",
            content=b"other",
        )
        first_row = await self.session.get(Artifact, first.id)
        second_row = await self.session.get(Artifact, second.id)
        assert first_row is not None
        assert second_row is not None
        first_row.uploaded_at = datetime.now(UTC) - timedelta(hours=1)
        second_row.uploaded_at = datetime.now(UTC)
        self.session.add(
            Artifact(
                system_id=self.system.id,
                introduced_in_version_id=self.system.working_version_id,
                source_category_id=None,
                created_by_id=self.principal.user_id,
                kind="generated_evidence",
                ingestion_method="generated",
                original_filename=None,
                media_type=None,
                file_extension=None,
                scan_status=ArtifactScanStatus.NOT_SCANNED,
                extraction_status=ArtifactExtractionStatus.PENDING,
                artifact_revision=1,
                classification=ArtifactClassification.INTERNAL,
            )
        )
        await self.session.commit()

        self.reset_statement_count()
        page = await ArtifactService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=10,
            offset=0,
        )

        self.assertEqual(self.executed_statements, 2)
        self.assertEqual(page.total, 2)
        self.assertEqual(page.limit, 10)
        self.assertEqual(page.offset, 0)
        self.assertEqual([item.id for item in page.items], [second.id, first.id])

    async def test_list_uses_latest_object_without_duplicate_artifacts(self) -> None:
        uploaded = await self._upload()
        latest_object_id = uuid4()
        self.session.add(
            ArtifactObject(
                id=latest_object_id,
                artifact_id=uploaded.id,
                container_name="local-artifacts",
                object_key="replacement/object.pdf",
                blob_version_id=str(uuid4()),
                checksum_sha256="a" * 64,
                content_type="application/pdf",
                size_bytes=42,
                storage_status=ArtifactStorageStatus.AVAILABLE,
                created_at=uploaded.current_object.created_at + timedelta(seconds=1),
            )
        )
        await self.session.commit()

        page = await ArtifactService.list_visible(
            self.session,
            self.principal,
            self.system.id,
            limit=10,
            offset=0,
        )

        self.assertEqual(page.total, 1)
        self.assertEqual(len(page.items), 1)
        self.assertEqual(page.items[0].current_object.id, latest_object_id)

    async def test_detail_hides_artifact_from_another_system(self) -> None:
        uploaded = await self._upload()
        other_system = await self._create_system()

        with self.assertRaises(NotFoundError):
            await ArtifactService.get_visible(
                self.session,
                self.principal,
                other_system.id,
                uploaded.id,
            )

    async def test_detail_returns_category_and_current_object_metadata(self) -> None:
        uploaded = await self._upload(content=b"metadata")

        detail = await ArtifactService.get_visible(
            self.session,
            self.principal,
            self.system.id,
            uploaded.id,
        )

        self.assertEqual(detail.id, uploaded.id)
        self.assertEqual(
            detail.source_category.category_key,
            "business_requirements",
        )
        self.assertEqual(detail.current_object.id, uploaded.current_object.id)
        self.assertEqual(detail.current_object.size_bytes, len(b"metadata"))

    async def test_generated_artifact_is_readable_without_source_category(
        self,
    ) -> None:
        staged = await GeneratedArtifactService.stage_markdown(
            self.storage,
            "# Generated package",
        )
        artifact = await GeneratedArtifactService.add_models(
            self.session,
            staged,
            GeneratedArtifactMetadata(
                system_id=self.system.id,
                system_version_id=self.system.working_version_id,
                created_by_id=self.principal.user_id,
                kind="context_package",
                filename="context-package.md",
                classification=ArtifactClassification.INTERNAL,
            ),
        )
        await self.session.commit()

        detail = await ArtifactService.get_visible(
            self.session,
            self.principal,
            self.system.id,
            artifact.id,
        )
        download = await ArtifactService.get_content(
            self.session,
            self.principal,
            self.system.id,
            artifact.id,
            self.storage,
        )

        self.assertIsNone(detail.source_category)
        self.assertEqual(detail.kind, "context_package")
        self.assertEqual(
            b"".join([chunk async for chunk in download.content]),
            b"# Generated package",
        )
        with self.assertRaisesRegex(BadRequestError, "project stage"):
            await ArtifactService.preview_text(
                self.session, self.principal, self.system.id, artifact.id, self.storage
            )

    async def test_preview_reads_text_only_from_visible_source_documents(self) -> None:
        uploaded = await self._upload(
            filename="requirements.md",
            content=b"# Approved requirement",
        )
        preview = await ArtifactService.preview_text(
            self.session, self.principal, self.system.id, uploaded.id, self.storage
        )
        self.assertEqual(preview, "# Approved requirement")

        with self.assertRaises(NotFoundError):
            await ArtifactService.preview_text(
                self.session, self.principal, uuid4(), uploaded.id, self.storage
            )

    async def test_download_streams_original_bytes_and_filename(self) -> None:
        content = b"downloaded in chunks"
        uploaded = await self._upload(
            filename="Business Requirements.pdf",
            content=content,
        )

        download = await ArtifactService.get_content(
            self.session,
            self.principal,
            self.system.id,
            uploaded.id,
            self.storage,
        )
        downloaded = b"".join([chunk async for chunk in download.content])

        self.assertEqual(downloaded, content)
        self.assertEqual(download.filename, "Business Requirements.pdf")
        self.assertEqual(download.content_type, "application/pdf")

    async def test_download_returns_not_found_when_object_is_missing(self) -> None:
        uploaded = await self._upload()
        artifact_object = await self.session.get(
            ArtifactObject,
            uploaded.current_object.id,
        )
        assert artifact_object is not None
        await self.storage.delete(artifact_object.object_key)

        with self.assertRaises(NotFoundError):
            await ArtifactService.get_content(
                self.session,
                self.principal,
                self.system.id,
                uploaded.id,
                self.storage,
            )

    async def test_active_read_only_roles_can_read_and_download(self) -> None:
        uploaded = await self._upload(content=b"reviewable")
        reviewer = await self._system_member_principal(RoleKey.REVIEWER)

        page = await ArtifactService.list_visible(
            self.session,
            reviewer,
            self.system.id,
            limit=10,
            offset=0,
        )
        detail = await ArtifactService.get_visible(
            self.session,
            reviewer,
            self.system.id,
            uploaded.id,
        )
        download = await ArtifactService.get_content(
            self.session,
            reviewer,
            self.system.id,
            uploaded.id,
            self.storage,
        )

        self.assertEqual(page.total, 1)
        self.assertEqual(detail.id, uploaded.id)
        self.assertEqual(
            b"".join([chunk async for chunk in download.content]),
            b"reviewable",
        )

    async def _create_system(self):
        return await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.DATA_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )

    async def _upload(
        self,
        *,
        system_id: UUID | None = None,
        filename: str = "requirements.pdf",
        content: bytes = b"requirements",
    ):
        return await ArtifactService.upload(
            self.session,
            self.principal,
            system_id or self.system.id,
            UploadFile(
                BytesIO(content),
                filename=filename,
                headers=Headers({"content-type": "application/pdf"}),
            ),
            "business_requirements",
            None,
            ArtifactClassification.INTERNAL,
            uuid4(),
            self.storage,
        )

    async def _system_member_principal(self, role: RoleKey) -> CurrentPrincipal:
        suffix = uuid4().hex
        user = User(
            tenant_id=f"tenant-{suffix}",
            object_id=f"object-{suffix}",
            email=f"member-{suffix}@metlife.com",
            status=UserStatus.ACTIVE,
        )
        self.session.add(user)
        await self.session.flush()
        self.session.add(
            AccessAssignment(
                user_id=user.id,
                workspace_id=None,
                system_id=self.system.id,
                role_key=role,
                is_primary=False,
                status=AssignmentStatus.ACTIVE,
                assigned_by_id=self.principal.user_id,
            )
        )
        await self.session.commit()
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


class ArtifactReadRouteTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"system-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[
                    SystemOwnerInput(
                        user_id=self.principal.user_id,
                        role_key=RoleKey.DATA_OWNER,
                        is_primary=True,
                    )
                ],
            ),
            uuid4(),
        )
        self.temporary_directory = TemporaryDirectory()
        self.storage = LocalArtifactStorage(
            ArtifactStorageConfig(
                _env_file=None,
                ARTIFACT_STORAGE_ROOT=Path(self.temporary_directory.name),
                MAX_ARTIFACT_SIZE_BYTES=1024,
                ARTIFACT_STREAM_CHUNK_BYTES=4,
            )
        )
        self.uploaded = await ArtifactService.upload(
            self.session,
            self.principal,
            self.system.id,
            UploadFile(
                BytesIO(b"route download content"),
                filename="Business Requirements.pdf",
                headers=Headers({"content-type": "application/pdf"}),
            ),
            "business_requirements",
            None,
            ArtifactClassification.INTERNAL,
            uuid4(),
            self.storage,
        )
        self.app = self._application()

    async def asyncTearDown(self) -> None:
        self.temporary_directory.cleanup()
        await self.close_foundation_database()

    async def test_delete_unused_document_hides_it_and_retains_its_audit(self):
        path = f"/api/v1/systems/{self.system.id}/artifacts"
        target = f"{path}/{self.uploaded.id}"
        async with AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://test"
        ) as client:
            response = await client.delete(target)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                response.json()["data"],
                {
                    "artifact_id": str(self.uploaded.id),
                    "context_refresh_run_id": None,
                },
            )
            self.assertEqual((await client.get(path)).json()["data"]["total"], 0)
            for suffix in ("", "/preview", "/content"):
                self.assertEqual((await client.get(target + suffix)).status_code, 404)
            self.assertEqual((await client.delete(target)).status_code, 404)
        events = await self.session.scalars(
            select(AuditEvent).where(
                AuditEvent.subject_id == self.uploaded.id,
                AuditEvent.event_type == "artifact.removed",
            )
        )
        self.assertEqual(events.one().user_id, self.principal.user_id)

    async def test_list_route_returns_paginated_standard_contract(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                f"/api/v1/systems/{self.system.id}/artifacts",
                params={"limit": 5, "offset": 0},
            )

        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["success"], True)
        self.assertEqual(body["data"]["total"], 1)
        self.assertEqual(body["data"]["items"][0]["id"], str(self.uploaded.id))
        self.assertNotIn("object_key", response.text)
        self.assertNotIn(self.temporary_directory.name, response.text)

    async def test_detail_route_returns_standard_contract(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                f"/api/v1/systems/{self.system.id}/artifacts/{self.uploaded.id}"
            )

        body = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["message"], "Artifact loaded.")
        self.assertEqual(body["data"]["id"], str(self.uploaded.id))

    async def test_content_route_streams_bytes_and_safe_filename(self) -> None:
        async with AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                f"/api/v1/systems/{self.system.id}/artifacts/{self.uploaded.id}/content"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"route download content")
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(
            response.headers["content-disposition"],
            "attachment; filename*=UTF-8''Business%20Requirements.pdf",
        )

    async def test_content_route_returns_not_found_before_streaming(self) -> None:
        artifact_object = await self.session.get(
            ArtifactObject,
            self.uploaded.current_object.id,
        )
        assert artifact_object is not None
        await self.storage.delete(artifact_object.object_key)

        async with AsyncClient(
            transport=ASGITransport(app=self.app),
            base_url="http://test",
        ) as client:
            response = await client.get(
                f"/api/v1/systems/{self.system.id}/artifacts/{self.uploaded.id}/content"
            )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.json()["message"],
            "The stored artifact was not found.",
        )

    def _application(self) -> FastAPI:
        from core.v1.api.source.artifact_api import router
        from core.v1.services.auth import get_current_principal
        from fastapi_application import domain_error_handler
        from utils.v1.errors import DomainError

        app = FastAPI()
        app.add_exception_handler(DomainError, domain_error_handler)
        app.include_router(router, prefix="/api/v1/systems")
        app.dependency_overrides[get_db] = self.database_override
        app.dependency_overrides[get_current_principal] = lambda: self.principal
        app.dependency_overrides[get_artifact_storage] = lambda: self.storage
        return app
