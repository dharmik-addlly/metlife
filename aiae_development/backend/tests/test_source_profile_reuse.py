"""Data Design can reuse only complete, still-authorized Clarification evidence."""

import hashlib
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.context import source_context_builder as source_builder
from core.v1.services.context.context_records import save_clarification_record
from core.v1.services.context.large_source_evidence import LargeSourceEvidence
from core.v1.services.context.sample_profiles import SampleScan
from core.v1.services.context.source_context_builder import (
    SourceContextBuilder,
    _SourceMetadata,
)
from core.v1.services.data_design import tabular_evidence as tables
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.test_tabular_evidence import workbook_bytes
from utils.v1.enum import (
    ArtifactClassification,
    ArtifactScanStatus,
    ArtifactStorageStatus,
)
from utils.v1.errors import BadRequestError


class SourceProfileTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.version = uuid4()
        self.storage = MemoryArtifactStorage()
        self.provider = AsyncMock()
        self.builder = SourceContextBuilder()
        self.session = SimpleNamespace(
            new=[],
            dirty=[],
            deleted=[],
            in_transaction=lambda: False,
            get=AsyncMock(return_value=SimpleNamespace(object_key="data.xlsx")),
            execute=AsyncMock(),
            commit=AsyncMock(),
        )
        self.access = self.enterContext(
            patch.object(
                source_builder.ConversationScopeService, "load_visible", new=AsyncMock()
            )
        )
        self.metadata = []
        self.enterContext(
            patch.object(
                self.builder,
                "_load_metadata",
                new=AsyncMock(return_value=self.metadata),
            )
        )
        self.add(
            "records.csv", b"id,city,flag\n001,Tokyo,x\n002,Tokyo,\n003,Yokohama,x"
        )

    def add(self, key, data):
        self.storage.values[key] = data
        self.metadata.append(
            _SourceMetadata(
                uuid4(),
                key,
                "data_sample",
                "application/octet-stream",
                "." + key.rsplit(".", 1)[1],
                ArtifactScanStatus.CLEAN,
                ArtifactClassification.INTERNAL,
                None,
                uuid4(),
                key,
                hashlib.sha256(data).hexdigest(),
                len(data),
                ArtifactStorageStatus.AVAILABLE,
            )
        )

    async def load(self, *, defer=False):
        return await self.builder.build(
            self.session,
            None,
            uuid4(),
            self.version,
            self.storage,
            [s.artifact_id for s in self.metadata],
            large_corpus=True,
            defer_content=defer,
            reuse_clarification=not defer,
        )

    async def capture(self):
        context = await LargeSourceEvidence.prepare(
            await self.load(defer=True),
            self.provider,
            self.storage,
            purpose="clarification",
        )
        await save_clarification_record(self.storage, context, [])
        return context

    async def test_reuse_keeps_all_rows_and_bypasses_reopening_a_narrative_workbook(
        self,
    ):
        self.add(
            "data.xlsx",
            workbook_bytes(
                [
                    ["Instructions"],
                    ["Check both columns."],
                    ["ID", "Active"],
                    [1, True],
                    [2, False],
                ]
            ),
        )
        before = await self.capture()
        with (
            patch.object(source_builder, "extract_source") as extract,
            patch.object(tables, "_preview") as preview,
        ):
            loaded = await self.load()
            after = await tables.prepare_workbooks(
                loaded, self.session, self.storage, self.provider
            )
        self.assertEqual(before.sources, after.sources)
        self.assertEqual(self.access.await_count, 2)
        extract.assert_not_called()
        preview.assert_not_called()
        self.session.get.assert_not_awaited()
        self.provider.generate.assert_not_awaited()
        csv, book = [
            loaded.sample_profiles[str(item.artifact_id)][0] for item in self.metadata
        ]
        self.assertEqual(csv.data_rows, [2, 3, 4])
        self.assertTrue(csv.columns[0].candidate_identifier)
        self.assertEqual(csv.columns[0].observed_types, {"text": 3})
        self.assertEqual(csv.columns[1].duplicate_count, 1)
        self.assertFalse(csv.columns[1].candidate_identifier)
        self.assertEqual(csv.columns[2].empty, 1)
        self.assertNotIn("Tokyo", csv.model_dump_json())
        self.assertTrue(book.preserve_document)
        self.assertEqual(book.sheet, "Records")
        self.assertEqual(book.candidate_header_row, 3)
        self.assertEqual(book.data_rows, [4, 5])
        self.assertEqual(book.columns[1].observed_types, {"boolean": 2})

    async def test_existing_model_still_classifies_an_unambiguous_profile(self):
        content = workbook_bytes(
            [["Record", "Active"], [1, True], [2, None], [3, False]]
        )
        self.add("data.xlsx", content)
        await self.capture()
        context = await self.load()
        layout = tables.WorkbookLayout(
            sheets=[tables.SheetLayout(sheet="Records", header_row=1)]
        )
        self.provider.generate.return_value.output = layout
        expected = tables._profile(content, layout)
        with patch.object(tables, "_profile") as rescan:
            result = await tables.prepare_workbooks(
                context, self.session, self.storage, self.provider
            )
        rescan.assert_not_called()
        self.provider.generate.assert_awaited_once()
        self.assertEqual(json.loads(result.sources[1].content), expected)
        self.assertEqual(result.sources[0], context.sources[0])

    async def test_integrity_change_or_scan_rejection_still_blocks(self):
        await self.capture()
        key = self.metadata[0].object_key
        self.storage.values[key] = self.storage.values[key].replace(b"001", b"999")
        with self.assertRaises(BadRequestError):
            await self.load()
        self.metadata[0] = replace(
            self.metadata[0], scan_status=ArtifactScanStatus.REJECTED
        )
        with self.assertRaises(BadRequestError):
            await self.load()

    async def test_changed_identity_and_corrupt_record_fall_back_to_extraction(self):
        initial = await self.capture()
        self.metadata[0] = replace(self.metadata[0], object_id=uuid4())
        with patch.object(
            source_builder, "extract_source", wraps=source_builder.extract_source
        ) as extract:
            self.assertEqual((await self.load()).sources, initial.sources)
            extract.assert_called_once()
        await self.capture()
        for key in self.storage.values:
            if key.endswith(".json"):
                self.storage.values[key] = b"broken"
        self.assertEqual((await self.load()).sample_profiles, {})

    def test_never_profile_partial_or_ragged_unbounded_samples(self):
        sample = SampleScan()
        sample.add(None, 1, ["id"])
        sample.add(None, 2, [None] * 50_001)
        self.assertEqual(sample.observations(), [])
