"""Stage generated Markdown and add its immutable database records.

The service stages generated Markdown in artifact storage and creates the matching
immutable database records. Callers can finalize the staged object or clean it up when
persistence fails.
"""

import logging
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.v1.storage.artifact_storage import ArtifactStorage, StoredArtifactObject
from core.v1.storage.bytes_reader import BytesAsyncReader
from model.database.v1 import Artifact, ArtifactObject
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StagedGeneratedArtifact:
    """Define the data and behavior for staged generated artifact."""

    stored_object: StoredArtifactObject


@dataclass(frozen=True, slots=True)
class GeneratedArtifactMetadata:
    """Define the data and behavior for generated artifact metadata."""

    system_id: UUID
    system_version_id: UUID
    created_by_id: UUID
    kind: str
    filename: str
    classification: ArtifactClassification
    media_type: str = "text/markdown"
    file_extension: str = ".md"


class GeneratedArtifactService:
    """Coordinate generated artifact business operations."""

    @staticmethod
    async def stage_markdown(
        storage: ArtifactStorage,
        markdown: str,
        content_type: str = "text/markdown; charset=utf-8",
    ) -> StagedGeneratedArtifact:
        """Stage markdown before the database transaction commits."""
        object_id = uuid4()
        stored = await storage.save(
            object_key=f"generated/{object_id}.md",
            content=BytesAsyncReader(markdown.encode("utf-8")),
            content_type=content_type,
        )
        return StagedGeneratedArtifact(stored_object=stored)

    @staticmethod
    async def stage_json(
        storage: ArtifactStorage,
        content: str,
    ) -> StagedGeneratedArtifact:
        """Stage structured JSON before the database transaction commits."""
        object_id = uuid4()
        stored = await storage.save(
            object_key=f"generated/{object_id}.json",
            content=BytesAsyncReader(content.encode("utf-8")),
            content_type="application/json; charset=utf-8",
        )
        return StagedGeneratedArtifact(stored_object=stored)

    @staticmethod
    async def add_models(
        session: AsyncSession,
        staged: StagedGeneratedArtifact,
        metadata: GeneratedArtifactMetadata,
    ) -> Artifact:
        """Record models in the authoritative store."""
        revision = (
            int(
                await session.scalar(
                    select(func.max(Artifact.artifact_revision)).where(
                        Artifact.system_id == metadata.system_id,
                        Artifact.introduced_in_version_id == metadata.system_version_id,
                        Artifact.kind == metadata.kind,
                    )
                )
                or 0
            )
            + 1
        )
        artifact = Artifact(
            id=uuid4(),
            system_id=metadata.system_id,
            introduced_in_version_id=metadata.system_version_id,
            work_item_id=None,
            origin_message_id=None,
            source_category_id=None,
            created_by_id=metadata.created_by_id,
            kind=metadata.kind,
            ingestion_method="generated",
            original_filename=metadata.filename,
            media_type=metadata.media_type,
            file_extension=metadata.file_extension,
            scan_status=ArtifactScanStatus.CLEAN,
            extraction_status=ArtifactExtractionStatus.COMPLETE,
            artifact_revision=revision,
            classification=metadata.classification,
        )
        stored = staged.stored_object
        artifact_object = ArtifactObject(
            id=uuid4(),
            artifact_id=artifact.id,
            container_name=stored.container_name,
            object_key=stored.object_key,
            blob_version_id=stored.blob_version_id,
            checksum_sha256=stored.checksum_sha256,
            content_type=stored.content_type,
            size_bytes=stored.size_bytes,
            storage_status=ArtifactStorageStatus.AVAILABLE,
        )
        session.add_all([artifact, artifact_object])
        return artifact

    @staticmethod
    async def discard(
        storage: ArtifactStorage,
        staged: StagedGeneratedArtifact,
    ) -> None:
        """Discard staged generated artifact data safely."""
        try:
            await storage.delete(staged.stored_object.object_key)
        except Exception:
            logger.exception(
                "Generated artifact cleanup failed: %s",
                staged.stored_object.object_key,
            )
