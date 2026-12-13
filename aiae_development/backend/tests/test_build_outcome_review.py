"""Review approval requires complete and correctly anchored source evidence."""

import json
import unittest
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
            entry["content"]
            for entry in review_source["files"]
            if entry["path"] == path
        )
        self.assertEqual(numbered.splitlines()[0], f"1|{source.splitlines()[0]}")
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
        self.assertEqual(
            [request.response_schema for request in requests],
            [CodeReviewAssessment] * 3,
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
