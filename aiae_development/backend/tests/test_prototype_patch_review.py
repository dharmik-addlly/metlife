"""Exercise a real prototype review loop with deterministic provider responses."""

import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.prototype.application_revision import apply_revision
from core.v1.services.prototype.draft_cache import (
    _implementation_request,
    reviewed_draft,
)
from core.v1.services.prototype.patch_review import (
    ApplicationRejection,
    application_fixes,
)
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from tests.test_prototype_drafting import html_patch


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

    def test_shared_fix_rechecks_all_owners_and_preserves_decisions(self):
        from core.v1.services.agents.runtime.quality_review_models import DecisionCheck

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
        finding.item_key = "REQ-002"
        self.assertEqual(len(application_fixes(self.failure)), 2)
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

    def test_shared_handler_keeps_all_ui_requirements(self):
        patch = html_patch(self.app, "textContent=state;", "textContent=String(state);")
        request, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertIn("REQ-002", request.sources[0].content)
        self.assertTrue(excerpt.html.startswith("<script>"))
        self.assertIn("textContent=String(state);", excerpt.html)

    def test_stale_or_incomplete_evidence_and_global_changes_keep_full_review(self):
        self.assertIsNone(self.scope(self.patch, stale=True))
        self.assertIsNone(
            self.scope(html_patch(self.app, "14px system-ui", "15px system-ui"))
        )
        self.failure.coverage[1].candidate_quote = ">Draft<input"
        self.assertIsNone(self.scope(self.patch))
        self.failure.coverage.pop()
        self.assertIsNone(self.scope(self.patch))
