"""Planned capabilities and per-story test coverage survive generation assembly."""

import asyncio
import json
import re
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from pydantic import ValidationError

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
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.requirements.baseline_contract import require_business_views
from core.v1.services.requirements.story_generation import (
    PlannedStory,
    ReloadPatch,
    StoryPlan,
    StoryPlanPatch,
    _case_batches,
    _case_sources,
    _unique_case_fields,
    case_review_level,
    case_review_scope,
    case_review_sources,
    ensure_case_instructions,
    generate_cases,
    generate_chunk,
    generate_stories,
    repair_baseline,
    repair_case_delta,
)
from core.v1.services.requirements.story_scope import (
    covers_inventory,
    simple_baseline,
    small_story_inventory,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import (
    _agent_result,
    requirements_result,
    test_cases_result,
)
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
            "## Private to imports\n\n- **Supported:** Import rule\n\n"
            "## Private to exports\n\n- **Supported:** Export rule\n\n"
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
                result.output.stories[0].exclusive_context_sections = [
                    "Private to imports"
                ]
                result.output.stories[1].exclusive_context_sections = [
                    "Private to exports",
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

    async def test_small_inventory_skips_only_a_verified_plan_review(self):
        request = self.numbered_request()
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
                self.assertEqual(provider.requests[0].thinking_level, "medium")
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

    async def test_every_planned_story_is_expanded(self):
        provider = StoryProvider()
        result = await generate_stories(provider, self.request())
        self.assertEqual(
            [story.requirement_id for story in result.output.requirements],
            ["REQ-001", "REQ-002"],
        )
        self.assertEqual(len(provider.requests), 4)
        self.assertEqual(result.input_token_count, 48)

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
        from config.v1.metiq_config import gemini_config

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
        sample = test_cases_result().output.cases[0]

        async def draft(request):
            message = request.messages[-1].text
            calls.append(message)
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
        with patch(
            "core.v1.services.requirements.story_generation.simple_case_design",
            return_value=True,
        ):
            output = await generate_cases(
                provider,
                replace(self.request(), response_schema=TestCaseBaselineOutput),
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
