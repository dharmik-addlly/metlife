"""Planned capabilities and per-story test coverage survive generation assembly."""

import asyncio
import json
import re
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFinding,
    _require_review_pass,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ReviewCoveragePatch,
    ScopedRepairReview,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.agents.runtime.structured_response import (
    StructuredResponseError,
    parse_response,
)
from core.v1.services.requirements import generation_service as generation
from core.v1.services.requirements.baseline_contract import (
    StoryDependencyError,
    require_acyclic_story_dependencies,
    require_business_views,
)
from core.v1.services.requirements.story_generation import (
    DependencyPatch,
    EarlyCaseReviews,
    PlannedStory,
    ReloadPatch,
    StoryFields,
    StoryPlan,
    StoryPlanPatch,
    StoryScenarioPatch,
    _case_batches,
    _case_sources,
    _review_story,
    _scenario_gaps,
    _unique_case_fields,
    _validate_plan,
    case_review_level,
    case_review_scope,
    case_review_sources,
    ensure_case_instructions,
    generate_cases,
    generate_chunk,
    generate_stories,
    repair_baseline,
    repair_case_delta,
    review_case_groups,
)
from core.v1.services.requirements.story_scope import (
    compact_sources,
    covers_inventory,
    explicit_context_ids,
    simple_baseline,
    small_story_inventory,
    unchanged_assumptions,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    requirements_result,
    test_cases_result,
)
from tests.build_fixture import build_evidence
from utils.v1.errors import ProviderUnavailableError


class StoryProvider:
    def __init__(self, wrong_id=False):
        self.requests = []
        self.wrong_id = wrong_id

    async def generate(self, request):
        self.requests.append(request)
        if request.response_schema is ArtifactQualityReview:
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Context scope",
                            candidate_location="stories",
                            status="covered",
                            candidate_quote=json.loads(request.sources[-1].content)[
                                "stories"
                            ][0]["title"],
                            explanation="All source capabilities planned",
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "q",
            )
        if request.response_schema is StoryPlanPatch:
            return _agent_result(StoryPlanPatch(stories=[]), "change")
        if request.response_schema is StoryPlan:
            return _agent_result(
                StoryPlan(
                    stories=[
                        PlannedStory(
                            priority="must",
                            priority_recommendation="Enables the main workflow.",
                            requirement_id=f"REQ-{index:03d}",
                            title=f"Capability {index}",
                            outcome=f"Outcome {index}",
                            source_references=["context.md"],
                            unresolved_decisions=[],
                        )
                        for index in (1, 2)
                    ],
                    assumptions=[],
                    open_questions=[],
                ),
                "p",
            )
        if request.response_schema is RequirementOutput:
            match = re.search(
                r'"requirement_id":"(REQ-[0-9]+)"',
                "\n".join(message.text for message in request.messages),
            )
            output = (
                requirements_result(uuid4())
                .output.requirements[0]
                .model_copy(
                    update={
                        "requirement_id": "REQ-999" if self.wrong_id else match.group(1)
                    }
                )
            )
            return _agent_result(output, "r")
        requirement_id = re.search(
            r"ONLY for (REQ-[0-9]+)", "\n".join(m.text for m in request.messages)
        ).group(1)
        output = test_cases_result().output
        return _agent_result(
            output.model_copy(
                update={
                    "cases": [
                        case.model_copy(
                            update={
                                "requirement_ids": [requirement_id],
                                "scenario_ids": [
                                    identifier.replace("REQ-001", requirement_id, 1)
                                    for identifier in case.scenario_ids
                                ],
                            }
                        )
                        for case in output.cases
                    ]
                }
            ),
            "t",
        )


