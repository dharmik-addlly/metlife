"""Governed local planning, editing, checking, and review for AIAE code runs.

This component loads the authorized repository, run, workspace and conversation context
required by code operations. It centralizes scope checks so other components work from
verified state.
"""

import hashlib
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.storage.artifact_storage import ArtifactStorage
from model.database.v1 import (
    Approval,
    Artifact,
    ArtifactObject,
)
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import (
    BadRequestError,
    ConflictError,
    NotFoundError,
)


class _CodeChangeContext:
    """Define the data and behavior for code change context."""

    @classmethod
    async def _approved_package(
        cls,
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        artifact_id: UUID,
        *,
        lock: bool = False,
    ) -> ArtifactObject:
        """Load and return the approved package."""
        package = await session.scalar(
            select(Artifact).where(
                Artifact.id == artifact_id,
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == "context_package",
            )
        )
        if package is None:
            raise NotFoundError("Approved Context Package not found.")
        latest_id = await session.scalar(
            select(Artifact.id)
            .where(
                Artifact.system_id == system_id,
                Artifact.introduced_in_version_id == version_id,
                Artifact.kind == "context_package",
            )
            .order_by(Artifact.artifact_revision.desc(), Artifact.uploaded_at.desc())
            .limit(1)
        )
        if latest_id != artifact_id:
            raise ConflictError("A newer Context Package superseded this code run.")
        approval_query = select(Approval).where(
            Approval.system_id == system_id,
            Approval.system_version_id == version_id,
            Approval.gate_key == "context",
            Approval.subject_type == "context_package",
            Approval.subject_id == artifact_id,
            Approval.status == ApprovalStatus.APPROVED,
            Approval.invalidated_at.is_(None),
            Approval.superseded_by_id.is_(None),
            or_(
                Approval.valid_from.is_(None), Approval.valid_from <= datetime.now(UTC)
            ),
            or_(
                Approval.valid_until.is_(None), Approval.valid_until > datetime.now(UTC)
            ),
        )
        if lock:
            approval_query = approval_query.with_for_update(read=True)
        approval = await session.scalar(approval_query)
        if approval is None:
            raise ConflictError("Context Package is not approved for this version.")
        object_query = (
            select(ArtifactObject)
            .where(
                ArtifactObject.artifact_id == artifact_id,
                ArtifactObject.storage_status == "available",
            )
            .order_by(ArtifactObject.created_at.desc())
            .execution_options(populate_existing=True)
        )
        if lock:
            object_query = object_query.with_for_update(read=True)
        obj = await session.scalar(object_query)
        if obj is None:
            raise ConflictError("Approved Context Package bytes are unavailable.")
        return obj

    @classmethod
    async def _package_text(cls, storage: ArtifactStorage, obj: ArtifactObject) -> str:
        """Load and return the Context Package text for text."""
        chunks = []
        size = 0
        digest = hashlib.sha256()
        async for chunk in storage.stream(obj.object_key):
            size += len(chunk)
            if size > 60_000:
                raise BadRequestError(
                    "Context Package exceeds the code-run input limit."
                )
            chunks.append(chunk)
            digest.update(chunk)
        if digest.hexdigest() != obj.checksum_sha256:
            raise ConflictError(
                "Context Package checksum does not match stored evidence."
            )
        return b"".join(chunks).decode("utf-8")
