"""Exercise a real prototype review loop with deterministic provider responses."""

import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import DecisionCheck
from core.v1.services.prototype.application_revision import apply_revision
from core.v1.services.prototype.draft_cache import (
    _current_review_feedback,
    _has_application_review,
    _implementation_request,
    _rejection_digest,
    _resume_application_review,
    reviewed_draft,
)
from core.v1.services.prototype.parallel_repair import screen_groups
from core.v1.services.prototype.patch_review import (
    ApplicationRejection,
    application_fixes,
    plan_patch_review,
)
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypePlan,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from tests.test_prototype_drafting import html_patch, plan_patch


def source(category, content):
    return AISource(uuid4(), category, category, "text/plain", content)


def proof(key, quote):
    return dict(
        evidence=key + ": Review",
        candidate_location="/html",
        candidate_quote=quote,
        status="covered",
        explanation="Visible",
    )


class PrototypePatchReviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.app = application_output()
        self.patch = html_patch(self.app, ">Draft<input", ">Contact draft<input")
        self.updated = apply_revision(self.app, self.patch.output)
        self.ids = {"REQ-001", "REQ-002"}
        plan = prototype_plan()
        plan.criterion_coverage = []
        plan.screens[1].requirement_ids = ["REQ-002"]
        plan.coverage[0].screen_ids = ["SCR-001"]
        plan.coverage.append(
            plan.coverage[0].model_copy(
                update={"requirement_id": "REQ-002", "screen_ids": ["SCR-002"]}
            )
        )
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="View draft",
                steps=[
                    dict(action="click", selector="button"),
                    dict(action="visible", selector="output"),
                ],
            )
        ]
        self.request = AIRequest(
            "Preview",
            (),
            (
                source(
                    "requirement_baseline",
                    "# REQ-001\nReview draft\n# REQ-002\nConfirm draft\n",
                ),
                source("prototype_screen_plan", plan.model_dump_json()),
                source("architecture_design", "Unrelated design"),
            ),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        self.failure = ArtifactQualityReview(
            coverage=[
                proof("REQ-001", ">Draft<input"),
                proof("REQ-002", "<h1>Confirmation</h1>"),
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="/html",
                    issue="Ambiguous label",
                    evidence="Draft",
                    correction="Identify the contact draft",
                    severity="material",
                    confidence="high",
                    repair_source_ids=[],
                )
            ],
        )
        self.passed = ArtifactQualityReview(
            coverage=[proof("REQ-001", ">Contact draft<input")],
            decision_checks=[],
            findings=[],
        )

    def broad_review(self):
        owners = [f"REQ-{n:03}" for n in range(1, 7)]
        return ArtifactQualityReview(
            coverage=[proof(key, "Draft") for key in owners],
            findings=[
                self.failure.findings[0].model_copy(
                    update={"item_key": key, "location": f"SCR-{i // 3 + 1:03}"}
                )
                for i, key in enumerate(owners)
            ],
            decision_checks=[],
        )

    def test_shared_function_and_decision_stay_together(self):
        review = self.broad_review()
        for finding in review.findings[:2]:
            finding.location = "updateClock(), SCR-001"
        decision = DecisionCheck(
            pending_decision="How long?",
            candidate_assertion="30 minutes",
            candidate_location="updateClock()",
            status="conflict",
            explanation="Exceeds the approved limit",
        )
        review.decision_checks = [decision]
        groups = screen_groups(review)
        self.assertEqual(len(groups), 2)
        self.assertTrue(any({"REQ-001", "REQ-002"} <= group for group in groups))
        decision.candidate_location = "/html"
        self.assertEqual(screen_groups(review), [])

    def test_global_or_unassigned_issues_preserve_one_repair(self):
        review = self.broad_review()
        self.assertEqual(len(screen_groups(review)), 2)
        review.findings[0].location = "/html"
        self.assertEqual(screen_groups(review), [])
        review = self.broad_review()
        review.findings[0].repair_source_ids = None
        self.assertEqual(screen_groups(review), [])

    async def test_parallel_screen_repairs_rebase_only_conflicts_and_review_together(
        self,
    ):
        failure = self.broad_review()
        keys = set.union(*screen_groups(failure))
        second = "<h1>Confirmation</h1>"
        cases = source(
            "test_case_baseline",
            '- **Business UAT:** {"title":"Display copy"}\n'
            "- **Preconditions:**\n- Signed in\n- **Steps:**\n1. Submit",
        )
        request = replace(self.request, sources=(*self.request.sources, cases))
        for overlap in (False, True):
            provider = AsyncMock()
            results = [_agent_result(self.app, "app"), self.patch]
            if overlap:
                results.append(html_patch(self.app, ">Draft<input", ">New<input"))
            results.append(
                html_patch(
                    self.updated if overlap else self.app, second, "<h1>Done</h1>"
                )
            )
            provider.generate.side_effect = results
            check = AsyncMock()
            with (
                patch.object(
                    ApplicationRejection, "focused_review", return_value=None
                ) as scope,
                patch(
                    "core.v1.services.prototype.draft_cache.review_artifact",
                    side_effect=[
                        QualityReviewError(failure),
                        _agent_result(self.passed, "ok"),
                    ],
                ) as review,
            ):
                result = await reviewed_draft(
                    provider,
                    request,
                    check,
                    "Review",
                    [],
                    None,
                    MemoryArtifactStorage(),
                    required_coverage_ids=keys,
                    prototype_scope="project",
                )
            self.assertIn(">Contact draft<input", result.html)
            self.assertIn("<h1>Done</h1>", result.html)
            self.assertEqual(provider.generate.await_count, 3 + int(overlap))
            self.assertEqual(check.await_count, 2)
            self.assertEqual(check.await_args.args[0], result)
            self.assertEqual(review.await_args.kwargs["required_coverage_ids"], keys)
            self.assertEqual(review.await_args.args[2], result)
            self.assertEqual(scope.call_count, int(not overlap))
            if not overlap:
                revision = scope.call_args.args[2]
                self.assertEqual(apply_revision(self.app, revision), result)
            original, corrected = review.await_args_list
            self.assertIn("Display copy", original.args[1].sources[-1].content)
            self.assertNotIn("Display copy", corrected.args[1].sources[-1].content)
            self.assertIn("1. Submit", corrected.args[1].sources[-1].content)

    async def test_local_plan_fix_reuses_only_unchanged_coverage(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        request = replace(
            self.request,
            response_schema=PrototypePlan,
            sources=(
                self.request.sources[0],
                self.request.sources[2],
                source("context_package", "Decisions"),
            ),
        )
        for i, row in enumerate(self.failure.coverage):
            row.candidate_location = f"/screens/{i}/title"
            row.candidate_quote = plan.screens[i].title
        self.failure.findings[0].location = "/screens/0/title"
        edited = plan.model_copy(deep=True)
        edited.screens[0].title = "Contact draft"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(plan, "plan"),
            _agent_result(plan_patch(plan, screens=[edited.screens[0]]), "fix"),
        ]
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[
                QualityReviewError(self.failure),
                _agent_result(self.passed, "review"),
            ],
        ) as review:
            output = await reviewed_draft(
                provider,
                request,
                lambda value: None,
                "inventory",
                [],
                None,
                MemoryArtifactStorage(),
                required_coverage_ids=self.ids,
                prototype_scope="case",
            )
        self.assertEqual(output, edited)
        full, followup = review.await_args_list
        self.assertEqual(full.kwargs["required_coverage_ids"], self.ids)
        self.assertEqual(followup.kwargs["required_coverage_ids"], {"REQ-001"})
        self.assertEqual(
            {s.category for s in followup.args[1].sources},
            {"requirement_baseline", "context_package"},
        )
        self.assertEqual(followup.args[2], edited)

        def scoped():
            return plan_patch_review(
                request, plan, edited, [self.failure.model_dump_json()], self.ids
            )

        edited.screens[0].roles.append("Reviewer")
        self.assertIsNone(scoped())
        edited.screens[0].roles.pop()
        self.failure.findings[0].repair_source_ids = None
        self.assertIsNone(scoped())
        self.failure.findings[0].repair_source_ids = []
        self.failure.coverage.pop()
        self.assertIsNone(scoped())

    def test_added_browser_check_keeps_all_obligations_and_skips_unrelated_design(self):
        base = PrototypePlan.model_validate_json(self.request.sources[1].content)
        plan = base.model_copy(deep=True)
        extra = plan.browser_checks[0].model_copy(
            update={"title": "Verify confirmation"}
        )
        plan.browser_checks.append(extra)
        for i, row in enumerate(self.failure.coverage):
            row.candidate_location = f"/screens/{i}/title"
            row.candidate_quote = base.screens[i].title
        self.failure.findings[0].location = "/browser_checks"
        steps = "- **Preconditions:**\nReady\n- **Steps:**\n1. Confirm."
        cases = source(
            "test_case_baseline", '- **Business UAT:** {"a":"Confirm"}\n' + steps
        )
        request = replace(
            self.request,
            response_schema=PrototypePlan,
            sources=(
                self.request.sources[0],
                self.request.sources[2],
                cases,
            ),
        )

        def scope():
            return plan_patch_review(
                request, base, plan, [self.failure.model_dump_json()], self.ids
            )

        context, candidate, owners, focus = scope()
        self.assertEqual(owners, self.ids)
        self.assertIs(candidate, plan)
        self.assertIn("/browser_checks/1", focus)
        self.assertEqual(
            [s.category for s in context.sources],
            ["requirement_baseline", "test_case_baseline"],
        )
        self.assertEqual(context.sources[-1].content, steps)
        self.failure.findings[0].repair_source_ids = [str(cases.artifact_id)]
        self.assertIn(cases, scope()[0].sources)
        plan.browser_checks.clear()
        self.assertIsNone(scope())

    def report(self, app):
        return source(
            "prototype_browser_evidence",
            json.dumps(
                {
                    "html_sha256": hashlib.sha256(app.html.encode()).hexdigest(),
                    "result": "passed",
                    "business_checks": ["View draft"],
                }
            ),
        )

    def scope(self, patch, stale=False):
        updated = apply_revision(self.app, patch.output)
        request = replace(
            self.request,
            sources=(
                *self.request.sources,
                self.report(self.app if stale else updated),
            ),
        )
        return ApplicationRejection(self.app, self.failure).focused_review(
            request, updated, patch.output, self.ids
        )

    async def run_review(self, responses, attempts=2):
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.failure, "a"),
            self.patch,
            *[_agent_result(response, "b") for response in responses],
        ]
        self.checked = []
        self.storage = MemoryArtifactStorage()
        self.usage = []
        result = await reviewed_draft(
            provider,
            self.request,
            self.checked.append,
            "Review all screens",
            self.usage,
            None,
            self.storage,
            initial_candidate=self.app,
            edit_prior=False,
            max_attempts=attempts,
            review_messages=(),
            prototype_scope="system",
            required_coverage_ids=self.ids,
            review_sources=lambda: (self.report(self.checked[-1]),),
        )
        self.assertEqual(result, self.updated)
        self.assertEqual(self.checked, [self.app, self.updated])
        return [call.args[0] for call in provider.generate.await_args_list]

    async def test_browser_patch_preserves_first_review_budget(
        self,
    ):
        from core.v1.services.prototype.validation import invalid

        provider = AsyncMock()
        passed = self.passed.model_copy(deep=True)
        passed.coverage.append(self.failure.coverage[1])
        provider.generate.side_effect = [
            _agent_result(self.app, "draft"),
            self.patch,
            _agent_result(passed, "review"),
        ]

        def check(candidate):
            if candidate == self.app:
                invalid("The draft label is missing", browser_check=True)

        output = await reviewed_draft(
            provider,
            self.request,
            check,
            "Check",
            [],
            None,
            prototype_scope="project",
            light_first_review=True,
            required_coverage_ids=self.ids,
            review_sources=lambda: (self.report(self.updated),),
        )
        self.assertEqual(output, self.updated)
        review = provider.generate.await_args_list[-1].args[0]
        self.assertEqual(review.thinking_level, "medium")
        self.assertIn("architecture_design", {s.category for s in review.sources})

    async def test_local_repair_preserves_full_hash_and_unrelated_markup(self):
        marker = "unchanged " * 300
        self.app.html = self.app.html.replace(
            "<h1>Confirmation", marker + "<h1>Confirmation"
        )
        self.patch = html_patch(self.app, ">Draft<input", ">Contact draft<input")
        self.updated = apply_revision(self.app, self.patch.output)
        _, patch, _ = await self.run_review([self.passed])
        body = patch.messages[-1].text
        self.assertIn(hashlib.sha256(self.app.html.encode()).hexdigest(), body)
        self.assertIn(">Draft<input", body)
        self.assertIn("<!-- omitted SCR-002 -->", body)
        self.assertNotIn(marker, body)
        self.assertIn(marker, self.updated.html)

    async def test_only_changed_screen_is_reviewed_but_full_app_is_cached(self):
        full, _, followup = await self.run_review([self.passed])
        # The initial rejected review, edit, and follow-up each cost tokens.
        self.assertEqual(sum(item.input_token_count for item in self.usage), 36)
        self.assertIn("architecture_design", {s.category for s in full.sources})
        sources = {s.category: s.content for s in followup.sources}
        self.assertNotIn("architecture_design", sources)
        self.assertNotIn("REQ-002", sources["requirement_baseline"])
        self.assertEqual(
            sources["prototype_browser_evidence"], self.report(self.updated).content
        )
        html = json.loads(sources["candidate_for_review"])["html"]
        self.assertIn("Contact draft", html)
        self.assertNotIn("Confirmation", html)
        self.assertIn(html, self.updated.html)
        self.assertIn("Ambiguous label", str(followup.messages))
        self.assertIn("old_text", str(followup.messages))
        reviewed = [
            json.loads(v)
            for k, v in self.storage.values.items()
            if k.startswith("prototype-cache/") and "review_scope" in json.loads(v)
        ]
        self.assertEqual(
            [entry["candidate"]["html"] for entry in reviewed], [self.updated.html]
        )

    async def test_resume_after_full_review_checks_only_the_edited_screen(self):
        storage = MemoryArtifactStorage()
        checked = []
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.failure, "full"),
            self.patch,
            _agent_result(self.passed, "focused"),
        ]

        async def resume():
            return await reviewed_draft(
                provider,
                self.request,
                checked.append,
                "Review all screens",
                [],
                None,
                storage,
                initial_candidate=self.app,
                edit_prior=False,
                max_attempts=1,
                review_messages=(),
                prototype_scope="system",
                required_coverage_ids=self.ids,
                review_sources=lambda: (self.report(checked[-1]),),
            )

        with self.assertRaises(QualityReviewError):
            await resume()
        self.assertEqual(await resume(), self.updated)
        self.assertEqual(checked, [self.app, self.updated])
        followup = provider.generate.await_args.args[0]
        self.assertNotIn("Confirmation", followup.sources[-1].content)
        self.assertNotIn("architecture_design", {s.category for s in followup.sources})

    def test_retry_evidence_requires_a_real_review_in_the_saved_history(self):
        detail = self.failure.model_dump_json()
        self.assertTrue(_has_application_review([detail, "Last edit failed"]))
        self.assertFalse(_has_application_review(["Browser failed", "{}"]))

    def test_resume_needs_the_exact_draft_and_completed_full_review(self):
        detail = self.failure.model_dump_json()
        saved = {
            "feedback": detail,
            "last_rejection": _rejection_digest(self.app, detail),
            "full_application_review": True,
        }
        self.assertIsNone(_resume_application_review(self.updated, saved))
        for change in (
            {"feedback": self.passed.model_dump_json()},
            {"pending_review": True},
            {"full_application_review": False},
        ):
            with self.subTest(field=next(iter(change))):
                self.assertIsNone(_resume_application_review(self.app, saved | change))

    async def test_insufficient_context_rechecks_complete_application_before_repair(
        self,
    ):
        uncertain = self.failure.model_copy(deep=True)
        uncertain.findings[0].repair_source_ids = None
        uncertain.coverage = self.passed.coverage
        full = self.passed.model_copy(deep=True)
        full.coverage.append(self.failure.coverage[1])
        calls = await self.run_review([uncertain, full])
        self.assertEqual(len(calls), 4)
        self.assertIn("architecture_design", {s.category for s in calls[-1].sources})
        self.assertEqual(
            json.loads(calls[-1].sources[-1].content)["html"], self.updated.html
        )

    async def test_second_correction_keeps_valid_proof_and_targets_recurring_issue(
        self,
    ):
        failed = self.failure.model_copy(deep=True)
        failed.coverage = self.passed.coverage
        failed.findings[0].issue = "Contact title still ambiguous"
        second = html_patch(self.updated, ">Contact draft<input", ">Edit contact<input")
        passed = self.passed.model_copy(deep=True)
        passed.coverage[0].candidate_quote = ">Edit contact<input"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.failure, "initial"),
            self.patch,
            _agent_result(failed, "focused"),
            second,
            _agent_result(passed, "verified"),
        ]
        checked = []
        result = await reviewed_draft(
            provider,
            self.request,
            checked.append,
            "Review all screens",
            [],
            None,
            MemoryArtifactStorage(),
            initial_candidate=self.app,
            edit_prior=False,
            max_attempts=3,
            review_messages=(),
            prototype_scope="system",
            required_coverage_ids=self.ids,
            review_sources=lambda: (self.report(checked[-1]),),
        )
        self.assertEqual(result, apply_revision(self.updated, second.output))
        full, _, first, repair, final = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertIn("architecture_design", {s.category for s in full.sources})
        for request in (first, final):
            self.assertNotIn(
                "architecture_design", {s.category for s in request.sources}
            )
            self.assertNotIn("Confirmation", request.sources[-1].content)
            self.assertEqual(request.thinking_level, "medium")
        self.assertIn("Contact title still ambiguous", str(repair.messages))
        self.assertIn("Previous edit", str(repair.messages))

    async def test_patch_regression_blocks_success(self):
        issue = self.failure.model_copy(deep=True)
        issue.coverage = self.passed.coverage
        issue.findings[0].issue = "Wrong label after correction"
        with self.assertRaises(QualityReviewError) as caught:
            await self.run_review([issue])
        self.assertIn("Wrong label", caught.exception.detail)

    def test_changed_navigation_and_multiple_screens_keep_full_review(self):
        self.assertIsNone(
            self.scope(
                html_patch(
                    self.app,
                    'data-screen-target="SCR-002"',
                    'data-screen-target="SCR-001"',
                )
            )
        )
        patch = html_patch(self.app, ">Draft<input", ">Contact draft<input")
        patch.output.edits.extend(
            html_patch(
                self.app, "<h1>Confirmation</h1>", "<h1>Confirm</h1>"
            ).output.edits
        )
        self.assertIsNone(self.scope(patch))

    def test_multi_screen_patch_keeps_unaffected_requirement_out_of_review(self):
        baseline, inventory, design = self.request.sources
        plan = PrototypePlan.model_validate_json(inventory.content)
        plan.screens.append(
            plan.screens[1].model_copy(
                update={
                    "screen_id": "SCR-003",
                    "requirement_ids": ["REQ-003"],
                    "route": "/history",
                }
            )
        )
        plan.coverage.append(
            plan.coverage[1].model_copy(
                update={
                    "requirement_id": "REQ-003",
                    "screen_ids": ["SCR-003"],
                }
            )
        )
        self.request = replace(
            self.request,
            sources=(
                replace(baseline, content=baseline.content + "# REQ-003\nHistory\n"),
                replace(inventory, content=plan.model_dump_json()),
                design,
            ),
        )
        self.app.html = self.app.html.replace(
            "</main>", '<section data-screen-id="SCR-003">History</section></main>'
        )
        patch = html_patch(self.app, ">Draft<input", ">Edit draft<input")
        patch.output.edits.extend(
            html_patch(
                self.app, "<h1>Confirmation</h1>", "<h1>Confirm</h1>"
            ).output.edits
        )
        self.ids.add("REQ-003")
        self.failure.coverage.append(
            self.failure.coverage[1].model_copy(
                update={
                    "evidence": "REQ-003: History",
                    "candidate_quote": ">History</section>",
                }
            )
        )
        context, excerpt, affected, _ = self.scope(patch)
        self.assertEqual(affected, {"REQ-001", "REQ-002"})
        self.assertIn("Edit draft", excerpt.html)
        self.assertIn("<h1>Confirm</h1>", excerpt.html)
        self.assertNotIn(
            "REQ-003",
            next(
                s.content
                for s in context.sources
                if s.category == "requirement_baseline"
            ),
        )
        self.assertIsNone(self.scope(patch, stale=True))

    def test_host_generated_gap_keeps_its_explicit_owner(self):
        gap = self.failure.coverage[0]
        gap.status = "conflict"
        gap.explanation = "Label is ambiguous"
        self.failure.findings.append(
            self.failure.findings[0].model_copy(
                update={
                    "item_key": None,
                    "location": gap.candidate_location,
                    "issue": gap.explanation,
                    "evidence": gap.evidence,
                    "correction": gap.coverage_correction,
                    "repair_source_ids": None,
                }
            )
        )
        self.assertEqual(self.scope(self.patch)[2], {"REQ-001"})
        # A real unscoped finding is not a host-generated duplicate.
        self.failure.findings[-1].issue = "Permissions are unclear"
        self.assertIsNone(self.scope(self.patch))

    def test_shared_fix_rechecks_all_owners_and_preserves_decisions(self):
        self.request = replace(
            self.request,
            sources=(
                *self.request.sources,
                source("context_package", "Owner reply"),
                source("test_case_baseline", "Approved tests"),
            ),
        )
        self.failure.decision_checks = [
            DecisionCheck(
                pending_decision="How long?",
                candidate_assertion="30 minutes",
                candidate_location="/html",
                status="consistent",
                explanation="Approved limit",
            )
        ]
        self.failure.findings.append(
            self.failure.findings[0].model_copy(update={"item_key": None})
        )
        patch = html_patch(self.app, "textContent=state;", "textContent=String(state);")
        request, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertIn("<h1>Confirmation</h1>", excerpt.html)
        self.assertIn("How long?", str(request.messages))
        self.assertEqual(
            {s.category for s in request.sources},
            {
                "context_package",
                "test_case_baseline",
                "requirement_baseline",
                "prototype_screen_plan",
                "prototype_browser_evidence",
            },
        )
        self.assertIsNone(self.scope(self.patch))
        rules, inventory, *others = self.request.sources
        plan = PrototypePlan.model_validate_json(inventory.content)
        plan.open_decisions = ["How long?"]
        self.request = replace(
            self.request,
            sources=(
                rules,
                replace(inventory, content=plan.model_dump_json()),
                *others,
            ),
        )
        self.assertIsNone(self.scope(self.patch))
        request, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertEqual(excerpt.html, apply_revision(self.app, patch.output).html)
        self.assertIn("architecture_design", {s.category for s in request.sources})
        self.failure.decision_checks[0].status = "conflict"
        self.assertIsNone(self.scope(patch))
        self.failure.decision_checks[0].status = "consistent"
        self.failure.findings[1].repair_source_ids = None
        self.assertIsNone(self.scope(patch))

    def test_group_automatically_inferred_gap_only_for_same_owner_and_control(self):
        finding = self.failure.findings[0]
        finding.location = "/html (#form)"
        row = self.failure.coverage[0]
        row.status = "missing"
        row.explanation = "Missing #form input label"
        inferred = finding.model_copy(
            update={
                "location": "/html",
                "item_key": None,
                "repair_source_ids": None,
                "issue": row.explanation,
                "evidence": row.evidence,
                "correction": row.coverage_correction,
            }
        )
        self.failure.findings.append(inferred)
        fixes = application_fixes(self.failure)
        self.assertEqual(len(fixes), 1)
        self.assertIn(row.explanation, fixes[0])
        finding.location = "SCR-002 · #form"
        notes = _current_review_feedback([self.failure.model_dump_json()])
        self.assertIn(finding.correction, notes[0])
        self.assertIn(row.explanation, notes[0])
        self.assertNotIn(row.coverage_correction, notes[0])
        finding.item_key = "REQ-002"
        self.assertEqual(len(application_fixes(self.failure)), 2)
        self.assertIn(
            row.coverage_correction,
            _current_review_feedback([self.failure.model_dump_json()])[0],
        )
        finding.item_key = "REQ-001"
        finding.location = "/html (#other)"
        self.assertEqual(len(application_fixes(self.failure)), 2)

    def test_light_html_draft_preserves_approved_rules_and_independent_review(self):
        request = replace(
            self.request,
            sources=(
                *self.request.sources,
                source("data_mapping_feasibility", "Mappings"),
                source("entity_relationship_design", "ER"),
                source("test_case_baseline", "Tests"),
            ),
        )
        self.assertEqual(_implementation_request(request).sources, request.sources)
        draft = _implementation_request(request, simple=True)
        self.assertEqual(
            [s.category for s in draft.sources],
            [
                "requirement_baseline",
                "prototype_screen_plan",
                "data_mapping_feasibility",
                "test_case_baseline",
            ],
        )
        self.assertEqual(len(request.sources), 6)

    def test_many_label_edits_keep_local_review_only_with_unchanged_bindings(self):
        labels = "".join(f"<b>L{i}</b>" for i in range(12))
        self.app.html = self.app.html.replace(">Draft<input", f">{labels}Draft<input")
        patch = html_patch(self.app, ">L0<", ">A0<")
        for i in range(1, 12):
            patch.output.edits.extend(
                html_patch(self.app, f">L{i}<", f">A{i}<").output.edits
            )
        _, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, {"REQ-001"})
        self.assertNotIn("Confirmation", excerpt.html)
        patch.output.edits.extend(
            html_patch(
                self.app, 'data-screen-target="SCR-002"', 'data-screen-target="SCR-001"'
            ).output.edits
        )
        self.assertIsNone(self.scope(patch))

    def test_shared_handler_keeps_all_ui_requirements(self):
        patch = html_patch(self.app, "textContent=state;", "textContent=String(state);")
        request, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertIn("REQ-002", request.sources[0].content)
        self.assertTrue(excerpt.html.startswith("<script>"))
        self.assertIn("textContent=String(state);", excerpt.html)

    def test_multi_role_script_patch_rechecks_all_roles_and_keeps_the_html(self):
        rules, inventory, diagram = self.request.sources
        plan = PrototypePlan.model_validate_json(inventory.content)
        plan.screens[0].roles.append("Reviewer")
        inventory = replace(inventory, content=plan.model_dump_json())
        self.request = replace(
            self.request,
            sources=(
                rules,
                inventory,
                diagram,
                source("business_rules", "Access rules"),
                source("test_case_baseline", "Role checks"),
                source("context_package", "Recorded answers"),
            ),
        )
        patch = html_patch(self.app, "textContent=state;", "textContent=String(state);")
        request, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertEqual(excerpt.html, apply_revision(self.app, patch.output).html)
        self.assertEqual(
            {s.category for s in request.sources},
            {
                "requirement_baseline",
                "prototype_screen_plan",
                "business_rules",
                "test_case_baseline",
                "context_package",
                "prototype_browser_evidence",
            },
        )
        self.assertIsNone(self.scope(patch, stale=True))
        self.failure.findings[0].repair_source_ids = None
        self.assertIsNone(self.scope(patch))

    def test_stale_or_incomplete_evidence_and_global_changes_keep_full_review(self):
        self.assertIsNone(self.scope(self.patch, stale=True))
        self.assertIsNone(
            self.scope(html_patch(self.app, "14px system-ui", "15px system-ui"))
        )
        self.failure.coverage[1].candidate_quote = ">Draft<input"
        self.assertIsNone(self.scope(self.patch))
        self.failure.coverage.pop()
        self.assertIsNone(self.scope(self.patch))
