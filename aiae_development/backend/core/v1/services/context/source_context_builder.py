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
from core.v1.services.lifecycle.evidence_queries import superseded_source
from core.v1.services.lifecycle.source_manifest import (
    ProjectSourceManifest,
    project_manifest,
)
from core.v1.storage.artifact_storage import ArtifactStorage
from model.api.v1.auth import CurrentPrincipal
from model.database.v1 import Artifact, ArtifactObject, SourceCategory, SystemVersion
from utils.v1.constant import DEFAULT_MAX_ARTIFACT_SIZE_BYTES
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)
from utils.v1.errors import BadRequestError, ConflictError, NotFoundError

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
    extraction_contract: str | None = field(default=None, compare=False, repr=False)
    select_all: bool = field(default=False, compare=False, repr=False)
    include_message_sources: bool = field(default=True, compare=False, repr=False)
    project_source_manifest: ProjectSourceManifest | None = field(
        default=None, compare=False, repr=False
    )
    authorized_by: CurrentPrincipal | None = field(
        default=None, compare=False, repr=False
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
    superseded: bool = False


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
        manifest = project_manifest(system_id, version_id, metadata)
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
        return replace(
            context,
            select_all=artifact_ids is None,
            include_message_sources=include_message_sources,
            authorized_by=principal,
            project_source_manifest=manifest,
        )

    async def verify_snapshot(
        self, session: AsyncSession, context: SourceContext
    ) -> None:
        """Recheck access, source identities and scan state before publication."""
        # Use a short independent read transaction. Storage I/O resumes only
        # after the verification connection is released; caller writes stay local.
        async with AsyncSession(
            bind=session.bind, join_transaction_mode="create_savepoint"
        ) as verification:
            system_id = await verification.scalar(
                select(SystemVersion.system_id).where(
                    SystemVersion.id == context.system_version_id
                )
            )
            if not system_id:
                raise ConflictError("The source snapshot is unavailable.")
            if context.authorized_by is not None:
                await ConversationScopeService.load_visible(
                    verification,
                    context.authorized_by,
                    system_id,
                    version_id=context.system_version_id,
                )
            fresh = await self.load_fingerprint_state(
                verification,
                system_id,
                context.system_version_id,
                None if context.select_all else list(context.selected_artifact_ids),
                include_message_sources=context.include_message_sources,
            )
        if fresh.state_hash != context.state_hash:
            raise ConflictError(
                "The selected sources changed during indexing. "
                "Resume against the current selection."
            )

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
                    superseded_source(),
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
                superseded=row[13],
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
                if large_corpus:
                    extracted = await self._extract_version(
                        storage,
                        item.filename,
                        data,
                        item.artifact_id,
                        item.object_id,
                        item.checksum_sha256,
                        item.extension,
                        self._config,
                    )
                else:
                    extracted = await asyncio.to_thread(
                        extract_source,
                        item.filename,
                        data,
                        max_output_characters=character_limit,
                        extract_pdf_text=False,
                    )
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

        context = SourceContext(
            system_version_id=version_id,
            state_hash=self._metadata_fingerprint(metadata),
            selected_artifact_ids=tuple(item.artifact_id for item in metadata),
            sources=tuple(sources),
            sources_used=tuple(used),
            sources_skipped=tuple(skipped),
            classification=highest_classification,
            object_identities=tuple(identities),
        )
        from core.v1.services.context.context_records import bind_extraction_contract

        return bind_extraction_contract(context, self._config)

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
            return [item for item in metadata if not item.superseded]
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
            or (
                include_message_sources
                and not item.superseded
                and item.origin_message_id is not None
            )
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
        extracted = await SourceContextBuilder._extract_version(
            storage,
            source.display_name,
            data,
            source.artifact_id,
            identity.object_id,
            identity.checksum_sha256,
            extension,
            config,
            samples=samples if source.category == "data_sample" else None,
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
    async def _extract_version(
        storage: ArtifactStorage,
        filename: str,
        data: bytes,
        artifact_id: UUID,
        object_id: UUID,
        checksum: str,
        extension: str,
        config: GeminiConfig,
        *,
        samples: dict[str, list[TableObservation]] | None = None,
    ) -> str | bytes:
        """Share parsed documents across selections after checking the source bytes."""
        from core.v1.services.context.context_records import (
            ExtractedDocument,
            extracted_document_key,
            load_extraction,
            save_extraction,
        )

        pdf_text = (
            extension == ".pdf" and len(data) > config.GEMINI_MAX_PREPARED_SOURCE_BYTES
        )
        capture = samples is not None and extension in {".csv", ".xlsx"}
        # Plain text is already the source. Small native PDFs use their raw bytes.
        parsed = (
            extension in {".docx", ".xlsx", ".xls", ".csv", ".htm", ".html", ".json"}
            or pdf_text
        )
        key = extracted_document_key(
            artifact_id, object_id, checksum, filename, pdf_text
        )
        if parsed:
            saved = await load_extraction(storage, key)
            if saved is not None and (not capture or saved.samples is not None):
                if capture:
                    samples[str(artifact_id)] = saved.samples
                return saved.text
        scan = SampleScan() if capture else None
        try:
            extracted = await asyncio.to_thread(
                extract_source,
                filename,
                data,
                max_output_characters=DEFAULT_MAX_ARTIFACT_SIZE_BYTES,
                extract_pdf_text=pdf_text,
                require_all_pdf_pages=pdf_text,
                sample=scan,
            )
        except SourceExtractionError:
            if not pdf_text:
                raise
            return data
        observations = (
            await asyncio.to_thread(scan.observations) if scan is not None else None
        )
        if samples is not None and observations is not None:
            samples[str(artifact_id)] = observations
        if parsed and isinstance(extracted, str):
            await save_extraction(
                storage,
                key,
                ExtractedDocument(key=key, text=extracted, samples=observations),
            )
        return extracted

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
