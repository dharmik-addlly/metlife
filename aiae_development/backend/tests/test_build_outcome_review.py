"""Review approval requires complete and correctly anchored source evidence."""

import json
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AISource
from core.v1.services.build.model_generation import review_candidate
from core.v1.services.build.outcome_review import (
    compact_review_json,
    delta_sources,
    open_repair_outcomes,
    review_build_outcomes,
    validate_outcome_review,
)
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import BuildBundle, BuildReview, TaskBuildExecution
from core.v1.services.build.source_evidence import INLINE_SOURCE_BUDGET, SourceEvidence
from core.v1.services.build.validation import files_hash
from model.api.v1.code_change import CodeReviewAssessment
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.test_build import project, reviewed_outcome, verification
from tests.test_build_resilience import check


class BuildOutcomeReviewTests(unittest.IsolatedAsyncioTestCase):
    def test_later_review_keeps_callers_and_current_citations(self):
        from core.v1.services.build.schemas import ProjectFile

        prior = project()
        prior.files.extend(
            [
                ProjectFile(path="shared.py", content="def helper(): pass\n"),
                ProjectFile(path="caller.py", content="import routes\n"),
                ProjectFile(path="notes.py", content="#Private note\n" * 500),
            ]
        )
        receipt = check().model_copy(update={"project_sha256": files_hash(prior.files)})
        review = BuildReview(
            attempt=receipt.attempt,
            project_sha256=receipt.project_sha256,
            assessment=CodeReviewAssessment(
                summary="Reviewed",
                verdict="ready",
                outcome_checks=[
                    reviewed_outcome().model_copy(update={"line_start": 4})
                ],
            ),
        )
        previous = BuildBundle(
            prompt_version="review",
            inputs=[],
            status="checks_passed",
            project=prior,
            verification=verification(),
            checks=[receipt],
            reviews=[review],
            model_calls=1,
            latency_ms=0,
            workspace_key="review",
        )
        current = prior.model_copy(deep=True)
        current.files.append(
            ProjectFile(path="routes.py", content="from shared import helper\n")
        )
        evidence = SourceEvidence(current, inline_budget=INLINE_SOURCE_BUDGET)
        seed = evidence.review_context(previous, {"routes.py"}, {"routes.py"})
        self.assertIsNotNone(seed)
        self.assertIn("import routes", seed)
        self.assertIn("def helper", seed)
        self.assertIn("4:  start(", seed)
        self.assertNotIn("#Private note", seed)
        self.assertEqual(evidence.line_counts["notes.py"], 500)
        prior.files[0].content += "# stale\n"
        self.assertIsNone(evidence.review_context(previous, {"routes.py"}, set()))

    async def test_test_finding_requires_test_source_and_business_requires_app(self):
        candidate = project()
        path = candidate.files[1].path
        candidate.tasks[0].paths.append(path)
        prior = BuildReview(
            attempt=0,
            project_sha256=files_hash(candidate.files),
            assessment=CodeReviewAssessment(
                summary="Missing coverage",
                verdict="needs_attention",
                findings=[
                    dict(
                        path=path,
                        severity="medium",
                        evidence="Missing assertion",
                        recommendation="Assert the returned status",
                    )
                ],
            ),
        )
        repairs = open_repair_outcomes((prior,), candidate)
        key = next(iter(repairs))
        self.assertEqual(repairs[key]["paths"], [path])
        app = reviewed_outcome()
        test = app.model_copy(
            update={
                "outcome_id": key,
                "path": path,
                "quote": "self.assertEqual(status[0],'200 OK')",
            }
        )
        wrong = app.model_copy(update={"outcome_id": key})
        wrong_business = test.model_copy(update={"outcome_id": app.outcome_id})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Reviewed", verdict="ready", outcome_checks=rows
                ),
                "review",
            )
            for rows in ([wrong_business, wrong], [app, wrong], [test])
        ]
        review, ready = await review_candidate(
            provider,
            initial_request(build_evidence()),
            candidate,
            check().model_copy(update={"project_sha256": prior.project_sha256}),
            verification(),
            repair_reviews=(prior,),
        )
        self.assertTrue(ready)
        self.assertEqual(review.assessment.outcome_checks, [test, app])
        business_retry = provider.generate.await_args_list[1].args[0]
        self.assertIn("def application", business_retry.messages[0].text)
        self.assertIn("self.assertEqual", business_retry.messages[0].text)
        retry = provider.generate.await_args.args[0]
        self.assertFalse(retry.sources)
        self.assertIn("self.assertEqual", retry.messages[0].text)
        self.assertNotIn("def application", retry.messages[0].text)
        self.assertFalse(open_repair_outcomes((prior, review), candidate))
        invalid = review.model_copy(deep=True)
        invalid.assessment.outcome_checks = [wrong]
        self.assertEqual(open_repair_outcomes((prior, invalid), candidate), repairs)

    async def test_review_links_named_developer_evidence_without_test_source(self):
        suite = verification(
            "def test_home(assert_developer_result):\n"
            "    assert_developer_result('backend.xml', 'test_record_privacy')\n"
            "    assert 'private verifier literal'\n"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Source review",
                verdict="ready",
                outcome_checks=[reviewed_outcome()],
            ),
            "source",
        )
        source = project()
        result = check()
        result.project_sha256 = files_hash(source.files)
        result.verification_sha256 = files_hash(suite.files)
        await review_candidate(
            provider, initial_request(build_evidence()), source, result, suite
        )
        request = provider.generate.await_args_list[0].args[0]
        self.assertIn("inspect the named test source", request.system_instruction)
        evidence = request.messages[0].text
        self.assertIn(
            '"required_developer_tests":{"TC-001":{"backend.xml":["test_record_privacy"]}}',
            evidence,
        )
        self.assertNotIn("private verifier literal", evidence)

    async def test_source_review_requires_real_pass_and_checks_new_findings(self):
        source, suite = project(), verification()
        request = initial_request(build_evidence())
        scope = TaskBuildExecution(
            task_id="TASK-001",
            title="Endpoint",
            requirement_ids=["REQ-001"],
            active_test_ids=["TC-001"],
            completed_task_ids=[],
            pending_test_ids=[],
        )
        request = replace(
            request,
            sources=(
                *request.sources,
                AISource(
                    uuid4(),
                    "task.json",
                    "build_task_scope",
                    "application/json",
                    scope.model_dump_json(),
                ),
            ),
        )
        initial = CodeReviewAssessment(
            summary="Source evidence",
            verdict="ready",
            outcome_checks=[reviewed_outcome()],
        )
        delta = CodeReviewAssessment(
            summary="Browser evidence",
            verdict="ready",
            findings=[
                dict(
                    path="app.py",
                    severity="medium",
                    evidence="Missing control",
                    recommendation="Restore the approved action.",
                )
            ],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(initial, "source"),
            _agent_result(delta, "delta"),
            _agent_result(initial, "fresh"),
        ]
        draft, ready = await review_candidate(provider, request, source, None, suite)
        self.assertFalse(ready)
        self.assertEqual(draft.attempt, -1)
        provisional = provider.generate.await_args.args[0]
        self.assertNotIn(scope.model_dump_json(), provisional.system_instruction)
        self.assertEqual(
            [
                s.content
                for s in provisional.sources
                if s.category == "build_task_scope"
            ],
            [scope.model_dump_json()],
        )
        self.assertIn("Source-only review", provisional.messages[0].text)
        self.assertIn(
            "Pending execution alone is a limitation", provisional.system_instruction
        )
        self.assertIn(
            "Final qualification also requires real passing checks",
            provisional.system_instruction,
        )
        result = check()
        result.project_sha256 = files_hash(source.files)
        result.verification_sha256 = files_hash(suite.files)
        reviewed, ready = await review_candidate(
            provider, request, source, result, suite, source_review=draft
        )
        self.assertFalse(ready)
        self.assertEqual(reviewed.assessment.findings, delta.findings)
        self.assertEqual(reviewed.assessment.outcome_checks, initial.outcome_checks)
        self.assertIn(
            "Source assessment", provider.generate.await_args.args[0].messages[-1].text
        )
        literal = reviewed_outcome().quote
        self.assertIn(literal, provider.generate.await_args.args[0].messages[-1].text)
        row = draft.assessment.outcome_checks[0]
        app = next(file for file in source.files if file.path == row.path)
        row.line_start = app.content.splitlines().index(literal) + 1
        provider.generate.side_effect = [_agent_result(delta, "delta")]
        checked, _ = await review_candidate(
            provider, request, source, result, suite, source_review=draft
        )
        message = provider.generate.await_args.args[0].messages[-1].text
        self.assertNotIn(literal.strip(), message)
        self.assertIn(f'"line_start":{row.line_start}', message)
        self.assertIn(row.rationale, message)
        self.assertEqual(checked.assessment.outcome_checks[0].quote, literal.strip())
        # Neither an unchanged task ID nor unchanged file bytes can authorize
        # a delta when scope or approved obligations changed since source review.
        for category in ("implementation_plan", "build_task_scope"):
            changed = []
            for item in request.sources:
                if item.category == category:
                    body = json.loads(item.content)
                    if category == "implementation_plan":
                        body["plan"]["tasks"][0]["acceptance_criteria"][0] = (
                            "Deny after the reviewer loses access."
                        )
                    else:
                        body["pending_test_ids"] = ["TC-002"]
                    item = replace(item, content=json.dumps(body))
                changed.append(item)
            provider.generate.side_effect = [_agent_result(initial, "full review")]
            await review_candidate(
                provider,
                replace(request, sources=tuple(changed)),
                source,
                result,
                suite,
                source_review=draft,
            )
            self.assertNotIn(
                "Source assessment",
                provider.generate.await_args.args[0].messages[0].text,
            )
        provider.generate.side_effect = [_agent_result(initial, "full review")]
        source.files[0].content += "\n# new source"
        result.project_sha256 = files_hash(source.files)
        _, ready = await review_candidate(
            provider, request, source, result, suite, source_review=draft
        )
        self.assertTrue(ready)
        self.assertNotIn(
            "Source assessment", provider.generate.await_args.args[0].messages[-1].text
        )

    async def test_delta_prefetches_checked_lines_once_and_allows_other_reads(self):
        source, suite = project(), verification()
        request = initial_request(build_evidence())
        scope = TaskBuildExecution(
            task_id="TASK-001",
            title="Endpoint",
            requirement_ids=["REQ-001"],
            active_test_ids=["TC-001"],
            completed_task_ids=[],
            pending_test_ids=[],
        )
        sources = []
        for item in request.sources:
            if item.category == "implementation_plan":
                plan = json.loads(item.content)
                plan["plan"]["tasks"][0]["acceptance_criteria"] = [
                    "Send the status",
                    "Return the response",
                ]
                item = replace(item, content=json.dumps(plan))
            sources.append(item)
        sources.append(
            AISource(
                uuid4(),
                "task.json",
                "build_task_scope",
                "application/json",
                scope.model_dump_json(),
            )
        )
        request = replace(request, sources=tuple(sources))
        initial = CodeReviewAssessment(
            summary="Source review",
            verdict="ready",
            outcome_checks=[
                reviewed_outcome().model_copy(update={"line_start": 4, "line_end": 5}),
                reviewed_outcome().model_copy(
                    update={"outcome_id": "TASK-001-OUT-002", "line_start": 5}
                ),
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(initial, "source")
        draft, _ = await review_candidate(provider, request, source, None, suite)
        result = check()
        result.project_sha256 = files_hash(source.files)
        result.verification_sha256 = files_hash(suite.files)

        async def reconcile(sent):
            message = sent.messages[0].text
            self.assertIn("4:  start('200 OK', [])", message)
            self.assertEqual(message.count("5:  return [b'ok']"), 1)
            self.assertNotIn("Serve a minimal test endpoint", message)
            response = dict(summary="Actual checks", verdict="ready")
            if len(sent.messages) == 1:
                response["source_requests"] = dict(
                    reads=[dict(path="app.py", start_line=1, line_count=1)]
                )
            else:
                self.assertIn("Serve a minimal test endpoint", sent.messages[1].text)
            return _agent_result(sent.response_schema.model_validate(response), "delta")

        provider.generate.side_effect = reconcile
        reviewed, ready = await review_candidate(
            provider, request, source, result, suite, source_review=draft
        )
        self.assertTrue(ready)
        self.assertEqual(
            reviewed.assessment.outcome_checks, draft.assessment.outcome_checks
        )
        self.assertEqual(provider.generate.await_count, 3)

    def test_delta_keeps_permission_checks_and_all_prior_steps_inline(self):
        def case(n):
            return (
                f"## TC-{n:03} · Save permission {n}\n\n"
                "- **Requirements:** REQ-001\n"
                f"- **Scenarios:** REQ-001-SC-{n:02}\n"
                "- **Category:** permission\n- **Mandatory:** Yes\n"
                "- **Audience:** technical\n- **Preconditions:**\n"
                "- An assigned reviewer has the page open.\n"
                "- **Steps:**\n1. Revoke the grant.\n2. Save from the open page.\n"
                f"- **Expected result:** Deny {n} and preserve saved data.\n\n"
            )

        content = "".join(case(n) for n in range(1, 7))
        baseline = AISource(
            uuid4(), "cases.md", "test_case_baseline", "text/markdown", content
        )
        current = {"TC-003"}
        executed = {f"TC-{n:03}" for n in range(1, 7)}
        (compact,) = delta_sources((baseline,), current, executed)
        self.assertLess(len(compact.content), len(content))
        inline, prior = compact.content.split("\nRegression cases in column order:\n")
        self.assertEqual(inline, case(3))
        table = json.loads(prior)
        rows = [dict(zip(table["columns"], row, strict=True)) for row in table["rows"]]
        self.assertEqual({row["case_id"] for row in rows}, executed - current)
        for row in rows:
            n = int(row["case_id"][-3:])
            self.assertEqual(row["scenario_ids"], [f"REQ-001-SC-{n:02}"])
            self.assertEqual(row["category"], "permission")
            self.assertTrue(row["mandatory"])
            self.assertEqual(
                row["preconditions"], ["An assigned reviewer has the page open."]
            )
            self.assertEqual(
                row["steps"], ["Revoke the grant.", "Save from the open page."]
            )
            self.assertEqual(
                row["expected_result"], f"Deny {n} and preserve saved data."
            )
        self.assertEqual(baseline.content, content)
        self.assertEqual(
            delta_sources((baseline,), current, executed - {"TC-001"}), (baseline,)
        )
        extra = replace(
            baseline,
            content=content.replace(
                "- **Mandatory:** Yes",
                "- **Mandatory:** Yes\n- **Audit:** Record denial",
                1,
            ),
        )
        self.assertEqual(delta_sources((extra,), current, executed), (extra,))

    def test_delta_native_records_keep_repeated_names_and_execution_classes(self):
        rows = [
            {"name": "test_permissions", "class": f"report_{index}"}
            for index in range(12)
        ]
        original = json.dumps({"native_reports": {"app.xml": {"executed_cases": rows}}})
        compact = compact_review_json(original)
        self.assertLess(len(compact), len(original))
        table = json.loads(compact)["native_reports"]["app.xml"]["executed_cases"]
        self.assertEqual(
            [dict(zip(table["columns"], r, strict=True)) for r in table["rows"]], rows
        )

    async def test_broad_review_inlines_source_when_rereading_inputs_costs_more(self):
        source = project()
        source.files[0].content += "# context\n" * 10000 + "# final marker\n"
        request = initial_request(build_evidence())
        scope = TaskBuildExecution(
            task_id="TASK-001",
            title="Endpoint",
            requirement_ids=["REQ-001"],
            active_test_ids=["TC-001"],
            completed_task_ids=[],
            pending_test_ids=[],
        )
        sources = []
        for item in request.sources:
            if item.category == "implementation_plan":
                plan = json.loads(item.content)
                plan["plan"]["tasks"][0]["acceptance_criteria"] = [
                    f"Outcome {n}" for n in range(5)
                ]
                item = replace(item, content=json.dumps(plan))
            if item.category == "context_package":
                item = replace(item, content="Approved rules. " * 12000)
            sources.append(item)
        sources.append(
            AISource(
                uuid4(),
                "task.json",
                "build_task_scope",
                "application/json",
                scope.model_dump_json(),
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Reviewed",
                verdict="ready",
                outcome_checks=[
                    reviewed_outcome().model_copy(
                        update={"outcome_id": f"TASK-001-OUT-{n:03}"}
                    )
                    for n in range(1, 6)
                ],
            ),
            "review",
        )
        _, ready = await review_candidate(
            provider,
            replace(request, sources=tuple(sources)),
            source,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        provider.generate.assert_awaited_once()
        self.assertIn(
            "# final marker", provider.generate.await_args.args[0].messages[0].text
        )

        # A provisional review spanning more than a batch of files can pay
        # for two more complete prompts. Small post-check reviews stay scoped.
        source.files[0].content += "x" * 125_000 + "\n# last line\n"
        # The context package is paged. Only inline obligations count
        # toward the cost of repeating a prompt.
        sources = [
            replace(item, content="Approved requirements. " * 9000)
            if item.category == "requirement_baseline"
            else item
            for item in sources
        ]
        for n in range(12):
            path = f"module_{n}.py"
            source.files.append(
                source.files[0].model_copy(update={"path": path, "content": "pass\n"})
            )
            source.tasks[0].paths.append(path)
        for checked in (None, check()):
            _, ready = await review_candidate(
                provider,
                replace(request, sources=tuple(sources)),
                source,
                checked,
                verification(),
            )
            self.assertEqual(ready, checked is not None)
            message = provider.generate.await_args.args[0].messages[0].text
            self.assertEqual("# last line" in message, checked is None)

        # On a full cumulative review, two batches of reads would resend
        # more evidence than the entire numbered application.
        for i, item in enumerate(sources):
            if item.category == "implementation_plan":
                plan = json.loads(item.content)
                plan["plan"]["tasks"][0]["acceptance_criteria"] = [
                    f"Outcome {n}" for n in range(30)
                ]
                sources[i] = replace(item, content=json.dumps(plan))
        rows = [
            reviewed_outcome().model_copy(update={"outcome_id": f"TASK-001-OUT-{n:03}"})
            for n in range(1, 31)
        ]
        provider.generate.return_value = _agent_result(
            CodeReviewAssessment(
                summary="Reviewed", verdict="ready", outcome_checks=rows
            ),
            "review",
        )
        assessment, ready = await review_candidate(
            provider,
            replace(request, sources=tuple(sources)),
            source,
            check(),
            verification(),
        )
        self.assertTrue(ready)
        self.assertEqual(len(assessment.assessment.outcome_checks), len(rows))
        self.assertIn(
            "# last line", provider.generate.await_args.args[0].messages[0].text
        )

    async def test_multiple_invalid_ranges_share_one_focused_repair(self):
        source = project()
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        first = reviewed_outcome()
        second = first.model_copy(update={"outcome_id": "TASK-001-OUT-002"})
        rows = [first, second]
        bad = [
            row.model_copy(update={"line_start": 500, "quote": None}) for row in rows
        ]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Checked", verdict="ready", outcome_checks=checks
                ),
                "assessment",
            )
            for checks in (bad, rows)
        ]
        outcomes = {
            row.outcome_id: {"criterion": "Send success", "paths": ["app.py"]}
            for row in rows
        }
        result = await review_build_outcomes(
            provider, request, outcomes, SourceEvidence(source), lambda _: None
        )
        self.assertEqual(result.outcome_checks, rows)
        self.assertEqual(provider.generate.await_count, 2)
        retry = provider.generate.await_args.args[0]
        self.assertFalse(retry.sources)
        self.assertEqual(retry.thinking_level, "medium")
        self.assertIn("4| start(", retry.messages[0].text)
        self.assertNotIn("test_smoke", retry.messages[0].text)

    async def test_oversized_citation_repair_reads_a_window_of_the_cited_file(self):
        source = project()
        app = next(file for file in source.files if file.path == "app.py")
        app.content += "# unused line\n" * INLINE_SOURCE_BUDGET
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        row = reviewed_outcome()
        bad = row.model_copy(update={"line_start": 4, "line_end": 25, "quote": None})
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(
                CodeReviewAssessment(
                    summary="Checked", verdict="ready", outcome_checks=[check]
                ),
                "assessment",
            )
            for check in (bad, row)
        ]
        result = await review_build_outcomes(
            provider,
            request,
            {row.outcome_id: {"criterion": "Send success", "paths": ["app.py"]}},
            SourceEvidence(source),
            lambda _: None,
        )
        retry = provider.generate.await_args.args[0]
        self.assertFalse(retry.sources)
        self.assertIn("4:  start(", retry.messages[0].text)
        self.assertLess(len(retry.messages[0].text), 5000)
        self.assertEqual(result.outcome_checks, [row])

    async def test_invalid_range_can_move_to_another_allowed_file_and_keeps_peers(
        self,
    ):
        source = project()
        evidence = SourceEvidence(source, inline_budget=INLINE_SOURCE_BUDGET)
        request = replace(
            initial_request(build_evidence()), response_schema=CodeReviewAssessment
        )
        valid = reviewed_outcome()
        peer = valid.model_copy(update={"outcome_id": "TASK-001-OUT-002"})
        bad = valid.model_copy(
            update={"quote": None, "line_start": 91, "path": "README.md"}
        )
        corrected = bad.model_copy(update={"line_start": 4, "path": "app.py"})
        initial = CodeReviewAssessment(
            summary="Checked",
            verdict="ready",
            limitations=["No mobile check"],
            outcome_checks=[bad, peer],
        )
        repaired = CodeReviewAssessment(
            summary="Verified", verdict="ready", outcome_checks=[corrected]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(initial, "first"),
            _agent_result(repaired, "repair"),
        ]
        outcomes = {
            row.outcome_id: {"criterion": name, "paths": ["app.py", "README.md"]}
            for row, name in [(valid, "Send HTTP 200"), (peer, "Send success")]
        }
        result = await review_build_outcomes(
            provider, request, outcomes, evidence, lambda _: None
        )
        retry = provider.generate.await_args_list[1].args[0]
        body = " ".join(m.text for m in retry.messages)
        self.assertFalse(retry.sources)
        self.assertIn("Send HTTP 200", body)
        self.assertIn("4| start(", body)
        self.assertIn("README.md", body)
        self.assertNotIn("test_smoke", body)
        self.assertNotIn(peer.outcome_id, body)
        self.assertEqual(result.limitations, initial.limitations)
        self.assertEqual(result.outcome_checks[1], peer)
        self.assertEqual(result.outcome_checks[0].quote, valid.quote.strip())

    def test_review_requests_can_batch_twelve_reads_and_reject_unbounded_requests(self):
        from core.v1.services.build.source_evidence import SourceRequests

        reads = [{"path": f"app{i}.py"} for i in range(12)]
        self.assertEqual(len(SourceRequests.model_validate({"reads": reads}).reads), 12)
        with self.assertRaises(ValueError):
            SourceRequests.model_validate({"reads": reads + [reads[0]]})

    def test_catalog_shares_only_identical_path_lists(self):
        from core.v1.services.build.outcome_review import _outcome_catalog

        original = {
            f"TASK-001-OUT-{i:03d}": {
                "criterion": f"Behavior {i}",
                "paths": ["a.py", "b.py"],
            }
            for i in range(1, 4)
        }
        original["TASK-002-OUT-001"] = {"criterion": "Other", "paths": ["b.py"]}
        paths, rows = _outcome_catalog(original)
        self.assertEqual(len(paths), 2)
        self.assertEqual(list(rows), list(original))
        for key, row in rows.items():
            self.assertEqual(paths[row["path_group"]], original[key]["paths"])
            self.assertEqual(row["criterion"], original[key]["criterion"])

    def test_task_links_real_source_changes_only_to_existing_current_mapping(self):
        from core.v1.services.build.outcome_review import link_task_edits
        from core.v1.services.build.schemas import ProjectFile

        baseline = project()
        candidate = project(500)
        active = candidate.tasks[0].model_copy(
            update={"task_id": "TASK-002", "paths": ["schema.sql"]}
        )
        candidate.tasks.append(active)
        candidate.files.extend(
            ProjectFile(path=path, content="new")
            for path in (
                "schema.sql",
                "ui/Page.tsx",
                "ui/Page.test.tsx",
                "tests/helper.py",
                "seed.py",
                "prototype.html",
            )
        )
        linked = link_task_edits(
            candidate, baseline, "TASK-002", frozenset({"seed.py"})
        )
        self.assertEqual(linked.tasks[1].paths, ["schema.sql", "app.py", "ui/Page.tsx"])
        self.assertEqual(linked.tasks[0], baseline.tasks[0])
        self.assertEqual(active.paths, ["schema.sql"])
        self.assertEqual(files_hash(linked.files), files_hash(candidate.files))
        self.assertIs(
            link_task_edits(linked, baseline, "TASK-002", frozenset({"seed.py"})),
            linked,
        )
        self.assertIs(
            link_task_edits(candidate, baseline, "TASK-003", frozenset()), candidate
        )

    async def test_same_source_carries_prior_outcome_but_changed_code_reviews_both(
        self,
    ):
        await self._exercise_review_reuse()

    async def test_unrelated_minor_finding_survives_focused_review(self):
        await self._exercise_review_reuse(minor=True)

    async def _exercise_review_reuse(self, minor=False):
        prior_project = project()
        current_project = prior_project.model_copy(deep=True)
        current_project.tasks.append(
            prior_project.tasks[0].model_copy(
                update={
                    "task_id": "TASK-002",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )
        request = initial_request(
            build_evidence(
                requirements={
                    "REQ-001": "Serve the homepage.",
                    "REQ-002": "Keep it accessible.",
                },
                cases={
                    "TC-001": "REQ-001: GET / succeeds.",
                    "TC-002": "REQ-002: GET / is accessible.",
                },
            )
        )
        suite = verification()
        suite.cases.append(
            suite.cases[0].model_copy(
                update={
                    "test_id": "TC-002",
                    "test_name": "test_accessible",
                    "requirement_ids": ["REQ-002"],
                }
            )
        )

        def scoped(task, completed, cases):
            scope = TaskBuildExecution(
                task_id=task,
                title=task,
                requirement_ids=["REQ-001"],
                completed_task_ids=completed,
                active_test_ids=cases,
                pending_test_ids=sorted({"TC-001", "TC-002"} - set(cases)),
            )
            return replace(
                request,
                sources=(
                    *request.sources,
                    AISource(
                        artifact_id=uuid4(),
                        display_name="build-task-scope.json",
                        category="build_task_scope",
                        media_type="application/json",
                        content=scope.model_dump_json(),
                    ),
                ),
            )

        def checked(candidate, ids):
            return check().model_copy(
                update={
                    "project_sha256": files_hash(candidate.files),
                    "verification_sha256": files_hash(suite.files),
                    "runtime_sha256": "runtime",
                    "executor_sha256": "executor",
                    "executed_test_ids": ids,
                }
            )

        first = reviewed_outcome()
        second = first.model_copy(update={"outcome_id": "TASK-002-OUT-001"})
        capture = AISource(
            artifact_id=uuid4(),
            display_name="Application entry capture",
            category="visual_review_application",
            media_type="image/jpeg",
            content=b"capture",
        )
        self.enterContext(
            patch(
                "core.v1.services.build.model_generation.visual_review_sources",
                return_value=(capture,),
            )
        )
        visual = Path("attempt-0/visual-review.json")
        provider = AsyncMock()

        def response(rows):
            return _agent_result(
                CodeReviewAssessment(
                    summary="Reviewed",
                    verdict="ready",
                    outcome_checks=rows,
                ),
                "review",
            )

        provider.generate.side_effect = [
            response([first]),
            response([second]),
            _agent_result(
                CodeReviewAssessment(
                    summary="Found a regression in prior behavior",
                    verdict="ready",
                    outcome_checks=[second],
                    findings=[
                        {
                            "path": "app.py",
                            "severity": "medium",
                            "evidence": "The previous route still exposes stale state.",
                            "recommendation": "Correct the previous route.",
                        }
                    ],
                ),
                "review",
            ),
            response([first, second]),
        ]
        prior_check = checked(prior_project, ["TC-001"])
        review, ready = await review_candidate(
            provider,
            scoped("TASK-001", [], ["TC-001"]),
            prior_project,
            prior_check,
            suite,
            visual_evidence=visual,
        )
        self.assertTrue(ready)
        if minor:
            from model.api.v1.code_change import CodeReviewFinding

            review.assessment.findings.append(
                CodeReviewFinding(
                    severity="low",
                    path="README.md",
                    evidence="Outdated usage note",
                    recommendation="Update the example.",
                )
            )
        previous = BuildBundle(
            prompt_version="review",
            inputs=[],
            status="checks_passed",
            project=prior_project,
            verification=suite,
            checks=[prior_check],
            reviews=[review],
            model_calls=1,
            latency_ms=0,
            workspace_key="review",
        )
        current_request = scoped("TASK-002", ["TASK-001"], ["TC-001", "TC-002"])
        result = checked(current_project, ["TC-001", "TC-002"])
        carried, ready = await review_candidate(
            provider,
            current_request,
            current_project,
            result,
            suite,
            previous=previous,
            visual_evidence=visual,
        )
        self.assertTrue(ready)
        self.assertEqual(carried.reused_outcome_ids, [first.outcome_id])
        self.assertEqual(carried.assessment.outcome_checks, [first, second])
        self.assertEqual(carried.assessment.findings, review.assessment.findings)
        sent = provider.generate.call_args.args[0]
        self.assertIn(capture, sent.sources)
        self.assertNotIn(first.outcome_id, sent.messages[-1].text)
        self.assertIn(second.outcome_id, sent.messages[-1].text)

        blocked, ready = await review_candidate(
            provider,
            current_request,
            current_project,
            result,
            suite,
            previous=previous,
            visual_evidence=visual,
        )
        self.assertFalse(ready)
        self.assertEqual(blocked.assessment.verdict, "needs_attention")
        self.assertEqual(blocked.reused_outcome_ids, [])

        current_project.files[0].content += "\n# changed application source\n"
        full, ready = await review_candidate(
            provider,
            current_request,
            current_project,
            checked(current_project, ["TC-001", "TC-002"]),
            suite,
            previous=previous,
            visual_evidence=visual,
        )
        self.assertTrue(ready)
        self.assertEqual(full.reused_outcome_ids, [])
        sent = provider.generate.call_args.args[0]
        self.assertIn(first.outcome_id, sent.messages[-1].text)
        self.assertIn("+# changed application source", sent.messages[0].text)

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

    async def test_large_fixed_evidence_expands_source_in_the_first_continuation(self):
        candidate = project()
        candidate.files[0].content += "\n" + "# Additional source\n" * 120
        request = initial_request(build_evidence())
        request = replace(
            request,
            sources=(
                *request.sources,
                AISource(
                    artifact_id=uuid4(),
                    display_name="supplement.txt",
                    category="context_package",
                    media_type="text/plain",
                    content="Approved evidence. " * 2000,
                ),
            ),
        )

        async def generate(current):
            data = {"summary": "Reviewed", "verdict": "ready"}
            if provider.generate.await_count == 1:
                data["source_requests"] = {
                    "reads": [{"path": "app.py", "start_line": 61}]
                }
            else:
                self.assertIn("Complete numbered source", current.messages[-1].text)
                self.assertNotIn("61: # Additional source", current.messages[-1].text)
                data["outcome_checks"] = [reviewed_outcome()]
            return _agent_result(current.response_schema.model_validate(data), "review")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        _, ready = await review_candidate(
            provider, request, candidate, check(), verification()
        )
        self.assertTrue(ready)
        self.assertEqual(provider.generate.await_count, 2)

    def test_rechecking_a_missing_outcome_does_not_repeat_the_finding(self):
        row = reviewed_outcome().model_copy(update={"status": "missing", "quote": None})
        assessment = CodeReviewAssessment(
            summary="Pending", verdict="needs_attention", outcome_checks=[row]
        )
        catalog = {
            row.outcome_id: {"criterion": "Show the report", "paths": ["app.py"]}
        }
        for _ in range(3):
            validate_outcome_review(assessment, catalog, project())
        self.assertEqual(len(assessment.findings), 1)
        self.assertIn(row.outcome_id, assessment.findings[0].evidence)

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
                self.assertFalse(requests[1].sources)
                self.assertFalse(requests[2].sources)
                self.assertNotIn("test_endpoint", requests[1].messages[0].text)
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
