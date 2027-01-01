"""Material defects block candidates before business approval."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import BaseModel

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.evidence_scope import compact_context_citations
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFinding,
    _candidate_json,
    _field_references,
    _html_citation_context,
    _preflight_coverage,
    review_artifact,
    source_need_inventory,
)
from core.v1.services.agents.runtime.quality_review_models import (
    IndexedContextReview,
    ReviewCoveragePatch,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    GroundedChatOutput,
    SourceInventoryItem,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.build.schemas import VerificationSuite
from core.v1.services.data_design.schemas import NonDataRequirement
from core.v1.services.prototype.schemas import PrototypeApplication
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import requirements_result
from tests.agent_stream_results import test_cases_result as case_fixture
from tests.delivery_stage_results import architecture
from tests.planning_results import task_plan
from tests.prototype_fixture import prototype_plan
from tests.test_data_design_lifecycle import (
    data_sources_result,
    flow_result,
    mapping_result,
)
from utils.v1.errors import ProviderUnavailableError


class QualityReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_inventory_review_shares_exact_lines_but_checks_each_rule_owner(self):
        source_id = uuid4()
        facts = [
            f"AC-{i:02d}: For operation {i} verify the approved state, "
            "then record the outcome and timestamp."
            for i in range(1, 21)
        ]
        source = AISource(
            source_id, "Brief", "business_rules", "text/plain", "\n".join(facts)
        )
        package = ContextPackageOutput(
            sections=[
                dict(
                    heading="Rules",
                    statements=[
                        dict(
                            text=text,
                            classification="supported",
                            source_references=[str(source_id)],
                        )
                        for text in facts
                    ],
                )
            ],
            source_inventory=[
                SourceInventoryItem(
                    source_reference=str(source_id),
                    kind="case",
                    identifier="AC-01",
                    quote=facts[0],
                )
            ],
        )
        request = AIRequest(
            "Draft", (), (source,), type(package), "fixture", "test", "medium"
        )
        provider = AsyncMock()

        async def check(sent):
            self.assertIs(sent.response_schema, ArtifactQualityReview)
            self.assertIn(f"L1\t{facts[0]}", sent.sources[0].content)
            self.assertNotIn(facts[0], sent.sources[-1].content)
            rows = json.loads(sent.sources[-1].content)["sections"][0]["statements"]
            self.assertEqual(rows[0]["line"], 1)
            self.assertNotIn("Candidate field references:", str(sent.messages))
            return self._review_result(
                [self._coverage("AC-01", rows[index]["ref"], None)]
            )

        provider.generate.side_effect = check
        options = dict(
            review_instruction="Check every obligation.",
            require_candidate_quotes=True,
            retry_invalid_response=False,
            include_generation_contract=False,
        )
        index = 1
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, package, **options)
        index = 0
        result = await review_artifact(provider, request, package, **options)
        self.assertEqual(result.output.coverage[0].candidate_quote, facts[0])
        self.assertEqual(
            result.output.coverage[0].candidate_location,
            "/sections/0/statements/0/text",
        )

        async def verify_edit(sent):
            rows = json.loads(sent.sources[-1].content)["sections"][0]["statements"]
            self.assertEqual(rows[-1], {"line": 20})
            self.assertEqual(rows[0]["line"], 1)
            self.assertNotIn("Candidate field references:", str(sent.messages))
            return self._review_result([self._coverage("EDIT1", rows[0]["ref"], None)])

        provider.generate.side_effect = verify_edit
        result = await review_artifact(
            provider,
            replace(request, recovery=True),
            package,
            required_coverage_ids={"EDIT1"},
            enforce_source_inventory=False,
            citation_paths={"/sections/0/statements/0/text"},
            **options,
        )
        self.assertEqual(result.output.coverage[0].candidate_quote, facts[0])

    async def test_selected_lines_need_explicit_independent_review(self):
        source_id = uuid4()
        facts = [
            f"Preserve section {i} on restart. Retry only the interrupted operation."
            for i in range(16)
        ]
        source = AISource(
            source_id,
            "Policy",
            "business_rules",
            "text/plain",
            "\n".join([*facts, "Additional source-only text."]),
        )
        package = ContextPackageOutput(
            sections=[
                dict(
                    heading="Workflow",
                    statements=[
                        dict(
                            text=text,
                            classification="supported",
                            source_references=[str(source_id)],
                        )
                        for text in facts
                    ],
                )
            ]
        )
        request = AIRequest("Draft", (), (source,), type(package), "test", "v1", "low")
        provider = AsyncMock()

        async def check(sent):
            self.assertIn("L1\t" + facts[0], sent.sources[0].content)
            self.assertNotIn(facts[0], sent.sources[-1].content)
            self.assertIn("U17\tAdditional source-only text.", sent.sources[0].content)
            self.assertNotIn("candidate_location", sent.system_instruction)
            self.assertNotIn("candidate_quote", str(sent.messages))
            self.assertEqual(
                json.loads(sent.sources[-1].content)["sections"][0]["statements"],
                valid,
            )
            reviewed = sent.response_schema(
                confirmed_lines=lines, matches=[], gaps=[], decision_checks=[]
            )
            return AIResult(reviewed, "fake", "test", 1, 1, 1, "a" * 64)

        provider.generate.side_effect = check
        options = dict(
            review_instruction="Review the supplied evidence.",
            require_candidate_quotes=True,
            retry_invalid_response=False,
        )
        valid = list(range(1, 17))
        for lines in (valid[:-1], [*valid, 17], [*valid, 1]):
            with (
                self.subTest(lines=lines),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await review_artifact(provider, request, package, **options)
        lines = valid
        result = await review_artifact(provider, request, package, **options)
        self.assertEqual([row.candidate_quote for row in result.output.coverage], facts)
        self.assertEqual(
            result.output.coverage[-1].candidate_location,
            "/sections/0/statements/15/text",
        )

        # Keep the extra claim at its original position. Only its inline
        # reference may confirm it, even when nearly all rows match verbatim.
        package.sections[0].statements.insert(
            1,
            ContextPackageStatementOutput(
                text="Which policy applies?", classification="open_item"
            ),
        )

        async def mixed(sent):
            rows = json.loads(sent.sources[-1].content)["sections"][0]["statements"]
            self.assertEqual(sent.candidate_reference_ids, (rows[1]["ref"],))
            self.assertEqual(rows[1]["text"], "Which policy applies?")
            self.assertEqual(rows[1]["classification"], "open_item")
            self.assertNotIn("Candidate field references:", str(sent.messages))
            reviewed = sent.response_schema(
                confirmed_lines=valid,
                matches=[
                    dict(
                        ref=prefix + rows[1]["ref"], evidence="Policy scope unspecified"
                    )
                ],
                gaps=[],
                decision_checks=[],
            )
            return AIResult(reviewed, "fake", "test", 1, 1, 1, "a" * 64)

        provider.generate.side_effect = mixed
        for prefix in ("", "ref: "):
            with self.subTest(prefix=prefix):
                result = await review_artifact(provider, request, package, **options)
                self.assertEqual(len(result.output.coverage), 17)
                self.assertEqual(
                    result.output.coverage[0].candidate_location,
                    "/sections/0/statements/1/text",
                )
        prefix = "ref:ref:"
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, package, **options)

    async def test_indexed_context_review_binds_proof_and_preserves_gaps(self):
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Operations",
                    statements=[
                        ContextPackageStatementOutput(
                            text=f"Keep the history for process {i} after restart.",
                            classification="supported",
                        )
                        for i in range(16)
                    ],
                )
            ]
        )
        request = AIRequest("Draft", (), (), type(candidate), "test", "v1", "low")
        provider = AsyncMock()
        storage = MemoryArtifactStorage()
        options = dict(
            review_instruction="Check the requirements.",
            require_candidate_quotes=True,
            storage=storage,
            retry_invalid_response=False,
        )

        async def check(review_request):
            self.assertIs(review_request.response_schema, IndexedContextReview)
            index = next(
                m.text
                for m in review_request.messages
                if "Candidate field references: " in m.text
            )
            refs = json.loads(index.partition("Candidate field references: ")[2])
            self.assertCountEqual(review_request.candidate_reference_ids, refs)
            keys = list(refs)
            if bad == "partial":
                keys = keys[:1]
            elif bad == "duplicate":
                keys[-1] = keys[0]
            elif bad == "extra":
                keys.append(keys[-1])
            elif bad == "unknown":
                keys[-1] = "unknown"
            result = IndexedContextReview(
                matches=[
                    dict(evidence=f"Retention {i}", ref=key)
                    for i, key in enumerate(keys)
                ],
                gaps=[
                    dict(
                        status="missing",
                        location="Operations",
                        evidence="Retention term",
                        issue="Duration missing",
                        correction="Include the duration.",
                        severity="material",
                        confidence="high",
                        repair_source_ids=["policy"],
                    )
                ]
                if gap
                else [],
                decision_checks=[],
            )
            return AIResult(result, "fake", "test", 1, 1, 1, "a" * 64)

        provider.generate.side_effect = check
        for bad, gap in (
            ("unknown", False),
            ("partial", False),
            ("partial", True),
            ("duplicate", False),
            ("extra", False),
        ):
            with (
                self.subTest(bad=bad, gap=gap),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await review_artifact(provider, request, candidate, **options)
        bad, gap = None, True
        with self.assertRaises(QualityReviewError) as blocked:
            await review_artifact(provider, request, candidate, **options)
        self.assertEqual(len(blocked.exception.review.findings), 1)
        self.assertEqual(
            blocked.exception.review.findings[0].repair_source_ids, ["policy"]
        )
        self.assertEqual(blocked.exception.review.coverage[-1].status, "missing")
        gap = False
        options["storage"] = MemoryArtifactStorage()
        for cached in (False, True):
            result = await review_artifact(
                provider, request, candidate, cached_only=cached, **options
            )
            self.assertIsInstance(result.output, ArtifactQualityReview)
            self.assertEqual(len(result.output.coverage), 16)
            for row in result.output.coverage:
                i = int(row.candidate_location.split("/")[4])
                self.assertEqual(
                    row.candidate_quote, candidate.sections[0].statements[i].text
                )
        key, payload = next(iter(options["storage"].values.items()))
        incomplete = json.loads(payload)
        incomplete["coverage"].pop()
        options["storage"].values[key] = json.dumps(incomplete).encode()
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider, request, candidate, cached_only=True, **options
            )
        self.assertEqual(provider.generate.await_count, 7)
        # A cache miss on the full review has no individual citation to patch.
        options.update(retry_invalid_response=True, repair_review_citations=True)
        with self.assertLogs(
            "core.v1.services.agents.runtime.quality_review", "WARNING"
        ):
            result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(len(result.output.coverage), 16)
        self.assertEqual(provider.generate.await_count, 8)

    def test_near_complete_index_keeps_short_grants_and_obeys_hard_limit(self):
        paths = {
            f"/sections/2/statements/{i}/text": (
                "Manager may read" if i == 0 else "A longer source statement"
            )
            for i in range(77)
        }
        refs = _field_references("x" * 16860, paths, field_pattern=None)
        self.assertEqual(set(refs.values()), set(paths))
        self.assertEqual(len(refs), len(paths))

        many = {f"/sections/0/statements/{i}/text": "fact" for i in range(2000)}
        refs = _field_references("x" * 200000, many, field_pattern=None)
        self.assertLessEqual(
            len(json.dumps(refs, separators=(",", ":")).encode()), 24000
        )
        self.assertLess(len(refs), len(many))

    def test_inventory_aliases_round_trip_visible_rows_without_exposing_hidden_ids(
        self,
    ):
        ref = str(uuid4())
        hidden = str(uuid4())
        catalog = data_sources_result().output
        source = catalog.sources[0]
        source.source_references = [ref]
        for field in source.fields:
            field.source_references = [ref]
        source.fields *= 10
        body = json.loads(_candidate_json(catalog, None))
        self.assertEqual(body.pop("source_ids"), {"S1": ref})
        for row in (body["sources"][0], *body["sources"][0]["fields"]):
            self.assertEqual(row["source_references"], ["S1"])
            row["source_references"] = [ref]
        self.assertEqual(body, catalog.model_dump(mode="json"))

        mapping = mapping_result().output
        mapping.mappings[0].source_references = [hidden]
        visible = mapping.model_dump(mode="json")
        visible["mappings"] = [None] + [
            dict(visible["mappings"][0], source_references=[ref]) for _ in range(5)
        ]
        compact = _candidate_json(mapping, None, scoped=visible)
        self.assertNotIn(hidden, compact)
        data = json.loads(compact)
        ids = data.pop("source_ids")
        self.assertIsNone(data["mappings"][0])
        for row in data["mappings"][1:]:
            row["source_references"] = [ids[key] for key in row["source_references"]]
        self.assertEqual(data, visible)
        self.assertEqual(mapping.mappings[0].source_references, [hidden])

    def test_large_mapping_projection_preserves_positions_and_citations(self):
        mapping = mapping_result().output
        visible = mapping.model_dump(mode="json")
        visible["mappings"] = [
            None if i == 7 else dict(visible["mappings"][0], mapping_id=f"MAP-{i:03}")
            for i in range(80)
        ]
        packed = _candidate_json(mapping, None, scoped=visible)
        data = json.loads(packed)
        refs = data.pop("source_ids")
        columns = data.pop("mapping_columns")
        fields = data.pop("target_field_columns")
        for i, row in enumerate(data["mappings"]):
            if row is not None:
                entry = dict(zip(columns, row, strict=True))
                entry["source_references"] = [
                    refs[r] for r in entry["source_references"]
                ]
                data["mappings"][i] = entry
        for entity in data["target_entities"]:
            entity["fields"] = [
                dict(zip(fields, row, strict=True)) for row in entity["fields"]
            ]
        self.assertEqual(data, visible)
        self.assertLess(len(packed), len(json.dumps(visible, separators=(",", ":"))))

    async def test_keyed_fixture_paths_require_the_quote_in_the_exact_cell(self):
        class Batch(BaseModel):
            tables: dict[str, dict[str, dict[str, list[str]]]]
            scenario_coverage: dict[str, dict[str, str]]

        draft = Batch(
            tables={
                "ENT-001": {"rows": {"1": ["Lead A", "青", "open"], "2": ["Lead B"]}}
            },
            scenario_coverage={"TC-004": {"execution_input": "Open the first lead."}},
        )
        provider = AsyncMock()

        async def check(location, quote):
            provider.generate.return_value = self._review_result(
                [self._coverage("TC-004", location, quote)]
            )
            return await review_artifact(
                provider,
                self._review_request(draft),
                draft,
                required_coverage_ids={"TC-004"},
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )

        for location, quote in (
            ("tables/ENT-001/rows/1/0", "Lead A"),
            ("//tables/ENT-001/rows/1/0", "Lead A"),
            ("scenario_coverage/TC-004/execution_input", "Open the first lead."),
        ):
            result = await check(location, quote)
            self.assertEqual(
                result.output.coverage[0].candidate_location, "/" + location.lstrip("/")
            )
        for location in (
            "tables/ENT-001/rows/2/0",
            "//tables/ENT-001/rows/2/0",
            "tables/ENT-001/rows/0/0",
            '{"pointer":"/tables/ENT-001/rows/2/0"}',
            '{"pointer":"/tables/ENT-001/rows/1/0","other":"path"}',
            '{"pointer":"/tables/ENT-001/rows/1/0","pointer":"ref"}',
            "ref",
        ):
            with self.assertRaises(InvalidReviewResponseError):
                await check(location, "Lead A")
        result = await check('{"pointer":"/tables/ENT-001/rows/1/0"}', "Lead A")
        self.assertEqual(
            result.output.coverage[0].candidate_location, "/tables/ENT-001/rows/1/0"
        )
        row = r"\/tables\/ENT-001\/rows\/1"
        for quote in ('["Lead A","青"', '"青","open"]', '["Lead A","青","open"]'):
            result = await check(row, quote)
            self.assertEqual(
                result.output.coverage[0].candidate_location, "/tables/ENT-001/rows/1"
            )
        for quote in (
            '["Lead B","青"',
            '"Lead A","open"',
            '["青","open"]',
            '"Lead A","青"]',
            '","',
        ):
            with self.assertRaises(InvalidReviewResponseError):
                await check(row, quote)

    async def test_saved_fixture_citations_resume_without_a_model_request(self):
        class Batch(BaseModel):
            tables: dict[str, dict[str, dict[str, list[str | bool | None]]]]

        draft = Batch(tables={"ENT-013": {"rows": {"1": ["Batch A", None, False]}}})
        row = r"\/tables\/ENT-013\/rows\/1"
        entries = [
            self._coverage("TC-063", row, '["Batch A",null,false]'),
            self._coverage("TC-072", row + r"\/0", "Batch A"),
        ]
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(entries)
        options = dict(
            required_coverage_ids={"TC-063", "TC-072"},
            require_candidate_quotes=True,
            resume_coverage=True,
            storage=storage,
        )
        request = self._review_request(draft)
        await review_artifact(provider, request, draft, **options)
        key, _ = storage.values.popitem()
        saved = self._review_result(entries).output.model_dump()
        storage.values[key + ".pending"] = json.dumps(
            dict(review=saved, failed_indices=[0, 1], missing_ids=[])
        ).encode()
        provider.reset_mock()
        result = await review_artifact(provider, request, draft, **options)
        provider.generate.assert_not_awaited()
        self.assertEqual(
            [r.candidate_location for r in result.output.coverage],
            ["/tables/ENT-013/rows/1", "/tables/ENT-013/rows/1/0"],
        )
        self.assertNotIn(key + ".pending", storage.values)

    async def test_resume_rechecks_all_rows_but_requests_only_current_gaps(self):
        draft = flow_result().output
        path = "/steps/0/description"
        quote = draft.steps[0].description
        rows = [self._coverage(f"REQ-{i:03}", path, quote) for i in range(1, 54)]
        storage = MemoryArtifactStorage()
        options = dict(
            required_coverage_ids={row["evidence"] for row in rows},
            require_candidate_quotes=True,
            repair_review_citations=True,
            storage=storage,
        )
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(rows)
        request = self._review_request(draft)
        await review_artifact(provider, request, draft, **options)
        key, _ = storage.values.popitem()
        saved = provider.generate.return_value.output.model_dump()
        saved["coverage"][0]["candidate_location"] = "STEP-001 (/steps/0/description),"
        saved["coverage"][1]["candidate_quote"] = "wrong"
        saved["coverage"][2]["candidate_quote"] = "also wrong"
        storage.values[key + ".pending"] = json.dumps(
            dict(review=saved, failed_indices=[0, 1], missing_ids=[])
        ).encode()
        provider.reset_mock()
        provider.generate.return_value = replace(
            self._review_result(rows),
            output=dict(
                corrections=[dict(rows[i], coverage_index=i) for i in (1, 2)],
                missing_coverage=[],
            ),
        )
        result = await review_artifact(provider, request, draft, **options)
        provider.generate.assert_awaited_once()
        prompt = provider.generate.await_args.args[0].messages[-1].text
        self.assertNotIn('"coverage_index": 0', prompt)
        self.assertIn('"coverage_index": 2', prompt)
        self.assertEqual(
            [c.candidate_quote for c in result.output.coverage], [quote] * len(rows)
        )
        self.assertNotIn(key + ".pending", storage.values)

    async def test_partial_mapping_review_preserves_pointers_and_rejects_hidden_quotes(
        self,
    ):
        draft = mapping_result().output
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "transformation": "Keep the original reference.",
                }
            )
        )
        provider = AsyncMock()

        async def check(index):
            provider.generate.return_value = self._review_result(
                [
                    self._coverage(
                        "REQ-001",
                        f"/mappings/{index}/transformation",
                        draft.mappings[index].transformation,
                    )
                ]
            )
            await review_artifact(
                provider,
                self._review_request(draft),
                draft,
                review_rows={"mappings": {1}},
                thinking_level="medium",
                required_coverage_ids={"REQ-001"},
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )

        await check(1)
        sent = provider.generate.await_args.args[0]
        self.assertEqual(sent.thinking_level, "medium")
        self.assertEqual(
            json.loads(sent.sources[-1].content)["mappings"],
            [None, draft.mappings[1].model_dump(mode="json")],
        )
        self.assertIsNotNone(draft.mappings[0])
        with self.assertRaises(InvalidReviewResponseError):
            await check(0)

    def test_overlapping_html_citations_share_one_exact_excerpt(self):
        first, second = (
            "first unique button identifier",
            "second unique button identifier",
        )
        html = "-" * 3000 + first + second + "-" * 3000
        rows = self._review_result(
            [
                self._coverage("REQ-001", "/html", second),
                self._coverage("REQ-002", "/html", first),
            ]
        ).output.coverage
        excerpt = _html_citation_context(html, rows)
        self.assertIn(first + second, excerpt)
        self.assertEqual(excerpt.count(first), 1)
        self.assertLess(len(excerpt), len(html))
        self.assertEqual(_html_citation_context(html + first, rows), html + first)

    async def test_escaped_suite_contract_requires_a_matching_quote(self):
        suite = VerificationSuite(
            contract="GET /tasks returns the signed-in user's tasks.",
            files=[dict(path="test_tasks.py", content="def test_list(): pass")],
            cases=[
                dict(
                    test_id="TC-001", requirement_ids=["REQ-001"], test_name="test_list"
                )
            ],
        )
        request = AIRequest("Review", (), (), type(suite), "test", "v1", "low")
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(
            [self._coverage("REQ-001", r"\\/contract", suite.contract)]
        )
        result = await review_artifact(
            provider, request, suite, require_candidate_quotes=True
        )
        self.assertEqual(result.output.coverage[0].candidate_location, "/contract")
        provider.generate.assert_awaited_once()

        provider.generate.return_value = self._review_result(
            [self._coverage("REQ-001", r"\/contract", suite.files[0].content)]
        )
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider, request, suite, require_candidate_quotes=True
            )

    async def test_prototype_pointer_resumes_locally_and_preserves_business_gaps(self):
        quote = "function hasPerm(p) {" + "/* check */" * 19 + "return user.has(p);}"
        app = PrototypeApplication(html=f"<script>{quote}</script>")
        row = self._coverage("REQ-001", "json_pointer:/html", quote)
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(
            [
                row,
                self._coverage(
                    "REQ-003",
                    "Sign-in button and hasPerm in /html",
                    quote,
                ),
                self._coverage(
                    "REQ-004",
                    "https://example.invalid/candidate-for-review.json#/html",
                    quote,
                ),
                self._coverage("REQ-005", r"\/html", quote),
                self._coverage("REQ-006", "html#hasPerm", quote),
                self._coverage("REQ-007", r"\\/html", quote),
                self._coverage("REQ-008", "SCR-002 · /html", quote),
                self._coverage(
                    "REQ-016",
                    "SCR-003 #form (/html -> handler) (/html -> /html[0])",
                    quote,
                ),
                self._coverage("REQ-009", "SCR-005 (#save) (/html: /html)", quote),
                self._coverage(
                    "REQ-010", "SCR-002, SCR-004 (/html: /html (#save, #ok))", quote
                ),
                self._coverage(
                    "REQ-011", "SCR-003, SCR-005 (/html: check, #save) -> /html", quote
                ),
                self._coverage(
                    "REQ-012",
                    "SCR-003 (/html#input, check, /html#SCR-005 @ #save).",
                    quote,
                ),
                self._coverage("REQ-013", "SCR-003 (/html @ check, #save).", quote),
                self._coverage("REQ-014", "SCR-003 / SCR-002 (/html @ check)", quote),
                self._coverage(
                    "REQ-017", "/html -> script (#signin-form submit handler)", quote
                ),
                self._coverage(
                    "REQ-018", "/html (SCR-001, SCR-007, renderNav, navigate)", quote
                ),
                self._coverage("REQ-019", "SCR-001 / SCR-007 / /html", quote),
                self._coverage("REQ-020", "SCR-003 / /html", quote),
                self._coverage(
                    "REQ-015", "SCR-001 and topbar/shell (/html @ #save)", quote
                ),
            ]
        )
        storage = MemoryArtifactStorage()
        options = dict(
            require_candidate_quotes=True,
            resume_coverage=True,
            storage=storage,
            required_coverage_ids={"REQ-001"},
        )
        request = self._review_request(app)
        result = await review_artifact(provider, request, app, **options)
        self.assertEqual(
            [row.candidate_location for row in result.output.coverage], ["/html"] * 19
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(provider.generate.call_args.args[0].coverage_location, "/html")

        key, _ = storage.values.popitem()
        saved = provider.generate.return_value.output.model_dump()
        saved["coverage"].append(
            dict(
                evidence="REQ-002",
                candidate_location="/html",
                status="missing",
                explanation="Missing permission check on manual release.",
            )
        )
        storage.values[key + ".pending"] = json.dumps(
            dict(review=saved, failed_indices=[0, *range(2, 14)], missing_ids=[])
        ).encode()
        provider.reset_mock()
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, app, **options)
        provider.generate.assert_not_awaited()
        self.assertIn("Missing permission check", caught.exception.detail)
        self.assertNotIn(key + ".pending", storage.values)

    async def test_truncated_html_review_retries_with_compact_citation_instructions(
        self,
    ):
        quote = "<button>Approve</button>"
        app = PrototypeApplication(html=quote * 10)
        provider = AsyncMock()
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_output_truncated"),
            self._review_result([self._coverage("REQ-001", "/html", quote)]),
        ]
        await review_artifact(
            provider,
            self._review_request(app),
            app,
            require_candidate_quotes=True,
            required_coverage_ids={"REQ-001"},
        )
        first, retry = (call.args[0] for call in provider.generate.await_args_list)
        self.assertEqual(first.sources, retry.sources)
        self.assertIn("/html", retry.messages[-1].text)
        self.assertIn("one finding per defect", retry.messages[-1].text)

    async def test_prototype_screen_label_cannot_override_field_or_quote(self):
        app = PrototypeApplication(html="<button>Approve</button>" * 10)
        for location, quote in (
            ("SCR-004 · /html", "<button>Reject</button>"),
            ("SCR-004 · /html/other", "<button>Approve</button>"),
            ("SCR-004 · /other · /html", "<button>Approve</button>"),
            ("SCR-004 (/html: /other) -> /html", "<button>Approve</button>"),
            ("SCR-004 (/html: /html)", "<button>Reject</button>"),
            ("SCR-004 (/html#save, /other)", "<button>Approve</button>"),
            ("SCR-004 (/html[0])", "<button>Approve</button>"),
            ("SCR-004 (/html -> /html[1])", "<button>Approve</button>"),
            ("SCR-004 /other (/html -> /html[0])", "<button>Approve</button>"),
            ("SCR-004 (/html_extra)", "<button>Approve</button>"),
            ("SCR-004 (/html/other) -> /html", "<button>Approve</button>"),
            ("/html -> script (/other)", "<button>Approve</button>"),
            ("/html (SCR-001, /other)", "<button>Approve</button>"),
            ("/html (SCR-001, renderNav)", "<button>Reject</button>"),
            ("SCR-001 / /other / /html", "<button>Approve</button>"),
            ("SCR-001 / /html", "<button>Reject</button>"),
            ("/html -> script (renderTasks)", "<button>Reject</button>"),
        ):
            with self.subTest(location=location):
                provider = AsyncMock()
                provider.generate.return_value = self._review_result(
                    [self._coverage("REQ-001", location, quote)]
                )
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        self._review_request(app),
                        app,
                        require_candidate_quotes=True,
                        retry_invalid_response=False,
                    )

    async def test_prototype_quote_repair_uses_local_html_and_stops_on_no_progress(
        self,
    ):
        anchor = 'document.getElementById("review-save-btn")'
        app = PrototypeApplication(
            html="unrelated markup" * 1500 + anchor + ".disabled = true;"
        )
        request = replace(
            self._review_request(app),
            sources=(
                AISource(
                    uuid4(), "rules", "requirement_baseline", "text/plain", "Full brief"
                ),
            ),
        )
        row = self._coverage(
            "REQ-001",
            "https://example.invalid/candidate-for-review.json#/html",
            anchor + ".disabled = false;",
        )
        provider = AsyncMock()
        bad_patch = replace(
            self._review_result([row]),
            output=dict(
                corrections=[dict(row, coverage_index=0)],
                missing_coverage=[],
            ),
        )
        provider.generate.side_effect = [
            self._review_result([row]),
            bad_patch,
            bad_patch,
        ]
        with self.assertRaises(InvalidReviewResponseError) as caught:
            await review_artifact(
                provider,
                request,
                app,
                require_candidate_quotes=True,
                resume_coverage=True,
                required_coverage_ids={"REQ-001"},
            )
        patch = provider.generate.call_args_list[1].args[0]
        self.assertEqual(patch.sources, ())
        self.assertIn("review-save-btn", patch.messages[-1].text)
        self.assertNotIn("unrelated markup" * 1500, patch.messages[-1].text)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertFalse(caught.exception.recoverable_response)

    async def test_pending_html_rechecks_only_remaining_invalid_quotes(self):
        app = PrototypeApplication(html="<button>Save</button>" * 1000)
        first = self._coverage("REQ-001", "/html", "<button>Save</button>")
        second = self._coverage("REQ-002", "/html", ">Save</button>")
        provider = AsyncMock()
        provider.generate.return_value = self._review_result([first, second])
        storage = MemoryArtifactStorage()
        options = dict(
            require_candidate_quotes=True,
            resume_coverage=True,
            storage=storage,
            required_coverage_ids={"REQ-001", "REQ-002"},
        )
        request = self._review_request(app)
        await review_artifact(provider, request, app, **options)
        key, _ = storage.values.popitem()
        review = provider.generate.return_value.output.model_dump()
        review["coverage"][0]["candidate_location"] = (
            "SCR-003 #save (/html -> /html[0])"
        )
        review["coverage"][1]["candidate_quote"] = "Save and exit"
        storage.values[key + ".pending"] = json.dumps(
            dict(review=review, failed_indices=[0, 1], missing_ids=[])
        ).encode()
        provider.reset_mock()
        provider.generate.return_value = replace(
            self._review_result([second]),
            output=dict(
                corrections=[dict(second, coverage_index=1)], missing_coverage=[]
            ),
        )
        result = await review_artifact(provider, request, app, **options)
        provider.generate.assert_awaited_once()
        self.assertEqual(
            [r.candidate_location for r in result.output.coverage], ["/html", "/html"]
        )
        self.assertNotIn(key + ".pending", storage.values)

    async def test_html_defect_survives_unrelated_invalid_citations(self):
        app = PrototypeApplication(html="<button>Resume</button>" * 10)
        bad = self._coverage("REQ-001", "/html", "Invented quote")
        gap = dict(
            self._coverage("REQ-002", "/html", "Resume"),
            status="conflict",
            explanation="Linked accounts can still resume",
        )
        result = self._review_result([bad, gap])
        result.output.findings.append(
            ReviewFinding(
                item_key="REQ-002",
                location="SCR-001",
                issue="Linked accounts can still resume",
                evidence="Block linked accounts",
                correction="Check the reverse link too",
                severity="material",
                confidence="high",
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = result
        storage = MemoryArtifactStorage()
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(
                provider,
                self._review_request(app),
                app,
                require_candidate_quotes=True,
                resume_coverage=True,
                required_coverage_ids={"REQ-001", "REQ-002"},
                storage=storage,
            )
        provider.generate.assert_awaited_once()
        self.assertIn("Check the reverse link too", caught.exception.detail)
        self.assertNotIn("Invented quote", caught.exception.detail)
        self.assertFalse(storage.values)

    async def test_silent_flow_review_retries_at_medium_with_the_same_evidence(self):
        from config.v1.agent_run_config import agent_run_config
        from core.v1.services.agents.runtime.model_deadlines import stream_watch
        from core.v1.services.telemetry.observations import (
            ObservedProvider,
            WorkflowObservations,
        )

        candidate = flow_result().output
        source = AISource(uuid4(), "brief", "source", "text/plain", "Consent rules")
        request = replace(self._review_request(candidate), sources=(source,))
        quote = candidate.steps[0].description
        provider = AsyncMock()

        async def generate(sent):
            if provider.generate.await_count == 1:
                async with stream_watch():
                    await asyncio.Event().wait()
            return self._review_result(
                [self._coverage("REQ-001", "/steps/0/description", quote)]
            )

        provider.generate.side_effect = generate
        journal = WorkflowObservations()
        with (
            patch.object(agent_run_config, "AIAE_MODEL_FIRST_RESPONSE_SECONDS", 0.01),
            patch("core.v1.services.agents.runtime.model_work.uniform", return_value=0),
        ):
            result = await review_artifact(
                ObservedProvider(provider, journal),
                request,
                candidate,
                thinking_level="high",
                required_coverage_ids={"REQ-001"},
                require_candidate_quotes=True,
            )
        first, retry = [call.args[0] for call in provider.generate.await_args_list]
        self.assertIs(first.response_schema, ArtifactQualityReview)
        self.assertEqual(first.thinking_level, "high")
        self.assertEqual(retry.thinking_level, "medium")
        self.assertIn(source, first.sources)
        self.assertEqual(retry.sources, first.sources)
        self.assertEqual(retry.messages, first.messages)
        self.assertTrue(retry.recovery)
        self.assertEqual(journal.rows[0]["timeout_origin"], "first_frame")
        self.assertEqual(journal.rows[1]["transport_attempt"], 2)
        self.assertEqual(result.output.coverage[0].candidate_quote, quote)

    async def test_flow_repairs_material_gap_before_spending_on_unrelated_quotes(self):
        candidate = flow_result().output
        bad = self._coverage("REQ-001", "/steps/0/description", "Invented quote")
        gap = dict(
            self._coverage(
                "REQ-002", "/steps/1/description", candidate.steps[1].description
            ),
            status="conflict",
        )
        reply = self._review_result([bad, gap])
        reply.output.findings.append(
            ReviewFinding(
                item_key="REQ-002",
                location="/steps/1",
                issue="Approval is missing",
                evidence="Approval required",
                correction="Add approval",
                severity="material",
                confidence="high",
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = reply
        storage = MemoryArtifactStorage()
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                resume_coverage=True,
                required_coverage_ids={"REQ-001", "REQ-002"},
                storage=storage,
            )
        provider.generate.assert_awaited_once()
        self.assertEqual(
            [r.status for r in caught.exception.review.coverage], ["conflict"]
        )
        self.assertFalse(storage.values)

    async def test_html_correction_preserves_the_verdict_and_other_rows(self):
        html = "<button>Save</button>" * 1000
        app = PrototypeApplication(html=html)
        first = self._coverage("REQ-001", "/html", "<button>Save</button>")
        wrong = self._coverage("REQ-002", "json_pointer: /html", "Save and exit")
        correction = dict(wrong, coverage_index=1, candidate_quote=">Save</button>")
        provider = AsyncMock()
        provider.generate.side_effect = [
            self._review_result([first, wrong]),
            replace(
                self._review_result([wrong]),
                output=dict(
                    corrections=[correction],
                    missing_coverage=[],
                ),
            ),
        ]
        result = await review_artifact(
            provider,
            self._review_request(app),
            app,
            require_candidate_quotes=True,
            resume_coverage=True,
            required_coverage_ids={"REQ-001", "REQ-002"},
        )
        sent = provider.generate.call_args.args[0]
        self.assertFalse(sent.sources)
        self.assertNotIn("REQ-001", sent.messages[-1].text)
        self.assertIn(html, sent.messages[-1].text)
        self.assertEqual(result.output.coverage[0].model_dump(exclude_none=True), first)
        self.assertEqual(result.output.coverage[1].candidate_location, "/html")
        self.assertEqual(result.output.coverage[1].candidate_quote, ">Save</button>")

    @staticmethod
    def _field_refs(request):
        message = next(
            m.text for m in request.messages if "Candidate field references: " in m.text
        )
        index = json.loads(message.split("Candidate field references: ", 1)[1])
        return {path: ref for ref, path in index.items()}

    async def test_reference_resolves_exact_statement_and_cache_revalidates_it(self):
        statement = (
            "BR-01: Block contact when permission is unknown. 未確認の場合は保留。"
        )
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Consent",
                    statements=[
                        ContextPackageStatementOutput(
                            classification="supported", text=statement
                        )
                    ],
                )
            ]
        )
        path = "/sections/0/statements/0/text"
        provider = AsyncMock()
        request = self._review_request(candidate)
        storage = MemoryArtifactStorage()
        options = dict(
            require_candidate_quotes=True,
            storage=storage,
            resume_coverage=True,
            required_coverage_ids={"BR-01"},
        )

        async def respond(sent):
            refs = self._field_refs(sent)
            self.assertEqual(set(refs), {path})
            self.assertEqual(sent.sources[-1].content, candidate.model_dump_json())
            self.assertNotIn(statement, str(sent.messages))
            return self._review_result(
                [
                    dict(
                        self._coverage("BR-01", "ref", None),
                        candidate_reference=refs[path],
                    )
                ]
            )

        provider.generate.side_effect = respond
        for _ in range(2):
            result = await review_artifact(provider, request, candidate, **options)
            check = result.output.coverage[0]
            self.assertEqual(
                (check.candidate_location, check.candidate_quote), (path, statement)
            )
        provider.generate.assert_awaited_once()

    async def test_compact_context_preserves_sources_and_exact_statement_links(self):
        doc, answer = str(uuid4()), str(uuid4())
        statements = [
            ContextPackageStatementOutput(
                text=f"Rule {i} applies to new tasks.",
                classification="supported",
                source_references=[doc, answer] if i == 1 else [doc],
            )
            for i in range(8)
        ]
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(heading="Rules", statements=statements)
            ]
        )
        original = candidate.model_dump_json()
        provider = AsyncMock()

        async def respond(sent):
            compact = sent.sources[-1].content
            self.assertLess(len(compact), len(original))
            decoded = json.loads(compact)
            ids = decoded.pop("source_ids")
            for row in decoded["sections"][0]["statements"]:
                row["source_references"] = [
                    ids[ref] for ref in row["source_references"]
                ]
            self.assertEqual(decoded, json.loads(original))
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage("Rule", "ref", None),
                        candidate_reference=refs["/sections/0/statements/1/text"],
                    )
                ]
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
        )
        self.assertEqual(result.output.coverage[0].candidate_quote, statements[1].text)
        self.assertEqual(candidate.model_dump_json(), original)

    @staticmethod
    def _context_with_two_rules():
        return ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Intake",
                    statements=[
                        ContextPackageStatementOutput(
                            classification="supported", text=text
                        )
                        for text in (
                            "LN-01: Protect identities.",
                            "Replays retain the original ID.",
                            "LN-02: Check permission before contact.",
                        )
                    ],
                )
            ]
        )

    async def test_context_accepts_supporting_detail_but_rejects_another_rule(self):
        candidate = self._context_with_two_rules()
        provider = AsyncMock()

        async def select(sent):
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage("LN-01", "ref", None),
                        candidate_reference=refs[
                            f"/sections/0/statements/{index}/text"
                        ],
                    )
                ]
            )

        provider.generate.side_effect = select
        options = dict(require_candidate_quotes=True, retry_invalid_response=False)
        request = self._review_request(candidate)
        index = 1
        result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            result.output.coverage[0].candidate_quote, "Replays retain the original ID."
        )
        index = 2
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, candidate, **options)

    async def test_context_repairs_wrong_rule_and_can_reopen_full_evidence(self):
        candidate = self._context_with_two_rules()
        statements = candidate.sections[0].statements
        wrong = dict(
            self._coverage("LN-01", "ref", None),
            candidate_reference="/sections/0/statements/2/text",
        )
        sibling = dict(wrong, evidence="LN-02")
        initial = self._review_result([wrong, sibling])

        def patch_result(reference=None):
            rows = (
                [dict(wrong, coverage_index=0, candidate_reference=reference)]
                if reference
                else []
            )
            return replace(
                initial, output={"corrections": rows, "missing_coverage": []}
            )

        for reopen in (False, True):
            with self.subTest(reopen=reopen):
                provider = AsyncMock()
                provider.generate.side_effect = (
                    [
                        initial,
                        patch_result(),
                        patch_result("/sections/0/statements/1/text"),
                    ]
                    if reopen
                    else [initial, patch_result("/sections/0/statements/0/text")]
                )
                result = await review_artifact(
                    provider,
                    self._review_request(candidate),
                    candidate,
                    require_candidate_quotes=True,
                    required_coverage_ids={"LN-01", "LN-02"},
                    repair_review_citations=True,
                )
                requests = [call.args[0] for call in provider.generate.await_args_list]
                self.assertEqual(len(requests), 3 if reopen else 2)
                self.assertEqual(requests[1].sources, ())
                self.assertEqual(len(requests[1].messages), 1)
                text = requests[1].messages[0].text
                self.assertNotIn(statements[1].text, text)
                self.assertNotIn(statements[2].text, text)
                fields = json.loads(text.split("Statement text by key: ")[1])
                self.assertEqual(list(fields.values()), [statements[0].text])
                if reopen:
                    self.assertEqual(requests[2].sources, requests[0].sources)
                self.assertEqual(
                    [row.candidate_quote for row in result.output.coverage],
                    [statements[1 if reopen else 0].text, statements[2].text],
                )

    async def test_context_pointer_must_be_an_indexed_field(self):
        candidate = self._context_with_two_rules()
        provider = AsyncMock()
        path = "/sections/0/statements/0/classification"
        row = dict(self._coverage("LN-01", "ref", None), candidate_reference=path)
        provider.generate.return_value = self._review_result([row])
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )
        self.assertNotIn(path, self._field_refs(provider.generate.await_args.args[0]))

    async def test_catalog_rechecks_wrong_non_data_owner_and_unlocated_gap(self):
        candidate = data_sources_result().output
        reason = "This rule only specifies how to label the contact button."
        candidate.non_data_requirements.append(
            NonDataRequirement(requirement_id="REQ-002", reason=reason)
        )
        original = candidate.model_dump_json()
        field = self._coverage("REQ-001", "/sources/0/fields/0/name", "consent_status")
        non_data = self._coverage("REQ-002", "/non_data_requirements/0/reason", reason)
        wrong = dict(non_data, evidence="REQ-003")
        gap = dict(self._coverage("REQ-004", "global", None), status="missing")
        initial = self._review_result([field, non_data, wrong, gap])
        provider = AsyncMock()
        provider.generate.side_effect = [
            initial,
            replace(
                initial,
                output={
                    "corrections": [
                        dict(field, evidence="REQ-003", coverage_index=2),
                        dict(field, evidence="REQ-004", coverage_index=3),
                    ],
                    "missing_coverage": [],
                },
            ),
        ]
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            repair_review_citations=True,
            required_coverage_ids={"REQ-001", "REQ-002", "REQ-003", "REQ-004"},
        )
        self.assertEqual(provider.generate.await_count, 2)
        first, repair = (call.args[0] for call in provider.generate.await_args_list)
        self.assertEqual(repair.sources, first.sources)
        self.assertIn("consent_status", repair.sources[-1].content)
        self.assertIn(reason, repair.sources[-1].content)
        rows = (
            repair.messages[-1]
            .text.split("Coverage rows to correct: ")[1]
            .splitlines()[0]
        )
        self.assertEqual([row["coverage_index"] for row in json.loads(rows)], [2, 3])
        self.assertEqual(
            [row.candidate_quote for row in result.output.coverage],
            ["consent_status", reason, "consent_status", "consent_status"],
        )
        self.assertEqual(candidate.model_dump_json(), original)

    async def test_catalog_located_gap_still_blocks_approval(self):
        candidate = data_sources_result().output
        provider = AsyncMock()
        gap = dict(
            self._coverage("REQ-001", "/sources/0/fields", None), status="missing"
        )
        provider.generate.return_value = self._review_result([gap])
        with self.assertRaises(QualityReviewError):
            await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                repair_review_citations=True,
                required_coverage_ids={"REQ-001"},
            )
        provider.generate.assert_awaited_once()

    async def test_context_cross_section_detail_requires_a_verified_owner(self):
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            classification="supported", text=text
                        )
                        for text in texts
                    ],
                )
                for heading, texts in (
                    ("Needs", ["LN-01: Preserve the submitted information."]),
                    (
                        "Import rules",
                        ["Retain leading zeros.", "LN-02: Identify duplicates."],
                    ),
                )
            ]
        )
        provider = AsyncMock()

        async def respond(sent):
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage(evidence, "ref", None),
                        candidate_reference=refs[path],
                    )
                    for evidence, path in claims
                ]
            )

        provider.generate.side_effect = respond
        claims = [("LN-01 (import): leading zeros", "/sections/1/statements/0/text")]
        options = dict(require_candidate_quotes=True, retry_invalid_response=False)
        request = self._review_request(candidate)
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, candidate, **options)
        claims.append(("LN-01: Preserve inputs", "/sections/0/statements/0/text"))
        result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            result.output.coverage[0].candidate_quote, "Retain leading zeros."
        )
        claims[0] = ("LN-01 (import): leading zeros", "/sections/1/statements/1/text")
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, candidate, **options)

    async def test_cross_section_repair_requests_one_missing_parent_verdict(self):
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            classification="supported", text=text
                        )
                        for text in texts
                    ],
                )
                for heading, texts in (
                    ("Rules", ["LN-01: Preserve input."]),
                    ("Import", ["Retain zeros.", "Retain whitespace."]),
                )
            ]
        )
        provider = AsyncMock()

        async def respond(sent):
            if sent.response_schema.__name__ != "ReviewCoveragePatch":
                refs = self._field_refs(sent)
                return self._review_result(
                    [
                        dict(
                            self._coverage("LN-01 " + item, "ref", None),
                            candidate_reference=refs[
                                f"/sections/1/statements/{i}/text"
                            ],
                        )
                        for i, item in enumerate(("zeros", "whitespace"))
                    ]
                )
            self.assertIn('"parent_rule_locations"', sent.messages[-1].text)
            corrections = [
                dict(
                    self._coverage(
                        "LN-01 " + item, f"/sections/1/statements/{i}/text", text
                    ),
                    coverage_index=i,
                )
                for i, (item, text) in enumerate(
                    (("zeros", "Retain zeros."), ("whitespace", "Retain whitespace."))
                )
            ]
            parent = self._coverage(
                "LN-01", "/sections/0/statements/0/text", "LN-01: Preserve input."
            )
            return AIResult(
                {"corrections": corrections, "missing_coverage": [parent]},
                "fake",
                "test",
                1,
                1,
                1,
                "a" * 64,
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            repair_review_citations=True,
            resume_coverage=True,
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(len(result.output.coverage), 3)

    async def test_story_decision_reference_must_name_the_same_need(self):
        class Inventory(BaseModel):
            stories: list[dict]

        decisions = [
            "Which fields are mandatory for FR-02?",
            "Which roles can delete for FR-05?",
        ]
        candidate = Inventory(
            stories=[
                {"outcome": "FR-02 Create a task.", "unresolved_decisions": decisions}
            ]
        )
        provider = AsyncMock()

        async def respond(sent):
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage("FR-02: Create a task", "ref", None),
                        candidate_reference=refs["/stories/0/outcome"],
                    ),
                    dict(
                        self._coverage(
                            "FR-02 open item: mandatory fields", "ref", None
                        ),
                        candidate_reference=refs[
                            f"/stories/0/unresolved_decisions/{index}"
                        ],
                    ),
                ]
            )

        provider.generate.side_effect = respond

        async def review():
            return await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                repair_quote_at_claimed_field=True,
                required_coverage_ids={"FR-02"},
                retry_invalid_response=False,
            )

        index = 0
        result = await review()
        self.assertEqual(result.output.coverage[1].candidate_quote, decisions[0])
        provider.generate.assert_awaited_once()
        index = 1
        with self.assertRaises(InvalidReviewResponseError):
            await review()

    async def test_patch_rechecks_only_unresolved_references_and_missing_ids(self):
        class Inventory(BaseModel):
            stories: list[dict]

        candidate = Inventory(
            stories=[
                {"outcome": f"LN-0{i} requires a separate outcome for operation {i}."}
                for i in (1, 2, 3)
            ]
        )
        provider = AsyncMock()
        first_call = None

        async def respond(sent):
            nonlocal first_call
            refs = self._field_refs(sent)

            def row(item, index):
                return dict(
                    self._coverage(f"LN-0{item}", "ref", None),
                    candidate_reference=refs[f"/stories/{index}/outcome"],
                )

            if first_call is None:
                first_call = sent
                # The second claim incorrectly points at the first outcome.
                return self._review_result([row(1, 0), row(2, 0)])
            self.assertEqual(sent.sources, first_call.sources)
            self.assertEqual(sent.response_schema.__name__, "ReviewCoveragePatch")
            self.assertNotIn('"coverage_index": 0', sent.messages[-1].text)
            if provider.generate.await_count == 2:
                self.assertIn('"coverage_index": 1', sent.messages[-1].text)
                corrections = [dict(row(2, 1), coverage_index=1)]
                missing = []
            else:
                self.assertNotIn('"coverage_index": 1', sent.messages[-1].text)
                corrections = []
                missing = [row(3, 2)]
            return replace(
                self._review_result([row(1, 0)]),
                output={
                    "corrections": corrections,
                    "missing_coverage": missing,
                },
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            repair_quote_at_claimed_field=True,
            required_coverage_ids={"LN-01", "LN-02", "LN-03"},
            resume_coverage=True,
        )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(
            [c.candidate_quote for c in result.output.coverage],
            [s["outcome"] for s in candidate.stories],
        )

    async def test_design_reference_stays_with_its_declared_requirement(self):
        class Design(BaseModel):
            steps: list[dict]

        candidate = Design(
            steps=[
                {"description": "Check contact eligibility.", "requirement_ids": [key]}
                for key in ("REQ-001", "REQ-002")
            ]
        )
        provider = AsyncMock()

        async def wrong_step(sent):
            refs = self._field_refs(sent)
            self.assertEqual(
                set(refs), {"/steps/0/description", "/steps/1/description"}
            )
            return self._review_result(
                [
                    dict(
                        self._coverage("REQ-001-SC-01", "ref", None),
                        candidate_reference=refs["/steps/1/description"],
                    )
                ]
            )

        provider.generate.side_effect = wrong_step
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )

    async def test_direct_quote_cannot_bypass_evidence_ownership(self):
        cases = case_fixture().output
        cases.cases[1].expected_result = "Outcome for another scenario."
        context = self._context_with_two_rules()
        plan = prototype_plan()
        plan.coverage = [
            plan.coverage[0].model_copy(
                update={
                    "requirement_id": f"REQ-00{i}",
                    "rationale": f"Owned by requirement {i}.",
                }
            )
            for i in (1, 2)
        ]
        requirements = requirements_result(uuid4()).output
        for draft, subject, location, quote in (
            (cases, "REQ-001-SC-01", "TC-002", cases.cases[1].expected_result),
            (
                cases,
                "REQ-001-SC-01",
                "/cases/1/expected_result",
                cases.cases[1].expected_result,
            ),
            (cases, "REQ-001-SC-01", "/cases", cases.cases[1].expected_result),
            (
                context,
                "LN-01",
                "/sections/0/statements/2/text",
                context.sections[0].statements[2].text,
            ),
            (context, "LN-01", "ref:stale", context.sections[0].statements[0].text),
            (plan, "REQ-001", "/coverage", plan.coverage[1].rationale),
            (plan, "REQ-001", "/coverage/0/requirement_id", "REQ-001"),
            (requirements, "REQ-001", "/requirements/0/requirement_id", "REQ-001"),
        ):
            with (
                self.subTest(location=location),
                self.assertRaises(InvalidReviewResponseError),
            ):
                provider = AsyncMock()
                provider.generate.return_value = self._review_result(
                    [self._coverage(subject, location, quote)]
                )
                await review_artifact(
                    provider,
                    self._review_request(draft),
                    draft,
                    require_candidate_quotes=True,
                    required_coverage_ids={subject},
                    enforce_source_inventory=False,
                    retry_invalid_response=False,
                )

    async def test_old_cached_or_pending_case_proof_cannot_bypass_ownership(self):
        draft = case_fixture().output
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        subject = draft.cases[0].scenario_ids[0]
        request = self._review_request(draft)
        options = dict(
            storage=storage,
            require_candidate_quotes=True,
            required_coverage_ids={subject},
            resume_coverage=True,
            retry_invalid_response=False,
        )
        provider.generate.return_value = self._review_result(
            [self._coverage(subject, "TC-001", draft.cases[0].expected_result)]
        )
        await review_artifact(provider, request, draft, **options)
        (key,) = storage.values
        wrong = self._review_result(
            [self._coverage(subject, "TC-002", draft.cases[1].expected_result)]
        ).output.model_dump()
        for suffix, payload in (
            ("", wrong),
            (".pending", dict(review=wrong, failed_indices=[], missing_ids=[])),
        ):
            storage.values.clear()
            storage.values[key + suffix] = json.dumps(payload).encode()
            with (
                self.subTest(suffix=suffix),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await review_artifact(provider, request, draft, **options)
        provider.generate.assert_awaited_once()

    async def test_scenario_cannot_cite_an_unlinked_visible_case(self):
        draft = case_fixture().output
        provider = AsyncMock()
        missing = draft.cases[1].scenario_ids[0]
        provider.generate.return_value = self._review_result(
            [self._coverage(missing, "TC-001", draft.cases[0].expected_result)]
        )
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider,
                self._review_request(draft),
                draft,
                review_rows={"cases": {0}},
                required_coverage_ids={missing},
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )

    async def test_prototype_repair_sends_only_eligible_plan_fields(self):
        plan = prototype_plan()
        original = plan.coverage[0]
        plan.coverage.append(
            original.model_copy(
                update={
                    "requirement_id": "REQ-999",
                    "rationale": "Unrelated private rationale.",
                }
            )
        )
        provider = AsyncMock()
        row = dict(
            self._coverage(original.requirement_id, "ref", None),
            candidate_reference="stale",
        )

        async def generate(sent):
            if sent.response_schema is ArtifactQualityReview:
                return self._review_result([row])
            self.assertFalse(sent.sources)
            self.assertNotIn("Unrelated private rationale", str(sent.messages))
            refs = self._field_refs(provider.generate.await_args_list[0].args[0])
            selected = refs["/coverage/0/rationale"]
            self.assertIn(selected, sent.candidate_reference_ids)
            self.assertNotIn(
                refs["/coverage/1/rationale"], sent.candidate_reference_ids
            )
            return replace(
                self._review_result([row]),
                output=dict(
                    corrections=[
                        dict(row, coverage_index=0, candidate_reference=selected)
                    ],
                    missing_coverage=[],
                ),
            )

        provider.generate.side_effect = generate
        result = await review_artifact(
            provider,
            self._review_request(plan),
            plan,
            require_candidate_quotes=True,
            required_coverage_ids={original.requirement_id},
            resume_coverage=True,
        )
        self.assertEqual(result.output.coverage[0].candidate_quote, original.rationale)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_review_resolves_visible_keys_across_artifact_types(self):
        async def generate(sent):
            refs = self._field_refs(sent)
            self.assertCountEqual(sent.candidate_reference_ids, refs.values())
            key = next(iter(refs.values()))
            return self._review_result([self._coverage("Evidence", f"ref:{key}", None)])

        for draft in (
            data_sources_result().output,
            mapping_result().output,
            case_fixture().output,
            prototype_plan(),
            architecture(),
            task_plan(),
        ):
            with self.subTest(candidate=type(draft).__name__):
                provider = AsyncMock()
                provider.generate.side_effect = generate
                result = await review_artifact(
                    provider,
                    self._review_request(draft),
                    draft,
                    require_candidate_quotes=True,
                    retry_invalid_response=False,
                )
                provider.generate.assert_awaited_once()
                refs = self._field_refs(provider.generate.await_args.args[0])
                row = result.output.coverage[0]
                self.assertEqual(row.candidate_location, next(iter(refs)))
                self.assertTrue(row.candidate_quote)

    async def test_shared_review_limits_wire_choices_to_the_actual_visible_index(self):
        class Draft(BaseModel):
            items: list[str]

        candidate = Draft(items=["First field.", "Hidden field.", "Last field."])
        provider = AsyncMock()

        async def generate(sent):
            refs = self._field_refs(sent)
            self.assertEqual(set(refs), {"/items/0", "/items/2"})
            self.assertCountEqual(sent.candidate_reference_ids, refs.values())
            wire = compact_schema(
                sent.response_schema,
                candidate_reference_ids=sent.candidate_reference_ids,
            )
            props = wire["$defs"]["CoverageCheck"]["properties"]
            self.assertEqual(
                props["candidate_reference"]["anyOf"],
                [
                    {"type": "string", "enum": list(refs.values())},
                    {"type": "null"},
                ],
            )
            return self._review_result([self._coverage("A", "/items/2", "Last field.")])

        provider.generate.side_effect = generate
        options = dict(require_candidate_quotes=True, review_rows={"items": {0, 2}})
        await review_artifact(
            provider, self._review_request(candidate), candidate, **options
        )
        provider.generate.side_effect = None
        provider.generate.return_value = self._review_result(
            [self._coverage("A", "/items/2", "Last field.")]
        )
        with patch.object(gemini_config, "GEMINI_REVIEW_REFERENCE_LIMIT", 1):
            await review_artifact(
                provider, self._review_request(candidate), candidate, **options
            )
        self.assertFalse(provider.generate.await_args.args[0].candidate_reference_ids)
        sent = provider.generate.await_args.args[0]
        pattern = sent.candidate_reference_pattern
        for key in self._field_refs(sent).values():
            self.assertRegex(key, pattern)
            self.assertNotRegex(key.replace("R", "R0", 1), pattern)
        wire = compact_schema(sent.response_schema, candidate_reference_pattern=pattern)
        prop = wire["$defs"]["CoverageCheck"]["properties"]["candidate_reference"]
        self.assertEqual(
            prop["anyOf"], [{"type": "string", "pattern": pattern}, {"type": "null"}]
        )

    async def test_prototype_repeated_handles_validate_once_and_resume_without_ai(self):
        plan = prototype_plan()
        plan.coverage = [
            plan.coverage[0].model_copy(
                update={
                    "requirement_id": f"REQ-{i + 1:03d}",
                    "rationale": f"Confirm the permitted action for workflow {i}.",
                }
            )
            for i in range(6)
        ]
        provider = AsyncMock()
        storage = MemoryArtifactStorage()
        request = self._review_request(plan)
        options = dict(
            require_candidate_quotes=True,
            required_coverage_ids={r.requirement_id for r in plan.coverage},
            storage=storage,
            resume_coverage=True,
        )
        rows = []

        async def respond(sent):
            refs = self._field_refs(sent)
            self.assertCountEqual(sent.candidate_reference_ids, refs.values())
            for i, item in enumerate(plan.coverage):
                key = refs[f"/coverage/{i}/rationale"]
                rows.append(
                    dict(
                        self._coverage(item.requirement_id, f"ref:{key}", None),
                        candidate_reference=key,
                    )
                )
            return self._review_result(rows)

        provider.generate.side_effect = respond
        with self.assertNoLogs(
            "core.v1.services.agents.runtime.quality_review", level="WARNING"
        ):
            result = await review_artifact(provider, request, plan, **options)
        provider.generate.assert_awaited_once()
        for i, row in enumerate(result.output.coverage):
            self.assertEqual(row.candidate_location, f"/coverage/{i}/rationale")
            self.assertEqual(row.candidate_quote, plan.coverage[i].rationale)
        (key,) = storage.values
        # Switching the provider's enum on or off cannot orphan an otherwise
        # identical pending review. Its visible fields still have to validate.
        storage.values.clear()
        storage.values[key + ".pending"] = json.dumps(
            dict(
                review=self._review_result(rows).output.model_dump(),
                failed_indices=list(range(len(rows))),
                missing_ids=[],
            )
        ).encode()
        with patch.object(gemini_config, "GEMINI_REVIEW_REFERENCE_LIMIT", 0):
            resumed = await review_artifact(provider, request, plan, **options)
        provider.generate.assert_awaited_once()
        self.assertEqual(resumed.output, result.output)
        self.assertEqual(set(storage.values), {key})

        provider.generate.side_effect = None
        other = rows[1]["candidate_reference"]
        for edit in (
            dict(candidate_location=f"ref:{other}"),
            dict(candidate_location=f"ref:{other}", candidate_reference=other),
            dict(candidate_location="ref:unknown", candidate_reference="unknown"),
            dict(candidate_quote="Unverified claim"),
        ):
            with self.subTest(edit=edit), self.assertRaises(InvalidReviewResponseError):
                provider.generate.return_value = self._review_result(
                    [dict(rows[0], **edit), *rows[1:]]
                )
                await review_artifact(
                    provider,
                    request,
                    plan,
                    require_candidate_quotes=True,
                    retry_invalid_response=False,
                )

    async def test_reference_rejects_other_case_stale_draft_and_conflicting_input(self):
        candidate = case_fixture().output
        request = self._review_request(candidate)
        options = dict(
            require_candidate_quotes=True,
            retry_invalid_response=False,
            required_coverage_ids={"REQ-001-SC-01"},
        )
        provider = AsyncMock()
        selected = {}

        async def choose(sent):
            refs = self._field_refs(sent)
            row = dict(
                self._coverage("REQ-001-SC-01", "ref", None),
                candidate_reference=refs["/cases/0/expected_result"],
            )
            selected.update(row)
            return self._review_result([row])

        provider.generate.side_effect = choose
        result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(
            result.output.coverage[0].candidate_quote,
            candidate.cases[0].expected_result,
        )
        refs = self._field_refs(provider.generate.await_args.args[0])
        provider.generate.side_effect = None
        for location, ref in (
            ("ref", refs["/cases/0/expected_result"]),
            ("ref: " + selected["candidate_reference"], None),
            ("ref", "ref:" + selected["candidate_reference"]),
            (
                selected["candidate_reference"],
                "ref: " + selected["candidate_reference"],
            ),
            (
                "ref:" + refs["/cases/0/expected_result"],
                refs["/cases/0/expected_result"],
            ),
            (refs["/cases/0/expected_result"], None),
        ):
            row = dict(
                selected,
                candidate_location=location,
                candidate_reference=ref,
                candidate_quote=candidate.cases[0].expected_result[:15],
            )
            provider.generate.return_value = self._review_result([row])
            provider.generate.reset_mock()
            resolved = await review_artifact(provider, request, candidate, **options)
            provider.generate.assert_awaited_once()
            self.assertEqual(
                resolved.output.coverage[0].candidate_location,
                "/cases/0/expected_result",
            )
        changed = candidate.model_copy(deep=True)
        changed.cases[0].expected_result = "A different result is recorded."
        for draft, row in (
            (
                candidate,
                dict(selected, candidate_reference=refs["/cases/1/expected_result"]),
            ),
            (candidate, dict(selected, candidate_location="/cases/1/expected_result")),
            (candidate, dict(selected, candidate_quote="invented")),
            (
                candidate,
                dict(
                    selected,
                    candidate_reference="unknown",
                    candidate_location="/cases/0/expected_result",
                    candidate_quote=candidate.cases[0].expected_result,
                ),
            ),
            (changed, selected),
            (
                candidate,
                dict(
                    selected,
                    candidate_location="ref: " + refs["/cases/1/expected_result"],
                ),
            ),
            (
                candidate,
                dict(
                    selected,
                    candidate_reference="ref:ref:" + selected["candidate_reference"],
                ),
            ),
            (
                changed,
                dict(
                    selected,
                    candidate_location="ref:" + selected["candidate_reference"],
                ),
            ),
            (
                candidate,
                dict(
                    selected,
                    candidate_location="ref:" + refs["/cases/1/expected_result"],
                    candidate_reference=refs["/cases/1/expected_result"],
                ),
            ),
        ):
            provider.generate.return_value = self._review_result([row])
            with self.subTest(row=row), self.assertRaises(InvalidReviewResponseError):
                await review_artifact(provider, request, draft, **options)

    async def test_one_bad_requirement_reference_uses_only_that_scenario(self):
        candidate = requirements_result(uuid4()).output
        first, second = candidate.requirements[0].acceptance_scenarios[:2]
        first.then = "Eligible customers receive a dated receipt."
        second.then = "Unrelated confidential decision."
        subject = first.scenario_id
        provider = AsyncMock()
        invalid = dict(
            self._coverage(subject, "ref", None), candidate_reference="stale"
        )

        async def generate(sent):
            if sent.response_schema is ArtifactQualityReview:
                return self._review_result([invalid])
            self.assertEqual(sent.sources, ())
            self.assertEqual(len(sent.messages), 1)
            self.assertIn(first.then, sent.messages[0].text)
            self.assertNotIn(second.then, sent.messages[0].text)
            self.assertNotIn("entire conversation", sent.messages[0].text)
            self.assertEqual(
                sent.thinking_level, gemini_config.GEMINI_ROUTING_THINKING_LEVEL
            )
            path = "/requirements/0/acceptance_scenarios/0/then"
            return replace(
                self._review_result([invalid]),
                output={
                    "corrections": [
                        dict(invalid, coverage_index=0, candidate_reference=path)
                    ],
                    "missing_coverage": [],
                },
            )

        provider.generate.side_effect = generate
        result = await review_artifact(
            provider,
            replace(
                self._review_request(candidate),
                messages=(AIMessage("user", "entire conversation"),),
            ),
            candidate,
            require_candidate_quotes=True,
            required_coverage_ids={subject},
            resume_coverage=True,
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(result.output.coverage[0].candidate_quote, first.then)

    async def test_registered_story_pointer_requires_the_correct_owner(self):
        class Inventory(BaseModel):
            stories: list[dict]

        candidate = Inventory(
            stories=[
                {"outcome": "FR-01 Inspect the approval."},
                {"outcome": "FR-02 Issue a receipt."},
            ]
        )
        for index in (0, 1):
            provider = AsyncMock()
            row = dict(
                self._coverage("FR-01", "ref", None),
                candidate_reference=f"/stories/{index}/outcome",
            )
            provider.generate.return_value = self._review_result([row])
            call = review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                repair_quote_at_claimed_field=True,
                required_coverage_ids={"FR-01"},
                retry_invalid_response=False,
            )
            if index == 0:
                result = await call
                self.assertEqual(
                    result.output.coverage[0].candidate_quote,
                    candidate.stories[0]["outcome"],
                )
            else:
                with self.assertRaises(InvalidReviewResponseError):
                    await call
            provider.generate.assert_awaited_once()

    async def test_bad_case_reference_retries_only_that_scenarios_fields(self):
        candidate = case_fixture().output
        scenario = "REQ-001-SC-01"
        provider = AsyncMock()
        invalid = dict(
            self._coverage(scenario, "ref", None), candidate_reference="stale"
        )

        async def generate(sent):
            if sent.response_schema is ArtifactQualityReview:
                return self._review_result([invalid])
            refs = self._field_refs(provider.generate.await_args_list[0].args[0])
            chosen = refs["/cases/0/expected_result"]
            self.assertEqual(sent.sources, ())
            self.assertIn(
                '"rejection_reason": "unknown_reference"', sent.messages[-1].text
            )
            self.assertIn(chosen, sent.candidate_reference_ids)
            self.assertNotIn(
                refs["/cases/1/expected_result"], sent.candidate_reference_ids
            )
            self.assertIn(chosen, sent.messages[-1].text)
            self.assertNotIn(refs["/cases/1/expected_result"], sent.messages[-1].text)
            return replace(
                self._review_result([invalid]),
                output={
                    "corrections": [
                        dict(
                            invalid,
                            coverage_index=0,
                            candidate_reference=chosen,
                            candidate_location=f"ref:{chosen}",
                        )
                    ],
                    "missing_coverage": [],
                },
            )

        provider.generate.side_effect = generate
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            required_coverage_ids={scenario},
            resume_coverage=True,
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            result.output.coverage[0].candidate_location, "/cases/0/expected_result"
        )

    async def test_unsupported_citation_preserves_evidence_and_blocks_approval(self):
        for candidate, subject, location in (
            (case_fixture().output, "REQ-001-SC-01", "/cases/0"),
            (mapping_result().output, "REQ-001", "/feature_feasibility/0"),
        ):
            with self.subTest(subject=subject):
                invalid = dict(
                    self._coverage(subject, "ref", None), candidate_reference="stale"
                )
                correction = dict(
                    invalid,
                    coverage_index=0,
                    candidate_location=location,
                    candidate_reference=None,
                    status="unsupported",
                    explanation="No eligible field supports this claim.",
                )
                provider = AsyncMock()
                provider.generate.side_effect = [
                    self._review_result([invalid]),
                    replace(
                        self._review_result([invalid]),
                        output={"corrections": [correction], "missing_coverage": []},
                    ),
                ]
                with self.assertRaises(QualityReviewError) as failed:
                    await review_artifact(
                        provider,
                        self._review_request(candidate),
                        candidate,
                        require_candidate_quotes=True,
                        required_coverage_ids={subject},
                        repair_review_citations=True,
                        resume_coverage=True,
                    )
                self.assertEqual(provider.generate.await_count, 2)
                message = provider.generate.await_args.args[0].messages[-1].text
                self.assertIn("copy evidence exactly", message)
                self.assertIn("If no eligible field supports covered", message)
                self.assertNotIn(r"\nReturn", message)
                (row,) = failed.exception.review.coverage
                self.assertEqual(row.evidence, subject)
                self.assertEqual(row.status, "unsupported")
                self.assertIsNone(row.candidate_reference)
                self.assertIsNone(row.candidate_quote)

    async def test_case_review_repairs_a_unique_step_index_within_the_scenario(self):
        candidate = case_fixture().output
        case = candidate.cases[0]
        scenario = case.scenario_ids[0]
        case.steps = ["Open the assigned record.", "Withdraw the saved permission."]
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(
            [self._coverage(scenario, "/cases/0/steps/0", case.steps[1])]
        )
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            required_coverage_ids={scenario},
            require_candidate_quotes=True,
            retry_invalid_response=False,
        )
        self.assertEqual(
            result.output.coverage[0].candidate_location, "/cases/0/steps/1"
        )
        provider.generate.assert_awaited_once()

    async def test_case_review_leaves_ambiguous_and_wrong_owner_steps_for_repair(self):
        for wrong_owner in (False, True):
            with self.subTest(wrong_owner=wrong_owner):
                candidate = case_fixture().output
                scenario = candidate.cases[0].scenario_ids[0]
                row_index = int(wrong_owner)
                candidate.cases[row_index].steps = [
                    "Open.",
                    "Blocked.",
                    "Blocked." if not wrong_owner else "Close.",
                ]
                provider = AsyncMock()
                provider.generate.return_value = self._review_result(
                    [
                        self._coverage(
                            scenario, f"/cases/{row_index}/steps/0", "Blocked."
                        )
                    ]
                )
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        self._review_request(candidate),
                        candidate,
                        required_coverage_ids={scenario},
                        require_candidate_quotes=True,
                        retry_invalid_response=False,
                    )
                provider.generate.assert_awaited_once()

    async def test_case_conflict_reference_keeps_repair_local_and_blocking(self):
        candidate = case_fixture().output
        provider = AsyncMock()
        scenario = "REQ-001-SC-01"

        async def review(sent):
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage(scenario, "ref", None),
                        candidate_reference=refs[path],
                        status="conflict",
                    ),
                    dict(
                        self._coverage("REQ-001-SC-02", "/cases/1/steps/0", None),
                        status="conflict",
                    ),
                ]
            )

        provider.generate.side_effect = review
        for path, expected in (
            ("/cases/0/expected_result", {"TC-001", "TC-002"}),
            ("/cases/1/expected_result", set()),
        ):
            with (
                self.subTest(path=path),
                self.assertRaises(QualityReviewError) as caught,
            ):
                await review_artifact(
                    provider,
                    self._review_request(candidate),
                    candidate,
                    require_candidate_quotes=True,
                    required_coverage_ids={scenario, "REQ-001-SC-02"},
                )
            self.assertEqual(set(caught.exception.item_reviews), expected)
            self.assertEqual(len(caught.exception.review.findings), 2)
            self.assertEqual(caught.exception.review.coverage[0].status, "conflict")

    async def test_task_cannot_reopen_a_scope_decision_with_a_saved_reply(self):
        plan = task_plan()
        question = "Which market is in scope?"
        plan.tasks[0].open_decisions = [question]
        plan.tasks[0].blockers = [question]
        provider = AsyncMock()
        request = AIRequest(
            "Review",
            (AIMessage("user", "The owner selected Japan.", (question,)),),
            (),
            type(plan),
            "test",
            "v1",
            "low",
        )
        with self.assertRaises(QualityReviewError) as error:
            await review_artifact(provider, request, plan)
        self.assertIn("/tasks/0/open_decisions/0", error.exception.detail)
        self.assertIn("/tasks/0/blockers/0", error.exception.detail)
        provider.generate.assert_not_awaited()

    async def test_reopened_question_requires_repair_before_artifact_review(self):
        candidate = requirements_result(uuid4()).output
        candidate.open_questions = ["WHICH MARKET IS IN SCOPE."]
        provider = AsyncMock()
        request = AIRequest(
            "Review",
            (
                AIMessage(
                    "user", "The owner answered Japan.", ("Which market is in scope?",)
                ),
            ),
            (),
            type(candidate),
            "test",
            "v1",
            "low",
        )
        with self.assertRaises(QualityReviewError) as failure:
            await review_artifact(provider, request, candidate)
        self.assertIn("/open_questions/0", failure.exception.detail)
        self.assertIn("ask for that detail only", failure.exception.detail)
        provider.generate.assert_not_awaited()

        candidate.open_questions = ["Which Japanese regions are in scope?"]
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Market scope",
                        candidate_location="/open_questions/0",
                        status="covered",
                        explanation="Only the remaining geographic detail is open.",
                    )
                ],
                decision_checks=[],
                findings=[],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )
        await review_artifact(provider, request, candidate)
        provider.generate.assert_awaited_once()

    async def test_revised_cases_use_stable_ids_for_scenario_citations(self):
        candidate = case_fixture().output
        candidate.cases.reverse()
        case = candidate.cases[-1]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case.scenario_ids[0],
                    candidate_location=case.case_id,
                    candidate_quote=case.expected_result,
                    status="covered",
                    explanation="The case checks the saved outcome.",
                )
            ],
            findings=[],
            decision_checks=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        request = AIRequest("Review", (), (), type(candidate), "test", "v1", "low")
        await review_artifact(
            provider,
            request,
            candidate,
            require_candidate_quotes=True,
            required_coverage_ids=set(case.scenario_ids),
        )
        provider.generate.assert_awaited_once()
        messages = provider.generate.call_args.args[0].messages
        self.assertTrue(any('"TC-001": ["REQ-001-SC-01"]' in m.text for m in messages))

    async def test_decision_conflict_preserves_a_recorded_answer_during_repair(self):
        candidate = GroundedChatOutput(
            answer="The deadline window is open.", evidence_basis="conversation"
        )
        request = AIRequest("Review", (), (), GroundedChatOutput, "test", "v1", "low")
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Deadline policy",
                    candidate_location="/answer",
                    status="covered",
                    explanation="The candidate addresses deadline policy.",
                )
            ],
            decision_checks=[
                dict(
                    pending_decision="The recorded answer is 24 hours.",
                    candidate_assertion=candidate.answer,
                    candidate_location="/answer",
                    status="conflict",
                    explanation="The candidate ignores the recorded answer.",
                )
            ],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as failure:
            await review_artifact(provider, request, candidate)
        self.assertIn(
            "Use the recorded answer when available.", failure.exception.detail
        )

    async def test_requirement_id_paths_bind_to_the_named_requirement(self):
        class Baseline(BaseModel):
            requirements: list[dict]

        candidate = Baseline(
            requirements=[
                {
                    "requirement_id": "REQ-001",
                    "description": "First outcome",
                    "implementation_details": [{"detail": "First rule"}],
                    "acceptance_scenarios": [
                        {"scenario_id": "REQ-001-SC-01", "then": "First result"}
                    ],
                },
                {
                    "requirement_id": "REQ-002",
                    "description": "Second outcome",
                    "implementation_details": [{"detail": "Second rule"}],
                },
            ]
        )
        request = AIRequest("Review", (), (), Baseline, "test", "v1", "low")
        examples = (
            (
                "REQ-001/implementation_details/0",
                "First rule",
                "/implementation_details/0",
            ),
            (
                "REQ-001.implementation_details[0].detail",
                "First rule",
                "/implementation_details/0/detail",
            ),
            (
                "candidate-for-review.json#/requirements/0/description",
                "First outcome",
                "/description",
            ),
            ("approved-input.json#/requirements/0/description", "First outcome", None),
            (
                "candidate-for-review.json#/requirements/0/description",
                "Second outcome",
                None,
            ),
            ("REQ-001.description", "First outcome", "/description"),
            ("REQ-001-SC-01.then", "First result", "/acceptance_scenarios/0/then"),
            ("REQ-001/implementation_details/0", "Second rule", None),
            ("REQ-001.implementation_details[0].detail", "Second rule", None),
            ("REQ-001.description", "First rule", None),
            ("REQ-001-SC-02.then", "First result", None),
        )
        for citation, quote, suffix in examples:
            with self.subTest(citation=citation, quote=quote):
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="REQ-001",
                            candidate_location=citation,
                            candidate_quote=quote,
                            status="covered",
                            explanation="Check the cited requirement",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.side_effect = [
                    AIResult(
                        review.model_copy(deep=True), "fake", "test", 1, 1, 1, "a" * 64
                    )
                    for _ in range(3)
                ]
                if suffix:
                    result = await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )
                    self.assertEqual(
                        result.output.coverage[0].candidate_location,
                        f"/requirements/0{suffix}",
                    )
                    provider.generate.assert_awaited_once()
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider, request, candidate, require_candidate_quotes=True
                        )

    async def test_relative_case_path_requires_an_exact_quote_in_the_claimed_row(self):
        class Cases(BaseModel):
            cases: list[dict[str, str]]

        candidate = Cases(
            cases=[
                {"expected_result": "First result"},
                {"expected_result": "Second result"},
            ]
        )
        request = AIRequest("Review", (), (), Cases, "test", "v1", "low")
        for quote, valid in [("First result", True), ("Second result", False)]:
            with self.subTest(quote=quote):
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="TC-001",
                            candidate_location="cases[0]",
                            candidate_quote=quote,
                            status="covered",
                            explanation="Check the exact case",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.side_effect = [
                    AIResult(
                        review.model_copy(deep=True), "fake", "test", 1, 1, 1, "a" * 64
                    )
                    for _ in range(3)
                ]
                if valid:
                    result = await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )
                    self.assertEqual(
                        result.output.coverage[0].candidate_location, "/cases/0"
                    )
                    provider.generate.assert_awaited_once()
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider, request, candidate, require_candidate_quotes=True
                        )

    async def test_requirements_review_verifies_first_pass_field_selection(self):
        candidate = requirements_result(uuid4()).output
        first = candidate.requirements[0]
        first.exclusions = ["Shared lists are excluded."]
        second = first.model_copy(deep=True)
        second.requirement_id = "REQ-002"
        candidate.requirements.append(second)
        first_path = "/requirements/0/exclusions/0"
        second_path = "/requirements/1/exclusions/0"
        provider = AsyncMock()

        async def respond(sent):
            self.assertIn('set candidate_location to "ref"', sent.system_instruction)
            self.assertNotIn("prefer a reference", sent.system_instruction)
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage("REQ-001", "ref", None),
                        candidate_reference=refs[first_path],
                    ),
                    dict(
                        self._coverage("REQ-002", "ref", None),
                        candidate_reference=second_path,
                    ),
                ]
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            required_coverage_ids={"REQ-001", "REQ-002"},
            resume_coverage=True,
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(
            [row.candidate_location for row in result.output.coverage],
            [first_path, second_path],
        )
        self.assertEqual(
            [row.candidate_quote for row in result.output.coverage],
            first.exclusions * 2,
        )

    async def test_requirements_review_checks_the_owner_of_wrapped_locations(self):
        candidate = requirements_result(uuid4()).output
        first = candidate.requirements[0]
        first.exclusions = ["Shared lists are excluded."]
        second = first.model_copy(deep=True)
        second.requirement_id = "REQ-002"
        candidate.requirements.append(second)
        first_path = "/requirements/0/exclusions/0"
        wrapped = json.dumps({"pointer": first_path})
        for subject, reference, location, quote, valid in (
            ("REQ-001", None, wrapped, first.exclusions[0], True),
            ("REQ-002", None, wrapped, second.exclusions[0], False),
            ("REQ-002", first_path, "ref", None, False),
            ("REQ-001", None, "ref", None, False),
            ("REQ-001", "/requirements/0/source_references/0", "ref", None, False),
        ):
            with self.subTest(subject=subject, reference=reference, location=location):
                provider = AsyncMock()
                provider.generate.return_value = self._review_result(
                    [
                        dict(
                            self._coverage(subject, location, quote),
                            candidate_reference=reference,
                        ),
                    ]
                )
                options = dict(
                    require_candidate_quotes=True, retry_invalid_response=False
                )
                if valid:
                    result = await review_artifact(
                        provider, self._review_request(candidate), candidate, **options
                    )
                    self.assertEqual(
                        result.output.coverage[0].candidate_location, first_path
                    )
                    provider.generate.assert_awaited_once()
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider,
                            self._review_request(candidate),
                            candidate,
                            **options,
                        )

    async def test_requirement_ref_with_unique_quote_needs_no_second_call(self):
        candidate = requirements_result(uuid4()).output
        item = candidate.requirements[0]
        scenario = item.acceptance_scenarios[0]
        scenario.then = "The session ends and the user returns to the sign-in screen."
        item.exclusions = ["Shared task lists and calendar integrations are excluded."]
        rows = [
            self._coverage("REQ-001", "/requirements/0/description", item.description)
            for _ in range(24)
        ]
        rows[17] = self._coverage(scenario.scenario_id, "ref", scenario.then)
        rows[19] = self._coverage(
            "Out-of-scope tasks", "ref", "Shared task lists and calendar integrations"
        )
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(rows)
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
        )
        provider.generate.assert_awaited_once()
        checks = result.output.coverage
        self.assertEqual(len(checks), 24)
        self.assertEqual(
            checks[17].candidate_location, "/requirements/0/acceptance_scenarios/0/then"
        )
        self.assertEqual(checks[19].candidate_location, "/requirements/0/exclusions/0")
        self.assertEqual(checks[19].candidate_quote, rows[19]["candidate_quote"])

    async def test_prefixed_requirement_pointer_repairs_only_the_quoted_field(self):
        candidate = requirements_result(uuid4()).output
        for i in (2, 3):
            item = candidate.requirements[0].model_copy(deep=True)
            item.requirement_id = f"REQ-{i:03}"
            candidate.requirements.append(item)
        quote = "Shared task lists and calendar integrations are excluded."
        candidate.requirements[2].exclusions = [quote]
        path = "/requirements/2/exclusions/0"
        prefixed = "/ref" + path
        row = self._coverage("REQ-003", prefixed, quote)
        provider = AsyncMock()
        request = self._review_request(candidate)
        options = dict(
            require_candidate_quotes=True,
            required_coverage_ids={"REQ-003"},
            resume_coverage=True,
        )
        provider.generate.return_value = self._review_result([row])
        result = await review_artifact(provider, request, candidate, **options)
        provider.generate.assert_awaited_once()
        self.assertEqual(result.output.coverage[0].candidate_location, path)
        self.assertEqual(result.output.coverage[0].candidate_quote, quote)

        # A correction can repeat the same extra prefix in the reference slot.
        provider.reset_mock()
        initial = self._review_result([dict(row, candidate_quote="...")])
        provider.generate.side_effect = [
            initial,
            replace(
                initial,
                output={
                    "corrections": [
                        dict(
                            row,
                            coverage_index=0,
                            candidate_location="ref",
                            candidate_reference=prefixed,
                        )
                    ],
                    "missing_coverage": [],
                },
            ),
        ]
        result = await review_artifact(provider, request, candidate, **options)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(result.output.coverage[0].candidate_location, path)

        provider.generate.side_effect = None
        for invalid in (
            dict(row, evidence="REQ-002"),
            dict(row, candidate_location="/ref/requirements/1/exclusions/0"),
            dict(row, candidate_reference="stale"),
            dict(row, candidate_quote="..."),
        ):
            with self.subTest(invalid=invalid):
                provider.generate.return_value = self._review_result([invalid])
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        request,
                        candidate,
                        require_candidate_quotes=True,
                        retry_invalid_response=False,
                    )
        candidate.requirements[1].exclusions = [quote]
        provider.generate.return_value = self._review_result([row])
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider, request, candidate, **options, retry_invalid_response=False
            )

    async def test_same_schema_reuse_keeps_candidates_separate(self):
        candidate = requirements_result(uuid4()).output
        request = self._review_request(candidate)
        provider = AsyncMock()
        schema = type(candidate)
        with patch.object(
            schema, "model_json_schema", wraps=schema.model_json_schema
        ) as builder:
            for body in ["Unique first requirement", "Distinct replacement"]:
                candidate.requirements[0].description = body
                provider.generate.return_value = self._review_result(
                    [self._coverage("REQ-001", "/requirements/0/description", body)]
                )
                await review_artifact(
                    provider, request, candidate, require_candidate_quotes=True
                )
                sources = provider.generate.await_args.args[0].sources
                self.assertIn(
                    body,
                    next(
                        s.content
                        for s in sources
                        if s.category == "candidate_for_review"
                    ),
                )
            self.assertLessEqual(builder.call_count, 1)

    async def test_requirement_reference_uses_same_pointer_rules_as_location(self):
        candidate = requirements_result(uuid4()).output
        scenario = candidate.requirements[0].acceptance_scenarios[0]
        pointer = "/requirements/0/acceptance_scenarios/0/then"
        for ref in (
            r"\/requirements\/0\/acceptance_scenarios\/0\/then",
            "candidate-for-review.json#" + pointer,
            "$.requirements[0].acceptance_scenarios[0].then",
        ):
            provider = AsyncMock()
            row = dict(
                self._coverage("REQ-001-SC-01", "ref", None), candidate_reference=ref
            )
            provider.generate.return_value = self._review_result([row])
            result = await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
            )
            proof = result.output.coverage[0]
            self.assertEqual(
                (proof.candidate_location, proof.candidate_quote),
                (pointer, scenario.then),
            )
            self.assertEqual(provider.generate.await_count, 1)
        for subject, ref in [
            ("REQ-001-SC-02", "#" + pointer),
            ("REQ-001", "other.json#" + pointer),
            ("REQ-001", "$.requirements[0].source_references[0]"),
        ]:
            provider = AsyncMock()
            row = dict(self._coverage(subject, "ref", None), candidate_reference=ref)
            provider.generate.return_value = self._review_result([row])
            with self.assertRaises(InvalidReviewResponseError):
                await review_artifact(
                    provider,
                    self._review_request(candidate),
                    candidate,
                    require_candidate_quotes=True,
                    retry_invalid_response=False,
                )

    async def test_requirement_ref_recovery_rejects_unsafe_citations(self):
        candidate = requirements_result(uuid4()).output
        item = candidate.requirements[0]
        scenario = item.acceptance_scenarios[0]
        scenario.then = "This result belongs to the first scenario alone."
        for row in (
            self._coverage("REQ-001", "ref", scenario.given),
            self._coverage("REQ-001", "ref", "This was never specified."),
            self._coverage("REQ-001", "ref", item.source_references[0]),
            self._coverage("REQ-001-SC-02", "ref", scenario.then),
            self._coverage("REQ-001", "/requirements/0/description", scenario.then),
            dict(
                self._coverage("REQ-001", "ref", scenario.then),
                candidate_reference="stale",
            ),
        ):
            with self.subTest(row=row):
                provider = AsyncMock()
                provider.generate.return_value = self._review_result([row])
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        self._review_request(candidate),
                        candidate,
                        require_candidate_quotes=True,
                    )

    async def test_jsonpath_citations_resolve_to_the_same_exact_candidate_field(self):
        candidate = requirements_result(uuid4()).output
        quote = candidate.requirements[0].acceptance_scenarios[0].then
        request = AIRequest("Review", (), (), type(candidate), "test", "v1", "low")
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="AC-001",
                    candidate_location="$.requirements[0].acceptance_scenarios[0].then",
                    candidate_quote=quote,
                    status="covered",
                    explanation="Exact candidate text",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        result = await review_artifact(
            provider, request, candidate, require_candidate_quotes=True
        )
        self.assertEqual(
            result.output.coverage[0].candidate_location,
            "/requirements/0/acceptance_scenarios/0/then",
        )
        self.assertEqual(provider.generate.await_count, 1)

    async def test_jsonpath_does_not_allow_wrong_quotes_or_wildcard_paths(self):
        candidate = GroundedChatOutput(answer="Actual answer", evidence_basis="none")
        request = AIRequest("Review", (), (), type(candidate), "test", "v1", "low")
        for path, quote in [("$.answer", "Invented quote"), ("$.*", candidate.answer)]:
            with self.subTest(path=path):
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="AC-001",
                            candidate_location=path,
                            candidate_quote=quote,
                            status="covered",
                            explanation="Invalid citation",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.return_value = AIResult(
                    review, "fake", "test", 1, 1, 1, "a" * 64
                )
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )

    async def test_json_pointer_fragment_keeps_the_quote_at_the_claimed_location(self):
        candidate = requirements_result(uuid4()).output
        request = AIRequest("Review", (), (), type(candidate), "test", "v1", "low")
        scenario = candidate.requirements[0].acceptance_scenarios[0]
        pointer = "/requirements/0/acceptance_scenarios/0"
        for path, valid in [(pointer, True), (f"{pointer}/when", False)]:
            with self.subTest(path=path):
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="AC-001",
                            candidate_location=f"#{path}",
                            candidate_quote=scenario.then,
                            status="covered",
                            explanation="Inspect the acceptance scenario",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.return_value = AIResult(
                    review, "fake", "test", 1, 1, 1, "a" * 64
                )
                if valid:
                    result = await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )
                    self.assertEqual(result.output.coverage[0].candidate_location, path)
                    provider.generate.assert_awaited_once()
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider, request, candidate, require_candidate_quotes=True
                        )

    async def test_invalid_citations_retain_safe_diagnostics_after_retry_exhaustion(
        self,
    ):
        candidate = GroundedChatOutput(
            answer="Actual saved answer", evidence_basis="none"
        )
        request = AIRequest("Review", (), (), type(candidate), "test", "v1", "low")
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="PRIVATE_SOURCE",
                    candidate_location="/wrong/path",
                    candidate_quote=candidate.answer,
                    status="covered",
                    explanation="Check the answer",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(InvalidReviewResponseError) as caught:
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        diagnostics = caught.exception.diagnostics
        self.assertEqual(len(diagnostics["attempts"]), 3)
        self.assertEqual(len(caught.exception.usage), 3)
        self.assertEqual(sum(r.input_token_count for r in caught.exception.usage), 3)
        issue = diagnostics["attempts"][-1]["issues"][0]
        self.assertEqual(issue["code"], "candidate_quote_mismatch")
        self.assertEqual(issue["candidate_location"], "/wrong/path")
        self.assertIn("/answer", issue["matching_locations"])
        self.assertNotIn("PRIVATE_SOURCE", str(diagnostics))
        self.assertNotIn(candidate.answer, str(diagnostics))

    async def test_failed_mapping_reference_targets_its_row_and_still_blocks(self):
        draft = mapping_result().output
        provider = AsyncMock()
        path = "/feature_feasibility/0/feasible_scope"

        async def respond(sent):
            row = self._coverage("REQ-001", "ref", None)
            row.update(
                status="unsupported", candidate_reference=self._field_refs(sent)[path]
            )
            return self._review_result([row])

        provider.generate.side_effect = respond
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(
                provider,
                self._review_request(draft),
                draft,
                required_coverage_ids={"REQ-001"},
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )
        self.assertEqual(caught.exception.review.findings[0].location, path)
        self.assertEqual(provider.generate.await_count, 1)

    async def test_mapping_citations_use_only_the_owning_requirement(self):
        draft = mapping_result().output
        first = draft.feature_feasibility[0]
        draft.feature_feasibility.append(
            first.model_copy(
                update={
                    "requirement_id": "REQ-002",
                    "feasible_scope": "Private second verdict.",
                }
            )
        )
        provider = AsyncMock()
        options = dict(
            required_coverage_ids={"REQ-001"},
            require_candidate_quotes=True,
            repair_review_citations=True,
            resume_coverage=True,
        )
        provider.generate.return_value = self._review_result(
            [self._coverage("REQ-001", "ref", first.feasible_scope)]
        )
        await review_artifact(provider, self._review_request(draft), draft, **options)
        self.assertEqual(provider.generate.await_count, 1)
        provider.generate.reset_mock()
        invalid = dict(
            self._coverage("REQ-001", "ref", None), candidate_reference="stale"
        )

        async def respond(sent):
            if sent.response_schema is ArtifactQualityReview:
                return self._review_result([invalid])
            refs = self._field_refs(provider.generate.await_args_list[0].args[0])
            selected = refs["/feature_feasibility/0/feasible_scope"]
            self.assertEqual(sent.sources, ())
            self.assertIn(selected, sent.messages[-1].text)
            self.assertNotIn("Private second verdict", sent.messages[-1].text)
            return replace(
                self._review_result([invalid]),
                output={
                    "corrections": [
                        dict(invalid, coverage_index=0, candidate_reference=selected)
                    ],
                    "missing_coverage": [],
                },
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider, self._review_request(draft), draft, **options
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            result.output.coverage[0].candidate_quote, first.feasible_scope
        )

    async def test_mapping_rationale_reference_supplements_owned_evidence(self):
        draft = mapping_result().output
        provider = AsyncMock()
        paths = ["/design_rationale"]
        supplements = []

        async def respond(sent):
            refs = self._field_refs(sent)
            return self._review_result(
                [
                    dict(
                        self._coverage("REQ-001", "ref", None),
                        candidate_reference=refs[path],
                    )
                    for path in paths
                ]
                + supplements
            )

        provider.generate.side_effect = respond
        options = dict(require_candidate_quotes=True, retry_invalid_response=False)
        request = self._review_request(draft)
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(provider, request, draft, **options)
        paths.append("/feature_feasibility/0/feasible_scope")
        result = await review_artifact(provider, request, draft, **options)
        self.assertEqual(
            result.output.coverage[0].candidate_quote, draft.design_rationale
        )
        paths.pop()
        for location in ("ref", "//feature_feasibility/0/feasible_scope"):
            supplements = [
                self._coverage(
                    "REQ-001", location, draft.feature_feasibility[0].feasible_scope
                )
            ]
            await review_artifact(
                provider,
                request,
                draft,
                required_coverage_ids={"REQ-001"},
                repair_review_citations=True,
                **options,
            )

    async def test_mapping_quotes_cannot_substitute_another_requirement(self):
        draft = mapping_result().output
        foreign = draft.feature_feasibility[0].model_copy(
            update={"requirement_id": "REQ-002", "feasible_scope": "Second scope"}
        )
        draft.feature_feasibility.append(foreign)
        draft.mappings.append(
            draft.mappings[0].model_copy(
                update={
                    "mapping_id": "MAP-002",
                    "requirement_ids": ["REQ-002"],
                    "transformation": "Only for the second feature",
                }
            )
        )
        provider = AsyncMock()
        for path, quote in (
            ("/feature_feasibility/1/feasible_scope", foreign.feasible_scope),
            ("//feature_feasibility/1/feasible_scope", foreign.feasible_scope),
            ("REQ-002", foreign.feasible_scope),
            ("$.mappings[1].transformation", draft.mappings[1].transformation),
            ("/mappings", draft.mappings[1].transformation),
            ("/design_rationale", draft.design_rationale),
            ("//design_rationale", draft.design_rationale),
        ):
            with self.subTest(path=path):
                provider.generate.return_value = self._review_result(
                    [self._coverage("REQ-001", path, quote)]
                )
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        self._review_request(draft),
                        draft,
                        required_coverage_ids={"REQ-001"},
                        require_candidate_quotes=True,
                        repair_review_citations=True,
                        retry_invalid_response=False,
                    )

    async def test_mapping_owned_quotes_support_shared_fields_and_rationale(self):
        draft = mapping_result().output
        draft.mappings[0].requirement_ids.append("REQ-002")
        draft.feature_feasibility.append(
            draft.feature_feasibility[0].model_copy(
                update={"requirement_id": "REQ-002", "feasible_scope": "Second scope"}
            )
        )
        provider = AsyncMock()
        for key in ("REQ-001", "REQ-002"):
            provider.generate.return_value = self._review_result(
                [
                    self._coverage(key, "/design_rationale", draft.design_rationale),
                    self._coverage(
                        key,
                        "/mappings/0/transformation",
                        draft.mappings[0].transformation,
                    ),
                    self._coverage(
                        key,
                        "/target_entities/0/fields/0/business_meaning",
                        draft.target_entities[0].fields[0].business_meaning,
                    ),
                ]
            )
            await review_artifact(
                provider,
                self._review_request(draft),
                draft,
                required_coverage_ids={key},
                require_candidate_quotes=True,
                repair_review_citations=True,
                retry_invalid_response=False,
            )
        self.assertEqual(provider.generate.await_count, 2)

    async def test_data_design_resolves_citation_formatting_without_a_model_retry(self):
        mapping = mapping_result().output
        flow = flow_result().output
        for candidate, location, pointer, quote in (
            (
                mapping,
                "//feature_feasibility/0/feasible_scope",
                "/feature_feasibility/0/feasible_scope",
                mapping.feature_feasibility[0].feasible_scope,
            ),
            (
                mapping,
                "feature_feasibility/0/feasible_scope",
                "/feature_feasibility/0/feasible_scope",
                mapping.feature_feasibility[0].feasible_scope,
            ),
            (
                mapping,
                "//design_rationale",
                "/design_rationale",
                mapping.design_rationale,
            ),
            (
                flow,
                "STEP-001 (/steps/0/description),",
                "/steps/0/description",
                flow.steps[0].description,
            ),
            (
                flow,
                "STEP-001 (/steps/0), STEP-002 (/steps/1/description)",
                "/steps/0/rules/0",
                flow.steps[0].rules[0],
            ),
            (
                flow,
                "unresolved_questions (/unresolved_questions/0)",
                "/unresolved_questions/0",
                flow.unresolved_questions[0],
            ),
        ):
            with self.subTest(location=location):
                provider = AsyncMock()
                provider.generate.return_value = self._review_result(
                    [self._coverage("REQ-001", location, quote)]
                )
                result = await review_artifact(
                    provider,
                    self._review_request(candidate),
                    candidate,
                    require_candidate_quotes=True,
                    repair_review_citations=True,
                )
                provider.generate.assert_awaited_once()
                self.assertEqual(result.output.coverage[0].candidate_location, pointer)

    async def test_data_design_rejects_wrong_or_ambiguous_citations(self):
        candidate = flow_result().output
        quote = candidate.steps[0].rules[0]
        candidate.steps[1].rules.append(quote)
        for location in (
            "/steps/0/description",
            "STEP-002 (/steps/0/rules/0)",
            "STEP-001 (/steps/0), STEP-002 (/steps/1)",
            "STEP-001 (/steps/0/description), STEP-002 (/steps/1/description)",
        ):
            with self.subTest(location=location):
                provider = AsyncMock()
                provider.generate.side_effect = [
                    self._review_result([self._coverage("REQ-001", location, quote)]),
                    *[
                        AIResult(
                            {"corrections": [], "missing_coverage": []},
                            "fake",
                            "test",
                            1,
                            1,
                            1,
                            "a" * 64,
                        )
                    ]
                    * 2,
                ]
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        provider,
                        self._review_request(candidate),
                        candidate,
                        require_candidate_quotes=True,
                        repair_review_citations=True,
                    )
                self.assertEqual(provider.generate.await_count, 3)

    async def test_data_design_patches_only_invalid_coverage_and_rechecks_all_ids(self):
        candidate = flow_result().output
        location, quote = "/steps/0/description", candidate.steps[0].description
        valid = [
            self._coverage(f"REQ-001-SC-{i:02}", location, quote) for i in range(1, 93)
        ]
        invalid = self._coverage("REQ-001", "/wrong/path", quote)
        missing = self._coverage("REQ-002", location, quote)
        correction = {"coverage_index": 92, **invalid, "candidate_location": location}
        provider = AsyncMock()
        provider.generate.side_effect = [
            self._review_result([*valid, invalid]),
            AIResult(
                {"corrections": [correction], "missing_coverage": []},
                "fake",
                "test",
                1,
                1,
                1,
                "a" * 64,
            ),
            AIResult(
                {"corrections": [correction], "missing_coverage": [missing]},
                "fake",
                "test",
                1,
                1,
                1,
                "a" * 64,
            ),
        ]
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            repair_review_citations=True,
            required_coverage_ids={
                entry["evidence"] for entry in [*valid, invalid, missing]
            },
        )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(
            [entry.model_dump(exclude_none=True) for entry in result.output.coverage],
            [*valid, self._coverage("REQ-001", location, quote), missing],
        )
        patch = provider.generate.call_args_list[1].args[0]
        self.assertEqual(patch.response_schema.__name__, "ReviewCoveragePatch")
        self.assertIn('"coverage_index": 92', patch.messages[-1].text)
        self.assertIn('"REQ-002"', patch.messages[-1].text)
        self.assertNotIn("REQ-001-SC-01", patch.messages[-1].text)

    async def test_data_design_coverage_patch_preserves_a_business_rule_blocker(self):
        candidate = flow_result().output
        location, quote = "/steps/0/description", candidate.steps[0].description
        invalid = self._coverage("REQ-001", "/wrong/path", quote)
        initial = self._review_result([invalid])
        initial.output.findings.append(
            ReviewFinding(
                location="/steps/1",
                issue="Email approval is missing.",
                evidence="REQ-001 requires reviewer approval before contact.",
                correction="Add the required approval before contact.",
                severity="material",
                confidence="high",
            )
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            initial,
            replace(
                initial,
                output={
                    "corrections": [
                        {"coverage_index": 0, **invalid, "candidate_location": location}
                    ],
                    "missing_coverage": [],
                },
            ),
        ]
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                repair_review_citations=True,
            )
        self.assertEqual(
            caught.exception.review.findings[0].issue, "Email approval is missing."
        )
        self.assertEqual(provider.generate.await_count, 2)

    async def test_interrupted_parallel_review_resumes_only_unfinished_rows(self):
        candidate = flow_result().output
        quote = candidate.steps[0].description
        rows = [
            self._coverage(f"REQ-{i:03d}", "/steps/0/typo", quote) for i in range(1, 11)
        ]
        initial = self._review_result(rows)
        storage = MemoryArtifactStorage()
        saved, blocked, drained = asyncio.Event(), asyncio.Event(), asyncio.Event()
        original_save = storage.save

        async def save(**kwargs):
            result = await original_save(**kwargs)
            if kwargs["object_key"].endswith(".pending"):
                data = json.loads(storage.values[kwargs["object_key"]])
                if data["failed_indices"] == list(range(8)):
                    saved.set()
            return result

        storage.save = save
        calls = []

        async def generate(request):
            if request.response_schema is ArtifactQualityReview:
                calls.append("review")
                return initial
            indices = [
                i
                for i, row in enumerate(rows)
                if row["evidence"] in request.messages[-1].text
            ]
            calls.append(indices)
            if 0 in indices and not blocked.is_set():
                blocked.set()
                try:
                    await asyncio.Future()
                finally:
                    drained.set()
            return replace(
                initial,
                output=dict(
                    corrections=[
                        dict(
                            rows[i],
                            coverage_index=i,
                            candidate_location="/steps/0/description",
                        )
                        for i in indices
                    ],
                    missing_coverage=[],
                ),
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate

        async def review():
            return await review_artifact(
                provider,
                self._review_request(candidate),
                candidate,
                require_candidate_quotes=True,
                resume_coverage=True,
                storage=storage,
            )

        with patch(
            "core.v1.services.agents.runtime.quality_review.gemini_config.GEMINI_EVIDENCE_MAX_CONCURRENCY",
            2,
        ):
            pending = asyncio.create_task(review())
            try:
                await asyncio.wait_for(blocked.wait(), 2)
                await asyncio.wait_for(saved.wait(), 2)
            finally:
                pending.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
            self.assertTrue(drained.is_set())
            result = await review()
        self.assertEqual(calls, ["review", list(range(8)), [8, 9], list(range(8))])
        self.assertEqual(len(result.output.coverage), len(rows))
        self.assertEqual(
            result.response_hash,
            hashlib.sha256(result.output.model_dump_json().encode()).hexdigest(),
        )
        self.assertTrue(
            all(
                row.candidate_location == "/steps/0/description"
                for row in result.output.coverage
            )
        )
        self.assertFalse(any(k.endswith(".pending") for k in storage.values))

    async def test_stalled_citation_gets_field_feedback_within_the_same_budget(self):
        candidate = GroundedChatOutput(
            answer="Actual saved answer", evidence_basis="none"
        )
        row = self._coverage("REQ-001", "/answer", "Unsupported quote")
        initial = self._review_result([row])

        def answer(quote):
            edit = dict(row, coverage_index=0, candidate_quote=quote)
            return replace(
                initial, output=dict(corrections=[edit], missing_coverage=[])
            )

        provider = AsyncMock()
        # A well-formed patch can still repeat the same unsupported quote.
        provider.generate.side_effect = [
            initial,
            answer(row["candidate_quote"]),
            answer(candidate.answer),
        ]
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
            repair_quote_at_claimed_field=True,
        )
        self.assertEqual(result.output.coverage[0].candidate_quote, candidate.answer)
        self.assertEqual(provider.generate.await_count, 3)
        correction, recheck = [
            call.args[0] for call in provider.generate.await_args_list[1:]
        ]
        self.assertIn("same checks remain unresolved", recheck.messages[0].text)
        self.assertIn("candidate_quote_mismatch", recheck.messages[0].text)
        self.assertEqual(correction.sources, recheck.sources)

    async def test_misrouted_reference_cannot_discard_a_sibling_or_change_its_verdict(
        self,
    ):
        class Inventory(BaseModel):
            stories: list[dict]

        candidate = Inventory(
            stories=[dict(outcome=text) for text in ("Save one.", "Save two.")]
        )
        rows = [
            self._coverage(f"Row {i}", f"/stories/{i}/outcome", "Wrong quotation")
            for i in range(2)
        ]
        provider = AsyncMock()
        initial = self._review_result(rows)

        async def respond(sent):
            if provider.generate.await_count == 1:
                return initial
            refs = self._field_refs(sent)
            if provider.generate.await_count == 2:
                targets = (0, 1)
            else:
                self.assertNotIn(rows[0]["candidate_location"], refs)
                targets = (1,)
            corrections = []
            for i in targets:
                ref = refs[rows[i]["candidate_location"]]
                if i == 1 and len(targets) == 2:
                    ref = "unknown"
                corrections.append(
                    dict(
                        rows[i],
                        candidate_location="ref",
                        candidate_quote=None,
                        candidate_reference=ref,
                        coverage_index=i,
                    )
                )
            return replace(
                initial, output=dict(corrections=corrections, missing_coverage=[])
            )

        provider.generate.side_effect = respond
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
            repair_quote_at_claimed_field=True,
        )
        self.assertEqual(
            [entry.candidate_quote for entry in result.output.coverage],
            ["Save one.", "Save two."],
        )

    async def test_review_retry_preserves_valid_siblings_in_bad_patches(self):
        candidate = flow_result().output
        location = "/steps/0/description"
        quote = candidate.steps[0].description
        rows = [self._coverage(f"REQ-00{i}", "/steps/0/typo", quote) for i in (1, 2)]
        fixes = [
            dict(row, coverage_index=i, candidate_location=location)
            for i, row in enumerate(rows)
        ]
        initial = self._review_result(rows)
        for defect in ("omitted", "duplicate", "wrong owner", "malformed"):
            with self.subTest(defect=defect):
                provider = AsyncMock()
                edits = [fixes[0]]
                if defect == "duplicate":
                    edits.extend([fixes[1], fixes[1]])
                elif defect == "wrong owner":
                    edits.append(dict(fixes[1], evidence="REQ-999"))
                elif defect == "malformed":
                    edits.append(dict(fixes[1], status="invalid"))
                payload = dict(corrections=edits, missing_coverage=[])
                if defect == "malformed":
                    with self.assertRaises(StructuredResponseError) as bad:
                        parse_response(json.dumps(payload), ReviewCoveragePatch)
                    partial = bad.exception
                else:
                    partial = replace(initial, output=payload)
                provider.generate.side_effect = [
                    initial,
                    partial,
                    replace(
                        initial,
                        output=dict(corrections=[fixes[1]], missing_coverage=[]),
                    ),
                ]
                result = await review_artifact(
                    provider,
                    self._review_request(candidate),
                    candidate,
                    require_candidate_quotes=True,
                    resume_coverage=True,
                )
                self.assertEqual(
                    [item.candidate_location for item in result.output.coverage],
                    [location, location],
                )
                retry = provider.generate.await_args.args[0]
                self.assertNotIn("REQ-001", retry.messages[-1].text)
                self.assertIn("REQ-002", retry.messages[-1].text)

    async def test_citation_repair_sends_only_fields_from_the_cited_step(self):
        candidate = flow_result().output
        location = "/steps/0/description"
        quote = candidate.steps[0].description
        invalid = self._coverage("REQ-001", "/steps/0/typo", quote)
        initial = self._review_result([invalid])
        request = replace(
            self._review_request(candidate),
            sources=(AISource(uuid4(), "brief", "source", "text/plain", "Full brief"),),
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            initial,
            replace(
                initial,
                output={
                    "corrections": [
                        {"coverage_index": 0, **invalid, "candidate_location": location}
                    ],
                    "missing_coverage": [],
                },
            ),
        ]

        result = await review_artifact(
            provider,
            request,
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
        )

        patch = provider.generate.call_args.args[0]
        self.assertFalse(patch.sources)
        self.assertIn(location, patch.messages[0].text)
        self.assertNotIn("Full brief", patch.messages[0].text)
        self.assertEqual(result.output.coverage[0].candidate_location, location)

    @staticmethod
    def _coverage(evidence, location, quote):
        return dict(
            evidence=evidence,
            candidate_location=location,
            candidate_quote=quote,
            status="covered",
            explanation="Check this rule against the design.",
        )

    @staticmethod
    def _review_result(coverage):
        return AIResult(
            ArtifactQualityReview(coverage=coverage, decision_checks=[], findings=[]),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )

    @staticmethod
    def _review_request(candidate):
        return AIRequest("Review", (), (), type(candidate), "test", "v1", "low")

    async def test_entity_review_transfers_only_under_equivalent_project_evidence(self):
        import hashlib

        from core.v1.services.lifecycle.evidence_index import index_source

        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(
            [
                self._coverage("ENT-001", "name", "Orders"),
            ]
        )
        candidate = GroundedChatOutput(answer="Orders", evidence_basis="none")
        version = uuid4()
        self.enterContext(
            patch.object(
                gemini_config, "GEMINI_DEPENDENCY_REUSE", {version: frozenset({"*"})}
            )
        )

        async def run(owner, field_type):
            source = AISource(
                uuid4(),
                "Field mapping",
                "data_mapping_feasibility",
                "application/json",
                json.dumps({"entity_id": "ENT-001", "field_type": field_type}),
            )
            indexed = await index_source(
                storage,
                owner,
                source,
                uuid4(),
                hashlib.sha256(source.content.encode()).hexdigest(),
            )
            self.assertIsNotNone(indexed.evidence_index)
            return await review_artifact(
                provider,
                replace(self._review_request(candidate), sources=(indexed,)),
                candidate,
                coverage_subjects={"ENT-001": ("name", "Orders")},
                storage=storage,
            )

        await run(version, "integer")
        self.assertEqual((await run(version, "integer")).provider, "reviewed-cache")
        provider.generate.assert_awaited_once()
        await run(version, "string")
        await run(uuid4(), "integer")
        self.assertEqual(provider.generate.await_count, 3)

    def test_duplicate_with_conflict_cannot_be_pruned_as_a_positive_verdict(self):
        first = self._coverage("TC-001", "first", "One")
        second = self._coverage("TC-002", "second", "Two")
        review = ArtifactQualityReview(
            coverage=[first, second, dict(second, status="conflict")],
            decision_checks=[],
            findings=[],
        )
        self.assertIs(_preflight_coverage(review, {"TC-001", "TC-002"}), review)

    async def test_duplicate_bound_verdict_repairs_only_affected_subject(self):
        candidate = GroundedChatOutput(answer="Two outcomes", evidence_basis="none")
        subjects = {"TC-001": ("first", "One"), "TC-002": ("second", "Two")}
        first = self._coverage("TC-001", "first", "One")
        second = self._coverage("TC-002", "second", "Two")
        provider = AsyncMock()
        provider.generate.side_effect = [
            self._review_result(
                [first, second, dict(second, explanation="Other claim")]
            ),
            replace(
                self._review_result([first]),
                output=dict(
                    corrections=[],
                    missing_coverage=[second],
                ),
            ),
        ]
        result = await review_artifact(
            provider,
            self._review_request(candidate),
            candidate,
            coverage_subjects=subjects,
            resume_coverage=True,
        )
        self.assertEqual([r.evidence for r in result.output.coverage], list(subjects))
        request = provider.generate.await_args_list[1].args[0]
        self.assertEqual(request.response_schema.__name__, "ReviewCoveragePatch")
        self.assertNotIn("TC-001", request.messages[-1].text)

    async def test_architecture_review_requires_one_verdict_and_binds_the_exact_claim(
        self,
    ):
        candidate = GroundedChatOutput(
            answer="Validate the business rule", evidence_basis="none"
        )
        request = AIRequest("Design", (), (), type(candidate), "test", "v1", "low")
        subjects = {"ARCH-INFRASTRUCTURE-NODE-001": ("answer", candidate.answer)}
        key = next(iter(subjects))
        complete = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"**{key}:** approved source",
                    candidate_location="answer",
                    candidate_quote=candidate.answer,
                    status="covered",
                    explanation="Checks the named rule",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        duplicate = complete.model_copy(deep=True)
        duplicate.coverage.append(duplicate.coverage[0].model_copy())
        unbound = complete.model_copy(deep=True)
        unbound.coverage[0].candidate_location = key
        unbound.coverage[0].candidate_quote = None
        provider = AsyncMock()
        provider.generate.side_effect = [
            AIResult(review, "fake", "test", 1, 1, 1, "a" * 64)
            for review in (duplicate, unbound)
        ]
        result = await review_artifact(
            provider, request, candidate, coverage_subjects=subjects
        )
        self.assertEqual(provider.generate.await_count, 2)
        initial_review = provider.generate.call_args_list[0].args[0]
        self.assertEqual(
            sum(key in message.text for message in initial_review.messages), 1
        )
        self.assertEqual(result.output, complete)

    def test_inventory_uses_explicit_need_tables_and_owning_context_statements(self):
        table = """| ID | Capability and outcome |
