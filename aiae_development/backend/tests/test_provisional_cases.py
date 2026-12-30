"""Exercise evidence selection and private story drafting without a network."""

import json
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import IndexedContextReview
from core.v1.services.agents.runtime.schemas import ContextPackageOutput
from core.v1.services.context.package_draft import ProvisionalDraft, generate_draft
from core.v1.services.context.package_revision import acceptance_cases, present_case_ids
from core.v1.services.context.provisional_cases import result_tables
from tests.agent_stream_results import _agent_result
from utils.v1.errors import ProviderUnavailableError


class ProvisionalCaseTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.doc = AISource(
            uuid4(),
            "policy.txt",
            "business_requirements",
            "text/plain",
            "Keep receipts.\n" + "Some context.\n" * 1000,
        )
        self.sheet = AISource(
            uuid4(),
            "samples.xlsx",
            "data_sample",
            "text/plain",
            "Worksheet: Tests\nRow 3\tID\tExpected\tRoute\tCopy\tComments\n"
            "Row 4\tEX-1\tWait\t\tJA\tprivate\nRow 5\tEX-2\tPass\tA9\tEN\tprivate\n"
            "Worksheet: Archive\nRow 4\tEX-1\tOther\t\tJA",
        )
        self.request = AIRequest(
            "Draft",
            (),
            (self.doc, self.sheet),
            ContextPackageOutput,
            "fixture",
            "test",
            "low",
        )
        self.draft = ProvisionalDraft(
            sections=[dict(heading="History", retain=[1], blocks=[])],
            settled_stories=[
                dict(
                    heading="History",
                    story="As a user I can view receipts.",
                    scenario="A receipt remains after a retry.",
                )
            ],
            case_tables=[
                dict(
                    source_reference="S2",
                    worksheet="Tests",
                    header_row=3,
                    first_row=4,
                    last_row=5,
                    id_column="ID",
                    columns=["Expected", "Route", "Copy"],
                    heading="Examples",
                )
            ],
        )

    async def test_answered_and_recovery_drafts_preserve_exact_worksheet_cases(self):
        for recovery in (False, True):
            with self.subTest(recovery=recovery):

                async def respond(request):
                    self.assertIn("case_tables", request.response_schema.model_fields)
                    self.assertIn("case_tables", request.system_instruction)
                    sections = (
                        [dict(heading="History", statements=[])]
                        if request.recovery
                        else self.draft.sections
                    )
                    return _agent_result(
                        request.response_schema(
                            sections=sections, case_tables=self.draft.case_tables
                        ),
                        "reply",
                    )

                provider = AsyncMock()
                provider.generate.side_effect = respond
                result = await generate_draft(
                    provider, replace(self.request, recovery=recovery), ()
                )
                provider.generate.assert_awaited_once()
                self.assertIs(type(result.output), ContextPackageOutput)
                self.assertEqual(
                    set(
                        acceptance_cases(
                            self.request.sources, result.output.source_inventory
                        )
                    ),
                    {"EX-1", "EX-2"},
                )
                self.assertNotIn("private", result.output.model_dump_json())
                self.assertNotIn("case_tables", result.output.model_dump_json())
                self.assertEqual(
                    result.output.sections[-1].statements[1].text,
                    "EX-2: Expected: Pass · Route: A9 · Copy: EN",
                )

    async def test_recovery_preserves_omitted_worksheet_and_role_default(self):
        sheet = replace(
            self.sheet,
            content=(
                "Worksheet: Checks\n"
                "Row 3\tID\tAction\tExpected outcome\tVerdict\tNotes\n"
                "Row 4\tEX-1\tStart\tWait\n"
                "Row 5\tEX-2\tFinish\tDone"
            ),
        )
        doc = replace(
            self.doc,
            content="Auditor\tRead reports. This is the default for new accounts.",
        )
        request = replace(self.request, sources=(doc, sheet), recovery=True)
        provider = AsyncMock()

        async def respond(sent):
            return _agent_result(
                sent.response_schema(
                    sections=[
                        dict(
                            heading="Rights",
                            statements=[
                                dict(
                                    text="Permission",
                                    classification="supported",
                                    permission=dict(
                                        role="Auditor", action="Read", scope="reports"
                                    ),
                                    source_references=[str(doc.artifact_id)],
                                )
                            ],
                        )
                    ],
                    case_tables=[],
                ),
                "reply",
            )

        provider.generate.side_effect = respond
        result = await generate_draft(provider, request, ())
        rows = acceptance_cases(request.sources, result.output.source_inventory)
        self.assertEqual(set(rows), {"EX-1", "EX-2"})
        self.assertEqual(present_case_ids(result.output, rows), set(rows))
        self.assertIn("default for new accounts", result.output.model_dump_json())
        self.assertNotIn("private", result.output.model_dump_json())
        provider.generate.assert_awaited_once()

    def result_sheet(self):
        return replace(
            self.sheet,
            content="Worksheet: Checks\nRow 1\tID\tAction\tExpected outcome\tVerdict\n"
            + "\n".join(
                f"Row {i + 1}\tEX-{i}\tOpen the selected record and save\t"
                f"Keep exactly one receipt for the original version of example {i}"
                for i in range(1, 21)
            ),
        )

    async def test_exact_result_review_escalates_retries_and_changed_rows(self):
        sheet = self.result_sheet()
        package = next(iter(result_tables((sheet,)).values()))
        request = replace(self.request, sources=(sheet,))
        provider = AsyncMock()

        async def generate(sent):
            visible = json.loads(sent.sources[-1].content)["sections"][0]["statements"]
            matches = [
                dict(ref=row["ref"], evidence=f"EX-{i}")
                for i, row in enumerate(visible, 1)
            ]
            if provider.generate.await_count == 1:
                matches.pop()
            return _agent_result(
                IndexedContextReview(matches=matches, gaps=[], decision_checks=[]),
                "review",
            )

        provider.generate.side_effect = generate

        async def review(*, parallel=True, level="medium"):
            await review_artifact(
                provider,
                request,
                package,
                review_instruction="Review all examples.",
                require_candidate_quotes=True,
                include_generation_contract=False,
                thinking_level=level,
                allow_standard_passage_review=parallel,
            )
            return provider.generate.await_args.args[0].thinking_level

        with (
            patch.object(gemini_config, "APP_ENVIRONMENT", "development"),
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"),
        ):
            with self.assertLogs(
                "core.v1.services.agents.runtime.quality_review", "WARNING"
            ):
                self.assertEqual(await review(), "medium")
            self.assertEqual(
                provider.generate.await_args_list[0].args[0].thinking_level, "low"
            )
            self.assertEqual(await review(level="high"), "high")
            self.assertEqual(await review(parallel=False), "medium")
            with patch.object(gemini_config, "APP_ENVIRONMENT", "production"):
                self.assertEqual(await review(), "medium")
            package.sections[0].statements[0].text += " Additional step."
            self.assertEqual(await review(), "medium")

    async def test_large_result_review_keeps_explicit_verdicts_and_original_quotes(
        self,
    ):
        sheet = self.result_sheet()
        package = next(iter(result_tables((sheet,)).values()))
        rows = package.sections[0].statements
        rows[-1].text += " Check again."
        request = replace(self.request, sources=(sheet,))
        provider = AsyncMock()

        async def generate(sent):
            self.assertIs(sent.response_schema, IndexedContextReview)
            self.assertIn(sheet.content, sent.sources[0].content)
            visible = json.loads(sent.sources[-1].content)["sections"][0]["statements"]
            self.assertEqual(visible[0]["result_id"], "EX-1")
            self.assertNotIn("text", visible[0])
            self.assertEqual(visible[-1]["text"], rows[-1].text)
            matches = [
                dict(ref=row["ref"], evidence=f"EX-{i} receipt")
                for i, row in enumerate(visible, 1)
            ]
            gaps = []
            if error == "missing":
                matches.pop()
            if error == "wrong owner":
                matches[0]["ref"] = matches[1]["ref"]
            if error == "conflict":
                gaps.append(
                    dict(
                        status="conflict",
                        evidence="EX-20 source",
                        issue="Unexpected second check",
                        location="Checks",
                        correction="Remove second check",
                        severity="material",
                        confidence="high",
                    )
                )
            return _agent_result(
                IndexedContextReview(matches=matches, gaps=gaps, decision_checks=[]),
                "review",
            )

        provider.generate.side_effect = generate
        options = dict(
            review_instruction="Check every source and case.",
            require_candidate_quotes=True,
            include_generation_contract=False,
            retry_invalid_response=False,
        )
        for error in ("missing", "wrong owner", "conflict"):
            expected = (
                QualityReviewError
                if error == "conflict"
                else InvalidReviewResponseError
            )
            with self.subTest(error=error), self.assertRaises(expected):
                await review_artifact(provider, request, package, **options)
        error = None
        result = await review_artifact(provider, request, package, **options)
        self.assertEqual(
            [r.candidate_quote for r in result.output.coverage],
            [r.text for r in rows],
        )

    def test_role_default_column_keeps_verbatim_scope(self):
        from core.v1.services.context.package_draft import retain_role_defaults

        doc = replace(self.doc, content="Role\tDefault\nAuditor\tNew teams only")
        package = ContextPackageOutput.model_validate(
            {
                "sections": [
                    {
                        "heading": "Access",
                        "statements": [
                            {
                                "text": "Permission",
                                "classification": "supported",
                                "source_references": [str(doc.artifact_id)],
                                "permission": {
                                    "role": "Auditor",
                                    "action": "Read",
                                    "scope": "Reports",
                                },
                            }
                        ],
                    }
                ]
            }
        )
        retain_role_defaults(package, (doc,))
        retain_role_defaults(package, (doc,))
        self.assertEqual(len(package.sections[0].statements), 2)
        self.assertIn("New teams only", package.sections[0].statements[1].text)

    def test_repaired_or_resumed_draft_keeps_original_results(self):
        from core.v1.services.context.context_package_service import (
            _preserve_source_rows,
        )

        sheet = replace(
            self.sheet,
            content=(
                "Worksheet: Results\nRow 1\tID\tExpected result\tVerdict\n"
                "Row 2\tT1\tPass\nRow 3\tT2\tReject"
            ),
        )
        request = replace(self.request, sources=(sheet,))
        tables = result_tables(request.sources)
        draft = ContextPackageOutput(
            sections=[
                dict(
                    heading="Results",
                    statements=[
                        dict(
                            text="T1: Reject",
                            classification="supported",
                            source_references=[str(sheet.artifact_id)],
                        )
                    ],
                )
            ]
        )
        original = _agent_result(draft, "repaired")
        corrected = _preserve_source_rows(original, request, tables)
        self.assertEqual(
            [row.text for row in corrected.output.sections[0].statements],
            ["T1: Expected result: Pass", "T2: Expected result: Reject"],
        )
        self.assertEqual(draft.sections[0].statements[0].text, "T1: Reject")
        self.assertIs(_preserve_source_rows(corrected, request, tables), corrected)
        self.assertIs(_preserve_source_rows(original, request, None), original)
        for unsafe in (
            "Row 2\tT1\tPass\tObserved",
            "Row 2\tT2\tPass",
            "Row 2\tT1\tPass\nRow 2\tT1\tPass",
        ):
            with self.subTest(unsafe=unsafe):
                source = replace(
                    sheet, content=sheet.content.replace("Row 2\tT1\tPass", unsafe)
                )
                self.assertFalse(result_tables((source,)))

    async def test_one_draft_preserves_exact_examples_and_private_scenarios(self):
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(self.draft, "early")
        starters = {}
        result = await generate_draft(provider, self.request, (), starters=starters)
        provider.generate.assert_awaited_once()
        self.assertIs(
            provider.generate.await_args.args[0].response_schema, ProvisionalDraft
        )
        self.assertEqual(
            starters,
            {
                result.output.sections[0].model_dump_json(): (
                    "As a user I can view receipts.",
                    "A receipt remains after a retry.",
                )
            },
        )
        self.assertNotIn("As a user", result.output.model_dump_json())
        self.assertNotIn("private", result.output.model_dump_json())
        rows = acceptance_cases(self.request.sources, result.output.source_inventory)
        self.assertEqual(
            rows, {"EX-1": "EX-1\tWait\t\tJA", "EX-2": "EX-2\tPass\tA9\tEN"}
        )
        self.assertEqual(present_case_ids(result.output, rows), set(rows))
        self.assertEqual(
            result.output.sections[1].statements[0].text,
            "EX-1: Expected: Wait · Copy: JA",
        )
        self.assertEqual(
            result.output.sections[1].statements[1].source_references,
            [str(self.sheet.artifact_id)],
        )

    async def test_ambiguous_or_incomplete_evidence_fails_before_publishing(self):
        for change in (
            {"worksheet": "Missing"},
            {"header_row": 4},
            {"last_row": 6},
            {"columns": ["Route"]},
            {"source_reference": "S1"},
            {"id_column": "missing"},
            {"columns": ["Expected", "Expected"]},
            {"first_row": 0},
        ):
            with self.subTest(change=change):
                draft = self.draft.model_copy(deep=True)
                draft.case_tables[0] = draft.case_tables[0].model_copy(update=change)
                provider = AsyncMock()
                provider.generate.return_value = _agent_result(draft, "early")
                with self.assertRaises(ProviderUnavailableError):
                    await generate_draft(provider, self.request, (), starters={})
        for content in (
            self.sheet.content.replace("EX-2", "EX-1"),
            self.sheet.content + "\nWorksheet: Tests\n",
            self.sheet.content.replace("Row 5", "Row 4"),
        ):
            provider = AsyncMock()
            provider.generate.return_value = _agent_result(self.draft, "early")
            request = replace(
                self.request, sources=(self.doc, replace(self.sheet, content=content))
            )
            with self.assertRaises(ProviderUnavailableError):
                await generate_draft(provider, request, (), starters={})
