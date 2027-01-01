"""Exercise screen review and browser prechecks for interactive prototypes."""

import asyncio
import hashlib
import json
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import NAMESPACE_URL, uuid4, uuid5

from core.v1.services.agents.prompts import render_prompt
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    QualityReviewError,
)
from core.v1.services.prototype.browser_review import precheck_failed_journeys
from core.v1.services.prototype.patch_review import application_fixes
from core.v1.services.prototype.revision_scope import keep_screen_plan
from core.v1.services.prototype.schemas import PrototypeApplication, PrototypePlan
from core.v1.services.prototype.screen_review import (
    _local_reminders,
    _screen_repairs,
    plan_checklist_screens,
    review_screens,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.prototype_fixture import prototype_plan


def request():
    return AIRequest("Preview", (), (), PrototypePlan, "offline", "v1", "medium")


def verdict(key, quote, issue=False):
    return _agent_result(
        ArtifactQualityReview(
            coverage=[
                dict(
                    evidence=key,
                    candidate_location="/html",
                    candidate_quote=quote,
                    status="covered",
                    explanation="Visible in the preview.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="SCR-002",
                    issue="Unclear label",
                    evidence="Review",
                    correction="Clarify the outcome.",
                    severity="material",
                    confidence="high",
                )
            ]
            if issue
            else [],
        ),
        key,
    )


class SpecTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_local_review_indexes_scoped_flow(self):
        from core.v1.services.data_design.evidence import compact_flow_sources
        from core.v1.services.data_design.schemas import RecordWrite
        from core.v1.services.prototype.screen_review import screen_evidence
        from tests.test_case_scope import designs, sources

        graph, mapping, model = designs()
        graph.steps[1].record_writes = [
            RecordWrite(
                entity_id="ENT-001", operation="update", fields=["consent_status"]
            )
        ]
        originals = sources(graph, mapping, model)
        packed = compact_flow_sources(originals, include_flow=True, include_er=True)
        req = replace(request(), sources=packed)
        writer = screen_evidence(req, {"REQ-001"}, originals)
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        group = AsyncMock(return_value=verdict("SCR-001", "Review"))
        with patch("core.v1.services.prototype.screen_review.review_artifact", group):
            await review_screens(
                AsyncMock(),
                req,
                prototype_plan(),
                None,
                [],
                shared,
                minimum=1,
                designs=originals,
            )
        shared.assert_awaited_once()
        local = group.await_args.args[1].sources[0]
        self.assertEqual(local.artifact_id, originals[0].artifact_id)
        self.assertTrue(local.cacheable)
        self.assertLess(
            len(local.content.encode()), len(writer.sources[0].content.encode())
        )
        self.assertEqual(req.sources, packed)
        self.assertNotIn("evidence_key", writer.sources[0].content)
        self.assertEqual(
            screen_evidence(req, {"REQ-999"}, originals, for_review=True).sources,
            packed,
        )
        self.assertEqual(originals[0].content, graph.model_dump_json())
        self.assertIn("REQ-002-SC-01", packed[0].content)
        self.assertNotIn("REQ-002-SC-01", local.content)
        evidence = json.loads(local.content)["evidence"]
        self.assertIn("workflows", evidence)
        ids = evidence["evidence_key"]["artifact_ids"]
        table = evidence["steps"]
        for step, cells in zip(graph.steps, table["rows"], strict=True):
            row = dict(zip(table["columns"], cells, strict=True))
            row["evidence"] = [
                {"artifact_id": ids[str(number)], "locator": locator}
                for number, locator in row["evidence"]
            ]
            if not row["record_writes"]:
                del row["record_writes"]
            for transition in row["transitions"]:
                transition.pop("branch_id")
            self.assertEqual(row, step.model_dump(mode="json"))

    async def test_shared_review_flags_weak_record_proof_without_rejecting_it(self):
        from core.v1.services.prototype.schemas import PrototypeBrowserCheck
        from core.v1.services.prototype.validation import validate_plan

        plan = prototype_plan()
        row = "[data-record-id='example-17']"
        status = f"{row} [data-field='status']"
        click = dict(action="click", selector=f"{row} [data-action='resume']")
        pending = dict(action="text", selector=status, value="pending")
        retry = dict(
            action="click", selector='[data-run-id="example-17"] [data-action="retry"]'
        )
        toast = dict(action="visible", selector='[data-toast="save-confirmation"]')
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Resume work",
                steps=[click, dict(action="visible", selector=row)],
            ),
            PrototypeBrowserCheck(
                title="Check linked request",
                steps=[
                    click,
                    dict(
                        action="text",
                        selector='[data-record-id="child"] [data-field="status"]',
                        value="sent",
                    ),
                ],
            ),
            PrototypeBrowserCheck(
                title="Cancel and preserve original state",
                steps=[
                    pending,
                    dict(action="click", selector=f"{row} [data-action='cancel']"),
                    pending,
                ],
            ),
            PrototypeBrowserCheck(
                title="Check outcome",
                steps=[
                    pending,
                    click,
                    dict(action="text", selector=status, value="done"),
                ],
            ),
            PrototypeBrowserCheck(title="Retry", steps=[retry, toast]),
            PrototypeBrowserCheck(
                title="Save settings",
                steps=[dict(action="click", selector="[data-action='save']"), toast],
            ),
            PrototypeBrowserCheck(
                title="Prove state",
                steps=[
                    dict(action="click", selector=f"{row} [data-action='save']"),
                    pending,
                    toast,
                ],
            ),
        ]
        before = plan.model_dump_json()
        validate_plan(plan, {"REQ-001"})
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        local = AsyncMock(return_value=verdict("SCR-001", "Review"))
        with patch("core.v1.services.prototype.screen_review.review_artifact", local):
            await review_screens(
                AsyncMock(), request(), plan, None, [], shared, minimum=1
            )
        shared.assert_awaited_once()
        self.assertEqual(local.await_count, (len(plan.screens) + 2) // 3)
        focus = shared.await_args.kwargs["focus"]
        self.assertIn("/browser_checks/0 (only the clicked record", focus)
        self.assertIn("/browser_checks/1 (different record)", focus)
        self.assertIn("/browser_checks/2 (same assertion before and after)", focus)
        self.assertNotIn("/browser_checks/3", focus)
        self.assertIn("/browser_checks/4 (only a notification", focus)
        self.assertNotIn("/browser_checks/5", focus)
        self.assertNotIn("/browser_checks/6", focus)
        self.assertNotIn("example-17", focus)
        self.assertEqual(plan.model_dump_json(), before)

    def test_local_reminders_preserve_shared_ambiguous_and_cross_screen_findings(self):
        prior = verdict("REQ-001", "Review", True).output
        other = prior.findings[0].model_copy(
            update={
                "item_key": "SCR-002",
                "issue": "Missing owner name.",
                "repair_source_ids": [],
            }
        )
        prior.findings.extend(
            [
                other,
                other.model_copy(update={"issue": "Broken transition to SCR-001"}),
                other.model_copy(update={"issue": "REQ-001 also applies here."}),
                other.model_copy(
                    update={"issue": "Check shared role", "repair_source_ids": None}
                ),
                other.model_copy(
                    update={"issue": "Uncertain destination", "confidence": "low"}
                ),
            ]
        )
        reminder = render_prompt(
            "shared/quality_review_messages",
            "previous_findings",
            findings="\n".join(application_fixes(prior)),
        )
        original = AIMessage("user", "Owner decision")
        full = replace(request(), messages=(original, AIMessage("user", reminder)))
        args = (prior, {"SCR-002"}, {"SCR-001", "REQ-001"})
        local = _local_reminders(full, *args)
        self.assertEqual(local.messages[0], original)
        self.assertIn(other.issue, full.messages[-1].text)
        self.assertNotIn(other.issue, local.messages[-1].text)
        for item in prior.findings:
            if item is not other:
                self.assertIn(item.issue, local.messages[-1].text)
        self.assertIs(_local_reminders(full, prior, set(), set()), full)
        extra = replace(full, messages=(*full.messages, AIMessage("user", "Retest")))
        self.assertIs(_local_reminders(extra, *args), extra)

    async def test_group_cache_preserves_scoped_bytes_and_respects_opt_out(self):
        from types import SimpleNamespace

        from core.v1.integrations.gemini.prompt_cache import GeminiPromptCache
        from core.v1.integrations.gemini.provider import GeminiAIProvider
        from core.v1.services.prototype.screen_review import screen_evidence

        baseline = AISource(
            uuid4(),
            "rules.md",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001\nCheck role.\n## REQ-002\nOther scope.\n",
        )
        context = AISource(uuid4(), "context", "context_package", "text/plain", "A")
        upload = AISource(uuid4(), "source", "general_document", "text/plain", "B")
        evidence = AISource(
            uuid4(), "probe", "prototype_browser_evidence", "text/plain", "C"
        )
        req = replace(request(), sources=(baseline, context, upload, evidence))
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0],
            plan.screens[0].model_copy(
                update={"screen_id": "SCR-003", "requirement_ids": ["REQ-001"]}
            ),
            plan.screens[0].model_copy(
                update={"screen_id": "SCR-004", "requirement_ids": ["REQ-001"]}
            ),
            plan.screens[1].model_copy(update={"requirement_ids": ["REQ-002"]}),
        ]

        async def groups(current, originals=()):
            group = AsyncMock(return_value=verdict("SCR-001", "Review"))
            shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
            with patch(
                "core.v1.services.prototype.screen_review.review_artifact", group
            ):
                await review_screens(
                    AsyncMock(),
                    current,
                    plan,
                    None,
                    [],
                    shared,
                    minimum=1,
                    designs=originals,
                )
            shared.assert_awaited_once()
            return sorted(
                (call.args[1] for call in group.await_args_list),
                key=lambda r: r.sources[0].content,
            )

        first, second = await groups(req)
        for local, key in ((first, "REQ-001"), (second, "REQ-002")):
            self.assertEqual(local.sources, screen_evidence(req, {key}).sources)
            self.assertEqual(
                [s.cacheable for s in local.sources], [True, True, False, False]
            )
        self.assertTrue(all(s.cacheable for s in req.sources))
        blocked, _ = await groups(
            replace(req, sources=(replace(baseline, cacheable=False),))
        )
        self.assertFalse(blocked.sources[0].cacheable)
        restricted, _ = await groups(req, (replace(context, cacheable=False),))
        self.assertFalse(restricted.sources[1].cacheable)

        create = AsyncMock(return_value=SimpleNamespace(name="cachedContents/test"))
        client = SimpleNamespace(
            aio=SimpleNamespace(caches=SimpleNamespace(create=create))
        )
        cache = GeminiPromptCache()
        render = GeminiAIProvider._source_content
        self.assertEqual(await cache.get(client, first, render), (None, 2))
        self.assertEqual(await cache.get(client, second, render), (None, 2))
        retry = replace(first, messages=(AIMessage("user", "Recheck the fix."),))
        self.assertEqual(
            await cache.get(client, retry, render), ("cachedContents/test", 2)
        )
        prefix = create.await_args.kwargs["config"].contents
        self.assertEqual(
            prefix + GeminiAIProvider._build_contents(retry, skip_sources=2),
            GeminiAIProvider._build_contents(retry),
        )

    def test_plan_reuse_requires_explicit_consistent_edit_scope(self):
        from core.v1.services.agents.prompts import render_prompt

        request_html = AIMessage("user", "HTML only. Fix the click handler.")
        wrapped = AIMessage(
            "user",
            render_prompt(
                "shared/evidence_service_messages",
                "review_comment",
                id="feedback",
                body="Keep the reviewed screen plan unchanged. Fix sign-in.",
            ),
        )
        self.assertTrue(keep_screen_plan((request_html, wrapped)))
        for body in ("Add a screen.", "Change permissions.", "Remove TC-002."):
            with self.subTest(body=body):
                mixed = AIMessage("user", f"HTML only. Fix sign in. {body}")
                self.assertFalse(keep_screen_plan((mixed,)))
        self.assertFalse(keep_screen_plan((AIMessage("assistant", request_html.text),)))
        self.assertFalse(
            keep_screen_plan((AIMessage("user", request_html.text, ("Answer",)),))
        )
        self.assertFalse(
            keep_screen_plan(
                (
                    AIMessage(
                        "user", request_html.text, decision_records=(("A", "B", "C"),)
                    ),
                )
            )
        )
        self.assertFalse(keep_screen_plan(()))
        self.assertFalse(
            keep_screen_plan((request_html, AIMessage("user", "Add a screen.")))
        )
        self.assertFalse(keep_screen_plan((AIMessage("user", "Is it HTML only?"),)))

    async def test_local_html_reuses_only_equivalent_verified_browser_observations(
        self,
    ):
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0].model_copy(update={"screen_id": f"SCR-{i:03}"})
            for i in range(1, 7)
        ]
        inventory = AISource(
            uuid4(),
            "plan.json",
            "prototype_screen_plan",
            "application/json",
            plan.model_dump_json(),
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        seen = []

        async def send(req):
            html = json.loads(req.sources[-1].content)["html"]
            ids = [
                s.screen_id
                for s in plan.screens
                if f'data-screen-id="{s.screen_id}"' in html
            ]
            result = verdict("SCR-001", "Review")
            result.output.coverage = [
                verdict(key, key).output.coverage[0] for key in ids
            ]
            seen.append(ids[0])
            return result

        provider.generate.side_effect = send

        async def review(text, *, checks=(), stale=False):
            app = PrototypeApplication(
                html="<html><body>"
                + "".join(
                    f'<section data-screen-id="{s.screen_id}">'
                    + (text if i == 0 else "Stable")
                    + "A" * 550
                    + "</section>"
                    for i, s in enumerate(plan.screens)
                )
                + "</body></html>"
            )
            report = json.dumps(
                {
                    "html_sha256": "stale"
                    if stale
                    else hashlib.sha256(app.html.encode()).hexdigest(),
                    "result": "passed",
                    "business_checks": checks,
                }
            )
            evidence = AISource(
                uuid5(NAMESPACE_URL, report),
                "navigation-check.json",
                "prototype_browser_evidence",
                "application/json",
                report,
                cacheable=False,
            )
            current = replace(request(), sources=(inventory, evidence))
            seen.clear()
            await review_screens(provider, current, app, storage, [], shared)
            self.assertEqual(current.sources[-1].content, report)
            return sorted(seen)

        both = ["SCR-001", "SCR-004"]
        self.assertEqual(await review("Original"), both)
        self.assertEqual(await review("Changed"), ["SCR-001"])
        self.assertEqual(await review("Changed", checks=("New check",)), both)
        self.assertEqual(await review("Changed", stale=True), both)
        self.assertEqual(shared.await_count, 4)

    async def test_added_screen_keeps_exact_reviews_for_unchanged_groups(self):
        plan = prototype_plan()
        template = plan.screens[0]
        plan.screens = [
            template.model_copy(update={"screen_id": f"SCR-{i:03}"})
            for i in range(1, 7)
        ]
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        seen = []

        async def send(req):
            rows = json.loads(req.sources[-1].content)["screens"]
            result = verdict("SCR-001", "Review")
            result.output.coverage.clear()
            group = []
            for i, screen in enumerate(rows):
                if screen is None:
                    continue
                group.append(i)
                row = verdict(screen["screen_id"], screen["title"]).output.coverage[0]
                row.candidate_location = f"/screens/{i}/title"
                result.output.coverage.append(row)
            seen.append(group)
            return result

        provider.generate.side_effect = send
        await review_screens(provider, request(), plan, storage, [], shared)
        self.assertEqual(sorted(seen), [[0, 1, 2], [3, 4, 5]])
        seen.clear()
        plan.screens.append(template.model_copy(update={"screen_id": "SCR-007"}))
        await review_screens(provider, request(), plan, storage, [], shared)
        self.assertEqual(seen, [[6]])
        seen.clear()
        plan.screens[0].title = "Changed protected title"
        await review_screens(provider, request(), plan, storage, [], shared)
        self.assertEqual(seen, [[0, 1, 2]])
        self.assertEqual(shared.await_count, 3)

    async def test_local_plan_reminder_keeps_other_review_inputs_stable(self):
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0].model_copy(
                update={"screen_id": f"SCR-{i:03}", "requirement_ids": ["REQ-001"]}
            )
            for i in range(1, 7)
        ]
        prior = plan.model_copy(deep=True)
        prior.screens[0].title = "Prior title"
        review = verdict("REQ-001", "Review", True).output
        finding = review.findings[0]
        finding.location = "/screens/0/title"
        scope = plan_checklist_screens(plan, prior, [review.model_dump_json()])
        self.assertEqual(scope, {"SCR-001"})
        user = AIMessage("user", "Never show protected fields")
        hint = AIMessage("user", "Check the corrected title")
        req = replace(request(), messages=(user, hint))
        requests = {}

        async def group(provider, local, candidate, **kw):
            key = min(kw["coverage_subjects"])
            requests[key] = local.messages
            return verdict(key, "Review")

        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        with patch("core.v1.services.prototype.screen_review.review_artifact", group):
            await review_screens(
                AsyncMock(), req, plan, None, [], shared, checklist_screens=scope
            )
        shared.assert_awaited_once()
        self.assertEqual(req.messages, (user, hint))
        self.assertEqual(requests, {"SCR-001": (user, hint), "SCR-004": (user,)})
        finding.issue = "Missing reference to SCR-005"
        self.assertEqual(
            plan_checklist_screens(plan, prior, [review.model_dump_json()]),
            {"SCR-001", "SCR-005"},
        )
        finding.location = "SCR-001 (/screens/0/fields and /screens/0/interactions)"
        self.assertEqual(
            plan_checklist_screens(plan, prior, [review.model_dump_json()]),
            {"SCR-001", "SCR-005"},
        )
        for path in (
            "/journeys/0",
            "/screens/70/title",
            "/screens/1x",
            "SCR-003 (/screens/0/fields)",
            "SCR-001 (/screens/0/fields and /screens/1/title)",
            "SCR-001 (/screens/0/title) and /journeys/0",
        ):
            finding.location = path
            self.assertIsNone(
                plan_checklist_screens(plan, prior, [review.model_dump_json()])
            )
        finding.location = "/screens/0/title"
        review.coverage[0].status = "missing"
        self.assertIsNone(
            plan_checklist_screens(plan, prior, [review.model_dump_json()])
        )
        review.coverage[0].candidate_location = "/screens/3/interactions"
        self.assertEqual(
            plan_checklist_screens(plan, prior, [review.model_dump_json()]),
            {"SCR-001", "SCR-004", "SCR-005"},
        )
        review.coverage[0].evidence = "REQ-999: A different requirement"
        self.assertIsNone(
            plan_checklist_screens(plan, prior, [review.model_dump_json()])
        )
        review.coverage[0].status = "covered"
        prior.screens.reverse()
        self.assertIsNone(
            plan_checklist_screens(plan, prior, [review.model_dump_json()])
        )

    def test_descriptive_screen_pointer_needs_a_bound_gap_and_local_paths(self):
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0].model_copy(
                update={"screen_id": sid, "requirement_ids": ["REQ-001"]}
            )
            for sid in ("SCR-001", "SCR-002")
        ]
        review = verdict("REQ-001", "Review", True).output
        finding = review.findings[0]
        finding.location = (
            "SCR-001 (/screens/0/interactions/0..2, /screens/0/fields "
            "missing totals) at /screens/0/interactions"
        )

        def scope():
            return plan_checklist_screens(plan, plan, [review.model_dump_json()])

        self.assertIsNone(scope())
        gap = finding.model_copy(
            update={
                "item_key": None,
                "evidence": "SCR-001",
                "location": "/screens/0/title",
            }
        )
        review.findings.append(gap)
        self.assertEqual(scope(), {"SCR-001"})
        finding.confidence = "medium"
        self.assertIsNone(scope())
        finding.confidence = "high"
        gap.location = "/screens/1/title"
        self.assertIsNone(scope())
        gap.location = "/screens/0/title"
        for path in (
            "SCR-002 (/screens/0/fields missing totals)",
            "SCR-001 (/screens/0/fields and /screens/1/fields) at /screens/0/fields",
            "SCR-001 (/screens/0/fields missing totals) at /screens/1/fields",
            "SCR-001 (/screens/0/fields and /journeys/0 missing links)",
            "SCR-001 (/screens/0/fields missing totals) at /screens/99/fields",
            "SCR-001 (/screens/99/title missing totals)",
            "SCR-001 (/screens/0/fields and /screens/0x/states missing totals)",
        ):
            with self.subTest(path=path):
                finding.location = path
                self.assertIsNone(scope())
        finding.location = "SCR-001 (/screens/0/fields missing totals)"
        gap.issue = "Review the journey across /screens/1/interactions"
        self.assertEqual(scope(), {"SCR-001", "SCR-002"})
        for path in ("/browser_checks/0", "/journeys/0", "/screens/99/title"):
            gap.issue = f"Also inspect {path}"
            self.assertIsNone(scope())

    def test_screen_summary_keeps_explicit_sources_and_conservative_fallbacks(self):
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0].model_copy(
                update={"screen_id": sid, "requirement_ids": [req, "REQ-009"]}
            )
            for sid, req in (("SCR-001", "REQ-001"), ("SCR-002", "REQ-002"))
        ]
        review = verdict("SCR-001", "Apply", True).output
        review.coverage.append(verdict("SCR-002", "View").output.coverage[0])
        gap = review.coverage[0]
        gap.status = "conflict"
        gap.explanation = "Apply allows an invalid transition"
        finding = review.findings[0]
        finding.location = "/html (Apply)"
        finding.repair_source_ids = ["rule"]
        second = finding.model_copy(
            update={"item_key": "SCR-002", "repair_source_ids": ["roles"]}
        )
        summary = finding.model_copy(
            update={
                "item_key": None,
                "location": gap.candidate_location,
                "evidence": gap.evidence,
                "issue": gap.explanation,
                "correction": gap.coverage_correction,
                "repair_source_ids": None,
            }
        )
        review.findings.extend([second, summary])
        result = _screen_repairs(review, plan)
        self.assertEqual(result[:2], [finding, second])
        self.assertEqual(result[2].repair_source_ids, ["roles", "rule"])
        self.assertEqual(result[2].item_key, "SCR-001")
        self.assertEqual(result[2].issue, gap.explanation)
        self.assertIsNone(summary.repair_source_ids)
        for owner in ("REQ-009", "REQ-002", "SCR-003", None):
            finding.item_key = owner
            self.assertIs(_screen_repairs(review, plan), review.findings)
        finding.item_key = "SCR-001"
        finding.confidence = "medium"
        self.assertIs(_screen_repairs(review, plan), review.findings)
        finding.confidence = "high"
        second.repair_source_ids = None
        self.assertIs(_screen_repairs(review, plan), review.findings)
        second.repair_source_ids = []
        summary.issue = "Different defect"
        self.assertIs(_screen_repairs(review, plan), review.findings)

    async def test_shared_html_review_traces_effects_without_redrafting_the_plan(self):
        plan = prototype_plan()
        inventory = AISource(
            uuid4(),
            "plan.json",
            "prototype_screen_plan",
            "application/json",
            plan.model_dump_json(),
        )
        current = replace(request(), sources=(inventory,))
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        local = AsyncMock(return_value=verdict("SCR-001", "Review"))
        html = PrototypeApplication(
            html="<!doctype html><html><body>"
            + "".join(
                f'<section data-screen-id="{s.screen_id}">{s.title}</section>'
                for s in plan.screens
            )
            + "</body></html>"
        )
        with patch("core.v1.services.prototype.screen_review.review_artifact", local):
            for candidate in (plan, html):
                await review_screens(
                    AsyncMock(), current, candidate, None, [], shared, minimum=1
                )
        planning, application = [c.kwargs["focus"] for c in shared.await_args_list]
        self.assertTrue(application.startswith(planning))
        self.assertNotIn("zero eligible members", planning)
        self.assertIn("zero eligible members", application)
        self.assertIn("did not pass", application)
        self.assertEqual(local.await_count, 2 * ((len(plan.screens) + 2) // 3))
        for prompt in (
            application,
            local.await_args_list[-1].kwargs["review_instruction"],
        ):
            self.assertIn("offline HTML prototype", prompt)
            self.assertIn("backend implementation", prompt)
            self.assertIn("denied actions", prompt)
        self.assertNotIn("offline HTML prototype", planning)

    async def test_only_measured_groups_receive_a_layout_observation(self):
        from core.v1.services.prototype.browser_review import layout_source

        plan = prototype_plan()
        layout = layout_source('{"primary_below_fold":["SCR-002-390"]}')
        ambiguous = layout_source("{}")
        current = replace(request(), sources=(layout, ambiguous))
        shared = AsyncMock(return_value=verdict("REQ-001", "Review"))
        local = AsyncMock(return_value=verdict("SCR-001", "Review"))
        with patch("core.v1.services.prototype.screen_review.review_artifact", local):
            await review_screens(
                AsyncMock(), current, plan, None, [], shared, minimum=1
            )
        shared.assert_awaited_once()
        self.assertEqual(current.sources, (layout, ambiguous))
        self.assertEqual(local.await_count, (len(plan.screens) + 2) // 3)
        for call in local.await_args_list:
            sources = call.args[1].sources
            self.assertIn(ambiguous, sources)
            self.assertEqual(
                layout in sources, "SCR-002" in call.kwargs["coverage_subjects"]
            )

    async def test_group_and_shared_findings_are_joined(self):
        plan = prototype_plan()
        plan.screens = [
            plan.screens[0].model_copy(update={"screen_id": f"SCR-{i:03}"})
            for i in range(1, 7)
        ]
        calls = []
        ready = asyncio.Event()

        async def check(*args, **kwargs):
            if args:
                self.assertFalse(args[1].recovery)
            calls.append(kwargs.get("coverage_subjects", {}))
            if len(calls) == 3:
                ready.set()
            await asyncio.wait_for(ready.wait(), timeout=2)
            if kwargs.get("coverage_subjects"):
                raise QualityReviewError(verdict("SCR-001", "Review", True).output)
            return verdict("REQ-001", "Review")

        with (
            patch("core.v1.services.prototype.screen_review.review_artifact", check),
            self.assertRaises(QualityReviewError) as failed,
        ):
            await review_screens(
                AsyncMock(), replace(request(), recovery=True), plan, None, [], check
            )
        self.assertEqual([len(c) for c in calls], [0, 3, 3])
        self.assertEqual(len(failed.exception.review.findings), 1)
        self.assertEqual(failed.exception.review.coverage[0].evidence, "REQ-001")

    async def test_precheck_only_exercises_failed_journeys(self):
        with patch(
            "core.v1.services.prototype.browser_review._run_batch", return_value=(0, "")
        ) as run:
            await precheck_failed_journeys(
                "html",
                [{}, {}, {}],
                "Business interaction failed. Check 2: failed",
                "image",
            )
        self.assertEqual(run.call_args.args[0]["skip_checks"], [0, 2])

    def test_local_evidence_keeps_complete_linked_cases(self):
        from core.v1.services.prototype.screen_review import screen_evidence

        baseline = AISource(
            uuid4(),
            "cases",
            "test_case_baseline",
            "text/markdown",
            "# Cases\n## TC-001 · One\n- **Requirements:** REQ-001\nCheck value\n"
            "## TC-002 · Two\n- **Requirements:** REQ-002\nCheck scope\n",
        )
        original = replace(request(), sources=(baseline,))
        scoped = screen_evidence(original, {"REQ-001"})
        self.assertIn("Check value", scoped.sources[0].content)
        self.assertNotIn("TC-002", scoped.sources[0].content)
        self.assertIn("TC-002", original.sources[0].content)
