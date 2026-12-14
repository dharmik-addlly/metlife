"""Planned capabilities and per-story test coverage survive generation assembly."""

import json
import re
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
    ReviewFinding,
)
from core.v1.services.agents.runtime.schemas import (
    RequirementOutput,
    RequirementsBaselineOutput,
    TestCaseBaselineOutput,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.requirements.story_generation import (
    PlannedStory,
    StoryPlan,
    generate_cases,
    generate_chunk,
    generate_stories,
    repair_baseline,
)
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
                r'"requirement_id":"(REQ-[0-9]+)"', request.messages[-1].text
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
            if request.response_schema is StoryPlan:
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
                if request.response_schema is StoryPlan and self.reviews:
                    result.output.stories.append(
                        PlannedStory(
                            requirement_id="REQ-003",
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
            [StoryPlan, ArtifactQualityReview, StoryPlan, ArtifactQualityReview],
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
                    return replace(
                        result,
                        output=result.output.model_copy(
                            update={"cases": result.output.cases[:3]}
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
        self.assertIn("ONLY for REQ-002", repair.messages[-2].text)
        self.assertIn("Missing approved scenarios", repair.messages[-1].text)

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
                        update={"case_id": "TC-002", "scenario_ids": ["REQ-001-SC-02"]}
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
            provider, self.request(), prior, {"REQ-001": review}
        )

        self.assertEqual(
            [case.case_id for case in result.output.cases],
            ["TC-001", "TC-003", "TC-002"],
        )
        self.assertEqual(result.output.cases[-1], unrelated)
        self.assertEqual(provider.generate.await_count, 2)
        retry = provider.generate.await_args.args[0]
        self.assertIn("Use only REQ-001", retry.messages[-1].text)
