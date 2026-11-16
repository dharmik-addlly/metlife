"""Read reviewed artifacts under the existing system visibility boundary.

Readers verify stored bytes and expose review/history metadata. Generated HTML is
returned only through the sandboxed preview shell; JSON artifacts remain downloadable.
"""

from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.services.requirements.evidence_service import RequirementsEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Approval, Artifact, ArtifactObject, Execution
from utils.v1.enum import ArtifactStorageStatus
from utils.v1.errors import NotFoundError


class ReviewedArtifactReader[BundleT: BaseModel]:
    """Expose saved versions, reviews and verified immutable artifact bundles."""

    artifact_kind: str
    schema: type[BundleT]

    @classmethod
    async def versions(
        cls, session: AsyncSession, principal: CurrentPrincipal, system_id: UUID
    ) -> list[dict]:
        """List saved versions and review outcomes for the current project baseline."""
        scope = await ConversationScopeService.load_visible(
            session, principal, system_id
        )
        artifacts = list(
            await session.scalars(
                select(Artifact)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == scope.version.id,
                    Artifact.kind == cls.artifact_kind,
                )
                .order_by(Artifact.artifact_revision.desc())
            )
        )
        rows = []
        for artifact in artifacts:
            execution = await session.scalar(
                select(Execution).where(
                    Execution.output_artifact_id == artifact.id,
                    Execution.system_id == system_id,
                )
            )
            approvals = list(
                await session.scalars(
                    select(Approval).where(
                        Approval.subject_id == artifact.id,
                        Approval.system_id == system_id,
                    )
                )
            )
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
    ) -> BundleT:
        """Authorize and verify one saved artifact before exposing its typed bundle."""
        await ConversationScopeService.load_visible(session, principal, system_id)
        row = (
            await session.execute(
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
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Reviewed artifact not found.")
        await session.commit()
        data = await RequirementsEvidenceService._read(storage, row)
        return cls.schema.model_validate_json(data)
