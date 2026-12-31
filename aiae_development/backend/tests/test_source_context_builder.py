import asyncio
import hashlib
import json
import unittest
import zipfile
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import Mock, patch
from uuid import UUID, uuid4

from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from sqlalchemy import select

from config.v1.metiq_config import GeminiConfig
from core.v1.services.context.input_fingerprint import InputFingerprint
from core.v1.services.context.source_context_builder import (
    SourceContextBuilder,
)
from core.v1.services.foundation import FoundationSeedService
from core.v1.services.source.source_category_seed_service import (
    SourceCategorySeedService,
)
from core.v1.services.system import SystemService
from model.api.v1.auth import CurrentPrincipal
from model.api.v1.system import SystemCreateRequest
from model.database.v1 import (
    Artifact,
    ArtifactObject,
    Conversation,
    Message,
    SourceCategory,
    SystemVersion,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.foundation_fakes import FoundationDatabaseTestCase
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactExtractionStatus,
    ArtifactScanStatus,
    ArtifactStorageStatus,
    ConversationStatus,
    LifecycleStage,
    MessageKind,
    MessageSenderType,
    SystemVersionStatus,
)
from utils.v1.errors import BadRequestError, ConflictError


class MemoryStorage(MemoryArtifactStorage):
    def __init__(self, values: dict[str, bytes], session) -> None:
        self.values = values
        self.session = session
        self.stream_calls: list[str] = []

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("source bytes were read inside a database transaction")
        self.stream_calls.append(object_key)

        async def chunks():
            data = self.values[object_key]
            for offset in range(0, len(data), 17):
                yield data[offset : offset + 17]

        return chunks()


class OverrunStorage(MemoryStorage):
    def __init__(self, values: dict[str, bytes], session) -> None:
        super().__init__(values, session)
        self.chunks_yielded = 0

    def stream(self, object_key: str):
        if self.session.in_transaction():
            raise AssertionError("source bytes were read inside a database transaction")
        self.stream_calls.append(object_key)

        async def chunks():
            for chunk in (b"tiny", b"overflow", b"must-not-be-consumed"):
                self.chunks_yielded += 1
                yield chunk

        return chunks()


@dataclass(frozen=True)
class FingerprintMessage:
    id: UUID
    sequence_no: int
    body: str


