"""Verify that compact outcome retries retain each required ID and source line."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from pydantic import ValidationError

from core.v1.services.build.outcome_review import (
    _REVIEW_SCHEMA,
    InvalidOutcomeCitations,
    _range_repair,
    review_build_outcomes,
    validate_outcome_review,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import ProjectFile
from core.v1.services.build.source_evidence import SourceEvidence
from model.api.v1.code_change import BuildOutcomeCheck, CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome


def assessment(**location):
    row = reviewed_outcome().model_dump(exclude_none=True, exclude={"quote"})
    return _REVIEW_SCHEMA.model_validate(
        dict(summary="Reviewed", verdict="ready", outcome_checks=[row | location])
    )


class OutcomeEfficiencyTests(unittest.TestCase):
    def test_bounded_provider_span_keeps_the_original_saved_contract(self):
        wire = _REVIEW_SCHEMA.model_json_schema()["$defs"]["_ReviewCitation"]
        self.assertNotIn("line_end", wire["properties"])
        count = wire["properties"]["line_count"]["anyOf"][0]
        self.assertEqual((count["minimum"], count["maximum"]), (1, 12))
        self.assertNotIn("line_count", BuildOutcomeCheck.model_fields)
        source = project()
        lines = [f"value = {n}\r\n" for n in range(1, 24)]
        source.files[0].content = "".join(lines)
        key = reviewed_outcome().outcome_id
        catalog = {key: {"criterion": "Final value", "paths": ["app.py"]}}
        for count in (1, 2, 12):
            with self.subTest(count=count):
                review = assessment(line_start=24 - count, line_count=count)
                validate_outcome_review(review, catalog, source)
                saved = CodeReviewAssessment.model_validate_json(
                    review.model_dump_json()
                )
                row = saved.outcome_checks[0]
                self.assertEqual((row.line_start, row.line_end), (24 - count, 23))
                self.assertEqual(row.quote, "".join(lines[-count:]).strip())
                self.assertNotIn("line_count", review.model_dump_json())
        for location in ({"line_start": 23}, {"quote": "value = 23"}):
            validate_outcome_review(assessment(**location), catalog, source)

    def test_bad_span_path_and_quote_cannot_become_evidence(self):
        for location in (
            {"line_count": 1},
            {"line_start": 0},
            {"line_start": True},
            {"line_start": 1, "line_end": 4, "line_count": 4},
            *({"line_start": 1, "line_count": n} for n in (0, 13, True, "2", 4.5)),
        ):
            with self.subTest(location=location), self.assertRaises(ValidationError):
                assessment(**location)
        key = reviewed_outcome().outcome_id
        catalog = {key: {"criterion": "Send success", "paths": ["app.py"]}}
        for location, reason in (
            ({"line_start": 5, "line_count": 2}, "Outside file"),
            ({"line_start": 2, "line_end": 1}, "Reversed range"),
            ({"line_end": 1}, "Missing start"),
            ({"path": "README.md", "line_start": 1}, "allowed paths"),
            ({"quote": "untrusted fabricated proof"}, "quote not found"),
        ):
            with (
                self.subTest(location=location),
                self.assertRaisesRegex(InvalidOutcomeCitations, reason),
            ):
                validate_outcome_review(assessment(**location), catalog, project())

    def test_missing_outcomes_appear_once_per_id_and_still_block_review(self):
        outcomes = {
            f"TASK-001-OUT-{n:03}": {"criterion": str(n), "paths": ["app.py"]}
            for n in range(1, 126)
        }
        assessment = CodeReviewAssessment(summary="Reviewed", verdict="ready")
        with self.assertRaises(InvalidOutcomeCitations) as caught:
            validate_outcome_review(assessment, outcomes, project())
        self.assertEqual(caught.exception.issues.keys(), outcomes.keys())
        for key in outcomes:
            self.assertEqual(str(caught.exception).count(key), 1)

    def test_overlapping_retry_windows_preserve_the_union_of_visible_lines(self):
        source = project()
        source.files[0].content = "".join(
            f"# source-{n:04} " + "x" * 60 + "\n" for n in range(1, 2_001)
        )
        rows = [
            reviewed_outcome().model_copy(
                update={
                    "outcome_id": f"TASK-001-OUT-{n:03}",
                    "line_start": n,
                    "line_end": n + 20,
                    "quote": None,
                }
            )
            for n in reversed(range(17, 57))
        ]
        assessment = CodeReviewAssessment(
            summary="Reviewed", verdict="ready", outcome_checks=rows
        )
        catalog = {
            row.outcome_id: {"criterion": row.outcome_id, "paths": ["app.py"]}
            for row in rows
        }
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        retry = _range_repair(request, SourceEvidence(source), assessment, catalog)
        self.assertFalse(retry.sources)
        text = retry.messages[0].text
        for n in range(1, 88):
            self.assertEqual(text.count(f"# source-{n:04} "), 1)
        self.assertNotIn("# source-0088 ", text)


class ScopedReviewTests(unittest.IsolatedAsyncioTestCase):
    async def test_scoped_retry_drops_the_old_snapshot_and_can_read_it_again(self):
        source = project()
        marker = "if not authorized: deny_access()"
        source.files.append(ProjectFile(path="permissions.py", content=marker))
        original = source.model_dump()
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        row = reviewed_outcome().model_dump(exclude_none=True, exclude={"quote"})
        peer = row | {"outcome_id": "TASK-001-OUT-002", "line_start": 4}
        catalog = {
            row["outcome_id"]: {
                "criterion": "Deny unauthorized requests",
                "paths": ["app.py", "permissions.py"],
            },
            peer["outcome_id"]: {"criterion": "Send success", "paths": ["app.py"]},
        }
        lookup = {"source_requests": {"reads": [{"path": "permissions.py"}]}}
        replies = iter(
            [
                lookup,
                {"outcome_checks": [row | {"line_start": 5, "line_count": 2}, peer]},
                lookup,
                {
                    "outcome_checks": [
                        row
                        | {
                            "path": "permissions.py",
                            "line_start": 1,
                            "line_count": 1,
                            "rationale": "Unauthorized requests are denied.",
                        }
                    ]
                },
            ]
        )

        async def generate(call):
            reply = {"summary": "Checked", "verdict": "ready"} | next(replies)
            return _agent_result(call.response_schema.model_validate(reply), "review")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        review = await review_build_outcomes(
            provider, request, catalog, SourceEvidence(source), lambda _: None
        )
        first, expanded, retry, reread = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertIn("line_count", first.messages[-1].text)
        self.assertIn(marker, expanded.messages[-1].text)
        text = "\n".join(message.text for message in retry.messages)
        self.assertIn("Outside file", text)
        self.assertIn("4| start(", text)
        self.assertNotIn(marker, text)
        self.assertNotIn(peer["outcome_id"], text)
        self.assertIn(marker, reread.messages[-1].text)
        self.assertEqual(review.outcome_checks[0].quote, marker)
        self.assertEqual(
            review.outcome_checks[1].quote, reviewed_outcome().quote.strip()
        )
        self.assertEqual(source.model_dump(), original)

    async def test_ordinary_retry_still_receives_its_source_observations(self):
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        provider = AsyncMock()
        requests = iter([{"reads": [{"path": "app.py"}]}, None, None])

        async def generate(call):
            reply = call.response_schema(
                summary="Checked", verdict="ready", source_requests=next(requests)
            )
            return _agent_result(reply, "review")

        provider.generate.side_effect = generate
        checker = AsyncMock(side_effect=[ValueError("Try again"), None])
        await SourceEvidence(project()).generate(provider, request, checker)
        observed = provider.generate.await_args_list[1].args[0].messages[-1]
        self.assertIn("start(", observed.text)
        self.assertIn(observed, provider.generate.await_args.args[0].messages)
