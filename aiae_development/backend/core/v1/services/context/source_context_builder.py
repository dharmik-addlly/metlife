"""Prepare deterministic exact-version evidence for provider requests.

The builder selects eligible exact-version artifacts, reads their immutable objects and
extracts bounded text for model requests. It also produces source metadata,
classifications and deterministic fingerprints for traceability.
"""

import asyncio
import hashlib
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import PurePath
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config.v1.metiq_config import GeminiConfig, gemini_config
from core.v1.services.agents.runtime.concurrency import run_independent
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.agents.runtime.progress import ProgressReporter, report_progress
from core.v1.services.context.input_fingerprint import update_fingerprint
from core.v1.services.context.sample_profiles import SampleScan, TableObservation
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

if TYPE_CHECKING:
    from core.v1.services.context.context_records import ClarificationRecord


@dataclass(frozen=True, slots=True)
class SourceUse:
    """Describe whether and why a source was used or skipped."""

    artifact_id: UUID
    filename: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class SourceObjectIdentity:
    """Identify the immutable stored object behind a source artifact."""

    artifact_id: UUID
    object_id: UUID
    checksum_sha256: str
    object_key: str | None = None
    size_bytes: int | None = None
    extension: str | None = None


@dataclass(frozen=True, slots=True)
class SourceContext:
    """Bundle selected source evidence and its deterministic state."""

    system_version_id: UUID
    state_hash: str
    selected_artifact_ids: tuple[UUID, ...]
    sources: tuple[AISource, ...]
    sources_used: tuple[SourceUse, ...]
    sources_skipped: tuple[SourceUse, ...]
    classification: ArtifactClassification
    object_identities: tuple[SourceObjectIdentity, ...]
    clarification_record: ClarificationRecord | None = field(
        default=None, compare=False, repr=False
    )
    sample_profiles: dict[str, list[TableObservation]] = field(
        default_factory=dict, compare=False, repr=False
    )