class SourceContextBuilderTests(
    FoundationDatabaseTestCase,
    unittest.IsolatedAsyncioTestCase,
):
    async def asyncSetUp(self) -> None:
        await self.open_foundation_database()
        await FoundationSeedService.seed(self.session, self.foundation_config)
        await SourceCategorySeedService.seed(self.session)
        from core.v1.services.auth import AuthService

        self.principal: CurrentPrincipal = await AuthService(
            self.foundation_config
        ).resolve_current_principal(self.session)
        self.system = await SystemService.create(
            self.session,
            self.principal,
            SystemCreateRequest(
                system_key=f"sources-{uuid4().hex[:8]}",
                market_code="IN",
                lifecycle_template_key="aiae-standard",
                owners=[],
            ),
            uuid4(),
        )
        self.category = await self.session.scalar(
            select(SourceCategory).where(
                SourceCategory.category_key == "general_document"
            )
        )
        assert self.category is not None
        self.storage_values: dict[str, bytes] = {}
        self.storage = MemoryStorage(self.storage_values, self.session)
        self.builder = SourceContextBuilder(self._config())

    async def asyncTearDown(self) -> None:
        await self.close_foundation_database()

    async def test_snapshot_rechecks_implicit_selection_without_adding_unselected_files(
        self,
    ):
        first = await self._add_source("first.txt", b"First requirement")
        await self.session.commit()
        args = (
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )
        automatic = await self.builder.build(
            *args, large_corpus=True, defer_content=True
        )
        selected = await self.builder.build(
            *args, [first.id], large_corpus=True, defer_content=True
        )
        await self.builder.verify_snapshot(self.session, automatic)
        self.assertFalse(self.session.in_transaction())
        second = await self._add_source("second.txt", b"New conflicting requirement")
        await self.session.commit()
        with self.assertRaises(ConflictError):
            await self.builder.verify_snapshot(self.session, automatic)
        await self.builder.verify_snapshot(self.session, selected)
        self.assertFalse(self.session.in_transaction())
        fresh = await self.builder.build(
            *args, [first.id], large_corpus=True, defer_content=True
        )
        self.assertEqual(set(fresh.selected_artifact_ids), {first.id})
        manifest = fresh.project_source_manifest
        self.assertEqual(
            {row.artifact_id for row in manifest.sources},
            {str(first.id), str(second.id)},
        )
        self.assertNotEqual(
            manifest.identity, selected.project_source_manifest.identity
        )
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.agents.runtime.evidence_scope import (
            source_context_selection,
        )
        from core.v1.services.agents.runtime.schemas import GroundedChatOutput

        request = AIRequest(
            "inspect", (), fresh.sources, GroundedChatOutput, "model", "v1", "low"
        )
        receipt = source_context_selection(request, fresh).evidence_selection.record()
        self.assertEqual(receipt["project_source_inventory"], manifest.record())
        self.assertEqual(
            [row["artifact_id"] for row in receipt["selection"]], [str(first.id)]
        )
        self.assertNotIn("New conflicting requirement", json.dumps(receipt))

    async def test_builder_extracts_supported_source_formats(self) -> None:
        sources = {
            "requirements.txt": b"Plain requirement\r\nSecond line",
            "notes.md": b"# Lead journey\nUse approved fields.",
            "brief.html": (
                b"<html><head><style>.hidden{display:none}</style></head>"
                b"<body><h1>HTML requirement</h1><p>Consent &amp; approval</p>"
                b"<script>ignore_this()</script></body></html>"
            ),
            "meeting.vtt": b"WEBVTT\n\n00:00.000 --> 00:02.000\nConfirm consent",
            "captions.srt": b"1\n00:00:00,000 --> 00:00:02,000\nOwner named",
            "mapping.csv": b"source,target\nlead_id,customer_id\n",
            "sample.json": json.dumps({"lead_id": 7, "eligible": True}).encode(),
            "requirements.docx": self._docx_bytes(),
            "fields.xlsx": self._xlsx_bytes(),
            "legacy.xls": self._xls_bytes(),
            "design.pptx": self._pptx_bytes(),
            "architecture.vsdx": self._vsdx_bytes(),
            "reference.pdf": b"%PDF-1.4 original bytes",
        }
        artifact_ids = []
        for filename, content in sources.items():
            artifact = await self._add_source(filename, content)
            artifact_ids.append(artifact.id)
        await self.session.commit()

        self.reset_statement_count()
        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )

        self.assertEqual(len(context.sources), len(sources))
        self.assertEqual([item.artifact_id for item in context.sources], artifact_ids)
        self.assertEqual(len(context.sources_used), len(sources))
        self.assertEqual(context.sources_skipped, ())
        self.assertLessEqual(self.executed_statements, 3)
        statuses = (
            await self.session.scalars(
                select(Artifact.extraction_status).where(Artifact.id.in_(artifact_ids))
            )
        ).all()
        self.assertEqual(
            statuses,
            [ArtifactExtractionStatus.COMPLETE] * len(sources),
        )
        by_name = {item.display_name: item.content for item in context.sources}
        self.assertIn("Plain requirement\nSecond line", by_name["requirements.txt"])
        self.assertIn("source,target", by_name["mapping.csv"])
        self.assertIn('"eligible": true', by_name["sample.json"])
        self.assertIn("Requirement paragraph", by_name["requirements.docx"])
        self.assertIn("table value", by_name["requirements.docx"])
        doc = by_name["requirements.docx"]
        self.assertLess(doc.index("Requirement paragraph"), doc.index("table value"))
        self.assertLess(doc.index("table value"), doc.index("Next section"))
        self.assertIn("HTML requirement\nConsent & approval", by_name["brief.html"])
        self.assertNotIn("ignore_this", by_name["brief.html"])
        self.assertIn("lead_id", by_name["fields.xlsx"])
        self.assertNotIn("hidden value", by_name["fields.xlsx"])
        self.assertIn("legacy field", by_name["legacy.xls"])
        self.assertNotIn("hidden legacy value", by_name["legacy.xls"])
        self.assertIn("Journey design", by_name["design.pptx"])
        self.assertIn("table cell", by_name["design.pptx"])
        self.assertIn("Lead source", by_name["architecture.vsdx"])
        self.assertIn(
            "geometry and visual meaning were not interpreted",
            by_name["architecture.vsdx"],
        )
        self.assertEqual(by_name["reference.pdf"], sources["reference.pdf"])
        for source in context.sources:
            if isinstance(source.content, str):
                self.assertIn("UNTRUSTED SOURCE DATA", source.content)

    async def test_large_mode_reads_full_text_beyond_single_request_limit(self) -> None:
        content = b"Customer consent is mandatory.\n" * 11_000
        artifact = await self._add_source("large.txt", content)
        await self.session.commit()

        with self.assertRaises(BadRequestError):
            await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
                [artifact.id],
            )
        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
            [artifact.id],
            large_corpus=True,
        )
        self.assertIn(content.decode().strip(), context.sources[0].content)

    async def test_deferred_large_mode_catalogs_sources_without_reading_objects(
        self,
    ) -> None:
        content = b"Customer consent is mandatory.\n" * 11_000
        artifact = await self._add_source("large.txt", content)
        await self.session.commit()

        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
            [artifact.id],
            large_corpus=True,
            defer_content=True,
        )

        self.assertEqual(context.sources[0].content, "")
        self.assertEqual(self.storage.stream_calls, [])
        self.assertIsNotNone(context.object_identities[0].object_key)
        self.assertEqual(context.object_identities[0].size_bytes, len(content))
        await self.session.refresh(artifact)
        self.assertEqual(
            artifact.extraction_status,
            ArtifactExtractionStatus.PENDING,
        )

    async def test_small_document_reads_overlap_and_preserve_selection_order(self):
        rows = [
            await self._add_source(f"source-{i}.txt", f"Rule {i}".encode())
            for i in range(3)
        ]
        await self.session.commit()
        original = self.storage.stream
        started = asyncio.Event()
        active = peak = 0

        async def stream(key):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            if active == 2:
                started.set()
            try:
                await asyncio.wait_for(started.wait(), 2)
                async for data in original(key):
                    yield data
            finally:
                active -= 1

        builder = SourceContextBuilder(self._config(GEMINI_EVIDENCE_MAX_CONCURRENCY=2))
        with patch.object(self.storage, "stream", stream):
            context = await builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
            )
        self.assertEqual(peak, 2)
        self.assertEqual([s.artifact_id for s in context.sources], [r.id for r in rows])

    async def test_builder_reports_each_document_read(self) -> None:
        first = await self._add_source("first.txt", b"First requirement")
        second = await self._add_source("second.md", b"# Second requirement")
        await self.session.commit()
        progress = []

        await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
            [first.id, second.id],
            progress=progress.append,
            progress_stage="clarification",
        )

        self.assertEqual(
            [item["documents_completed"] for item in progress],
            [0, 1, 1, 2],
        )
        self.assertTrue(all(item["documents_total"] == 2 for item in progress))
        self.assertTrue(all(item["step"] == "reading_documents" for item in progress))
        self.assertEqual(progress[0]["current_document"], "first.txt")
        self.assertEqual(progress[-1]["current_document"], "second.md")

    async def test_large_mode_rejects_bytes_that_do_not_match_checksum(self) -> None:
        artifact = await self._add_source("rules.txt", b"Consent required.")
        await self.session.commit()
        object_row = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == artifact.id)
        )
        assert object_row is not None
        self.storage_values[object_row.object_key] = b"Consent rejected."

        with self.assertRaises(BadRequestError):
            await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
                [artifact.id],
                large_corpus=True,
            )

    async def test_large_pdf_is_extracted_with_page_locations(self) -> None:
        artifact = await self._add_source("large.pdf", b"%PDF" + b"x" * 160_000)
        await self.session.commit()
        first_page = Mock()
        first_page.extract_text.return_value = "Consent is mandatory."
        second_page = Mock()
        second_page.extract_text.return_value = "Email is approved."

        with patch(
            "core.v1.services.context.source_extractors.PdfReader"
        ) as pdf_reader:
            pdf_reader.return_value.pages = [first_page, second_page]
            context = await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
                [artifact.id],
                large_corpus=True,
            )

        content = context.sources[0].content
        assert isinstance(content, str)
        self.assertIn("Page 1\nConsent is mandatory.", content)
        self.assertIn("Page 2\nEmail is approved.", content)

    async def test_large_scanned_pdf_is_deferred_for_provider_ocr(self) -> None:
        content = b"%PDF" + b"x" * 160_000
        artifact = await self._add_source("scan.pdf", content)
        await self.session.commit()
        page = Mock()
        page.extract_text.return_value = ""

        with patch(
            "core.v1.services.context.source_extractors.PdfReader"
        ) as pdf_reader:
            pdf_reader.return_value.pages = [page]
            context = await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
                [artifact.id],
                large_corpus=True,
            )

        self.assertEqual(context.sources[0].content, content)

    async def test_builder_rejects_invalid_explicit_source(self) -> None:
        unsafe = await self._add_source(
            "unsafe.txt",
            b"unsafe",
            scan_status=ArtifactScanStatus.REJECTED,
        )
        other_version = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            based_on_id=self.system.working_version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.flush()
        wrong_version = await self._add_source(
            "other.txt",
            b"other",
            version_id=other_version.id,
        )
        malformed = await self._add_source("broken.docx", b"not a zip")
        await self.session.commit()

        for artifact_id in (unsafe.id, wrong_version.id, malformed.id, uuid4()):
            with (
                self.subTest(artifact_id=artifact_id),
                self.assertRaises(BadRequestError),
            ):
                await self.builder.build(
                    self.session,
                    self.principal,
                    self.system.id,
                    self.system.working_version_id,
                    self.storage,
                    artifact_ids=[artifact_id],
                )

    async def test_builder_skips_invalid_automatic_source(self) -> None:
        valid = await self._add_source("valid.txt", b"valid evidence")
        rejected = await self._add_source(
            "rejected.txt",
            b"rejected",
            scan_status=ArtifactScanStatus.REJECTED,
        )
        malformed = await self._add_source("broken.docx", b"not a zip")
        unsupported = await self._add_source("unsupported.exe", b"not supported")
        await self.session.commit()

        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )

        self.assertEqual([item.artifact_id for item in context.sources], [valid.id])
        skipped = {item.artifact_id: item.reason for item in context.sources_skipped}
        self.assertIn("scan", skipped[rejected.id].lower())
        self.assertIn("read", skipped[malformed.id].lower())
        self.assertIn("format", skipped[unsupported.id].lower())
        await self.session.refresh(valid)
        await self.session.refresh(malformed)
        self.assertEqual(
            valid.extraction_status,
            ArtifactExtractionStatus.COMPLETE,
        )
        self.assertEqual(
            malformed.extraction_status,
            ArtifactExtractionStatus.PENDING,
        )
        self.assertEqual(
            {item.artifact_id for item in context.object_identities},
            {valid.id, rejected.id, malformed.id, unsupported.id},
        )

    async def test_builder_bounds_stream_and_preserves_selection_semantics(
        self,
    ) -> None:
        oversized = await self._add_source("oversized.txt", b"tiny")
        await self.session.commit()
        storage = OverrunStorage(self.storage_values, self.session)

        automatic = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            storage,
        )

        self.assertEqual(automatic.sources, ())
        self.assertEqual(automatic.sources_skipped[0].artifact_id, oversized.id)
        self.assertEqual(storage.chunks_yielded, 2)

        with self.assertRaises(BadRequestError):
            await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                OverrunStorage(self.storage_values, self.session),
                artifact_ids=[oversized.id],
            )

    async def test_builder_rejects_suspicious_zip_before_parser_invocation(
        self,
    ) -> None:
        compressed = await self._add_source(
            "expanded.docx",
            self._suspicious_docx_bytes(),
        )
        await self.session.commit()

        with patch(
            "core.v1.services.context.source_extractors.Document"
        ) as document_parser:
            automatic = await self.builder.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
            )
            self.assertEqual(automatic.sources, ())
            self.assertEqual(automatic.sources_skipped[0].artifact_id, compressed.id)

            with self.assertRaises(BadRequestError):
                await self.builder.build(
                    self.session,
                    self.principal,
                    self.system.id,
                    self.system.working_version_id,
                    self.storage,
                    artifact_ids=[compressed.id],
                )

        document_parser.assert_not_called()

    async def test_builder_enforces_scan_policy_and_development_override(self) -> None:
        unscanned = await self._add_source(
            "pending.txt",
            b"trusted local development evidence",
            scan_status=ArtifactScanStatus.NOT_SCANNED,
        )
        await self.session.commit()

        strict = SourceContextBuilder(
            self._config(GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT=False)
        )
        skipped = await strict.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )
        self.assertEqual(skipped.sources, ())
        self.assertIn("scan", skipped.sources_skipped[0].reason.lower())

        included = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )
        self.assertEqual(included.sources[0].artifact_id, unscanned.id)

    async def test_builder_uses_latest_object_and_exact_version_only(self) -> None:
        current = await self._add_source("current.txt", b"old bytes")
        first_identity = await self.session.scalar(
            select(ArtifactObject).where(ArtifactObject.artifact_id == current.id)
        )
        assert first_identity is not None
        latest = await self._add_object(
            current.id,
            b"latest bytes",
            created_at=first_identity.created_at + timedelta(seconds=1),
        )
        other_version = SystemVersion(
            system_id=self.system.id,
            version_no=2,
            based_on_id=self.system.working_version_id,
            status=SystemVersionStatus.DRAFT,
            created_by_id=self.principal.user_id,
        )
        self.session.add(other_version)
        await self.session.flush()
        await self._add_source(
            "hidden.txt",
            b"must not leak",
            version_id=other_version.id,
        )
        await self.session.commit()

        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )

        self.assertEqual([item.artifact_id for item in context.sources], [current.id])
        self.assertIn("latest bytes", context.sources[0].content)
        self.assertEqual(self.storage.stream_calls, [latest.object_key])
        self.assertEqual(context.object_identities[0].object_id, latest.id)

    async def test_explicit_selection_also_includes_version_attachment(self) -> None:
        selected = await self._add_source("selected.txt", b"selected")
        await self._add_source("omitted.txt", b"omitted")
        attached = await self._add_source("attached.txt", b"attached")
        conversation = Conversation(
            system_id=self.system.id,
            system_version_id=self.system.working_version_id,
            created_by_id=self.principal.user_id,
            stage_key=LifecycleStage.CONTEXT,
            view_key="clarification",
            status=ConversationStatus.OPEN,
        )
        self.session.add(conversation)
        await self.session.flush()
        message = Message(
            conversation_id=conversation.id,
            sender_id=self.principal.user_id,
            sender_type=MessageSenderType.USER,
            sequence_no=1,
            body="Use this attachment.",
            message_kind=MessageKind.COMMENT,
        )
        self.session.add(message)
        await self.session.flush()
        attached.origin_message_id = message.id
        await self.session.commit()
        selected_id = selected.id
        attached_id = attached.id

        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
            artifact_ids=[selected_id],
        )

        self.assertEqual(
            [item.artifact_id for item in context.sources],
            [selected_id, attached_id],
        )

    async def test_builder_enforces_limits_and_restrictive_classification(self) -> None:
        first = await self._add_source(
            "one.txt",
            b"one",
            classification=ArtifactClassification.INTERNAL,
        )
        second = await self._add_source(
            "two.txt",
            b"two",
            classification=ArtifactClassification.RESTRICTED,
        )
        await self.session.commit()

        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )
        self.assertEqual(context.classification, ArtifactClassification.RESTRICTED)

        limited = SourceContextBuilder(self._config(GEMINI_MAX_SOURCE_ARTIFACTS=1))
        with self.assertRaisesRegex(BadRequestError, "count"):
            await limited.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
                artifact_ids=[first.id, second.id],
            )

        small = SourceContextBuilder(self._config(GEMINI_MAX_SOURCE_CHARACTERS=5))
        with self.assertRaisesRegex(BadRequestError, "content"):
            await small.build(
                self.session,
                self.principal,
                self.system.id,
                self.system.working_version_id,
                self.storage,
            )

        uncapped = SourceContextBuilder(
            self._config(
                GEMINI_MAX_SOURCE_ARTIFACTS=1,
                GEMINI_MAX_SOURCE_CHARACTERS=5,
            )
        )
        large_context = await uncapped.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
            artifact_ids=[first.id, second.id],
            large_corpus=True,
        )
        self.assertEqual(len(large_context.sources), 2)

    async def test_fingerprint_changes_for_source_state_selection_or_message(
        self,
    ) -> None:
        await self._add_source("evidence.txt", b"first")
        await self.session.commit()
        context = await self.builder.build(
            self.session,
            self.principal,
            self.system.id,
            self.system.working_version_id,
            self.storage,
        )
        first_message = FingerprintMessage(uuid4(), 1, "Initial answer")
        baseline = InputFingerprint.build(context, [first_message])

        self.assertNotEqual(
            baseline,
            InputFingerprint.build(
                replace(context, state_hash="a" * 64),
                [first_message],
            ),
        )
        self.assertNotEqual(
            baseline,
            InputFingerprint.build(
                context,
                [first_message, FingerprintMessage(uuid4(), 2, "New answer")],
            ),
        )
        self.assertNotEqual(
            baseline,
            InputFingerprint.build(
                replace(context, selected_artifact_ids=()),
                [first_message],
            ),
        )
        self.assertEqual(baseline, InputFingerprint.build(context, [first_message]))

    async def _add_source(
        self,
        filename: str,
        content: bytes,
        *,
        version_id: UUID | None = None,
        scan_status: ArtifactScanStatus = ArtifactScanStatus.CLEAN,
        classification: ArtifactClassification = ArtifactClassification.INTERNAL,
    ) -> Artifact:
        extension = "." + filename.rsplit(".", 1)[-1].lower()
        artifact = Artifact(
            system_id=self.system.id,
            introduced_in_version_id=version_id or self.system.working_version_id,
            origin_message_id=None,
            source_category_id=self.category.id,
            created_by_id=self.principal.user_id,
            kind="source_document",
            ingestion_method="upload",
            original_filename=filename,
            media_type=self._media_type(extension),
            file_extension=extension,
            scan_status=scan_status,
            extraction_status=ArtifactExtractionStatus.PENDING,
            artifact_revision=1,
            classification=classification,
            uploaded_at=datetime.now(UTC)
            + timedelta(microseconds=len(self.storage_values)),
        )
        self.session.add(artifact)
        await self.session.flush()
        await self._add_object(artifact.id, content)
        return artifact

    async def _add_object(
        self,
        artifact_id: UUID,
        content: bytes,
        *,
        created_at: datetime | None = None,
    ) -> ArtifactObject:
        object_id = uuid4()
        object_key = f"memory/{object_id}"
        self.storage_values[object_key] = content
        artifact_object = ArtifactObject(
            id=object_id,
            artifact_id=artifact_id,
            container_name="memory",
            object_key=object_key,
            blob_version_id=str(uuid4()),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            content_type="application/octet-stream",
            size_bytes=len(content),
            storage_status=ArtifactStorageStatus.AVAILABLE,
            created_at=created_at or datetime.now(UTC),
        )
        self.session.add(artifact_object)
        await self.session.flush()
        return artifact_object

    def _config(self, **updates) -> GeminiConfig:
        values = {
            "_env_file": None,
            "APP_ENVIRONMENT": "development",
            "GEMINI_ALLOW_UNSCANNED_SOURCES_IN_DEVELOPMENT": True,
        }
        values.update(updates)
        return GeminiConfig(**values)

    @staticmethod
    def _docx_bytes() -> bytes:
        document = Document()
        document.add_paragraph("Requirement paragraph")
        table = document.add_table(rows=1, cols=1)
        table.cell(0, 0).text = "table value"
        document.add_paragraph("Next section")
        output = BytesIO()
        document.save(output)
        return output.getvalue()

    @staticmethod
    def _xlsx_bytes() -> bytes:
        workbook = Workbook()
        visible = workbook.active
        visible.title = "Visible"
        visible.append(["lead_id", "score"])
        visible.append([7, 0.8])
        hidden = workbook.create_sheet("Hidden")
        hidden.sheet_state = "hidden"
        hidden.append(["hidden value"])
        output = BytesIO()
        workbook.save(output)
        return output.getvalue()

    @staticmethod
    def _pptx_bytes() -> bytes:
        presentation = Presentation()
        slide = presentation.slides.add_slide(presentation.slide_layouts[5])
        slide.shapes.title.text = "Journey design"
        table = slide.shapes.add_table(1, 1, 0, 0, 1_000_000, 500_000).table
        table.cell(0, 0).text = "table cell"
        output = BytesIO()
        presentation.save(output)
        return output.getvalue()

    @staticmethod
    def _xls_bytes() -> bytes:
        return b"""<?xml version="1.0"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
  <Worksheet ss:Name="Visible"><Table><Row>
    <Cell><Data ss:Type="String">legacy field</Data></Cell>
    <Cell><Data ss:Type="Number">42</Data></Cell>
  </Row></Table></Worksheet>
  <Worksheet ss:Name="Hidden" ss:Visible="SheetHidden"><Table><Row>
    <Cell><Data ss:Type="String">hidden legacy value</Data></Cell>
  </Row></Table></Worksheet>
</Workbook>"""

    @staticmethod
    def _suspicious_docx_bytes() -> bytes:
        output = BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "A" * (2 * 1024 * 1024))
        return output.getvalue()

    @staticmethod
    def _vsdx_bytes() -> bytes:
        output = BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            archive.writestr(
                "visio/pages/page1.xml",
                '<?xml version="1.0"?><PageContents '
                'xmlns="http://schemas.microsoft.com/office/visio/2012/main">'
                "<Shapes><Shape><Text>Lead source</Text></Shape></Shapes>"
                "</PageContents>",
            )
        return output.getvalue()

    @staticmethod
    def _media_type(extension: str) -> str:
        return {
            ".pdf": "application/pdf",
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".html": "text/html",
            ".htm": "text/html",
            ".csv": "text/csv",
            ".json": "application/json",
            ".docx": (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            ),
            ".xlsx": (
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ),
            ".pptx": (
                "application/vnd.openxmlformats-officedocument."
                "presentationml.presentation"
            ),
            ".vsdx": "application/vnd.ms-visio.drawing.main+xml",
            ".vtt": "text/vtt",
            ".srt": "application/x-subrip",
        }.get(extension, "application/octet-stream")
