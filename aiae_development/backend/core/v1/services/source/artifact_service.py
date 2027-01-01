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
from sqlalchemy import String, and_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.sql.selectable import ScalarSelect
from starlette.concurrency import run_in_threadpool

from core.v1.services.context.source_extractors import SourceExtractionError
from core.v1.services.lifecycle.evidence_queries import (
    artifact_for_stored_object,
    retired_source,
    superseded_source,
)
from core.v1.services.source.preview import extract_preview
from core.v1.services.system.version_lock_service import SystemVersionLockService
from core.v1.storage.artifact_storage import ArtifactStorage, StoredArtifactObject
from model.api.v1 import Page
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.source import (
    ArtifactObjectResponse,
    ArtifactPreview,
    ArtifactResponse,
    DocumentRemovalResponse,
    SourceCategoryResponse,
)
from model.database.v1 import (
    AccessAssignment,
    AgentRun,
    Approval,
    ApprovalInput,
    Artifact,
    ArtifactObject,
    AuditEvent,
    Conversation,
    Execution,
    Message,
    SourceCategory,
    System,
    SystemVersion,
)
from utils.v1.async_cleanup import finish_before_cancel
from utils.v1.constant import (
    DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
    EVENT_ARTIFACT_REMOVAL_REQUESTED,
    EVENT_ARTIFACT_REMOVED,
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
    LifecycleStage,
    MessageSenderType,
    SystemStatus,
)
from utils.v1.errors import (
    AuthorizationError,
    BadRequestError,
    ConflictError,
    NotFoundError,
)
from utils.v1.guardrails import (
    DocumentGuardrail,
    DocumentRejectedError,
    get_document_guardrail,
)
from utils.v1.project_access import project_open_condition
from utils.v1.section_access import can_edit_section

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
        classification: ArtifactClassification | None,
        correlation_id: UUID,
        storage: ArtifactStorage,
        *,
        origin_message_id: UUID | None = None,
        replaces_artifact_id: UUID | None = None,
        document_guardrail: DocumentGuardrail | None = None,
    ) -> ArtifactResponse:
        """Validate and store the uploaded artifact."""
        stored_object = None
        response = None
        try:
            system = await ArtifactService._upload_scope(session, principal, system_id)
            category, version = await ArtifactService._category_and_version(
                session,
                system,
                source_category_key,
                system_version_id,
            )
            active_run = await session.scalar(
                select(AgentRun.id)
                .where(
                    AgentRun.system_id == system.id,
                    AgentRun.system_version_id == version.id,
                    AgentRun.status.in_(("queued", "running")),
                    AgentRun.action != "chat",
                )
                .limit(1)
            )
            if active_run:
                raise ConflictError(
                    "Wait for the current update to finish before uploading a document."
                )
            if classification is None:
                if replaces_artifact_id is None:
                    classification = ArtifactClassification.INTERNAL
                else:
                    previous_class = await session.scalar(
                        select(Artifact.classification).where(
                            Artifact.id == replaces_artifact_id,
                            Artifact.system_id == system.id,
                            Artifact.introduced_in_version_id == version.id,
                            Artifact.kind == "source_document",
                        )
                    )
                    if previous_class is None:
                        raise NotFoundError("The source to replace is unavailable.")
                    classification = ArtifactClassification(previous_class)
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
            # Guardrail inspection and object storage may outlive the original
            # selection. Lock version, project and then the attachment thread.
            system = await ArtifactService._upload_scope(
                session, principal, system_id, lock=True
            )
            if system_version_id is None and version.id != system.working_version_id:
                raise ConflictError("The working version changed. Reopen the project.")
            category = await session.scalar(
                select(SourceCategory)
                .where(
                    SourceCategory.id == category.id,
                    SourceCategory.category_key == source_category_key,
                    SourceCategory.active.is_(True),
                )
                .with_for_update(read=True)
                .execution_options(populate_existing=True)
            )
            if category is None or extension not in category.allowed_extensions:
                raise BadRequestError("The upload category changed. Select it again.")
            await ArtifactService._validate_origin_message(
                session,
                system.id,
                version.id,
                origin_message_id,
                lock_conversation=True,
            )
            active_run = await session.scalar(
                select(AgentRun.id)
                .where(
                    AgentRun.system_id == system.id,
                    AgentRun.system_version_id == version.id,
                    AgentRun.status.in_(("queued", "running")),
                    AgentRun.action != "chat",
                )
                .limit(1)
            )
            if active_run:
                raise ConflictError(
                    "Wait for the current update to finish before uploading a document."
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
            active_context = None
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

                    refresh_action = RefreshContextAction(
                        action="refresh_context",
                        source_artifact_id=artifact.id,
                        replaces_artifact_id=replaces_artifact_id,
                    )
                    if replaces_artifact_id is not None:
                        from core.v1.services.context.refresh import prepare_refresh

                        await prepare_refresh(
                            session, principal, system_id, refresh_action
                        )
                    refresh_run = await AgentRunService.submit(
                        session,
                        principal,
                        system_id,
                        refresh_action,
                        correlation_id,
                        idempotency_key=f"context-upload-{artifact.id}",
                        commit=False,
                    )
                    refresh_run_id = refresh_run.id
            if replaces_artifact_id is not None and active_context is None:
                raise BadRequestError(
                    "Replace a source after its Context Package is approved."
                )
            response = ArtifactService._response(
                artifact,
                category,
                artifact_object,
            ).model_copy(update={"context_refresh_run_id": refresh_run_id})
            await session.commit()
            return response
        except BaseException as error:
            owner = await finish_before_cancel(
                ArtifactService._reconcile_upload(
                    session,
                    storage,
                    stored_object,
                    commit_attempted=response is not None,
                )
            )
            if (
                response is not None
                and owner == response.id
                and isinstance(error, Exception)
            ):
                return response
            raise
        finally:
            await file.close()

    @staticmethod
    async def _reconcile_upload(
        session: AsyncSession,
        storage: ArtifactStorage,
        stored_object: StoredArtifactObject | None,
        *,
        commit_attempted: bool,
    ) -> UUID | None:
        """Discard unowned bytes only after resolving an interrupted commit."""
        try:
            await session.rollback()
        except Exception:
            logger.exception("Artifact transaction rollback failed.")
            if commit_attempted:
                return None
        if stored_object is None:
            return None
        if commit_attempted:
            try:
                owner = await artifact_for_stored_object(session, stored_object)
            except Exception:
                logger.exception(
                    "Could not verify the upload commit; retaining its bytes."
                )
                return None
            if owner is not None:
                return owner
        try:
            await storage.delete(stored_object.object_key)
        except Exception:
            logger.exception(
                "Artifact object cleanup failed: %s", stored_object.object_key
            )
        return None

    @staticmethod
    async def remove(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        correlation_id: UUID,
    ) -> DocumentRemovalResponse:
        """Retire unused documents or request removal of approved evidence."""
        try:
            system = await ArtifactService._upload_scope(session, principal, system_id)
            version_id = system.working_version_id
            await SystemVersionLockService.lock_exact(session, system_id, version_id)
            system = await ArtifactService._upload_scope(
                session, principal, system_id, lock=True
            )
            if (
                system.working_version_id != version_id
                or system.status != SystemStatus.ACTIVE
            ):
                raise ConflictError(
                    "The project changed. Reopen it before removing a file."
                )
            artifact = await session.scalar(
                select(Artifact)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.id == artifact_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "source_document",
                    Artifact.ingestion_method == "upload",
                    ~superseded_source(),
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if artifact is None:
                raise NotFoundError(
                    "Document not found in the current project version."
                )
            if artifact.origin_message_id is not None:
                raise ConflictError("This document is attached to a conversation.")
            if await session.scalar(
                select(Artifact.id).where(
                    Artifact.id == artifact.id, ArtifactService._removal_pending()
                )
            ):
                raise ConflictError("This document already has a pending removal.")
            run_id = await ArtifactService._remove_source(
                session, principal, system, artifact, correlation_id
            )
            session.add(
                AuditEvent(
                    workspace_id=principal.workspace_id,
                    system_id=system_id,
                    user_id=principal.user_id,
                    event_type=(
                        EVENT_ARTIFACT_REMOVAL_REQUESTED
                        if run_id
                        else EVENT_ARTIFACT_REMOVED
                    ),
                    subject_type="artifact",
                    subject_id=artifact_id,
                    correlation_id=correlation_id,
                )
            )
            await session.commit()
            return DocumentRemovalResponse(
                artifact_id=artifact_id, context_refresh_run_id=run_id
            )
        except BaseException:
            await session.rollback()
            raise

    @staticmethod
    async def _remove_source(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system: System,
        artifact: Artifact,
        correlation_id: UUID,
    ) -> UUID | None:
        """Preserve governed objects and freeze evidence before drafting."""
        active_run = await session.scalar(
            select(AgentRun.id)
            .where(
                AgentRun.system_id == system.id,
                AgentRun.system_version_id == system.working_version_id,
                AgentRun.status.in_(("queued", "running")),
                AgentRun.action != "chat",
            )
            .limit(1)
        )
        if active_run:
            raise ConflictError(
                "Wait for the current update to finish before removing a document."
            )
        if system.current_stage not in {LifecycleStage.INTAKE, LifecycleStage.CONTEXT}:
            from core.v1.services.agents.jobs.service import AgentRunService
            from core.v1.services.context.refresh import prepare_refresh
            from model.api.v1.context import RefreshContextAction

            request = RefreshContextAction(
                action="refresh_context", removes_artifact_id=artifact.id
            )
            refresh = await prepare_refresh(
                session, principal, system.id, request, allow_unused_removal=True
            )
            if not refresh.unchanged:
                run = await AgentRunService.submit(
                    session, principal, system.id, request, correlation_id, commit=False
                )
                return run.id
            pinned = await session.scalar(
                select(ApprovalInput.id)
                .join(Approval, Approval.id == ApprovalInput.approval_id)
                .where(
                    ApprovalInput.artifact_id == artifact.id,
                    Approval.invalidated_at.is_(None),
                    Approval.superseded_by_id.is_(None),
                    Approval.status.in_(
                        (ApprovalStatus.PENDING, ApprovalStatus.APPROVED)
                    ),
                )
                .limit(1)
            )
            if pinned:
                raise ConflictError(
                    "This document is still in use by an active review."
                )
            artifact.kind = "removed_source_document"
            return None
        used = await session.scalar(
            select(Execution.id)
            .where(
                Execution.system_id == system.id,
                Execution.system_version_id == system.working_version_id,
                Execution.run_type.in_(("context_clarification", "context_package")),
                Execution.status.in_(("running", "succeeded")),
                Execution.started_at >= artifact.uploaded_at,
                Execution.source_selection_text.is_(None)
                | Execution.source_selection_text.contains(str(artifact.id)),
            )
            .limit(1)
        )
        if used:
            raise ConflictError(
                "Finish the current Context review before removing this document."
            )
        artifact.kind = "removed_source_document"
        return None

    @staticmethod
    def _removal_pending() -> ColumnElement[bool]:
        """Include queued removals and pending reviews in the list query."""
        queued = exists(
            select(AgentRun.id)
            .where(
                AgentRun.system_id == Artifact.system_id,
                AgentRun.system_version_id == Artifact.introduced_in_version_id,
                AgentRun.status.in_(("queued", "running")),
                AgentRun.action == "refresh_context",
                AgentRun.request_payload["removes_artifact_id"].as_string()
                == Artifact.id.cast(String),
            )
            .correlate(Artifact)
        )
        return queued | retired_source(
            ("context_removed_source",), ApprovalStatus.PENDING
        )

    @staticmethod
    async def list_visible(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> Page[ArtifactResponse]:
        """Return the visible source collection."""
        visibility = ArtifactService._visibility_condition(principal)
        common_conditions = (
            Artifact.system_id == system_id,
            Artifact.kind == "source_document",
            Artifact.source_category_id.is_not(None),
            ~retired_source(("context_removed_source",), ApprovalStatus.APPROVED),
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
            select(
                Artifact,
                SourceCategory,
                ArtifactObject,
                superseded_source(),
                ArtifactService._removal_pending(),
            )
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
        artifact, _category, artifact_object, *_ = row
        return ArtifactService._download(storage, artifact, artifact_object)

    @staticmethod
    async def preview_text(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
    ) -> str:
        """Return the text representation for existing service callers."""
        preview = await ArtifactService.preview(
            session, principal, system_id, artifact_id, storage
        )
        return preview.text

    @staticmethod
    async def preview(
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
    ) -> ArtifactPreview:
        """Extract inert text and optional tables from an authorized document."""
        row = await ArtifactService._visible_artifact_row(
            session, principal, system_id, artifact_id
        )
        if row is None:
            raise NotFoundError("Artifact not found.")
        artifact, _category, artifact_object, *_ = row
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
            return await run_in_threadpool(
                extract_preview, download.filename, bytes(data)
            )
        except SourceExtractionError as error:
            raise BadRequestError(
                "A text preview is unavailable. Download the original to open it."
            ) from error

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
    ) -> tuple[Artifact, SourceCategory | None, ArtifactObject, bool, bool] | None:
        """Load and return the visible artifact row."""
        statement = (
            select(
                Artifact,
                SourceCategory,
                ArtifactObject,
                superseded_source(),
                ArtifactService._removal_pending(),
            )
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
                Artifact.kind != "removed_source_document",
                ~retired_source(("context_removed_source",), ApprovalStatus.APPROVED),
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
        *,
        lock: bool = False,
    ) -> System:
        """Recheck project and reviewer authority before publishing an upload."""
        project = select(System).where(
            System.id == system_id,
            System.workspace_id == principal.workspace_id,
            System.status != SystemStatus.DELETED,
        )
        assignments = select(AccessAssignment.role_key).where(
            AccessAssignment.system_id == system_id,
            AccessAssignment.user_id == principal.user_id,
            AccessAssignment.status == AssignmentStatus.ACTIVE,
        )
        if lock:
            project = project.with_for_update()
            # Read roles after acquiring the project lock. A joined read can
            # retain the pre-wait assignment snapshot during a reassignment.
            assignments = assignments.with_for_update(read=True)
        system = await session.scalar(project.execution_options(populate_existing=True))
        if system is None:
            raise NotFoundError("System not found.")
        roles = set(await session.scalars(assignments))
        if not principal.is_workspace_admin and not roles:
            raise NotFoundError("System not found.")
        if not can_edit_section(system, principal.user_id, roles, "context_package"):
            raise AuthorizationError(
                "Only an assigned Context reviewer may manage project documents."
            )
        return system

    @staticmethod
    async def _category_and_version(
        session: AsyncSession,
        system: System,
        source_category_key: str,
        system_version_id: UUID | None,
    ) -> tuple[SourceCategory, SystemVersion]:
        """Resolve the active category and the selected project version."""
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
        superseded: bool = False,
        removal_pending: bool = False,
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
            superseded=superseded,
            is_attachment=artifact.origin_message_id is not None,
            removal_pending=removal_pending,
        )
