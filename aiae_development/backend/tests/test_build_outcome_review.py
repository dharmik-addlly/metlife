"""Review approval requires complete and correctly anchored source evidence."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock

from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.outcome_review import validate_outcome_review
from core.v1.services.build.runtime_selection import initial_request
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class BuildOutcomeReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_ready_review_reused_only_for_same_source_check_scope_and_inputs(
        self,
    ):
        candidate = project()
        request = initial_request(build_evidence())
        result = check()
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Reviewed", verdict="ready", outcome_checks=[reviewed_outcome()]
            ),
            "review",
        )
        with TemporaryDirectory() as tmp:

            async def assess(checked, current=candidate, messages=()):
                return await review_candidate(
                    provider,
                    request,
                    current,
                    checked,
                    verification(),
                    review_messages=messages,
                    cache_root=Path(tmp),
                )

            first, ready = await assess(result)
            self.assertTrue(ready)
            repeated, ready = await assess(
                result.model_copy(
                    update={
                        "attempt": 2,
                        "latency_ms": 99,
                        "log": "Timing changed",
                    }
                )
            )
            self.assertTrue(ready)
            self.assertEqual(first.assessment, repeated.assessment)
            self.assertEqual(repeated.attempt, 2)
            self.assertEqual(provider.generate.await_count, 1)

            await assess(result.model_copy(update={"executed_test_ids": ["TC-002"]}))
            revised = candidate.model_copy(deep=True)
            revised.files[0].content += "\n# Source changed\n"
            await assess(result, revised)
            self.assertEqual(provider.generate.await_count, 3)

    async def test_reviewer_reads_omitted_source_before_anchoring_an_outcome(self):
        candidate = project()
        outcome = reviewed_outcome()
        decisive_line = "return approved_status"
        candidate.files[0].content += "\n" + "# surrounding code\n" * 1000
        candidate.files[0].content += decisive_line + "\n"
        line = len(candidate.files[0].content.splitlines())

        async def generate(request):
            candidate_review = {"summary": "Reviewed", "verdict": "ready"}
            if len(provider.generate.await_args_list) == 1:
                self.assertNotIn(decisive_line, request.messages[0].text)
                candidate_review["source_requests"] = {
                    "reads": [
                        {"path": outcome.path, "start_line": line, "line_count": 1}
                    ]
                }
            else:
                self.assertIn(f"{line}: {decisive_line}", request.messages[-1].text)
                candidate_review["outcome_checks"] = [
                    outcome.model_copy(
                        update={
                            "line_start": line,
                            "line_end": line,
                            "quote": None,
                        }
                    )
                ]
            return _agent_result(
                request.response_schema.model_validate(candidate_review), "review"
            )

        provider = AsyncMock()
        provider.generate.side_effect = generate
        review, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(review.assessment.outcome_checks[0].quote, decisive_line)
        self.assertNotIn("source_requests", review.assessment.model_dump())

    async def test_repeated_reads_expand_source_once_before_the_final_review(self):
        candidate = project()
        candidate.files[0].content += "\n" + "# additional application source\n" * 1000
        outcome = reviewed_outcome()

        async def generate(request):
            data = {"summary": "Reviewed", "verdict": "ready"}
            if provider.generate.await_count <= 2:
                data["source_requests"] = {
                    "reads": [
                        {"path": outcome.path, "start_line": 100, "line_count": 5},
                        {"path": "../outside.py"},
                    ]
                }
            else:
                text = request.messages[-1].text
                self.assertIn("Complete numbered source", text)
                self.assertIn("1000|# additional application source", text)
                self.assertNotIn("../outside.py", text)
                data["outcome_checks"] = [outcome]
            return _agent_result(request.response_schema.model_validate(data), "review")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        _, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(provider.generate.await_count, 3)

    def test_review_lists_all_bad_citations_in_one_response(self):
        outcome = reviewed_outcome()
        different_id = "TASK-002-OUT-002"
        assessment = CodeReviewAssessment(
            summary="Reviewed",
            verdict="ready",
            outcome_checks=[
                outcome.model_copy(update={"quote": "This quote does not exist"}),
                outcome.model_copy(
                    update={
                        "outcome_id": different_id,
                        "line_start": 999,
                        "line_end": 999,
                    }
                ),
            ],
        )
        with self.assertRaises(ValueError) as raised:
            validate_outcome_review(
                assessment,
                {
                    outcome.outcome_id: {"criterion": "First", "paths": ["app.py"]},
                    different_id: {"criterion": "Second", "paths": ["app.py"]},
                },
                project(),
            )
        self.assertIn(outcome.outcome_id + ": quote not found", str(raised.exception))
        self.assertIn(different_id + ": app.py has", str(raised.exception))

    async def test_review_resolves_numbered_lines_into_exact_saved_evidence(self):
        candidate = project()
        outcome = reviewed_outcome()
        path = outcome.path
        source = next(file.content for file in candidate.files if file.path == path)
        invalid = outcome.model_copy(
            update={"quote": None, "line_start": 1, "line_end": 999}
        )
        valid = outcome.model_copy(
            update={"quote": None, "line_start": 1, "line_end": 1}
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Reviewed the implementation",
                    verdict="ready",
                    outcome_checks=[item],
                ),
                "review",
            )
            for item in [invalid, valid]
        ]
        review, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(
            review.assessment.outcome_checks[0].quote,
            source.splitlines()[0].strip(),
        )
        requests = [call.args[0] for call in provider.generate.call_args_list]
        review_source = json.loads(requests[0].messages[0].text.splitlines()[0])
        numbered = next(
            entry["text"]
            for entry in review_source["excerpts"]
            if entry["path"] == path
        )
        self.assertEqual(numbered.splitlines()[0], f"1: {source.splitlines()[0]}")
        self.assertIn("valid inclusive range", requests[1].messages[-1].text)

    async def test_empty_ready_and_wrong_path_cannot_pass_but_only_review_retries(self):
        candidate = project()
        outcome = reviewed_outcome()
        wrong = outcome.model_copy(
            update={
                "path": "README.md",
                "quote": candidate.files[2].content,
            }
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Ready", verdict="ready", outcome_checks=checks
                ),
                "review",
            )
            for checks in ([], [wrong], [outcome])
        ]
        result, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(result.assessment.outcome_checks, [outcome])
        requests = [call.args[0] for call in provider.generate.call_args_list]
        self.assertTrue(
            all(issubclass(r.response_schema, CodeReviewAssessment) for r in requests)
        )
        self.assertIn("Missing: ['TASK-001-OUT-001']", requests[1].messages[-1].text)
        self.assertIn("cite verbatim current source", requests[2].messages[-1].text)

    async def test_failed_citations_shrink_in_one_review_without_losing_findings(self):
        requirements = {f"REQ-{n:03d}": f"Operation {n}" for n in range(1, 4)}
        candidate = project()
        candidate.tasks = [
            candidate.tasks[0].model_copy(
                update={"task_id": f"TASK-{n:03d}", "requirement_ids": [key]}
            )
            for n, key in enumerate(requirements, 1)
        ]
        first, second, third = [
            reviewed_outcome().model_copy(
                update={"outcome_id": task.task_id + "-OUT-001"}
            )
            for task in candidate.tasks
        ]
        bad_path = third.model_copy(update={"path": "README.md"})
        bad_range = second.model_copy(update={"line_start": 800, "line_end": 801})
        finding = dict(
            severity="medium",
            path="app.py",
            evidence="Observed incorrect return value.",
            recommendation="Correct the return value.",
        )
        for result_type in ("supported", "missing", "new blocker", "earlier blocker"):
            with self.subTest(result_type=result_type):
                last = (
                    third
                    if result_type != "missing"
                    else third.model_copy(update={"status": "missing", "quote": None})
                )
                provider = AsyncMock()
                responses = [
                    CodeReviewAssessment(
                        summary="Initial review",
                        verdict="ready",
                        outcome_checks=[first, bad_range, bad_path],
                        findings=[finding] if result_type == "earlier blocker" else [],
                    ),
                    CodeReviewAssessment(
                        summary="Second review",
                        verdict="ready",
                        outcome_checks=[second, bad_path],
                    ),
                    CodeReviewAssessment(
                        summary="Scoped verdict",
                        verdict="ready",
                        outcome_checks=[last],
                        findings=[finding] if result_type == "new blocker" else [],
                    ),
                ]
                provider.generate.side_effect = [
                    _agent_result(r, "review") for r in responses
                ]
                result, ready = await review_candidate(
                    provider,
                    initial_request(build_evidence(requirements=requirements)),
                    candidate,
                    check(),
                    verification(),
                )
                self.assertEqual(ready, result_type == "supported")
                self.assertEqual(
                    result.assessment.outcome_checks, [first, second, last]
                )
                if result_type.endswith("blocker"):
                    self.assertEqual(
                        result.assessment.findings[0].evidence, finding["evidence"]
                    )
                requests = [call.args[0] for call in provider.generate.await_args_list]
                self.assertEqual(len(requests), 3)
                self.assertEqual(requests[0].messages[:-1], requests[1].messages[:-1])
                for request, wanted in zip(
                    requests,
                    ([first, second, third], [second, third], [third]),
                    strict=True,
                ):
                    catalog = json.loads(
                        request.messages[-1]
                        .text.split("Build outcome catalog: ")[1]
                        .splitlines()[0]
                    )
                    self.assertEqual(
                        list(catalog), [item.outcome_id for item in wanted]
                    )
                    self.assertFalse(
                        any(message.role == "assistant" for message in request.messages)
                    )

    async def test_scoped_repair_cannot_rewrite_a_previously_valid_outcome(self):
        from utils.v1.errors import ProviderUnavailableError

        requirements = {"REQ-001": "First", "REQ-002": "Second"}
        candidate = project()
        candidate.tasks.append(
            candidate.tasks[0].model_copy(
                update={"task_id": "TASK-002", "requirement_ids": ["REQ-002"]}
            )
        )
        first = reviewed_outcome()
        second = first.model_copy(update={"outcome_id": "TASK-002-OUT-001"})
        wrong = second.model_copy(update={"path": "README.md"})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="review", verdict="ready", outcome_checks=items
                ),
                "r",
            )
            for items in ([first, wrong], [first, second], [second, second])
        ]
        with self.assertRaises(ProviderUnavailableError):
            await review_candidate(
                provider,
                initial_request(build_evidence(requirements=requirements)),
                candidate,
                check(),
                verification(),
            )
        self.assertEqual(provider.generate.await_count, 3)

    async def test_missing_outcome_blocks_ready_even_with_no_model_findings(self):
        missing = reviewed_outcome().model_copy(
            update={"status": "missing", "path": None, "quote": None}
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Review",
                verdict="ready",
                outcome_checks=[missing],
            ),
            "review",
        )
        result, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            project(),
            check(),
            verification(),
        )
        self.assertFalse(ready)
        self.assertEqual(result.assessment.findings[0].severity, "medium")
