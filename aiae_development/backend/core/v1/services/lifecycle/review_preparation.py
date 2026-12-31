"""Prepare the next stage's first writer after a reviewed artifact is committed.

The worker owns the private provider and session. Only the consuming stage
can validate and publish a draft after reloading the approved evidence.
"""

from dataclasses import replace
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIProvider, AIRequest, AIResult
from core.v1.services.agents.runtime.review_work import offer_review_draft
from core.v1.services.lifecycle.approved_source_documents import (
    approved_source_documents,
)
from core.v1.services.lifecycle.evidence_service import ArtifactEvidenceService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from utils.v1.connections import DatabaseManager
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class _CachedDocumentsOnly:
    """Read pinned documents and cached extractions without spending a preview call."""

    async def generate(self, request: AIRequest) -> AIResult:
        """Signal that this private pass needs an uncached source extraction."""
        raise ProviderUnavailableError("source_evidence_incomplete")

    async def aclose(self) -> None:
        """Close the cache-only provider without acquiring remote resources."""


def prepare_next_review(
    principal: CurrentPrincipal,
    system_id: UUID,
    conversation_id: UUID,
    artifact_kind: str,
    artifact_id: UUID,
    storage: ArtifactStorage,
) -> None:
    """Offer exactly one private writer for these two review windows."""
    stage = {
        "architecture_design": "test_cases",
        "test_case_baseline": "prototype",
    }.get(artifact_kind)
    if stage is None:
        return

    async def compose(provider: AIProvider, database: DatabaseManager) -> None:
        """Load the pinned review candidate in a fresh worker session and draft."""
        async with database.session() as session:
            evidence = await ArtifactEvidenceService.review_candidate_inputs(
                session,
                principal,
                system_id,
                conversation_id,
                storage,
                candidate_kind=artifact_kind,
                candidate_id=artifact_id,
            )
            if evidence is None:
                return
            original = await approved_source_documents(
                session,
                principal,
                system_id,
                evidence,
                _CachedDocumentsOnly(),
                storage,
                None,
                stage=stage,
            )
            if original is not None:
                if original.sources_skipped:
                    return
                evidence = replace(
                    evidence,
                    classification=ArtifactClassification.most_restrictive(
                        evidence.classification, original.classification
                    ),
                )
            if stage == "test_cases":
                from core.v1.services.requirements import RequirementsGenerationService

                await RequirementsGenerationService.prepare_first_case_group(
                    session, provider, storage, evidence, original
                )
            else:
                from core.v1.services.prototype.drafting import prepare_screen_inventory

                await prepare_screen_inventory(
                    provider,
                    evidence,
                    storage,
                    original.sources if original is not None else (),
                )

    offer_review_draft(stage, str(artifact_id), compose)
