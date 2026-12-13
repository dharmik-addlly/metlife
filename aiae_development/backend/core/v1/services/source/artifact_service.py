"""Governed source-artifact operations.

The service validates upload authority, category, version, filename and optional origin
message before storing a source artifact. Reads enforce system visibility and return
only the latest immutable object allowed to the caller.
"""

import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import PurePath
from uuid import UUID, uuid4

from fastapi import UploadFile
from sqlalchemy import and_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import ScalarSelect
from starlette.concurrency import run_in_threadpool

from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    extract_source,
)
from core.v1.services.lifecycle.evidence_queries import artifact_for_stored_object
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.source import (
    ArtifactObjectResponse,
    ArtifactResponse,
    SourceCategoryResponse,
)
from model.database.v1 import (
    AccessAssignment,
    Approval,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Message,
    SourceCategory,
    System,
    SystemVersion,
)
from utils.v1.constant import (
    DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
    EVENT_ARTIFACT_SCAN_PASSED,
    EVENT_ARTIFACT_UPLOADED,
)
from utils.v1.enum import (
    ApprovalStatus,
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    AssignmentStatus,
    ConversationStatus,
    MessageSenderType,
    RoleKey,
    SystemStatus,
)
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    NotFoundError,
)
from utils.v1.guardrails import (
    DocumentGuardrail,
    DocumentRejectedError,
    get_document_guardrail,
)
from utils.v1.project_access import project_open_condition
from utils.v1.section_access import can_edit_section

_UPLOAD_ROLES = {
    RoleKey.BUSINESS_OWNER,
    RoleKey.DATA_OWNER,
    RoleKey.TECHNICAL_OWNER,
    RoleKey.QA_LEAD,
}
logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ArtifactDownload:
    """Define the data and behavior for artifact download."""

    content: AsyncIterator[bytes]
    content_type: str
    filename: str


