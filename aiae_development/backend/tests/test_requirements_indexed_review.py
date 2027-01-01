"""Long requirements reviews must validate each pointer against the current story."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.integrations.gemini.schema_compatibility import compact_schema
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.evidence_scope import bind_evidence_selection
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    _group_item_findings,
    _normalize_story_gaps,
    requirement_references,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    IndexedReview,
    ReviewCoveragePatch,
    ReviewGap,
    _story_pointer,
)
from core.v1.services.lifecycle.evidence_index import index_source
from core.v1.services.requirements import story_generation
from core.v1.services.requirements.story_review import story_review_instruction
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result, requirements_result
from utils.v1.errors import ProviderUnavailableError


class IndexedRequirementsReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.provider = AsyncMock()
        self.draft = requirements_result(uuid4()).output
        first = self.draft.requirements[0]
        for number in range(2, 10):
            item = first.model_copy(deep=True)
            item.requirement_id = f"REQ-{number:03d}"
            for index, scenario in enumerate(item.acceptance_scenarios, 1):
                scenario.scenario_id = f"{item.requirement_id}-SC-{index:02d}"
                scenario.then = f"Outcome {number}.{index} requires active consent."
            self.draft.requirements.append(item)
        first.dependencies = ["REQ-002"]
        self.request = AIRequest(
            "Write stories.", (), (), type(self.draft), "fixture", "test", "medium"
        )
        self.verdict = IndexedReview(
            matches=[
                dict(evidence="REQ-001", ref="/requirements/0/description"),
                dict(
                    evidence="REQ-002-SC-02",
                    ref="/requirements/1/acceptance_scenarios/1/then",
                ),
                *(
                    dict(
                        evidence=item.requirement_id,
                        ref=f"/requirements/{i}/description",
                    )
                    for i, item in enumerate(self.draft.requirements[1:], 1)
                ),
            ],
            gaps=[],
            decision_checks=[],
        )

    async def review(self, **options):
        self.provider.generate.return_value = _agent_result(self.verdict, "review")
        return await review_artifact(
            self.provider,
            self.request,
            self.draft,
            review_instruction=story_review_instruction(single=False),
            include_generation_contract=False,
            require_candidate_quotes=True,
            required_coverage_ids={"REQ-001", "REQ-002-SC-02"},
            retry_invalid_response=False,
            **options,
        )

    async def test_pointers_restore_exact_fields_without_repeating_reference_index(
        self,
    ):
        result = await self.review()
        self.provider.generate.assert_awaited_once()
        sent = self.provider.generate.await_args.args[0]
        self.assertGreater(len(sent.sources[-1].content), 16_000)
        self.assertIs(sent.response_schema, IndexedReview)
        self.assertNotIn(
            next(iter(requirement_references(self.draft))), str(sent.messages)
        )
        self.assertIsInstance(result.output, ArtifactQualityReview)
        first, second = result.output.coverage[:2]
        self.assertEqual(first.candidate_quote, self.draft.requirements[0].description)
        self.assertEqual(second.candidate_location, self.verdict.matches[1].ref)
        self.assertEqual(
            second.candidate_quote,
            self.draft.requirements[1].acceptance_scenarios[1].then,
        )

    async def test_indexed_review_offers_only_visible_proof_in_the_provider_schema(
        self,
    ):
        self.draft.requirements[0].exclusions = ["No external writes."]
        self.draft.requirements[1].acceptance_scenarios[
            1
        ].coverage_rationale = "Verify consent."
        await self.review(parallel_story_check=True)
        sent = self.provider.generate.await_args.args[0]
        refs = sent.candidate_reference_ids
        self.assertIn("P0", refs)
        self.assertIn("P8", refs)
        self.assertIn("D1.0", refs)
        self.assertIn("T1.1", refs)
        self.assertIn("R1.1", refs)
        self.assertEqual(
            _story_pointer("R1.1"),
            "/requirements/1/acceptance_scenarios/1/coverage_rationale",
        )
        self.assertIn("X0.0", refs)
        self.assertNotIn("P9", refs)
        self.assertNotIn("/requirements/0/dependencies/0", refs)
        self.assertNotIn("/requirements/0/title", refs)
        self.assertIn("REQ-009=P8", str(sent.messages))
        wire = compact_schema(sent.response_schema, candidate_reference_ids=refs)
        props = wire["$defs"]["StatementMatch"]["properties"]
        self.assertEqual(props["ref"]["enum"], list(refs))
        self.assertNotIn("enum", props["evidence"])
        self.assertNotIn(
            "enum",
            IndexedReview.model_json_schema()["$defs"]["StatementMatch"]["properties"][
                "ref"
            ],
        )

    async def test_story_limit_change_keeps_the_same_cached_review(self):
        storage = MemoryArtifactStorage()
        with patch.object(gemini_config, "GEMINI_STORY_REFERENCE_LIMIT", 0):
            await self.review(storage=storage, parallel_story_check=True)
        await self.review(storage=storage, parallel_story_check=True)
        self.provider.generate.assert_awaited_once()

    async def test_prefixed_coordinates_keep_their_original_owner(self):
        self.verdict.matches[0].ref = "ref: P0"
        self.verdict.matches[1].ref = "ref:T1.1"
        result = await self.review(parallel_story_check=True)
        self.provider.generate.assert_awaited_once()
        self.assertEqual(
            result.output.coverage[0].candidate_quote,
            self.draft.requirements[0].description,
        )
        for invalid in ("ref:P1", "ref:P9", "ref:ref:P0"):
            with (
                self.subTest(ref=invalid),
                self.assertRaises(InvalidReviewResponseError),
            ):
                self.verdict.matches[0].ref = invalid
                await self.review(parallel_story_check=True)

    async def test_qualified_story_fields_recover_six_citations_in_one_review(self):
        self.draft.requirements = self.draft.requirements[:6]
        matches = [
            dict(evidence="REQ-002-SC-02", ref="T1.1"),
            *(dict(evidence=f"CHECK_{i}", ref="D0.0") for i in range(32)),
            *(
                dict(
                    evidence=row.requirement_id, ref=row.requirement_id + ".description"
                )
                for row in self.draft.requirements
            ),
        ]
        self.verdict = IndexedReview(matches=matches, gaps=[], decision_checks=[])
        result = await self.review(parallel_story_check=True)
        self.provider.generate.assert_awaited_once()
        self.assertEqual(len(result.output.coverage), 39)
        for i, row in enumerate(result.output.coverage[33:]):
            self.assertEqual(row.candidate_location, f"/requirements/{i}/description")
            self.assertEqual(
                row.candidate_quote, self.draft.requirements[i].description
            )
        for bad in (
            "REQ-001",
            "REQ-002.description",
            "REQ-001.title",
            "REQ-001.description.extra",
        ):
            with self.subTest(bad=bad), self.assertRaises(InvalidReviewResponseError):
                self.verdict.matches[33].ref = bad
                await self.review(parallel_story_check=True)

    async def test_borrowed_reference_is_rechecked_only_for_its_owner(self):
        self.verdict.matches[0].ref = "P1"
        correction = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=0,
                    evidence="REQ-001",
                    status="covered",
                    explanation="Matched",
                    candidate_location="ref",
                    candidate_reference="/requirements/0/description",
                )
            ],
            missing_coverage=[],
        )
        self.provider.generate.side_effect = [
            _agent_result(self.verdict, "review"),
            _agent_result(correction, "patch"),
        ]
        with self.assertLogs(
            "core.v1.services.agents.runtime.quality_review", level="INFO"
        ) as logs:
            result = await review_artifact(
                self.provider,
                self.request,
                self.draft,
                review_instruction=story_review_instruction(single=False),
                include_generation_contract=False,
                require_candidate_quotes=True,
                parallel_story_check=True,
                resume_coverage=True,
            )
        self.assertIn("owner_mismatch", str(logs.output))
        self.assertNotIn(self.draft.requirements[1].description, str(logs.output))
        self.assertTrue(all(row.levelname == "INFO" for row in logs.records))
        self.assertEqual(self.provider.generate.await_count, 2)
        repair = self.provider.generate.await_args.args[0]
        self.assertIn("/requirements/0/description", repair.candidate_reference_ids)
        self.assertTrue(
            all(
                path.startswith("/requirements/0/")
                for path in repair.candidate_reference_ids
            )
        )
        self.assertEqual(
            result.output.coverage[0].candidate_location, "/requirements/0/description"
        )

    async def test_oversized_reference_set_keeps_all_valid_fields_available(self):
        with patch.object(gemini_config, "GEMINI_STORY_REFERENCE_LIMIT", 2):
            result = await self.review(parallel_story_check=True)
        sent = self.provider.generate.await_args.args[0]
        self.assertFalse(sent.candidate_reference_ids)
        self.assertRegex("P8", sent.candidate_reference_pattern)
        self.assertRegex("T1.1", sent.candidate_reference_pattern)
        self.assertNotRegex("ref:unknown", sent.candidate_reference_pattern)
        self.assertIn("REQ-009=P8", str(sent.messages))
        self.assertEqual(
            result.output.coverage[-1].candidate_location, "/requirements/8/description"
        )

    def test_partition_schema_diagnostics_do_not_log_candidate_text(self):
        from core.v1.services.agents.runtime.quality_review import (
            _review_retry_feedback,
        )
        from core.v1.services.agents.runtime.structured_response import (
            StructuredResponseError,
        )

        invalid = StructuredResponseError(
            IndexedReview,
            "schema",
            "invalid",
            [{"path": ["gaps", 2, "status"], "issue": "missing"}],
            raw="Private candidate content",
        )
        _, issues = _review_retry_feedback(invalid, html=False)
        self.assertEqual(issues, [{"code": "missing", "location": "gaps.2.status"}])

    async def test_grouped_positive_proofs_are_validated_per_obligation(self):
        self.draft.requirements[0].acceptance_scenarios[0].given = "B06 begins."
        self.draft.requirements[1].acceptance_scenarios[0].given = "B07 begins."
        keys = {"B06": "B06", "CHECK_1_1": "B06", "B07": "B07"}
        verdict = IndexedReview(
            matches=[
                dict(evidence="B06,CHECK_1_1", ref="T0.0"),
                dict(evidence="B07", ref="T1.0"),
            ],
            gaps=[],
            decision_checks=[],
        )
        self.provider.generate.return_value = _agent_result(verdict, "review")

        async def run(*, retry=False):
            return await review_artifact(
                self.provider,
                self.request,
                self.draft,
                review_instruction=story_review_instruction(single=False),
                include_generation_contract=False,
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                required_coverage_ids=set(keys),
                review_rows={"requirements": {0, 1}},
                story_partition=True,
                story_case_keys=keys,
                retry_invalid_response=retry,
            )

        result = await run()
        self.assertCountEqual([p.evidence for p in result.output.coverage], keys)
        initial_prompt = self.provider.generate.call_args.args[0].messages[-1].text
        self.assertIn("no commas", initial_prompt)
        self.assertNotIn("clauses supported together", initial_prompt)
        for value, expected in (
            ("B06,B07", {}),
            ("B06,B06", {"count": 2, "empty": 0, "unknown": 0, "duplicates": 1}),
            (
                "B06,CHECK_1_1,UNKNOWN",
                {"count": 3, "empty": 0, "unknown": 1, "duplicates": 0},
            ),
            ("B06,", {"count": 2, "empty": 1, "unknown": 0, "duplicates": 0}),
        ):
            verdict.matches[0].evidence = value
            with (
                self.subTest(value=value),
                self.assertRaises(InvalidReviewResponseError) as ctx,
            ):
                await run()
            if expected:
                self.assertEqual(
                    ctx.exception.diagnostics,
                    {"code": "invalid_grouped_coverage", **expected},
                )

        fixed = verdict.model_copy(deep=True)
        fixed.matches[0].evidence = "B06"
        fixed.matches.append(
            fixed.matches[0].model_copy(update={"evidence": "CHECK_1_1"})
        )
        self.provider.generate.side_effect = [
            _agent_result(verdict, "invalid"),
            _agent_result(fixed, "corrected"),
        ]
        result = await run(retry=True)
        self.assertCountEqual([p.evidence for p in result.output.coverage], keys)
        self.assertIn(
            "without commas", self.provider.generate.call_args.args[0].messages[-1].text
        )

    async def test_partition_repairs_collection_reference_with_visible_entries(self):
        story = self.draft.requirements[1]
        story.exclusions = ["Outside the pilot.", "No external delivery."]
        self.draft.requirements[0].exclusions = ["Unrelated policy."]
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "No external delivery. [CHECK_1]\nUnrelated policy. [CHECK_2]",
        )
        request = replace(self.request, sources=(source,))
        verdict = IndexedReview(
            matches=[dict(evidence="CHECK_1", ref="REQ-002.exclusions")],
            gaps=[],
            decision_checks=[],
        )
        correction = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=0,
                    evidence="CHECK_1",
                    status="covered",
                    explanation="Matched",
                    candidate_location="ref",
                    candidate_reference="X1.1",
                )
            ],
            missing_coverage=[],
        )
        self.provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            _agent_result(correction, "patch"),
        ]
        options = dict(
            review_instruction=story_review_instruction(single=False),
            include_generation_contract=False,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            required_coverage_ids={"CHECK_1"},
            review_rows={"requirements": {1}},
            story_partition=True,
            resume_coverage=True,
        )
        result = await review_artifact(self.provider, request, self.draft, **options)
        self.assertEqual(result.output.coverage[0].candidate_quote, story.exclusions[1])
        initial, repair = [
            call.args[0] for call in self.provider.generate.await_args_list
        ]
        self.assertIn("X1.0", initial.system_instruction)
        self.assertIn("REQ-002=P1", str(initial.messages))
        self.assertNotIn("REQ-001=P0", str(initial.messages))
        self.assertNotIn("P0", initial.candidate_reference_ids)
        self.assertNotIn("R1.0", initial.candidate_reference_ids)
        self.assertEqual(
            set(repair.candidate_reference_ids),
            {"/requirements/1/exclusions/0", "/requirements/1/exclusions/1"},
        )
        self.assertFalse(repair.sources)
        self.assertIn("No external delivery. [CHECK_1]", str(repair.messages))
        self.assertNotIn("Unrelated policy", str(repair.messages))
        self.assertNotIn("REQ-002.exclusions", str(repair.messages))
        for i in range(2):
            self.assertIn(f"/requirements/1/exclusions/{i}", str(repair.messages))
        self.provider.generate.side_effect = None
        for ref in (
            "X0.0",
            "X1.2",
            "X1.01",
            "REQ-002.exclusions",
            "REQ-001.description",
        ):
            verdict.matches[0].ref = ref
            self.provider.generate.return_value = _agent_result(verdict, "invalid")
            with self.subTest(ref=ref), self.assertRaises(InvalidReviewResponseError):
                await review_artifact(
                    self.provider,
                    request,
                    self.draft,
                    retry_invalid_response=False,
                    **options,
                )

    async def test_worksheet_proofs_repair_only_with_own_executable_fields(self):
        first = self.draft.requirements[5].acceptance_scenarios[1]
        first.title = "B06: Return for revision"
        second = self.draft.requirements[2].acceptance_scenarios[0]
        second.title = "B07: Recipient changed"
        keys = {"B06": "B06", "CHECK_1_1": "B06", "B07": "B07"}
        verdict = IndexedReview(
            matches=[
                dict(evidence="B06", ref=first.scenario_id),
                dict(
                    evidence="CHECK_1_1",
                    ref="/requirements/5/acceptance_scenarios/1/title",
                ),
                dict(evidence="B07", ref="T2.0"),
            ],
            gaps=[],
            decision_checks=[],
        )
        correction = ReviewCoveragePatch(
            corrections=[
                dict(
                    coverage_index=i,
                    evidence=row.evidence,
                    candidate_location="ref",
                    candidate_reference=ref,
                    explanation="Matched",
                    status="covered",
                )
                for i, (row, ref) in enumerate(
                    zip(verdict.matches[:2], ("T5.1", "G5.1"), strict=True)
                )
            ],
            missing_coverage=[],
        )
        self.provider.generate.side_effect = [
            _agent_result(verdict, "review"),
            _agent_result(correction, "patch"),
        ]
        options = dict(
            review_instruction=story_review_instruction(single=False),
            include_generation_contract=False,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            required_coverage_ids=set(keys),
            review_rows={"requirements": {2, 5}},
            story_partition=True,
            story_case_keys=keys,
            resume_coverage=True,
        )
        with self.assertNoLogs(
            "core.v1.services.agents.runtime.quality_review", level="WARNING"
        ):
            result = await review_artifact(
                self.provider, self.request, self.draft, **options
            )
        initial, repair = [
            call.args[0] for call in self.provider.generate.await_args_list
        ]
        examples = json.loads(initial.sources[-1].content)
        self.assertIn("T5.1", initial.candidate_reference_ids)
        self.assertNotIn("P5", initial.candidate_reference_ids)
        self.assertNotIn("T0.0", initial.candidate_reference_ids)
        self.assertNotIn("T2.0", repair.candidate_reference_ids)
        self.assertIn("T5.1", repair.candidate_reference_ids)
        self.assertEqual(examples[1]["G5.1"], first.given)
        self.assertEqual(examples[1]["T5.1"], first.then)
        self.assertNotIn(first.title, initial.sources[-1].content)
        self.assertFalse(repair.sources)
        self.assertNotIn("T2.0", repair.messages[-1].text)
        self.assertEqual(result.output.coverage[0].candidate_quote, first.then)
        self.assertEqual(result.output.coverage[1].candidate_quote, first.given)
        self.assertEqual(result.output.coverage[2].candidate_quote, second.then)
        verdict.matches[0].ref = "T2.0"
        verdict.matches[1].ref = "G5.1"
        self.provider.generate.side_effect = [_agent_result(verdict, "wrong owner")]
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                self.provider,
                self.request,
                self.draft,
                retry_invalid_response=False,
                **options,
            )

    async def test_parallel_review_keeps_owner_and_field_checks(self):
        full = await self.review()
        self.verdict.matches[0].ref = "P0"
        self.verdict.matches[1].ref = "T1.1"
        result = await self.review(parallel_story_check=True)
        self.assertEqual(result.output, full.output)
        self.assertIn(
            "independent reviewer",
            self.provider.generate.await_args.args[0].system_instruction,
        )
        for key, field in (("G", "given"), ("W", "when")):
            self.verdict.matches[1].ref = f"{key}1.1"
            result = await self.review(parallel_story_check=True)
            self.assertEqual(
                result.output.coverage[1].candidate_quote,
                getattr(self.draft.requirements[1].acceptance_scenarios[1], field),
            )
        for ref in ("W0.1", "P00", "G1.12", "W1.0"):
            self.verdict.matches[1].ref = ref
            with self.assertRaises(InvalidReviewResponseError):
                await self.review(parallel_story_check=True)

    async def test_parallel_coverage_keeps_all_rules_and_conditional_outcomes(self):
        conditional = self.draft.requirements[-1].acceptance_scenarios[-1]
        conditional.coverage_status = "decision_required"
        await self.review(parallel_story_check=True)
        sent = self.provider.generate.await_args.args[0]
        projected = json.loads(sent.sources[-1].content)
        shared = projected.pop("source_references_for_all_requirements")
        for story in projected["requirements"]:
            story["source_references"] = shared
            for detail in story["implementation_details"]:
                detail.setdefault("status", "specified")
            for scenario in story["acceptance_scenarios"]:
                scenario.setdefault("coverage_status", "specified")
        self.assertEqual(projected, self.draft.model_dump(mode="json"))
        self.assertLess(
            len(sent.sources[-1].content), len(self.draft.model_dump_json())
        )

    async def test_detail_alias_restores_the_same_proof_as_the_full_pointer(self):
        match = self.verdict.matches[2]
        self.assertEqual(match.evidence, "REQ-002")
        match.ref = "/requirements/1/implementation_details/0/detail"
        full = await self.review()
        match.ref = "D1.0"
        short = await self.review()
        self.assertEqual(short.output, full.output)
        self.assertEqual(match.ref, "D1.0")
        self.assertEqual(self.verdict.expand().coverage[2].candidate_location, "D1.0")
        sent = self.provider.generate.await_args.args[0]
        self.assertIn("D1.0", sent.system_instruction)
        self.assertEqual(json.loads(sent.sources[-1].content), self.draft.model_dump())

    async def test_detail_alias_rejects_malformed_absent_and_borrowed_fields(self):
        for index, ref in (
            (0, "D0.99"),
            (0, "D00.0"),
            (0, "D0.0/detail"),
            (0, "D1.0"),
            (1, "D1.0"),
        ):
            with self.subTest(ref=ref, index=index):
                match = self.verdict.matches[index]
                original = match.ref
                match.ref = ref
                with self.assertRaises(InvalidReviewResponseError):
                    await self.review()
                match.ref = original

    async def test_dense_local_review_keeps_answer_and_scenario_proof(self):
        await self._check_local_review(12)

    async def test_large_local_review_keeps_answer_and_scenario_proof(self):
        await self._check_local_review(26)

    async def _check_local_review(self, end):
        item = self.draft.requirements[0]
        for i in range(5, end):
            item.acceptance_scenarios.append(
                item.acceptance_scenarios[0].model_copy(
                    update={"scenario_id": f"REQ-001-SC-{i:02d}", "then": f"Result {i}"}
                )
            )
        self.draft.requirements = [item]
        self.assertEqual(len(self.draft.model_dump_json()) < 8_000, end == 12)
        request = replace(self.request, response_schema=type(item))
        path = "/requirements/0/acceptance_scenarios/9/then"
        answer = str(uuid4())
        verdict = IndexedReview(
            matches=[
                dict(evidence=answer + " last outcome", ref=path),
                dict(evidence="REQ-001-SC-10", ref=path),
            ],
            gaps=[],
            decision_checks=[],
        )
        self.provider.generate.return_value = _agent_result(verdict, "review")

        async def check():
            return await review_artifact(
                self.provider,
                request,
                self.draft,
                review_instruction=story_review_instruction(single=True),
                enforce_source_inventory=False,
                include_generation_contract=False,
                required_coverage_ids={answer},
                require_candidate_quotes=True,
                retry_invalid_response=False,
            )

        result = await check()
        sent = self.provider.generate.await_args.args[0]
        self.assertIs(sent.response_schema, IndexedReview)
        self.assertNotIn("Candidate field references:", str(sent.messages))
        self.assertIn(answer, str(sent.messages))
        self.assertEqual(result.output.coverage[0].candidate_quote, "Result 10")
        self.assertIn("matches", sent.system_instruction)
        self.assertNotIn(
            "Trace that input through the other stories", sent.system_instruction
        )
        verdict.matches[1].ref = "/requirements/0/acceptance_scenarios/0/then"
        with self.assertRaises(InvalidReviewResponseError):
            await check()
        verdict.matches.pop(0)
        verdict.matches[0].ref = path
        with self.assertRaises(InvalidReviewResponseError):
            await check()

    async def test_invalid_stale_and_borrowed_pointers_are_rejected(self):
        stale = next(iter(requirement_references(self.draft)))
        self.draft.requirements[0].description += " Updated."
        for index, ref in (
            (0, stale),
            (0, "/requirements/90/description"),
            (0, "/requirements/0/title"),
            (0, "/requirements/0/requirement_id"),
            (0, "/requirements/0/acceptance_scenarios"),
            (0, "/requirements/1/description"),
            (1, "/requirements/1/acceptance_scenarios/0/then"),
        ):
            with self.subTest(ref=ref):
                match = self.verdict.matches[index]
                original = match.ref
                match.ref = ref
                with self.assertRaises(InvalidReviewResponseError):
                    await self.review()
                match.ref = original

    async def test_literal_root_marker_preserves_exact_field_and_owner_checks(self):
        row = self.verdict.matches[1]
        path = row.ref
        row.ref = "^" + path
        review = await self.review()
        proof = review.output.coverage[1]
        self.assertEqual(proof.candidate_location, path)
        self.assertEqual(
            proof.candidate_quote,
            self.draft.requirements[1].acceptance_scenarios[1].then,
        )
        for invalid in (
            "^" + path.replace("/1/then", "/0/then"),
            "^" + path.replace("/1/acceptance", "/0/acceptance"),
            "^" + path + "$",
            "^^" + path,
            "^/requirements/1/acceptance_scenarios/.*/then",
        ):
            with (
                self.subTest(pointer=invalid),
                self.assertRaises(InvalidReviewResponseError),
            ):
                row.ref = invalid
                await self.review()

    async def test_double_root_separator_still_requires_a_real_owned_field(self):
        row = self.verdict.matches[1]
        path = row.ref
        row.ref = "/" + path
        self.assertEqual(
            (await self.review()).output.coverage[1].candidate_location, path
        )
        for ref in (
            "//" + path,
            "/" + path.replace("/1/then", "/0/then"),
            "/" + path.replace("/1/acceptance", "/0/acceptance"),
            path.replace("/1/then", "//1/then"),
            "/" + path + "/..",
        ):
            with self.subTest(ref=ref), self.assertRaises(InvalidReviewResponseError):
                row.ref = ref
                await self.review()

    async def test_bare_story_or_scenario_identifier_is_not_behavioral_proof(self):
        self.verdict.matches[0].ref = "/requirements/0/dependencies/0"
        for key in ("REQ-002", "REQ-002-SC-01"):
            with self.subTest(key=key):
                self.draft.requirements[0].dependencies = [key]
                with self.assertRaises(InvalidReviewResponseError):
                    await self.review()

    async def test_unknown_story_or_scenario_cannot_borrow_an_existing_field(self):
        for key in ("REQ-999", "REQ-001-SC-99"):
            with self.subTest(key=key):
                self.verdict.matches.append(
                    self.verdict.matches[0].model_copy(update={"evidence": key})
                )
                with self.assertRaises(InvalidReviewResponseError):
                    await self.review()
                self.verdict.matches.pop()

    async def test_explicit_source_id_can_differ_from_delivery_story_id(self):
        rule = "REQ-999 Require active consent before scheduling."
        self.request = replace(
            self.request,
            sources=(
                AISource(
                    uuid4(),
                    "context.md",
                    "context_package",
                    "text/markdown",
                    f"- **Supported:** {rule}",
                ),
            ),
        )
        self.draft.requirements[0].implementation_details[0].detail = rule
        self.verdict.matches.append(
            self.verdict.matches[0].model_copy(
                update={
                    "evidence": "REQ-999",
                    "ref": "/requirements/0/implementation_details/0/detail",
                }
            )
        )
        result = await self.review()
        self.assertEqual(result.output.coverage[-1].candidate_quote, rule)

    async def test_duplicate_proof_does_not_cover_a_missing_required_id(self):
        self.verdict.matches[1] = self.verdict.matches[0]
        with self.assertRaises(InvalidReviewResponseError):
            await self.review()

    async def test_missing_story_challenge_blocks_even_when_all_source_keys_pass(self):
        self.verdict.matches.pop()
        with self.assertRaises(InvalidReviewResponseError):
            await self.review()
        self.assertIn(
            "REQ-009", self.provider.generate.await_args.args[0].messages[-1].text
        )

    def gap(self, index=0, status="missing"):
        return ReviewGap(
            item_key=f"REQ-{index + 1:03d}",
            evidence=f"REQ-{index + 1:03d}",
            location=f"/requirements/{index}/description",
            status=status,
            issue="The action lacks a required consent check.",
            correction="Check current consent.",
            severity="material",
            confidence="high",
        )

    async def test_gap_blocks_even_with_a_positive_match_for_the_same_subject(self):
        for status in ("conflict", "unsupported", "missing"):
            with self.subTest(status=status):
                self.verdict.gaps = [self.gap(status=status)]
                with self.assertRaises(QualityReviewError) as blocked:
                    await self.review()
                review = blocked.exception.review
                self.assertEqual(review.coverage[-1].status, status)
                self.assertEqual([f.item_key for f in review.findings], ["REQ-001"])

    async def test_escaped_rule_path_reports_a_single_finding_with_original_guidance(
        self,
    ):
        gap = self.gap()
        path = "/requirements/0/implementation_details/0/detail"
        gap.location = path.replace("/", r"\/")
        self.verdict.gaps = [gap]
        with self.assertRaises(QualityReviewError) as blocked:
            await self.review()
        review = blocked.exception.review
        self.assertEqual([f.correction for f in review.findings], [gap.correction])
        self.assertEqual(review.findings[0].location, path)
        self.assertEqual(review.coverage[-1].candidate_location, path)

    async def test_compact_gaps_bind_the_finding_and_verdict_to_the_same_field(self):
        for ref, field in (
            ("P1", "description"),
            ("D1.0", "implementation_details/0/detail"),
            ("G1.1", "acceptance_scenarios/1/given"),
            ("W1.1", "acceptance_scenarios/1/when"),
            ("T1.1", "acceptance_scenarios/1/then"),
        ):
            with self.subTest(ref=ref):
                gap = self.gap(1)
                gap.location = ref
                self.verdict.gaps = [gap]
                with self.assertRaises(QualityReviewError) as blocked:
                    await self.review()
                review = blocked.exception.review
                path = f"/requirements/1/{field}"
                self.assertEqual([f.location for f in review.findings], [path])
                self.assertEqual(review.coverage[-1].candidate_location, path)
                self.assertEqual(review.coverage[-1].status, "missing")
                self.assertEqual(review.findings[0].correction, gap.correction)
                if ref != "P1":
                    self.assertEqual(
                        story_generation.detail_patch_targets(
                            self.draft, blocked.exception.item_reviews
                        ),
                        {path: "REQ-002"},
                    )

    async def test_invalid_or_borrowed_compact_gaps_block_without_local_repair(self):
        for ref in ("T00.0", "W0.99", "G99.0", "D0.0/detail", "T0.0 T1.0", "T1.0"):
            with self.subTest(ref=ref):
                gap = self.gap()
                gap.location = ref
                self.verdict.gaps = [gap]
                with self.assertRaises(QualityReviewError) as blocked:
                    await self.review()
                self.assertEqual(blocked.exception.item_reviews, {})

    async def test_location_only_finding_keeps_other_targets_eligible(self):
        unbound = self.gap()
        unbound.item_key = None
        independent = self.gap(1)
        independent.location = "G1.1"
        self.verdict.gaps = [unbound, independent]
        with self.assertRaises(QualityReviewError) as blocked:
            await self.review()
        groups = blocked.exception.item_reviews
        self.assertEqual(set(groups), {"REQ-001", "REQ-002"})
        self.assertEqual(
            story_generation.detail_patch_targets(self.draft, groups),
            {"/requirements/1/acceptance_scenarios/1/given": "REQ-002"},
        )

    async def test_cross_story_correction_alone_keeps_both_owners(self):
        gap = self.gap()
        gap.location = "/requirements/0/implementation_details/0/detail"
        gap.correction = "Also correct /requirements/1/acceptance_scenarios/0/then."
        self.verdict.gaps = [gap]
        with self.assertRaises(QualityReviewError) as blocked:
            await self.review()
        groups = blocked.exception.item_reviews
        self.assertEqual(set(groups), {"REQ-001"})
        self.assertEqual(groups["REQ-001"].owners, ("REQ-001", "REQ-002"))

    async def test_mixed_owners_keep_independent_edits_and_reconcile_only_pair(self):
        conflict = self.gap()
        conflict.location = "T1.0"
        independent = self.gap(2)
        independent.location = "G2.1"
        self.verdict.gaps = [conflict, independent]
        with self.assertRaises(QualityReviewError) as blocked:
            await self.review()
        groups = blocked.exception.item_reviews
        self.assertEqual(set(groups), {"REQ-001", "REQ-003"})
        self.assertEqual(groups["REQ-001"].owners, ("REQ-001", "REQ-002"))
        path = "/requirements/2/acceptance_scenarios/1/given"
        targets = story_generation.detail_patch_targets(self.draft, groups)
        self.assertEqual(targets, {path: "REQ-003"})
        source = AISource(uuid4(), "ctx", "context_package", "text/markdown", "Rules")
        request = replace(self.request, sources=(source,))
        self.draft.requirements[0].source_references = [str(source.artifact_id)]
        before = self.draft.model_copy(deep=True)
        revised = before.requirements[0].model_copy(deep=True)
        revised.acceptance_scenarios[0].then = "Current consent is required."

        async def produce(sent):
            """Return the two corrections using the requested response schemas."""
            if sent.response_schema is story_generation.OwnerCorrection:
                self.assertIn("REQ-002-SC-01.then", sent.messages[0].text)
                self.assertNotIn("REQ-003-SC-01", sent.messages[0].text)
                return _agent_result(
                    story_generation.OwnerCorrection(
                        edits=[
                            dict(
                                requirement_id=revised.requirement_id,
                                location="/requirements/0/acceptance_scenarios/0/then",
                                text=revised.acceptance_scenarios[0].then,
                            )
                        ],
                        additions=[],
                    ),
                    "c",
                )
            return _agent_result(
                story_generation.StoryDetailPatch(
                    edits=[
                        dict(
                            requirement_id="REQ-003",
                            location=path,
                            text="Consent recorded.",
                        )
                    ]
                ),
                "e",
            )

        self.provider.generate.side_effect = produce
        result = await story_generation.repair_baseline(
            self.provider,
            request,
            _agent_result(self.draft, "d"),
            groups,
            detail_targets=targets,
        )
        self.assertEqual(self.draft, before)
        self.assertEqual(result.output.requirements[0], revised)
        self.assertEqual(result.output.requirements[1], before.requirements[1])
        self.assertEqual(
            result.output.requirements[2].acceptance_scenarios[1].given,
            "Consent recorded.",
        )
        self.assertEqual(result.output.requirements[3:], before.requirements[3:])
        revised.requirement_id = "REQ-004"
        with self.assertRaises(ProviderUnavailableError):
            await story_generation._reconcile_story_owners(
                self.provider, request, self.draft, groups["REQ-001"], None, None
            )

    async def test_structural_owner_repair_adds_rules_without_replacing_stories(self):
        conflict = self.gap()
        conflict.location = "/requirements/1/implementation_details"
        self.verdict.gaps = [conflict, self.gap(2)]
        with self.assertRaises(QualityReviewError) as blocked:
            await self.review()
        group = blocked.exception.item_reviews["REQ-001"]
        source = AISource(uuid4(), "ctx", "context_package", "text/markdown", "Rules")
        request = replace(self.request, sources=(source,))
        self.draft.requirements[1].source_references = [str(source.artifact_id)]
        before = self.draft.model_copy(deep=True)
        rule = (
            self.draft.requirements[1]
            .implementation_details[0]
            .model_copy(
                update={"detail": "Confirm the current grant before each release."}
            )
        )
        patch = story_generation.OwnerCorrection(
            edits=[],
            additions=[],
            new_rules=[dict(requirement_id="REQ-002", rule=rule)],
        )
        self.provider.generate.return_value = _agent_result(patch, "edit")
        result = await story_generation._reconcile_story_owners(
            self.provider, request, self.draft, group, None, None
        )
        self.assertIs(
            self.provider.generate.await_args.args[0].response_schema,
            story_generation.OwnerCorrection,
        )
        self.assertEqual(self.draft, before)
        self.assertEqual(
            result.output.requirements[0].implementation_details,
            [*before.requirements[1].implementation_details, rule],
        )
        updated = before.model_copy(deep=True)
        updated.requirements[1] = result.output.requirements[0]
        with self.assertRaises(ProviderUnavailableError):
            patch.apply(updated, set(group.owners), request)
        patch.new_rules[0].requirement_id = "REQ-003"
        with self.assertRaises(ProviderUnavailableError):
            patch.apply(before, set(group.owners), request)

    async def test_compact_counterexample_keeps_its_missing_verdict_in_scope(self):
        gap = self.gap(1)
        gap.location = "W1.1"
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[gap]), "counter"
        )
        with self.assertRaises(QualityReviewError) as blocked:
            await story_generation.review_story_consistency(
                counter, self.request, self.draft, self.review, None, None
            )
        path = "/requirements/1/acceptance_scenarios/1/when"
        scoped = blocked.exception.item_reviews["REQ-002"]
        self.assertEqual(scoped.findings[0].location, path)
        self.assertEqual(scoped.coverage[-1].candidate_location, path)
        self.assertEqual(scoped.coverage[-1].status, "missing")

    async def test_partition_rejects_a_compact_gap_in_a_hidden_story(self):
        gap = self.gap(1)
        gap.location = "T1.1"
        self.verdict.matches = self.verdict.matches[:1]
        self.verdict.gaps = [gap]
        self.provider.generate.return_value = _agent_result(self.verdict, "review")
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                self.provider,
                self.request,
                self.draft,
                review_instruction=story_review_instruction(single=False),
                require_candidate_quotes=True,
                enforce_source_inventory=False,
                include_generation_contract=False,
                required_coverage_ids={"REQ-001"},
                review_rows={"requirements": {0}},
                story_partition=True,
                retry_invalid_response=False,
            )

    async def test_consistency_cannot_overrule_either_reviewer(self):
        for primary, secondary in ((True, False), (False, True), (True, True)):
            with self.subTest(primary=primary, secondary=secondary):
                self.verdict.gaps = [self.gap()] if primary else []
                counter = AsyncMock()
                counter.generate.return_value = _agent_result(
                    story_generation.StoryCounterexamples(
                        gaps=[self.gap(1)] if secondary else []
                    ),
                    "counter",
                )
                with self.assertRaises(QualityReviewError) as blocked:
                    await story_generation.review_story_consistency(
                        counter, self.request, self.draft, self.review, None, None
                    )
                expected = (["REQ-001"] if primary else []) + (
                    ["REQ-002"] if secondary else []
                )
                self.assertCountEqual(
                    [f.item_key for f in blocked.exception.review.findings], expected
                )
                self.assertEqual(len(blocked.exception.usage), 2)
                self.assertEqual(
                    hasattr(blocked.exception, "verified_primary"),
                    secondary and not primary,
                )

    async def test_counterexample_scenario_id_must_match_exact_row_for_local_edit(self):
        path = "/requirements/1/acceptance_scenarios/1/when"
        for key, expected in (
            ("REQ-002-SC-02", {path: "REQ-002"}),
            ("REQ-002-SC-01", {}),
            ("REQ-001-SC-02", {}),
        ):
            gap = self.gap(1)
            gap.item_key = key
            gap.location = path
            counter = AsyncMock()
            counter.generate.return_value = _agent_result(
                story_generation.StoryCounterexamples(gaps=[gap]), "counter"
            )
            with self.assertRaises(QualityReviewError) as blocked:
                await story_generation.review_story_consistency(
                    counter, self.request, self.draft, self.review, None, None
                )
            self.assertEqual(
                story_generation.detail_patch_targets(
                    self.draft, blocked.exception.item_reviews
                ),
                expected,
            )

    def test_checklist_cell_routes_only_with_matching_negative_proof(self):
        path = "/requirements/1/acceptance_scenarios/1/given"
        gap = self.gap(1)
        gap.item_key = gap.evidence = "CHECK_145_2"
        gap.location = path
        gap.correction = "Resolve the missing coverage item without inventing policy."
        review = IndexedReview(gaps=[gap], matches=[], decision_checks=[]).expand()
        invalid = review.model_copy(deep=True)
        invalid.coverage[0].candidate_location = "/requirements/1/description"
        _normalize_story_gaps(invalid, self.draft)
        self.assertFalse(_group_item_findings(invalid, self.draft, []))
        _normalize_story_gaps(review, self.draft)
        groups = _group_item_findings(review, self.draft, [])
        self.assertEqual(groups["REQ-002"].findings[0].evidence, "CHECK_145_2")
        self.assertEqual(
            story_generation.detail_patch_targets(self.draft, groups),
            {path: "REQ-002"},
        )

    async def test_escaped_collection_findings_keep_matching_missing_verdicts(self):
        path = "/requirements/1/acceptance_scenarios"
        gap = self.gap(1)
        gap.location = path.replace("/", r"\/")
        gap.status = "missing"
        gap.correction = "Add an example at " + gap.location
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[gap]), "counter"
        )
        with self.assertRaises(QualityReviewError) as blocked:
            await story_generation.review_story_consistency(
                counter, self.request, self.draft, self.review, None, None
            )
        targets = story_generation.detail_patch_targets(
            self.draft, blocked.exception.item_reviews
        )
        self.assertEqual(targets, {path: "REQ-002"})

    async def test_clean_consistency_counts_each_call_once_and_reuses_both(self):
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[]), "counter"
        )
        storage = MemoryArtifactStorage()
        for tokens in ((24, 16), (0, 0)):
            result = await story_generation.review_story_consistency(
                counter,
                self.request,
                self.draft,
                lambda: self.review(storage=storage),
                storage,
                "draft",
            )
            self.assertEqual(
                (result.input_token_count, result.output_token_count), tokens
            )
            self.assertEqual(len(result.output.coverage), len(self.verdict.matches))
            self.assertFalse(result.output.findings)
        counter.generate.assert_awaited_once()
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.StoryCounterexamples,
        )
        self.provider.generate.assert_awaited_once()

    async def test_challenge_rechecks_every_changed_row_against_all_stories(self):
        rows = (
            "/requirements/0/acceptance_scenarios/0",
            "/requirements/1/acceptance_scenarios/1",
        )
        counter = AsyncMock()
        escaped = rows[0].replace("/", r"\/")
        for checked in ([rows[0]], [rows[0], escaped], [rows[0], rows[1] + "/given"]):
            counter.generate.return_value = _agent_result(
                story_generation.ScenarioRecheck(gaps=[], checked_rows=checked),
                "invalid",
            )
            with (
                self.subTest(checked=checked),
                self.assertRaises(ProviderUnavailableError),
            ):
                await story_generation.review_story_consistency(
                    counter,
                    self.request,
                    self.draft,
                    self.review,
                    None,
                    None,
                    changed_rows=rows,
                )
        counter.generate.reset_mock()
        counter.generate.return_value = _agent_result(
            story_generation.ScenarioRecheck(
                gaps=[self.gap(2)], checked_rows=[escaped, rows[1]]
            ),
            "failure",
        )
        with self.assertRaises(QualityReviewError) as blocked:
            await story_generation.review_story_consistency(
                counter,
                self.request,
                self.draft,
                self.review,
                None,
                None,
                changed_rows=rows,
            )
        self.assertEqual(blocked.exception.review.findings[0].item_key, "REQ-003")
        counter.generate.assert_awaited_once()
        sent = counter.generate.await_args.args[0]
        self.assertIn("checked_rows", sent.system_instruction)
        self.assertEqual(
            sent.sources[-1].content,
            story_generation._consistency_candidate(self.draft),
        )

    async def test_recheck_keeps_untouched_gaps_and_requires_the_same_evidence(self):
        context = AISource(
            uuid4(), "ctx", "context_package", "text/plain", "Check consent."
        )
        version = uuid4()
        self.request = bind_evidence_selection(
            replace(self.request, sources=(context,)), (context,), version=version
        )
        rows = [f"/requirements/{i}/acceptance_scenarios/0" for i in range(2)]
        primary, disputed = self.gap(), self.gap(1)
        primary.location = rows[0] + "/given"
        disputed.location = rows[1] + "/then"
        disputed.severity = "blocker"
        self.verdict.gaps = [primary]
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[disputed]), "probe"
        )
        with self.assertRaises(QualityReviewError) as first:
            await story_generation.review_story_consistency(
                counter, self.request, self.draft, self.review, None, None
            )
        self.verdict.gaps = []
        updated = self.draft.model_copy(deep=True)
        updated.requirements[0].acceptance_scenarios[0].given = "Consent confirmed."

        async def recheck(request, preview_selection=None):
            return await story_generation.review_story_consistency(
                counter,
                request,
                updated,
                self.review,
                None,
                None,
                previous=self.draft,
                failure=first.exception,
                preview_selection=preview_selection,
            )

        counter.generate.return_value = _agent_result(
            story_generation.ScenarioRecheck(gaps=[disputed], checked_rows=rows),
            "repeat",
        )
        with self.assertRaises(QualityReviewError) as repeated:
            await recheck(self.request)
        self.assertEqual(repeated.exception.review.findings[0].severity, "blocker")
        sent = counter.generate.await_args.args[0]
        self.assertIs(sent.response_schema, story_generation.ScenarioRecheck)
        self.assertIn(json.dumps(rows), sent.system_instruction)
        self.assertIn(disputed.location, sent.messages[-1].text)

        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[]), "full"
        )
        changed = AISource(uuid4(), "ctx", "context_package", "text/plain", "New rule.")
        await recheck(replace(self.request, sources=(changed,)))
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.StoryCounterexamples,
        )
        # A preview receipt can match the original only when the exact inputs
        # and model contract still match.
        approved = await index_source(
            MemoryArtifactStorage(),
            version,
            context,
            uuid4(),
            hashlib.sha256(context.content.encode()).hexdigest(),
        )
        indexed = bind_evidence_selection(
            replace(self.request, sources=(approved,)), (approved,), version=version
        )
        self.assertIsNotNone(indexed.evidence_selection)
        await recheck(indexed)
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.StoryCounterexamples,
        )
        counter.generate.return_value = _agent_result(
            story_generation.ScenarioRecheck(gaps=[], checked_rows=rows), "scoped"
        )
        await recheck(indexed, self.request.evidence_selection)
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.ScenarioRecheck,
        )
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[]), "full"
        )
        await recheck(
            replace(indexed, sources=(changed,)), self.request.evidence_selection
        )
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.StoryCounterexamples,
        )
        updated.requirements[0].implementation_details[0].detail = "New policy."
        await recheck(self.request)
        self.assertIs(
            counter.generate.await_args.args[0].response_schema,
            story_generation.StoryCounterexamples,
        )

    async def test_consistency_sees_conditions_on_unresolved_scenarios(self):
        scenario = self.draft.requirements[0].acceptance_scenarios[0]
        scenario.coverage_status = "decision_required"
        scenario.coverage_rationale = "Conditional on the pending access decision."
        counter = AsyncMock()
        counter.generate.return_value = _agent_result(
            story_generation.StoryCounterexamples(gaps=[]), "counter"
        )
        await story_generation.review_story_consistency(
            counter, self.request, self.draft, self.review, None, None
        )
        content = json.loads(counter.generate.await_args.args[0].sources[-1].content)
        visible = content["requirements"][0]["acceptance_scenarios"][0]
        self.assertEqual(visible["coverage_status"], scenario.coverage_status)
        self.assertEqual(visible["coverage_rationale"], scenario.coverage_rationale)

    def test_consistency_projection_preserves_named_evidence_and_ownership(self):
        pending = self.draft.requirements[1].implementation_details[0]
        pending.status = "decision_required"
        omit = {"title", "scenario_type", "coverage_status", "coverage_rationale"}
        exclude = {"acceptance_scenarios": {"__all__": omit}}
        for common in (True, False):
            with self.subTest(common=common):
                if not common:
                    self.draft.requirements[-1].source_references.append(str(uuid4()))
                expected = self.draft.model_dump_json(
                    exclude={"requirements": {"__all__": exclude}}
                )
                original = self.draft.model_dump_json()
                text = story_generation._consistency_candidate(self.draft)
                self.assertEqual(self.draft.model_dump_json(), original)
                self.assertLess(len(text), len(expected))
                projected = json.loads(text)
                refs = projected.pop("source_references_for_all_requirements", None)
                self.assertEqual(refs is not None, common)
                for story in projected["requirements"]:
                    if common:
                        self.assertNotIn("source_references", story)
                        story["source_references"] = refs
                    for detail in story["implementation_details"]:
                        detail.setdefault("status", "specified")
                self.assertEqual(projected, json.loads(expected))

    def test_large_challenge_preserves_conditional_outcomes_and_row_order(self):
        story = self.draft.requirements[0]
        example = story.acceptance_scenarios[0]
        story.acceptance_scenarios = [
            example.model_copy(update={"scenario_id": f"REQ-001-SC-{i:02}"})
            for i in range(1, 70)
        ]
        story.acceptance_scenarios[-1].coverage_status = "decision_required"
        content = json.loads(story_generation._consistency_candidate(self.draft))
        columns = content["acceptance_scenario_columns"]
        for original, projected in zip(
            self.draft.requirements, content["requirements"], strict=True
        ):
            self.assertEqual(
                [
                    dict(zip(columns, row, strict=True))
                    for row in projected["acceptance_scenarios"]
                ],
                [
                    s.model_dump(exclude={"title", "scenario_type"})
                    for s in original.acceptance_scenarios
                ],
            )

    async def test_interrupted_review_drains_the_parallel_counterexample_check(self):
        started, drained = asyncio.Event(), asyncio.Event()
        counter = AsyncMock()

        async def wait_for_cancel(_request):
            started.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        async def interrupted():
            await started.wait()
            raise asyncio.CancelledError

        counter.generate.side_effect = wait_for_cancel
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
            self.assertRaises(asyncio.CancelledError),
        ):
            async with asyncio.timeout(2):
                await story_generation.review_story_consistency(
                    counter, self.request, self.draft, interrupted, None, None
                )
        self.assertTrue(drained.is_set())

    async def test_cached_proof_is_revalidated_and_bound_to_the_exact_draft(self):
        storage = MemoryArtifactStorage()
        initial = await self.review(storage=storage)
        cached = await self.review(storage=storage, cached_only=True)
        self.assertEqual(cached.output, initial.output)
        self.assertEqual(cached.input_token_count, 0)
        ((key, saved),) = storage.values.items()
        data = json.loads(saved)
        data["coverage"][0]["candidate_quote"] = "Stale proof."
        storage.values[key] = json.dumps(data).encode()
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(storage=storage, cached_only=True)
        storage.values[key] = saved
        self.draft.requirements[-1].description += " Changed."
        with self.assertRaises(InvalidReviewResponseError):
            await self.review(storage=storage, cached_only=True)
        self.provider.generate.assert_awaited_once()
