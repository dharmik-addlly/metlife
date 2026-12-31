"""Exercise the upload preview without relying on an external provider."""

import unittest
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from openpyxl import Workbook

from core.v1.api.source.artifact_api import preview_artifact
from core.v1.services.context.source_extractors import (
    SourceExtractionError,
    extract_source,
)
from core.v1.services.source import ArtifactService
from core.v1.services.source.preview import extract_preview
from utils.v1.enum import ArtifactScanStatus, ArtifactStorageStatus


class ArtifactPreviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_workbook_preserves_visible_worksheets_and_empty_cells(self):
        book = Workbook()
        tasks = book.active
        tasks.title = "Tasks"
        tasks.append(["ID", "Description", "Date", "Complete"])
        tasks.append([7, None, datetime(2026, 12, 30, 12), False])
        tasks["A2"].number_format = "000"
        tasks.append([8, "Notes\tA\nB"])
        book.create_sheet("Private").sheet_state = "hidden"
        book.create_sheet("Other").append(["Header", "Formula"])
        book["Other"].append(["Literal", "=SUM(A1:A2)"])
        output = BytesIO()
        book.save(output)
        data = output.getvalue()

        async def stream(_key):
            yield data

        artifact = SimpleNamespace(
            kind="source_document",
            scan_status=ArtifactScanStatus.CLEAN,
            original_filename="Todo.xlsx",
        )
        obj = SimpleNamespace(
            storage_status=ArtifactStorageStatus.AVAILABLE,
            object_key="key",
            content_type="application/octet-stream",
        )
        with patch.object(
            ArtifactService,
            "_visible_artifact_row",
            AsyncMock(return_value=(artifact, None, obj, False, False)),
        ):
            result = await preview_artifact(
                uuid4(), uuid4(), None, None, SimpleNamespace(stream=stream)
            )
        self.assertEqual([sheet.name for sheet in result.sheets], ["Tasks", "Other"])
        self.assertEqual(
            result.sheets[0].columns, ["ID", "Description", "Date", "Complete"]
        )
        self.assertEqual(
            result.sheets[0].rows,
            [
                ["007", "", "2026-12-30T12:00:00", "false"],
                ["8", "Notes\tA\nB", "", ""],
            ],
        )
        self.assertEqual(result.sheets[1].rows, [["Literal", "=SUM(A1:A2)"]])
        self.assertEqual(
            result.text, extract_source("Todo.xlsx", data, max_output_characters=40000)
        )

    def test_csv_retains_quoted_cells_empty_headers_and_ragged_rows(self):
        data = b'\xef\xbb\xbfid,,notes\r\n1,,"first,\nsecond"\r\n2,ok'
        result = extract_preview("sample.csv", data)
        self.assertEqual(result.sheets[0].columns, ["id", "Column 2", "notes"])
        self.assertEqual(
            result.sheets[0].rows, [["1", "", "first,\nsecond"], ["2", "ok", ""]]
        )
        self.assertEqual(
            result.text, extract_source("sample.csv", data, max_output_characters=40000)
        )

    def test_bounds_and_unchanged_text_only_contract(self):
        sheet = extract_preview("many.csv", b"header\n" + b"value\n" * 1000).sheets[0]
        self.assertTrue(sheet.truncated)
        self.assertEqual(len(sheet.rows), 250)
        wide = extract_preview("wide.csv", b"column," * 90).sheets[0]
        self.assertTrue(wide.truncated)
        self.assertEqual(len(wide.columns), 80)
        long = extract_preview("long.csv", b"header\n" + b"x" * 50000)
        self.assertTrue(long.sheets[0].truncated)
        self.assertLessEqual(len(long.text), 40000)
        self.assertEqual(
            extract_preview("a.md", b"# Task").model_dump(exclude_none=True),
            {"text": "# Task"},
        )
        with self.assertRaises(SourceExtractionError):
            extract_preview("bad.xlsx", b"not a workbook")