class ArtifactService:
    """Coordinate artifact business operations."""

    @staticmethod
    async def upload(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        file: UploadFile,
        source_category_key: str,
        system_version_id: UUID | None,
        classification: ArtifactClassification,
        correlation_id: UUID,
        storage: ArtifactStorage,
        *,
        origin_message_id: UUID | None = None,
        document_guardrail: DocumentGuardrail | None = None,
    ) -> ArtifactResponse:
        """Validate and store the uploaded artifact."""
        stored_object = None
        response = None
        try:
            system, roles = await ArtifactService._upload_scope(
                session,
                principal,
                system_id,
            )
            if not can_edit_section(
                system, principal.user_id, roles, "context_package"
            ):
                raise AuthorizationError(
                    "Only an assigned Context reviewer may upload project documents."
                )

            category, version = await ArtifactService._category_and_version(
                session,
                system,
                source_category_key,
                system_version_id,
            )
            await ArtifactService._validate_origin_message(
                session,
                system.id,
                version.id,
                origin_message_id,
            )
            original_filename, safe_filename, extension = (
                ArtifactService._validate_filename(file, category)
            )
            guardrail = document_guardrail or get_document_guardrail()
            content_type = file.content_type or "application/octet-stream"
            data = await file.read(guardrail.max_bytes + 1)
            await file.seek(0)
            try:
                guardrail_result = await guardrail.inspect(
                    filename=safe_filename,
                    content_type=content_type,
                    data=data,
                )
            except DocumentRejectedError as error:
                raise BadRequestError(error.finding.message) from error
            artifact_id = uuid4()
            object_id = uuid4()
            object_key = f"{system.id}/{artifact_id}/{object_id}/{safe_filename}"
            stored_object = await storage.save(
                object_key=object_key,
                content=file,
                content_type=content_type,
            )
            await SystemVersionLockService.lock_exact(
                session,
                system.id,
                version.id,
            )
            await ArtifactService._validate_origin_message(
                session,
                system.id,
                version.id,
                origin_message_id,
                lock_conversation=True,
            )

            artifact = Artifact(
                id=artifact_id,
                system_id=system.id,
                introduced_in_version_id=version.id,
                origin_message_id=origin_message_id,
                source_category_id=category.id,
                created_by_id=principal.user_id,
                kind="source_document",
                ingestion_method="upload",
                original_filename=original_filename,
                media_type=content_type,
                file_extension=extension,
                scan_status=ArtifactScanStatus.CLEAN,
                extraction_status=ArtifactExtractionStatus.PENDING,
                artifact_revision=1,
                classification=classification,
            )
            artifact_object = ArtifactObject(
                id=object_id,
                artifact_id=artifact_id,
                container_name=stored_object.container_name,
                object_key=stored_object.object_key,
                blob_version_id=stored_object.blob_version_id,
                checksum_sha256=stored_object.checksum_sha256,
                content_type=stored_object.content_type,
                size_bytes=stored_object.size_bytes,
                storage_status=ArtifactStorageStatus.AVAILABLE,
            )
            audit = AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system.id,
                user_id=principal.user_id,
                event_type=EVENT_ARTIFACT_UPLOADED,
                subject_type="artifact",
                subject_id=artifact_id,
                correlation_id=correlation_id,
            )
            scan_audit = AuditEvent(
                workspace_id=principal.workspace_id,
                system_id=system.id,
                user_id=principal.user_id,
                event_type=EVENT_ARTIFACT_SCAN_PASSED,
                subject_type="artifact",
                subject_id=artifact_id,
                correlation_id=correlation_id,
            )
            logger.info(
                "Document guardrail passed for artifact %s using %s.",
                artifact_id,
                guardrail_result.guardrail,
            )
            session.add_all([artifact, artifact_object, audit, scan_audit])
            await session.flush()
            refresh_run_id = None
            await session.refresh(system, with_for_update=True)
            if version.id == system.working_version_id:
                active_context = await session.scalar(
                    select(Approval.id)
                    .where(
                        Approval.system_id == system_id,
                        Approval.system_version_id == version.id,
                        Approval.gate_key == "context",
                        Approval.status == ApprovalStatus.APPROVED,
                        Approval.invalidated_at.is_(None),
                        Approval.superseded_by_id.is_(None),
                    )
                    .limit(1)
                )
                if active_context is not None:
                    from core.v1.services.agents.jobs.service import AgentRunService
                    from model.api.v1.context import RefreshContextAction

                    refresh_run = await AgentRunService.submit(
                        session,
                        principal,
                        system_id,
                        RefreshContextAction(
                            action="refresh_context", source_artifact_id=artifact.id
                        ),
                        correlation_id,
                        idempotency_key=f"context-upload-{artifact.id}",
                        commit=False,
                    )
                    refresh_run_id = refresh_run.id
            response = ArtifactService._response(
                artifact,
                category,
                artifact_object,
            ).model_copy(update={"context_refresh_run_id": refresh_run_id})
            await session.commit()
            return response
        except BaseException as error:
            rolled_back = False
            try:
                await session.rollback()
                rolled_back = True
            except Exception:
                logger.exception("Artifact transaction rollback failed.")
            if stored_object is not None:
                if response is not None:
                    if not rolled_back:
                        raise
                    try:
                        owner = await artifact_for_stored_object(session, stored_object)
                    except Exception:
                        logger.exception(
                            "Could not verify the upload commit; retaining its bytes."
                        )
                        raise error from None
                    if owner is not None:
                        if owner == response.id and isinstance(error, Exception):
                            return response
                        raise
                try:
                    await storage.delete(stored_object.object_key)
                except Exception:
                    logger.exception(
                        "Artifact object cleanup failed: %s",
                        stored_object.object_key,
                    )
            raise
        finally:
            await file.close()

    @staticmethod
    async def list_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> Page[ArtifactResponse]:
        """Return the visible visible collection."""
        visibility = ArtifactService._visibility_condition(principal)
        common_conditions = (
            Artifact.system_id == system_id,
            Artifact.kind == "source_document",
            Artifact.source_category_id.is_not(None),
            System.workspace_id == principal.workspace_id,
            System.status != SystemStatus.DELETED,
            visibility,
            project_open_condition(principal),
            exists(
                select(ArtifactObject.id)
                .where(ArtifactObject.artifact_id == Artifact.id)
                .correlate(Artifact)
            ),
        )
        total = int(
            await session.scalar(
                select(func.count(Artifact.id))
                .join(System, System.id == Artifact.system_id)
                .where(*common_conditions)
            )
            or 0
        )
        latest_object_id = ArtifactService._latest_object_id()
        statement = (
            select(Artifact, SourceCategory, ArtifactObject)
            .join(System, System.id == Artifact.system_id)
            .join(SourceCategory, SourceCategory.id == Artifact.source_category_id)
            .join(ArtifactObject, ArtifactObject.id == latest_object_id)
            .where(*common_conditions)
            .order_by(Artifact.uploaded_at.desc(), Artifact.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await session.execute(statement)).all()
        return Page(
            items=[ArtifactService._response(*row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    @staticmethod
    async def get_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
    ) -> ArtifactResponse:
        """Return visible."""
        row = await ArtifactService._visible_artifact_row(
            session,
            principal,
            system_id,
            artifact_id,
        )
        if row is None:
            raise NotFoundError("Artifact not found.")
        return ArtifactService._response(*row)

    @staticmethod
    async def get_content(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
    ) -> ArtifactDownload:
        """Return content."""
        row = await ArtifactService._visible_artifact_row(
            session,
            principal,
            system_id,
            artifact_id,
        )
        if row is None:
            raise NotFoundError("Artifact not found.")
        artifact, _category, artifact_object = row
        return ArtifactService._download(storage, artifact, artifact_object)

    @staticmethod
    async def preview_text(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
    ) -> str:
        """Extract bounded, inert text from an authorized source document."""
        row = await ArtifactService._visible_artifact_row(
            session, principal, system_id, artifact_id
        )
        if row is None:
            raise NotFoundError("Artifact not found.")
        artifact, _category, artifact_object = row
        if artifact.kind != "source_document":
            raise BadRequestError("Open this output from its project stage.")
        if artifact.scan_status != ArtifactScanStatus.CLEAN:
            raise BadRequestError(
                "A preview is available once the file passes its document check."
            )
        download = ArtifactService._download(storage, artifact, artifact_object)
        data = bytearray()
        async for chunk in download.content:
            if len(data) + len(chunk) > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
                raise BadRequestError(
                    "This file is too large to preview. "
                    "Download the original to open it."
                )
            data.extend(chunk)
        try:
            preview = await run_in_threadpool(
                extract_source,
                download.filename,
                bytes(data),
                max_output_characters=40000,
                extract_pdf_text=True,
            )
        except SourceExtractionError as error:
            raise BadRequestError(
                "A text preview is unavailable. Download the original to open it."
            ) from error
        return preview if isinstance(preview, str) else ""

    @staticmethod
    def _download(
        storage: ArtifactStorage, artifact: Artifact, artifact_object: ArtifactObject
    ) -> ArtifactDownload:
        """Stream the available object from an already authorized artifact row."""
        if artifact_object.storage_status != ArtifactStorageStatus.AVAILABLE:
            raise NotFoundError("Artifact content not found.")
        return ArtifactDownload(
            content=storage.stream(artifact_object.object_key),
            content_type=artifact_object.content_type,
            filename=artifact.original_filename or f"artifact-{artifact.id}",
        )

    @staticmethod
    async def _visible_artifact_row(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
    ) -> tuple[Artifact, SourceCategory | None, ArtifactObject] | None:
        """Load and return the visible artifact row."""
        statement = (
            select(Artifact, SourceCategory, ArtifactObject)
            .join(System, System.id == Artifact.system_id)
            .outerjoin(
                SourceCategory,
                SourceCategory.id == Artifact.source_category_id,
            )
            .join(
                ArtifactObject,
                ArtifactObject.id == ArtifactService._latest_object_id(),
            )
            .where(
                Artifact.id == artifact_id,
                Artifact.system_id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
                ArtifactService._visibility_condition(principal),
                project_open_condition(principal),
            )
        )
        return (await session.execute(statement)).one_or_none()

    @staticmethod
    def _latest_object_id() -> ScalarSelect[UUID]:
        """Load and return the latest object id."""
        return (
            select(ArtifactObject.id)
            .where(ArtifactObject.artifact_id == Artifact.id)
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
            .correlate(Artifact)
            .scalar_subquery()
        )

    @staticmethod
    def _visibility_condition(
        principal: CurrentPrincipal,
    ) -> ColumnElement[bool]:
        """Build the access filter for condition."""
        if principal.is_workspace_admin:
            return System.workspace_id == principal.workspace_id
        return exists(
            select(AccessAssignment.id).where(
                AccessAssignment.system_id == System.id,
                AccessAssignment.user_id == principal.user_id,
                AccessAssignment.status == AssignmentStatus.ACTIVE,
            )
        )

    @staticmethod
    async def _upload_scope(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
    ) -> tuple[System, set[RoleKey]]:
        """Validate and store the uploaded scope."""
        statement = (
            select(System, AccessAssignment.role_key)
            .outerjoin(
                AccessAssignment,
                and_(
                    AccessAssignment.system_id == System.id,
                    AccessAssignment.user_id == principal.user_id,
                    AccessAssignment.status == AssignmentStatus.ACTIVE,
                ),
            )
            .where(
                System.id == system_id,
                System.workspace_id == principal.workspace_id,
                System.status != SystemStatus.DELETED,
            )
        )
        rows = (await session.execute(statement)).all()
        roles = {RoleKey(role) for _, role in rows if role is not None}
        if not rows or (not principal.is_workspace_admin and not roles):
            raise NotFoundError("System not found.")
        return rows[0][0], roles

    @staticmethod
    async def _category_and_version(
        session: AsyncSession,
        system: System,
        source_category_key: str,
        system_version_id: UUID | None,
    ) -> tuple[SourceCategory, SystemVersion]:
        """Validate and return the category and version for and version."""
        target_version_id = system_version_id or system.working_version_id
        statement = (
            select(SourceCategory, SystemVersion)
            .outerjoin(
                SystemVersion,
                and_(
                    SystemVersion.id == target_version_id,
                    SystemVersion.system_id == system.id,
                ),
            )
            .where(
                SourceCategory.category_key == source_category_key,
                SourceCategory.active.is_(True),
            )
        )
        row = (await session.execute(statement)).one_or_none()
        if row is None:
            raise BadRequestError("Select an active source category.")
        category, version = row
        if version is None:
            raise BadRequestError("Select a version that belongs to this system.")
        return category, version

    @staticmethod
    async def _validate_origin_message(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        origin_message_id: UUID | None,
        *,
        lock_conversation: bool = False,
    ) -> None:
        """Validate origin message and raise a clear error when it is invalid."""
        if origin_message_id is None:
            return
        statement = (
            select(Message.id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Message.id == origin_message_id,
                Message.sender_type == MessageSenderType.USER,
                Message.sender_id.is_not(None),
                Conversation.system_id == system_id,
                Conversation.system_version_id == version_id,
                Conversation.status == ConversationStatus.OPEN,
            )
        )
        if lock_conversation:
            statement = statement.with_for_update(of=Conversation)
        message_id = await session.scalar(statement)
        if message_id is None:
            raise NotFoundError("Attachment message not found.")

    @staticmethod
    def _validate_filename(
        file: UploadFile,
        category: SourceCategory,
    ) -> tuple[str, str, str]:
        """Validate filename and raise a clear error when it is invalid."""
        if not file.filename:
            raise BadRequestError("The uploaded file must have a filename.")
        original_filename = file.filename
        basename = PurePath(original_filename.replace("\\", "/")).name
        extension = PurePath(basename).suffix.lower()
        if not extension or extension not in category.allowed_extensions:
            allowed = ", ".join(category.allowed_extensions)
            raise BadRequestError(
                f"The file extension is not allowed for this category: {allowed}."
            )
        safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", basename).lstrip(".")
        if not safe_filename:
            safe_filename = f"source{extension}"
        return original_filename, safe_filename, extension

    @staticmethod
    def _response(
        artifact: Artifact,
        category: SourceCategory | None,
        artifact_object: ArtifactObject,
    ) -> ArtifactResponse:
        """Build the API response for artifact."""
        return ArtifactResponse(
            id=artifact.id,
            system_id=artifact.system_id,
            introduced_in_version_id=artifact.introduced_in_version_id,
            source_category=(
                SourceCategoryResponse.model_validate(category) if category else None
            ),
            created_by_id=artifact.created_by_id,
            kind=artifact.kind,
            ingestion_method=artifact.ingestion_method,
            original_filename=artifact.original_filename,
            media_type=artifact.media_type,
            file_extension=artifact.file_extension,
            scan_status=artifact.scan_status,
            extraction_status=artifact.extraction_status,
            artifact_revision=artifact.artifact_revision,
            classification=artifact.classification,
            uploaded_at=artifact.uploaded_at,
            current_object=ArtifactObjectResponse.model_validate(artifact_object),
        )
