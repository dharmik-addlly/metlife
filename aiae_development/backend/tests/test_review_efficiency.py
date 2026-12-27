"""Exercise local plan revisions, invalidation boundaries and the real review gate."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import UUID

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    InvalidReviewResponseError,
    QualityReviewError,
    review_artifact,
)
from core.v1.services.agents.runtime.quality_review_models import (
    ArtifactQualityReview,
    DecisionCheck,
    ReviewFinding,
    SubjectReview,
)
from core.v1.services.planning.drafting import (
    _expand_outcomes,
    _ledger_text,
    _outcomes,
    _plan_review_subjects,
)
from core.v1.services.planning.review_scope import PlanReview
from core.v1.services.planning.revisions import task_revision_request
from core.v1.services.planning.schemas import TaskPlan
from core.v1.services.prototype.draft_cache import reviewed_draft
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
)
from scripts.benchmark_review_loop import Reviewer, fixture, sample
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result


class ReviewEfficiencyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.plan, baseline, self.ledger = fixture(8)
        self.source = AISource(
            UUID(int=1),
            "requirements.md",
            "requirement_baseline",
            "text/plain",
            baseline,
        )
        self.request = AIRequest(
            "Audit plan.", (), (self.source,), TaskPlan, "script", "probe", "medium"
        )
        self.subjects = _plan_review_subjects(self.plan, self.ledger, [])
        self.reply = SubjectReview(
            coverage=[
                dict(
                    evidence=key,
                    status="covered",
                    explanation="Task implements this outcome.",
                )
                for key in self.subjects
            ],
            findings=[],
            decision_checks=[],
        )
        self.verdict = self.reply.expand()

    def pending(self, *, evidence=None, supplemental=(), change=None):
        after = self.plan.model_copy(deep=True)
        after.tasks[0].description = "Updated report behavior."
        if change:
            change(after)
        return PlanReview(self.plan, self.subjects, (), self.verdict).pending(
            after,
            self.subjects,
            supplemental,
            self.request.sources if evidence is None else evidence,
        )

    def test_transitive_peers_and_other_failed_rows_stay_in_scope(self):
        self.plan.tasks[1].depends_on = ["TASK-001"]
        self.plan.tasks[1].shared_writes = ["report-schema"]
        self.plan.tasks[2].shared_writes = ["Report-Schema"]
        self.plan.tasks[2].data_references = self.plan.tasks[3].data_references = [
            "inventory"
        ]
        self.plan.tasks[4].test_ids = self.plan.tasks[3].test_ids = ["TC-009"]
        self.verdict.coverage[10].status = "unsupported"
        self.assertEqual(list(self.pending()), list(self.subjects)[:12])

    def test_baseline_reference_and_removed_task_reference_still_connect(self):
        self.plan.tasks[0].description = "Read TASK-003."
        source = replace(
            self.source,
            content=self.source.content.replace("report 1 ", "report 1 per REQ-002 "),
        )
        self.assertEqual(
            list(self.pending(evidence=(source,))), list(self.subjects)[:6]
        )

    def test_unknown_or_global_changes_require_every_row(self):
        self.assertEqual(self.pending(evidence=()), self.subjects)
        self.assertEqual(self.pending(supplemental=(self.source,)), self.subjects)
        self.assertEqual(
            self.pending(change=lambda p: p.tasks.reverse()), self.subjects
        )
        self.assertEqual(
            self.pending(change=lambda p: p.tasks[1].depends_on.append("TASK-001")),
            self.subjects,
        )
        self.assertEqual(
            self.pending(change=lambda p: p.open_decisions.append("Choose an owner")),
            self.subjects,
        )
        self.verdict.findings.append(
            ReviewFinding(
                location="summary",
                evidence="General",
                issue="Scope",
                correction="Narrow it",
                severity="material",
                confidence="high",
            )
        )
        self.assertEqual(self.pending(), self.subjects)

    def test_incomplete_or_ambiguous_prior_judgments_require_full_review(self):
        self.verdict.coverage.append(self.verdict.coverage[0])
        self.assertEqual(self.pending(), self.subjects)
        self.verdict.coverage.pop()
        self.verdict.coverage.pop()
        self.assertEqual(self.pending(), self.subjects)
        self.verdict = self.reply.expand()
        self.verdict.decision_checks.append(
            DecisionCheck(
                pending_decision="Approval",
                candidate_assertion="Granted",
                candidate_location="summary",
                status="unsupported",
                explanation="Undecided",
            )
        )
        self.assertEqual(self.pending(), self.subjects)

    async def test_compact_verdict_is_bound_and_counted_as_an_audit(self):
        source = AsyncMock()
        source.generate.return_value = _agent_result(self.reply, "r")
        journal = WorkflowObservations()
        result = await review_artifact(
            ObservedProvider(source, journal),
            self.request,
            self.plan,
            coverage_subjects=self.subjects,
        )
        self.assertIs(source.generate.call_args.args[0].response_schema, SubjectReview)
        self.assertEqual(journal.rows[0]["step"], "ArtifactQualityReview")
        self.assertEqual(journal.rows[0]["covered_items"], 16)
        for row in result.output.coverage:
            self.assertEqual(
                (row.candidate_location, row.candidate_quote),
                self.subjects[row.evidence],
            )

    async def test_named_checks_skip_repeating_host_proof_but_mixed_checks_keep_it(
        self,
    ):
        source = AsyncMock()
        source.generate.return_value = _agent_result(self.reply, "r")
        settings = dict(
            coverage_subjects=self.subjects,
            require_candidate_quotes=True,
            enforce_source_inventory=False,
            review_instruction="Check the given items and their shared decisions.",
        )
        result = await review_artifact(source, self.request, self.plan, **settings)
        sent = source.generate.call_args.args[0]
        self.assertIs(sent.response_schema, SubjectReview)
        self.assertNotIn("Candidate field references:", str(sent.messages))
        for row in result.output.coverage:
            self.assertEqual(
                (row.candidate_location, row.candidate_quote),
                self.subjects[row.evidence],
            )
        with self.assertRaises(InvalidReviewResponseError):
            await review_artifact(
                source,
                self.request,
                self.plan,
                **settings,
                required_coverage_ids={"MISSING-001"},
                retry_invalid_response=False,
            )
        self.assertIs(
            source.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_compact_duplicate_rechecks_only_the_ambiguous_claim(self):
        duplicate = self.reply.model_copy(deep=True)
        duplicate.coverage.append(duplicate.coverage[0].model_copy())
        first, second = self.verdict.coverage[:2]
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(duplicate, "r"),
            _agent_result({"corrections": [], "missing_coverage": [first]}, "p"),
        ]
        result = await review_artifact(
            provider,
            self.request,
            self.plan,
            coverage_subjects=self.subjects,
            resume_coverage=True,
        )
        initial, patch = (c.args[0] for c in provider.generate.await_args_list)
        self.assertIs(initial.response_schema, SubjectReview)
        self.assertEqual(initial.coverage_subject_ids, tuple(self.subjects))
        self.assertEqual(patch.response_schema.__name__, "ReviewCoveragePatch")
        self.assertIn(first.evidence, patch.messages[-1].text)
        self.assertNotIn(second.evidence, patch.messages[-1].text)
        self.assertCountEqual(
            [r.evidence for r in result.output.coverage], self.subjects
        )
        for row in result.output.coverage:
            self.assertEqual(
                (row.candidate_location, row.candidate_quote),
                self.subjects[row.evidence],
            )

    async def test_unassigned_subject_gets_specific_feedback_without_echoing_it(self):
        bad = self.reply.model_copy(deep=True)
        bad.coverage[0].evidence += " provider-supplied cue"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(bad, "r"),
            _agent_result(self.reply, "p"),
        ]
        await review_artifact(
            provider, self.request, self.plan, coverage_subjects=self.subjects
        )
        initial, retry = (c.args[0] for c in provider.generate.await_args_list)
        self.assertNotEqual(initial.messages, retry.messages)
        self.assertIn("listed key exactly once", retry.messages[-1].text)
        self.assertNotIn("provider-supplied cue", str(retry.messages))

    async def test_missing_duplicate_and_invented_verdicts_cannot_pass(self):
        for key in (None, "OBL-002", "OBL-999"):
            with self.subTest(key=key):
                bad = self.reply.model_copy(deep=True)
                if key:
                    bad.coverage[0].evidence = key
                else:
                    bad.coverage.pop()
                source = AsyncMock()
                source.generate.return_value = _agent_result(bad, "r")
                with self.assertRaises(InvalidReviewResponseError):
                    await review_artifact(
                        source, self.request, self.plan, coverage_subjects=self.subjects
                    )

    async def test_saved_plan_repairs_keep_only_verdicts_bound_to_unchanged_inputs(
        self,
    ):
        for changed in (False, True):
            storage = MemoryArtifactStorage()
            provider = Reviewer(
                self.plan, ["Show and export only filtered report 1 rows."]
            )
            extra = ()

            async def run(extra, provider=provider, storage=storage):
                return await reviewed_draft(
                    provider,
                    self.request,
                    lambda _: None,
                    "Audit.",
                    [],
                    None,
                    storage=storage,
                    stage="planning",
                    max_attempts=1,
                    coverage_subjects=lambda _: self.subjects,
                    review_sources=lambda: extra,
                )

            with self.assertRaises(QualityReviewError):
                await run(extra)
            if changed:
                extra = (self.source,)
            repaired = await run(extra)
            self.assertEqual(
                repaired.tasks[0].description,
                "Show and export only filtered report 1 rows.",
            )
            self.assertEqual(provider.rows, [16, 16 if changed else 2])

    async def test_cycle_skips_only_a_known_failure(self):
        metrics = await sample(8, True)
        self.assertEqual(metrics["review_rows"], [16, 2, 2])
        self.assertTrue(metrics["exact_result"])
        self.assertEqual(sum(metrics["calls"].values()), 7)

    async def test_a_second_recurrence_stops_without_another_verdict(self):
        first = self.plan.tasks[0].description
        provider = Reviewer(self.plan, ["Wrong.", first, "Wrong."])
        with self.assertRaises(QualityReviewError):
            await reviewed_draft(
                provider,
                self.request,
                lambda _: None,
                "Audit.",
                [],
                None,
                stage="planning",
                max_attempts=5,
                coverage_subjects=lambda _: self.subjects,
            )
        self.assertEqual(provider.rows, [16, 2])

    async def test_same_candidate_with_new_evidence_is_reviewed_again(self):
        first = self.plan.tasks[0].description
        provider = Reviewer(
            self.plan, ["Wrong.", first, "Show and export only filtered report 1 rows."]
        )
        sources = iter([(), (), (self.source,), (self.source,)])
        await reviewed_draft(
            provider,
            self.request,
            lambda _: None,
            "Audit.",
            [],
            None,
            stage="planning",
            max_attempts=5,
            coverage_subjects=lambda _: self.subjects,
            review_sources=lambda: next(sources),
        )
        self.assertEqual(provider.rows, [16, 2, 16, 2])

    def test_compact_edit_is_lossless_and_preserves_ambiguous_rows(self):
        outcomes = _outcomes(self.ledger)
        ledger = replace(
            self.source, category="planning_obligations", content=_ledger_text(outcomes)
        )
        request = replace(self.request, sources=(ledger,))
        self.plan.tasks[1].source_criteria[0].source_quote = "Conflicting quote"
        snapshot = (
            task_revision_request(request, self.plan, ["Fix report behavior."])
            .messages[-2]
            .text
        )
        self.assertLess(len(snapshot), len(self.plan.model_dump_json()))
        restored = TaskPlan.model_validate_json(snapshot)
        self.assertEqual(restored.tasks[1], self.plan.tasks[1])
        _expand_outcomes(restored, outcomes)
        self.assertEqual(restored, self.plan)

    def test_inference_requires_exact_unique_text_owner_and_no_conflict(self):
        outcomes = _outcomes(self.ledger)
        task = self.plan.tasks[0]
        original = task.model_copy(deep=True)
        task.source_criteria = []
        _expand_outcomes(self.plan, outcomes)
        self.assertEqual(task, original)
        task.source_criteria = []
        task.acceptance_criteria[1] += " extra"
        _expand_outcomes(
            self.plan,
            {
                **outcomes,
                "OBL-999": ("REQ-001", "Another quote", task.acceptance_criteria[0]),
            },
        )
        self.assertEqual(task.source_criteria, [])
        task.requirement_ids = ["REQ-002"]
        _expand_outcomes(self.plan, outcomes)
        self.assertEqual(task.source_criteria, [])
        task.requirement_ids = ["REQ-001"]
        task.source_criteria = original.source_criteria
        task.source_criteria[0].source_quote = "Conflicting quote"
        _expand_outcomes(self.plan, outcomes)
        self.assertEqual(len(task.source_criteria), 1)
        self.assertEqual(task.source_criteria[0].source_quote, "Conflicting quote")