@dataclass(frozen=True, slots=True)
class SourceFingerprintState:
    """Store source state needed to rebuild an input fingerprint."""

    state_hash: str
    selected_artifact_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class _SourceMetadata:
    """Hold database metadata used to validate and prepare one source."""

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
    """Select, validate, and prepare exact-version source evidence."""

    def __init__(self, config: GeminiConfig = gemini_config) -> None:
        """Create a builder with source and prompt-size limits."""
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
        reuse_clarification: bool = False,
        include_message_sources: bool = True,
        skip_ineligible_sources: bool = False,
        progress: ProgressReporter | None = None,
        progress_stage: str = "context",
    ) -> SourceContext:
        """Build validated provider sources for an exact system version."""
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
                include_message_sources=include_message_sources,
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

        prepare = partial(
            self._prepare,
            snapshots,
            storage,
            version_id,
            explicitly_selected=set() if skip_ineligible_sources else selected_ids,
            large_corpus=large_corpus,
            progress_stage=progress_stage,
        )
        context = None
        if reuse_clarification and large_corpus and not defer_content:
            # Preserve selection, access checks and the scan policy on every read.
            from core.v1.services.context.context_records import (
                reuse_complete_documents,
            )

            selected = await prepare(defer_content=True)
            context = await reuse_complete_documents(
                storage, selected, self._config.GEMINI_MAX_PREPARED_SOURCE_BYTES
            )
            if context:
                for item in context.object_identities:
                    try:
                        await self.verified_bytes(item, storage)
                    except SourceExtractionError, NotFoundError, KeyError, OSError:
                        raise BadRequestError(
                            "The selected source could not be read safely."
                        ) from None
                report_progress(
                    progress,
                    stage=progress_stage,
                    step="reusing_documents",
                    message="Reusing verified documents from clarification",
                )
        if context is None:
            context = await prepare(defer_content=defer_content, progress=progress)
        used_ids = (
            [] if defer_content else [item.artifact_id for item in context.sources_used]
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

    async def load_fingerprint_state(
        self,
        session: AsyncSession,
        system_id: UUID,
        version_id: UUID,
        artifact_ids: list[UUID] | None = None,
        *,
        ignored_origin_message_ids: frozenset[UUID] = frozenset(),
        include_message_sources: bool = True,
    ) -> SourceFingerprintState:
        """Rebuild source state for stale-input checks without reading content."""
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
            include_message_sources=include_message_sources,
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
        """Load source artifacts and their latest stored-object metadata."""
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
        """Validate selected metadata and optionally extract source content."""
        sources: list[AISource] = []
        used: list[SourceUse] = []
        skipped: list[SourceUse] = []
        identities: list[SourceObjectIdentity] = []
        total_content = 0
        highest_classification = ArtifactClassification.INTERNAL

        character_limit = self._config.GEMINI_MAX_SOURCE_CHARACTERS
        documents_total = len(metadata)

        async def read(item: _SourceMetadata) -> str | bytes | None:
            """Verify the stored checksum before extracting an eligible source."""
            if defer_content or self._eligibility_reason(item) is not None:
                return None
            assert item.object_id is not None
            assert item.object_key is not None
            assert item.checksum_sha256 is not None
            assert item.size_bytes is not None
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
                return None
            return extracted

        # Only ordinary, bounded sources are read ahead. Deferred sources have
        # no I/O here and large corpora must retain one-document memory bounds.
        concurrent = (
            not large_corpus
            and not defer_content
            and documents_total > 1
            and self._config.GEMINI_EVIDENCE_MAX_CONCURRENCY > 1
        )
        contents = []
        for document_index, item in enumerate(metadata, start=1):
            self._report_document(
                progress,
                progress_stage,
                item,
                document_index,
                documents_total,
                complete=False,
            )
            if concurrent and document_index == 1:
                contents = await run_independent(
                    (partial(read, row) for row in metadata),
                    limit=min(4, self._config.GEMINI_EVIDENCE_MAX_CONCURRENCY),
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
            extracted = contents[document_index - 1] if concurrent else await read(item)
            if reason is None and not defer_content and extracted is None:
                reason = "The source could not be read safely."
            if reason is not None:
                self._reject_or_skip(item, reason, is_explicit, skipped)
            else:
                if extracted is not None and not large_corpus:
                    total_content += len(extracted)
                    if total_content > character_limit:
                        raise BadRequestError(
                            "The selected source content exceeds the allowed limit."
                        )
                content = "" if extracted is None else extracted
                if isinstance(extracted, str):
                    content = label_untrusted_text(extracted)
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
                highest_classification = ArtifactClassification.most_restrictive(
                    highest_classification, item.classification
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
        include_message_sources: bool,
    ) -> list[_SourceMetadata]:
        """Select requested sources while retaining message-origin artifacts."""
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
            if item.artifact_id in selected_ids
            or (include_message_sources and item.origin_message_id is not None)
        ]

    @staticmethod
    def _metadata_fingerprint(metadata: tuple[_SourceMetadata, ...]) -> str:
        """Hash source metadata in stable order for stale-input detection."""
        digest = hashlib.sha256()

        add = partial(update_fingerprint, digest.update)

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
        """Return why a source is unsafe or unavailable, if applicable."""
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
        """Read an exact-size source object without exceeding the byte limit."""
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
    async def verified_bytes(
        identity: SourceObjectIdentity, storage: ArtifactStorage
    ) -> bytes:
        """Validate the size and checksum even when extracted text is cached."""
        if identity.object_key is None or identity.size_bytes is None:
            raise SourceExtractionError("Deferred source storage metadata is missing.")
        data = await SourceContextBuilder._read_source_bytes(
            storage, identity.object_key, identity.size_bytes
        )
        if hashlib.sha256(data).hexdigest() != identity.checksum_sha256:
            raise SourceExtractionError(
                "The source content does not match its recorded checksum."
            )
        return data

    @staticmethod
    async def materialize_deferred_source(
        source: AISource,
        identity: SourceObjectIdentity,
        storage: ArtifactStorage,
        config: GeminiConfig = gemini_config,
        *,
        samples: dict[str, list[TableObservation]] | None = None,
    ) -> AISource:
        """Read and extract one deferred source while bounding resident corpus data."""
        data = await SourceContextBuilder.verified_bytes(identity, storage)
        extension = identity.extension or PurePath(source.display_name).suffix.lower()
        sample = (
            SampleScan()
            if samples is not None
            and extension in {".csv", ".xlsx"}
            and source.category == "data_sample"
            else None
        )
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
                sample=sample,
            )
        except SourceExtractionError:
            if not (
                extension == ".pdf"
                and len(data) > config.GEMINI_MAX_PREPARED_SOURCE_BYTES
            ):
                raise
            extracted = data
        if sample is not None and samples is not None:
            samples[str(source.artifact_id)] = await asyncio.to_thread(
                sample.observations
            )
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
        """Reject an invalid explicit source or record an automatic skip."""
        if is_explicit:
            raise BadRequestError(reason)
        skipped.append(SourceUse(item.artifact_id, item.filename, reason))
