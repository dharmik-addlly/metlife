"""Workbook profiles preserve evidence and fall back for ambiguous layouts."""

import asyncio
import hashlib
import unittest
from dataclasses import replace
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from openpyxl import Workbook

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.context.sample_profiles import SampleScan
from core.v1.services.context.source_context_builder import (
    SourceContext,
    SourceObjectIdentity,
)
from core.v1.services.context.source_extractors import extract_source
from core.v1.services.data_design.tabular_evidence import (
    DocumentLayout,
    SheetLayout,
    WorkbookLayout,
    _from_observations,
    _profile,
    prepare_workbooks,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from utils.v1.enum import ArtifactClassification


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
    def test_final_row_duplicate_and_leading_zero_identifiers_are_retained(self):
        rows = [["reference", "outcome"]]
        rows.extend([[f"{n:06d}", "allowed"] for n in range(1, 2000)])
        rows.append(["000001", None])
        scan = SampleScan()
        text = extract_source(
            "sample.xlsx",
            workbook_bytes(rows),
            max_output_characters=300_000,
            sample=scan,
        )
        (table,) = scan.observations()
        self.assertEqual(len(table.data_rows), 2000)
        self.assertEqual(table.columns[0].duplicate_count, 1)
        self.assertFalse(table.columns[0].candidate_identifier)
        self.assertEqual(table.columns[1].empty, 1)
        self.assertIn("000001", text)
        self.assertIn("001999", text)

    def test_text_and_reused_profile_preserve_numeric_format_and_formula(self):
        book = Workbook()
        sheet = book.active
        sheet.append(["Reference", "Rate", "Calculated"])
        sheet.append([12, 0.025, "=B2*2"])
        sheet["A2"].number_format = "000000"
        sheet["B2"].number_format = "0.000%"
        stream = BytesIO()
        book.save(stream)
        book.close()
        data = stream.getvalue()
        scan = SampleScan()
        text = extract_source(
            "sample.xlsx", data, max_output_characters=10_000, sample=scan
        )
        self.assertIn("000012", text)
        self.assertIn("=B2*2", text)
        layout = WorkbookLayout(sheets=[SheetLayout(sheet=sheet.title, header_row=1)])
        cached = _from_observations(scan.observations(), layout)
        self.assertEqual(cached, _profile(data, layout))
        columns = cached["worksheets"][0]["columns"]
        self.assertEqual(columns[0]["observed_types"], {"integer": 1})
        self.assertEqual(columns[0]["number_formats"], ["000000"])
        self.assertEqual(columns[1]["number_formats"], ["0.000%"])
        self.assertEqual(columns[2]["observed_types"], {"formula (not evaluated)": 1})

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
    def workbook_context(self, filename, data, sheets):
        source = AISource(
            uuid4(),
            filename,
            "general_document",
            "application/octet-stream",
            "Original evidence",
        )
        identity = SourceObjectIdentity(
            source.artifact_id, uuid4(), hashlib.sha256(data).hexdigest()
        )
        context = SourceContext(
            uuid4(),
            "state",
            (source.artifact_id,),
            (source,),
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
        layout = DocumentLayout(
            profile_sufficient=True,
            sheets=[SheetLayout(sheet=name, header_row=1) for name in sheets],
        )
        provider = SimpleNamespace(
            generate=AsyncMock(return_value=SimpleNamespace(output=layout))
        )
        return context, session, storage, provider

    async def test_impossible_tables_keep_all_evidence_without_a_layout_call(self):
        for rows in (
            [],
            [[None], ["name", "name"], ["a", "b"]],
            [["One heading"], ["Title", "Description"]],
            [["name", None, "date"], ["item", "key", "today"]],
            [[42], ["name"]],
        ):
            with self.subTest(rows=rows):
                data = workbook_bytes([["Valid"], [1]], rows or [[None]])
                inputs = self.workbook_context("rules.xlsx", data, ("Records", "Notes"))
                context, session, _, provider = inputs
                for _ in range(2):
                    prepared = await prepare_workbooks(*inputs)
                    self.assertEqual(prepared.sources, context.sources)
                provider.generate.assert_not_awaited()
                session.get.assert_awaited_once()

    async def test_ambiguous_purpose_and_late_overflow_still_require_full_checks(self):
        data = workbook_bytes([[None], ["Valid"], *[[i] for i in range(10)], [1, 2]])
        inputs = self.workbook_context("rules.xlsx", data, ("Records",))
        provider = inputs[3]
        provider.generate.return_value.output.sheets[0].header_row = 2
        prepared = await prepare_workbooks(*inputs)
        self.assertEqual(prepared.sources, inputs[0].sources)
        provider.generate.assert_awaited_once()

    async def test_acceptance_plan_stays_document_on_fresh_and_cached_layouts(self):
        # A layout model can correctly locate every header and still mistake
        # a test plan and its supporting rules for records to import.
        data = workbook_bytes(
            [
                ["Scenario", "Expected result", "Actual result", "Status"],
                ["Opt out", "No contact", None, "Pending"],
            ],
            [["Route", "Rule"], ["S1", "Check permission"]],
        )
        context, session, storage, provider = self.workbook_context(
            "acceptance_tests.xlsx", data, ("Records", "Notes")
        )
        provider.generate.return_value.output.profile_sufficient = False
        for _ in range(2):
            prepared = await prepare_workbooks(context, session, storage, provider)
            self.assertEqual(prepared.sources, context.sources)
        provider.generate.assert_awaited_once()

        sample = replace(context.sources[0], category="data_sample")
        prepared = await prepare_workbooks(
            replace(context, sources=(sample,)), session, storage, provider
        )
        self.assertEqual(prepared.sources[0].category, "tabular_profile")
        self.assertNotIn("Opt out", prepared.sources[0].content)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_document_meaning_comes_from_the_layout_call(self):
        for title, columns, sufficient in [
            ("Test.xlsx", ["Scenario", "Expected result", "Actual result"], True),
            ("Modèle.xlsx", ["Cas", "Règle", "Résultat"], False),
        ]:
            context, session, storage, provider = self.workbook_context(
                title, workbook_bytes([columns, ["a", "b", "c"]]), ("Records",)
            )
            provider.generate.return_value.output.profile_sufficient = sufficient
            prepared = await prepare_workbooks(context, session, storage, provider)
            self.assertEqual(
                prepared.sources[0].category == "tabular_profile", sufficient
            )
            provider.generate.assert_awaited_once()
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, DocumentLayout
            )

    async def test_independent_workbooks_overlap_but_database_reads_do_not(self):
        data = workbook_bytes([["ID"], [1]])
        context, session, storage, provider = self.workbook_context(
            "first.xlsx", data, ("Records",)
        )
        second = replace(
            context.sources[0], artifact_id=uuid4(), display_name="second.xlsx"
        )
        identity = replace(
            context.object_identities[0],
            artifact_id=second.artifact_id,
            object_id=uuid4(),
        )
        context = replace(
            context,
            sources=(*context.sources, second),
            object_identities=(*context.object_identities, identity),
        )
        both = asyncio.Event()
        reading = False

        async def load(*args):
            nonlocal reading
            self.assertFalse(reading)
            reading = True
            await asyncio.sleep(0)
            reading = False
            return SimpleNamespace(object_key="original")

        async def generate(request):
            if provider.generate.await_count == 2:
                both.set()
            await asyncio.wait_for(both.wait(), 2)
            return provider.generate.return_value

        session.get.side_effect = load
        provider.generate.side_effect = generate
        result = await prepare_workbooks(context, session, storage, provider)
        self.assertEqual(
            [s.artifact_id for s in result.sources],
            [s.artifact_id for s in context.sources],
        )

    async def test_fourth_workbook_starts_before_slowest_of_first_three_finishes(self):
        context, session, storage, provider = self.workbook_context(
            "records.xlsx", workbook_bytes([["ID"], [1]]), ("Records",)
        )
        sources = tuple(
            replace(context.sources[0], artifact_id=uuid4(), display_name=f"{i}.xlsx")
            for i in range(4)
        )
        context = replace(
            context,
            sources=sources,
            object_identities=tuple(
                replace(context.object_identities[0], artifact_id=s.artifact_id)
                for s in sources
            ),
        )
        finished = asyncio.Event()

        async def generate(request):
            if provider.generate.await_count == 1:
                await asyncio.wait_for(finished.wait(), 2)
            elif provider.generate.await_count == 4:
                finished.set()
            return provider.generate.return_value

        provider.generate.side_effect = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            result = await prepare_workbooks(context, session, storage, provider)
        self.assertEqual(
            [s.artifact_id for s in result.sources], [s.artifact_id for s in sources]
        )

    async def test_profile_reused_and_changed_upload_invalidates_it(self):
        data = workbook_bytes([["ID"], [1]])
        context, session, storage, provider = self.workbook_context(
            "UAT_records.xlsx", data, ("Records",)
        )
        first = await prepare_workbooks(context, session, storage, provider)
        self.assertEqual(first.sources[0].category, "tabular_profile")
        second = await prepare_workbooks(context, session, storage, provider)
        self.assertEqual(first.sources, second.sources)
        self.assertEqual(provider.generate.await_count, 1)
        data = workbook_bytes([["ID"], [1], [2]])
        storage.values["original"] = data
        changed = replace(
            context,
            object_identities=(
                replace(
                    context.object_identities[0],
                    checksum_sha256=hashlib.sha256(data).hexdigest(),
                ),
            ),
        )
        third = await prepare_workbooks(changed, session, storage, provider)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertNotEqual(first.sources[0].content, third.sources[0].content)
