"""Workbook profiles preserve evidence and fall back for ambiguous layouts."""

import unittest
from io import BytesIO

from openpyxl import Workbook

from core.v1.services.data_design.tabular_evidence import (
    SheetLayout,
    WorkbookLayout,
    _profile,
)


def workbook_bytes(rows, extra=None):
    book = Workbook()
    book.active.title = "Records"
    for row in rows:
        book.active.append(row)
    if extra:
        sheet = book.create_sheet("Notes")
        for row in extra:
            sheet.append(row)
    stream = BytesIO()
    book.save(stream)
    book.close()
    return stream.getvalue()


class TabularEvidenceTests(unittest.TestCase):
    def test_all_rows_counted_without_customer_values_or_inferred_policy(self):
        data = workbook_bytes(
            [
                ["record_id", "OPT_IN", "contact"],
                [1, True, "person@example.invalid"],
                [2, False, None],
                [3, None, "another@example.invalid"],
            ]
        )
        profile = _profile(
            data, WorkbookLayout(sheets=[SheetLayout(sheet="Records", header_row=1)])
        )
        self.assertIsNotNone(profile)
        sheet = profile["worksheets"][0]
        self.assertEqual(sheet["data_rows"], 3)
        self.assertEqual(
            [col["name"] for col in sheet["columns"]],
            ["record_id", "OPT_IN", "contact"],
        )
        self.assertEqual(sheet["columns"][1]["observed_types"], {"boolean": 2})
        self.assertEqual(sheet["columns"][1]["empty"], 1)
        self.assertNotIn("person@example", str(profile))
        self.assertIn("consent meaning", profile["evidence_status"])

    def test_duplicate_or_blank_headers_and_overflow_preserve_raw_evidence(self):
        for rows in [
            [["ID", "ID"], [1, 2]],
            [["ID", None], [1, 2]],
            [["ID"], [1, "extra data"]],
            [["Rule: do not contact"], ["ID"], [1]],
        ]:
            with self.subTest(rows=rows):
                self.assertIsNone(
                    _profile(
                        workbook_bytes(rows),
                        WorkbookLayout(
                            sheets=[
                                SheetLayout(
                                    sheet="Records",
                                    header_row=1 if len(rows) == 2 else 2,
                                )
                            ]
                        ),
                    )
                )

    def test_narrative_or_missing_sheet_is_never_silently_dropped(self):
        data = workbook_bytes(
            [["ID"], [1]], [["Question", "Answer"], ["Consent?", "Unknown"]]
        )
        for layout in [
            WorkbookLayout(sheets=[SheetLayout(sheet="Records", header_row=1)]),
            WorkbookLayout(
                sheets=[
                    SheetLayout(sheet="Records", header_row=1),
                    SheetLayout(sheet="Notes", header_row=None),
                ]
            ),
        ]:
            self.assertIsNone(_profile(data, layout))

    def test_mixed_types_and_formula_are_not_claimed_as_one_semantic_type(self):
        profile = _profile(
            workbook_bytes([["value"], [1], ["001"], ["=1+2"]]),
            WorkbookLayout(sheets=[SheetLayout(sheet="Records", header_row=1)]),
        )
        self.assertEqual(
            profile["worksheets"][0]["columns"][0]["observed_types"],
            {"integer": 1, "text": 1, "formula (not evaluated)": 1},
        )


class TabularCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_profile_reused_and_changed_upload_invalidates_it(self):
        import hashlib
        from dataclasses import replace
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from uuid import uuid4

        from core.v1.services.agents.runtime.contracts import AIResult, AISource
        from core.v1.services.context.source_context_builder import (
            SourceContext,
            SourceObjectIdentity,
        )
        from core.v1.services.data_design.tabular_evidence import prepare_workbooks
        from tests.agent_stream_fakes import MemoryArtifactStorage
        from utils.v1.enum import ArtifactClassification

        data = workbook_bytes([["ID"], [1]])
        artifact_id = uuid4()
        identity = SourceObjectIdentity(
            artifact_id, uuid4(), hashlib.sha256(data).hexdigest()
        )
        context = SourceContext(
            uuid4(),
            "state",
            (artifact_id,),
            (
                AISource(
                    artifact_id,
                    "records.xlsx",
                    "general_document",
                    "application/octet-stream",
                    "raw",
                ),
            ),
            (),
            (),
            ArtifactClassification.INTERNAL,
            (identity,),
        )
        storage = MemoryArtifactStorage()
        storage.values["original"] = data
        session = SimpleNamespace(
            commit=AsyncMock(),
            get=AsyncMock(return_value=SimpleNamespace(object_key="original")),
        )
        provider = SimpleNamespace(
            generate=AsyncMock(
                return_value=AIResult(
                    WorkbookLayout(sheets=[SheetLayout(sheet="Records", header_row=1)]),
                    "fake",
                    "test",
                    1,
                    1,
                    1,
                    "x" * 64,
                )
            )
        )
        first = await prepare_workbooks(context, session, storage, provider)
        second = await prepare_workbooks(context, session, storage, provider)
        self.assertEqual(first.sources, second.sources)
        self.assertEqual(provider.generate.await_count, 1)
        data = workbook_bytes([["ID"], [1], [2]])
        storage.values["original"] = data
        changed = replace(
            context,
            object_identities=(
                replace(identity, checksum_sha256=hashlib.sha256(data).hexdigest()),
            ),
        )
        third = await prepare_workbooks(changed, session, storage, provider)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertNotEqual(first.sources[0].content, third.sources[0].content)
