"""Prepare deterministic exact-version evidence for provider requests.

The builder selects eligible exact-version artifacts, reads their immutable objects and
extracts bounded text for model requests. It also produces source metadata,
classifications and deterministic fingerprints for traceability.
"""

import asyncio
import hashlib
from dataclasses import dataclass, replace
from pathlib import PurePath
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.context.source_extractors import (
    SUPPORTED_SOURCE_EXTENSIONS,
    SourceExtractionError,
    extract_source,
    label_untrusted_text,
)
from core.v1.services.conversation.scope_service import ConversationScopeService
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject, SourceCategory
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)
from utils.v1.errors import BadRequestError, NotFoundError


@dataclass(frozen=True, slots=True)
class SourceUse:
    """Define the data and behavior for source use."""

    artifact_id: UUID
    filename: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class SourceObjectIdentity:
    """Define the data and behavior for source object identity."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    object_key: str | None = None
    size_bytes: int | None = None
    extension: str | None = None


@dataclass(frozen=True, slots=True)
class SourceContext:
    """Define the data and behavior for source context."""

    system_version_id: UUID
    state_hash: str
    selected_artifact_ids: tuple[UUID, ...]
    sources: tuple[AISource, ...]
    sources_used: tuple[SourceUse, ...]
    sources_skipped: tuple[SourceUse, ...]
    classification: ArtifactClassification
    object_identities: tuple[SourceObjectIdentity, ...]


@dataclass(frozen=True, slots=True)
class SourceFingerprintState:
    """Store the values that define source fingerprint state."""

    state_hash: str
    selected_artifact_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class _SourceMetadata:
    """Define the data and behavior for source metadata."""

    artifact_id: UUID
    filename: str
    category: str
    media_type: str
    extension: str
    scan_status: ArtifactScanStatus
    classification: ArtifactClassification
    origin_message_id: UUID | None
    object_id: UUID | None
    object_key: str | None
    checksum_sha256: str | None
    size_bytes: int | None
    storage_status: ArtifactStorageStatus | None


class SourceContextBuilder:
    """Create validated source context values for callers."""

    def __init__(self, config: GeminiConfig = gemini_config) -> None:
        """Initialize the source context builder with its required dependencies."""
        self._config = config

    async def build(
        self,
        session: AsyncSession,
        principal: CurrentPrincipal,
        system_id: UUID,
        version_id: UUID,
        storage: ArtifactStorage,
        artifact_ids: list[UUID] | None = None,
        *,
        large_corpus: bool = False,
        defer_content: bool = False,
        progress: ProgressReporter | None = None,
        progress_stage: str = "context",
    ) -> SourceContext:
        """Build source context builder from validated inputs."""
        if artifact_ids is not None and len(artifact_ids) != len(set(artifact_ids)):
            raise BadRequestError("Each selected source artifact may appear once.")
        if session.new or session.dirty or session.deleted:
            raise RuntimeError("Source preparation requires a clean database session.")

        await ConversationScopeService.load_visible(
            session,
            principal,
            system_id,
            version_id=version_id,
        )
        metadata = await self._load_metadata(session, system_id, version_id)
        selected_ids = set(artifact_ids or ())
        try:
            metadata = self._select_metadata(
                metadata,
                artifact_ids,
                reject_missing=True,
            )
        except BadRequestError:
            await session.commit()
            raise

        if (
            not large_corpus
            and len(metadata) > self._config.GEMINI_MAX_SOURCE_ARTIFACTS
        ):
            await session.commit()
            raise BadRequestError(
                "The selected source count exceeds the allowed limit."
            )

        snapshots = tuple(metadata)
        if session.in_transaction():
            await session.commit()

        context = await self._prepare(
            snapshots,
            storage,
            version_id,
            explicitly_selected=selected_ids,
            large_corpus=large_corpus,
            defer_content=defer_content,
            progress=progress,
            progress_stage=progress_stage,
        )
        used_ids = (
            []
            if defer_content
            else [item.artifact_id for item in context.sources_used]
        )
        if used_ids:
            try:
                await session.execute(
                    update(Artifact)
                    .where(
                        Artifact.id.in_(used_ids),
                        Artifact.extraction_status != ArtifactExtractionStatus.COMPLETE,
                    )
                    .values(extraction_status=ArtifactExtractionStatus.COMPLETE)
                )
                await session.commit()
            except BaseException:
                await session.rollback()
                raise
        return context

    async def load_state_hash(
        self,
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        artifact_ids: list[UUID] | None = None,
        *,
        ignored_origin_message_ids: frozenset[UUID] = frozenset(),
    ) -> str:
        """Rebuild the exact source identity while the caller holds its lock."""
        state = await self.load_fingerprint_state(
            session,
            system_id,
            version_id,
            artifact_ids,
            ignored_origin_message_ids=ignored_origin_message_ids,
        )
        return state.state_hash

    async def load_fingerprint_state(
        self,
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        artifact_ids: list[UUID] | None = None,
        *,
        ignored_origin_message_ids: frozenset[UUID] = frozenset(),
    ) -> SourceFingerprintState:
        """Load reconstructible source state while the version row is locked."""
        metadata = await self._load_metadata(session, system_id, version_id)
        if ignored_origin_message_ids:
            metadata = [
                (
                    replace(item, origin_message_id=None)
                    if item.origin_message_id in ignored_origin_message_ids
                    else item
                )
                for item in metadata
            ]
        selected = self._select_metadata(
            metadata,
            artifact_ids,
            reject_missing=False,
        )
        selected_tuple = tuple(selected)
        return SourceFingerprintState(
            state_hash=self._metadata_fingerprint(selected_tuple),
            selected_artifact_ids=tuple(item.artifact_id for item in selected_tuple),
        )

    @staticmethod
    async def _load_metadata(
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
    ) -> list[_SourceMetadata]:
        """Load metadata from its authoritative source."""
        latest_object_id = (
            select(ArtifactObject.id)
            .where(ArtifactObject.artifact_id == Artifact.id)
            .order_by(ArtifactObject.created_at.desc(), ArtifactObject.id.desc())
            .limit(1)
            .correlate(Artifact)
            .scalar_subquery()
        )
        rows = (
            await session.execute(
                select(
                    Artifact.id,
                    Artifact.original_filename,
                    SourceCategory.category_key,
                    Artifact.media_type,
                    Artifact.file_extension,
                    Artifact.scan_status,
                    Artifact.classification,
                    Artifact.origin_message_id,
                    ArtifactObject.id,
                    ArtifactObject.object_key,
                    ArtifactObject.checksum_sha256,
                    ArtifactObject.size_bytes,
                    ArtifactObject.storage_status,
                )
                .join(
                    SourceCategory,
                    SourceCategory.id == Artifact.source_category_id,
                )
                .outerjoin(ArtifactObject, ArtifactObject.id == latest_object_id)
                .where(
                    Artifact.system_id == system_id,
                    Artifact.introduced_in_version_id == version_id,
                    Artifact.kind == "source_document",
                )
                .order_by(Artifact.uploaded_at, Artifact.id)
            )
        ).all()
        return [
            _SourceMetadata(
                artifact_id=row[0],
                filename=row[1] or f"artifact-{row[0]}",
                category=row[2],
                media_type=row[3] or "application/octet-stream",
                extension=(row[4] or PurePath(row[1] or "").suffix).lower(),
                scan_status=ArtifactScanStatus(row[5]),
                classification=ArtifactClassification(row[6]),
                origin_message_id=row[7],
                object_id=row[8],
                object_key=row[9],
                checksum_sha256=row[10],
                size_bytes=row[11],
                storage_status=(ArtifactStorageStatus(row[12]) if row[12] else None),
            )
            for row in rows
        ]

    async def _prepare(
        self,
        metadata: tuple[_SourceMetadata, ...],
        storage: ArtifactStorage,
        version_id: UUID,
        *,
        explicitly_selected: set[UUID],
        large_corpus: bool = False,
        defer_content: bool = False,
        progress: ProgressReporter | None = None,
        progress_stage: str = "context",
    ) -> SourceContext:
        """Prepare source context builder from validated inputs."""
        sources: list[AISource] = []
        used: list[SourceUse] = []
        skipped: list[SourceUse] = []
        identities: list[SourceObjectIdentity] = []
        total_content = 0
        highest_classification = ArtifactClassification.INTERNAL

        character_limit = self._config.GEMINI_MAX_SOURCE_CHARACTERS
        documents_total = len(metadata)
        for document_index, item in enumerate(metadata, start=1):
            self._report_document(
                progress,
                progress_stage,
                item,
                document_index,
                documents_total,
                complete=False,
            )
            is_explicit = item.artifact_id in explicitly_selected
            if item.object_id is not None and item.checksum_sha256 is not None:
                identities.append(
                    SourceObjectIdentity(
                        artifact_id=item.artifact_id,
                        object_id=item.object_id,
                        checksum_sha256=item.checksum_sha256,
                        object_key=item.object_key,
                        size_bytes=item.size_bytes,
                        extension=item.extension,
                    )
                )
            reason = self._eligibility_reason(item)
            if reason is not None:
                self._reject_or_skip(item, reason, is_explicit, skipped)
                self._report_document(
                    progress,
                    progress_stage,
                    item,
                    document_index,
                    documents_total,
                    complete=True,
                )
                continue
            assert item.object_id is not None
            assert item.object_key is not None
            assert item.checksum_sha256 is not None
            assert item.size_bytes is not None
            if defer_content:
                sources.append(
                    AISource(
                        artifact_id=item.artifact_id,
                        display_name=item.filename,
                        category=item.category,
                        media_type=item.media_type,
                        content="",
                    )
                )
                used.append(SourceUse(item.artifact_id, item.filename))
                highest_classification = self._most_restrictive(
                    highest_classification,
                    item.classification,
                )
                self._report_document(
                    progress,
                    progress_stage,
                    item,
                    document_index,
                    documents_total,
                    complete=True,
                )
                continue
            try:
                data = await self._read_source_bytes(
                    storage,
                    item.object_key,
                    item.size_bytes,
                )
                if hashlib.sha256(data).hexdigest() != item.checksum_sha256:
                    raise SourceExtractionError(
                        "The source content does not match its recorded checksum."
                    )
                try:
                    extracted = await asyncio.to_thread(
                        extract_source,
                        item.filename,
                        data,
                        max_output_characters=(
                            DEFAULT_MAX_ARTIFACT_SIZE_BYTES
                            if large_corpus
                            else character_limit
                        ),
                        extract_pdf_text=(
                            large_corpus
                            and item.extension == ".pdf"
                            and len(data)
                            > self._config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                        ),
                    )
                except SourceExtractionError:
                    if not (
                        large_corpus
                        and item.extension == ".pdf"
                        and len(data) > self._config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                    ):
                        raise
                    extracted = data
            except SourceExtractionError, NotFoundError, KeyError, OSError:
                if large_corpus:
                    raise BadRequestError(
                        f"The source {item.filename} could not be read safely."
                    ) from None
                reason = "The source could not be read safely."
                self._reject_or_skip(item, reason, is_explicit, skipped)
                self._report_document(
                    progress,
                    progress_stage,
                    item,
                    document_index,
                    documents_total,
                    complete=True,
                )
                continue

            content_length = len(extracted)
            if not large_corpus:
                total_content += content_length
                if total_content > character_limit:
                    raise BadRequestError(
                        "The selected source content exceeds the allowed limit."
                    )
            content = (
                label_untrusted_text(extracted)
                if isinstance(extracted, str)
                else extracted
            )
            sources.append(
                AISource(
                    artifact_id=item.artifact_id,
                    display_name=item.filename,
                    category=item.category,
                    media_type=item.media_type,
                    content=content,
                )
            )
            used.append(SourceUse(item.artifact_id, item.filename))
            highest_classification = self._most_restrictive(
                highest_classification,
                item.classification,
            )
            self._report_document(
                progress,
                progress_stage,
                item,
                document_index,
                documents_total,
                complete=True,
            )

        return SourceContext(
            system_version_id=version_id,
            state_hash=self._metadata_fingerprint(metadata),
            selected_artifact_ids=tuple(item.artifact_id for item in metadata),
            sources=tuple(sources),
            sources_used=tuple(used),
            sources_skipped=tuple(skipped),
            classification=highest_classification,
            object_identities=tuple(identities),
        )

    @staticmethod
    def _report_document(
        progress: ProgressReporter | None,
        stage: str,
        item: _SourceMetadata,
        index: int,
        total: int,
        *,
        complete: bool,
    ) -> None:
        """Report one document read without exposing storage details."""
        report_progress(
            progress,
            stage=stage,
            step="reading_documents",
            message=(
                f"Read document {index} of {total}"
                if complete
                else f"Reading document {index} of {total}"
            ),
            current_document=item.filename,
            documents_completed=index if complete else index - 1,
            documents_total=total,
        )

    @staticmethod
    def _select_metadata(
        metadata: list[_SourceMetadata],
        artifact_ids: list[UUID] | None,
        *,
        reject_missing: bool,
    ) -> list[_SourceMetadata]:
        """Select metadata from validated inputs."""
        if artifact_ids is None:
            return metadata
        selected_ids = set(artifact_ids)
        visible_ids = {item.artifact_id for item in metadata}
        if not selected_ids.issubset(visible_ids):
            if reject_missing:
                raise BadRequestError(
                    "A selected source is not available in this system version."
                )
            return []
        return [
            item
            for item in metadata
            if item.artifact_id in selected_ids or item.origin_message_id is not None
        ]

    @staticmethod
    def _metadata_fingerprint(metadata: tuple[_SourceMetadata, ...]) -> str:
        """Calculate metadata for fingerprint."""
        digest = hashlib.sha256()

        def add(value: object) -> None:
            """Add source context builder to the current operation."""
            encoded = str(value).encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big"))
            digest.update(encoded)

        add("aiae-source-state-v1")
        for item in metadata:
            add(item.artifact_id)
            add(item.filename)
            add(item.category)
            add(item.media_type)
            add(item.extension)
            add(item.scan_status.value)
            add(item.classification.value)
            add(item.origin_message_id or "")
            add(item.object_id or "")
            add(item.object_key or "")
            add(item.checksum_sha256 or "")
            add(item.size_bytes or "")
            add(item.storage_status.value if item.storage_status else "")
        return digest.hexdigest()

    def _eligibility_reason(self, item: _SourceMetadata) -> str | None:
        """Determine the eligibility reason for reason."""
        if item.object_id is None or item.object_key is None:
            return "The source has no stored content."
        if item.size_bytes is None or item.size_bytes <= 0:
            return "The source has no stored content."
        if item.size_bytes > DEFAULT_MAX_ARTIFACT_SIZE_BYTES:
            return "The source exceeds the allowed byte limit."
        if item.storage_status is not ArtifactStorageStatus.AVAILABLE:
            return "The source content is not available."
        if item.scan_status is ArtifactScanStatus.REJECTED:
            return "The source did not pass the safety scan."
        if item.scan_status is not ArtifactScanStatus.CLEAN and not (
            self._config.APP_ENVIRONMENT == "development"
            and self._config.GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT
        ):
            return "The source has not passed the safety scan."
        if item.extension not in SUPPORTED_SOURCE_EXTENSIONS:
            return "The source format is not supported."
        return None

    @staticmethod
    async def _read_source_bytes(
        storage: ArtifactStorage,
        object_key: str,
        expected_size_bytes: int,
    ) -> bytes:
        """Load source bytes from its authoritative source."""
        data = bytearray()
        async for chunk in storage.stream(object_key):
            next_size = len(data) + len(chunk)
            if (
                next_size > expected_size_bytes
                or next_size > DEFAULT_MAX_ARTIFACT_SIZE_BYTES
            ):
                raise SourceExtractionError(
                    "The source stream exceeds the allowed byte limit."
                )
            data.extend(chunk)
        if len(data) != expected_size_bytes:
            raise SourceExtractionError(
                "The source stream does not match its recorded size."
            )
        return bytes(data)

    @staticmethod
    async def materialize_deferred_source(
        source: AISource,
        identity: SourceObjectIdentity,
        storage: ArtifactStorage,
        config: GeminiConfig = gemini_config,
    ) -> AISource:
        """Read and extract one deferred source while bounding resident corpus data."""
        if identity.object_key is None or identity.size_bytes is None:
            raise SourceExtractionError("Deferred source storage metadata is missing.")
        data = await SourceContextBuilder._read_source_bytes(
            storage, identity.object_key, identity.size_bytes
        )
        if hashlib.sha256(data).hexdigest() != identity.checksum_sha256:
            raise SourceExtractionError(
                "The source content does not match its recorded checksum."
            )
        extension = identity.extension or PurePath(source.display_name).suffix.lower()
        try:
            extracted = await asyncio.to_thread(
                extract_source,
                source.display_name,
                data,
                max_output_characters=DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
                extract_pdf_text=(
                    extension == ".pdf"
                    and len(data) > config.GEMINI_MAX_PREPARED_SOURCE_BYTES
                ),
            )
        except SourceExtractionError:
            if not (
                extension == ".pdf"
                and len(data) > config.GEMINI_MAX_PREPARED_SOURCE_BYTES
            ):
                raise
            extracted = data
        return replace(
            source,
            content=(
                label_untrusted_text(extracted)
                if isinstance(extracted, str)
                else extracted
            ),
        )

    @staticmethod
    def _reject_or_skip(
        item: _SourceMetadata,
        reason: str,
        is_explicit: bool,
        skipped: list[SourceUse],
    ) -> None:
        """Mark or skip as failed and preserve safe failure evidence."""
        if is_explicit:
            raise BadRequestError(reason)
        skipped.append(SourceUse(item.artifact_id, item.filename, reason))

    @staticmethod
    def _most_restrictive(
        first: ArtifactClassification,
        second: ArtifactClassification,
    ) -> ArtifactClassification:
        """Select the most restrictive value for restrictive."""
        rank = {
            ArtifactClassification.INTERNAL: 0,
            ArtifactClassification.CONFIDENTIAL: 1,
            ArtifactClassification.RESTRICTED: 2,
        }
        return first if rank[first] >= rank[second] else second
