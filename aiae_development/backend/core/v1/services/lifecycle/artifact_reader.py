"""Read reviewed artifacts under the existing system visibility boundary.

Readers verify stored bytes and expose review/history metadata. Generated HTML is
returned only through the sandboxed preview shell; JSON artifacts remain downloadable.
"""

from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Approval, Artifact, ArtifactObject, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import ConflictError, NotFoundError


class ReviewedArtifactReader[BundleT: BaseModel]:
    """Expose saved versions, reviews and verified immutable artifact bundles."""

    artifact_kind: str
    schema: type[BundleT]

    @classmethod
    async def versions(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        *,
        limit: int = 50,
        before: UUID | None = None,
    ) -> list[dict]:
        """List one bounded page of saved versions and review outcomes."""
        if not 1 <= limit <= 100:
            raise ValueError("Revision page size must be between 1 and 100.")
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id
        )
        conditions = (
            Artifact.system_id == system_id,
            Artifact.introduced_in_version_id == scope.version.id,
            Artifact.kind == cls.artifact_kind,
        )
        query = select(Artifact).where(*conditions)
        if before is not None:
            cursor = await session.scalar(
                select(Artifact).where(*conditions, Artifact.id == before)
            )
            if cursor is None:
                raise NotFoundError("Revision cursor not found.")
            query = query.where(
                tuple_(Artifact.artifact_revision, Artifact.id)
                < (cursor.artifact_revision, cursor.id)
            )
        artifacts = list(
            await session.scalars(
                query.order_by(
                    Artifact.artifact_revision.desc(), Artifact.id.desc()
                ).limit(limit)
            )
        )
        artifact_ids = [artifact.id for artifact in artifacts]
        if not artifact_ids:
            return []
        executions = {}
        for execution in await session.scalars(
            select(Execution).where(
                Execution.output_artifact_id.in_(artifact_ids),
                Execution.system_id == system_id,
            )
        ):
            executions.setdefault(execution.output_artifact_id, execution)
        approvals_by_artifact = {artifact_id: [] for artifact_id in artifact_ids}
        for approval in await session.scalars(
            select(Approval).where(
                Approval.subject_id.in_(artifact_ids),
                Approval.system_id == system_id,
                Approval.superseded_by_id.is_(None),
            )
        ):
            approvals_by_artifact[approval.subject_id].append(approval)
        rows = []
        for artifact in artifacts:
            execution = executions.get(artifact.id)
            approvals = approvals_by_artifact[artifact.id]
            rows.append(
                {
                    "artifact_id": str(artifact.id),
                    "revision": artifact.artifact_revision,
                    "conversation_id": execution.thread_id if execution else None,
                    "created_at": artifact.uploaded_at.isoformat(),
                    "current_stage": scope.system.current_stage,
                    "approvals": [
                        {
                            "role": a.required_role_key,
                            "assigned_user_ids": a.reviewer_ids,
                            "assigned_user_id": str(a.assigned_user_id)
                            if a.assigned_user_id
                            else None,
                            "approver_id": str(a.approver_id)
                            if a.approver_id
                            else None,
                            "status": a.status,
                            "comment": a.comment,
                        }
                        for a in approvals
                    ],
                }
            )
        return rows

    @classmethod
    async def bundle(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
        *,
        view_schema: type[BundleT] | None = None,
        verified_cache: Path | None = None,
    ) -> BundleT:
        """Authorize and verify one saved artifact before exposing its typed bundle."""
        bundle, _ = await cls.bundle_with_status(
            session,
            principal,
            system_id,
            artifact_id,
            storage,
            check_latest=False,
            view_schema=view_schema,
            verified_cache=verified_cache,
        )
        return bundle

    @classmethod
    async def bundle_with_status(
        cls,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        artifact_id: UUID,
        storage: ArtifactStorage,
        *,
        check_latest: bool,
        view_schema: type[BundleT] | None = None,
        verified_cache: Path | None = None,
    ) -> tuple[BundleT, bool]:
        """Optionally check the latest working version ID in the artifact query."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id
        )
        query = (
            select(ArtifactObject)
            .join(Artifact, Artifact.id == ArtifactObject.artifact_id)
            .where(
                Artifact.id == artifact_id,
                Artifact.system_id == system_id,
                Artifact.kind == cls.artifact_kind,
                ArtifactObject.storage_status == ArtifactStorageStatus.AVAILABLE,
            )
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
        )
        if check_latest:
            latest = (
                select(Artifact.id)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == scope.version.id,
                    Artifact.kind == cls.artifact_kind,
                )
                .order_by(Artifact.artifact_revision.desc(), Artifact.id.desc())
                .limit(1)
                .correlate(None)
                .scalar_subquery()
            )
            query = query.add_columns(latest)
        row = (await session.execute(query)).one_or_none()
        if row is None:
            raise NotFoundError("Reviewed artifact not found.")
        is_latest = check_latest and row[1] == artifact_id
        await session.commit()
        data = await ArtifactEvidenceService.read_verified(
            storage, row[0], verified_cache=verified_cache
        )
        if view_schema is None:
            return cls.schema.model_validate_json(data), is_latest
        try:
            return view_schema.model_validate_json(data), is_latest
        except ValidationError as error:
            raise ConflictError(
                "This version of AIAE cannot display the saved artifact format."
            ) from error
