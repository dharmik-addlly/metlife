"""Context draft compression must preserve evidence, grants and retry behavior."""

import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.budget import payload_components
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    SourceInventoryItem,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.context.package_draft import (
    DraftSection,
    PackageDraft,
    StatementGroup,
    WorkbookDraft,
    generate_draft,
)
from core.v1.services.context.package_passages import number_passages, project_passages
from core.v1.services.context.permission_repair import PermissionCorrections
from core.v1.services.context.source_extractors import label_untrusted_text
from core.v1.services.context.source_inventory import PreparedSource
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from tests.agent_stream_results import _agent_result
from utils.v1.errors import ProviderUnavailableError


class GroupedDraftTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.grant = dict(role="Manager", action="assign", scope="team only")
        self.payload = dict(
            classification="supported",
            source_references=["S2", "S3"],
            facts=["Keep approvals.", "Never duplicate a send."],
            permissions=[self.grant],
        )
        self.draft = PackageDraft(
            sections=[dict(heading="Policy", blocks=[self.payload])],
            source_inventory=[
                SourceInventoryItem(
                    source_reference="S2",
                    kind="need",
                    identifier="条項三",
                    quote="条項三 承認を記録する。",
                )
            ],
        )
        docs = tuple(
            AISource(
                uuid4(),
                str(i),
                "source_document",
                "text/plain",
                "x" * 6500 + "条項三 承認を記録する。",
            )
            for i in range(2)
        )
        self.request = AIRequest(
            "Draft", (), docs, ContextPackageOutput, "model", "version", "low"
        )

    async def test_workbook_scope_repair_preserves_every_other_row(self):
        book = replace(
            self.request.sources[0],
            display_name="checks.xlsx",
            content="Worksheet: Results\nRow 1\tID\tExpected outcome\tVerdict\n"
            "Row 2\tC-1\tNo changes\t",
        )
        request = replace(
            self.request,
            sources=(
                book,
                replace(self.request.sources[1], content="x" * 12001),
            ),
        )
        raw = self.draft.model_dump(mode="json")
        raw["case_tables"] = []
        grant = raw["sections"][0]["blocks"][0]["permissions"][0]
        grant["scope"] = "team only " * 25
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(raw), WorkbookDraft)
        error = rejected.exception
        error.input_token_count = 100
        provider = AsyncMock()
        provider.generate.side_effect = [
            error,
            _agent_result(
                PermissionCorrections(corrections=[{"index": 0, "scope": "team only"}]),
                "repair",
            ),
        ]
        answer_id = str(uuid4())
        result = await generate_draft(provider, request, (answer_id,))
        initial, repair = [call.args[0] for call in provider.generate.await_args_list]
        self.assertIs(initial.response_schema, WorkbookDraft)
        self.assertIs(repair.response_schema, PermissionCorrections)
        self.assertEqual(
            json.loads(repair.messages[-1].text)[0]["source_references"],
            [str(request.sources[1].artifact_id), answer_id],
        )
        self.assertNotIn("Keep approvals.", repair.messages[-1].text)
        self.assertEqual(result.input_token_count, 112)
        self.assertEqual(
            result.output.sections[0].statements[-1].permission.model_dump(), self.grant
        )
        self.assertEqual(
            result.output.sections[0].statements[0].text, "Keep approvals."
        )
        self.assertIn("C-1", result.output.model_dump_json())
        self.assertEqual(result.output.source_inventory[0].identifier, "条項三")
        provider.generate.side_effect = [
            error,
            _agent_result(
                PermissionCorrections(corrections=[{"index": 1, "scope": "team only"}]),
                "wrong",
            ),
        ]
        with self.assertRaises(StructuredResponseError):
            await generate_draft(provider, request, (answer_id,))

    async def test_small_workbook_uses_compact_rows_and_restores_citations(self):
        book = replace(
            self.request.sources[0],
            display_name="checks.xlsx",
            content="Worksheet: Results\nRow 1\tID\tExpected outcome\tVerdict\n"
            "Row 2\tC-1\tNo changes\t",
        )
        request = replace(self.request, sources=(book,), thinking_level="medium")
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            WorkbookDraft(
                sections=[
                    dict(
                        heading="Scope",
                        blocks=[
                            dict(
                                classification="supported",
                                source_references=[],
                                facts=["No changes"],
                                permissions=[],
                            )
                        ],
                    )
                ],
                case_tables=[],
            ),
            "compact",
        )
        wrapped = replace(book, content=label_untrusted_text(book.content))
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "low"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "medium"),
        ):
            result = await generate_draft(
                provider, replace(request, sources=(wrapped,)), ()
            )
        sent = provider.generate.await_args.args[0]
        self.assertEqual(sent.thinking_level, "low")
        self.assertIs(sent.response_schema, WorkbookDraft)
        self.assertEqual(
            result.output.sections[0].statements[0].source_references,
            [str(book.artifact_id)],
        )
        self.assertEqual(result.output.source_inventory[0].identifier, "C-1")
        self.assertEqual(
            result.output.sections[1].statements[0].text,
            "C-1: Expected outcome: No changes",
        )
        await generate_draft(provider, replace(request, thinking_level="high"), ())
        self.assertEqual(provider.generate.await_args.args[0].thinking_level, "high")
        with self.assertRaises(ProviderUnavailableError):
            await generate_draft(
                provider, replace(request, sources=(book, self.request.sources[1])), ()
            )

    async def test_restores_exact_document_and_answer_for_every_row(self):
        provider = AsyncMock()
        original = _agent_result(self.draft, "grouped")
        provider.generate.return_value = original
        answer_id = str(uuid4())
        result = await generate_draft(provider, self.request, (answer_id,))
        sent = provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, PackageDraft)
        self.assertIn(answer_id, sent.system_instruction)
        self.assertIsInstance(result.output, ContextPackageOutput)
        item = result.output.source_inventory[0]
        self.assertEqual(
            item.source_reference, str(self.request.sources[1].artifact_id)
        )
        self.assertIn(item.quote, self.request.sources[1].content)
        self.assertEqual(self.draft.source_inventory[0].source_reference, "S2")
        rows = result.output.sections[0].statements
        self.assertEqual(len(rows), 3)
        self.assertEqual([r.text for r in rows[:2]], self.payload["facts"])
        self.assertEqual(rows[2].permission.model_dump(), self.grant)
        for row in rows:
            self.assertEqual(
                row.source_references,
                [str(self.request.sources[1].artifact_id), answer_id],
            )
        self.assertNotEqual(result.response_hash, original.response_hash)
        self.assertEqual(result.input_token_count, original.input_token_count)
        self.assertEqual(
            self.draft.sections[0].blocks[0].source_references, ["S2", "S3"]
        )

    async def test_short_text_draft_uses_compact_reasoning_before_early_return(self):
        request = replace(
            self.request,
            thinking_level="medium",
            sources=self.request.sources[:1],
            messages=(AIMessage("user", "Answer"),),
        )
        provider = AsyncMock()
        for change, review, expected in (
            ({}, "low", "low"),
            ({}, "medium", "medium"),
            (dict(recovery=True), "low", "medium"),
            (dict(revision_binding=("base", "id")), "low", "medium"),
            (dict(thinking_level="high"), "low", "high"),
            (dict(messages=(AIMessage("user", "x" * 6001),)), "low", "medium"),
        ):
            with (
                self.subTest(change=change, review=review),
                patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", review),
            ):
                original = replace(request, **change)
                await generate_draft(provider, original, ())
                sent = provider.generate.await_args.args[0]
                self.assertEqual(sent, replace(original, thinking_level=expected))

    @patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "low")
    async def test_compact_reasoning_uses_comparable_history_and_explicit_policy(self):
        request = replace(
            self.request, sources=self.request.sources[:1], thinking_level="medium"
        )
        journal = WorkflowObservations()
        api = AsyncMock()
        provider = ObservedProvider(api, journal)
        for level in ("low", "medium"):
            for i in range(6):
                journal._record_timing(
                    dict(
                        **payload_components(request),
                        id=f"{level}-{i}",
                        kind="model_request",
                        stage="generation",
                        step="ContextPackageOutput",
                        model=request.model,
                        thinking_level=level,
                        prompt_version=request.prompt_version,
                        status="failed" if level == "low" else "completed",
                        error_code="provider_invalid_response"
                        if level == "low"
                        else None,
                        latency_ms=100 if level == "low" else 200,
                    )
                )
        with patch.object(provider, "generate", new_callable=AsyncMock) as generate:
            for mode, model, expected in (
                ("adaptive", request.model, "medium"),
                ("adaptive", "unseen-model", "low"),
                ("inherit", "unseen-model", "medium"),
                ("low", request.model, "low"),
            ):
                with (
                    self.subTest(mode=mode, model=model),
                    patch.object(
                        gemini_config, "GEMINI_CONTEXT_COMPACT_THINKING_LEVEL", mode
                    ),
                ):
                    await generate_draft(provider, replace(request, model=model), ())
                    self.assertEqual(
                        generate.await_args.args[0].thinking_level, expected
                    )
        api.generate.assert_not_awaited()

    @patch.object(gemini_config, "GEMINI_CONTEXT_COMPACT_THINKING_LEVEL", "low")
    async def test_configured_grouping_and_utf8_limits_are_independent(self):
        source = replace(self.request.sources[0], content="文" * 3)
        request = replace(self.request, sources=(source,), thinking_level="medium")
        provider = AsyncMock()
        with patch.object(agent_run_config, "AIAE_CONTEXT_COMPACT_SOURCE_BYTES", 8):
            await generate_draft(provider, request, ())
            self.assertEqual(provider.generate.await_args.args[0], request)
        with patch.object(agent_run_config, "AIAE_CONTEXT_GROUP_CHARS", 2):
            await generate_draft(provider, request, ())
            self.assertIs(
                provider.generate.await_args.args[0].response_schema, PackageDraft
            )

    async def test_retry_and_small_draft_keep_the_original_contract(self):
        for request in (
            replace(self.request, recovery=True),
            replace(self.request, sources=self.request.sources[:1]),
            replace(
                self.request,
                sources=tuple(
                    replace(s, content="short") for s in self.request.sources
                ),
            ),
        ):
            provider = AsyncMock()
            await generate_draft(provider, request, ())
            provider.generate.assert_awaited_once_with(request)

    async def test_only_selected_original_lines_survive_as_supported_facts(self):
        policy = "Corrections\tKeep both versions. Retry only the interrupted step."
        source = replace(
            self.request.sources[0],
            content=f"Heading\n\n{policy}\nAn illustrative example.",
        )
        sample = replace(
            self.request.sources[1], category="data_sample", content="private\n" * 1600
        )
        summary = PreparedSource(
            uuid4(), "Digest", "source_document", "text/plain", "Generated narrative"
        )
        provider = AsyncMock()
        selection = PackageDraft(
            sections=[DraftSection(heading="History", retain=[2], blocks=[])]
        )
        provider.generate.return_value = _agent_result(selection, "draft")
        request = replace(self.request, sources=(source, sample, summary))
        result = await generate_draft(provider, request, ())
        sent = provider.generate.await_args.args[0]
        self.assertIn(f"L2\t{policy}", sent.sources[0].content)
        self.assertEqual(sent.sources[1:], request.sources[1:])
        self.assertNotIn("L2", source.content)
        rows = result.output.sections[0].statements
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].text, policy)
        self.assertEqual(rows[0].source_references, [str(source.artifact_id)])
        self.assertEqual(rows[0].classification, "supported")
        for bad in ([4], [2, 2]):
            selection.sections[0].retain = bad
            with self.assertRaises(ProviderUnavailableError):
                await generate_draft(provider, request, ())

    def test_empty_section_is_still_invalid(self):
        with self.assertRaises(ValidationError):
            DraftSection(heading="No selection", blocks=[])

    def test_duplicate_lines_in_different_scopes_keep_original_review_text(self):
        policy = "This action requires approval before the next step."
        source = replace(
            self.request.sources[0],
            content=label_untrusted_text(f"First\n{policy}\nSecond\n{policy}"),
        )
        _, lines = number_passages((source,))
        self.assertEqual(
            [text for _, text in lines.values()],
            [
                "First",
                policy,
                "Second",
                policy,
            ],
        )
        package = PackageDraft(
            sections=[DraftSection(heading="First", retain=[2], blocks=[])]
        ).expand({}, lines)
        projection = project_passages(
            package,
            (source,),
            package.statement_json(),
            {"R1": "/sections/0/statements/0/text"},
        )
        self.assertEqual(projection.matches, {})
        self.assertEqual(projection.sources, (source,))

    def test_unconfirmed_and_multisource_statements_cannot_use_single_line_proof(self):
        source = replace(self.request.sources[0], content="Record the dispute.")
        _, lines = number_passages((source,))
        for change in (
            dict(classification="assumption"),
            dict(classification="open_item"),
            dict(source_references=[str(source.artifact_id), str(uuid4())]),
        ):
            with self.subTest(change=change):
                package = PackageDraft(
                    sections=[DraftSection(heading="Claims", retain=[1], blocks=[])]
                ).expand({}, lines)
                rows = package.sections[0].statements
                rows[0] = rows[0].model_copy(update=change)
                projection = project_passages(
                    package,
                    (source,),
                    package.statement_json(),
                    {"R1": "/sections/0/statements/0/text"},
                )
                self.assertEqual(projection.matches, {})

    def test_review_labels_are_local_and_preserve_unselected_source_text(self):
        first, second = self.request.sources
        clause = "The same clause under two scopes still needs separate evidence."
        first = replace(first, content=f"L4\tLiteral label\n{clause}\n{clause}")
        second = replace(second, content=f"Scope\n{clause}")
        sources = (first, second)
        _, lines = number_passages(sources)
        package = PackageDraft(
            sections=[DraftSection(heading="Records", retain=[2, 5], blocks=[])]
        ).expand({}, lines)
        candidate = package.statement_json()
        refs = {f"R{i}": f"/sections/0/statements/{i}/text" for i in range(2)}
        projection = project_passages(package, sources, candidate, refs)
        self.assertEqual(set(projection.matches), {5})
        self.assertEqual(projection.matches[5].ref, "R1")
        self.assertEqual(
            projection.sources[0].content,
            f"U1\tL4\tLiteral label\nU2\t{clause}\nU3\t{clause}",
        )
        self.assertEqual(projection.sources[1].content, f"U4\tScope\nL5\t{clause}")
        self.assertEqual(package.statement_json(), candidate)
        partial = project_passages(package, sources, candidate, {"R1": refs["R1"]})
        self.assertEqual(partial.sources, sources)
        self.assertEqual(partial.candidate, candidate)
        self.assertFalse(partial.matches)

    def test_unsupported_grants_and_empty_groups_fail_validation(self):
        for override in (
            {"classification": "open_item"},
            {"source_references": []},
            {"facts": [], "permissions": []},
        ):
            with self.assertRaises(ValidationError):
                StatementGroup.model_validate(self.payload | override)

    def test_unknown_key_cannot_become_a_valid_document(self):
        rows = self.draft.expand({"S2": "first"}).sections[0].statements
        self.assertEqual(rows[0].source_references, ["first", "S3"])

    async def test_group_citations_bind_only_unique_original_prefixes(self):
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(self.draft, "grouped")
        ref = str(self.request.sources[0].artifact_id)
        self.draft.sections[0].blocks[0].source_references = [ref[:8]]
        result = await generate_draft(provider, self.request, ())
        self.assertEqual(
            result.output.sections[0].statements[0].source_references, [ref]
        )
        colliding = ref[:8] + str(uuid4())[8:]
        result = await generate_draft(provider, self.request, (colliding,))
        self.assertNotIn(ref, result.output.sections[0].statements[0].source_references)