|---|---|
| NEED-101 | Persist settings |
| NEED-102 | Recover leases |

```text
| ID | Requirement |
|---|---|
| FAKE-999 | Ignore fenced examples |
```

| ID | Asset |
|---|---|
| FILE-123 | Not a requirement |
"""
        context = """# Context Package
- **Supported:** NEED-103 Export audit history.
- **Supported:** Example customer CUSTOMER-123 is synthetic.
"""
        sources = (
            AISource(uuid4(), "brief", "source", "text/plain", table),
            AISource(uuid4(), "context", "context_package", "text/plain", context),
        )
        self.assertEqual(
            set(source_need_inventory(sources)), {"NEED-101", "NEED-102", "NEED-103"}
        )

    async def test_context_review_cannot_skip_an_extracted_docx_acceptance_criterion(
        self,
    ):
        sources = (
            AISource(
                uuid4(),
                "Policy servicing brief",
                "source_document",
                "text/plain",
                "Table 1\nRule ID\tCondition\tResult\n"
                "RETRY-001\tThe call fails.\tRetry it.\n\n"
                "Table 2\nID\tAcceptance criterion\n"
                "AC-09\tAn approved update can be retried without duplicate effects.",
            ),
        )
        candidate = ContextPackageOutput(
            source_inventory=[
                SourceInventoryItem(
                    source_reference=str(sources[0].artifact_id),
                    kind="need",
                    identifier="AC-09",
                    quote=sources[0].content.splitlines()[-1],
                )
            ],
            sections=[
                ContextPackageSectionOutput(
                    heading="Workflow",
                    statements=[
                        ContextPackageStatementOutput(
                            text="AC-09 Retry an approved update.",
                            classification="supported",
                        )
                    ],
                )
            ],
        )
        request = AIRequest(
            "Draft Context", (), sources, type(candidate), "test", "v1", "low"
        )
        incomplete = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Workflow",
                    candidate_location="/sections/0/statements/0/text",
                    candidate_quote="AC-09 Retry an approved update.",
                    status="covered",
                    explanation="The draft mentions retries.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        repaired_review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="AC-09 prevents duplicate effects",
                    candidate_location="/sections/0/statements/0/text",
                    status="missing",
                    explanation="The draft omits protection against duplicate effects.",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            AIResult(review, "fake", "test", 1, 1, 1, "a" * 64)
            for review in (incomplete, repaired_review)
        ]
        with self.assertRaises(QualityReviewError) as failure:
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertEqual(provider.generate.await_count, 2)
        request_text = " ".join(
            message.text
            for message in provider.generate.call_args_list[0].args[0].messages
        )
        self.assertIn('Required coverage IDs: ["AC-09"]', request_text)
        candidate_text = provider.generate.call_args_list[0].args[0].sources[-1].content
        self.assertNotIn("source_inventory", candidate_text)
        self.assertNotIn("duplicate effects", candidate_text)
        self.assertIn("duplicate effects", failure.exception.detail)
        self.assertEqual(source_need_inventory(sources), {})

    async def test_original_multilingual_id_survives_single_token_review_protocol(self):
        text = "再送 / 二：送信は一度だけ"
        source = AISource(uuid4(), "運用", "source", "text/plain", text)
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="再試行",
                    statements=[
                        ContextPackageStatementOutput(
                            text=text,
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        )
                    ],
                )
            ],
            source_inventory=[
                SourceInventoryItem(
                    source_reference="@" + str(source.artifact_id)[:8],
                    identifier="再送 / 二",
                    kind="case",
                    quote=text,
                )
            ],
        )
        request = AIRequest(
            "Draft", (), (source,), type(candidate), "test", "v1", "low"
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="SOURCE1 送信は一度だけ",
                    candidate_location="/sections/0/statements/0/text",
                    candidate_quote=text,
                    status="covered",
                    explanation="一致",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        await review_artifact(
            provider, request, candidate, require_candidate_quotes=True
        )
        provider.generate.assert_awaited_once()
        sent = provider.generate.call_args.args[0]
        message = " ".join(m.text for m in sent.messages)
        self.assertIn('Required coverage IDs: ["SOURCE1"]', message)
        self.assertIn('"SOURCE1": "再送 / 二"', message)
        self.assertEqual(candidate.sections[0].statements[0].text, text)
        self.assertNotIn("source_inventory", sent.sources[-1].content)

    def _aliased_context(self):
        texts = ["再送 / 二：送信は一度だけ", "再送 / 三：手動で再試行"]
        source = AISource(uuid4(), "運用", "source", "text/plain", "\n".join(texts))
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="再試行",
                    statements=[
                        ContextPackageStatementOutput(
                            text=text,
                            classification="supported",
                            source_references=[str(source.artifact_id)],
                        )
                        for text in texts
                    ],
                )
            ],
            source_inventory=[
                SourceInventoryItem(
                    source_reference=str(source.artifact_id),
                    identifier=text.partition("：")[0],
                    kind="case",
                    quote=text,
                )
                for text in texts
            ],
        )
        request = replace(self._review_request(candidate), sources=(source,))
        return texts, candidate, request

    async def test_inventory_alias_rejects_another_items_exact_quote_or_ref(self):
        texts, candidate, request = self._aliased_context()
        provider = AsyncMock()

        def verdict(sent):
            aliases = next(m.text for m in sent.messages if '"SOURCE1":' in m.text)
            subject = json.loads(aliases.splitlines()[-1])
            refs = self._field_refs(sent)
            rows = []
            for key, identifier in subject.items():
                own = next(
                    i for i, text in enumerate(texts) if text.startswith(identifier)
                )
                i = 1 - own if wrong else own
                path = f"/sections/0/statements/{i}/text"
                row = self._coverage(key, path, texts[i])
                if use_reference:
                    row.update(
                        candidate_location="ref",
                        candidate_quote=None,
                        candidate_reference=refs[path],
                    )
                rows.append(row)
            return self._review_result(rows)

        provider.generate.side_effect = verdict
        options = dict(require_candidate_quotes=True, retry_invalid_response=False)
        for use_reference in (False, True):
            with self.subTest(use_reference=use_reference):
                wrong = True
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(provider, request, candidate, **options)
                wrong = False
                await review_artifact(provider, request, candidate, **options)
        self.assertEqual(provider.generate.await_count, 4)

    async def test_context_repairs_a_misrouted_inventory_quote_at_its_owner(self):
        texts, candidate, request = self._aliased_context()
        owner, sibling = sorted(range(2), key=texts.__getitem__)
        owner_path = f"/sections/0/statements/{owner}/text"
        sibling_path = f"/sections/0/statements/{sibling}/text"
        wrong = self._coverage("SOURCE1", sibling_path, texts[sibling])
        initial = self._review_result([wrong, dict(wrong, evidence="SOURCE2")])
        correction = dict(
            wrong,
            coverage_index=0,
            candidate_location=owner_path,
            candidate_quote=texts[owner],
        )
        fixed = replace(
            initial, output={"corrections": [correction], "missing_coverage": []}
        )
        reopen = replace(initial, output={"corrections": [], "missing_coverage": []})
        for full_retry in (False, True):
            with self.subTest(full_retry=full_retry):
                provider = AsyncMock()
                provider.generate.side_effect = (
                    [initial, reopen, fixed] if full_retry else [initial, fixed]
                )
                result = await review_artifact(
                    provider,
                    request,
                    candidate,
                    require_candidate_quotes=True,
                    resume_coverage=True,
                )
                sent = [call.args[0] for call in provider.generate.await_args_list]
                self.assertEqual(len(sent), 3 if full_retry else 2)
                self.assertEqual(sent[1].sources, ())
                self.assertIn(texts[owner], sent[1].messages[-1].text)
                self.assertNotIn(texts[sibling], sent[1].messages[-1].text)
                if full_retry:
                    self.assertEqual(sent[-1].sources, sent[0].sources)
                self.assertEqual(
                    [row.candidate_location for row in result.output.coverage],
                    [owner_path, sibling_path],
                )

        # An owner outside the short index needs full evidence immediately.
        provider = AsyncMock()
        provider.generate.side_effect = [initial, fixed]
        with patch(
            "core.v1.services.agents.runtime.quality_review._field_references",
            return_value={"sibling": sibling_path},
        ):
            await review_artifact(
                provider,
                request,
                candidate,
                require_candidate_quotes=True,
                resume_coverage=True,
            )
        first, retry = provider.generate.await_args_list
        self.assertEqual(retry.args[0].sources, first.args[0].sources)

    async def test_context_quote_is_rebound_only_to_a_real_unambiguous_statement(self):
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading=heading,
                    statements=[
                        ContextPackageStatementOutput(
                            text=statement, classification="supported"
                        )
                    ],
                )
                for heading, statement in (
                    ("Scope", "Users can save a draft."),
                    ("Review", "A reviewer decides when to approve."),
                )
            ]
        )
        request = AIRequest(
            "Review Context", (), (), type(candidate), "test", "v1", "low"
        )
        provider = AsyncMock()

        def result(location, quote):
            return AIResult(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Draft retention",
                            candidate_location=location,
                            candidate_quote=quote,
                            status="covered",
                            explanation="Present",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "fake",
                "test",
                1,
                1,
                1,
                "a" * 64,
            )

        provider.generate.side_effect = [
            result("Context Package > draft", "The draft is always retained."),
            result("Review", "Users can save a draft."),
            result("Context Package > draft", "Users can save a draft."),
        ]
        review = await review_artifact(
            provider, request, candidate, require_candidate_quotes=True
        )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(
            review.output.coverage[0].candidate_location,
            "/sections/0/statements/0/text",
        )
        self.assertIn(
            "copy a distinctive",
            provider.generate.call_args_list[0].args[0].system_instruction,
        )

    async def test_case_selector_citations_stay_with_the_named_case_and_field(self):
        class Baseline(BaseModel):
            cases: list[dict]

        first = {
            "case_id": "TC-001",
            "expected_result": "Only the creator sees the task",
        }
        second = {"case_id": "TC-002", "expected_result": "The task remains archived"}
        for cases, location, quote, pointer in (
            (
                [first, second],
                "$.cases[?(@.case_id=='TC-002')]",
                second["expected_result"],
                "/cases/1",
            ),
            (
                [first, second],
                '$.cases[?(@.case_id == "TC-001")].expected_result',
                first["expected_result"],
                "/cases/0/expected_result",
            ),
            (
                [first, second],
                "$.cases[?(@.case_id=='TC-001')].expected_result",
                second["expected_result"],
                None,
            ),
            (
                [first, second],
                "$.cases[?(@.case_id=='TC-003')]",
                second["expected_result"],
                None,
            ),
            (
                [first, first],
                "$.cases[?(@.case_id=='TC-001')]",
                first["expected_result"],
                None,
            ),
        ):
            with self.subTest(location=location, quote=quote, case_count=len(cases)):
                candidate = Baseline(cases=cases)
                request = AIRequest("Review", (), (), Baseline, "test", "v1", "low")
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Task case",
                            candidate_location=location,
                            candidate_quote=quote,
                            status="covered",
                            explanation="The tested outcome is present.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.side_effect = [
                    AIResult(
                        review.model_copy(deep=True), "fake", "test", 1, 1, 1, "a" * 64
                    )
                    for _ in range(3)
                ]
                if pointer is None:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider, request, candidate, require_candidate_quotes=True
                        )
                else:
                    result = await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )
                    self.assertEqual(
                        result.output.coverage[0].candidate_location, pointer
                    )
                    self.assertEqual(provider.generate.await_count, 1)

    async def test_story_review_repairs_exact_field_and_normalizes_the_pointer(self):
        from core.v1.services.agents.runtime.quality_review_models import (
            ReviewCoveragePatch,
        )

        class Inventory(BaseModel):
            stories: list[dict]

        quote = "The register persists approvals."
        candidate = Inventory(stories=[{"outcome": quote}, {"outcome": "Other rule."}])
        source = AISource(
            uuid4(), "brief", "source", "text/plain", "Full approved brief"
        )
        request = replace(self._review_request(candidate), sources=(source,))
        initial = self._coverage(
            "Persist decisions",
            "/stories/0/outcome",
            "The register saves approvals.",
        )
        for pointer in ('"/stories/0/outcome"', "stories/0/outcome", "ref"):
            with self.subTest(pointer=pointer):
                provider = AsyncMock()

                async def generate(request, pointer=pointer):
                    if request.response_schema is ArtifactQualityReview:
                        return self._review_result([initial])
                    self.assertIs(request.response_schema, ReviewCoveragePatch)
                    self.assertFalse(request.sources)
                    self.assertIn(quote, request.messages[-1].text)
                    self.assertNotIn("Other rule.", request.messages[-1].text)
                    refs = self._field_refs(request)
                    self.assertEqual(set(refs), {"/stories/0/outcome"})
                    return replace(
                        self._review_result([initial]),
                        output=ReviewCoveragePatch(
                            corrections=[
                                dict(
                                    initial,
                                    coverage_index=0,
                                    candidate_location=pointer,
                                    candidate_quote=None if pointer == "ref" else quote,
                                    candidate_reference=refs["/stories/0/outcome"]
                                    if pointer == "ref"
                                    else None,
                                )
                            ],
                            missing_coverage=[],
                        ),
                    )

                provider.generate.side_effect = generate
                result = await review_artifact(
                    provider,
                    request,
                    candidate,
                    require_candidate_quotes=True,
                    resume_coverage=True,
                    repair_quote_at_claimed_field=True,
                )
                self.assertEqual(
                    result.output.coverage[0].candidate_location, "/stories/0/outcome"
                )
                self.assertEqual(result.output.coverage[0].candidate_quote, quote)
                self.assertEqual(provider.generate.await_count, 2)

    async def test_one_bad_citation_across_53_verdicts_repairs_only_its_owner(self):
        class Inventory(BaseModel):
            stories: list[dict]

        values = [f"Owner {i} persists the approved outcome." for i in range(53)]
        candidate = Inventory(stories=[{"outcome": text} for text in values])
        rows = [
            self._coverage(f"Rule {i}", f"/stories/{i}/outcome", text)
            for i, text in enumerate(values)
        ]
        correction = dict(rows[41], coverage_index=41)
        rows[41]["candidate_quote"] = "wrong"
        first = self._review_result(rows)
        api = AsyncMock()
        api.generate.side_effect = [
            first,
            replace(
                first, output={"corrections": [correction], "missing_coverage": []}
            ),
        ]
        result = await review_artifact(
            api,
            self._review_request(candidate),
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
            repair_quote_at_claimed_field=True,
        )
        self.assertEqual(api.generate.await_count, 2)
        patch_request = api.generate.await_args_list[1].args[0]
        self.assertEqual(set(self._field_refs(patch_request)), {"/stories/41/outcome"})
        self.assertEqual([c.candidate_quote for c in result.output.coverage], values)

    async def test_bad_citation_patch_retries_with_only_exact_field_and_feedback(self):
        from config.v1.metiq_config import gemini_config

        class Inventory(BaseModel):
            stories: list[dict]

        quote = "The register persists approvals."
        candidate = Inventory(stories=[{"outcome": quote}, {"outcome": "Other rule."}])
        source = AISource(
            uuid4(), "brief", "source", "text/plain", "Full approved brief"
        )
        request = replace(self._review_request(candidate), sources=(source,))
        initial = self._coverage(
            "Persist decisions", "/stories/0/outcome", "Wrong text"
        )
        result = self._review_result([initial])
        correction = dict(initial, coverage_index=0, candidate_quote=quote)
        provider = AsyncMock()
        provider.generate.side_effect = [
            result,
            replace(result, output={"invalid": True}),
            replace(
                result, output={"corrections": [correction], "missing_coverage": []}
            ),
        ]
        final = await review_artifact(
            provider,
            request,
            candidate,
            require_candidate_quotes=True,
            resume_coverage=True,
            repair_quote_at_claimed_field=True,
        )
        first, patch, retry = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertEqual(
            patch.thinking_level, gemini_config.GEMINI_ROUTING_THINKING_LEVEL
        )
        self.assertEqual(retry.thinking_level, first.thinking_level)
        self.assertFalse(retry.sources)
        self.assertEqual(retry.messages[:-1], patch.messages)
        self.assertNotIn("Other rule.", str(retry.messages))
        self.assertEqual(final.output.coverage[0].candidate_quote, quote)

    async def test_story_selector_reuses_exact_citation_without_an_extra_review(self):
        class Inventory(BaseModel):
            stories: list[dict]

        candidate = Inventory(
            stories=[
                {
                    "requirement_id": "REQ-001",
                    "outcome": "Operators see allowed records",
                },
                {
                    "requirement_id": "REQ-002",
                    "outcome": "The register persists approvals",
                },
            ]
        )
        request = AIRequest("Review", (), (), Inventory, "test", "v1", "low")
        for identifier, accepted in (("REQ-002", True), ("REQ-001", False)):
            with self.subTest(identifier=identifier):
                review = ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Supported outcome",
                            candidate_location=f"$.stories[?(@.requirement_id=='{identifier}')].outcome",
                            candidate_quote="The register persists approvals",
                            status="covered",
                            explanation="The story captures persistence.",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
                provider = AsyncMock()
                provider.generate.return_value = AIResult(
                    review, "fake", "test", 1, 1, 1, "a" * 64
                )
                if accepted:
                    result = await review_artifact(
                        provider, request, candidate, require_candidate_quotes=True
                    )
                    self.assertEqual(
                        result.output.coverage[0].candidate_location,
                        "/stories/1/outcome",
                    )
                    provider.generate.assert_awaited_once()
                else:
                    with self.assertRaises(InvalidReviewResponseError):
                        await review_artifact(
                            provider, request, candidate, require_candidate_quotes=True
                        )

    async def test_covered_quote_must_come_from_the_named_candidate_field(self):
        candidate = GroundedChatOutput(answer="Saved draft", evidence_basis="documents")
        provider = AsyncMock()
        request = AIRequest(
            "Describe the draft", (), (), type(candidate), "test", "v1", "low"
        )
        wrong = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Draft retention",
                    candidate_location="/evidence_basis",
                    candidate_quote="Saved draft",
                    status="covered",
                    explanation="Present",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        correct = wrong.model_copy(deep=True)
        correct.coverage[0].candidate_location = "/answer"
        provider.generate.side_effect = [
            AIResult(value, "fake", "test", 1, 1, 1, "a" * 64)
            for value in (wrong, correct)
        ]
        await review_artifact(
            provider, request, candidate, require_candidate_quotes=True
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            provider.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_required_scenario_coverage_retries_review_without_editing_candidate(
        self,
    ):
        candidate = GroundedChatOutput(
            answer="Public fault controls", evidence_basis="documents"
        )
        request = AIRequest(
            "Define fixtures", (), (), type(candidate), "test", "v1", "low"
        )
        incomplete = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001-SC-01",
                    candidate_location="answer",
                    status="covered",
                    explanation="Setup exists",
                    candidate_quote="Public fault controls",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        complete = incomplete.model_copy(deep=True)
        complete.coverage.append(
            complete.coverage[0].model_copy(update={"evidence": "`REQ-001-SC-02`"})
        )
        incomplete.coverage[0].evidence += " mentions REQ-001-SC-02 elsewhere"
        provider = AsyncMock()
        provider.generate.side_effect = [
            AIResult(incomplete, "fake", "test", 1, 1, 1, "a" * 64),
            AIResult(complete, "fake", "test", 1, 1, 1, "b" * 64),
        ]
        await review_artifact(
            provider,
            request,
            candidate,
            required_coverage_ids={"REQ-001-SC-01", "REQ-001-SC-02"},
            require_candidate_quotes=True,
        )
        self.assertEqual(provider.generate.await_count, 2)
        correction = provider.generate.call_args.args[0].messages[-1].text
        self.assertIn("Correct the REVIEW", correction)
        self.assertIn("REQ-001-SC-02", correction)
        # Test IDs belong to review coverage; an interface contract need not embed them.
        self.assertNotIn("REQ-", candidate.answer)

    async def test_review_cannot_omit_an_explicit_need_from_coverage(self):
        candidate = GroundedChatOutput(
            answer="NEED-101 Persist settings. NEED-102 Recover leases.",
            evidence_basis="documents",
        )
        request = AIRequest(
            "Generate",
            (),
            (
                AISource(
                    uuid4(),
                    "scope",
                    "source",
                    "text/plain",
                    "| ID | Requirement |\n|---|---|\n"
                    "| NEED-101 | Persist settings |\n| NEED-102 | Recover leases |",
                ),
            ),
            type(candidate),
            "test",
            "v1",
            "low",
        )
        incomplete = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="NEED-101 Persist settings",
                    candidate_location="answer",
                    candidate_quote="NEED-101 Persist settings.",
                    status="covered",
                    explanation="The first need is present",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        complete = incomplete.model_copy(deep=True)
        complete.coverage.append(
            complete.coverage[0].model_copy(
                update={
                    "evidence": "NEED-102 Recover leases",
                    "candidate_quote": "NEED-102 Recover leases.",
                }
            )
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            AIResult(incomplete, "fake", "test", 1, 1, 1, "a" * 64),
            AIResult(complete, "fake", "test", 1, 1, 1, "b" * 64),
        ]
        result = await review_artifact(
            provider, request, candidate, require_candidate_quotes=True
        )
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(result.input_token_count, 2)
        self.assertIn("NEED-102", provider.generate.call_args.args[0].messages[-1].text)
        provider.reset_mock()
        provider.generate.side_effect = None
        provider.generate.return_value = AIResult(
            incomplete, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(ProviderUnavailableError):
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_need_id_in_a_summary_is_not_an_owning_context_statement(self):
        candidate = ContextPackageOutput(
            sections=[
                ContextPackageSectionOutput(
                    heading="Scope",
                    statements=[
                        ContextPackageStatementOutput(
                            text="A page mentions NEED-101",
                            classification="supported",
                            source_references=[str(uuid4())],
                        )
                    ],
                )
            ]
        )
        request = AIRequest(
            "Generate",
            (),
            (
                AISource(
                    uuid4(),
                    "scope",
                    "source",
                    "text/plain",
                    "| ID | Requirement |\n|---|---|\n| NEED-101 | Persist settings |",
                ),
            ),
            type(candidate),
            "test",
            "v1",
            "low",
        )
        candidate.source_inventory = [
            SourceInventoryItem(
                source_reference=str(request.sources[0].artifact_id),
                kind="need",
                identifier="NEED-101",
                quote="| NEED-101 | Persist settings |",
            )
        ]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="NEED-101 Persist settings",
                    candidate_location="Scope",
                    candidate_quote="A page mentions NEED-101",
                    status="covered",
                    explanation="Claimed present",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertIn("NEED-101", caught.exception.detail)
        provider.generate.assert_not_awaited()
        self.assertIn("owning Context statement", caught.exception.detail)

    async def test_fabricated_coverage_quotes_are_repaired_without_changing_candidate(
        self,
    ):
        candidate = GroundedChatOutput(
            answer="Inspect workflow state", evidence_basis="documents"
        )
        request = AIRequest("Generate", (), (), type(candidate), "test", "v1", "low")

        def result(quote):
            return AIResult(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Persist editable runtime settings",
                            candidate_location="reply",
                            candidate_quote=quote,
                            status="covered",
                            explanation="Settings are implemented",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "fake",
                "test",
                1,
                1,
                1,
                "a" * 64,
            )

        provider = AsyncMock()
        missing = result(None)
        fabricated = result("Inspect workflow state")  # Exact quote, invented location.
        valid = result(None)
        valid.output.coverage[0].status = "missing"
        valid.output.coverage[0].explanation = "Candidate lacks editable settings"
        provider.generate.side_effect = [missing, fabricated, valid]
        before = candidate.model_dump_json()
        with self.assertRaises(QualityReviewError):
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(candidate.model_dump_json(), before)
        self.assertIn(
            "Correct the REVIEW", provider.generate.call_args.args[0].messages[-1].text
        )
        for call in provider.generate.call_args_list:
            self.assertEqual(call.args[0].sources[-1].content, before)
        provider.reset_mock()
        provider.generate.side_effect = None
        provider.generate.return_value = fabricated
        with self.assertRaises(ProviderUnavailableError):
            await review_artifact(
                provider, request, candidate, require_candidate_quotes=True
            )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_each_baseline_receives_one_complete_review(self):
        candidate = requirements_result(uuid4()).output
        request = AIRequest("Generate", (), (), type(candidate), "test", "v1", "low")
        clear = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Fixture",
                    candidate_location="REQ-001",
                    status="covered",
                    explanation="Grounded behavior",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            clear, "fake", "test", 1, 1, 1, "a" * 64
        )
        approved = AISource(
            uuid4(),
            "approved",
            "requirement_baseline",
            "text/plain",
            "Current approved outcome",
        )
        old = AISource(
            uuid4(),
            "old",
            "prior_html_prototype",
            "application/json",
            "obsolete broken implementation",
        )
        request = replace(request, sources=(approved, old))
        await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 1)
        sent = provider.generate.call_args.args[0]
        self.assertNotIn(
            "prior_html_prototype", {source.category for source in sent.sources}
        )
        contract = next(
            source for source in sent.sources if source.category == "candidate_contract"
        )
        self.assertIn(type(candidate).__name__, contract.content)
        self.assertIn(
            "requirement_baseline", {source.category for source in sent.sources}
        )
        await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 2)
        changed = candidate.model_copy(deep=True)
        changed.requirements[0].description += " Changed behavior."
        await review_artifact(provider, request, changed)
        self.assertEqual(provider.generate.call_count, 3)

    async def test_story_conflict_blocks_even_when_baseline_review_passes(self):
        candidate = requirements_result(uuid4()).output
        request = AIRequest(
            "Generate stories", (), (), type(candidate), "test", "v1", "low"
        )
        conflict = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Permission remains unknown",
                    candidate_location="REQ-001",
                    status="covered",
                    explanation="The capability is present",
                )
            ],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="REQ-001 boundary",
                    issue="Executes without approved policy",
                    evidence="Permission remains unknown",
                    correction="Keep approval pending",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            conflict, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        self.assertEqual(provider.generate.call_count, 1)
        sent = provider.generate.call_args.args[0]
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v18")
        self.assertIn("Decisions and behavioral correctness", sent.system_instruction)
        self.assertIn('"requirement_id"', sent.sources[-1].content)
        self.assertEqual(set(caught.exception.item_reviews), {"REQ-001"})
        self.assertEqual(
            caught.exception.message,
            "The generated content did not pass the evidence checks for REQ-001.",
        )
        self.assertIn("Permission remains unknown", caught.exception.detail)

    async def test_scoped_repair_receives_only_its_own_review_evidence(self):
        candidate = requirements_result(uuid4()).output
        second = candidate.requirements[0].model_copy(
            update={"requirement_id": "REQ-002"}
        )
        candidate.requirements.append(second)
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="First source",
                    candidate_location="REQ-001",
                    status="missing",
                    explanation="First gap",
                ),
                dict(
                    evidence="Second source",
                    candidate_location="REQ-002",
                    status="missing",
                    explanation="Second gap",
                ),
            ],
            decision_checks=[],
            findings=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        request = AIRequest("Generate", (), (), type(candidate), "test", "v1", "low")
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        scoped = caught.exception.item_reviews
        self.assertEqual(set(scoped), {"REQ-001", "REQ-002"})
        self.assertEqual(
            [check.evidence for check in scoped["REQ-001"].coverage], ["First source"]
        )
        self.assertEqual(
            [finding.issue for finding in scoped["REQ-002"].findings], ["Second gap"]
        )

    async def test_review_shortens_only_registered_context_citations(self):
        first = f"[同名.docx | {uuid4()}]"
        second = f"[同名.docx | {uuid4()}]"
        answer = f"[Conversation answer | {uuid4()}]"
        other = f"[unknown | {uuid4()}]"
        text = (
            "# Context Package\n\n## Scope\n"
            f"- **Supported:** BR-01 Check the form. {first} {second}\n"
            f"- **Supported:** BR-02 Keep {first} as displayed. {second} {first}\n"
            f"- **Open item:** Who owns the decision? {other}\n"
            f"- **Assumption:** Confirm owner. {answer}\n"
            f"- **Supported:** Preserve decision. {answer} {other}\n"
            f"\n## Source register\n\n- Source: {first}\n- Source: {second}\n"
            f"- Formal answer: {answer}"
        )
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            text,
            cacheable=False,
        )
        original = replace(source, category="source_document")
        candidate = GroundedChatOutput(
            answer="Check the form.", evidence_basis="documents"
        )
        request = replace(self._review_request(candidate), sources=(source, original))
        provider = AsyncMock()
        provider.generate.return_value = self._review_result(
            [self._coverage("BR-01", "/answer", "Check the form.")]
        )
        # Source aliases must never relieve the reviewer of a required verdict.
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                provider,
                request,
                candidate,
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )
        sent = provider.generate.await_args.args[0]
        compact = sent.sources[0]
        self.assertLess(len(compact.content.encode()), len(text.encode()))
        self.assertFalse(compact.cacheable)
        self.assertEqual(compact.artifact_id, source.artifact_id)
        self.assertEqual(sent.sources[1], original)
        self.assertEqual(source.content, text)
        self.assertIn("BR-02", sent.messages[-1].text)
        self.assertIn(f"Keep {first} as displayed.", compact.content)
        self.assertIs(compact_context_citations(compact), compact)
        body, marker, register = compact.content.partition("## Source register\n")
        for n, ref in enumerate((first, second, answer), 1):
            alias = f"[source {n}]"
            self.assertIn(f"{alias} {ref}", register)
            register = register.replace(f"{alias} {ref}", ref)
            body = body.replace(alias, ref)
        self.assertEqual(body + marker + register, text)

    def test_review_keeps_ambiguous_or_unregistered_context_verbatim(self):
        ref = f"[policy | {uuid4()}]"
        text = f"- **Supported:** Keep. {ref}\n" * 4
        register = f"## Source register\n- Source: {ref}"
        source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", text
        )
        for content in (
            text,
            text.encode(),
            text + register + "\n" + register,
            text + register + f"\n- Source: {ref}",
            "[source 1]\n" + text + register,
        ):
            item = replace(source, content=content)
            self.assertIs(compact_context_citations(item), item)

    async def test_review_sees_exact_evidence_candidate_and_blocks_material_defect(
        self,
    ):
        source = AISource(
            uuid4(),
            "policy.md",
            "context_package",
            "text/plain",
            "Consent meaning is unknown.",
        )
        request = AIRequest(
            "Do not choose an unknown policy.",
            (AIMessage("user", "Generate"),),
            (source,),
            GroundedChatOutput,
            "test",
            "v1",
            "low",
        )
        candidate = GroundedChatOutput(
            answer="False means permission.", evidence_basis="documents"
        )
        review = ArtifactQualityReview(
            decision_checks=[],
            coverage=[
                dict(
                    evidence="Consent meaning is unknown.",
                    candidate_location="answer",
                    status="conflict",
                    explanation="The candidate chooses a value.",
                ),
                dict(
                    evidence="Existing requirement.",
                    candidate_location="answer",
                    status="covered",
                    explanation="Already verified.",
                ),
            ],
            findings=[
                ReviewFinding(
                    location="answer",
                    issue="Invented consent interpretation",
                    evidence="Consent meaning is unknown.",
                    correction="Leave the interpretation open.",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            review, "fake", "test", 1, 1, 1, "a" * 64
        )
        with self.assertRaises(QualityReviewError) as caught:
            await review_artifact(provider, request, candidate)
        self.assertIn("Leave the interpretation open", caught.exception.detail)
        self.assertIn("Already verified.", caught.exception.detail)
        feedback = caught.exception.repair_detail
        self.assertNotIn("Already verified.", feedback)
        self.assertIn("The candidate chooses a value.", feedback)
        self.assertIn("Leave the interpretation open", feedback)
        review_request = provider.generate.call_args.args[0]
        self.assertEqual(review_request.sources[0], source)
        self.assertEqual(
            review_request.sources[-1].content, candidate.model_dump_json()
        )

    async def test_no_material_finding_returns_without_changing_candidate(self):
        request = AIRequest("Generate", (), (), GroundedChatOutput, "test", "v1", "low")
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                decision_checks=[],
                coverage=[
                    dict(
                        evidence="Fixture evidence",
                        candidate_location="fixture",
                        status="covered",
                        explanation="Fixture covers its evidence",
                    )
                ],
                findings=[],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )
        await review_artifact(provider, request, candidate)
        self.assertEqual(candidate.answer, "Unknown")

    async def test_minor_or_low_confidence_findings_are_advisory(self):
        request = AIRequest("Generate", (), (), GroundedChatOutput, "test", "v1", "low")
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Fixture",
                        candidate_location="answer",
                        status="covered",
                        explanation="Correctly preserves uncertainty",
                    )
                ],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        location="answer",
                        issue="Wording could be clearer",
                        evidence="No correctness defect",
                        correction="Use plainer wording",
                        severity="minor",
                        confidence="high",
                    ),
                    ReviewFinding(
                        location="answer",
                        issue="Possible hidden issue",
                        evidence="Ambiguous signal",
                        correction="Review manually",
                        severity="material",
                        confidence="low",
                    ),
                ],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )

        await review_artifact(provider, request, candidate)

    async def test_focus_is_a_reviewer_instruction(self):
        request = AIRequest("Generate", (), (), GroundedChatOutput, "test", "v1", "low")
        candidate = GroundedChatOutput(answer="Unknown", evidence_basis="none")
        provider = AsyncMock()
        provider.generate.return_value = AIResult(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="Fixture",
                        candidate_location="answer",
                        status="covered",
                        explanation="Checked",
                    )
                ],
                decision_checks=[],
                findings=[],
            ),
            "fake",
            "test",
            1,
            1,
            1,
            "a" * 64,
        )

        await review_artifact(
            provider, request, candidate, focus="Inspect each contact decision record"
        )

        sent = provider.generate.call_args.args[0]
        self.assertNotIn(
            "Inspect each contact decision record", sent.system_instruction
        )
        self.assertIn("Inspect each contact decision record", sent.messages[-1].text)
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v18")