class StoryGenerationTests(unittest.IsolatedAsyncioTestCase):
    async def test_story_writers_share_status_labels_and_keep_full_review_evidence(
        self,
    ):
        context = self._context_with_rules([f"Rule {i}." for i in range(20)])
        provider = StoryProvider()
        await generate_stories(provider, replace(self.request(), sources=(context,)))
        for sent in provider.requests:
            if sent.response_schema is RequirementOutput:
                body = sent.sources[0].content
                self.assertLess(len(body), len(compact_sources((context,))[0].content))
                self.assertIn("Supported", body)
                self.assertIn("**Assumption:**", body)
                self.assertIn("Rule 19.", body)
                self.assertIn("## Source register", body)
                self.assertIn("brief.docx", body)
            if sent.response_schema is ArtifactQualityReview:
                self.assertIn("- **Supported:** Rule 19.", sent.sources[0].content)

    def request(self):
        return AIRequest(
            "Ground stories in evidence.",
            (),
            (),
            RequirementsBaselineOutput,
            "fake",
            "v1",
            "medium",
        )

    async def test_same_scope_chunk_invalidates_on_evidence_or_instruction_change(self):
        provider = AsyncMock()
        provider.generate.return_value = requirements_result(uuid4())
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="same-version")
        source = AISource(uuid4(), "context_package", "context", "text/plain", "old")
        request = replace(self.request(), sources=(source,))
        await generate_chunk(provider, request, **options)
        await generate_chunk(provider, request, **options)
        self.assertEqual(provider.generate.await_count, 1)
        changed = replace(request, sources=(replace(source, content="new"),))
        await generate_chunk(provider, changed, **options)
        await generate_chunk(
            provider, replace(changed, system_instruction="New contract"), **options
        )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_private_plan_hints_do_not_change_the_fallback_checkpoint(self):
        provider = StoryProvider()
        request = replace(self.closed_request(), response_schema=StoryPlan)
        hinted = replace(
            request,
            messages=(*request.messages, AIMessage("user", "Private starter")),
        )
        fallback = (replace(request.sources[0], content="Full citations"),)
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="same-version")
        await generate_chunk(
            provider,
            hinted,
            checkpoint_request=request,
            fallback_sources=fallback,
            **options,
        )
        await generate_chunk(provider, request, fallback_sources=fallback, **options)
        self.assertEqual(len(provider.requests), 1)
        changed = (replace(fallback[0], content="Different citations"),)
        await generate_chunk(provider, request, fallback_sources=changed, **options)
        self.assertEqual(len(provider.requests), 2)

    async def test_one_stalled_story_retries_once_with_the_same_evidence(self):
        request = replace(self.request(), response_schema=RequirementOutput)
        provider = AsyncMock()
        provider.generate.side_effect = [
            ProviderUnavailableError("provider_timeout") for _ in range(2)
        ]
        with self.assertRaises(ProviderUnavailableError):
            await generate_chunk(provider, request)
        first, retry = [call.args[0] for call in provider.generate.await_args_list]
        self.assertIsNone(first.timeout_seconds)
        self.assertIsNone(retry.timeout_seconds)
        self.assertTrue(retry.recovery)
        self.assertEqual(first.sources, retry.sources)
        self.assertEqual(first.messages, retry.messages)

    async def test_malformed_chunk_retries_only_that_bounded_request(self):
        good = requirements_result(uuid4())
        for failure in (
            ProviderUnavailableError("provider_invalid_response"),
            StructuredResponseError(
                RequirementsBaselineOutput, "truncated", "The response was truncated."
            ),
        ):
            with self.subTest(error_code=failure.error_code):
                provider = AsyncMock()
                provider.generate.side_effect = [failure, good]
                result = await generate_chunk(provider, self.request())
                self.assertEqual(result, good)
                self.assertEqual(provider.generate.await_count, 2)
                self.assertIn(
                    "assigned chunk",
                    provider.generate.call_args.args[0].messages[-1].text,
                )

    async def test_malformed_plan_resumes_only_the_rejected_story_after_timeout(self):
        request = replace(self.request(), response_schema=StoryPlan)
        plan = (await StoryProvider().generate(request)).output
        raw = plan.model_dump(mode="json")
        raw["stories"][1]["priority"] = "invalid"
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(raw), StoryPlan)
        provider = AsyncMock()
        provider.generate.side_effect = [
            rejected.exception,
            ProviderUnavailableError("provider_timeout"),
            _agent_result(StoryPlanPatch(stories=plan.stories[1:]), "repair"),
        ]
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="same-inputs")
        with self.assertRaises(ProviderUnavailableError):
            await generate_chunk(provider, request, **options)
        result = await generate_chunk(provider, request, **options)
        self.assertEqual(result.output, plan)
        self.assertEqual(provider.generate.await_count, 3)
        for call in provider.generate.await_args_list[1:]:
            sent = call.args[0]
            self.assertIs(sent.response_schema, StoryPlanPatch)
            self.assertNotIn("Capability 1", sent.messages[-1].text)
            self.assertIn("Capability 2", sent.messages[-1].text)
        self.assertFalse(
            any(key.endswith(".pending") for key in options["storage"].values)
        )

    async def test_scenario_repair_preserves_story_and_rejects_wrong_owner(self):
        request = replace(self.request(), response_schema=RequirementOutput)
        story = requirements_result(uuid4()).output.requirements[0]
        raw = story.model_dump(mode="json")
        raw["acceptance_scenarios"][0]["then"] = ""
        with self.assertRaises(StructuredResponseError) as rejected:
            parse_response(json.dumps(raw), RequirementOutput)
        scenario = story.acceptance_scenarios[0]
        wrong = scenario.model_copy(update={"scenario_id": "REQ-999-SC-01"})
        provider = AsyncMock()
        provider.generate.side_effect = [
            rejected.exception,
            _agent_result(StoryFields(acceptance_scenarios=[wrong]), "wrong owner"),
            _agent_result(StoryFields(acceptance_scenarios=[scenario]), "fix"),
        ]
        result = await generate_chunk(provider, request)
        self.assertEqual(result.output, story)
        self.assertEqual(provider.generate.await_count, 3)
        for call in provider.generate.await_args_list[1:]:
            self.assertIs(call.args[0].response_schema, StoryFields)
            self.assertNotIn(story.description, call.args[0].messages[-1].text)

    async def test_story_plan_fragments_verify_only_the_claimed_fields(self):
        plan = (
            await StoryProvider().generate(
                replace(self.request(), response_schema=StoryPlan)
            )
        ).output
        plan.open_questions = ["Which market?", "Which currency?"]
        plan.stories[1].unresolved_decisions = [plan.open_questions[0]]
        plan.assumptions = ["Synthetic data"]
        entries = [
            (f"/stories/{i % 2}/outcome", plan.stories[i % 2].outcome)
            for i in range(30)
        ] + [
            ("/open_questions/0", plan.open_questions[0]),
            ("/open_questions/1", plan.open_questions[1]),
            ("/assumptions/0", plan.assumptions[0]),
        ]
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=f"Source row {i}",
                    status="covered",
                    candidate_location="StoryPlan#" + path,
                    candidate_quote=quote,
                    explanation="Covered at the cited field",
                )
                for i, (path, quote) in enumerate(entries)
            ],
            findings=[],
            decision_checks=[],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(review, "q")
        options = dict(require_candidate_quotes=True, retry_invalid_response=False)
        result = await review_artifact(provider, self.request(), plan, **options)
        self.assertEqual(
            [row.candidate_location for row in result.output.coverage],
            [path for path, _ in entries],
        )
        provider.generate.assert_awaited_once()
        for invalid in ("OtherPlan#/stories/0/outcome", "StoryPlan#/stories/1/outcome"):
            review.coverage[0].candidate_location = invalid
            with (
                self.subTest(invalid=invalid),
                self.assertRaises(InvalidReviewResponseError),
            ):
                await review_artifact(provider, self.request(), plan, **options)

    async def test_incomplete_story_review_keeps_new_rows_and_retries_only_bad_quote(
        self,
    ):
        ids = [f"LN-{i:02d}" for i in range(1, 13)] + [
            f"{prefix}-{i}" for i, prefix in enumerate("QQQQQCCMQQQQ", 101)
        ]
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "\n".join(f"- **Supported:** {key} Record event {key}." for key in ids),
        )
        # The third source need belongs to the fourth story.
        owners = [1, 1, 3] + [i % 4 for i in range(3, len(ids))]
        plan = StoryPlan(
            stories=[
                PlannedStory(
                    priority="must",
                    priority_recommendation="Enables the main workflow.",
                    requirement_id=f"REQ-{i + 1:03d}",
                    title=f"Story {i}",
                    outcome=" ".join(
                        f"Record event {key}."
                        for key, owner in zip(ids, owners, strict=True)
                        if owner == i
                    ),
                    source_references=["context.md"],
                    unresolved_decisions=[],
                )
                for i in range(4)
            ],
            assumptions=[],
            open_questions=[],
        )
        rows = [
            dict(
                evidence=f"{key}: Record event {key}.",
                status="covered",
                candidate_location=f"/stories/{owners[i]}/outcome",
                candidate_quote=f"Record event {key}.",
                explanation="Recorded.",
            )
            for i, key in enumerate(ids)
        ]
        first = [rows[0], rows[1], dict(rows[2], candidate_quote="Reworded event")]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                ArtifactQualityReview(coverage=first, findings=[], decision_checks=[]),
                "first",
            ),
            _agent_result(
                ReviewCoveragePatch(corrections=[], missing_coverage=rows[3:]),
                "partial",
            ),
            _agent_result(
                ReviewCoveragePatch(
                    corrections=[dict(rows[2], coverage_index=2)], missing_coverage=[]
                ),
                "last",
            ),
        ]
        result = await review_artifact(
            provider,
            replace(self.request(), sources=(source,)),
            plan,
            resume_coverage=True,
            require_candidate_quotes=True,
            repair_quote_at_claimed_field=True,
            storage=MemoryArtifactStorage(),
        )
        self.assertCountEqual(
            [r.evidence for r in result.output.coverage], [r["evidence"] for r in rows]
        )
        original, mixed, last = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertIn('"LN-03": ["/stories/3/outcome"]', original.messages[-1].text)
        self.assertIn("Q-112", mixed.messages[-1].text)
        self.assertEqual(last.sources, ())
        self.assertIn('"/stories/3/outcome"', last.messages[-1].text)
        self.assertNotIn("Missing coverage IDs", last.messages[-1].text)

    async def test_plan_repairs_missing_ids_before_spending_a_semantic_review(self):
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "\n".join(f"- **Supported:** LN-{i} Record event." for i in range(3)),
        )
        request = replace(self.request(), sources=(source,))
        plan = (
            await StoryProvider().generate(replace(request, response_schema=StoryPlan))
        ).output
        plan.stories[0].outcome = "Record events LN-0 through LN-2."
        provider = AsyncMock()
        with self.assertRaises(QualityReviewError) as rejected:
            await review_artifact(
                provider, request, plan, require_candidate_quotes=True
            )
        self.assertEqual(
            [f.item_key for f in rejected.exception.review.findings], ["LN-1"]
        )
        provider.generate.assert_not_awaited()
        plan.stories[0].outcome = "Record events LN-0, LN-1 and LN-2."
        provider.generate.return_value = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=f"LN-{i} Record event.",
                        status="covered",
                        candidate_location="/stories/0/outcome",
                        candidate_quote=plan.stories[0].outcome,
                        explanation="Recorded.",
                    )
                    for i in range(3)
                ],
                decision_checks=[],
                findings=[],
            ),
            "review",
        )
        result = await review_artifact(
            provider, request, plan, require_candidate_quotes=True
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(len(result.output.coverage), 3)

    async def test_partial_review_cannot_skip_an_unresolved_source_need(self):
        source = AISource(
            uuid4(),
            "context.md",
            "context_package",
            "text/markdown",
            "\n".join(f"- **Supported:** LN-{i} Record event." for i in range(4)),
        )
        plan = (
            await StoryProvider().generate(
                replace(self.request(), response_schema=StoryPlan)
            )
        ).output
        plan.stories[0].outcome = "Record event for LN-0, LN-1, LN-2 and LN-3."
        rows = [
            dict(
                evidence=f"LN-{i} Record event.",
                status="covered",
                candidate_location="/stories/0/outcome",
                candidate_quote="Record event",
                explanation="Recorded.",
            )
            for i in range(3)
        ]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                ArtifactQualityReview(
                    coverage=rows[:1], findings=[], decision_checks=[]
                ),
                "first",
            ),
            *[
                _agent_result(
                    ReviewCoveragePatch(corrections=[], missing_coverage=[row]),
                    "partial",
                )
                for row in rows[1:]
            ],
        ]
        with self.assertRaises(InvalidReviewResponseError) as rejected:
            await review_artifact(
                provider,
                replace(self.request(), sources=(source,)),
                plan,
                resume_coverage=True,
                require_candidate_quotes=True,
                repair_quote_at_claimed_field=True,
                storage=MemoryArtifactStorage(),
            )
        self.assertEqual(
            rejected.exception.diagnostics["attempts"][-1]["missing_required_ids"],
            ["LN-3"],
        )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_blank_story_fields_are_rejected_before_review(self):
        plan = (
            await StoryProvider().generate(
                replace(self.request(), response_schema=StoryPlan)
            )
        ).output.model_dump()
        for field, value in (
            ("outcome", ""),
            ("source_references", [" "]),
            ("title", "   "),
        ):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                StoryPlan.model_validate(
                    {
                        **plan,
                        "stories": [
                            plan["stories"][0],
                            {**plan["stories"][1], field: value},
                        ],
                    }
                )

    async def test_interrupted_review_resumes_merged_plan_without_earlier_reviews(self):
        provider = StoryProvider()
        original = provider.generate
        storage = MemoryArtifactStorage()
        options = dict(storage=storage, checkpoint_scope="same-run")
        candidates = []
        patches = []

        async def generate(request):
            if request.response_schema is StoryPlanPatch:
                patches.append(request)
                change = dict(candidates[0]["stories"][1], outcome="Fixed boundary")
                if len(patches) == 1:
                    change["requirement_id"] = "REQ-001"
                return _agent_result(request.response_schema(stories=[change]), "delta")
            if request.response_schema is ArtifactQualityReview:
                candidates.append(json.loads(request.sources[-1].content))
                if len(candidates) == 2:
                    raise asyncio.CancelledError
                result = await original(request)
                if len(candidates) == 1:
                    result.output.findings.append(
                        ReviewFinding(
                            location="/stories/1/outcome",
                            issue="Boundary missing",
                            evidence="Only synthetic data",
                            correction="Fix boundary",
                            severity="material",
                            confidence="high",
                        )
                    )
                return result
            return await original(request)

        provider.generate = generate
        with self.assertRaises(asyncio.CancelledError):
            await generate_stories(provider, self.request(), **options)
        self.assertEqual(len(patches), 2)
        self.assertNotIn("Outcome 1", str(patches[0].messages))
        self.assertEqual(candidates[1]["stories"][0], candidates[0]["stories"][0])
        self.assertEqual(candidates[1]["stories"][1]["outcome"], "Fixed boundary")
        # The latest plan must survive even if the original review cache is gone.
        for key in list(storage.values):
            if key.startswith("review-cache/"):
                del storage.values[key]
        provider.requests.clear()
        result = await generate_stories(provider, self.request(), **options)
        self.assertEqual(candidates, [candidates[0], candidates[1], candidates[1]])
        self.assertEqual(len(patches), 2)
        self.assertEqual(len(result.output.requirements), 2)
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [ArtifactQualityReview, RequirementOutput, RequirementOutput],
        )

    async def test_only_exclusive_context_is_omitted_and_retry_restores_evidence(self):
        source = AISource(
            uuid4(),
            "Context",
            "context_package",
            "text/markdown",
            "# Context Package\n\n## Shared\n\n- **Supported:** Shared rule\n\n"
            "## Permission\n\n- **Supported:** Confirm access\n\n"
            "## Private to imports\n\n- **Supported:** Import rule\n\n"
            "## Private to exports\n\n- **Supported:** Export rule\n\n"
            "## Scope\n\n- **Supported:** Exclude external systems\n\n"
            "## Unresolved\n\n- **Open item:** Open policy\n\n"
            "## Source register\n\n- Source: BRD",
        )
        requests = []
        provider = StoryProvider()
        original = provider.generate

        async def generate(request):
            if request.response_schema is ArtifactQualityReview:
                self.assertEqual(request.sources[0], source)
            if request.response_schema is RequirementOutput:
                requests.append(request)
                if len(requests) == 1:
                    raise ProviderUnavailableError("provider_invalid_response")
            result = await original(request)
            if request.response_schema is StoryPlan:
                # A direct dependency wins over a conflicting exclusive label.
                result.output.stories[0].context_sections = ["Permission"]
                result.output.stories[0].exclusive_context_sections = [
                    "Private to imports"
                ]
                result.output.stories[1].exclusive_context_sections = [
                    "Private to exports",
                    "Permission",
                    "Scope",
                    "Unresolved",
                ]
            return result

        provider.generate = generate
        await generate_stories(provider, replace(self.request(), sources=(source,)))
        self.assertEqual(len(requests), 3)
        first, retry, second = (r.sources[0].content for r in requests)
        self.assertNotIn("Export rule", first)
        self.assertIn("Import rule", first)
        self.assertEqual(retry, source.content)
        self.assertNotIn("Import rule", second)
        for text in (first, second):
            self.assertIn("Open policy", text)
            self.assertIn("Shared rule", text)
            self.assertIn("Confirm access", text)
            self.assertIn("Exclude external systems", text)
            self.assertIn("Source register", text)

    def numbered_request(self):
        ref = f"[brief.docx | {uuid4()}]"
        text = (
            "# Context Package\n\n## Business needs\n\n"
            f"- **Supported:** BR-01 Register an account. {ref}\n"
            f"- **Supported:** BR-02 Sign out. {ref}\n"
            f"- **Supported:** A shared business rule. {ref}\n"
            f"\n## Source register\n\n- Source: {ref}"
        )
        source = AISource(
            uuid4(), "context.md", "context_package", "text/markdown", text
        )
        return replace(self.request(), sources=(source,))

    async def test_assigned_rule_keeps_evidence_even_if_only_another_story_lists_it(
        self,
    ):
        request = self.numbered_request()
        text = (
            "# Context Package\n\n## Access\n\n- **Supported:** Managers set hours.\n\n"
            "## Release\n\n- **Supported:** BR-06: Hold after 23:00.\n"
            "- **Supported:** Recheck at release.\n\n"
            "## Unrelated\n\n- **Supported:** BR-060: Send a receipt.\n\n"
            "## Source register\n\n- Source: BRD"
        )
        source = replace(request.sources[0], content=text)
        provider = StoryProvider()
        original = provider.generate
        writing = {}

        async def generate(sent):
            result = await original(sent)
            if sent.response_schema is StoryPlan:
                access, release = result.output.stories
                access.context_sections = ["Access"]
                access.outcome = "Managers must respect BR-06."
                release.context_sections = ["Release", "Unrelated"]
                release.outcome = "Release under BR-06, then BR-060."
            elif sent.response_schema is RequirementOutput:
                writing[result.output.requirement_id] = sent
            return result

        provider.generate = generate
        await generate_stories(provider, replace(request, sources=(source,)))
        access = writing["REQ-001"]
        self.assertIn("Hold after 23:00", access.sources[0].content)
        self.assertIn("Recheck at release", access.sources[0].content)
        self.assertNotIn("Send a receipt", access.sources[0].content)
        self.assertIn('Source IDs to preserve: ["BR-06"]', access.messages[-1].text)
        self.assertFalse(access.sources[0].cacheable)
        self.assertIn("Send a receipt", writing["REQ-002"].sources[0].content)
        self.assertEqual(source.content, text)

    async def test_writer_keeps_linked_fixtures_and_owns_only_assigned_cases(self):
        request = self.numbered_request()
        text = (
            "# Context Package\n\n## Fixtures\n\n"
            "- **Supported:** F-01: Input: new · Display: French · Check: hide name.\n"
            "- **Supported:** F-02: Input: return · Display: English.\n\n"
            "## Checks\n\n"
            "- **Supported:** T-01: Input: F-01 · Action: reopen · Result: French.\n\n"
            "## Source register\n\n- Source: workbook"
        )
        source = replace(request.sources[0], content=text)
        provider = StoryProvider()
        original = provider.generate
        writers = {}

        async def generate(sent):
            result = await original(sent)
            if sent.response_schema is StoryPlan:
                fixture, check = result.output.stories
                fixture.context_sections = ["Fixtures"]
                fixture.outcome = "Display F-01 and F-02."
                check.context_sections = ["Checks"]
                check.outcome = "Test T-01 on reopening."
            elif sent.response_schema is ArtifactQualityReview:
                result.output.coverage = [
                    result.output.coverage[0].model_copy(
                        update={
                            "evidence": f"{key}: verified",
                            "candidate_location": f"/stories/{index}/outcome",
                            "candidate_quote": key,
                        }
                    )
                    for key, index in (("F-01", 0), ("F-02", 0), ("T-01", 1))
                ]
            elif sent.response_schema is RequirementOutput:
                writers[result.output.requirement_id] = sent
            return result

        provider.generate = generate
        await generate_stories(provider, replace(request, sources=(source,)))
        fixture, check = writers["REQ-001"], writers["REQ-002"]
        self.assertIn(
            'Worksheet cases to prove: ["F-01", "F-02"]', fixture.messages[-1].text
        )
        self.assertIn('Worksheet cases to prove: ["T-01"]', check.messages[-1].text)
        self.assertIn("Display: French · Check: hide name.", check.sources[0].content)
        self.assertIn("Result: French.", check.sources[0].content)
        self.assertNotIn("T-01:", fixture.sources[0].content)

    def closed_request(self):
        request = self.numbered_request()
        source = request.sources[0]
        text = source.content.replace("BR-01 ", "").replace("BR-02 ", "")
        return replace(request, sources=(replace(source, content=text),))

    def _context_with_rules(self, statements):
        source = self.closed_request().sources[0]
        ref = f"[brief.docx | {uuid4()}]"
        content = (
            "# Context Package\n\n## Workflow rules\n\n"
            + "\n".join(f"- **Supported:** {text} {ref}" for text in statements)
            + f"\n- **Assumption:** Every request must be escalated. {ref}"
            + f"\n\n## Source register\n\n- Source: {ref}"
        )
        return replace(source, content=content)

    async def test_no_answer_review_keeps_every_selected_consequence_in_one_call(self):
        rules = [
            "A rejection at any other gate stops the job and closes it after 90 days.",
            "Every acceptance drill must pass before release.",
            "Find interrupted work and inspect the last completed action.",
        ]
        # No English keyword is needed for an approved rule to be reviewed.
        rules.extend(["A report shows sales.", "取消時は通知を送信しない。"])
        source = self._context_with_rules([*rules, rules[0]])
        evidence = SimpleNamespace(
            system_version_id=uuid4(),
            artifact_id=source.artifact_id,
            fingerprint="approved",
            source=source,
            additional=(),
            prior=None,
            review_messages=(),
            generation_messages=(),
        )
        draft = self._stories_with_decision()[1]
        provider = AsyncMock()
        provider.generate.side_effect = ProviderUnavailableError("provider_timeout")

        async def propagate(_session, _handle, error):
            raise error

        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(generation, "fail_provider", propagate),
            patch.object(generation, "generate_stories", return_value=draft),
            self.assertRaises(ProviderUnavailableError),
        ):
            await generation.RequirementsGenerationService.generate_requirements(
                AsyncMock(),
                None,
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
            )
        provider.generate.assert_awaited_once()
        sent = provider.generate.call_args.args[0]
        keys = json.loads(sent.messages[-1].text.split("Required coverage IDs: ")[1])
        self.assertCountEqual(keys, [f"CHECK_{n}" for n in range(1, 6)])
        directive = next(m.text for m in sent.messages if '"CHECK_1":' in m.text)
        self.assertCountEqual(json.loads(directive.splitlines()[-1]).values(), rules)
        self.assertIn("Every request must be escalated.", sent.sources[0].content)
        self.assertEqual(
            json.loads(sent.sources[-1].content), draft.output.model_dump(mode="json")
        )

    def test_consequence_checks_keep_each_rule_distinct_on_large_packages(
        self,
    ):
        rules = [f"All {i} steps must pass." for i in range(1, 260)]
        rules.insert(0, "All steps must pass. " + "界" * 1500)
        source = self._context_with_rules(rules)
        request = replace(self.request(), sources=(source,))
        required = {"A-001", "CHECK_1"}
        reviewed, keys = generation._consequence_checks(request, required)
        self.assertEqual(required, {"A-001", "CHECK_1"})
        self.assertTrue(required < keys)
        self.assertEqual(len(keys - required), len(rules))
        text = reviewed.sources[0].content
        self.assertFalse(reviewed.sources[0].cacheable)
        self.assertNotIn("[CHECK_", source.content)
        self.assertEqual(set(re.findall(r"\[(CHECK_\d+)\]", text)), keys - required)
        self.assertEqual(text.count("[CHECK_"), len(rules))
        for rule in rules:
            self.assertIn(rule + " [source 1] [CHECK_", text)
            self.assertNotIn(rule, reviewed.messages[-1].text)
        self.assertNotIn("Every request must be escalated. [source 1] [CHECK_", text)
        unparsed = replace(request, sources=(replace(source, content="legacy"),))
        self.assertEqual(
            generation._consequence_checks(unparsed, required), (unparsed, required)
        )

    async def test_new_story_gaps_keep_prior_findings_and_stop_on_unchanged_work(self):
        def failure(reason):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=reason,
                            status="missing",
                            candidate_location="scenarios",
                            explanation=reason,
                        )
                    ],
                    decision_checks=[],
                    findings=[],
                )
            )

        def draft(title):
            row = requirements_result(uuid4()).output.requirements[0]
            row.title = title
            return _agent_result(row, title)

        original, first, second = (draft(t) for t in ("Original", "Changed", "Final"))
        missing, boundary = failure("missing setup"), failure("missing boundary")
        for patches, errors, succeeds in (
            ([first, second], [missing, boundary, second], True),
            ([first], [missing, missing], False),
            ([original], [missing], False),
        ):
            module = "core.v1.services.requirements.story_generation"
            with (
                patch(module + ".review_artifact", side_effect=errors) as audit,
                patch(module + ".generate_chunk", side_effect=patches) as change,
            ):
                work = _review_story(
                    AsyncMock(),
                    self.request(),
                    SimpleNamespace(answer_ids=[]),
                    [original],
                    lambda output: None,
                    None,
                    None,
                )
                if succeeds:
                    self.assertEqual((await work).output.title, "Final")
                    detail = change.call_args.args[1].messages[-1].text
                    self.assertIn("missing setup", detail)
                    self.assertIn("missing boundary", detail)
                else:
                    with self.assertRaises(QualityReviewError):
                        await work
                self.assertEqual(audit.await_count, len(errors))
                self.assertEqual(change.await_count, len(patches))

    def test_story_rejects_mistyped_decision_ids_before_review(self):
        from core.v1.services.requirements.story_checks import validate_story

        req = self.closed_request()
        decision = (str(uuid4()), "Which channel?", "In-app")
        message = AIMessage("user", decision[-1], decision_records=(decision,))
        req = replace(req, messages=(message,))
        story = requirements_result(req.sources[0].artifact_id).output.requirements[0]
        story.source_references = [str(req.sources[0].artifact_id)]
        story.exclusions = [f"Email is excluded (formal answer {decision[0]})."]
        validate_story(story, req)
        story.exclusions.append(f"Email excluded per formal answer {uuid4()}.")
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_story(story, req)
        self.assertIn("answer", caught.exception.detail)

    def test_scenario_patch_preserves_unaffected_rules_and_rejects_invalid_edits(self):
        story = requirements_result(uuid4()).output.requirements[0]
        original = story.model_copy(deep=True)
        first = story.acceptance_scenarios[0]
        correction = first.model_copy(update={"then": "Preserve the verified state"})
        addition = first.model_copy(update={"scenario_id": "REQ-001-SC-93"})
        patch = StoryScenarioPatch(acceptance_scenarios=[correction, addition])
        merged = patch.apply_to(story)
        self.assertEqual(
            merged.acceptance_scenarios,
            [correction, *story.acceptance_scenarios[1:], addition],
        )
        self.assertEqual(
            merged.model_dump(exclude={"acceptance_scenarios"}),
            original.model_dump(exclude={"acceptance_scenarios"}),
        )
        self.assertEqual(story, original)
        for rows in (
            [correction, correction],
            [first.model_copy(update={"scenario_id": "REQ-002-SC-01"})],
            [first.model_copy(update={"coverage_status": "decision_required"})],
        ):
            with self.assertRaises(ProviderUnavailableError):
                StoryScenarioPatch(acceptance_scenarios=rows).apply_to(story)

    def test_only_local_scenario_conflicts_use_a_scenario_patch(self):
        path = "/requirements/0/acceptance_scenarios/2/then"
        issue = ReviewFinding(
            item_key="REQ-001",
            location=path,
            evidence="Approved rule",
            issue="Wrong outcome",
            correction="Use the approved outcome",
            severity="material",
            confidence="high",
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=issue.evidence,
                    status="conflict",
                    candidate_location=path,
                    explanation=issue.issue,
                )
            ],
            findings=[issue],
            decision_checks=[],
        )
        for location, local in (
            (path, True),
            (path.lstrip("/"), True),
            (path.replace("/", r"\/"), True),
            ("/requirements/1/acceptance_scenarios/2/then", False),
            ("/requirements/0/implementation_details/2/detail", False),
            ("ref", False),
        ):
            with self.subTest(location=location):
                issue.location = location
                error = QualityReviewError(review)
                self.assertEqual(bool(_scenario_gaps(error, "REQ-001")), local)
                self.assertFalse(_scenario_gaps(error, "REQ-002"))
                issue.location = path
                review.coverage[0].candidate_location = location
                self.assertEqual(bool(_scenario_gaps(error, "REQ-001")), local)
                review.coverage[0].candidate_location = path
        review.coverage[0].status = "unsupported"
        self.assertFalse(_scenario_gaps(QualityReviewError(review), "REQ-001"))

    async def test_only_fresh_scenario_gaps_after_growth_get_one_extra_patch(self):
        story = requirements_result(uuid4()).output.requirements[0]
        first = story.acceptance_scenarios[0]

        def gap(issue, location="acceptance_scenarios"):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=issue,
                            status="missing",
                            candidate_location=location,
                            explanation=issue,
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        ReviewFinding(
                            item_key=story.requirement_id,
                            location=location,
                            issue=issue,
                            evidence="Decision order",
                            correction="Check both branches",
                            severity="material",
                            confidence="high",
                        )
                    ],
                )
            )

        a = gap("Missing age boundary")
        b = gap("Missing routing precedence", "/requirements/0/acceptance_scenarios")
        c = gap("Missing confirmation", "/requirements/0/acceptance_scenarios/0")
        ok = _agent_result(story, "pass")
        for audits, grows, patches, succeeds in (
            ([a, b, c, ok], True, 3, True),
            ([a, b, c, gap("Another gap")], True, 3, False),
            ([a, b, gap("Missing role", "implementation_details")], True, 2, False),
            ([a, b, c], False, 2, False),
            (
                [a, gap("Missing age boundary", "acceptance_scenarios[0]")],
                True,
                1,
                False,
            ),
        ):
            provider = AsyncMock()
            changes = [
                first.model_copy(
                    update={
                        "scenario_id": f"REQ-001-SC-{i}"
                        if grows
                        else first.scenario_id,
                        "then": f"Verify outcome {i}",
                    }
                )
                for i in range(91, 94)
            ]
            provider.generate.side_effect = [
                _agent_result(StoryScenarioPatch(acceptance_scenarios=[row]), "edit")
                for row in changes
            ]
            with patch(
                "core.v1.services.requirements.story_generation.review_artifact",
                side_effect=audits,
            ) as check:
                work = _review_story(
                    provider,
                    self.request(),
                    SimpleNamespace(answer_ids=[]),
                    [_agent_result(story, "initial")],
                    lambda output: None,
                    None,
                    None,
                )
                if succeeds:
                    result = await work
                    self.assertEqual(result.output.acceptance_scenarios[-3:], changes)
                    self.assertEqual(
                        check.call_args.args[2].requirements, [result.output]
                    )
                else:
                    with self.assertRaises(QualityReviewError):
                        await work
            self.assertEqual(provider.generate.await_count, patches)
            self.assertEqual(check.await_count, len(audits))
            for call in provider.generate.await_args_list:
                self.assertIs(call.args[0].response_schema, StoryScenarioPatch)

    async def test_first_review_resumes_only_the_interrupted_citation_patch(self):
        for cases in (False, True):
            with self.subTest(cases=cases):
                await self._resume_first_review(cases)

    async def _resume_first_review(self, cases):
        source = self.numbered_request().sources[0]
        if cases:
            source = replace(
                source,
                category="requirement_baseline",
                content="### REQ-001-SC-01 · Register an account",
            )
            draft = test_cases_result()
            draft.output.cases = draft.output.cases[:1]
        else:
            draft = requirements_result(source.artifact_id)
            item = draft.output.requirements[0]
            item.implementation_details[0].detail = "BR-01 Register and BR-02 sign out"
        evidence = SimpleNamespace(
            system_version_id=uuid4(),
            artifact_id=source.artifact_id,
            fingerprint="approved",
            source=source,
            additional=(),
            prior=None,
            review_messages=(),
            generation_messages=(),
        )
        session = AsyncMock()
        session.execute.return_value = [("REQ-001", source.content)]
        storage = MemoryArtifactStorage()
        provider = LifecycleProvider([])
        original = provider.generate
        seen = []

        async def interrupt(request):
            seen.append(request)
            if request.response_schema is ArtifactQualityReview:
                review = await original(request)
                review.output.coverage[0].candidate_quote = "Absent from the draft."
                return review
            raise ProviderUnavailableError("provider_timeout")

        async def propagate(_session, _handle, exc):
            raise exc

        service = generation.RequirementsGenerationService
        run = service.generate_test_cases if cases else service.generate_requirements
        args = (session, None, uuid4(), uuid4(), provider, storage, uuid4())
        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(generation, "approved_source_documents", return_value=None),
            patch.object(generation, "fail_provider", propagate),
            patch.object(
                generation,
                "generate_cases" if cases else "generate_stories",
                return_value=draft,
            ) as writer,
            patch(
                "core.v1.services.requirements.story_generation.simple_case_design",
                return_value=True,
            ),
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_DESIGN_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
            patch.object(provider, "generate", interrupt),
        ):
            for _ in range(2):
                with self.assertRaises(ProviderUnavailableError) as error:
                    await run(*args)
                self.assertEqual(error.exception.error_code, "provider_timeout")
            self.assertEqual(writer.await_count, 1)
            self.assertEqual(seen[0].thinking_level, "medium")
            self.assertEqual(
                [r.response_schema for r in seen],
                [ArtifactQualityReview, ReviewCoveragePatch, ReviewCoveragePatch],
            )
            checkpoint_key = next(
                key for key in storage.values if key.startswith("baseline-review/")
            )
            for change in ("legacy", "feedback", "edited"):
                with self.subTest(change=change):
                    saved = json.loads(storage.values[checkpoint_key])
                    if change == "legacy":
                        del saved["first_review_id"]
                    elif change == "feedback":
                        saved["feedback"] = ["Recheck the corrected title."]
                    else:
                        rows = saved["draft"]["cases" if cases else "requirements"]
                        rows[0]["title"] += " (edited)"
                    other = MemoryArtifactStorage()
                    other.values[checkpoint_key] = json.dumps(saved).encode()
                    seen.clear()
                    with self.assertRaises(ProviderUnavailableError) as error:
                        await run(*args[:5], other, args[-1])
                    self.assertEqual(error.exception.error_code, "provider_timeout")
                    self.assertEqual(seen[0].response_schema, ArtifactQualityReview)
                    self.assertEqual(seen[0].thinking_level, "high")
            self.assertEqual(writer.await_count, 1)

    def test_compact_case_ids_are_required_only_for_structured_source_rows(self):
        from core.v1.services.agents.runtime.quality_review import (
            QualityReviewError,
            check_source_inventory,
            source_need_inventory,
        )
        from core.v1.services.requirements.story_generation import StoryPlan

        source = self.numbered_request().sources[0]
        text = source.content.replace(
            "BR-02 Sign out.", "T02: Action: Sign out · Expected: Closed"
        )
        text = text.replace("A shared business rule.", "See T99 for reference.")
        sources = (replace(source, content=text),)
        self.assertEqual(explicit_context_ids(sources), {"BR-01", "T02"})
        inventory = source_need_inventory(sources)
        self.assertEqual(set(inventory), {"BR-01", "T02"})
        candidate = StoryPlan.model_construct(stories=[])
        with self.assertRaises(QualityReviewError):
            check_source_inventory(candidate, "BR-01 T020", inventory)
        check_source_inventory(candidate, "BR-01 T02", inventory)

    def test_context_checklist_includes_examples_without_expanding_review_waivers(self):
        request = self.numbered_request()
        source = request.sources[0]
        text = source.content.replace("BR-02 Sign out.", "TC-02 Sign out.").replace(
            "A shared business rule.", "See TC-99 for reference."
        )
        sources = (replace(source, content=text),)
        self.assertEqual(explicit_context_ids(sources), {"BR-01", "TC-02"})
        self.assertFalse(small_story_inventory(replace(request, sources=sources)))

    def test_only_exact_assumptions_from_the_closed_package_enable_overlap(self):
        source = self.closed_request().sources[0]
        text = source.content.replace(
            "**Supported:** A shared", "**Assumption:** A shared"
        )
        approved = (replace(source, content=text),)
        premises = ["A shared business rule."]
        self.assertTrue(unchanged_assumptions(approved, premises))
        self.assertFalse(unchanged_assumptions(approved, ["Different."]))
        self.assertFalse(unchanged_assumptions(approved, [*premises, "Unreviewed."]))
        opened = replace(
            source, content=text.replace("**Supported:**", "**Open item:**")
        )
        self.assertFalse(unchanged_assumptions((opened,), premises))
        self.assertFalse(unchanged_assumptions((source,), premises))

    async def test_settled_stories_overlap_review_within_the_same_limit(self):
        for allowed, width in ((True, 2), (True, 1), (False, 2)):
            with (
                self.subTest(allowed=allowed, width=width),
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width),
            ):
                await self._assert_writer_limit(allowed, width)

    async def test_cited_assumptions_overlap_under_the_same_limit(self):
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            await self._assert_writer_limit(True, 2, inherited=True)

    async def test_scoped_writer_starts_with_full_writers_only_on_fixed_inputs(self):
        request = self.closed_request()
        source = request.sources[0]
        content = source.content.replace(
            "- **Supported:** Sign out.", "\n## Release\n\n- **Supported:** Sign out."
        )
        baseline = AIMessage("user", "Draft the approved requirements.")
        note = AIMessage("user", "Consider a different release policy.")
        for extra, width, expected in (((), 8, 6), ((note,), 8, 5), ((), 2, 1)):
            provider = StoryProvider()
            original = provider.generate
            started = []
            during_review = []
            reviewed = asyncio.Event()

            async def generate(
                sent,
                original=original,
                started=started,
                during_review=during_review,
                reviewed=reviewed,
            ):
                if sent.response_schema is ArtifactQualityReview:
                    await asyncio.sleep(0)
                    during_review.extend(started)
                    reviewed.set()
                elif sent.response_schema is RequirementOutput:
                    started.append(sent.sources[0].content)
                    await asyncio.wait_for(reviewed.wait(), 2)
                result = await original(sent)
                if sent.response_schema is StoryPlan:
                    first = result.output.stories[0]
                    result.output.stories = [
                        first.model_copy(
                            update={
                                "requirement_id": f"REQ-{i:03d}",
                                "title": f"Capability {i}",
                                "context_sections": ["Release"]
                                if i == 6
                                else ["Business needs", "Release"],
                            }
                        )
                        for i in range(1, 7)
                    ]
                return result

            provider.generate = generate
            with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", width):
                result = await generate_stories(
                    provider,
                    replace(
                        request,
                        sources=(replace(source, content=content),),
                        messages=(baseline, *extra),
                    ),
                    baseline_review=True,
                    review_notes=extra,
                )
            self.assertEqual(len(during_review), expected)
            self.assertEqual(len(started), 6)
            self.assertNotIn("Register an account.", started[-1])
            self.assertEqual(
                [s.requirement_id for s in result.output.requirements],
                [f"REQ-{i:03d}" for i in range(1, 7)],
            )

    async def _assert_writer_limit(self, allowed, width, *, inherited=False):
        provider = StoryProvider()
        original = provider.generate
        request = self.closed_request()
        if inherited:
            source = request.sources[0]
            text = source.content.replace(
                "**Supported:** A shared", "**Assumption:** A shared"
            )
            request = replace(request, sources=(replace(source, content=text),))
        drafting = asyncio.Event()
        active = peak = 0
        reviewed = False

        async def generate(req):
            nonlocal active, peak, reviewed
            active += 1
            peak = max(active, peak)
            try:
                if req.response_schema is ArtifactQualityReview:
                    if width > 1 and allowed:
                        await drafting.wait()
                    reviewed = True
                elif req.response_schema is RequirementOutput:
                    if not drafting.is_set():
                        self.assertEqual(reviewed, width == 1 or not allowed)
                    drafting.set()
                    await asyncio.sleep(0)
                response = await original(req)
                if inherited and req.response_schema is StoryPlan:
                    response.output.assumptions = ["A shared business rule."]
                return response
            finally:
                active -= 1

        provider.generate = generate
        async with asyncio.timeout(2):
            result = await generate_stories(
                provider, request, allow_speculation=allowed
            )
        self.assertTrue(reviewed and drafting.is_set())
        self.assertEqual(peak, width)
        self.assertEqual(len(provider.requests), 4)
        self.assertEqual(result.input_token_count, 48)

    async def test_revised_plan_supersedes_only_writers_with_changed_inputs(self):
        for change, rejected in (
            ("outcome", None),
            ("title", None),
            ("outcome", "provider_invalid_response"),
            ("outcome", "provider_timeout"),
        ):
            with (
                self.subTest(field=change, rejected=rejected),
                patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3),
            ):
                await self._assert_revised_plan(change, rejected)

    async def _assert_revised_plan(self, change, rejected):
        provider = StoryProvider()
        original = provider.generate
        stalled = asyncio.Event()
        revised_started = asyncio.Event()
        drained = asyncio.Event()
        reviewed = []
        written = []

        async def generate(req):
            if req.response_schema is StoryPlanPatch:
                row = reviewed[0]["stories"][1]
                return _agent_result(
                    StoryPlanPatch(stories=[{**row, change: "Revised"}]), "d"
                )
            result = await original(req)
            if req.response_schema is ArtifactQualityReview:
                reviewed.append(json.loads(req.sources[-1].content))
                if len(reviewed) == 2:
                    self.assertTrue(
                        drained.is_set(), "Obsolete work must stop before rechecking."
                    )
                    await revised_started.wait()
                if len(reviewed) == 1:
                    await stalled.wait()
                    result.output.findings.append(
                        ReviewFinding(
                            location=f"/stories/1/{change}",
                            issue="Wrong boundary",
                            evidence="Context",
                            correction="Fix the boundary",
                            severity="material",
                            confidence="high",
                        )
                    )
            elif req.response_schema is RequirementOutput:
                key = result.output.requirement_id
                revised = "Revised" in req.messages[-1].text
                written.append((key, revised))
                if key == "REQ-002" and revised:
                    revised_started.set()
                if key == "REQ-002" and not revised:
                    stalled.set()
                    try:
                        if rejected:
                            raise ProviderUnavailableError(rejected)
                        await asyncio.Future()
                    finally:
                        drained.set()
                result.output.title = "New" if revised else "Original"
            return result

        provider.generate = generate
        async with asyncio.timeout(2):
            result = await generate_stories(provider, self.closed_request())
        self.assertTrue(drained.is_set())
        self.assertEqual(len(reviewed), 2)
        self.assertEqual(written.count(("REQ-002", True)), 1)
        # Only the title appears in the first writer's dependency index.
        self.assertEqual(written.count(("REQ-001", True)), int(change == "title"))
        self.assertEqual(
            [row.title for row in result.output.requirements],
            ["New" if change == "title" else "Original", "New"],
        )

    def _stories_with_decision(self, count=2):
        request = self.closed_request()
        answer = ("A-001", "When can contact start?", "After consent.")
        request = replace(
            request,
            messages=(AIMessage("user", answer[-1], decision_records=(answer,)),),
        )
        baseline = requirements_result(request.sources[0].artifact_id)
        for number in range(2, count + 1):
            item = baseline.output.requirements[0].model_copy(deep=True)
            item.requirement_id = f"REQ-{number:03d}"
            for row in item.acceptance_scenarios:
                row.scenario_id = row.scenario_id.replace(
                    "REQ-001", item.requirement_id
                )
            baseline.output.requirements.append(item)
        return request, baseline

    async def test_writer_assignment_points_to_its_complete_formal_rules_in_place(self):
        from core.v1.services.requirements.story_scope import package_decisions

        request, baseline = self._stories_with_decision()
        grant, queue = str(uuid4()), str(uuid4())
        rules = [
            "Permission · Manager · Cancel work · Own workspace",
            "Permission · Reviewer · Cancel work · Assigned records only",
            "In manual mode keep the next request pending in receipt order.",
        ]
        text = (
            "# Context Package\n\n## Controls\n\n"
            f"- **Supported:** {rules[0]} [source 1]\n"
            f"- **Supported:** {rules[1]} [source 1]\n"
            f"- **Supported:** {rules[2]} [Conversation answer | {queue}]\n\n"
            "## Source register\n\n"
            f"- Formal answer: [source 1] [Conversation answer | {grant}]\n"
            f"- Formal answer: [Conversation answer | {queue}]"
        )
        source = replace(request.sources[0], content=text)
        request = replace(
            request, sources=(source,), messages=package_decisions(source)
        )
        provider = LifecycleProvider([baseline])
        generate = provider.generate
        assignments, sources = {}, {}

        async def track(sent):
            result = await generate(sent)
            if sent.response_schema is StoryPlan:
                first, second = result.output.stories
                first.answer_ids = [grant]
                second.answer_ids = [queue]
            if sent.response_schema is RequirementOutput:
                assignments[result.output.requirement_id] = sent.messages[-1].text
                sources[result.output.requirement_id] = sent.sources[0].content
            return result

        provider.generate = track
        await generate_stories(provider, request)
        self.assertIn('"[source 1]"', assignments["REQ-001"])
        self.assertNotIn('"[source 1]"', assignments["REQ-002"])
        self.assertIn(f'"[Conversation answer | {queue}]"', assignments["REQ-002"])
        for rule, story_id in zip(
            rules, ("REQ-001", "REQ-001", "REQ-002"), strict=True
        ):
            self.assertEqual(sources[story_id].count(rule), 1)
            self.assertNotIn(rule, assignments[story_id])

    async def test_waiting_drafts_share_the_budget_with_reviews_after_plan_approval(
        self,
    ):
        request, baseline = self._stories_with_decision(4)
        provider = LifecycleProvider([baseline])
        original = provider.generate
        drafted = []
        active = peak = 0

        async def generate(req):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            try:
                result = await original(req)
                if req.response_schema is RequirementOutput:
                    drafted.append(result.output.requirement_id)
                    await asyncio.sleep(0)
                elif (
                    req.response_schema is ArtifactQualityReview
                    and "requirements" in json.loads(req.sources[-1].content)
                ):
                    self.assertEqual(len(drafted), 4)
                return result
            finally:
                active -= 1

        provider.generate = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2):
            result = await generate_stories(provider, request, allow_speculation=False)
        self.assertEqual(peak, 2)
        self.assertEqual(
            [row.requirement_id for row in result.output.requirements], drafted
        )

    async def test_only_clear_unbound_answer_ids_when_no_answers_were_supplied(self):
        request = replace(self.request(), response_schema=StoryPlan)
        plan = (await StoryProvider().generate(request)).output
        plan.stories[0].unresolved_decisions = ["Which role approves?"]
        expected = plan.model_copy(deep=True)
        plan.stories[0].answer_ids = ["REQ-001", "ANS1"]
        with self.assertLogs(
            "core.v1.services.requirements.story_generation", "WARNING"
        ):
            _validate_plan(plan, decisions={}, closed_context=False)
        self.assertEqual(plan, expected)

        plan.stories[0].answer_ids = ["REQ-001"]
        with self.assertRaises(ProviderUnavailableError):
            _validate_plan(
                plan, decisions={"saved": ("Who?", "Owner")}, closed_context=False
            )

    async def test_open_decisions_do_not_expose_temporary_answer_keys(self):
        request = replace(self.request(), response_schema=StoryPlan)
        plan = (await StoryProvider().generate(request)).output
        answer = str(uuid4())
        plan.stories[0].answer_ids = ["ANS1"]
        question = "Keep the deadline from ANS1, TD-03 and AC-01 for TASK-ANS1?"
        plan.open_questions = [question]
        plan.stories[0].unresolved_decisions = [question]
        _validate_plan(
            plan,
            decisions={answer: ("When?", "Future deadline.")},
            answer_keys={"ANS1": answer},
            closed_context=False,
        )
        expected = [f"Keep the deadline from {answer}, TD-03 and AC-01 for TASK-ANS1?"]
        self.assertEqual(plan.open_questions, expected)
        self.assertEqual(plan.stories[0].unresolved_decisions, expected)

    async def test_short_keys_expand_before_review_and_reject_unknown_or_mixed_ids(
        self,
    ):
        request, draft = self._stories_with_decision()
        one, two = str(uuid4()), str(uuid4())
        records = ((one, "When?", "After approval"), (two, "Who?", "Managers"))
        message = AIMessage("user", json.dumps(records), decision_records=records)
        request = replace(request, messages=(message,))
        provider = LifecycleProvider([draft] * 3)
        original = provider.generate
        plans, checks, written = [], [], []

        async def generate(sent):
            # The fixture reads the planned story from the last user message.
            fixture = sent
            if sent.response_schema is RequirementOutput and sent.recovery:
                fixture = replace(sent, messages=sent.messages[:-1])
            result = await original(fixture)
            if sent.response_schema is StoryPlan:
                plans.append(sent)
                first, second = result.output.stories
                first.answer_ids = [["ANS9"], ["ANS1", one], ["ANS1"]][len(plans) - 1]
                second.answer_ids = ["ANS2"]
            elif sent.response_schema is RequirementOutput:
                item = result.output.model_copy(deep=True)
                if item.requirement_id == "REQ-001":
                    written.append(sent)
                    item.source_references = [["CTX9"], ["CTX", str(uuid4())], ["CTX"]][
                        len(written) - 1
                    ]
                result = replace(result, output=item)
            elif sent.response_schema is ArtifactQualityReview:
                self.assertNotIn("ANS1", str(sent.messages))
                self.assertNotIn('["CTX"]', str(sent.messages))
                checks.append(json.loads(sent.sources[-1].content))
            return result

        provider.generate = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            result = await generate_stories(provider, request, allow_speculation=False)
        self.assertEqual((len(plans), len(written), len(checks)), (3, 3, 3))
        self.assertIn(
            json.dumps({"ANS1": one, "ANS2": two}), plans[0].messages[-1].text
        )
        self.assertEqual(
            [row["answer_ids"] for row in checks[0]["stories"]], [[one], [two]]
        )
        expected = [str(request.sources[0].artifact_id)]
        for check in checks[1:]:
            self.assertEqual(check["requirements"][0]["source_references"], expected)
        self.assertIn('["CTX"]', written[0].system_instruction)
        self.assertEqual(written[0].messages[0].decision_records, records[:1])
        self.assertEqual(result.output.requirements[0].source_references, expected)

    async def test_combined_review_keeps_full_evidence_and_invalidates_edited_drafts(
        self,
    ):
        from core.v1.services.requirements.story_scope import package_decisions

        request, draft = self._stories_with_decision()
        source = self.numbered_request().sources[0]
        answer = uuid4()
        source = replace(
            source,
            artifact_id=request.sources[0].artifact_id,
            content=source.content.replace(
                "A shared business rule.",
                f"After consent. [Conversation answer | {answer}]",
            )
            + f"\n- Formal answer: [Conversation answer | {answer}]",
        )
        for number, row in enumerate(draft.output.requirements, 1):
            row.implementation_details[0].detail = f"BR-{number:02d} Consent required"
        draft.output.requirements[0].acceptance_scenarios[0].scenario_type = "consent"
        evidence = SimpleNamespace(
            system_version_id=uuid4(),
            artifact_id=source.artifact_id,
            fingerprint="approved",
            source=source,
            additional=(),
            prior=None,
            review_messages=(),
            generation_messages=request.messages,
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = ProviderUnavailableError("provider_timeout")
        args = (AsyncMock(), None, uuid4(), uuid4(), provider, storage, uuid4())

        async def propagate(_session, _handle, exc):
            raise exc

        async def interrupt():
            with self.assertRaises(ProviderUnavailableError) as exc:
                await generation.RequirementsGenerationService.generate_requirements(
                    *args
                )
            self.assertEqual(exc.exception.error_code, "provider_timeout")
            return provider.generate.call_args.args[0]

        with (
            patch.object(
                generation.ArtifactEvidenceService, "load", return_value=evidence
            ),
            patch.object(generation.ExecutionService, "start"),
            patch.object(generation, "fail_provider", propagate),
            patch.object(generation, "generate_stories", return_value=draft) as writer,
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            review = await interrupt()
            self.assertEqual(await interrupt(), review)
            self.assertEqual(review.thinking_level, "high")
            self.assertEqual(
                [s.category for s in review.sources],
                ["context_package", "candidate_for_review"],
            )
            self.assertEqual(
                json.loads(review.sources[-1].content),
                draft.output.model_dump(mode="json"),
            )
            self.assertIn(package_decisions(source)[0], review.messages)
            self.assertNotIn(request.messages[0], review.messages)
            self.assertIn("permissions", review.system_instruction)
            self.assertIn("dependencies", review.system_instruction)
            self.assertNotIn(
                "Requirement Story Lead Agent", "".join(m.text for m in review.messages)
            )
            for key in ("BR-01", "BR-02", str(answer)):
                self.assertIn(key, review.messages[-1].text)
            key = next(k for k in storage.values if k.startswith("baseline-review/"))
            saved = json.loads(storage.values[key])
            saved["draft"]["requirements"][1]["title"] = "Different policy"
            storage.values[key] = json.dumps(saved).encode()
            changed = await interrupt()
            self.assertIn("candidate_contract", {s.category for s in changed.sources})
            self.assertEqual(writer.await_count, 1)

    async def test_combined_review_blocks_permission_conflicts_and_changed_contracts(
        self,
    ):
        request, draft = self._stories_with_decision()
        story = draft.output.requirements[1]
        story.implementation_details[0].detail = "Allow contact without consent."
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="A-001 After consent.",
                    candidate_location="/requirements/1/implementation_details/0/detail",
                    status="conflict",
                    explanation="The second story bypasses consent.",
                )
            ],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-002",
                    location="/requirements/1/implementation_details/0/detail",
                    issue="Contact allowed before consent",
                    evidence="A-001 After consent.",
                    severity="material",
                    confidence="high",
                    correction="Require consent before contact.",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(review, "conflict")
        storage = MemoryArtifactStorage()
        for contract in (
            "Require consent",
            "Require consent",
            "Require consent for every contact",
        ):
            original = replace(request, system_instruction=contract)
            route = generation._initial_review(
                original,
                provider,
                draft.output,
                None,
                first=True,
                feedback=False,
                resumed=None,
            )
            with self.assertRaises(QualityReviewError) as rejected:
                await review_artifact(
                    provider,
                    generation.story_review_request(original),
                    draft.output,
                    review_instruction=route.story_instruction,
                    include_generation_contract=route.include_contract,
                    require_candidate_quotes=True,
                    required_coverage_ids={"A-001"},
                    storage=storage,
                )
            self.assertIn("REQ-002", rejected.exception.item_reviews)
        self.assertEqual(provider.generate.await_count, 2)

    async def test_constrained_project_still_reviews_assigned_answers(self):
        request, baseline = self._stories_with_decision()
        provider = LifecycleProvider([baseline])
        original = provider.generate
        reviews = []

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                candidate = json.loads(req.sources[-1].content)
                reviews.append(candidate)
                if "requirements" in candidate:
                    self.assertNotIn(
                        "candidate_contract", {s.category for s in req.sources}
                    )
                    self.assertIn("A-001", req.messages[-1].text)
                    self.assertIn("Check this story alone", req.system_instruction)
                    self.assertNotIn(
                        "every distinct required capability", req.system_instruction
                    )
            return await original(req)

        provider.generate = generate
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            await generate_stories(provider, request, allow_speculation=False)
        self.assertIn("stories", reviews[0])
        self.assertCountEqual(
            [r["requirements"][0]["requirement_id"] for r in reviews[1:]],
            ["REQ-001", "REQ-002"],
        )

    async def test_failed_review_drains_writers_before_returning(self):
        provider = StoryProvider()
        original = provider.generate
        started = asyncio.Event()
        drained = asyncio.Event()

        async def generate(req):
            if req.response_schema is ArtifactQualityReview:
                await started.wait()
                raise ProviderUnavailableError("provider_timeout")
            if req.response_schema is RequirementOutput:
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    drained.set()
            return await original(req)

        provider.generate = generate
        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
            self.assertRaises(ProviderUnavailableError),
        ):
            async with asyncio.timeout(2):
                await generate_stories(provider, self.closed_request())
        self.assertTrue(drained.is_set())

    async def test_only_unrelated_writer_may_overlap_an_unresolved_plan(self):
        from core.v1.services.requirements.story_generation import (
            _unrelated_to_open_decisions,
        )

        plan = (
            await StoryProvider().generate(
                replace(self.request(), response_schema=StoryPlan)
            )
        ).output
        for row, section in zip(plan.stories, ("Release", "Reporting"), strict=True):
            row.context_sections = [section]
            row.related_story_ids = []
        plan.open_questions = ["Who can release?"]
        plan.stories[0].unresolved_decisions = list(plan.open_questions)
        self.assertEqual(_unrelated_to_open_decisions(plan), {"REQ-002"})
        plan.stories[0].related_story_ids = ["REQ-002"]
        self.assertEqual(_unrelated_to_open_decisions(plan), set())
        plan.stories[0].related_story_ids = []
        plan.open_questions.append("Which market?")
        self.assertEqual(_unrelated_to_open_decisions(plan), set())

    async def test_plan_trial_compares_same_stories_and_retains_ambiguous_review(self):
        request = self.closed_request()
        source = request.sources[0]
        content = source.content.replace(
            "- **Supported:** Sign out.", "\n## Release\n\n- **Supported:** Sign out."
        )
        request = replace(request, sources=(replace(source, content=content),))
        plans = []
        for enable, ambiguous, expected in (
            (False, False, 1),
            (True, False, 0),
            (True, True, 1),
        ):
            provider = StoryProvider()
            original = provider.generate

            async def generate(sent, original=original, ambiguous=ambiguous):
                with patch(f"{__name__}.uuid4", return_value=source.artifact_id):
                    result = await original(sent)
                if sent.response_schema is StoryPlan:
                    for story, name in zip(
                        result.output.stories,
                        ["Business needs", "Release"],
                        strict=True,
                    ):
                        story.context_sections = [name]
                        story.related_story_ids = [] if not ambiguous else None
                        story.source_references = [str(source.artifact_id)]
                return result

            provider.generate = generate
            with patch.object(
                gemini_config, "GEMINI_CONSOLIDATE_PROVEN_REVIEWS", enable
            ):
                result = await generate_stories(
                    provider, request, baseline_review=True, dual_review=True
                )
            calls = sum(
                r.response_schema is ArtifactQualityReview for r in provider.requests
            )
            self.assertEqual(calls, expected)
            plans.append(result.output.model_dump())
        self.assertEqual(plans[0], plans[1])

    async def test_small_inventory_skips_only_a_verified_plan_review(self):
        request = replace(
            self.numbered_request(),
            thinking_level=gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
        )
        for outcome, skip in (
            ("BR-02 End the session", True),
            ("BR-02", False),
            ("BR-01 Register again", False),
            ("BR-02 End the session BR-03", False),
        ):
            with self.subTest(outcome=outcome):
                provider = StoryProvider()
                original = provider.generate

                async def respond(sent, original=original, outcome=outcome):
                    result = await original(sent)
                    if sent.response_schema is StoryPlan:
                        result.output.stories[0].outcome = "BR-01 Create an account"
                        result.output.stories[1].outcome = outcome
                    return result

                provider.generate = respond
                with patch(
                    "core.v1.services.requirements.story_generation.review_artifact",
                    return_value=_agent_result(
                        ArtifactQualityReview(
                            coverage=[
                                dict(
                                    evidence="scope",
                                    candidate_location="stories",
                                    status="covered",
                                    explanation="All covered",
                                )
                            ],
                            decision_checks=[],
                            findings=[],
                        ),
                        "review",
                    ),
                ) as review:
                    result = await generate_stories(provider, request)
                self.assertEqual(review.await_count, int(not skip))
                if not skip:
                    self.assertEqual(review.call_args.args[1].sources, request.sources)
                self.assertEqual(len(result.output.requirements), 2)
                self.assertEqual(
                    provider.requests[0].thinking_level,
                    gemini_config.GEMINI_DESIGN_THINKING_LEVEL,
                )
                for sent in provider.requests:
                    self.assertIn("shared business rule", sent.sources[0].content)
                    self.assertEqual(sent.sources[0].content.count("brief.docx"), 1)
                self.assertEqual(request.sources[0].content.count("brief.docx"), 4)

    def test_high_review_for_unresolved_complex_or_untraced_stories(self):
        request = self.numbered_request()
        source = request.sources[0]
        self.assertEqual(small_story_inventory(request), {"BR-01", "BR-02"})
        for addition in (
            "\n- **Open item:** Approval needed",
            "\n- Source: [other]",
            "\n- **Supported:** BR-01 Another rule",
            "\n- **Supported:** RULE-99 Another rule",
            "x" * 16001,
        ):
            altered = replace(source, content=source.content + addition)
            self.assertFalse(
                small_story_inventory(replace(request, sources=(altered,)))
            )
        self.assertFalse(small_story_inventory(replace(request, recovery=True)))
        self.assertFalse(covers_inventory({"BR-01"}, ["BR-01"]))
        candidate = requirements_result(source.artifact_id).output
        item = candidate.requirements[0]
        item.acceptance_scenarios = [item.acceptance_scenarios[0]]
        item.acceptance_scenarios[0].scenario_type = "positive"
        candidate.open_questions = []
        self.assertFalse(simple_baseline(request, candidate))
        item.description = "BR-01 Register an account and BR-02 sign out"
        self.assertTrue(simple_baseline(request, candidate))
        item.acceptance_scenarios[0].scenario_type = "recovery"
        self.assertFalse(simple_baseline(request, candidate))

    async def test_closed_context_uses_draft_reasoning_but_retains_scope_review(self):
        base = self.closed_request()
        source = base.sources[0]
        text = source.content
        for suffix, retry, expected in (
            ("", False, "medium"),
            ("", True, "high"),
            ("\n- **Open item:** Which routes are excluded?", False, "high"),
        ):
            with (
                self.subTest(suffix=suffix, retry=retry),
                patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
                patch.object(gemini_config, "GEMINI_COMPLEX_THINKING_LEVEL", "high"),
                patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
            ):
                provider = StoryProvider()
                progress = []
                request = replace(
                    base,
                    recovery=retry,
                    sources=(replace(source, content=text + suffix),),
                )
                await generate_stories(provider, request, progress.append)
                draft, audit = provider.requests[:2]
                self.assertEqual(draft.thinking_level, expected)
                writers = [
                    call.thinking_level
                    for call in provider.requests
                    if call.response_schema is RequirementOutput
                ]
                self.assertEqual(writers, [expected, expected])
                self.assertIs(audit.response_schema, ArtifactQualityReview)
                self.assertEqual(audit.thinking_level, "high")
                self.assertEqual(audit.sources[0].artifact_id, source.artifact_id)
                self.assertIn("A shared business rule.", audit.sources[0].content)
                self.assertEqual(progress[1]["step"], "drafting_stories")
                self.assertEqual(progress[1]["message"], "Drafting 2 user stories")

    async def test_every_planned_story_is_expanded(self):
        provider = StoryProvider()
        result = await generate_stories(provider, self.request())
        self.assertEqual(
            [story.requirement_id for story in result.output.requirements],
            ["REQ-001", "REQ-002"],
        )
        self.assertEqual(len(provider.requests), 4)
        self.assertEqual(result.input_token_count, 48)

    async def test_reviewed_priority_is_shared_across_parallel_story_writers(self):
        provider = StoryProvider()
        generate = provider.generate

        async def conflicting_writers(request):
            result = await generate(request)
            if request.response_schema is StoryPlan:
                result.output.stories[1].priority = "should"
                result.output.stories[1].priority_recommendation = None
            if request.response_schema is RequirementOutput:
                result.output.priority = "must"
            return result

        provider.generate = conflicting_writers
        result = await generate_stories(provider, self.request())
        self.assertEqual(
            [story.priority for story in result.output.requirements],
            ["must", "should"],
        )
        self.assertEqual(
            [s.priority_recommendation for s in result.output.requirements],
            ["Enables the main workflow.", None],
        )
        self.assertEqual(len(provider.requests), 4)

    async def test_story_planning_replaces_a_repeated_question_with_the_remaining_gap(
        self,
    ):
        provider = StoryProvider()
        original = provider.generate
        asked = []
        question = "Which market is in scope?"
        follow_up = "Which Japanese regions are in scope?"

        async def generate(request):
            result = await original(request)
            if request.response_schema in (StoryPlan, StoryPlanPatch):
                asked.append(request)
                result.output.open_questions = [
                    question if len(asked) == 1 else follow_up
                ]
            return result

        provider.generate = generate
        request = replace(
            self.request(),
            messages=(AIMessage("user", "The owner selected Japan.", (question,)),),
        )
        result = await generate_stories(provider, request)
        self.assertEqual(result.output.open_questions, [follow_up])
        self.assertEqual(len(asked), 2)
        self.assertIn("ask for that detail only", asked[1].messages[-1].text)

    async def test_malformed_plan_retries_before_scope_review(self):
        class MalformedPlan(StoryProvider):
            async def generate(self, request):
                if not self.requests:
                    self.requests.append(request)
                    error = ProviderUnavailableError("provider_invalid_response")
                    error.detail = "requirement_id must use REQ identifiers"
                    raise error
                return await super().generate(request)

        provider = MalformedPlan()
        result = await generate_stories(provider, self.request())
        self.assertEqual(len(result.output.requirements), 2)
        self.assertEqual(
            [r.response_schema for r in provider.requests[:3]],
            [StoryPlan, StoryPlan, ArtifactQualityReview],
        )
        self.assertIn("REQ identifiers", provider.requests[1].messages[-1].text)

    async def test_inventory_review_repairs_routine_design_questions_before_expansion(
        self,
    ):
        policy = "Which business time zone determines the due date?"
        design = "What exact responsive breakpoints should be used?"
        context = AISource(
            uuid4(),
            "Context Package",
            "context_package",
            "text/markdown",
            f"- **Open item:** {policy}",
        )
        provider = StoryProvider()
        original = provider.generate

        async def generate(request):
            result = await original(request)
            if request.response_schema in (StoryPlan, StoryPlanPatch):
                result.output.open_questions = (
                    [policy, design] if len(provider.requests) == 1 else [policy]
                )
            elif request.response_schema is ArtifactQualityReview:
                self.assertIn(
                    "routine engineering and design choices", request.system_instruction
                )
                candidate = json.loads(request.sources[-1].content)
                if design in candidate["open_questions"]:
                    result.output.findings.append(
                        ReviewFinding(
                            location="/open_questions/1",
                            issue="The plan asks for exact responsive breakpoints.",
                            evidence=design,
                            correction="Remove this routine design question.",
                            severity="material",
                            confidence="high",
                        )
                    )
            return result

        provider.generate = generate
        result = await generate_stories(
            provider, replace(self.request(), sources=(context,))
        )
        self.assertEqual(result.output.open_questions, [policy])
        self.assertEqual(
            [request.response_schema for request in provider.requests],
            [
                StoryPlan,
                ArtifactQualityReview,
                StoryPlanPatch,
                ArtifactQualityReview,
                RequirementOutput,
                RequirementOutput,
            ],
        )
        self.assertIn(
            "Remove this routine design question.",
            provider.requests[2].messages[-1].text,
        )

    async def test_closed_context_repairs_new_decisions_even_when_review_passes(self):
        context = AISource(
            uuid4(),
            "Context Package",
            "context_package",
            "text/markdown",
            "- **Supported:** Tasks are ordered high to low by priority.",
        )
        provider = StoryProvider()
        original = provider.generate
        drafted_plan = False
        drafted_first_story = False

        async def generate(request):
            nonlocal drafted_plan, drafted_first_story
            result = await original(request)
            if request.response_schema is StoryPlan and not drafted_plan:
                drafted_plan = True
                result.output.open_questions = [
                    "How should equal priorities be sorted?"
                ]
                result.output.stories[0].unresolved_decisions = ["Tie-breaking order"]
            if (
                request.response_schema is RequirementOutput
                and result.output.requirement_id == "REQ-001"
                and not drafted_first_story
            ):
                drafted_first_story = True
                result.output.implementation_details[0].status = "decision_required"
                result.output.acceptance_scenarios[
                    0
                ].coverage_status = "decision_required"
            return result

        provider.generate = generate
        request = replace(self.request(), sources=(context,))
        result = await generate_stories(provider, request)

        self.assertEqual(result.output.open_questions, [])
        story = result.output.requirements[0]
        self.assertEqual(story.implementation_details[0].status, "specified")
        self.assertEqual(story.acceptance_scenarios[0].coverage_status, "specified")
        schemas = [call.response_schema for call in provider.requests]
        self.assertEqual(schemas[:3], [StoryPlan, StoryPlan, ArtifactQualityReview])
        story_requests = [
            item
            for item in provider.requests
            if item.response_schema is RequirementOutput
        ]
        self.assertEqual(len(story_requests), 3)
        retries = [
            item
            for item in story_requests
            if "no open owner decisions" in item.messages[-1].text
        ]
        self.assertEqual(len(retries), 1)
        self.assertIn('"requirement_id":"REQ-001"', retries[0].messages[-2].text)

    async def test_closed_context_patch_preserves_the_fix_without_new_decisions(self):
        context = AISource(
            uuid4(),
            "Context Package",
            "context_package",
            "text/markdown",
            "- **Supported:** Tasks are ordered high to low by priority.",
        )
        provider = StoryProvider()
        original = provider.generate
        reviews = []

        async def generate(request):
            result = await original(request)
            if request.response_schema is ArtifactQualityReview:
                reviews.append(json.loads(request.sources[-1].content))
                if len(reviews) == 1:
                    result.output.findings.append(
                        ReviewFinding(
                            location="/stories/1/outcome",
                            issue="Priority order is missing.",
                            evidence="Tasks are ordered high to low by priority.",
                            correction="Include the priority order.",
                            severity="material",
                            confidence="high",
                        )
                    )
            elif request.response_schema is StoryPlanPatch:
                result.output.stories.append(
                    PlannedStory.model_validate(
                        {
                            **reviews[0]["stories"][1],
                            "outcome": "Tasks are ordered high to low by priority.",
                            "unresolved_decisions": ["How should ties be broken?"],
                        }
                    )
                )
                result.output.open_questions = ["How should ties be broken?"]
            return result

        provider.generate = generate
        result = await generate_stories(
            provider, replace(self.request(), sources=(context,))
        )
        self.assertEqual(len(reviews), 2)
        self.assertEqual(reviews[1]["stories"][0], reviews[0]["stories"][0])
        self.assertEqual(
            reviews[1]["stories"][1]["outcome"],
            "Tasks are ordered high to low by priority.",
        )
        self.assertFalse(reviews[1]["stories"][1].get("unresolved_decisions"))
        self.assertEqual(reviews[1]["open_questions"], [])
        self.assertEqual(result.output.open_questions, [])
        self.assertEqual(
            [call.response_schema for call in provider.requests[:4]],
            [StoryPlan, ArtifactQualityReview, StoryPlanPatch, ArtifactQualityReview],
        )

    async def test_invalid_shared_decisions_dropped_without_retrying_story_plan(self):
        from core.v1.services.requirements.story_handoffs import SharedDecision

        context = AISource(
            uuid4(),
            "Context Package",
            "context_package",
            "text/markdown",
            "- **Supported:** Tasks are referenced in prose without worksheet columns.",
        )
        provider = StoryProvider()
        original = provider.generate
        plan_calls = []

        async def generate(request):
            result = await original(request)
            if request.response_schema is StoryPlan:
                plan_calls.append(request)
                result.output.stories[0].shared_decisions = [
                    SharedDecision(
                        readers=["REQ-002"],
                        rule_ids=[1],
                        example_ids=["JP-001"],
                    )
                ]
            return result

        provider.generate = generate
        await generate_stories(provider, replace(self.request(), sources=(context,)))
        self.assertEqual(len(plan_calls), 1)
        joined = "\n".join(msg.text for msg in plan_calls[0].messages)
        self.assertIn("no approved worksheet example rows", joined)
        self.assertIn('no "- **Open item:**" entries', joined)
        review = next(
            call
            for call in provider.requests
            if call.response_schema is ArtifactQualityReview
        )
        reviewed_plan = json.loads(review.sources[-1].content)
        self.assertFalse(reviewed_plan["stories"][0].get("shared_decisions"))

    async def test_closed_context_clears_persistent_open_items_after_one_repair_pass(
        self,
    ):
        context = AISource(
            uuid4(),
            "Context Package",
            "context_package",
            "text/markdown",
            "- **Supported:** Proceed pending confirmation from the data owner.",
        )
        provider = StoryProvider()
        original = provider.generate
        plan_calls = 0

        async def generate(request):
            nonlocal plan_calls
            result = await original(request)
            if request.response_schema is StoryPlan:
                plan_calls += 1
                result.output.open_questions = ["Confirm with data owner?"]
                result.output.stories[0].unresolved_decisions = ["Data owner sign-off"]
            return result

        provider.generate = generate
        result = await generate_stories(
            provider, replace(self.request(), sources=(context,))
        )
        self.assertEqual(plan_calls, 2)
        self.assertEqual(result.output.open_questions, [])
        self.assertEqual(
            [call.response_schema for call in provider.requests[:3]],
            [StoryPlan, StoryPlan, ArtifactQualityReview],
        )

    async def test_missing_reference_capability_is_repaired_before_story_expansion(
        self,
    ):
        class ScopeProvider(StoryProvider):
            def __init__(self, always_missing=False):
                super().__init__()
                self.reviews = 0
                self.always_missing = always_missing

            async def generate(self, request):
                if request.response_schema is ArtifactQualityReview:
                    if "shortest contiguous phrase" not in request.system_instruction:
                        raise AssertionError(
                            "Story review must ask for a short exact quote"
                        )
                    self.requests.append(request)
                    self.reviews += 1
                    return _agent_result(
                        ArtifactQualityReview(
                            coverage=[
                                dict(
                                    evidence="Required durable scheduled workflows",
                                    candidate_location="stories",
                                    status="missing"
                                    if self.always_missing or self.reviews == 1
                                    else "covered",
                                    candidate_quote=json.loads(
                                        request.sources[-1].content
                                    )["stories"][0]["title"],
                                    explanation=(
                                        "Durable scheduled workflows need "
                                        "an owning story"
                                    ),
                                )
                            ],
                            decision_checks=[],
                            findings=[],
                        ),
                        "q",
                    )
                if request.response_schema is RequirementOutput:
                    self.assert_scope_reviewed()
                result = await super().generate(request)
                if request.response_schema is StoryPlanPatch:
                    result.output.stories.append(
                        PlannedStory(
                            priority="must",
                            priority_recommendation="Enables the main workflow.",
                            requirement_id=f"REQ-{self.reviews + 2:03d}",
                            title="Durable workflow scheduling",
                            outcome="Scheduled work survives restart and resumes once",
                            source_references=["context.md"],
                            unresolved_decisions=[],
                        )
                    )
                return result

            def assert_scope_reviewed(self):
                if self.reviews < 2 or self.always_missing:
                    raise AssertionError("Incomplete scope reached story expansion")

        provider = ScopeProvider()
        result = await generate_stories(provider, self.request())
        self.assertEqual(
            [r.requirement_id for r in result.output.requirements],
            ["REQ-001", "REQ-002", "REQ-003"],
        )
        self.assertEqual(
            [r.response_schema for r in provider.requests[:4]],
            [StoryPlan, ArtifactQualityReview, StoryPlanPatch, ArtifactQualityReview],
        )
        self.assertIn(
            "Durable scheduled workflows", provider.requests[2].messages[-1].text
        )
        self.assertTrue(
            any(
                "Durable scheduled workflows" in message.text
                for message in provider.requests[3].messages
            )
        )
        rejected = ScopeProvider(always_missing=True)
        with self.assertRaises(QualityReviewError):
            await generate_stories(rejected, self.request())
        self.assertEqual(rejected.reviews, 3)
        self.assertFalse(
            any(r.response_schema is RequirementOutput for r in rejected.requests)
        )

    async def test_wrong_story_identity_cannot_enter_baseline(self):
        with self.assertRaises(ProviderUnavailableError):
            await generate_stories(StoryProvider(wrong_id=True), self.request())

    async def test_dependency_patch_rejects_invalid_links_and_scope_escape(self):
        prior = await generate_stories(StoryProvider(), self.request())
        baseline = prior.output
        baseline.requirements[1].dependencies = ["REQ-001"]
        original = baseline.model_dump_json()
        for key, targets, repetitions in (
            ("REQ-001", ["REQ-002"], 1),
            ("REQ-001", ["REQ-999"], 1),
            ("REQ-001", [], 2),
            ("REQ-002", [], 1),
        ):
            with self.subTest(key=key, targets=targets, count=repetitions):
                row = {"requirement_id": key, "prerequisites": targets}
                update = DependencyPatch.model_validate(
                    {"updates": [row] * repetitions}
                )
                with self.assertRaises(ProviderUnavailableError):
                    update.apply_to(baseline, {"REQ-001"})
                self.assertEqual(original, baseline.model_dump_json())

    async def test_cycle_repair_edits_links_together_and_keeps_the_stories(self):
        prior = await generate_stories(StoryProvider(), self.request())
        prior = replace(prior, rule_owners=((5, "REQ-001"), (6, "REQ-002")))
        a, b = prior.output.requirements
        a.dependencies = ["REQ-002", "Identity provider"]
        b.dependencies = ["REQ-001"]
        snapshot = prior.output.model_dump_json()
        with self.assertRaises(QualityReviewError) as failure:
            require_acyclic_story_dependencies([a, b])
        calls = []

        async def respond(request):
            calls.append(request)
            self.assertEqual(request.response_schema.__name__, "DependencyPatch")
            return _agent_result(
                request.response_schema.model_validate(
                    {"updates": [{"requirement_id": "REQ-001", "prerequisites": []}]}
                ),
                "repair",
            )

        provider = AsyncMock()
        provider.generate.side_effect = respond
        fixed = await repair_baseline(
            provider, self.request(), prior, failure.exception.item_reviews
        )
        self.assertEqual(len(calls), 1)
        self.assertEqual(prior.output.model_dump_json(), snapshot)
        self.assertEqual(
            fixed.output.requirements,
            [a.model_copy(update={"dependencies": ["Identity provider"]}), b],
        )
        require_acyclic_story_dependencies(fixed.output.requirements)
        self.assertEqual(fixed.rule_owners, prior.rule_owners)

    async def test_invalid_prerequisites_exhaust_retries_without_a_checkpoint(self):
        prior = await generate_stories(StoryProvider(), self.request())
        prior.output.requirements[0].dependencies = ["REQ-999"]
        with self.assertRaises(StoryDependencyError) as failure:
            require_acyclic_story_dependencies(prior.output.requirements)
        self.assertEqual(failure.exception.invalid_rows, {"REQ-001"})
        self.assertIn("missing or repeated", failure.exception.message)

        provider = AsyncMock()
        patch = DependencyPatch(
            updates=[{"requirement_id": "REQ-001", "prerequisites": ["REQ-999"]}]
        )
        provider.generate.return_value = _agent_result(patch, "repair")
        storage = MemoryArtifactStorage()
        with self.assertRaises(StoryDependencyError):
            await repair_baseline(
                provider,
                self.request(),
                prior,
                failure.exception.item_reviews,
                storage=storage,
                checkpoint_scope="same-run",
            )
        self.assertEqual(provider.generate.await_count, 3)
        self.assertFalse(storage.values)

    async def test_cycle_repair_keeps_progress_and_replays_the_complete_patch(self):
        prior = await generate_stories(StoryProvider(), self.request())
        a, b = prior.output.requirements
        a.dependencies = ["REQ-002", "Identity provider"]
        b.dependencies = ["REQ-001"]
        for key, target in [
            ("REQ-003", "REQ-004"),
            ("REQ-004", "REQ-003"),
            ("REQ-005", "REQ-003"),
        ]:
            prior.output.requirements.append(
                a.model_copy(update={"requirement_id": key, "dependencies": [target]})
            )
        with self.assertRaises(StoryDependencyError) as failure:
            require_acyclic_story_dependencies(prior.output.requirements)
        self.assertEqual(failure.exception.invalid_rows, set())
        self.assertIn("loop", failure.exception.message)

        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                DependencyPatch(
                    updates=[{"requirement_id": key, "prerequisites": links}]
                ),
                "repair",
            )
            for key, links in [
                ("REQ-001", []),
                ("REQ-003", ["REQ-005"]),  # Introduces a loop through a settled story.
                ("REQ-003", []),
            ]
        ]
        args = (provider, self.request(), prior, failure.exception.item_reviews)
        options = dict(storage=MemoryArtifactStorage(), checkpoint_scope="same-run")
        fixed = await repair_baseline(*args, **options)
        first, second, third = [
            json.loads(call.args[0].messages[-1].text)
            for call in provider.generate.await_args_list
        ]
        self.assertEqual(
            first["mutual_pairs"], [["REQ-001", "REQ-002"], ["REQ-003", "REQ-004"]]
        )
        self.assertEqual(second["mutual_pairs"], [["REQ-003", "REQ-004"]])
        self.assertEqual(set(second["findings"]), {"REQ-003", "REQ-004"})
        self.assertEqual(third["graph"], second["graph"])
        self.assertIn("REQ-005", third["rejected_patch"])
        self.assertEqual(
            [story.dependencies for story in fixed.output.requirements],
            [["Identity provider"], ["REQ-001"], [], ["REQ-003"], ["REQ-003"]],
        )
        replay = await repair_baseline(*args, **options)
        self.assertEqual(replay.output, fixed.output)
        self.assertEqual(provider.generate.await_count, 3)

    async def test_repair_preserves_unaffected_story_and_only_calls_for_failed_one(
        self,
    ):
        prior = await generate_stories(StoryProvider(), self.request())
        original = prior.output.requirements[0].model_dump_json()
        provider = StoryProvider()
        findings = {
            "REQ-002": ReviewFinding(
                location="REQ-002",
                issue="Unapproved default",
                evidence="Policy is open",
                correction="Use an approved fixture precondition",
                severity="material",
                confidence="high",
            )
        }
        repaired = await repair_baseline(provider, self.request(), prior, findings)
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(repaired.output.requirements[0].model_dump_json(), original)
        self.assertEqual(repaired.output.requirements[1].requirement_id, "REQ-002")

    async def test_case_review_starts_during_drafting_and_rechecks_changed_rows(self):
        started = asyncio.Event()
        owners = {"REQ-001", "REQ-002"}
        scenarios = {f"{owner}-SC-{n:02}" for owner in owners for n in range(1, 5)}
        seen = []
        early = EarlyCaseReviews()
        self.addAsyncCleanup(early.aclose)

        class PausedSecondWriter(StoryProvider):
            async def generate(self, request):
                if "ONLY for REQ-002" in request.messages[-1].text:
                    await asyncio.wait_for(started.wait(), 2)
                return await super().generate(request)

        async def review(provider, request, candidate, **options):
            ids = options.get("required_coverage_ids", ())
            owner = min(ids).split("-SC-")[0] if ids else "cross"
            seen.append(owner)
            if owner == "REQ-001":
                started.set()
            if owner == "cross":
                self.assertEqual(len(candidate.cases), 16)
            return _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence=k,
                            status="covered",
                            explanation="Checked",
                            candidate_location="/cases/0/title",
                        )
                        for k in (ids or {"cross"})
                    ],
                    findings=[],
                    decision_checks=[],
                ),
                "pass",
            )

        request = replace(
            self.request(),
            response_schema=TestCaseBaselineOutput,
            sources=(
                AISource(
                    uuid4(),
                    "approved",
                    "requirement_baseline",
                    "text/markdown",
                    "Approved stories",
                ),
            ),
        )
        provider = PausedSecondWriter()
        with patch(
            "core.v1.services.requirements.story_generation.review_artifact",
            side_effect=review,
        ):
            draft = await generate_cases(
                provider, request, owners, scenarios, early=early, reviewer=request
            )
            self.assertEqual(set(early.jobs), owners)
            await review_case_groups(
                provider, request, draft.output, scenarios, None, early=early
            )
            self.assertCountEqual(seen, ["REQ-001", "REQ-002", "cross"])
            changed = draft.output.model_copy(deep=True)
            changed.cases[0].expected_result = "A corrected outcome"
            await review_case_groups(
                provider, request, changed, scenarios, None, early=early
            )
            self.assertEqual(seen.count("REQ-001"), 2)
            self.assertEqual(seen.count("REQ-002"), 1)
            shifted = draft.output.model_copy(deep=True)
            shifted.cases.append(shifted.cases.pop(0))
            await review_case_groups(
                provider, request, shifted, scenarios, None, early=early
            )
            self.assertEqual(seen.count("REQ-002"), 2)
            revised = replace(
                request, sources=(replace(request.sources[0], content="New evidence"),)
            )
            await review_case_groups(
                provider, revised, draft.output, scenarios, None, early=early
            )
            self.assertEqual(seen.count("REQ-002"), 3)
            self.assertEqual(seen.count("cross"), 4)

    async def test_early_case_reviews_respect_live_provider_capacity(self):
        owners = {f"REQ-{n:03d}" for n in range(1, 7)}
        scenarios = {f"{owner}-SC-{n:02}" for owner in owners for n in range(1, 8)}
        scenarios.add("REQ-001-SC-08")
        early = EarlyCaseReviews()
        self.addAsyncCleanup(early.aclose)

        class LimitedProvider(StoryProvider):
            concurrency_limit = 2

            async def generate(self, request):
                result = await super().generate(request)
                for index, case in enumerate(result.output.cases, 1):
                    key = f"{case.requirement_ids[0]}-SC-{index:02}"
                    if key in scenarios and key not in case.scenario_ids:
                        case.scenario_ids.append(key)
                return result

        provider = LimitedProvider()
        request = replace(
            self.request(),
            response_schema=TestCaseBaselineOutput,
            sources=(
                AISource(
                    uuid4(),
                    "approved",
                    "requirement_baseline",
                    "text/markdown",
                    "Approved",
                ),
            ),
        )

        async def hold(*args, **kwargs):
            await asyncio.Event().wait()

        with (
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 8),
            patch(
                "core.v1.services.requirements.story_generation._check_case_owner",
                side_effect=hold,
            ),
        ):
            await generate_cases(
                provider, request, owners, scenarios, early=early, reviewer=request
            )
            self.assertEqual(set(early.jobs), {"REQ-001", "REQ-002"})

    async def test_cases_cover_each_story_and_receive_unique_ids(self):
        class MissingScenarioProvider(StoryProvider):
            async def generate(self, request):
                result = await super().generate(request)
                if "ONLY for REQ-002" in request.messages[-1].text:
                    cases = result.output.cases
                    return replace(
                        result,
                        output=result.output.model_copy(
                            update={
                                "cases": cases[3:] if request.recovery else cases[:3]
                            }
                        ),
                    )
                return result

        provider = MissingScenarioProvider()
        request = replace(self.request(), response_schema=TestCaseBaselineOutput)
        requirements = {"REQ-001", "REQ-002"}
        scenarios = {
            identifier.replace("REQ-001", requirement_id, 1)
            for requirement_id in requirements
            for case in test_cases_result().output.cases
            for identifier in case.scenario_ids
        }
        result = await generate_cases(provider, request, requirements, scenarios)
        cases = result.output.cases
        self.assertEqual(
            {req for case in cases for req in case.requirement_ids},
            requirements,
        )
        self.assertEqual(
            {identifier for case in cases for identifier in case.scenario_ids},
            scenarios,
        )
        self.assertEqual(len({case.case_id for case in cases}), len(cases))
        self.assertEqual(cases[0].case_id, "TC-001")
        self.assertEqual(len(provider.requests), 3)
        self.assertEqual(result.input_token_count, 36)
        repair = provider.requests[-1]
        self.assertIn("ONLY for REQ-002", repair.messages[-1].text)
        self.assertIn("REQ-002-SC-04", repair.messages[-1].text)
        self.assertNotIn("REQ-002-SC-01", repair.messages[-1].text)
        self.assertEqual(len(cases), 16)

    async def test_review_prepares_one_case_writer_and_reuses_only_matching_inputs(
        self,
    ):
        requirements = {"REQ-001", "REQ-002"}
        scenarios = {
            identifier.replace("REQ-001", owner)
            for owner in requirements
            for case in test_cases_result().output.cases
            for identifier in case.scenario_ids
        }
        spec = generation.TEST_CASES_SPEC
        all_inputs = build_evidence()
        evidence = replace(
            all_inputs,
            additional=tuple(
                item
                for item in all_inputs.additional
                if item.source.category in spec.supplemental_input_kinds
            ),
        )
        storage = MemoryArtifactStorage()
        provider = StoryProvider()
        with patch.object(
            generation, "_approved_case_scope", return_value=(requirements, scenarios)
        ):
            await generation.RequirementsGenerationService.prepare_first_case_group(
                None, provider, storage, evidence, None
            )
        self.assertEqual(len(provider.requests), 1)
        self.assertEqual(len(storage.values), 1)
        self.assertTrue(next(iter(storage.values)).endswith(".preview.json"))

        for approved, writers in (
            (replace(evidence, fingerprint="new approval conversation"), 1),
            (
                replace(
                    evidence,
                    decision_messages=(AIMessage("user", "Use updated policy."),),
                ),
                2,
            ),
            (
                replace(
                    evidence,
                    additional=(
                        *evidence.additional[:-1],
                        replace(evidence.additional[-1], object_id=uuid4()),
                    ),
                ),
                2,
            ),
        ):
            with self.subTest(writers=writers, scope=approved.fingerprint):
                provider.requests.clear()
                request = generation._baseline_request(
                    spec, approved, generation.load_agent_prompt(spec.prompt), ()
                )
                result = await generate_cases(
                    provider,
                    request,
                    requirements,
                    scenarios,
                    storage=storage,
                    first_group_scope=generation._first_case_scope(approved, None),
                )
                self.assertEqual(len(provider.requests), writers)
                self.assertEqual(
                    {s for case in result.output.cases for s in case.scenario_ids},
                    scenarios,
                )
                self.assertEqual(result.input_token_count, 12 * writers)

    async def test_case_preparation_does_not_repair_failed_first_group(self):
        provider = AsyncMock()
        provider.generate.side_effect = ProviderUnavailableError(
            "provider_invalid_response"
        )
        storage = MemoryArtifactStorage()
        with self.assertRaises(ProviderUnavailableError):
            await generate_cases(
                provider,
                replace(self.request(), response_schema=TestCaseBaselineOutput),
                {"REQ-001", "REQ-002"},
                {"REQ-001-SC-01", "REQ-002-SC-01"},
                storage=storage,
                first_group_scope="exact evidence",
                prepare_first_only=True,
            )
        provider.generate.assert_awaited_once()
        self.assertFalse(storage.values)

    async def test_approval_joins_first_case_group_while_other_groups_run(self):
        started, release, second = asyncio.Event(), asyncio.Event(), asyncio.Event()

        class PartialProvider(StoryProvider):
            async def generate(self, request):
                response = await super().generate(request)
                if "ONLY for REQ-002" in request.messages[-1].text:
                    second.set()
                    return response
                if not request.recovery:
                    started.set()
                    await release.wait()
                cases = response.output.cases
                return replace(
                    response,
                    output=response.output.model_copy(
                        update={"cases": cases[3:] if request.recovery else cases[:3]}
                    ),
                )

        design = AISource(
            uuid4(), "Design", "architecture_design", "text/plain", "Approved"
        )
        request = replace(
            self.request(), sources=(design,), response_schema=TestCaseBaselineOutput
        )
        owners = {"REQ-001", "REQ-002"}
        scenarios = {
            identifier.replace("REQ-001", owner)
            for owner in owners
            for case in test_cases_result().output.cases
            for identifier in case.scenario_ids
        }
        provider = PartialProvider()
        options = dict(storage=MemoryArtifactStorage(), first_group_scope="evidence")
        args = (provider, request, owners, scenarios)
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3):
            async with asyncio.TaskGroup() as group:
                preparing = group.create_task(
                    generate_cases(*args, prepare_first_only=True, **options)
                )
                await asyncio.wait_for(started.wait(), 2)

                async def join(stage, key):
                    self.assertEqual(
                        (stage, key), ("test_cases", str(design.artifact_id))
                    )
                    await preparing
                    return True

                with patch(
                    "core.v1.services.agents.runtime.review_work.join_review_draft",
                    join,
                ):
                    accepted = group.create_task(generate_cases(*args, **options))
                    try:
                        await asyncio.wait_for(second.wait(), 2)
                        self.assertFalse(accepted.done())
                    finally:
                        release.set()
                    result = await accepted
        self.assertEqual(len(provider.requests), 3)
        self.assertTrue(provider.requests[-1].recovery)
        self.assertEqual(
            {s for case in result.output.cases for s in case.scenario_ids}, scenarios
        )

    async def test_global_case_issue_rejects_replacement_and_applies_only_delta(self):
        prior = test_cases_result()
        original = prior.output.cases
        edited = original[0].model_copy(update={"steps": ["Check the saved outcome."]})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(TestCaseRevisionOutput(cases=cases, retirements=[]), "delta")
            for cases in ([edited, *original[1:]], [edited])
        ]
        result = await repair_case_delta(
            provider,
            self.request(),
            prior,
            "Clarify evidence.",
            storage=MemoryArtifactStorage(),
            checkpoint_scope="review",
        )
        self.assertEqual(result.output.cases, [edited, *original[1:]])
        self.assertEqual(provider.generate.await_count, 2)
        for call in provider.generate.call_args_list:
            self.assertIs(call.args[0].response_schema, TestCaseRevisionOutput)
            self.assertIn("Patch the preceding", call.args[0].messages[1].text)

    def test_repeat_review_includes_dependencies_and_falls_back_on_scope_change(self):
        before = test_cases_result().output
        before.cases = before.cases[:4]
        for n, case in enumerate(before.cases, 1):
            case.requirement_ids = [f"REQ-{n:03}"]
            case.scenario_ids = [f"REQ-{n:03}-SC-01"]
        before.cases[1].preconditions = ["Complete TC-001 first."]
        scenarios = {case.scenario_ids[0] for case in before.cases}
        failure = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=key,
                        candidate_location="TC-001",
                        status="conflict" if key == "REQ-001-SC-01" else "covered",
                        explanation="Reviewed the test",
                    )
                    for key in scenarios
                ],
                decision_checks=[],
                findings=[],
            )
        )
        failure.item_reviews = {
            "TC-001": ScopedRepairReview(coverage=[], decision_checks=[], findings=[])
        }
        after = before.model_copy(deep=True)
        after.cases[0].steps = ["Verify the stored outcome."]
        checklist, note = case_review_scope(before, after, failure, scenarios)
        self.assertEqual(checklist, {"REQ-001-SC-01", "REQ-002-SC-01"})
        self.assertIn("TC-001", note)
        failure.review.coverage = [
            row for row in failure.review.coverage if row.evidence in checklist
        ]
        self.assertEqual(
            case_review_scope(
                before, after, failure, scenarios, previous_checklist=checklist
            )[0],
            checklist,
        )
        self.assertEqual(
            case_review_scope(before, after, failure, scenarios), (scenarios, "")
        )
        after.cases[0].scenario_ids.append("REQ-001-SC-02")
        self.assertEqual(
            case_review_scope(before, after, failure, scenarios), (scenarios, "")
        )

    def test_unique_key_hints_require_confirmed_exact_field_bindings(self):
        from tests.test_data_design_lifecycle import mapping_result, model_result

        mapping = mapping_result().output
        model = model_result().output
        field = model.entities[0].fields[0]
        field.primary_key = field.unique = True

        def hints():
            return _unique_case_fields(
                tuple(
                    AISource(
                        uuid4(),
                        category,
                        category,
                        "application/json",
                        data.model_dump_json(),
                    )
                    for category, data in (
                        ("data_mapping_feasibility", mapping),
                        ("entity_relationship_design", model),
                    )
                )
            )

        self.assertEqual(hints(), {})
        mapping.mappings[0].status = "confirmed"
        self.assertEqual(hints(), {"REQ-001": ["MAP-001 ENT-001.consent_status"]})
        field.name = "different_key"
        self.assertEqual(hints(), {})

    def test_extra_rule_gap_is_paired_but_remains_blocking_and_scoped(self):
        draft = test_cases_result().output
        draft.cases = draft.cases[:2]
        for n, case in enumerate(draft.cases, 1):
            case.requirement_ids = [f"REQ-{n:03}"]
            case.scenario_ids = [f"REQ-{n:03}-SC-01"]
        scenarios = {case.scenario_ids[0] for case in draft.cases}
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=case.scenario_ids[0],
                    candidate_location=case.case_id,
                    status="covered",
                    explanation="Verified",
                )
                for case in draft.cases
            ]
            + [
                dict(
                    evidence="MAP-006 / ENT-002.session_id (REQ-002)",
                    candidate_location="/cases",
                    status="missing",
                    explanation="Compare IDs after both sign-ins.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-002",
                    location="/cases/1/expected_result",
                    issue="Missing identifier comparison",
                    evidence="MAP-006 requires unique sessions",
                    correction="Compare two generated identifiers",
                    severity="material",
                    confidence="high",
                )
            ],
        )

        def rejected():
            with self.assertRaises(QualityReviewError) as caught:
                _require_review_pass(
                    review.model_copy(deep=True),
                    draft,
                    draft.model_dump_json(),
                    {},
                    scenarios,
                    bind_coverage_subjects=False,
                )
            return caught.exception

        failure = rejected()
        self.assertEqual(len(failure.review.findings), 1)
        self.assertEqual(set(failure.item_reviews), {"TC-002"})
        self.assertEqual(failure.item_reviews["TC-002"].coverage, [review.coverage[-1]])
        updated = draft.model_copy(deep=True)
        updated.cases[1].steps.append("Compare the two new IDs.")
        selected, note = case_review_scope(draft, updated, failure, scenarios)
        self.assertEqual(selected, {"REQ-002-SC-01"})
        self.assertIn("TC-001", note)
        self.assertNotIn(draft.cases[0].steps[0], note)

        for evidence in (
            "MAP-006 without an owner",
            "MAP-006 REQ-001 and REQ-002",
            "MAP-007 REQ-002",
        ):
            with self.subTest(evidence=evidence):
                review.coverage[-1].evidence = evidence
                uncertain = rejected()
                self.assertEqual(len(uncertain.review.findings), 2)
                self.assertFalse(uncertain.item_reviews)
                self.assertEqual(
                    case_review_scope(draft, updated, uncertain, scenarios),
                    (scenarios, ""),
                )

    async def test_partial_review_keeps_original_positions_and_hides_unrelated_steps(
        self,
    ):
        draft = test_cases_result().output
        draft.cases = draft.cases[:2]
        draft.cases[0].steps = ["Unique unrelated content"]
        draft.cases[1].scenario_ids = ["REQ-001-SC-02"]
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence="REQ-001-SC-02",
                        candidate_location="/cases/1/expected_result",
                        candidate_quote=draft.cases[1].expected_result,
                        status="covered",
                        explanation="Verified",
                    )
                ],
                findings=[],
                decision_checks=[],
            ),
            "review",
        )
        await review_artifact(
            provider,
            replace(self.request(), response_schema=TestCaseBaselineOutput),
            draft,
            review_rows={"cases": {1}},
            required_coverage_ids={"REQ-001-SC-02"},
            require_candidate_quotes=True,
        )
        sent = provider.generate.await_args.args[0]
        self.assertEqual(
            json.loads(sent.sources[-1].content)["cases"],
            [None, draft.cases[1].model_dump(mode="json")],
        )
        index = next(
            message.text
            for message in sent.messages
            if "claimed scenario links" in message.text
        )
        self.assertNotIn("TC-001", index)
        self.assertIn("TC-002", index)

    async def test_reload_gap_is_patched_before_review_and_reused_on_resume(self):
        draft = test_cases_result()
        case = draft.output.cases[1]
        case.title = "Delete an owned task"
        case.steps = ["Delete task A.", "Refresh the task list and check storage."]
        case.expected_result = "Task A stays deleted."
        case.business_uat.steps = ["Delete task A.", "Refresh the page."]
        case.business_uat.expected_result = "Task A does not reappear."
        fixed = case.model_copy(
            update={
                "steps": [
                    "Delete task A.",
                    "Reload the page. Verify task A remains absent.",
                    "Refresh the task list and check storage.",
                ]
            }
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            draft,
            _agent_result(
                ReloadPatch(
                    insertions=[
                        dict(
                            case_id=case.case_id,
                            after_step=1,
                            same_record_check="Verify task A remains absent.",
                        )
                    ]
                ),
                "r",
            ),
        ]
        request = replace(self.request(), response_schema=TestCaseBaselineOutput)
        scenarios = {s for item in draft.output.cases for s in item.scenario_ids}
        storage = MemoryArtifactStorage()
        for _ in range(2):
            result = await generate_cases(
                provider,
                request,
                {"REQ-001"},
                scenarios,
                storage=storage,
                checkpoint_scope="reload",
            )
            expected = list(draft.output.cases)
            expected[1] = fixed
            self.assertEqual(result.output.cases, expected)
            require_business_views(result.output)
        self.assertEqual(provider.generate.await_count, 2)
        patch = provider.generate.call_args_list[1].args[0]
        self.assertTrue(patch.recovery)
        self.assertIs(patch.response_schema, ReloadPatch)
        self.assertFalse(patch.sources)
        self.assertIn("TC-002", patch.messages[-1].text)
        self.assertNotIn("TC-001", patch.messages[-1].text)

    async def test_new_case_gets_only_missing_reload_before_second_review(self):
        before = test_cases_result()
        original = before.output.cases[0]
        added = original.model_copy(
            deep=True,
            update={
                "case_id": "TC-026",
                "steps": ["Reject the edit.", "Check storage."],
                "expected_result": "Baseline task stays unchanged after page refresh.",
            },
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(TestCaseRevisionOutput(cases=[added], retirements=[]), "d"),
            *[
                _agent_result(
                    ReloadPatch(
                        insertions=[
                            dict(case_id=key, after_step=index, same_record_check=step)
                        ]
                    ),
                    "r",
                )
                for key, index, step in [
                    ("TC-001", 1, "Check an unrelated record."),
                    ("TC-026", 4, "Verify Baseline task is unchanged."),
                    ("TC-026", 1, "Verify Baseline task is unchanged."),
                ]
            ],
        ]
        request = replace(
            self.request(),
            response_schema=TestCaseBaselineOutput,
            sources=(
                AISource(
                    uuid4(),
                    "Flow",
                    "data_flow_design",
                    "text/plain",
                    "Unrelated material",
                ),
            ),
        )
        storage = MemoryArtifactStorage()
        for _ in range(2):
            merged = await repair_case_delta(
                provider,
                request,
                before,
                "Missing proof",
                storage=storage,
                checkpoint_scope="delta",
            )
            result = await ensure_case_instructions(
                provider, request, merged, storage=storage, checkpoint_scope="delta"
            )
            require_business_views(result.output)
            self.assertEqual(result.output.cases[:-1], before.output.cases)
            self.assertEqual(
                result.output.cases[-1].steps,
                [
                    "Reject the edit.",
                    "Reload the page. Verify Baseline task is unchanged.",
                    "Check storage.",
                ],
            )
        self.assertEqual(provider.generate.await_count, 4)
        for call in provider.generate.call_args_list[1:]:
            self.assertIs(call.args[0].response_schema, ReloadPatch)
            self.assertFalse(call.args[0].sources)

    def test_added_case_and_transitive_references_reopen_only_affected_owners(self):
        before = test_cases_result().output
        before.cases = before.cases[:5]
        for n, case in enumerate(before.cases, 1):
            case.requirement_ids = [f"REQ-{n:03}"]
            case.scenario_ids = [f"REQ-{n:03}-SC-01"]
        before.cases[2].preconditions = ["Complete TC-002 first."]
        scenarios = {case.scenario_ids[0] for case in before.cases}
        after = before.model_copy(deep=True)
        after.cases.append(
            before.cases[0].model_copy(
                update={
                    "case_id": "TC-026",
                    "preconditions": ["Use the record from TC-002."],
                }
            )
        )
        failure = QualityReviewError(
            ArtifactQualityReview(
                coverage=[
                    dict(
                        evidence=key,
                        candidate_location="TC-001",
                        status="conflict" if key.startswith("REQ-004") else "covered",
                        explanation="Reviewed",
                    )
                    for key in scenarios
                ],
                decision_checks=[],
                findings=[],
            )
        )
        failure.item_reviews = {
            "REQ-001": ScopedRepairReview(coverage=[], decision_checks=[], findings=[])
        }
        checklist, instruction = case_review_scope(before, after, failure, scenarios)
        self.assertEqual(checklist, scenarios - {"REQ-005-SC-01"})
        self.assertIn("TC-026", instruction)
        failure.item_reviews = {}
        failure.review.findings.append(
            ReviewFinding(
                location="REQ-001 and REQ-002",
                issue="Missing proof",
                evidence="Approved",
                correction="Add the missing check",
                severity="material",
                confidence="high",
            )
        )
        self.assertEqual(
            case_review_scope(before, after, failure, scenarios)[0], checklist
        )
        failure.review.findings[0].item_key = "REQ-001"
        failure.review.findings[0].location = "/cases/1/steps"
        self.assertEqual(
            case_review_scope(before, after, failure, scenarios), (scenarios, "")
        )
        failure.review.findings[0].location = "Global coverage"
        self.assertEqual(
            case_review_scope(before, after, failure, scenarios), (scenarios, "")
        )

    def test_review_budget_is_reduced_only_for_small_first_reviews(self):
        baseline = test_cases_result().output
        baseline.cases = [
            case for case in baseline.cases if case.category == "positive"
        ]
        scenarios = {s for case in baseline.cases for s in case.scenario_ids}
        request = self.request()
        with (
            patch.object(gemini_config, "GEMINI_THINKING_LEVEL", "medium"),
            patch.object(gemini_config, "GEMINI_REVIEW_THINKING_LEVEL", "high"),
        ):
            self.assertEqual(case_review_level(request, baseline, scenarios), "high")
            with patch(
                "core.v1.services.requirements.story_generation.simple_case_design",
                return_value=True,
            ):
                self.assertEqual(
                    case_review_level(request, baseline, scenarios), "medium"
                )
                self.assertEqual(
                    case_review_level(
                        replace(request, recovery=True), baseline, scenarios
                    ),
                    "high",
                )
                baseline.cases[0].category = "recovery"
                self.assertEqual(
                    case_review_level(request, baseline, scenarios), "high"
                )

    def test_small_stories_share_calls_without_increasing_peak_batch_size(self):
        scenarios = {
            f"REQ-{n:03}": {f"REQ-{n:03}-SC-{s:02}" for s in range(count)}
            for n, count in enumerate((3, 6, 11, 3), 1)
        }
        self.assertEqual(
            _case_batches(set(scenarios), scenarios, simple=True),
            [("REQ-001", "REQ-004"), ("REQ-002",), ("REQ-003",)],
        )
        self.assertEqual(len(_case_batches(set(scenarios), scenarios, simple=False)), 4)

    def test_small_application_pairs_two_short_stories_in_parallel_with_large_one(self):
        scenarios = {
            f"REQ-{n:03}": {f"REQ-{n:03}-SC-{i:02}" for i in range(1, count + 1)}
            for n, count in enumerate((4, 5, 10), 1)
        }
        self.assertEqual(
            _case_batches(set(scenarios), scenarios, simple=True),
            [("REQ-001", "REQ-002"), ("REQ-003",)],
        )

    async def test_instruction_repair_preserves_other_cases_and_scope(self):
        sample = test_cases_result().output.cases[0]
        cases = [
            sample.model_copy(update={"case_id": f"TC-{i:03}"}) for i in range(1, 111)
        ]
        cases[98].business_uat = None
        prior = _agent_result(TestCaseBaselineOutput(cases=cases), "t")
        with self.assertRaises(ProviderUnavailableError) as rejected:
            require_business_views(prior.output)
        findings = rejected.exception.item_reviews
        self.assertEqual(set(findings), {"TC-099"})
        corrected = sample.model_copy(update={"case_id": "TC-099"})
        wrong = corrected.model_copy(update={"mandatory": not corrected.mandatory})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(TestCaseBaselineOutput(cases=[item]), "r")
            for item in (wrong, corrected)
        ]
        result = await repair_baseline(provider, self.request(), prior, findings)
        self.assertEqual(provider.generate.await_count, 2)
        for call in provider.generate.call_args_list:
            text = call.args[0].messages[0].text
            self.assertIn("TC-099", text)
            self.assertNotIn("TC-098", text)
        cases[98] = corrected
        self.assertEqual(result.output.cases, cases)
        require_business_views(result.output)

    async def test_paired_draft_checks_ownership_and_requests_only_missing_cases(self):
        keys = {f"REQ-{n:03}" for n in range(1, 4)}
        scenarios = {f"{key}-SC-01" for key in keys} | {"REQ-002-SC-02"}
        calls = []
        scopes = []
        sample = test_cases_result().output.cases[0]

        async def draft(request):
            message = request.messages[-1].text
            calls.append(message)
            scopes.append(request.sources[0].content)
            assigned = re.findall(r"REQ-\d+-SC-\d+", message)
            if len(assigned) == 2 and "REQ-003-SC-01" in assigned:
                assigned.remove("REQ-003-SC-01")
            cases = [
                sample.model_copy(
                    update={
                        "requirement_ids": [key.partition("-SC-")[0]],
                        "scenario_ids": [key],
                    }
                )
                for key in assigned
            ]
            return _agent_result(TestCaseBaselineOutput(cases=cases), "d")

        provider = AsyncMock()
        provider.generate.side_effect = draft
        baseline = AISource(
            uuid4(),
            "baseline",
            "requirement_baseline",
            "text/markdown",
            "# Requirement Story Baseline\n"
            + "".join(
                f"## {key} · Example\n- **Type:** functional\n"
                f"### Acceptance scenarios\n### {key}-SC-01 · Positive · Example\n"
                f"- **Then:** {key} completed\n"
                for key in sorted(keys)
            ),
        )
        with patch(
            "core.v1.services.requirements.story_generation.simple_case_design",
            return_value=True,
        ):
            output = await generate_cases(
                provider,
                replace(
                    self.request(),
                    response_schema=TestCaseBaselineOutput,
                    sources=(baseline,),
                ),
                keys,
                scenarios,
            )
        self.assertEqual(
            [case.scenario_ids[0] for case in output.output.cases], sorted(scenarios)
        )
        self.assertEqual(len(calls), 3)
        self.assertTrue(any("ONLY for REQ-001, REQ-003." in item for item in calls))
        self.assertTrue(
            any("ONLY for REQ-003." in item and "REQ-001" not in item for item in calls)
        )
        retry = scopes[
            next(i for i, text in enumerate(calls) if "ONLY for REQ-003." in text)
        ]
        self.assertIn("REQ-003 completed", retry)
        self.assertNotIn("REQ-001 completed", retry)

    def test_review_patch_keeps_linked_and_shared_evidence(self):
        text = "# Requirement Story Baseline\n" + "".join(
            f"## {key} · Example\n- **Type:** {kind}\n### Acceptance scenarios\n"
            f"### {key}-SC-01 · Example\n- **Then:** {detail}\n"
            for key, kind, detail in (
                ("REQ-001", "functional", "Depends on REQ-002"),
                ("REQ-002", "functional", "Linked rule"),
                ("REQ-003", "business", "Unrelated detail"),
                ("REQ-004", "security", "Shared rule"),
            )
        )
        source = AISource(uuid4(), "BRD", "requirement_baseline", "text/markdown", text)
        cases = {f"REQ-00{i}-SC-01" for i in range(1, 5)}
        selected = {"REQ-001-SC-01"}
        (reduced,) = case_review_sources((source,), selected, cases)
        self.assertFalse(reduced.cacheable)
        self.assertIn("Linked rule", reduced.content)
        self.assertIn("Shared rule", reduced.content)
        self.assertIn("REQ-003-SC-01", reduced.content)
        self.assertNotIn("Unrelated detail", reduced.content)
        self.assertEqual(case_review_sources((source,), cases, cases), (source,))
        cases.add("REQ-001-SC-02")
        self.assertEqual(case_review_sources((source,), selected, cases), (source,))

    def test_case_evidence_preserves_shared_routes_and_unverified_branches(self):
        branch = {"from_step_id": "STEP-001", "condition": "allowed"}
        data = {
            "steps": [
                {"step_id": "STEP-001", "transitions": [{"condition": "allowed"}]}
            ],
            "workflows": [
                {"label": label, "scenario_ids": ids, "branches": [branch.copy()]}
                for label, ids in (
                    ("Overview", []),
                    ("First", ["REQ-001-SC-01"]),
                    ("Second", ["REQ-002-SC-01"]),
                )
            ],
        }
        source = AISource(
            uuid4(), "Flow", "data_flow_design", "application/json", json.dumps(data)
        )
        rules = AISource(uuid4(), "Rules", "rules", "text/plain", "Keep this")
        for owner, included, omitted in (
            ("REQ-001", "First", "Second"),
            ("REQ-002", "Second", "First"),
        ):
            prefix, view = _case_sources((source, rules), {owner})
            self.assertEqual(prefix, rules)
            self.assertTrue(prefix.cacheable)
            self.assertFalse(view.cacheable)
            for token in (included, "Overview", "STEP-001", "allowed"):
                self.assertIn(token, view.content)
            self.assertNotIn(omitted, view.content)
        data["workflows"][2]["branches"][0]["condition"] = "unique decision"
        uncertain = replace(source, content=json.dumps(data))
        self.assertIn(
            "unique decision", _case_sources((uncertain,), {"REQ-001"})[0].content
        )
        self.assertIn("Second", _case_sources((source,), {"REQ-003"})[0].content)

    async def test_repair_keeps_shared_case_owners_and_untouched_cases(self):
        sample = test_cases_result().output.cases[0]
        shared = sample.model_copy(update={"requirement_ids": ["REQ-001", "REQ-002"]})
        sibling = sample.model_copy(update={"case_id": "TC-002"})
        prior = _agent_result(TestCaseBaselineOutput(cases=[shared, sibling]), "t")
        edited = shared.model_copy(update={"expected_result": "Record the decision."})
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            TestCaseBaselineOutput(cases=[edited]), "r"
        )
        review = ScopedRepairReview(
            coverage=[],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    location="/cases/0/expected_result",
                    issue="Missing decision record.",
                    evidence="REQ-002 requires a record.",
                    correction="Verify the recorded decision.",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        sources = tuple(
            AISource(uuid4(), name, name, "text/plain", name)
            for name in ("requirement_baseline", "readme", "rules")
        )
        review.findings[0].repair_source_ids = [str(sources[-1].artifact_id)]
        request = replace(self.request(), sources=sources)
        supplemental = frozenset(str(source.artifact_id) for source in sources[1:])
        result = await repair_baseline(
            provider,
            request,
            prior,
            {"TC-001": review},
            supplemental_ids=supplemental,
        )
        self.assertEqual(
            provider.generate.call_args.args[0].sources, (sources[0], sources[2])
        )
        review.findings[0].repair_source_ids = [str(uuid4())]
        await repair_baseline(
            provider, request, prior, {"TC-001": review}, supplemental_ids=supplemental
        )
        self.assertEqual(provider.generate.call_args.args[0].sources, sources)
        self.assertEqual(result.output.cases, [edited, sibling])
        prompt = provider.generate.call_args.args[0].messages[-1].text
        self.assertIn('["REQ-001", "REQ-002"]', prompt)
        self.assertNotIn("TC-002", prompt)

    async def test_disjoint_repairs_overlap_and_allocate_new_ids_once(self):
        sample = test_cases_result().output.cases[0]
        cases = [
            sample.model_copy(
                update={
                    "case_id": f"TC-{i:03d}",
                    "requirement_ids": [f"REQ-{i:03d}"],
                    "scenario_ids": [f"REQ-{i:03d}-SC-01"],
                }
            )
            for i in (1, 2, 3)
        ]
        prior = _agent_result(TestCaseBaselineOutput(cases=cases), "draft")
        findings = {
            case.case_id: ScopedRepairReview(
                coverage=[],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        location=case.case_id,
                        issue="Missing proof",
                        evidence=case.scenario_ids[0],
                        correction="Supply the second scenario",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
            for case in cases[:2]
        }
        ready = asyncio.Event()
        calls = []

        async def respond(request):
            prompt = request.messages[-1].text
            selected = [case for case in cases if case.case_id in prompt]
            self.assertEqual(len(selected), 1)
            case = selected[0]
            calls.append(case.case_id)
            if len(calls) == 2:
                ready.set()
            await asyncio.wait_for(ready.wait(), 2)
            extra = case.model_copy(
                update={
                    "case_id": "TC-004",
                    "scenario_ids": [case.requirement_ids[0] + "-SC-02"],
                }
            )
            return _agent_result(TestCaseBaselineOutput(cases=[case, extra]), "fix")

        provider = AsyncMock()
        provider.generate.side_effect = respond
        result = await repair_baseline(provider, self.request(), prior, findings)
        self.assertEqual(result.output.cases[:3], cases)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(
            [(c.case_id, c.requirement_ids[0]) for c in result.output.cases[3:]],
            [("TC-004", "REQ-001"), ("TC-005", "REQ-002")],
        )
        self.assertEqual(len(prior.output.cases), 3)

        # An unchanged third case connects the two owners transitively.
        cases[2].steps = ["Check TC-001 and TC-002 together."]
        provider.generate.side_effect = None
        provider.generate.return_value = _agent_result(
            TestCaseBaselineOutput(
                cases=[cases[0].model_copy(update={"title": "Edited"})]
            ),
            "r",
        )
        provider.generate.reset_mock()
        await repair_baseline(provider, self.request(), prior, findings)
        provider.generate.assert_awaited_once()
        self.assertIn("TC-001", provider.generate.await_args.args[0].messages[-1].text)
        self.assertIn("TC-002", provider.generate.await_args.args[0].messages[-1].text)

    async def test_disputed_case_requires_independent_step_proof(self):
        case = test_cases_result().output.cases[0]
        other = case.model_copy(
            update={
                "case_id": "TC-002",
                "requirement_ids": ["REQ-002"],
                "scenario_ids": ["REQ-002-SC-01"],
            }
        )
        prior = _agent_result(TestCaseBaselineOutput(cases=[case, other]), "draft")
        findings = {
            key: ScopedRepairReview(
                coverage=[],
                decision_checks=[],
                findings=[
                    ReviewFinding(
                        item_key=key,
                        location=key,
                        issue="The action is missing.",
                        evidence="The customer has no consent.",
                        correction="Check scheduling without consent.",
                        severity="material",
                        confidence="high",
                    )
                ],
            )
            for key in (case.case_id, "REQ-002")
        }
        edited = other.model_copy(update={"title": "Check the consent log."})
        provider = AsyncMock()
        verdicts = [
            {
                "evidence": key,
                "candidate_location": path,
                "candidate_quote": case.steps[0],
                "status": "covered",
                "explanation": "The action is present.",
            }
            for key, path in (
                ("EXECUTION", "/cases/0/steps/0"),
                ("WALKTHROUGH", "/cases/0/business_uat/steps/0"),
            )
        ]

        async def respond(sent):
            if sent.response_schema is TestCaseBaselineOutput:
                row = case if "TC-001" in sent.messages[-1].text else edited
                return _agent_result(TestCaseBaselineOutput(cases=[row]), "writer")
            self.assertIs(sent.response_schema, ArtifactQualityReview)
            return _agent_result(
                ArtifactQualityReview(
                    coverage=verdicts, findings=[], decision_checks=[]
                ),
                "reviewer",
            )

        provider.generate.side_effect = respond
        result = await repair_baseline(provider, self.request(), prior, findings)
        self.assertEqual(result.output.cases, [case, edited])
        self.assertEqual(provider.generate.await_count, 3)
        verdicts[1].update(status="missing", candidate_quote=None)
        with self.assertRaises(QualityReviewError):
            await repair_baseline(provider, self.request(), prior, findings)
        verdicts[1].update(
            status="covered",
            candidate_location="/cases/0/steps/0",
            candidate_quote=case.steps[0],
        )
        with self.assertRaises(InvalidReviewResponseError):
            await repair_baseline(provider, self.request(), prior, findings)

    async def test_dispute_rewording_reuses_writer_but_requires_current_proof(self):
        case = test_cases_result().output.cases[0]
        prior = _agent_result(TestCaseBaselineOutput(cases=[case]), "draft")
        finding = ReviewFinding(
            item_key=case.case_id,
            location=case.case_id,
            issue="Action missing.",
            evidence="REQ-001-SC-01",
            correction="Check the action.",
            severity="material",
            confidence="high",
        )
        review = ScopedRepairReview(coverage=[], decision_checks=[], findings=[finding])
        provider = AsyncMock()
        provider.generate.return_value = prior
        storage = MemoryArtifactStorage()

        async def repair():
            return await repair_baseline(
                provider,
                self.request(),
                prior,
                {case.case_id: review},
                storage=storage,
                checkpoint_scope="same-inputs",
            )

        with patch(
            "core.v1.services.requirements.story_generation._verify_unchanged_case",
            return_value=prior,
        ) as adjudicate:
            await repair()
            finding.issue = "The required action is absent."
            finding.correction = "Verify that the action is included."
            await repair()
            self.assertEqual(adjudicate.await_count, 2)
            provider.generate.assert_awaited_once()
            finding.evidence = "REQ-001-SC-02"
            await repair()
            self.assertEqual(provider.generate.await_count, 2)

    async def test_scoped_case_repair_keeps_existing_ids_and_assigns_new_ids(self):
        sample = test_cases_result().output.cases[0]
        unrelated = sample.model_copy(
            update={
                "case_id": "TC-002",
                "requirement_ids": ["REQ-002"],
                "scenario_ids": ["REQ-002-SC-01"],
            }
        )
        prior = _agent_result(TestCaseBaselineOutput(cases=[sample, unrelated]), "t")
        provider = AsyncMock()
        corrected = _agent_result(
            TestCaseBaselineOutput(
                cases=[
                    sample.model_copy(update={"expected_result": "Contact is denied."}),
                    sample.model_copy(
                        update={"case_id": "TC-099", "scenario_ids": ["REQ-001-SC-02"]}
                    ),
                ]
            ),
            "r",
        )
        provider.generate.side_effect = [prior, corrected]
        review = ReviewFinding(
            location="TC-001",
            issue="An expected result is unclear and a scenario is missing.",
            evidence="Two distinct consent scenarios",
            correction="Clarify the result and add the second scenario.",
            severity="material",
            confidence="high",
        )

        result = await repair_baseline(
            provider,
            self.request(),
            prior,
            {
                "REQ-001": ScopedRepairReview(
                    coverage=[], decision_checks=[], findings=[review]
                )
            },
        )

        self.assertEqual(
            [case.case_id for case in result.output.cases],
            ["TC-001", "TC-002", "TC-003"],
        )
        self.assertEqual(result.output.cases[1], unrelated)
        self.assertEqual(provider.generate.await_count, 2)
        retry = provider.generate.await_args.args[0]
        self.assertIn("Keep IDs and ownership", retry.messages[-1].text)
