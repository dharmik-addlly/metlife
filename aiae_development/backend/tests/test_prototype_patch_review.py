"""Exercise a real prototype review loop with deterministic provider responses."""

import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
)
from core.v1.services.agents.runtime.quality_review_models import DecisionCheck
from core.v1.services.prototype.application_revision import apply_revision
from core.v1.services.prototype.browser_review import layout_source
from core.v1.services.prototype.draft_cache import (
    _application_repair,
    _current_review_feedback,
    _draft_repair,
    _has_application_review,
    _implementation_request,
    _read_repair,
    _rejection_digest,
    _resume_application_review,
    _review_anchor,
    _saved_screen_findings,
    reviewed_draft,
)
from core.v1.services.prototype.parallel_repair import repair_screens, screen_groups
from core.v1.services.prototype.patch_review import (
    ApplicationRejection,
    _prototype_patch_scope,
    application_fixes,
    omitted_screen_fixes,
    plan_patch_review,
)
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypePlan,
)
from core.v1.services.prototype.screen_review import review_source
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from tests.test_prototype_drafting import html_patch, plan_patch
from utils.v1.errors import ProviderUnavailableError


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


class ScreenReviewSourceTests(unittest.TestCase):
    def test_browser_repair_keeps_affected_checks_and_shared_handlers(self):
        plan = prototype_plan()
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title=name,
                steps=[
                    dict(
                        action="click", selector=f'[data-screen-id="{screen}"] #{name}'
                    ),
                    dict(action="visible", selector="#result"),
                ],
            )
            for screen, name in (("SCR-001", "review"), ("SCR-002", "save"))
        ]
        inventory = source("prototype_screen_plan", plan.model_dump_json())
        request = AIRequest(
            "Build", (), (inventory,), PrototypeApplication, "test", "v1", "low"
        )
        app = application_output()
        app.html = app.html.replace(
            "Confirmation</h1>", "Confirmation</h1>" + "details" * 300
        )
        finding = (
            "Business interaction failed. Check 1: review, "
            "step 1 (click at #review): timeout"
        )
        repair = _application_repair(request, app, [finding], finding)
        packet = json.loads(repair.sources[0].content)
        selected = packet["browser_checks"]
        self.assertEqual([s["screen_id"] for s in packet["screens"]], ["SCR-001"])
        self.assertEqual(packet["shared_navigation"][0]["screen_id"], "SCR-002")
        self.assertNotIn("interactions", packet["shared_navigation"][0])
        self.assertEqual([item["check_number"] for item in selected], [1])
        self.assertIn("<!-- omitted SCR-002 -->", repair.messages[-1].text)
        self.assertIn("prototypePreview", repair.messages[-1].text)
        self.assertNotIn("details" * 300, repair.messages[-1].text)
        self.assertEqual(len(plan.browser_checks), 2)
        repeated = _application_repair(request, app, [finding, finding], finding)
        self.assertEqual(repeated.sources, (inventory,))
        self.assertIn("details" * 300, repeated.messages[-1].text)

    def test_read_only_plan_rows_keep_all_fields_and_order(self):
        def unpack(value):
            if isinstance(value, list):
                return [unpack(item) for item in value]
            if not isinstance(value, dict):
                return value
            if set(value) == {"columns", "rows"}:
                return [
                    dict(zip(value["columns"], unpack(row), strict=True))
                    for row in value["rows"]
                ]
            return {key: unpack(item) for key, item in value.items()}

        plan = prototype_plan()
        original = plan.model_dump_json(exclude_defaults=True)
        item = source("prototype_screen_plan", original)
        packed = review_source(item)
        self.assertLess(len(packed.content), len(original))
        self.assertEqual(
            unpack(json.loads(packed.content)["evidence"]), json.loads(original)
        )
        self.assertEqual(replace(packed, content=original), item)
        self.assertEqual(item.content, original)
        self.assertIs(review_source(packed), packed)

    def test_other_evidence_and_noncanonical_plan_are_left_intact(self):
        for item in [
            source("prototype_screen_plan", "{"),
            source("prototype_screen_plan", '{"screens":[]}'),
            source("prototype_screen_plan", prototype_plan().model_dump_json() + " "),
            source("candidate_for_review", prototype_plan().model_dump_json()),
        ]:
            self.assertIs(review_source(item), item)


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

    async def test_parallel_repair_resume_keeps_finished_groups_after_rebase_timeout(
        self,
    ):
        failure = self.broad_review()
        groups = screen_groups(failure)
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        conflicting = html_patch(self.app, ">Draft<input", ">New<input")
        final = html_patch(self.updated, "<h1>Confirmation</h1>", "<h1>Done</h1>")
        provider.generate.side_effect = [
            self.patch,
            conflicting,
            ProviderUnavailableError("provider_timeout"),
        ]

        async def run(usage):
            return await repair_screens(
                provider,
                self.app,
                failure,
                groups,
                lambda base, note: _application_repair(
                    self.request, base, [note], None
                ),
                usage,
                storage=storage,
                scope="project",
            )

        with self.assertRaises(ProviderUnavailableError):
            await run([])
        self.assertEqual(provider.generate.await_count, 3)
        provider.generate.reset_mock()
        provider.generate.side_effect = [final]
        usage = []
        result, revision = await run(usage)
        self.assertEqual(result, apply_revision(self.updated, final.output))
        self.assertIsNone(revision)
        provider.generate.assert_awaited_once()
        self.assertEqual(usage, [final])
        self.assertFalse(storage.values)
        # A completed batch cannot be replayed after semantic review rejects it.
        provider.generate.reset_mock()
        provider.generate.side_effect = [self.patch, conflicting, final]
        await run([])
        self.assertEqual(provider.generate.await_count, 3)

    async def test_parallel_repair_checkpoint_requires_exact_inputs_and_valid_content(
        self,
    ):
        failure = self.broad_review()
        groups = screen_groups(failure)
        original = MemoryArtifactStorage()
        provider = AsyncMock()
        conflicting = html_patch(self.app, ">Draft<input", ">New<input")
        final = html_patch(self.updated, "<h1>Confirmation</h1>", "<h1>Done</h1>")

        async def run(storage, request, review, scope):
            return await repair_screens(
                provider,
                self.app,
                review,
                groups,
                lambda base, note: _application_repair(request, base, [note], None),
                [],
                storage=storage,
                scope=scope,
            )

        provider.generate.side_effect = [
            self.patch,
            conflicting,
            ProviderUnavailableError("provider_timeout"),
        ]
        with self.assertRaises(ProviderUnavailableError):
            await run(original, self.request, failure, "project")
        self.assertEqual(len(original.values), 1)
        changed_review = failure.model_copy(deep=True)
        changed_review.findings[0].correction += " Include the record reference."
        changed_source = replace(
            self.request,
            sources=(
                replace(self.request.sources[0], content="Updated approved rules"),
                *self.request.sources[1:],
            ),
        )
        for request, review, scope, corrupt in (
            (replace(self.request, model="other"), failure, "project", False),
            (replace(self.request, prompt_version="v2"), failure, "project", False),
            (changed_source, failure, "project", False),
            (self.request, changed_review, "project", False),
            (self.request, failure, "other-project", False),
            (self.request, failure, "project", True),
        ):
            with self.subTest(request=request, scope=scope, corrupt=corrupt):
                storage = MemoryArtifactStorage()
                storage.values.update(original.values)
                if corrupt:
                    key = next(iter(storage.values))
                    checkpoint = json.loads(storage.values[key])
                    checkpoint["hash"] = "invalid"
                    storage.values[key] = json.dumps(checkpoint).encode()
                provider.generate.reset_mock()
                provider.generate.side_effect = [self.patch, conflicting, final]
                result, _ = await run(storage, request, review, scope)
                self.assertEqual(result, apply_revision(self.updated, final.output))
                self.assertEqual(provider.generate.await_count, 3)

    async def test_reviewed_draft_resumes_parallel_rebase_after_timeout(self):
        failure = self.broad_review()
        keys = set.union(*screen_groups(failure))
        final = html_patch(self.updated, "<h1>Confirmation</h1>", "<h1>Done</h1>")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(self.app, "app"),
            self.patch,
            html_patch(self.app, ">Draft<input", ">New<input"),
            ProviderUnavailableError("provider_timeout"),
            final,
        ]
        check = AsyncMock()
        storage = MemoryArtifactStorage()

        async def run():
            return await reviewed_draft(
                provider,
                self.request,
                check,
                "Review",
                [],
                None,
                storage,
                required_coverage_ids=keys,
                prototype_scope="project",
                max_attempts=2,
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[
                QualityReviewError(failure),
                _agent_result(self.passed, "ok"),
            ],
        ) as review:
            with self.assertRaises(ProviderUnavailableError):
                await run()
            result = await run()
        self.assertEqual(result, apply_revision(self.updated, final.output))
        self.assertEqual(provider.generate.await_count, 5)
        self.assertEqual(check.await_count, 2)
        self.assertEqual(review.await_count, 2)
        self.assertEqual(review.await_args.args[2], result)

    def test_browser_repair_retains_an_alternating_failure_on_the_same_screen(self):
        navigation = (
            "Check the failed actions in their actual demo role and record context. "
            "SCR-001 to SCR-002 — The action did not open its destination."
        )
        action = "Business interaction failed. Check 1: text on SCR-001 after saving"
        unrelated = action.replace("SCR-001", "SCR-003")
        for earlier, latest in ((navigation, action), (action, navigation)):
            repair = _application_repair(
                self.request, self.app, [earlier, unrelated, latest], latest
            )
            instructions = repair.messages[-2].text
            self.assertEqual(instructions.count(latest), 1)
            self.assertEqual(instructions.count(earlier), 1)
            self.assertNotIn(unrelated, instructions)
            self.assertIn("Preserve both checks", instructions)
            self.assertEqual(repair.sources, (self.request.sources[1],))
        repair = _application_repair(
            self.request, self.app, [unrelated, navigation], navigation
        )
        self.assertNotIn(unrelated, repair.messages[-2].text)
        self.assertNotIn("Preserve both checks", repair.messages[-2].text)

    def test_browser_status_repair_preserves_reviewed_action_behavior(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        check = plan.browser_checks[0]
        check.screen_ids = ["SCR-001"]
        check.steps[0].selector = '[data-row="2"] [data-action="start-work"]'
        request = replace(
            self.request,
            sources=(source("prototype_screen_plan", plan.model_dump_json()),),
        )
        finding = self.failure.findings[0]
        finding.item_key = "SCR-001"
        finding.location = "/html (start-work handler)"
        finding.correction = "Keep processing every submitted record."
        self.failure.findings.append(
            finding.model_copy(
                update={"item_key": "REQ-001", "correction": "Check permissions."}
            )
        )
        self.failure.findings.append(
            finding.model_copy(
                update={"item_key": "SCR-002", "correction": "Unrelated review."}
            )
        )
        self.failure.findings.append(
            finding.model_copy(
                update={
                    "location": "/html (restart-work handler)",
                    "correction": "Other button.",
                }
            )
        )
        error = (
            "Business interaction failed. Check 1: Start, step 2 (visible at output)"
        )
        request = _application_repair(
            request, self.app, [self.failure.model_dump_json(), error], error
        )
        guidance = request.messages[-2].text
        self.assertIn(finding.correction, guidance)
        self.assertIn("Check permissions.", guidance)
        self.assertNotIn("Unrelated review.", guidance)
        self.assertNotIn("Other button.", guidance)
        self.assertIn(error, guidance)

    def test_browser_click_repair_preserves_the_same_record_in_another_scenario(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        check = plan.browser_checks[0]
        check.screen_ids = ["SCR-001"]
        check.test_ids = ["TC-002", "TC-003"]
        check.steps[0].selector = '[data-run-id="ID-12"] [data-action="retry"]'
        cases = source(
            "test_case_baseline",
            "## TC-001 · Unrelated\nOnly for export.\n"
            "## TC-002 · Retry\n- **Preconditions:**\n- Failed at A3.\n"
            "## TC-003 · Guard\n- Completed work cannot be retried.\n",
        )
        request = replace(
            self.request,
            sources=(source("prototype_screen_plan", plan.model_dump_json()), cases),
        )
        finding = self.failure.findings[0]
        finding.item_key = "REQ-002"
        finding.issue = "The clean report includes the ID-12 failure."
        finding.correction = "Keep the clean dataset free of failed runs."
        self.failure.findings.append(
            finding.model_copy(
                update={
                    "issue": "Incorrect record ID-123",
                    "correction": "Other report.",
                }
            )
        )
        error = "Business interaction failed. Check 1: Retry, step 1 (click at button)"
        repair = _application_repair(
            request, self.app, [self.failure.model_dump_json(), error], error
        )
        guidance = repair.messages[-2].text
        self.assertIn(finding.correction, guidance)
        self.assertNotIn("Other report.", guidance)
        self.assertIn(error, guidance)
        self.assertEqual(len(repair.sources), 2)
        evidence = repair.sources[-1]
        self.assertEqual(evidence.artifact_id, cases.artifact_id)
        self.assertFalse(evidence.cacheable)
        self.assertIn("Failed at A3.", evidence.content)
        self.assertIn("Completed work cannot be retried.", evidence.content)
        self.assertNotIn("Only for export.", evidence.content)
        for extra in ("## TC-002 · Duplicate\n", ""):
            with self.subTest(extra=extra):
                malformed = replace(
                    cases,
                    content=cases.content.replace("TC-003", "TC-004") + extra,
                )
                incomplete = replace(request, sources=(*request.sources[:1], malformed))
                repair = _application_repair(
                    incomplete, self.app, [self.failure.model_dump_json(), error], error
                )
                self.assertEqual(repair.sources, request.sources[:1])
                self.assertIn(finding.correction, repair.messages[-2].text)

    async def test_complete_an_untouched_screen_before_reviewing_both_edits(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        plan.browser_checks[0].screen_ids = ["SCR-001"]
        request = replace(
            self.request,
            response_schema=PrototypePlan,
            sources=(self.request.sources[0], self.request.sources[2]),
        )
        first = self.failure.findings[0]
        first.location = "SCR-001 (/screens/0/fields)"
        second = first.model_copy(
            update={
                "item_key": "REQ-002",
                "location": "candidate-for-review.json#/screens/1/interactions",
                "issue": "Missing confirmation",
                "correction": "Add a confirmation action",
            }
        )
        assertion = first.model_copy(
            update={
                "location": "/browser_checks/0/steps/1",
                "issue": "A visible output already passes before the click",
                "correction": "Assert the displayed confirmation text",
            }
        )
        self.failure.findings.extend([second, assertion])
        partial = plan.model_copy(deep=True)
        partial.screens[0].title = "Contact draft"
        partial.screens[0].fields[0].label = "Contact draft"
        complete = partial.model_copy(deep=True)
        result = complete.browser_checks[0].steps[1]
        result.action, result.value = "text", "Confirmed"
        complete.screens[1].title = "Confirm submission"
        complete.screens[1].interactions.append(
            partial.screens[0]
            .interactions[0]
            .model_copy(update={"label": "Confirm", "target_screen_id": None})
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(plan, "plan"),
            _agent_result(plan_patch(plan, screens=[partial.screens[0]]), "first"),
            _agent_result(
                plan_patch(
                    partial,
                    screens=[complete.screens[1]],
                    update_checks=complete.browser_checks,
                ),
                "last",
            ),
        ]
        usage = []
        checked = []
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
                checked.append,
                "inventory",
                usage,
                None,
                MemoryArtifactStorage(),
                required_coverage_ids=self.ids,
                prototype_scope="case",
            )
        self.assertEqual(checked, [plan, partial, complete])
        self.assertEqual(output, complete)
        self.assertEqual(review.await_count, 2)
        self.assertEqual(review.await_args.args[2], complete)
        self.assertEqual(review.await_args.kwargs["required_coverage_ids"], self.ids)
        followup = provider.generate.await_args.args[0].messages[-1].text
        self.assertIn(second.correction, followup)
        self.assertIn(assertion.correction, followup)
        self.assertNotIn(first.correction, followup)
        reminder = review.await_args.args[1].messages[-1].text
        self.assertIn(first.correction, reminder)
        self.assertIn(second.correction, reminder)
        self.assertIn(assertion.correction, reminder)

    def test_only_exact_missed_step_on_an_owned_unchanged_check_gets_a_followup(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        plan.browser_checks[0].screen_ids = ["SCR-001"]
        edited = plan.model_copy(deep=True)
        edited.screens[1].title = "Confirm"
        finding = self.failure.findings[0]
        finding.location = "PrototypePlan#/browser_checks/0/steps/1"
        self.assertEqual(omitted_screen_fixes(plan, edited, self.failure), [finding])
        for field, value in (
            ("location", "/browser_checks/0"),
            ("location", "/browser_checks/1/steps/1"),
            ("location", "/browser_checks/0/steps/2"),
            ("item_key", "REQ-002"),
            ("confidence", "medium"),
            ("repair_source_ids", None),
        ):
            with self.subTest(field=field, value=value):
                review = self.failure.model_copy(deep=True)
                setattr(review.findings[0], field, value)
                self.assertFalse(omitted_screen_fixes(plan, edited, review))
        edited.browser_checks[0].steps[1].selector = "#confirmation"
        self.assertFalse(omitted_screen_fixes(plan, edited, self.failure))
        edited.browser_checks[0] = plan.browser_checks[0]
        edited.browser_checks.append(
            plan.browser_checks[0].model_copy(update={"title": "Separate assertion"})
        )
        self.assertFalse(omitted_screen_fixes(plan, edited, self.failure))

    def test_only_explicit_unchanged_control_findings_get_a_followup(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        edited = plan.model_copy(deep=True)
        edited.screens[1].title = "Confirm"
        finding = self.failure.findings[0]
        finding.location = "SCR-001 (/screens/0/fields)"
        self.assertEqual(omitted_screen_fixes(plan, edited, self.failure), [finding])
        edited.screens[0].title = "New description"
        finding.location = "candidate-for-review.json#/screens/0/fields"
        self.assertEqual(omitted_screen_fixes(plan, edited, self.failure), [finding])
        edited.screens[0].fields = []
        self.assertFalse(omitted_screen_fixes(plan, edited, self.failure))
        edited.screens[0] = plan.screens[0].model_copy(deep=True)
        finding.location = "SCR-001 (/screens/0/fields)"
        self.assertFalse(omitted_screen_fixes(plan, plan, self.failure))
        for field, value in (
            ("location", "/screens/0/title"),
            ("location", "SCR-002 (/screens/0/fields)"),
            ("location", "/screens/0/fields and /screens/1/interactions"),
            ("item_key", "REQ-002"),
            ("severity", "minor"),
            ("confidence", "medium"),
            ("repair_source_ids", None),
        ):
            with self.subTest(field=field, value=value):
                review = self.failure.model_copy(deep=True)
                setattr(review.findings[0], field, value)
                self.assertFalse(omitted_screen_fixes(plan, edited, review))
        edited.screens.reverse()
        self.assertFalse(omitted_screen_fixes(plan, edited, self.failure))

    async def test_resumed_guidance_edit_completes_untouched_plan_findings(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        request = replace(self.request, response_schema=PrototypePlan)
        finding = self.failure.findings[0]
        self.failure.findings = [
            finding.model_copy(update={"location": path, "correction": correction})
            for path, correction in (
                ("/design_guidance", "Remove repeated visual guidance."),
                ("/screens/0", "Show pending notifications."),
                ("/screens/0/states", "Handle expired sessions."),
                ("/browser_checks", "Check the notification count."),
            )
        ]
        partial = plan.model_copy(update={"design_guidance": "Use a clear heading."})
        complete = partial.model_copy(deep=True)
        complete.screens[0].states = ["normal", "denied"]
        complete.screens[0].purpose = "Show pending notifications."
        complete.browser_checks[0].title = "Check the notification count"
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(plan, "initial"),
            _agent_result(
                plan_patch(plan, design_guidance=partial.design_guidance), "guidance"
            ),
            _agent_result(
                plan_patch(
                    partial,
                    screens=[complete.screens[0]],
                    browser_checks=complete.browser_checks,
                ),
                "behavior",
            ),
        ]
        storage = MemoryArtifactStorage()

        async def run(attempts):
            return await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "review",
                [],
                None,
                storage,
                prototype_scope="same version",
                required_coverage_ids=self.ids,
                max_attempts=attempts,
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[
                QualityReviewError(self.failure),
                _agent_result(self.passed, "review"),
            ],
        ) as review:
            with self.assertRaises(QualityReviewError):
                await run(1)
            result = await run(3)

        self.assertEqual(result, complete)
        self.assertEqual([c.args[2] for c in review.await_args_list], [plan, complete])
        followup = provider.generate.await_args.args[0].messages[-1].text
        self.assertNotIn(self.failure.findings[0].correction, followup)
        for missed in self.failure.findings[1:]:
            self.assertIn(missed.correction, followup)

    def test_alternative_behavior_changes_and_unbound_findings_get_reviewed(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        edit = plan.model_copy(
            update={"design_guidance": "Use contrasting headings."}, deep=True
        )
        finding = self.failure.findings[0]
        finding.location = "/screens/0/states"
        edit.screens[0].interactions[0].behavior = "Redirect expired sessions."
        self.assertFalse(omitted_screen_fixes(plan, edit, self.failure))
        edit.screens = plan.screens
        finding.location = "/browser_checks/7"
        self.assertFalse(omitted_screen_fixes(plan, edit, self.failure))
        finding.location = "/browser_checks"
        finding.item_key = "REQ-999"
        self.assertFalse(omitted_screen_fixes(plan, edit, self.failure))

    def test_restoring_screen_findings_requires_the_original_plan_feedback_and_scope(
        self,
    ):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        request = replace(self.request, response_schema=PrototypePlan)
        detail = self.failure.model_dump_json()
        record = {
            "contract": "contract",
            "feedback": detail,
            "candidate": plan.model_dump(mode="json"),
            "last_rejection": _rejection_digest(plan, detail),
            "rejection_history": [
                _review_anchor("scope", QualityReviewError(self.failure))
            ],
        }
        saved = _read_repair(
            record, request, "contract", scoped=True, invalid_cache=None
        )
        self.assertEqual(_saved_screen_findings(saved, "scope"), self.failure)
        self.assertIsNone(_saved_screen_findings(saved, "changed-sources"))
        saved.candidate.title += " updated"
        self.assertIsNone(_saved_screen_findings(saved, "scope"))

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

        finding = self.failure.findings[0]
        finding.item_key = "SCR-001"
        finding.location = "/screens/0/title and /screens/0/purpose"
        self.assertEqual(scoped()[2], {"REQ-001"})
        for location in (
            "/screens/1/title",
            "/screens/0/title and /screens/1/purpose",
            "/screens/0/title and /journeys/0",
        ):
            finding.location = location
            self.assertIsNone(scoped())
        finding.item_key = "REQ-001"
        finding.location = "/screens/0/title"
        edited.screens[0].roles.append("Reviewer")
        self.assertIsNone(scoped())
        edited.screens[0].roles.pop()
        self.failure.findings[0].repair_source_ids = None
        self.assertIsNone(scoped())
        self.failure.findings[0].repair_source_ids = []
        self.failure.coverage.pop()
        self.assertIsNone(scoped())

    def test_plan_screen_summary_preserves_evidence_for_repair_only(self):
        plan = PrototypePlan.model_validate_json(self.request.sources[1].content)
        baseline, _, design = self.request.sources
        mapping = source("data_mapping_feasibility", "Mappings")
        request = replace(
            self.request,
            response_schema=PrototypePlan,
            sources=(baseline, mapping, design),
        )
        finding = self.failure.findings[0]
        finding.location = "/screens/0/fields"
        finding.repair_source_ids = [str(mapping.artifact_id)]
        summary = finding.model_copy(
            update={
                "item_key": None,
                "evidence": "SCR-001",
                "location": "/screens/0/title",
                "repair_source_ids": None,
                "issue": "Show the missing read-only fields",
            }
        )
        self.failure.findings.append(summary)

        def correction():
            return _draft_repair(request, plan, [self.failure.model_dump_json()])

        for owner in ("SCR-001", "REQ-001"):
            finding.item_key = owner
            patch = correction()
            self.assertEqual(
                [s.artifact_id for s in patch.sources],
                [baseline.artifact_id, mapping.artifact_id],
            )
            self.assertIn(summary.issue, patch.messages[-1].text)
            self.assertIn(finding.issue, patch.messages[-1].text)
            # The review selector has no repair-only relaxation.
            context, targets = _prototype_patch_scope(
                request, [self.failure.model_dump_json()]
            )
            self.assertIs(context, request)
            self.assertFalse(targets)
        for item, field, value in (
            (finding, "item_key", "SCR-002"),
            (finding, "location", "/screens/0/fields and /screens/1/fields"),
            (finding, "confidence", "medium"),
            (finding, "repair_source_ids", []),
            (finding, "repair_source_ids", ["unknown"]),
            (summary, "evidence", "SCR-002"),
            (summary, "location", "/screens/1/title"),
            (summary, "location", "/screens/0/fields"),
        ):
            previous = getattr(item, field)
            setattr(item, field, value)
            self.assertEqual(correction().sources, request.sources)
            setattr(item, field, previous)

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
        plan.screens[0].title = "Updated title"
        mixed, candidate, owners, focus = scope()
        self.assertEqual(owners, self.ids)
        self.assertIs(candidate, plan)
        self.assertEqual(mixed.sources, context.sources)
        self.assertIn("/screens/0", focus)
        self.assertIn("/browser_checks/1", focus)
        plan.screens[0].roles.append("Additional reviewer")
        self.assertIsNone(scope())
        plan.screens[0].roles.pop()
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
        self.provider = provider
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
        self.assertEqual(
            review.thinking_level, gemini_config.GEMINI_REVIEW_THINKING_LEVEL
        )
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

    def test_layout_evidence_must_match_the_exact_report_before_trimming(self):
        expected = layout_source('{"field_name":["SCR-001-390"]}')
        self.failure.findings[0].repair_source_ids = [str(expected.artifact_id)]
        notes = [self.failure.model_dump_json()]
        for old in (None, '{"field_name":["SCR-002-390"]}'):
            repair = _application_repair(self.request, self.app, notes, None, old)
            kinds = {s.category for s in repair.sources}
            self.assertIn("architecture_design", kinds)
            self.assertNotIn("prototype_layout", kinds)
        current = _application_repair(
            self.request, self.app, notes, None, expected.content
        )
        self.assertIn(expected, current.sources)
        self.assertNotIn("architecture_design", {s.category for s in current.sources})

    async def test_resume_after_full_review_checks_only_the_edited_screen(self):
        hints = layout_source('{"field_name":["SCR-001-390"]}')
        self.failure.findings[0].repair_source_ids = [str(hints.artifact_id)]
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
                review_sources=lambda: (self.report(checked[-1]), hints),
            )

        with self.assertRaises(QualityReviewError):
            await resume()
        self.assertEqual(await resume(), self.updated)
        self.assertEqual(checked, [self.app, self.updated])
        correction = provider.generate.await_args_list[1].args[0]
        self.assertIn(hints, correction.sources)
        self.assertNotIn(
            "architecture_design", {s.category for s in correction.sources}
        )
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

    def shared_script_edit(self, *, open_decision=True):
        baseline, inventory, diagram = self.request.sources
        plan = PrototypePlan.model_validate_json(inventory.content)
        plan.screens[0].roles.append("Reviewer")
        if open_decision:
            plan.open_decisions = ["Who may view drafts?"]
        self.request = replace(
            self.request,
            sources=(
                baseline,
                replace(inventory, content=plan.model_dump_json()),
                replace(diagram, content="Architecture detail\n" * 10_000),
                source("context_package", "Draft access is still undecided."),
            ),
        )
        self.patch = html_patch(
            self.app, "textContent=state;", "textContent=String(state);"
        )
        self.updated = apply_revision(self.app, self.patch.output)
        self.failure.decision_checks = [
            DecisionCheck(
                pending_decision="Who may view drafts?",
                candidate_assertion="Draft",
                candidate_location="/html",
                status="consistent",
                explanation="No assumption about permissions.",
            )
        ]
        uncertain = self.failure.model_copy(deep=True)
        uncertain.findings[0].issue = "Shared handler lost a draft."
        uncertain.findings[0].repair_source_ids = None
        return uncertain

    async def test_shared_rejection_with_complete_evidence_costs_one_review(self):
        uncertain = self.shared_script_edit()
        with self.assertRaises(QualityReviewError) as caught:
            await self.run_review([uncertain])
        self.assertIn("Shared handler lost a draft.", caught.exception.detail)
        full, _, followup = [
            call.args[0] for call in self.provider.generate.await_args_list
        ]
        self.assertIn(
            "Review all screens", "\n".join(m.text for m in followup.messages)
        )
        self.assertIn("previous_decisions_to_recheck", str(followup.messages))
        self.assertIn("old_text", str(followup.messages))
        self.assertEqual(followup.thinking_level, full.thinking_level)
        self.assertEqual(followup.sources[:4], self.request.sources)
        self.assertEqual(followup.sources[4].content, self.report(self.updated).content)
        self.assertEqual(
            json.loads(followup.sources[-1].content)["html"], self.updated.html
        )
        self.assertEqual(self.checked, [self.app, self.updated])
        self.assertEqual(len(self.usage), 3)

    async def test_shared_review_with_partial_sources_still_gets_full_review(self):
        uncertain = self.shared_script_edit(open_decision=False)
        passed = uncertain.model_copy(update={"findings": []})
        calls = await self.run_review([uncertain, passed])
        self.assertEqual(len(calls), 4)
        self.assertNotIn("architecture_design", {s.category for s in calls[2].sources})
        self.assertIn("architecture_design", {s.category for s in calls[3].sources})

    async def test_shared_correction_preserves_each_mapping_and_its_citations(self):
        uncertain = self.shared_script_edit()
        citation = f"{uuid4()} / Workbook / Approved input column"
        rows = [
            [f"MAP-{i:03}", f"column_{i}", [citation, f"Section {i}"]]
            for i in range(1, 201)
        ]
        table = dict(
            columns=["mapping_id", "source_field", "source_references"], rows=rows
        )
        packed = {"format": "Read rows by column.", "evidence": {"mappings": table}}
        mapping = source(
            "data_mapping_feasibility", json.dumps(packed, separators=(",", ":"))
        )
        self.request = replace(self.request, sources=(*self.request.sources, mapping))
        self.failure.findings[0].repair_source_ids = [str(mapping.artifact_id)]
        full, edit, followup = await self.run_review(
            [uncertain.model_copy(update={"findings": []})]
        )
        self.assertIn(mapping, full.sources)
        for request in (edit, followup):
            projected = next(
                s for s in request.sources if s.artifact_id == mapping.artifact_id
            )
            self.assertLess(len(projected.content), len(mapping.content))
            data = json.loads(projected.content)
            self.assertEqual(projected.content.count(citation), 1)
            changed = data["evidence"]["mappings"]
            for row in changed["rows"]:
                row[2] = [data["citation_key"].get(ref, ref) for ref in row[2]]
            self.assertEqual(changed, table)
        self.assertEqual(json.loads(mapping.content), packed)

    async def test_shared_review_cannot_lose_a_decision_even_on_fallback(self):
        uncertain = self.shared_script_edit()
        omitted = uncertain.model_copy(update={"decision_checks": [], "findings": []})
        with self.assertRaises(InvalidReviewResponseError):
            await self.run_review([omitted, omitted])
        self.assertEqual(self.provider.generate.await_count, 4)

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
            self.assertEqual(
                request.thinking_level, gemini_config.GEMINI_REVIEW_THINKING_LEVEL
            )
        self.assertIn("Contact title still ambiguous", str(repair.messages))
        self.assertIn("Previous edit", str(repair.messages))

    async def test_incomplete_body_resumes_at_exact_character_with_original_rules(self):
        from core.v1.services.prototype.application_revision import (
            InvalidApplicationRevisionError,
            PrototypeContinuation,
            apply_continuation,
        )
        from core.v1.services.prototype.draft_cache import _apply_draft_response

        prefix = (
            "<!DOCTYPE html><html><head><title>"
            + "Demo " * 15
            + "</title></head><body><header class="
        )
        base = PrototypeApplication(html=prefix)
        rules = source("business_rules", "Authorization must be current")
        request = replace(self.request, sources=(*self.request.sources, rules))
        hint = ["The HTML document is incomplete. Finish the document."]
        repair = _application_repair(request, base, hint, None)
        digest = hashlib.sha256(prefix.encode()).hexdigest()
        self.assertIs(repair.response_schema, PrototypeContinuation)
        self.assertEqual(repair.revision_binding, ("html_sha256", digest))
        self.assertIn(rules, repair.sources)
        self.assertTrue(repair.messages[-1].text.endswith(prefix))
        tail = '"bar">Queue</header></body></html>'
        response = PrototypeContinuation(html_sha256=digest, suffix=tail)
        result = await _apply_draft_response(
            AsyncMock(), repair, _agent_result(response, "suffix"), base, hint, []
        )
        self.assertEqual(result.html, prefix + tail)
        for invalid in (
            {"html_sha256": "f" * 64},
            {"suffix": "<body>" + tail},
            {"suffix": prefix + tail},
            {"suffix": tail + "</html>"},
            {"suffix": tail[:-1]},
        ):
            with self.assertRaises(InvalidApplicationRevisionError):
                apply_continuation(base, response.model_copy(update=invalid))
        self.assertNotEqual(
            _application_repair(request, result, hint, None).response_schema,
            PrototypeContinuation,
        )

    def test_screen_finding_rechecks_only_proven_local_owners(self):
        finding = self.failure.findings[0]
        finding.item_key = "SCR-001"
        finding.location = "SCR-001 · label"
        result = self.scope(self.patch)
        self.assertIsNotNone(result)
        _, excerpt, targets, _ = result
        self.assertEqual(targets, {"REQ-001"})
        self.assertNotIn("Confirmation", excerpt.html)
        self.assertIsNone(self.scope(self.patch, stale=True))
        for key in ("SCR-002", "SCR-999", "invalid"):
            finding.item_key = key
            self.assertIsNone(self.scope(self.patch))
        finding.item_key = "SCR-001"
        finding.location = "SCR-001 and SCR-002"
        self.assertIsNone(self.scope(self.patch))
        finding.location = "SCR-001"
        finding.repair_source_ids = None
        self.assertIsNone(self.scope(self.patch))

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

    def test_unchanged_helper_keeps_one_review_with_all_scripts_and_roles(self):
        self.app.html = self.app.html.replace(
            "<script>", "<script>let ready=true;</script><script>", 1
        )
        patch = html_patch(self.app, "textContent=state;", "textContent=String(state);")
        _, excerpt, ids, _ = self.scope(patch)
        self.assertEqual(ids, self.ids)
        self.assertEqual(excerpt.html, apply_revision(self.app, patch.output).html)
        patch.output.edits.extend(
            html_patch(self.app, "let ready=true;", "let ready=false;").output.edits
        )
        self.assertIsNone(self.scope(patch))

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
