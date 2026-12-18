"""Material defects block candidates before business approval."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from pydantic import BaseModel

from core.v1.services.agents.runtime.contracts import (
    AIMessage,
    AIRequest,
    AIResult,
    AISource,
)
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    ReviewFinding,
    review_artifact,
    source_need_inventory,
)
from core.v1.services.agents.runtime.schemas import (
    ContextPackageOutput,
    ContextPackageSectionOutput,
    ContextPackageStatementOutput,
    GroundedChatOutput,
)
from tests.agent_stream_results import requirements_result
from tests.agent_stream_results import test_cases_result as case_fixture
from tests.planning_results import task_plan
from utils.v1.errors import ProviderUnavailableError


class QualityReviewTests(unittest.IsolatedAsyncioTestCase):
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
        issue = diagnostics["attempts"][-1]["issues"][0]
        self.assertEqual(issue["code"], "candidate_quote_mismatch")
        self.assertEqual(issue["candidate_location"], "/wrong/path")
        self.assertIn("/answer", issue["matching_locations"])
        self.assertNotIn("PRIVATE_SOURCE", str(diagnostics))
        self.assertNotIn(candidate.answer, str(diagnostics))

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
            ]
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
        self.assertIn("duplicate effects", failure.exception.detail)
        self.assertEqual(source_need_inventory(sources), {})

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
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v16")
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
                )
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
        self.assertIn("Inspect each contact decision record", sent.system_instruction)
        self.assertEqual(sent.prompt_version, "artifact-quality-review-v16-focused")
