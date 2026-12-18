"""Recover original documents pinned by the approved ER diagram.

Downstream generation and review use the same approved document selection.
Verify the object identities before reading their contents for the provider.
"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.services.agents.runtime.contracts import AIProvider
from core.v1.services.agents.runtime.progress import ProgressReporter
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceContextBuilder,
)
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Approval, ApprovalInput
from utils.v1.enum import ApprovalStatus
from utils.v1.errors import ConflictError


async def approved_source_documents(
    session: AsyncSession,
    principal: CurrentPrincipal,
    system_id: UUID,
    evidence: ApprovedEvidence,
    provider: AIProvider,
    storage: ArtifactStorage,
    progress: ProgressReporter | None,
    *,
    stage: str,
) -> SourceContext | None:
    """Use the approved source selection and reject a changed stored object."""
    model = next(
        item
        for item in evidence.additional
        if item.source.category == "entity_relationship_design"
    )
    pins = set(
        await session.execute(
            select(
                ApprovalInput.artifact_id,
                ApprovalInput.artifact_object_id,
                ApprovalInput.input_hash,
            )
            .join(Approval, Approval.id == ApprovalInput.approval_id)
            .where(
                Approval.system_id == system_id,
                Approval.system_version_id == evidence.system_version_id,
                Approval.subject_id == model.artifact_id,
                Approval.status == ApprovalStatus.APPROVED,
                Approval.invalidated_at.is_(None),
                Approval.superseded_by_id.is_(None),
                ApprovalInput.input_role == "source_document",
            )
        )
    )
    if not pins:
        await session.commit()
        return None
    context = await SourceContextBuilder().build(
        session,
        principal,
        system_id,
        evidence.system_version_id,
        storage,
        sorted({artifact_id for artifact_id, _, _ in pins}),
        large_corpus=True,
        defer_content=True,
        include_message_sources=False,
        # Approval lineage also pins uploads skipped during source preparation.
        skip_ineligible_sources=True,
        progress=progress,
        progress_stage=stage,
    )
    if pins != {
        (item.artifact_id, item.object_id, item.checksum_sha256)
        for item in context.object_identities
    }:
        raise ConflictError("The source documents pinned by the ER approval changed.")
    return await LargeSourceEvidence.prepare(
        context,
        provider,
        storage,
        purpose="data_design",
        preserve_workflow=True,
        progress=progress,
        progress_stage=stage,
        session=session,
    )
