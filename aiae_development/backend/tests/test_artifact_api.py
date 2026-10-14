import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import UUID, uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from starlette.datastructures import Headers, UploadFile

from config.v1.artifact_storage_config import ArtifactStorageConfig
from config.v1.database import get_db
from core.v1.services.foundation_seed_service import FoundationSeedService
from core.v1.services.source.artifact_service import ArtifactService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from core.v1.storage.dependencies import get_artifact_storage
from core.v1.storage.local_artifact_storage import LocalArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    AccessAssignment,
    Artifact,
    ArtifactObject,
    AuditEvent,
    User,
)
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    RoleKey,
    UserStatus,
)
from utils.v1.errors import AuthorizationError, BadRequestError, NotFoundError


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
                LOCAL_ARTIFACT_STORAGE_ROOT=self.storage_root,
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
        self.assertEqual(artifact.scan_status, ArtifactScanStatus.NOT_SCANNED)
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
        self.assertEqual(
            (self.storage_root / artifact_object.object_key).read_bytes(),
            content,
        )

    async def test_upload_defaults_to_working_version_and_internal_classification(
        self,
    ) -> None:
        response = await self._upload()

        self.assertEqual(
            response.introduced_in_version_id,
            self.system.working_version_id,
        )
        self.assertEqual(response.classification, ArtifactClassification.INTERNAL)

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

    async def test_upload_rejects_version_from_another_system(self) -> None:
        other_system = await self._create_system()

        with self.assertRaisesRegex(BadRequestError, "version"):
            await self._upload(system_version_id=other_system.working_version_id)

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
        before = await self.session.scalar(select(func.count(Artifact.id)))

        with (
            patch.object(
                self.session,
                "commit",
                new=AsyncMock(
                    side_effect=ForcedArtifactCommitFailure("commit failed")
                ),
            ),
            self.assertRaises(ForcedArtifactCommitFailure),
        ):
            await self._upload()

        after = await self.session.scalar(select(func.count(Artifact.id)))
        self.assertEqual(after, before)
        self.assertEqual(self._stored_files(), [])

    async def _create_system(self):
        return await SystemService.create(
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
        )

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
                owners=[],
            ),
            uuid4(),
        )
        self.temporary_directory = TemporaryDirectory()
        self.storage = LocalArtifactStorage(
            ArtifactStorageConfig(
                _env_file=None,
                LOCAL_ARTIFACT_STORAGE_ROOT=Path(
                    self.temporary_directory.name
                ),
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
