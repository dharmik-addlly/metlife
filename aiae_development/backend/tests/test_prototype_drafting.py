"""Check reviewed draft reuse and prompt-based repair without a live AI provider."""

import asyncio
import hashlib
import json
import shutil
import subprocess
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest, AISource
from core.v1.services.agents.runtime.quality_review import (
    ArtifactQualityReview,
    InvalidReviewResponseError,
    QualityReviewError,
    candidate_contract_id,
)
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.lifecycle.evidence_service import (
    ApprovedEvidence,
    PriorEvidence,
)
from core.v1.services.prototype.application_revision import (
    ApplicationAnchorError,
    HtmlEdit,
    InvalidApplicationRevisionError,
    PrototypeAnchorChoice,
    PrototypeApplicationRevision,
    PrototypePlanRevision,
    PrototypeSyntaxRevision,
    apply_plan_revision,
    apply_revision,
    apply_revision_with_anchor_repair,
    plan_revision_request,
    revision_request,
    syntax_repair_span,
)
from core.v1.services.prototype.browser_review import verify_rendered_navigation
from core.v1.services.prototype.controls import assemble_controls
from core.v1.services.prototype.draft_cache import (
    _application_repair,
    _current_review_feedback,
    _draft_repair,
    _prototype_patch_scope,
    _repair_request,
    reviewed_draft,
)
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.schemas import (
    PrototypeApplication,
    PrototypeBrowserCheck,
    PrototypePlan,
)
from core.v1.services.prototype.validation import (
    invalid,
    validate_navigation,
    validate_plan,
)
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ConflictError, ProviderUnavailableError

TOGGLE_FAILURE = (
    "Business interaction failed. Check 6: Toggle, step 4 (text at #status): "
    "Expected Completed."
)


def html_patch(app, old, new):
    return _agent_result(
        PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text=old, new_text=new)],
        ),
        "p",
    )


def plan_patch(plan, **changes):
    return PrototypePlanRevision(
        plan_sha256=hashlib.sha256(plan.model_dump_json().encode()).hexdigest(),
        **changes,
    )


class PrototypeDraftingTests(unittest.IsolatedAsyncioTestCase):
    def test_plan_patch_allowance_scales_for_broad_edits_and_honors_caller_limit(self):
        request = AIRequest("Plan", (), (), PrototypePlan, "model", "v1", "low")
        plan = prototype_plan()
        screens = [
            plan.screens[0].model_copy(
                update={"screen_id": f"SCR-{i:03}", "route": f"/screen-{i}"}
            )
            for i in range(3, 100)
        ]
        broad = plan.model_copy(update={"screens": [*plan.screens, *screens]})
        route = ["Invalid screen routes for dashboard"]
        changes = ["Revise the screens, journeys and browser checks."]
        self.assertEqual(
            plan_revision_request(request, plan, changes).max_output_tokens, 8192
        )
        self.assertEqual(
            plan_revision_request(request, broad, route).max_output_tokens, 8192
        )
        larger = plan_revision_request(request, broad, changes)
        self.assertGreater(larger.max_output_tokens, 8192)
        self.assertLessEqual(larger.max_output_tokens, 32768)
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001",
                    candidate_location="/title",
                    status="covered",
                    explanation="Screen is present.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location=location,
                    issue="Wrong display",
                    evidence="The approved screen.",
                    correction="Update the displayed state.",
                    severity="material",
                    confidence="high",
                )
                for location in ("PrototypePlan#/screens/0/states", "/title")
            ],
        )
        history = [review.model_dump_json()]
        self.assertEqual(_draft_repair(request, broad, history).max_output_tokens, 8192)
        self.assertEqual(
            _draft_repair(
                request, broad, [*history, "Repair screen coverage."]
            ).max_output_tokens,
            larger.max_output_tokens,
        )
        limited = replace(request, max_output_tokens=4096)
        self.assertEqual(
            plan_revision_request(limited, broad, changes).max_output_tokens, 4096
        )
        self.assertIsNone(request.max_output_tokens)

    async def test_truncated_plan_patch_retries_the_same_findings_with_more_room(self):
        plan = prototype_plan()
        request = AIRequest("Plan", (), (), PrototypePlan, "model", "v1", "low")
        provider = AsyncMock()
        provider.generate.side_effect = [
            StructuredResponseError(
                PrototypePlanRevision, "truncated", "Limit reached"
            ),
            _agent_result(plan_patch(plan, title="Revised"), "repair"),
        ]
        finding = "The task list needs a revised title."

        def validate(candidate):
            if candidate.title != "Revised":
                invalid(finding)

        result = await reviewed_draft(
            provider,
            request,
            validate,
            None,
            [],
            None,
            max_attempts=2,
            initial_candidate=plan,
        )
        first, retry = (call.args[0] for call in provider.generate.await_args_list)
        self.assertEqual(result.title, "Revised")
        self.assertIs(first.response_schema, PrototypePlanRevision)
        self.assertIs(retry.response_schema, PrototypePlanRevision)
        self.assertEqual(first.revision_binding, retry.revision_binding)
        self.assertEqual(first.max_output_tokens, 8192)
        self.assertEqual(retry.max_output_tokens, 16384)
        self.assertIn(finding, retry.messages[-1].text)

    async def test_small_browser_repair_uses_one_complete_suite(self):
        from core.v1.services.prototype.browser_review import precheck_failed_journeys

        checks = [{"steps": [{}] * 8} for _ in range(8)]
        finding = "Business interaction failed. Check 6: toggle failed"
        with patch(
            "core.v1.services.prototype.browser_review._run_batch", return_value=(0, "")
        ) as run:
            await precheck_failed_journeys("html", checks, finding, "image")
            run.assert_not_awaited()
            await precheck_failed_journeys("html", checks * 2, finding, "image")
            run.assert_awaited_once()

    def test_repeated_browser_failure_changes_repair_strategy(self):
        from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt

        plan = AISource(
            uuid4(), "plan", "prototype_screen_plan", "application/json", "{}"
        )
        request = AIRequest(
            load_agent_prompt(AgentPromptName.PROTOTYPE_APPLICATION),
            (),
            (plan,),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        app = PrototypeApplication(
            html="<!doctype html><html><body>" + "Pending " * 12 + "</body></html>"
        )
        failure = TOGGLE_FAILURE
        first = _application_repair(request, app, [failure], failure)
        second = _application_repair(request, app, [failure, failure], failure)
        self.assertLess(
            len(first.system_instruction), len(request.system_instruction) // 2
        )
        self.assertEqual(first.sources, (plan,))
        self.assertIn(app.html, first.messages[-1].text)
        self.assertIn("starting state", second.messages[-3].text)
        self.assertNotEqual(first.messages, second.messages)
        rank = {"low": 0, "medium": 1, "high": 2}
        expected_level = max(
            (
                gemini_config.GEMINI_COMPLEX_THINKING_LEVEL,
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            ),
            key=lambda level: rank.get(level, 1),
        )
        self.assertEqual(second.thinking_level, expected_level)

    async def test_repair_prechecks_shared_controls_and_linked_cases(self):
        from core.v1.services.prototype.browser_review import precheck_failed_journeys

        def check(selector, case):
            return {
                "test_ids": [case],
                "steps": [{"action": "click", "selector": selector}],
            }

        checks = [
            check("#save", "TC-001"),
            check("#save", "TC-002"),
            check("#history", "TC-001"),
            check("#other", "TC-004"),
        ]
        # Every check has a domain-specific setup. Exceed the small-suite cutoff.
        for item in checks:
            item["steps"] += [{"action": "visible", "selector": "output"}] * 16
        with patch(
            "core.v1.services.prototype.browser_review._run_batch",
            new_callable=AsyncMock,
        ) as run:
            run.return_value = (0, "")
            await precheck_failed_journeys(
                "html", checks, "Business interaction failed. Check 1: Save", "image"
            )
        self.assertEqual(run.await_args.args[0]["skip_checks"], [3])

    async def test_repeated_browser_step_survives_checkpoint_resume(self):
        plan = AISource(
            uuid4(), "plan", "prototype_screen_plan", "application/json", "{}"
        )
        request = AIRequest(
            "Prototype", (), (plan,), PrototypeApplication, "fixture", "v1", "low"
        )
        app = application_output()
        finding = TOGGLE_FAILURE
        storage = MemoryArtifactStorage()

        async def run(provider):
            await reviewed_draft(
                provider,
                request,
                lambda _: invalid(finding, browser_check=True),
                "Review",
                [],
                None,
                storage,
                prototype_scope="step",
                max_attempts=1,
            )

        first = LifecycleProvider([_agent_result(app, "html")])
        second = LifecycleProvider([html_patch(app, "</body>", "<!-- edit --></body>")])
        third = AsyncMock()
        third.generate.side_effect = ProviderUnavailableError("provider_unavailable")
        with patch.object(gemini_config, "GEMINI_PROTOTYPE_THINKING_LEVEL", "inherit"):
            for provider in (first, second, third):
                with self.assertRaises(ProviderUnavailableError):
                    await run(provider)
        self.assertEqual(second.requests[0].thinking_level, "low")
        restored = third.generate.await_args.args[0]
        self.assertIn("starting state", restored.messages[-3].text)
        rank = {"low": 0, "medium": 1, "high": 2}
        expected_level = max(
            (
                gemini_config.GEMINI_COMPLEX_THINKING_LEVEL,
                gemini_config.GEMINI_REVIEW_THINKING_LEVEL,
            ),
            key=lambda level: rank.get(level, 1),
        )
        self.assertEqual(restored.thinking_level, expected_level)

    async def test_repeated_identical_browser_step_stops_auto_retry(self):
        plan = AISource(
            uuid4(), "plan", "prototype_screen_plan", "application/json", "{}"
        )
        request = AIRequest(
            "Prototype", (), (plan,), PrototypeApplication, "fixture", "v1", "low"
        )
        app = application_output()
        storage = MemoryArtifactStorage()
        # Different HTML bytes on every attempt bypass exact-bytes repeated_patch.
        current_app = app
        patches = []
        for i in range(5):
            patches.append(
                html_patch(current_app, "</body>", f"<!-- edit {i} --></body>")
            )
            current_app = PrototypeApplication(
                html=current_app.html.replace("</body>", f"<!-- edit {i} --></body>")
            )
        first = LifecycleProvider([_agent_result(app, "html"), *patches])
        with self.assertRaises(ProviderUnavailableError) as caught:
            await reviewed_draft(
                first,
                request,
                lambda _: invalid(TOGGLE_FAILURE, browser_check=True),
                "Review",
                [],
                None,
                storage,
                prototype_scope="step",
                max_attempts=6,
            )
        self.assertTrue(caught.exception.retry_stopped)
        self.assertFalse(caught.exception.retryable_generation)
        self.assertEqual(len(first.requests), 4)

    async def test_cached_conflicting_plan_triggers_repair_instead_of_reuse(self):
        from core.v1.services.prototype.draft_cache import _validated_cache
        from core.v1.storage.json_cache import save_json

        base_steps = [
            dict(action="click", selector='[data-demo-account="reviewer"]'),
            dict(action="click", selector='[data-action="sign-in"]'),
        ]
        data = prototype_plan().model_dump()
        data["browser_checks"] = [
            dict(
                title="Allowed",
                steps=[
                    *base_steps,
                    dict(action="click", selector='[data-action="save"]'),
                    dict(action="visible", selector='[data-status="saved"]'),
                ],
            ),
            dict(
                title="Blocked",
                steps=[
                    *base_steps,
                    dict(action="click", selector='[data-action="save"]'),
                    dict(action="visible", selector='[data-error="denied"]'),
                ],
            ),
        ]
        plan = PrototypePlan.model_validate(data)
        storage = MemoryArtifactStorage()
        key = "cached-plan.json"
        await save_json(
            storage,
            key,
            {"candidate": plan.model_dump(mode="json"), "review_scope": "scope"},
        )
        req = AIRequest("Plan", (), (), PrototypePlan, "fixture", "v1", "low")
        candidate, defect, valid = await _validated_cache(
            storage,
            key,
            req,
            lambda value: validate_plan(value, {"REQ-001"}),
            True,
            lambda _: "scope",
            refresh_feedback=None,
        )
        self.assertFalse(valid)
        self.assertIsNotNone(candidate)
        self.assertIsNotNone(defect)
        self.assertIn("contradictory browser_checks", defect)

    async def test_only_selected_controls_are_inlined_before_validation_and_repair(
        self,
    ):
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        draft = PrototypeApplication(
            html=(
                "<html><body><!--aiae:table--><!--aiae:table-->"
                "<!--aiae:errors--><p>Initial version</p></body></html>"
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(draft, "draft")
        checked = []
        result = await reviewed_draft(provider, request, checked.append, None, [], None)
        self.assertEqual(checked, [result])
        self.assertEqual(result.html.count("window.previewTable ="), 1)
        self.assertIn("window.previewErrors =", result.html)
        self.assertNotIn("previewDecision", result.html)
        self.assertNotIn("<!--aiae:", result.html)
        provider.generate.assert_awaited_once()

    @unittest.skipUnless(shutil.which("node"), "Requires Node for inline controls")
    def test_intake_contract_on_revision_isolates_recovery(self):
        candidate = PrototypeApplication(
            html="<html><body>Preview" + " <p>Demo</p>" * 10 + "</body></html>"
        )
        slot = "<!--aiae:intake-->"
        revision = html_patch(candidate, "Preview", slot + slot).output
        app = apply_revision(candidate, revision)
        self.assertEqual(app.html.count('data-aiae-control="intake"'), 1)
        self.assertEqual(assemble_controls(app), app)
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        repair = revision_request(request, app).messages[-1].text
        self.assertIn(slot, repair)
        self.assertNotIn("const originals = new Map()", repair)
        self.assertIn(hashlib.sha256(app.html.encode()).hexdigest(), repair)
        changed = app.model_copy(
            update={"html": app.html.replace("new Map()", "new Map([])")}
        )
        self.assertIn(
            "new Map([])", revision_request(request, changed).messages[-1].text
        )
        script = app.html.partition('data-aiae-control="intake">')[2]
        script = script.partition("</script>")[0]
        subprocess.run(
            ["node", "-"],
            input="const window = {};\n"
            + script
            + """
            const assert = require("node:assert/strict");
            const create = () => window.previewIntake({
              fields: ["id", "person", "permission", "details"],
              key: "id", subject: "person", withdrawn: row => row.permission === "stop"
            });
            const recovery = create(), normal = create();
            const input = {id: "a", person: "one", permission: "yes", details: ""};
            recovery.accept({...input, details: "fault"});
            const first = normal.accept(input);
            assert.equal(first.kind, "new");
            input.details = "different";
            assert.equal(normal.accept(input).kind, "conflict");
            assert.equal(first.original.details, "");
            const copy = {...first.original, status: "changed"};
            assert.equal(normal.accept(copy).kind, "repeat");
            assert.equal(normal.accept({...copy, permission: "stop"}).blocked, true);
            assert.equal(normal.accept(first.original).blocked, true);
            assert.equal(normal.accept({...first.original, id: "b"}).blocked, true);
            const other = {...copy, id: "c", person: "two"};
            assert.equal(normal.accept(other).blocked, false);
            assert.equal(normal.conflicts().length, 2);
            assert.equal(recovery.conflicts().length, 0);
            assert.throws(() => normal.accept({...first.original, id: ""}));
            """,
            text=True,
            check=True,
            timeout=10,
        )

    @unittest.skipUnless(shutil.which("node"), "Requires Node for inline controls")
    async def test_connected_runtime_keeps_navigation_guarded_and_reset_isolated(self):
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        draft = PrototypeApplication(
            html=(
                "<!doctype html><html><head><title>Demo</title></head><body>"
                '<section data-screen-id="home">Example</section>'
                '<section data-screen-id="private" hidden></section>'
                "<!--aiae:intake--><!--aiae:runtime--></body></html>"
            )
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(draft, "draft")
        app = await reviewed_draft(provider, request, lambda _: None, None, [], None)
        edit = html_patch(app, "Example", "New demo<!--aiae:runtime-->").output
        revised = apply_revision(app, edit)
        self.assertEqual(revised.html.count('data-aiae-control="runtime"'), 1)
        repair = revision_request(request, revised).messages[-1].text
        self.assertIn("<!--aiae:runtime-->", repair)
        self.assertNotIn("const screens = new Map()", repair)
        script = revised.html.partition('data-aiae-control="runtime">')[2]
        script = script.partition("</script>")[0]
        intake = revised.html.partition('data-aiae-control="intake">')[2]
        intake = intake.partition("</script>")[0]
        subprocess.run(
            ["node", "-"],
            input="const window = {scrollTo(x, y) { this.scrollY = y; }};\n"
            + intake
            + script
            + """
            const assert = require("node:assert/strict");
            const entry = {dataset: {screenId: "home"}, hidden: false};
            const privatePage = {dataset: {screenId: "private"}, hidden: true};
            const screens = [entry, privatePage];
            const heading = {focus(options) {
              this.focused = true;
              if (!options?.preventScroll) window.scrollTo(0, 0);
            }};
            for (const page of screens) page.querySelector = () => heading;
            const link = {dataset: {screenTarget: "private"},
                          setAttribute(k, v) { this[k] = v; }};
            const document = {querySelectorAll(selector) {
              return selector === "[data-screen-id]" ? screens : [link];
            }};
            let rendered;
            const app = window.previewRuntime({
              create: mode => ({
                allowed: false, rows: mode === "failure" ? ["fault"] : []
              }),
              canVisit: (state, id) => id === "home" || state.allowed,
              render: (state, id) => {
                rendered = [id, state.rows.length];
                if (id === "private") window.scrollTo(0, 350);
              }
            });
            assert.deepEqual(rendered, ["home", 0]);
            assert.equal(window.prototypePreview.navigate("private"), false);
            assert.equal(privatePage.hidden, true);
            app.state.allowed = true;
            assert.equal(app.navigate("other"), false);
            assert.equal(app.navigate("private"), true);
            assert.equal(entry.hidden, true);
            assert.equal(link["aria-current"], "page");
            assert.equal(heading.focused, true);
            assert.equal(window.scrollY, 350);
            app.state.rows.push("item");
            app.refresh();
            assert.deepEqual(rendered, ["private", 1]);
            app.state.allowed = false;
            app.refresh();
            assert.deepEqual(rendered, ["home", 1]);
            assert.equal(privatePage.hidden, true);
            assert.equal(window.scrollY, 0);
            app.reset("failure");
            assert.deepEqual(app.state.rows, ["fault"]);
            app.reset();
            assert.deepEqual(rendered, ["home", 0]);
            assert.deepEqual(Object.keys(window.prototypePreview), ["navigate"]);
            const input = {key: "shared", value: "original"};
            const demo = window.previewRuntime({
              intake: {fields: ["key", "value"], key: "key"},
              create: (mode, intake) => {
                if (mode === "recovery") intake.accept(input);
                return {intake};
              },
              canVisit: (_, id) => id === "home",
              render() {}
            });
            demo.reset("recovery");
            const recovery = demo.state.intake;
            assert.equal(recovery.accept(input).kind, "repeat");
            recovery.withdraw(input.key);
            assert.equal(recovery.accept(input).blocked, true);
            demo.reset();
            const clean = demo.state.intake;
            const first = clean.accept(input);
            assert.equal(first.kind, "new");
            assert.equal(first.blocked, false);
            demo.refresh();
            assert.equal(clean.accept(input).kind, "repeat");
            assert.equal(clean.accept({...input, value: "changed"}).kind, "conflict");
            assert.equal(clean.conflicts().length, 1);
            assert.equal(recovery.conflicts().length, 0);
            assert.equal(recovery.accept(input).blocked, true);
            """,
            check=True,
            text=True,
            timeout=10,
        )

    def test_shell_repair_preserves_exact_styles_and_full_hash(self):
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        draft = PrototypeApplication(
            html=(
                "<!doctype html><html><head><!--aiae:layout-->"
                "<!--aiae:shell--><!--aiae:shell-->"
                "<style>.card {padding: 32px}</style></head>"
                '<body><main class="card">Original</main></body></html>'
            )
        )
        app = assemble_controls(draft)
        self.assertEqual(app.html.count('data-aiae-control="shell"'), 1)
        self.assertEqual(assemble_controls(app), app)
        repair = revision_request(request, app)
        prompt = repair.messages[-1].text
        self.assertIn("<!--aiae:shell-->", prompt)
        self.assertIn(".card {padding: 32px}", prompt)
        self.assertNotIn("--shell-width: 72rem", prompt)
        self.assertIn(hashlib.sha256(app.html.encode()).hexdigest(), prompt)
        updated = apply_revision(app, html_patch(app, "Original", "New").output)
        self.assertEqual(updated.html, app.html.replace("Original", "New"))
        changed = app.model_copy(update={"html": app.html.replace("72rem", "60rem")})
        self.assertIn(
            "--shell-width: 60rem", revision_request(request, changed).messages[-1].text
        )

    async def test_timeout_resumes_verified_routes_and_checks_without_false_pass(self):
        options = dict(
            storage=MemoryArtifactStorage(),
            cache_scope="s",
            browser_image="sha256:fixture",
        )
        sent = []

        async def execute(*args, stdin):
            body = json.load(stdin)
            sent.append(body)
            token = body["progress_token"]
            if len(sent) == 1:
                return (
                    137,
                    True,
                    (
                        f"{token} route_ok 0 0\n{token} check_ok 0 0\n"
                        f"forged check_ok 1 0\n{token} check 1 3\n"
                    ),
                )
            return 0, False, ""

        checks = [{"title": "one"}, {"title": "two"}]
        routes = [("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")]
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            side_effect=execute,
        ):
            with self.assertRaisesRegex(ConflictError, "business check 2, step 3"):
                await verify_rendered_navigation(
                    "draft", routes, checks=checks, **options
                )
            await verify_rendered_navigation("draft", routes, checks=checks, **options)
            await verify_rendered_navigation("draft", routes, checks=checks, **options)
            self.assertEqual(len(sent), 2)
            self.assertEqual(sent[1]["skip_checks"], [0])
            self.assertEqual(sent[1]["skip_routes"], [0])
            await verify_rendered_navigation("edited", routes, checks=checks, **options)
            self.assertNotIn("skip_routes", sent[2])
            self.assertNotIn("skip_checks", sent[2])

    async def test_large_navigation_overlaps_business_suite_and_keeps_both_results(
        self,
    ):
        waiting = asyncio.Event()
        budgets = {}
        batches = {}

        async def execute(command, name, budget, *, stdin):
            body = json.load(stdin)
            lane = "business" if body.get("business_only") else "routes"
            budgets[lane] = budget
            batches[lane] = (
                len(body["transitions"]),
                body.get("check_offset", 0),
                [check["title"] for check in body["checks"]],
            )
            if len(budgets) == 2:
                waiting.set()
            await asyncio.wait_for(waiting.wait(), 2)
            return 2, False, lane + " failed"

        with (
            patch(
                "core.v1.services.prototype.browser_review.run_container",
                side_effect=execute,
            ),
            self.assertRaises(ProviderUnavailableError) as err,
        ):
            await verify_rendered_navigation(
                "draft",
                [("SCR-001", "SCR-002")] * 20,
                checks=[{"title": str(i), "steps": [{}] * 16} for i in range(8)],
                browser_image="sha256:fixture",
            )
        # Each route adds three steps of work and five seconds of timeout.
        self.assertEqual(batches["routes"], (20, 0, ["0", "1"]))
        self.assertEqual(batches["business"], (0, 2, ["2", "3", "4", "5", "6", "7"]))
        self.assertEqual(budgets, {"routes": 162, "business": 126})
        self.assertIn("business failed", err.exception.detail)
        self.assertIn("routes failed", err.exception.detail)

    async def test_both_browser_suites_report_the_same_script_failure_once(self):
        diagnostic = "The browser could not parse the preview JavaScript."
        with (
            patch(
                "core.v1.services.prototype.browser_review.run_container",
                return_value=(2, False, diagnostic),
            ),
            self.assertRaises(ProviderUnavailableError) as err,
        ):
            await verify_rendered_navigation(
                "draft",
                [("SCR-001", "SCR-002")] * 6,
                checks=[{"steps": [{}]}] * 2,
                browser_image="sha256:fixture",
            )
        self.assertEqual(err.exception.detail, diagnostic)

    def test_missing_parenthesis_in_long_callback_includes_opening_call(self):
        prefix = "/* unrelated */" * 500
        script = prefix + "rows.forEach(row=>{" + "use(row);" * 270
        html = f"<script>{script}}}}});</script>"
        diagnostic = (
            "The browser could not parse the preview JavaScript. "
            f"Check inline script 1, line 1, column {len(script) + 2}. "
            "Parser error: missing ) after argument list"
        )
        left, right, offset = syntax_repair_span(html, [diagnostic])
        self.assertIn("rows.forEach", html[left:right])
        self.assertNotIn(prefix, html[left:right])
        self.assertEqual(html[offset:], "});</script>")

    def test_html_repair_uses_executable_steps_without_repeating_the_walkthrough(self):
        steps = "- **Preconditions:**\nSigned in\n- **Steps:**\n1. Open the details."
        text = (
            '## TC-001 · Details\n- **Business UAT:** {"action":"Open details"}\n'
            + steps
        )
        cases = AISource(uuid4(), "cases", "test_case_baseline", "text/plain", text)
        request = AIRequest(
            "Preview", (), (cases,), PrototypeApplication, "fixture", "v1", "low"
        )
        repair = _application_repair(
            request, application_output(), ["Fix details"], None
        )
        self.assertEqual(repair.sources[0].content, "## TC-001 · Details\n" + steps)
        self.assertEqual(request.sources[0].content, text)

    def test_html_patch_keeps_rules_and_only_selected_extra_evidence(self):
        def source(category):
            return AISource(uuid4(), "data", category, "text/plain", "evidence")

        plan = source("prototype_screen_plan")
        rules = source("requirement_baseline")
        chosen = source("data_flow_design")
        extra = source("context_package")
        request = AIRequest(
            "Preview",
            (),
            (plan, chosen, rules, extra),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-002: Planned action",
                    candidate_location="html",
                    status="missing",
                    explanation="Wrong action",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="html",
                    issue="Wrong action",
                    evidence="Planned action",
                    correction="Fix the action",
                    severity="material",
                    confidence="high",
                )
            ],
        )
        review.findings.append(
            review.findings[0].model_copy(
                update={
                    "item_key": None,
                    "evidence": "REQ-002: Planned action",
                    "correction": "Resolve the missing coverage item "
                    "without inventing policy.",
                }
            )
        )
        for selection, expected in [
            (None, request.sources),
            ([str(uuid4())], request.sources),
            ([str(candidate_contract_id(PrototypeApplication))], (plan, rules)),
            ([], (plan, rules)),
            ([str(chosen.artifact_id)], (plan, rules, chosen)),
        ]:
            review.findings[0].repair_source_ids = selection
            result, targets = _prototype_patch_scope(
                request, [review.model_dump_json(), "Invalid anchor"]
            )
            self.assertEqual(result.sources, expected)
            if result is not request:
                self.assertTrue(all(s.cacheable for s in result.sources[:2]))
                self.assertFalse(any(s.cacheable for s in result.sources[2:]))
            self.assertEqual(
                targets, {"REQ-001", "REQ-002"} if result is not request else set()
            )

    def test_decision_repair_keeps_context_and_recorded_reply(self):
        baseline = AISource(
            uuid4(), "requirements", "requirement_baseline", "text/plain", "Rules"
        )
        context = replace(baseline, artifact_id=uuid4(), category="context_package")
        unrelated = replace(
            baseline, artifact_id=uuid4(), category="architecture_design"
        )
        reply = AIMessage("user", "Recorded answer: unknown permission blocks contact.")
        request = AIRequest(
            "Preview",
            (reply,),
            (baseline, context, unrelated),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001: Suppression",
                    candidate_location="/html",
                    status="missing",
                    explanation="Unknown permission allows contact",
                )
            ],
            decision_checks=[
                dict(
                    pending_decision="Handling unknown permission",
                    candidate_assertion="Treat unknown as eligible",
                    candidate_location="/html",
                    status="conflict",
                    explanation="Conflicts with the recorded answer",
                )
            ],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="/html",
                    issue="Unknown permission allows contact",
                    evidence="REQ-001: Suppression",
                    correction="Block contact when permission is unknown",
                    severity="blocker",
                    confidence="high",
                    repair_source_ids=[],
                )
            ],
        )
        decision = review.decision_checks[0]
        review.findings.append(
            review.findings[0].model_copy(
                update=dict(
                    item_key=None,
                    issue=decision.explanation,
                    evidence=decision.pending_decision,
                    correction=decision.decision_correction,
                    repair_source_ids=None,
                )
            )
        )
        scoped, _ = _prototype_patch_scope(request, [review.model_dump_json()])
        self.assertEqual(scoped.sources, (baseline, context))
        repair = _repair_request(scoped, application_output(), ["Correct suppression"])
        self.assertEqual(repair.messages.count(reply), 1)

    def test_local_html_repair_reuses_exact_rules_and_their_references(self):
        baseline = AISource(
            uuid4(),
            "rules",
            "requirement_baseline",
            "text/markdown",
            "Shared approval policy\n"
            "## REQ-001 Filtering\nApply REQ-002 before showing totals.\n"
            "## REQ-002 Eligibility\nRespect the policy in REQ-003.\n"
            "## REQ-003 Consent\nHold unknown consent.\n"
            "## REQ-004 Logos\nUse the approved logo.\n"
            "## Global constraints\nThis is a synthetic preview.\n",
        )
        request = AIRequest(
            "Preview", (), (baseline,), PrototypeApplication, "fixture", "v1", "low"
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001: Filtering",
                    candidate_location="/html",
                    status="missing",
                    explanation="Totals ignore the filter",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="/html",
                    issue="Totals ignore the filter",
                    evidence="REQ-001: Filtering",
                    correction="Apply filters before counting",
                    severity="material",
                    confidence="high",
                    repair_source_ids=[],
                )
            ],
        )
        scoped, ids = _prototype_patch_scope(request, [review.model_dump_json()])
        self.assertEqual(ids, {"REQ-001"})
        self.assertEqual(scoped.sources[0].artifact_id, baseline.artifact_id)
        self.assertEqual(
            scoped.sources[0].content,
            baseline.content.split("## REQ-004")[0]
            + "## Global constraints\nThis is a synthetic preview.\n",
        )
        plan = replace(baseline, artifact_id=uuid4(), category="prototype_screen_plan")
        local, _ = _prototype_patch_scope(
            replace(request, sources=(baseline, plan)), [review.model_dump_json()]
        )
        self.assertEqual(local.sources, (plan, scoped.sources[0]))
        self.assertTrue(local.sources[0].cacheable)
        self.assertFalse(local.sources[1].cacheable)
        # Unscoped or ambiguous findings need the original evidence.
        review.findings[0].item_key = None
        scoped, _ = _prototype_patch_scope(request, [review.model_dump_json()])
        self.assertEqual(scoped.sources, request.sources)

    async def test_only_passing_checks_survive_a_check_edit_on_identical_html(self):
        sent = []

        async def execute(*args, stdin):
            sent.append(json.load(stdin))
            if len(sent) == 1:
                return (
                    2,
                    False,
                    "".join(
                        f"{sent[0]['progress_token']} check_ok {i} 0\n"
                        for i in range(40)
                    )
                    + "Second action failed",
                )
            return 0, False, ""

        options = dict(
            storage=MemoryArtifactStorage(),
            cache_scope="sample",
            browser_image="sha256:" + "a" * 64,
        )
        checks = [{"title": str(i)} for i in range(41)]
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            side_effect=execute,
        ):
            with self.assertRaises(ProviderUnavailableError) as caught:
                await verify_rendered_navigation(
                    "original", [], checks=checks, **options
                )
            self.assertEqual(caught.exception.detail, "Second action failed")
            checks[-1]["title"] = "updated"
            await verify_rendered_navigation("original", [], checks=checks, **options)
            await verify_rendered_navigation("edited", [], checks=checks, **options)
        self.assertEqual(sent[1]["skip_checks"], list(range(40)))
        self.assertNotIn("skip_checks", sent[2])

    async def test_interrupted_preview_is_rechecked_after_model_change(self):
        storage = MemoryArtifactStorage()
        app = application_output()
        request = AIRequest("Preview", (), (), PrototypeApplication, "old", "v1", "low")
        provider = LifecycleProvider([_agent_result(app, "html")])
        with self.assertRaises(InterruptedError):
            await reviewed_draft(
                provider,
                request,
                AsyncMock(side_effect=InterruptedError()),
                "Review",
                [],
                None,
                storage,
                prototype_scope="project-a",
            )
        updated = replace(request, model="new", prompt_version="v2")
        check = AsyncMock()
        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            return_value=_agent_result({}, "review"),
        ) as review:
            for _ in range(2):
                result = await reviewed_draft(
                    provider,
                    updated,
                    check,
                    "Review",
                    [],
                    None,
                    storage,
                    prototype_scope="project-a",
                )
                self.assertEqual(result, app)
            self.assertEqual(len(provider.requests), 1)
            review.assert_awaited_once()
            self.assertEqual(check.await_count, 2)
            other = application_output("Different project")
            provider.results.append(_agent_result(other, "other"))
            result = await reviewed_draft(
                provider,
                request,
                check,
                "Review",
                [],
                None,
                storage,
                prototype_scope="project-b",
            )
            self.assertEqual(result, other)

    def test_plan_patch_respects_final_inventory_limits_before_merge(self):
        plan = prototype_plan()
        check = PrototypeBrowserCheck(
            title="Open",
            steps=[
                dict(action="click", selector="#open"),
                dict(action="visible", selector="#item"),
            ],
        )
        for field in ("browser_checks", "update_checks", "add_checks"):
            plan_patch(plan, **{field: [check] * 16})
            with self.assertRaisesRegex(ValueError, field):
                plan_patch(plan, **{field: [check] * 17})
        for field in ("title", "summary", "design_guidance", "coverage"):
            with self.assertRaisesRegex(ValueError, field):
                plan_patch(plan, **{field: [] if field == "coverage" else ""})

    def test_add_and_correct_checks_without_rewriting_the_full_plan(self):
        plan = prototype_plan()
        check = PrototypeBrowserCheck(
            title="Open",
            steps=[
                dict(action="click", selector="#open"),
                dict(action="visible", selector="#item"),
            ],
        )
        plan.browser_checks = [check]
        updated = check.model_copy(deep=True)
        updated.steps[-1].selector = "#product"
        added = check.model_copy(deep=True, update={"title": "Cancel"})
        added.steps[0].selector = "#cancel"
        patch = plan_patch(plan, update_checks=[updated], add_checks=[added])
        result = apply_plan_revision(plan, patch)
        self.assertEqual(result.browser_checks, [updated, added])
        self.assertEqual(plan.browser_checks, [check])
        for edits in (
            dict(add_checks=[added], browser_checks=[]),
            dict(add_checks=[added, added]),
            dict(add_checks=[added.model_copy(update={"title": " open "})]),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_plan_revision(plan, plan_patch(plan, **edits))
        with self.assertRaises(ProviderUnavailableError):
            apply_plan_revision(result, patch)

    async def test_filter_check_patches_plan_before_rendering_html(self):
        plan = prototype_plan()
        check = PrototypeBrowserCheck(
            title="Filter qualifying records",
            steps=[
                dict(action="select", selector="#band", value="High"),
                dict(action="count", selector="#results tr", value="1"),
                dict(action="text", selector="#results", value="A-12"),
            ],
        )
        untouched = PrototypeBrowserCheck(
            title="Open a record",
            steps=[
                dict(action="click", selector="#open"),
                dict(action="visible", selector="#record"),
            ],
        )
        plan.browser_checks = [untouched, check]
        corrected = check.model_copy(deep=True)
        corrected.steps[-1].selector = "#results tr td.record-id"
        provider = LifecycleProvider(
            [
                _agent_result(plan, "plan"),
                _agent_result(plan_patch(plan, update_checks=[corrected]), "patch"),
            ]
        )
        result = await reviewed_draft(
            provider,
            AIRequest("Plan", (), (), PrototypePlan, "fixture", "v1", "low"),
            lambda value: validate_plan(value, {"REQ-001"}),
            None,
            [],
            None,
        )
        self.assertEqual(result.browser_checks, [untouched, corrected])
        self.assertEqual(result.screens, plan.screens)
        self.assertIs(provider.requests[-1].response_schema, PrototypePlanRevision)
        for edits in (
            dict(update_checks=[corrected, corrected]),
            dict(update_checks=[corrected], browser_checks=[]),
            dict(update_checks=[corrected.model_copy(update={"title": "Missing"})]),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_plan_revision(plan, plan_patch(plan, **edits))
        self.assertEqual(plan.browser_checks, [untouched, check])

    async def test_browser_receipt_reuses_only_identical_successful_checks(self):
        storage = MemoryArtifactStorage()
        image = "sha256:" + "a" * 64
        options = dict(storage=storage, cache_scope="project", browser_image=image)
        html = "<section>Business preview</section>"
        transitions = [("SCR-001", "SCR-002")]
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            new_callable=AsyncMock,
        ) as run:
            run.side_effect = [
                (2, False, "Missing action"),
                (0, False, ""),
                (0, False, ""),
                (0, False, ""),
            ]
            with self.assertRaises(ProviderUnavailableError):
                await verify_rendered_navigation(html, transitions, **options)
            await verify_rendered_navigation(html, transitions, **options)
            await verify_rendered_navigation(html, transitions, **options)
            self.assertEqual(run.await_count, 2)
            await verify_rendered_navigation(html, [("SCR-001", "SCR-003")], **options)
            await verify_rendered_navigation(
                html, transitions, **{**options, "browser_image": "sha256:" + "b" * 64}
            )
            self.assertEqual(run.await_count, 4)

    async def test_renaming_a_verified_browser_journey_avoids_a_browser_start(self):
        check = {
            "title": "Save sample",
            "test_ids": ["TC-001"],
            "screen_ids": ["SCR-001"],
            "steps": [
                {"action": "click", "selector": "#save"},
                {"action": "text", "selector": "output", "value": "Saved"},
            ],
        }
        options = dict(
            storage=MemoryArtifactStorage(),
            cache_scope="project",
            browser_image="sha256:" + "a" * 64,
        )
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            new_callable=AsyncMock,
            return_value=(0, False, ""),
        ) as run:
            await verify_rendered_navigation("html", [], checks=[check], **options)
            await verify_rendered_navigation(
                "html", [], checks=[{**check, "title": "Store sample"}], **options
            )
            self.assertEqual(run.await_count, 1)
            changed = {
                **check,
                "steps": [
                    check["steps"][0],
                    {**check["steps"][1], "value": "Rejected"},
                ],
            }
            await verify_rendered_navigation("html", [], checks=[changed], **options)
            self.assertEqual(run.await_count, 2)

    async def test_new_complete_review_replaces_resolved_findings_in_repair_prompt(
        self,
    ):
        candidate = prototype_plan()
        baseline = AISource(
            uuid4(), "rules", "requirement_baseline", "text/plain", "Rules"
        )
        extra = replace(baseline, artifact_id=uuid4(), category="data_flow_design")
        request = AIRequest(
            "Plan the prototype",
            (),
            (baseline, extra),
            PrototypePlan,
            "fake",
            "v1",
            "low",
        )
        provider = AsyncMock()
        first = candidate.model_copy(update={"summary": "First action"})
        provider.generate.side_effect = [
            _agent_result(candidate, "d"),
            _agent_result(plan_patch(candidate, summary=first.summary), "p"),
            _agent_result(plan_patch(first, summary="Second action"), "q"),
        ]

        def rejected(issue):
            return QualityReviewError(
                ArtifactQualityReview(
                    coverage=[
                        dict(
                            evidence="Approved journey",
                            candidate_location="screens",
                            status="covered",
                            explanation="Journey is present.",
                        )
                    ],
                    decision_checks=[],
                    findings=[
                        dict(
                            item_key="REQ-001",
                            location="screens",
                            issue=issue,
                            evidence="Approved journey",
                            correction="Update the named action.",
                            repair_source_ids=[],
                            severity="material",
                            confidence="high",
                        )
                    ],
                )
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[
                rejected("Missing first action"),
                rejected("Missing second action"),
                _agent_result(candidate, "full"),
            ],
        ) as reviews:
            await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "Review",
                [],
                None,
                review_messages=(),
                required_coverage_ids={"REQ-001", "REQ-002"},
            )
        self.assertEqual(reviews.call_args_list[0].args[1].sources, (baseline, extra))
        self.assertEqual(reviews.call_count, 3)
        for call in reviews.call_args_list:
            self.assertEqual(
                call.kwargs["required_coverage_ids"], {"REQ-001", "REQ-002"}
            )
            self.assertEqual(call.args[1].sources, (baseline, extra))
        self.assertIn(
            "Missing second action", reviews.call_args.args[1].messages[-1].text
        )
        self.assertNotIn(
            "Missing first action", reviews.call_args.args[1].messages[-1].text
        )
        self.assertEqual(reviews.call_args.args[1].sources, (baseline, extra))
        self.assertEqual(provider.generate.call_args.args[0].sources, (baseline,))
        messages = provider.generate.call_args.args[0].messages
        self.assertTrue(any("Missing second action" in m.text for m in messages))
        self.assertFalse(any("Missing first action" in m.text for m in messages))

    async def test_first_business_review_can_patch_the_last_browser_repair(self):
        draft = application_output()
        source = AISource(
            uuid4(), "rules", "requirement_baseline", "text/plain", "Rules"
        )
        plan = replace(source, artifact_id=uuid4(), category="prototype_screen_plan")
        request = AIRequest(
            "Preview", (), (source, plan), PrototypeApplication, "fixture", "v1", "low"
        )
        first = html_patch(draft, "</body>", "<p>Saved</p></body>")
        repaired = apply_revision(draft, first.output)
        provider = AsyncMock()
        provider.generate.side_effect = (
            first,
            html_patch(repaired, "<p>Saved</p>", "<p role='status'>Saved</p>"),
        )
        failure = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001: Save",
                    candidate_location="html",
                    status="missing",
                    explanation="Save is not announced",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        checked = []

        def check(value):
            checked.append(value)
            if value == draft:
                invalid("Business interaction failed. Save status is missing.")

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[QualityReviewError(failure), _agent_result(repaired, "pass")],
        ) as reviews:
            result = await reviewed_draft(
                provider,
                request,
                check,
                "Full review",
                [],
                None,
                max_attempts=2,
                reserve_review_repair=True,
                initial_candidate=draft,
                edit_prior=False,
                review_messages=(),
                required_coverage_ids={"REQ-001"},
                prototype_scope="project",
            )
        self.assertEqual(reviews.call_count, 2)
        self.assertEqual(checked, [draft, repaired, result])
        self.assertIn("role='status'", result.html)

    async def test_html_patch_and_other_regressions_are_reviewed_together(self):
        draft = application_output()
        source = AISource(
            uuid4(), "rules", "requirement_baseline", "text/plain", "Rules"
        )
        plan = replace(source, artifact_id=uuid4(), category="prototype_screen_plan")
        extra = replace(source, artifact_id=uuid4(), category="test_case_baseline")
        report = replace(
            source,
            artifact_id=uuid4(),
            category="prototype_browser_evidence",
            cacheable=False,
        )
        request = AIRequest(
            "Preview",
            (),
            (source, extra, plan),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        provider = AsyncMock()
        first_patch = html_patch(draft, "</body>", "<p>Saved</p></body>")
        broken = apply_revision(draft, first_patch.output)
        provider.generate.side_effect = (
            first_patch,
            html_patch(broken, "<p>Saved</p>", "<p role='status'>Saved</p>"),
        )
        failure = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001: Save",
                    candidate_location="html",
                    status="missing",
                    explanation="Save is missing",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    item_key="REQ-001",
                    location="html",
                    issue="Save is missing",
                    evidence="REQ-001: Save",
                    correction="Show save status",
                    severity="material",
                    confidence="high",
                    repair_source_ids=[],
                )
            ],
        )
        regression = failure.model_copy(deep=True)
        regression.findings[0].issue = "Unrelated navigation is broken"
        regression.findings[0].item_key = "REQ-002"
        storage = MemoryArtifactStorage()

        def check(candidate):
            if candidate == broken:
                invalid("Business interaction failed. Save status is not announced.")

        with (
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=[
                    QualityReviewError(failure),
                    QualityReviewError(regression),
                ],
            ) as reviews,
            self.assertRaises(QualityReviewError) as rejected,
        ):
            await reviewed_draft(
                provider,
                request,
                check,
                "Full review",
                [],
                None,
                storage,
                max_attempts=3,
                initial_candidate=draft,
                edit_prior=False,
                review_messages=(),
                required_coverage_ids={"REQ-001", "REQ-002"},
                review_sources=lambda: (report,),
                prototype_scope="project",
            )
        self.assertIn("Unrelated navigation", rejected.exception.detail)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            PrototypeApplicationRevision,
        )
        first, browser_repair = [
            call.args[0] for call in provider.generate.call_args_list
        ]
        self.assertEqual(first.sources, (source, plan))
        self.assertEqual(browser_repair.sources, (plan,))
        self.assertIn("Save status is not announced", browser_repair.messages[-2].text)
        self.assertNotIn("Save is missing", browser_repair.messages[-2].text)
        self.assertEqual(reviews.await_count, 2)
        full = reviews.call_args_list[-1]
        checklist = full.args[1].messages[-1].text
        self.assertIn("Save is missing", checklist)
        self.assertIn("Save status is not announced", checklist)
        self.assertEqual(full.args[1].sources, (*request.sources, report))
        self.assertEqual(full.kwargs["required_coverage_ids"], {"REQ-001", "REQ-002"})
        self.assertTrue(full.kwargs["require_candidate_quotes"])
        self.assertIn("role='status'", full.args[2].html)
        self.assertTrue(all(key.endswith(".repair.json") for key in storage.values))

    @patch(
        "core.v1.services.prototype.draft_cache.gemini_config.GEMINI_REVIEW_THINKING_LEVEL",
        "high",
    )
    async def test_lighter_review_only_for_small_single_role_screen_plans(self):
        request = AIRequest(
            "Prototype", (), (), PrototypePlan, "fixture", "v1", "medium"
        )
        simple = prototype_plan()
        simple.criterion_coverage = []
        multi_role = simple.model_copy(deep=True)
        multi_role.screens[0].roles.append("manager")
        undecided = simple.model_copy(deep=True)
        undecided.screens[0].open_decisions.append("Which region?")
        for plan, expected in [
            (simple, "medium"),
            (multi_role, None),
            (undecided, None),
            (prototype_plan(), None),
        ]:
            provider = LifecycleProvider([_agent_result(plan, "plan")])
            with patch(
                "core.v1.services.prototype.draft_cache.review_artifact"
            ) as reviewer:
                await reviewed_draft(
                    provider,
                    request,
                    lambda _: None,
                    "Check",
                    [],
                    None,
                    prototype_scope="project",
                )
            self.assertIn("explicit sign-out", provider.requests[0].messages[-1].text)
            self.assertEqual(reviewer.await_args.kwargs.get("thinking_level"), expected)
            self.assertEqual(reviewer.await_args.args[1].messages, request.messages)

    async def test_only_initial_html_and_first_edit_use_compact_diagrams(self):
        def source(category, **data):
            return AISource(
                uuid4(), category, category, "application/json", json.dumps(data)
            )

        sources = (
            source("requirement_baseline"),
            source("data_mapping_feasibility"),
            source("prototype_screen_plan"),
            source(
                "data_flow_design",
                evidence={
                    "steps": ["permission"],
                    "workflows": ["view"],
                    "required_views": ["menu"],
                    "branch_key": "index",
                },
            ),
            source(
                "entity_relationship_design", entities=["user"], data_controls=["read"]
            ),
            source("architecture_design", decisions=["offline"]),
        )
        request = AIRequest(
            "Preview", (), sources, PrototypeApplication, "fixture", "v1", "low"
        )
        draft = application_output()
        for prior in (None, draft):
            provider = AsyncMock()
            provider.generate.return_value = (
                html_patch(draft, "</body>", "<p>Saved</p></body>")
                if prior
                else _agent_result(draft, "draft")
            )
            with patch(
                "core.v1.services.prototype.draft_cache.review_artifact"
            ) as reviewer:
                await reviewed_draft(
                    provider,
                    request,
                    lambda _: None,
                    "check",
                    [],
                    None,
                    initial_candidate=prior,
                    prototype_scope="project",
                    review_messages=(),
                )
            sent = provider.generate.await_args.args[0].sources
            self.assertEqual(sent[:3], sources[:3])
            self.assertEqual(
                json.loads(sent[3].content)["evidence"], {"steps": ["permission"]}
            )
            self.assertEqual(json.loads(sent[4].content), {"data_controls": ["read"]})
            self.assertEqual(len(sent), 5)
            self.assertNotIn("architecture_design", {s.category for s in sent})
            self.assertEqual(reviewer.await_args.args[1].sources, sources)

    async def test_business_checks_run_even_without_unverified_links(self):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        original = AISource(
            uuid4(), "brief.md", "general_document", "text/markdown", "Review consent."
        )
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="business-checks-fixture",
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        plan = prototype_plan()
        plan.browser_checks = [
            PrototypeBrowserCheck.model_validate(
                {
                    "title": "Save a decision",
                    "steps": [
                        {"action": "click", "selector": "#save"},
                        {
                            "action": "text",
                            "selector": "#result",
                            "value": "Decision saved",
                        },
                    ],
                }
            )
        ]
        provider = LifecycleProvider(
            [_agent_result(plan, "plan"), _agent_result(application_output(), "html")]
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                return_value="browser",
            ),
            patch(
                "core.v1.services.prototype.browser_review._run_probe",
                return_value=(0, ""),
            ) as probe,
            patch.object(provider, "generate", wraps=provider.generate) as generate,
        ):
            rules = replace(original, artifact_id=uuid4(), category="business_rules")
            await draft_prototype(
                provider, evidence, source_documents=(original, rules)
            )

        payload = probe.await_args.args[0]
        self.assertEqual(payload["transitions"], [])
        self.assertEqual(payload["checks"], [plan.browser_checks[0].model_dump()])
        for call in generate.await_args_list:
            current = call.args[0]
            self.assertIn(original, current.sources)
            if current.response_schema is PrototypeApplication:
                self.assertIn(rules, current.sources)
                self.assertIn(
                    "prototype_screen_plan", {s.category for s in current.sources}
                )
            else:
                self.assertIn(rules, current.sources)
        self.assertIn(rules, generate.await_args.args[0].sources)
        report = next(
            s
            for s in generate.await_args.args[0].sources
            if s.category == "prototype_browser_evidence"
        )
        self.assertFalse(report.cacheable)
        self.assertIn('"business_checks": ["Save a decision"]', report.content)
        self.assertIn('"primary_tour_outcome_checked": false', report.content)

    async def test_empty_repair_retries_against_the_same_html(self):
        draft = application_output()
        unchanged = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(draft.html.encode()).hexdigest(),
            edits=[],
        )
        replacement = draft.model_copy(
            update={"html": draft.html.replace("</body>", "<p>Corrected</p></body>")}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(draft, "draft"),
            _agent_result(unchanged, "same"),
            html_patch(draft, "</body>", "<p>Corrected</p></body>"),
        ]

        def check(candidate):
            if candidate == draft:
                invalid("The confirmation must remain visible after saving.")

        result = await reviewed_draft(provider, request, check, None, [], None)

        self.assertEqual(result, replacement)
        latest = provider.generate.await_args.args[0]
        self.assertIs(latest.response_schema, PrototypeApplicationRevision)
        self.assertIn(draft.html, latest.messages[-1].text)
        self.assertIn("confirmation must remain visible", latest.messages[0].text)
        self.assertIn("made no change", latest.messages[0].text)
        self.assertIn(
            "Latest check:\nThe confirmation must remain visible",
            latest.messages[0].text,
        )
        self.assertIn("at least one", latest.messages[0].text)
        self.assertNotEqual(latest.thinking_level, "low")

    async def test_located_syntax_repair_uses_only_the_saved_html_and_diagnostic(self):
        app = application_output()
        repair = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="</body>", new_text="<p>Repaired</p></body>")],
        )
        source = AISource(
            uuid4(),
            "approved.md",
            "requirement_baseline",
            "text/plain",
            "Approved flow",
        )
        request = AIRequest(
            "Prototype", (), (source,), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()

        def check(candidate):
            if candidate == app:
                invalid(diagnostic)

        for diagnostic in (
            "The browser could not parse the preview JavaScript. "
            "Check inline script 1, line 1, column 39.",
            "Browser alert/confirm/prompt calls are unavailable in the sandbox.",
        ):
            provider.generate.side_effect = [
                _agent_result(app, "draft"),
                _agent_result(repair, "repair"),
            ]
            result = await reviewed_draft(provider, request, check, None, [], None)
            repair_request = provider.generate.call_args.args[0]
            self.assertEqual(result, apply_revision(app, repair))
            self.assertEqual(repair_request.sources, ())
            self.assertIn(diagnostic, repair_request.messages[-2].text)

    async def test_saved_syntax_failure_recovers_after_bad_anchor_without_full_html(
        self,
    ):
        good = application_output()
        script = 'const title = "📋";\nconst row = {name: "Customer"};'
        good = good.model_copy(
            update={
                "html": good.html.replace(
                    "</body>",
                    f'<script type="application/json">{{"ignored":1}}</script>'
                    f"<script>{script}</script></body>",
                )
            }
        )
        bad = good.model_copy(
            update={"html": good.html.replace('"Customer"};', '"Customer";')}
        )
        # The fixture's existing inline script is the first compiled script.
        syntax = (
            "The browser could not parse the preview JavaScript. "
            "Check inline script 2, line 2, column 30."
        )
        span = syntax_repair_span(bad.html, [syntax])
        self.assertIsNotNone(span)
        start, end, _ = span
        replacement = bad.html[start:end].replace('"Customer";', '"Customer"};')
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            PrototypeSyntaxRevision(replacement=replacement), "local syntax repair"
        )
        storage = MemoryArtifactStorage()
        key = (
            "prototype-cache/"
            + hashlib.sha256(b"test-scope:PrototypeApplication").hexdigest()
            + ".repair.json"
        )
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "test", "v1", "low"
        )
        # First persist a prior run's syntax error, then simulate its old anchor retry.
        first = AsyncMock()
        first.generate.return_value = _agent_result(bad, "draft")

        def check(candidate):
            if candidate == bad:
                invalid(syntax)
            self.assertEqual(candidate.html, good.html)

        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                first,
                request,
                check,
                None,
                [],
                None,
                storage,
                prototype_scope="test-scope",
                max_attempts=1,
            )
        saved = json.loads(storage.values[key])
        saved["feedback"] = (
            "Every old_text must uniquely match the current HTML; copy exact anchors."
        )
        saved["feedback_history"].append(saved["feedback"])
        storage.values[key] = json.dumps(saved).encode()
        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            storage,
            prototype_scope="test-scope",
        )
        self.assertEqual(result.html, good.html)
        provider.generate.assert_awaited_once()
        sent = provider.generate.call_args.args[0]
        self.assertIs(sent.response_schema, PrototypeSyntaxRevision)
        self.assertFalse(sent.sources)
        self.assertIn("Customer", sent.messages[0].text)
        self.assertNotIn(bad.html, sent.messages[0].text)
        self.assertEqual(
            json.loads(storage.values[key])["candidate"]["html"], good.html
        )

    async def test_duplicate_declaration_repair_sees_earlier_binding_and_widens_on_noop(
        self,
    ):
        script = "const eventTime = Date.now();" + "/* filler */" * 260
        duplicate = "const   eventTime = Date.now();"
        draft = application_output()
        bad = draft.model_copy(
            update={
                "html": draft.html.replace(
                    "</body>",
                    f"<script>{script}{duplicate}consume(eventTime);</script></body>",
                )
            }
        )
        expected = bad.model_copy(update={"html": bad.html.replace(duplicate, "")})
        diagnostic = (
            "The browser could not parse the preview JavaScript. "
            f"Check inline script 2, line 1, column {len(script) + 9}. "
            "Parser error: Identifier 'eventTime' has already been declared"
        )
        span = syntax_repair_span(bad.html, [diagnostic])
        self.assertIn("const eventTime = Date.now();", bad.html[span[0] : span[1]])
        provider = AsyncMock()
        seen = []

        async def propose(request):
            self.assertIs(request.response_schema, PrototypeSyntaxRevision)
            self.assertFalse(request.sources)
            message = request.messages[0].text
            self.assertIn("Identifier 'eventTime' has already been declared", message)
            fragment = message.split("\n", 2)[-1]
            seen.append(fragment)
            if len(seen) == 2:
                self.assertIn("fragment was unchanged", request.messages[-1].text)
            return _agent_result(
                PrototypeSyntaxRevision(
                    replacement=fragment
                    if len(seen) == 1
                    else fragment.replace(duplicate, ""),
                ),
                "syntax-edit",
            )

        provider.generate.side_effect = propose

        def check(candidate):
            if candidate == bad:
                invalid(diagnostic)
            self.assertEqual(candidate, expected)

        result = await reviewed_draft(
            provider,
            AIRequest("Preview", (), (), PrototypeApplication, "fixture", "v1", "low"),
            check,
            None,
            [],
            None,
            initial_candidate=bad,
            edit_prior=False,
            max_attempts=3,
        )
        self.assertEqual(result, expected)
        self.assertEqual(len(seen), 2)

    async def test_browser_conflict_keeps_the_exact_draft_for_revalidation(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(app, "application")
        storage = MemoryArtifactStorage()
        check = AsyncMock(
            side_effect=[ConflictError("Browser unavailable"), None, None]
        )

        with self.assertRaises(ConflictError):
            await reviewed_draft(provider, request, check, None, [], None, storage)
        result = await reviewed_draft(provider, request, check, None, [], None, storage)

        self.assertEqual(result, app)
        self.assertEqual(provider.generate.await_count, 1)

    async def test_browser_journey_repair_uses_reviewed_plan_and_rechecks_evidence(
        self,
    ):
        app = application_output()
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="</body>", new_text="<p>Repaired</p></body>")],
        )
        plan = AISource(
            uuid4(), "plan.json", "prototype_screen_plan", "application/json", "{}"
        )
        baseline = replace(plan, artifact_id=uuid4(), category="requirement_baseline")
        request = AIRequest(
            "Prototype",
            (),
            (baseline, plan),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(app, "draft"),
            _agent_result(revision, "repair"),
        ]

        def check(candidate):
            if candidate == app:
                invalid("Unexpected state in the demo after login.", browser_check=True)

        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            result = await reviewed_draft(provider, request, check, "Review", [], None)

        self.assertEqual(result, apply_revision(app, revision))
        self.assertEqual(provider.generate.call_args.args[0].sources, (plan,))
        self.assertEqual(review.call_args.args[1].sources, (baseline, plan))
        symptom = "Unexpected state in the demo after login."
        self.assertIn(symptom, str(provider.generate.call_args.args[0].messages))
        self.assertNotIn(symptom, str(review.call_args.args[1].messages))

    async def test_scoped_prototype_review_starts_with_an_edit_of_the_prior_html(self):
        app = application_output()
        comment = AIMessage("user", "Make only the mobile layout change in SCR-001.")
        request = AIRequest(
            "Prototype",
            (comment,),
            (),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[
                HtmlEdit(old_text="</style>", new_text="form{flex-wrap:wrap}</style>")
            ],
        )
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(revision, "scope-edit")
        storage = MemoryArtifactStorage()

        def check(output):
            validate_navigation(
                output, prototype_plan(), defer_rendered_navigation=False
            )

        for _ in range(2):
            result = await reviewed_draft(
                provider,
                request,
                check,
                None,
                [],
                None,
                storage,
                initial_candidate=app,
                review_messages=(comment,),
            )
            self.assertEqual(result, apply_revision(app, revision))
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            PrototypeApplicationRevision,
        )
        self.assertEqual(provider.generate.await_count, 1)

    def test_prototype_repair_uses_open_findings_and_the_latest_structural_failure(
        self,
    ):
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Unrelated covered behavior",
                    candidate_location="Saved views",
                    status="covered",
                    explanation="Previous checks passed.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="saveReminderPref",
                    issue="The reminder choice is lost.",
                    evidence="The save handler only renders a message.",
                    correction="Save the preference on the active user record.",
                    severity="material",
                    confidence="high",
                )
            ],
        ).model_dump_json()
        prior = ["Resolved sign-in failure", review]
        open_findings = (
            "saveReminderPref: The reminder choice is lost.\n"
            "Save the preference on the active user record."
        )
        self.assertEqual(_current_review_feedback(prior), [open_findings])
        self.assertEqual(
            _current_review_feedback([*prior, "HTML patch requires a unique anchor."]),
            [open_findings, "HTML patch requires a unique anchor."],
        )

    async def test_cut_off_json_keeps_the_html_prefix_for_an_anchored_edit(self):
        complete = application_output()
        prefix = complete.html.split("<body", 1)[0] + "<body"
        partial = PrototypeApplication(html=prefix)
        provider = AsyncMock()
        provider.generate.side_effect = [
            StructuredResponseError(
                PrototypeApplication,
                "truncated",
                "Limit reached",
                raw=json.dumps({"html": prefix})[:-2],
            ),
            html_patch(partial, "<body", "<body" + complete.html.split("<body", 1)[1]),
        ]
        result = await reviewed_draft(
            provider,
            AIRequest("Preview", (), (), PrototypeApplication, "model", "v", "low"),
            lambda app: validate_navigation(
                app, prototype_plan(), defer_rendered_navigation=False
            ),
            None,
            [],
            None,
        )
        self.assertEqual(result, complete)
        self.assertIs(
            provider.generate.call_args.args[0].response_schema,
            PrototypeApplicationRevision,
        )

    async def test_truncated_application_repairs_only_its_unfinished_tail(self):
        app = application_output()
        broken = app.model_copy(
            update={"html": app.html.split("<body", 1)[0] + "<body><header class="}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )

        def check(output):
            validate_navigation(
                output, prototype_plan(), defer_rendered_navigation=False
            )

        for resume in (False, True):
            with self.subTest(resume=resume):
                storage = MemoryArtifactStorage()
                provider = AsyncMock()
                continuation = html_patch(
                    broken,
                    "<body><header class=",
                    "<body" + app.html.split("<body", 1)[1],
                )
                if resume:
                    provider.generate.return_value = _agent_result(broken, "draft")
                    with self.assertRaises(ProviderUnavailableError):
                        await reviewed_draft(
                            provider,
                            request,
                            check,
                            None,
                            [],
                            None,
                            storage,
                            max_attempts=1,
                        )
                    provider.reset_mock()
                    provider.generate.side_effect = [continuation]
                else:
                    provider.generate.side_effect = [
                        _agent_result(broken, "draft"),
                        continuation,
                    ]
                result = await reviewed_draft(
                    provider, request, check, None, [], None, storage, max_attempts=2
                )
                self.assertEqual(result, app)
                replacement = provider.generate.call_args.args[0]
                self.assertIs(replacement.response_schema, PrototypeApplicationRevision)
                self.assertIn(broken.html, replacement.messages[-1].text)
                self.assertFalse(
                    any(key.endswith(".repair.json") for key in storage.values)
                )

    def test_identity_edit_does_not_invalidate_the_remaining_anchored_patch(self):
        app = application_output()
        patch = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[
                HtmlEdit(old_text="absent", new_text="absent"),
                HtmlEdit(old_text="<", new_text="<"),
                HtmlEdit(old_text="</body>", new_text="<p>Fixed</p></body>"),
            ],
        )
        self.assertEqual(
            apply_revision(app, patch).html,
            app.html.replace("</body>", "<p>Fixed</p></body>"),
        )
        with self.assertRaises(InvalidApplicationRevisionError):
            apply_revision(app, patch.model_copy(update={"html_sha256": "0" * 64}))
        with self.assertRaises(InvalidApplicationRevisionError):
            apply_revision(app, patch.model_copy(update={"edits": patch.edits[:2]}))
        patch.edits[0].new_text = "actual change"
        with self.assertRaises(InvalidApplicationRevisionError):
            apply_revision(app, patch)

    async def test_invalid_anchor_retries_patch_and_still_validates(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )
        provider = AsyncMock()
        bad_patch = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[HtmlEdit(old_text="no such anchor", new_text="replacement")],
        )
        updated = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Fixed</p></body>")}
        )
        provider.generate.side_effect = [
            _agent_result(bad_patch, "patch"),
            html_patch(app, "</body>", "<p>Fixed</p></body>"),
        ]
        seen = []

        def check(value):
            seen.append(value)
            if value == app:
                invalid("The first screen needs a visible result.")
            validate_navigation(
                value, prototype_plan(), defer_rendered_navigation=False
            )

        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            max_attempts=2,
            initial_candidate=app,
        )
        self.assertEqual(result, updated)
        self.assertEqual(seen, [app, updated])
        self.assertEqual(
            [
                call.args[0].response_schema
                for call in provider.generate.await_args_list
            ],
            [PrototypeApplicationRevision, PrototypeApplicationRevision],
        )
        self.assertIn(
            "visible result", provider.generate.call_args.args[0].messages[-2].text
        )

    async def test_ambiguous_anchor_keeps_other_edits_and_uses_exact_selected_match(
        self,
    ):
        app = application_output()
        panels = (
            "<div id='first'><p>Pending</p></div><div id='second'><p>Pending</p></div>"
        )
        app = app.model_copy(
            update={"html": app.html.replace("</body>", panels + "</body>")}
        )
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(app.html.encode()).hexdigest(),
            edits=[
                HtmlEdit(old_text="</body>", new_text="<p>Revision applied</p></body>"),
                HtmlEdit(old_text="<p>Pending</p>", new_text="<p>Second approved</p>"),
            ],
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(revision, "revision"),
            _agent_result(PrototypeAnchorChoice(occurrences=[2]), "anchor"),
        ]
        source = AISource(
            uuid4(),
            "Business rules",
            "requirement_baseline",
            "text/plain",
            "Rules are only needed for the full patch",
        )
        request = AIRequest(
            "Preview", (), (source,), PrototypeApplication, "fixture", "v1", "low"
        )

        def check(value):
            if value == app:
                invalid("Show the approval result on the second panel.")
            self.assertIn("id='first'><p>Pending</p>", value.html)
            self.assertIn("id='second'><p>Second approved</p>", value.html)
            self.assertIn("Revision applied", value.html)

        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            initial_candidate=app,
            edit_prior=False,
        )
        self.assertIn("<p>Second approved</p>", result.html)
        sent = provider.generate.call_args.args[0]
        self.assertIs(sent.response_schema, PrototypeAnchorChoice)
        self.assertEqual(sent.sources, ())
        self.assertIn("Match 2", sent.messages[0].text)
        self.assertEqual(provider.generate.await_count, 2)
        both = apply_revision(app, revision, {2: (1, 2)})
        self.assertEqual(both.html.count("<p>Second approved</p>"), 2)
        self.assertIn("Revision applied", both.html)

    async def test_last_attempt_patch_still_requires_review_and_can_resume(self):
        app = application_output()
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "fixture", "low"
        )
        updated = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Fixed</p></body>")}
        )
        bad_patch = PrototypeApplicationRevision(html_sha256="0" * 64, edits=[])
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(bad_patch, "stale"),
            html_patch(app, "</body>", "<p>Fixed</p></body>"),
        ]

        def check(value):
            if value == app:
                invalid("The first screen needs a visible result.")
            validate_navigation(
                value, prototype_plan(), defer_rendered_navigation=False
            )

        with (
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=ProviderUnavailableError("provider_unavailable"),
            ) as reviewer,
            self.assertRaises(ProviderUnavailableError) as raised,
        ):
            await reviewed_draft(
                provider,
                request,
                check,
                "Review",
                [],
                None,
                storage,
                max_attempts=2,
                initial_candidate=app,
            )
        self.assertEqual(raised.exception.error_code, "provider_unavailable")
        self.assertEqual(reviewer.await_args.args[2], updated)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertTrue(all(k.endswith(".repair.json") for k in storage.values))

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            return_value=_agent_result(updated, "review"),
        ) as reviewer:
            result = await reviewed_draft(
                provider,
                request,
                check,
                "Review",
                [],
                None,
                storage,
                initial_candidate=app,
            )
        self.assertEqual(result, updated)
        self.assertEqual(reviewer.await_args.args[2], updated)
        self.assertEqual(provider.generate.await_count, 2)

    @staticmethod
    def sign_in_inventory():
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="entry-fixture",
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        plan = prototype_plan()
        plan.screens[0].fields[0].name = "password_plaintext"
        return evidence, plan

    async def test_html_finding_strengthens_the_plan_without_rewriting_the_app(self):
        evidence, _ = self.sign_in_inventory()
        plan = prototype_plan()
        app = application_output()
        original = PrototypeBrowserCheck(
            title="Check contact",
            steps=[
                dict(action="click", selector="#review"),
                dict(action="visible", selector="#contact"),
            ],
        )
        plan.browser_checks = [original]
        stronger = PrototypeBrowserCheck(
            title=original.title,
            steps=[
                *original.steps,
                dict(action="text", selector="#result", value="New"),
            ],
        )
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="REQ-001",
                    candidate_location="/html",
                    candidate_quote="Review",
                    status="covered",
                    explanation="The review screen is present.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="reviewed-screen-plan.json -> /evidence/browser_checks/0",
                    issue="The 'Check contact' journey accepts seeded data.",
                    severity="material",
                    confidence="high",
                    evidence="Record exists",
                    correction="Verify the new record.",
                ),
                dict(
                    location="/html",
                    issue="Check the permission guard.",
                    severity="material",
                    confidence="high",
                    evidence="Guard",
                    correction="Verify the current permission.",
                ),
            ],
        )
        snapshots = []

        async def assess(provider, request, candidate, **kwargs):
            snapshots.append(candidate)
            if len(snapshots) == 2:
                raise QualityReviewError(review)
            if len(snapshots) == 4:
                self.assertIn("permission guard", request.messages[-1].text)
                updated = next(
                    s for s in request.sources if s.category == "prototype_screen_plan"
                )
                self.assertIn("#result", updated.content)
            return _agent_result(review.model_copy(update={"findings": []}), "review")

        async def generate(request):
            if request.response_schema is PrototypePlan:
                return _agent_result(plan, "plan")
            if request.response_schema is PrototypeApplication:
                return _agent_result(app, "html")
            self.assertIs(request.response_schema, PrototypePlanRevision)
            self.assertEqual(request.sources, ())
            self.assertEqual(request.messages[-1].text, app.html)
            return _agent_result(plan_patch(plan, update_checks=[stronger]), "checks")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                return_value="browser",
            ),
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                return_value=(),
            ) as browser,
            patch(
                "core.v1.services.prototype.draft_cache.review_artifact",
                side_effect=assess,
            ),
        ):
            storage = MemoryArtifactStorage()
            result = await draft_prototype(provider, evidence, storage=storage)
            first_run = list(browser.await_args_list)
            resumed = await draft_prototype(provider, evidence, storage=storage)
            self.assertEqual(resumed.output, result.output)
        self.assertEqual(provider.generate.await_count, 3)
        self.assertEqual(snapshots, [plan, app, result.output.plan, app])
        self.assertEqual(result.output.application, app)
        self.assertEqual(result.output.plan.browser_checks, [stronger])
        self.assertEqual(plan.browser_checks, [original])
        self.assertEqual(
            [len(c.kwargs["checks"][0]["steps"]) for c in first_run],
            [2, 3],
        )

    async def test_inventory_failure_drains_browser_setup(self):
        await self._interrupt_inventory(cancel=False)

    async def test_inventory_cancellation_drains_browser_setup(self):
        await self._interrupt_inventory(cancel=True)

    async def _interrupt_inventory(self, *, cancel):
        evidence, plan = self.sign_in_inventory()
        started = asyncio.Event()
        drained = asyncio.Event()
        reviewing = asyncio.Event()

        async def prepare():
            started.set()
            try:
                await asyncio.Future()
            finally:
                drained.set()

        async def generate(request):
            if request.response_schema is PrototypePlan:
                return _agent_result(plan, "plan")
            self.assertIs(request.response_schema, ArtifactQualityReview)
            await asyncio.wait_for(started.wait(), 2)
            reviewing.set()
            if cancel:
                await asyncio.Future()
            raise ProviderUnavailableError("provider_unavailable")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        with patch(
            "core.v1.services.prototype.drafting.prepare_prototype_browser",
            side_effect=prepare,
        ) as browser:
            draft = asyncio.create_task(draft_prototype(provider, evidence))
            if cancel:
                await asyncio.wait_for(reviewing.wait(), 2)
                draft.cancel()
            with self.assertRaises(
                asyncio.CancelledError if cancel else ProviderUnavailableError
            ):
                await draft
        browser.assert_awaited_once()
        self.assertEqual(provider.generate.await_count, 2)
        self.assertTrue(drained.is_set())

    async def test_browser_startup_overlaps_html_and_drains_on_exit(self):
        for outcome in ("success", "failure", "cancel"):
            with self.subTest(outcome=outcome):
                await self._exercise_browser_startup(outcome)

    async def _exercise_browser_startup(self, outcome):
        evidence, plan = self.sign_in_inventory()
        started = asyncio.Event()
        writing = asyncio.Event()
        drained = asyncio.Event()
        provider = LifecycleProvider(
            [
                _agent_result(plan, "plan"),
                _agent_result(application_output(), "html"),
            ]
        )

        async def prepare():
            started.set()
            try:
                await writing.wait()
                if outcome != "success":
                    await asyncio.Future()
                return "sha256:browser"
            finally:
                drained.set()

        async def generate(request):
            if request.response_schema is PrototypeApplication:
                await started.wait()
                writing.set()
                if outcome == "failure":
                    raise ProviderUnavailableError("provider_unavailable")
                if outcome == "cancel":
                    await asyncio.Future()
            return await provider.generate(request)

        writer = AsyncMock()
        writer.generate.side_effect = generate
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                side_effect=prepare,
            ) as browser,
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                return_value=(),
            ) as verify,
        ):
            task = asyncio.create_task(draft_prototype(writer, evidence))
            try:
                await asyncio.wait_for(writing.wait(), 2)
                if outcome == "cancel":
                    task.cancel()
                if outcome == "success":
                    await asyncio.wait_for(task, 2)
                    verify.assert_awaited_once()
                    self.assertEqual(
                        verify.await_args.kwargs["browser_image"],
                        "sha256:browser",
                    )
                else:
                    error = (
                        asyncio.CancelledError
                        if outcome == "cancel"
                        else ProviderUnavailableError
                    )
                    with self.assertRaises(error):
                        await asyncio.wait_for(task, 2)
                    verify.assert_not_awaited()
                browser.assert_awaited_once()
                self.assertTrue(drained.is_set())
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def test_static_sign_in_link_still_requires_browser_verification(self):
        evidence, plan = self.sign_in_inventory()
        app = application_output()
        blocked = LifecycleProvider(
            [_agent_result(plan, "plan"), _agent_result(app, "html")]
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                side_effect=ConflictError("The isolated browser is unavailable."),
            ),
            patch.object(blocked, "generate", wraps=blocked.generate) as generate,
            self.assertRaises(ConflictError),
        ):
            await draft_prototype(blocked, evidence)
        self.assertEqual(
            [call.args[0].response_schema for call in generate.await_args_list],
            [PrototypePlan, ArtifactQualityReview, PrototypeApplication],
        )

        provider = LifecycleProvider(
            [_agent_result(plan, "plan"), _agent_result(app, "html")]
        )
        with (
            patch(
                "core.v1.services.prototype.drafting.prepare_prototype_browser",
                return_value="sha256:browser",
            ),
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                new_callable=AsyncMock,
            ) as verify,
            patch.object(provider, "generate", wraps=provider.generate) as generate,
        ):
            await draft_prototype(provider, evidence)
        verify.assert_awaited_once_with(
            app.html,
            [],
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=[(journey.actor, journey.screen_ids) for journey in plan.journeys],
            browser_image="sha256:browser",
        )
        browser_source = next(
            s
            for s in generate.call_args.args[0].sources
            if s.category == "prototype_browser_evidence"
        )
        report = json.loads(browser_source.content)
        self.assertEqual(
            report["html_sha256"], hashlib.sha256(app.html.encode()).hexdigest()
        )
        self.assertEqual(report["sign_in_journey"], [["SCR-001", "SCR-002"]])

    async def test_recheck_browser_rejection_after_probe_change_before_patching(self):
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        app = application_output()
        storage = MemoryArtifactStorage()
        options = dict(storage=storage, prototype_scope="browser-retry", max_attempts=1)
        finding = "The action stayed on the same screen without visible feedback."
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                LifecycleProvider([_agent_result(app, "html")]),
                request,
                lambda _: invalid(finding, browser_check=True),
                "Review behavior",
                [],
                None,
                **options,
            )
        key = next(k for k in storage.values if k.endswith(".repair.json"))
        saved = json.loads(storage.values[key])
        self.assertEqual(saved["browser_finding"], finding)
        # A current rejection still calls for a scoped patch, not a redundant replay.
        repair = AsyncMock()
        repair.generate.side_effect = ProviderUnavailableError("provider_unavailable")
        validate = AsyncMock()
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                repair, request, validate, "Review behavior", [], None, **options
            )
        validate.assert_not_awaited()
        self.assertIs(
            repair.generate.await_args.args[0].response_schema,
            PrototypeApplicationRevision,
        )
        self.assertTrue(saved.pop("browser_probe_sha256"))
        # Legacy workers last recorded a no-op patch, masking the earlier finding.
        saved["feedback"] = "The patch made no change. Try a different edit."
        saved["feedback_history"].append(saved["feedback"])
        storage.values[key] = json.dumps(saved).encode()
        provider = AsyncMock()
        validate = AsyncMock()
        with patch("core.v1.services.prototype.draft_cache.review_artifact") as review:
            result = await reviewed_draft(
                provider,
                request,
                validate,
                "Review behavior",
                [],
                None,
                **options,
            )
        self.assertEqual(result, app)
        validate.assert_awaited_once_with(app)
        provider.generate.assert_not_awaited()
        review.assert_awaited_once()
        self.assertEqual(review.await_args.args[1].messages, request.messages)

    async def test_recheck_saved_runtime_navigation_before_requesting_a_rewrite(self):
        source_id = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=source_id,
            object_id=source_id,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="runtime-control-fixture",
            source=AISource(
                source_id,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        rendered = application_output()
        button = '<button data-screen-target="SCR-002">Review</button>'
        rendered.html = rendered.html.replace(button, "").replace(
            "document.querySelectorAll('[data-screen-target]').forEach",
            "document.querySelector('[data-screen-id]').insertAdjacentHTML("
            f"'beforeend', '{button}');"
            "document.querySelectorAll('[data-screen-target]').forEach",
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        fake = LifecycleProvider(
            [_agent_result(prototype_plan(), "plan"), _agent_result(rendered, "html")]
        )

        async def generate_then_stop(request):
            if request.response_schema is PrototypeApplicationRevision:
                raise ProviderUnavailableError("provider_unavailable")
            return await fake.generate(request)

        provider.generate.side_effect = generate_then_stop
        with (
            patch(
                "core.v1.services.prototype.drafting.verify_rendered_navigation",
                side_effect=lambda *_, **__: invalid(
                    "Put the real button or link for each listed action "
                    "inside its initial HTML."
                ),
            ),
            self.assertRaises(ProviderUnavailableError),
        ):
            await draft_prototype(provider, evidence, storage=storage)
        self.assertTrue(any(key.endswith(".repair.json") for key in storage.values))

        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        with patch(
            "core.v1.services.prototype.drafting.verify_rendered_navigation",
            new_callable=AsyncMock,
        ) as verify:
            result = await draft_prototype(resumed, evidence, storage=storage)
        verify.assert_awaited_once_with(
            rendered.html,
            [("SCR-001", "SCR-002")],
            storage=storage,
            cache_scope=str(evidence.artifact_id),
        )
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )
        self.assertEqual(result.output.application, rendered)

    async def test_html_only_patch_reuses_exact_plan_review_but_rechecks_html(self):
        key = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=key,
            object_id=key,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="original",
            source=AISource(
                key, "requirements.md", "requirement_baseline", "text/markdown", source
            ),
            review_messages=(),
            prior=None,
        )
        storage = MemoryArtifactStorage()
        app = application_output()
        provider = LifecycleProvider(
            [_agent_result(prototype_plan(), "plan"), _agent_result(app, "app")]
        )
        first = await draft_prototype(provider, evidence, storage=storage)
        prior_id = uuid4()
        prior = PriorEvidence(
            artifact_id=prior_id,
            object_id=prior_id,
            checksum_sha256=first.response_hash,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                prior_id,
                "prior.json",
                "prior_html_prototype",
                "application/json",
                first.output.model_dump_json(),
            ),
        )
        comment = AIMessage("user", "HTML only. Increase the base font size.")
        for decisions, expected_reviews in (
            ((), 1),
            ((AIMessage("user", "Use 16px for accessible body text."),), 2),
        ):
            with self.subTest(decisions=decisions):
                update = replace(
                    evidence,
                    prior=prior,
                    review_messages=(comment,),
                    decision_messages=decisions,
                    fingerprint="update",
                )
                provider.results.append(html_patch(app, "14px", "16px"))
                with patch.object(
                    provider, "generate", wraps=provider.generate
                ) as call:
                    result = await draft_prototype(provider, update, storage=storage)
                reviews = [
                    c.args[0]
                    for c in call.await_args_list
                    if c.args[0].response_schema is ArtifactQualityReview
                ]
                self.assertEqual(len(reviews), expected_reviews)
                self.assertIn(comment.text, str(reviews[-1].messages))
                self.assertEqual(result.output.plan, first.output.plan)
                self.assertIn("16px", result.output.application.html)

    async def test_qa_only_revision_reuses_approved_html_with_current_input_lineage(
        self,
    ):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="fixture",
            source=AISource(
                identifier,
                "requirements.md",
                "requirement_baseline",
                "text/markdown",
                source,
            ),
            review_messages=(),
            prior=None,
        )
        qa_id = uuid4()
        qa = PriorEvidence(
            artifact_id=qa_id,
            object_id=qa_id,
            checksum_sha256="a" * 64,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                qa_id,
                "cases.md",
                "test_case_baseline",
                "text/markdown",
                "TC-001 Review",
            ),
        )
        evidence = replace(evidence, additional=(qa,))
        plan = prototype_plan()
        plan.coverage[0].screen_ids = []
        first = await draft_prototype(
            LifecycleProvider(
                [
                    _agent_result(plan, "plan"),
                    _agent_result(application_output(), "html"),
                ]
            ),
            evidence,
        )
        self.assertEqual(
            first.output.plan.coverage[0].screen_ids, ["SCR-001", "SCR-002"]
        )
        prior_id = uuid4()
        prior = PriorEvidence(
            artifact_id=prior_id,
            object_id=prior_id,
            checksum_sha256=first.response_hash,
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                prior_id,
                "prior.json",
                "prior_html_prototype",
                "application/json",
                first.output.model_dump_json(),
            ),
        )
        for changed in (
            "none",
            "qa",
            "requirements",
            "data",
            "whole-prototype",
            "revalidate",
        ):
            with self.subTest(inputs_changed=changed):
                current = replace(evidence, prior=prior)
                if changed == "requirements":
                    current = replace(current, object_id=uuid4())
                elif changed == "qa":
                    current = replace(
                        current,
                        additional=(
                            replace(qa, object_id=uuid4(), checksum_sha256="b" * 64),
                        ),
                    )
                elif changed == "revalidate":
                    current = replace(current, object_id=uuid4(), revalidate_prior=True)
                elif changed == "data":
                    current = replace(
                        current,
                        additional=(
                            *current.additional,
                            replace(
                                qa,
                                source=replace(
                                    qa.source, category="data_mapping_feasibility"
                                ),
                            ),
                        ),
                    )
                elif changed == "whole-prototype":
                    current = replace(
                        current,
                        review_messages=(
                            AIMessage(
                                "user", "Redesign the workspace in both languages."
                            ),
                        ),
                    )
                provider = LifecycleProvider(
                    [
                        _agent_result(prototype_plan(), "plan"),
                        _agent_result(application_output(), "html"),
                    ]
                )
                result = await draft_prototype(provider, current)
                if changed in {"requirements", "data", "whole-prototype"}:
                    application_request = provider.requests[1]
                    self.assertIs(
                        provider.requests[0].response_schema, PrototypePlanRevision
                    )
                    self.assertIs(
                        application_request.response_schema,
                        PrototypeApplicationRevision,
                    )
                    self.assertEqual(application_request.thinking_level, "medium")
                    self.assertNotIn(
                        "## Inventory:", application_request.system_instruction
                    )
                    self.assertIn(
                        "prototype_screen_plan",
                        [source.category for source in application_request.sources],
                    )
                    if changed == "whole-prototype":
                        self.assertEqual(
                            application_request.messages[0], current.review_messages[0]
                        )
                else:
                    self.assertEqual(len(provider.requests), 0)
                    self.assertEqual(
                        result.output.application, first.output.application
                    )

                self.assertEqual(
                    next(
                        item.object_id
                        for item in result.output.inputs
                        if item.kind == "test_case_baseline"
                    ),
                    current.additional[0].object_id,
                )

    async def test_invalid_reviewer_response_retries_same_application_candidate(self):
        output = application_output()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(output, "a"),
            _agent_result(
                {"coverage": [], "decision_checks": [], "findings": []}, "r0"
            ),
            _agent_result(
                ArtifactQualityReview(
                    coverage=[
                        {
                            "evidence": "A contact review screen is planned.",
                            "candidate_location": "SCR-001",
                            "status": "covered",
                            "explanation": "The screen exists.",
                        }
                    ],
                    decision_checks=[],
                    findings=[],
                ),
                "r",
            ),
        ]
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
        )

        result = await reviewed_draft(
            provider,
            request,
            lambda _: None,
            "Review HTML",
            [],
            None,
        )

        draft, first_review, retry = [
            call.args[0] for call in provider.generate.await_args_list
        ]
        self.assertEqual(result, output)
        self.assertIs(draft.response_schema, PrototypeApplication)
        self.assertIs(first_review.response_schema, ArtifactQualityReview)
        self.assertEqual(first_review.sources, retry.sources)
        self.assertEqual(first_review.messages, retry.messages[:-1])
        self.assertIn("coverage: too_short", retry.messages[-1].text)

    async def test_exhausted_review_resumes_candidate_without_redrafting(self):
        candidate = application_output()
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            *[ProviderUnavailableError("provider_invalid_response") for _ in range(3)],
        ]
        with self.assertRaises(InvalidReviewResponseError):
            await reviewed_draft(
                provider, request, lambda _: None, "Review HTML", [], None, storage
            )
        self.assertEqual(provider.generate.await_count, 4)
        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        for _ in range(2):
            result = await reviewed_draft(
                resumed, request, lambda _: None, "Review HTML", [], None, storage
            )
            self.assertEqual(result, candidate)
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_semantic_checkpoint_repairs_only_its_exact_rejected_application(
        self,
    ):
        app = application_output()
        revised = app.model_copy(
            update={"html": app.html.replace("</body>", "<p>Done</p></body>")}
        )
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        provider = LifecycleProvider(
            [_agent_result(app, "a"), _agent_result(revised, "b")]
        )
        storage = MemoryArtifactStorage()
        review = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Submission confirmation",
                    candidate_location="html",
                    status="missing",
                    explanation="Confirmation is absent.",
                )
            ],
            decision_checks=[],
            findings=[
                dict(
                    location="html",
                    issue="Confirmation is absent.",
                    evidence="Confirm submission.",
                    correction="Show a confirmation after submission.",
                    severity="material",
                    confidence="high",
                )
            ],
        )

        async def draft(request=request, store=storage, stage="prototype"):
            return await reviewed_draft(
                provider,
                request,
                lambda _: None,
                "Review HTML",
                [],
                None,
                store,
                max_attempts=1,
                stage=stage,
            )

        with patch(
            "core.v1.services.prototype.draft_cache.review_artifact",
            side_effect=[QualityReviewError(review), _agent_result({}, "r")],
        ) as reviewer:
            with self.assertRaises(QualityReviewError) as first:
                await draft()
            self.assertTrue(first.exception.recoverable_response)
            (saved,) = storage.values.values()
            self.assertEqual(
                json.loads(saved)["candidate"], app.model_dump(mode="json")
            )
            self.assertFalse(json.loads(saved)["pending_review"])
            self.assertEqual(await draft(), revised)
            self.assertEqual(await draft(), revised)
            self.assertEqual(reviewer.await_count, 2)
        self.assertEqual(
            [item.response_schema for item in provider.requests],
            [PrototypeApplication, PrototypeApplicationRevision],
        )
        self.assertIn(
            "Show a confirmation",
            provider.requests[-1].messages[-1].text
            + provider.requests[-1].messages[-2].text,
        )

        for context, store, stage in [
            (replace(request, prompt_version="v2"), storage, "prototype"),
            (request, None, "prototype"),
            (request, MemoryArtifactStorage(), "synthetic_data"),
        ]:
            with self.subTest(
                stage=stage, version=context.prompt_version, stored=store is not None
            ):
                provider.results.append(_agent_result(app, "x"))
                with (
                    patch(
                        "core.v1.services.prototype.draft_cache.review_artifact",
                        side_effect=QualityReviewError(review),
                    ),
                    self.assertRaises(QualityReviewError) as failure,
                ):
                    await draft(context, store, stage)
                self.assertIs(
                    provider.requests[-1].response_schema, PrototypeApplication
                )
                self.assertEqual(
                    failure.exception.recoverable_response,
                    context.prompt_version == "v2",
                )

        for unreadable in [None, {"candidate": {"html": "different"}}]:
            provider.results.append(_agent_result(app, "x"))
            with (
                patch(
                    "core.v1.services.prototype.draft_cache.read_json",
                    return_value=unreadable,
                ),
                patch(
                    "core.v1.services.prototype.draft_cache.review_artifact",
                    side_effect=QualityReviewError(review),
                ),
            ):
                with self.assertRaises(QualityReviewError) as failure:
                    await draft(store=MemoryArtifactStorage())
                self.assertFalse(failure.exception.recoverable_response)

    async def test_review_timeout_resumes_review_of_the_validated_draft(self):
        candidate = application_output()
        request = AIRequest(
            "Generate HTML", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        storage = MemoryArtifactStorage()
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(candidate, "draft"),
            ProviderUnavailableError("provider_timeout"),
        ]
        with self.assertRaises(ProviderUnavailableError) as failure:
            await reviewed_draft(
                provider, request, lambda _: None, "Review HTML", [], None, storage
            )
        self.assertEqual(failure.exception.error_code, "provider_timeout")
        resumed = AsyncMock()
        resumed.generate.side_effect = LifecycleProvider([]).generate
        result = await reviewed_draft(
            resumed, request, lambda _: None, "Review HTML", [], None, storage
        )
        self.assertEqual(result, candidate)
        resumed.generate.assert_awaited_once()
        self.assertIs(
            resumed.generate.call_args.args[0].response_schema, ArtifactQualityReview
        )

    async def test_resume_keeps_semantic_findings_after_a_structural_repair_failure(
        self,
    ):
        initial = application_output()
        broken = initial.model_copy(
            update={
                "html": initial.html.replace("<html", "<not-html", 1),
            }
        )
        request = AIRequest(
            "Prototype fixture",
            (),
            (),
            PrototypeApplication,
            "fixture",
            "fixture",
            "low",
        )
        missing = ArtifactQualityReview(
            coverage=[
                dict(
                    evidence="Review action submits a decision",
                    candidate_location="html",
                    status="missing",
                    explanation="Submit action has no handler",
                )
            ],
            decision_checks=[],
            findings=[],
        )
        clear = missing.model_copy(deep=True)
        clear.coverage[0].status = "covered"
        reviewer = AsyncMock(
            side_effect=[
                QualityReviewError(missing),
                _agent_result(clear, "review"),
            ]
        )
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(initial, "initial"),
            _agent_result(
                PrototypeApplicationRevision(
                    html_sha256=hashlib.sha256(initial.html.encode()).hexdigest(),
                    edits=[HtmlEdit(old_text="<html", new_text="<not-html")],
                ),
                "broken",
            ),
        ]
        storage = MemoryArtifactStorage()

        def check(value):
            validate_navigation(
                value, prototype_plan(), defer_rendered_navigation=False
            )

        with patch("core.v1.services.prototype.draft_cache.review_artifact", reviewer):
            with self.assertRaises(ProviderUnavailableError):
                await reviewed_draft(
                    provider,
                    request,
                    check,
                    "Interactions",
                    [],
                    None,
                    storage,
                    max_attempts=2,
                )
            resumed = AsyncMock()
            resumed.generate.return_value = _agent_result(
                PrototypeApplicationRevision(
                    html_sha256=hashlib.sha256(broken.html.encode()).hexdigest(),
                    edits=[HtmlEdit(old_text="<not-html", new_text="<html")],
                ),
                "fixed",
            )
            result = await reviewed_draft(
                resumed,
                request,
                check,
                "Interactions",
                [],
                None,
                storage,
            )
        self.assertEqual(result, initial)
        repair_text = "\n".join(
            m.text for m in resumed.generate.call_args.args[0].messages
        )
        self.assertEqual(repair_text.count(broken.html), 1)
        self.assertNotIn("corrected complete replacement", repair_text)
        self.assertIn("Submit action has no handler", repair_text)
        self.assertIn("Missing tags: html", repair_text)
        audit_text = "\n".join(m.text for m in reviewer.call_args.args[1].messages)
        self.assertIn("Earlier checks", audit_text)
        self.assertIn("Submit action has no handler", audit_text)
        self.assertIn("Missing tags: html", audit_text)
        self.assertNotIn(broken.html, audit_text)

    def test_unchanged_html_revision_still_requires_the_current_hash(self):
        candidate = application_output()
        revision = PrototypeApplicationRevision(
            html_sha256=hashlib.sha256(candidate.html.encode()).hexdigest(),
            edits=[],
        )
        self.assertEqual(apply_revision(candidate, revision), candidate)
        with self.assertRaises(ProviderUnavailableError):
            apply_revision(
                candidate, revision.model_copy(update={"html_sha256": "0" * 64})
            )

    def test_html_edits_reject_stale_and_ambiguous_anchors_without_partial_changes(
        self,
    ):
        initial = application_output()
        digest = hashlib.sha256(initial.html.encode()).hexdigest()
        changed = apply_revision(
            initial,
            PrototypeApplicationRevision(
                html_sha256=digest,
                edits=[HtmlEdit(old_text="</body>", new_text="<p>Revised</p></body>")],
            ),
        )
        self.assertIn("<p>Revised</p>", changed.html)
        self.assertNotIn("<p>Revised</p>", initial.html)
        for revision in (
            PrototypeApplicationRevision(
                html_sha256=digest,
                edits=[HtmlEdit(old_text=initial.html, new_text=changed.html)],
            ),
            PrototypeApplicationRevision(
                html_sha256="0" * 64,
                edits=[HtmlEdit(old_text="</body>", new_text="changed")],
            ),
            PrototypeApplicationRevision(
                html_sha256=digest,
                edits=[
                    HtmlEdit(old_text="</body>", new_text="<p>First edit</p></body>"),
                    HtmlEdit(old_text="absent anchor", new_text="changed"),
                ],
            ),
            PrototypeApplicationRevision(
                html_sha256=digest, edits=[HtmlEdit(old_text="<", new_text="changed")]
            ),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_revision(initial, revision)
        self.assertNotIn("First edit", initial.html)

    async def test_review_budget_can_be_extended_for_complex_obligations(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan
        from utils.v1.errors import ProviderUnavailableError

        broken = prototype_plan()
        broken.coverage[0].screen_ids = []
        provider = LifecycleProvider(
            [
                _agent_result(
                    broken.model_copy(update={"summary": f"Attempt {i}"}), str(i)
                )
                for i in range(5)
            ]
        )
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            thinking_level="low",
        )
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                provider,
                request,
                lambda value: validate_plan(value, {"REQ-001"}),
                "coverage",
                [],
                None,
                max_attempts=5,
            )
        self.assertEqual(len(provider.requests), 5)

    async def test_alternating_failed_revisions_stop_before_repeating_a_cycle(self):
        first = prototype_plan()
        first.coverage[0].screen_ids = []
        second = first.model_copy(update={"summary": "Alternate draft"})
        provider = LifecycleProvider(
            [
                _agent_result(item, str(i))
                for i, item in enumerate([first, second, first, second])
            ]
        )
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                provider,
                AIRequest("Plan", (), (), PrototypePlan, "fixture", "v1", "low"),
                lambda value: validate_plan(value, {"REQ-001"}),
                "coverage",
                [],
                None,
                max_attempts=5,
            )
        self.assertEqual(len(provider.requests), 3)

    async def test_repeated_no_op_stops_and_resumes_with_a_patch(
        self,
    ):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan
        from utils.v1.errors import ProviderUnavailableError

        storage = MemoryArtifactStorage()
        broken = prototype_plan()
        broken.coverage[0].screen_ids = []
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            thinking_level="low",
        )
        failing = LifecycleProvider([_agent_result(broken, str(i)) for i in range(3)])
        with self.assertRaises(ProviderUnavailableError):
            await reviewed_draft(
                failing,
                request,
                lambda p: validate_plan(p, {"REQ-001"}),
                "coverage",
                [],
                None,
                storage,
            )
        self.assertEqual(
            [r.response_schema for r in failing.requests],
            [PrototypePlan, PrototypePlanRevision, PrototypePlanRevision],
        )
        recovered = LifecycleProvider([_agent_result(prototype_plan(), "fixed")])
        await reviewed_draft(
            recovered,
            request,
            lambda p: validate_plan(p, {"REQ-001"}),
            "coverage",
            [],
            None,
            storage,
        )
        self.assertIs(recovered.requests[0].response_schema, PrototypePlanRevision)
        self.assertIn("Current plan:", recovered.requests[0].messages[-1].text)
        self.assertFalse(any(key.endswith(".repair.json") for key in storage.values))
        import json

        report = json.loads(
            next(
                value
                for key, value in storage.values.items()
                if key.endswith(".feedback.json")
            )
        )
        self.assertEqual(report["rejected_candidates"], 3)

    async def test_headless_brief_skips_html_generation_and_exports_review_notice(self):
        from core.v1.services.prototype.preview import render_preview

        identifier = uuid4()
        plan = prototype_plan()
        plan.screens = []
        plan.journeys = []
        plan.criterion_coverage = []
        plan.coverage[0].disposition = "no_ui"
        plan.coverage[0].screen_ids = []
        plan.coverage[0].rationale = "Background processing only; no human interface."
        provider = LifecycleProvider([_agent_result(plan, "no-ui")])
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256="fixture",
            fingerprint="headless",
            classification=ArtifactClassification.INTERNAL,
            source=AISource(
                artifact_id=identifier,
                display_name="headless.md",
                category="requirement_baseline",
                media_type="text/markdown",
                content=(
                    "# REQ-001\nBackground processing only; no UI.\n"
                    "For example, the register records request REQ-1001."
                ),
            ),
            review_messages=(),
            prior=None,
        )
        result = await draft_prototype(provider, evidence)
        self.assertIsNone(result.output.application)
        self.assertEqual(len(provider.requests), 1)
        html = render_preview(result.output)
        self.assertIn("No user interface required", html)
        self.assertNotIn("<iframe", html)

    async def test_reviewed_screens_are_reused_but_feedback_changes_cache_identity(
        self,
    ):
        identifier = uuid4()
        source = "# REQ-001\nReview permission before contacting a lead."
        evidence = ApprovedEvidence(
            system_version_id=uuid4(),
            artifact_id=identifier,
            object_id=identifier,
            checksum_sha256=hashlib.sha256(source.encode()).hexdigest(),
            classification=ArtifactClassification.INTERNAL,
            fingerprint="fixture",
            source=AISource(
                artifact_id=identifier,
                display_name="requirements.md",
                category="requirement_baseline",
                media_type="text/markdown",
                content=source,
            ),
            review_messages=(),
            prior=None,
        )
        provider = LifecycleProvider(
            [
                _agent_result(prototype_plan(), "a"),
                _agent_result(application_output(), "b"),
            ]
        )
        storage = MemoryArtifactStorage()
        first = await draft_prototype(provider, evidence, storage=storage)
        self.assertIsNotNone(first.output.application)
        self.assertEqual(first.output.screens, [])
        self.assertEqual(len(provider.requests), 2)
        cached_provider = LifecycleProvider([])
        cached = await draft_prototype(cached_provider, evidence, storage=storage)
        self.assertEqual(cached.output, first.output)
        self.assertEqual(cached_provider.requests, [])
        self.assertEqual(cached.input_token_count, 0)
        revised = replace(
            evidence,
            review_messages=(
                AIMessage(role="user", text="Rename this screen to Permission review."),
            ),
        )
        provider = LifecycleProvider(
            [
                _agent_result(prototype_plan("Permission review"), "a"),
                _agent_result(application_output("Permission review"), "b"),
            ]
        )
        result = await draft_prototype(provider, revised, storage=storage)
        self.assertEqual(result.output.plan.title, "Permission review")
        self.assertGreater(len(provider.requests), 0)

    async def test_invalid_inventory_is_repaired_before_html_is_generated(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan

        invalid = prototype_plan()
        invalid.coverage[0].screen_ids = []
        provider = LifecycleProvider(
            [_agent_result(invalid, "a"), _agent_result(prototype_plan(), "b")]
        )
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            thinking_level="low",
        )
        result = await reviewed_draft(
            provider,
            request,
            lambda value: validate_plan(value, {"REQ-001"}),
            "coverage",
            [],
            None,
        )
        self.assertEqual(result, prototype_plan())
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [PrototypePlan, PrototypePlanRevision],
        )

    async def test_new_check_on_cached_html_patches_without_repeating_failure(self):
        request = AIRequest(
            "Prototype", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        storage = MemoryArtifactStorage()
        app = application_output()
        await reviewed_draft(
            LifecycleProvider([_agent_result(app, "first")]),
            request,
            lambda _: None,
            None,
            [],
            None,
            storage,
            prototype_scope="current-project",
        )
        seen = []

        def check(candidate):
            seen.append(candidate)
            if candidate == app:
                invalid("Business interaction failed. Missing result.")

        provider = LifecycleProvider([html_patch(app, "</body>", "<p>Done</p></body>")])
        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            storage,
            prototype_scope="current-project",
        )
        self.assertIn("<p>Done</p>", result.html)
        self.assertEqual(seen, [app, result])
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [PrototypeApplicationRevision],
        )

    async def test_invalid_paths_repaired_together_before_review(self):
        from core.v1.services.prototype.schemas import PrototypeBundle
        from core.v1.services.prototype.validation import validate_plan

        expected = prototype_plan()
        data = expected.model_dump()
        routes = []
        for screen in data["screens"]:
            routes.append({"screen_id": screen["screen_id"], "route": screen["route"]})
            screen["route"] = "#" + screen["route"]
        plan = PrototypePlan.model_validate(data)
        with self.assertRaises(ValueError):
            PrototypeBundle(plan=plan, inputs=[], prompt_version="test")
        request = AIRequest(
            "Plan",
            (),
            (AISource(uuid4(), "brief", "source_document", "text/plain", "Rules"),),
            PrototypePlan,
            "model",
            "v1",
            "low",
        )
        fix = plan_patch(plan, routes=routes)
        provider = LifecycleProvider(
            [_agent_result(plan, "p"), _agent_result(fix, "r")]
        )
        result = await reviewed_draft(
            provider,
            request,
            lambda p: validate_plan(p, {"REQ-001"}),
            "coverage",
            [],
            None,
        )
        self.assertEqual(result, expected)
        self.assertEqual(
            [r.response_schema for r in provider.requests],
            [PrototypePlan, PrototypePlanRevision],
        )
        self.assertEqual(provider.requests[-1].sources, ())
        with self.assertRaises(ProviderUnavailableError):
            apply_plan_revision(plan, plan_patch(plan, routes=routes * 2))

    def test_control_patch_preserves_fields_links_and_checks(self):
        plan = prototype_plan()
        original = plan.model_copy(deep=True)
        screen = plan.screens[0]
        link = screen.interactions[0]
        field = dict(
            screen_id=screen.screen_id,
            name="scope_note",
            label="Scope",
            data_reference="ENT-001.scope",
            validation="Read only",
        )
        action = dict(
            screen_id=screen.screen_id,
            label="Inspect",
            behavior="Show detail",
            before_label=link.label,
        )
        edit = dict(
            screen_id=screen.screen_id,
            label=link.label,
            behavior="Recheck access before navigating",
        )
        updated = apply_plan_revision(
            plan,
            plan_patch(
                plan,
                add_fields=[field],
                add_interactions=[action],
                update_behaviors=[edit],
            ),
        )
        first = updated.screens[0]
        self.assertEqual(first.fields[:-1], screen.fields)
        self.assertEqual(first.fields[-1].name, "scope_note")
        self.assertEqual(first.interactions[0].label, "Inspect")
        self.assertEqual(
            first.interactions[1],
            link.model_copy(update={"behavior": edit["behavior"]}),
        )
        self.assertEqual(first.interactions[2:], screen.interactions[1:])
        self.assertEqual(updated.screens[1:], plan.screens[1:])
        self.assertEqual(updated.browser_checks, plan.browser_checks)
        self.assertEqual(updated.journeys, plan.journeys)
        added = dict(field, name="scope_id", before_name="scope_note")
        revised = apply_plan_revision(updated, plan_patch(updated, add_fields=[added]))
        self.assertEqual(
            [f.name for f in revised.screens[0].fields[-2:]], ["scope_id", "scope_note"]
        )
        for edits in [
            dict(add_fields=[field, field]),
            dict(add_fields=[added]),
            dict(add_fields=[field], screens=[screen]),
            dict(add_fields=[dict(field, screen_id="SCR-999")]),
            dict(update_behaviors=[edit, edit]),
            dict(update_behaviors=[dict(edit, label="Missing")]),
            dict(add_interactions=[dict(action, before_label="Missing")]),
            dict(
                update_behaviors=[edit],
                add_interactions=[dict(action, label=link.label)],
            ),
        ]:
            with self.subTest(edits=edits), self.assertRaises(ProviderUnavailableError):
                apply_plan_revision(plan, plan_patch(plan, **edits))
        self.assertEqual(plan, original)

    async def test_missing_link_repair_reuses_the_plan_without_design_documents(self):
        plan = prototype_plan()
        edge = plan.screens[0].interactions.pop()
        original = plan.model_copy(deep=True)
        request = AIRequest(
            "Plan",
            (),
            (AISource(uuid4(), "brief", "source_document", "text/plain", "Rules"),),
            PrototypePlan,
            "model",
            "v1",
            "low",
        )
        patch = plan_patch(
            plan,
            add_interactions=[
                dict(screen_id=plan.screens[0].screen_id, **edge.model_dump())
            ],
        )
        provider = LifecycleProvider(
            [_agent_result(plan, "p"), _agent_result(patch, "r")]
        )
        from core.v1.services.prototype.validation import validate_plan

        progress = []
        result = await reviewed_draft(
            provider,
            request,
            lambda p: validate_plan(p, {"REQ-001"}),
            "coverage",
            [],
            progress.append,
        )
        self.assertEqual(result, prototype_plan())
        self.assertEqual(plan, original)
        self.assertEqual(provider.requests[-1].sources, ())
        self.assertIs(provider.requests[-1].response_schema, PrototypePlanRevision)
        self.assertTrue(
            any("Patching the screen plan" in p["message"] for p in progress)
        )
        self.assertTrue(any(p["step"] == "reviewing" for p in progress))
        for rejected in (
            patch.model_copy(update={"plan_sha256": "0" * 64}),
            plan_patch(plan, remove_screen_ids=["SCR-999"]),
            plan_patch(plan, add_interactions=patch.add_interactions * 2),
        ):
            with self.assertRaises(ProviderUnavailableError):
                apply_plan_revision(plan, rejected)
            self.assertEqual(plan, original)

    def test_missing_anchor_limits_repeated_markers_and_prefers_unique_sources(self):
        target = '<span id="analytics-status">Pending</span>'
        uses = (" " * 2500).join([target, 'get("analytics-status")', "uniqueHandler()"])

        def excerpts(html, fragment):
            edit = HtmlEdit(old_text=fragment, new_text="new")
            return ApplicationAnchorError(1, html, edit, []).missing_anchor_excerpts()

        nearby = excerpts(uses, "analytics-status")
        self.assertEqual(len(nearby), 2)
        self.assertIn(target, nearby[0])
        self.assertIn('get("analytics-status")', nearby[1])
        unique = excerpts(uses, "analytics-status uniqueHandler")
        self.assertEqual(len(unique), 1)
        self.assertIn("uniqueHandler", unique[0])
        self.assertNotIn("analytics-status", unique[0])
        self.assertEqual(excerpts(uses * 2, "analytics-status"), ())
        actual = '<b id="go">送信</b>'
        self.assertEqual(excerpts(actual, '<b id="go">送信する</b>'), (actual,))
        self.assertEqual(excerpts(actual * 5, '<b id="go">送信する</b>'), ())

    async def test_missing_anchor_rebases_only_the_failed_edit(self):
        app = application_output()
        target = '<span id="analytics-status">Pending</span>'
        first = html_patch(app, "</body>", target + "</body>").output
        first.edits.append(
            HtmlEdit(old_text=target.replace("Pending", "Awaiting"), new_text="new")
        )
        changed = target.replace("Pending", "Approved")
        provider = AsyncMock()
        provider.generate.side_effect = [
            _agent_result(first, "patch"),
            _agent_result(
                PrototypeAnchorChoice(
                    occurrences=[], old_text=target, new_text=changed
                ),
                "one-edit",
            ),
        ]
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )

        def check(candidate):
            if changed not in candidate.html:
                invalid("Show the updated analytics status.")

        result = await reviewed_draft(
            provider, request, check, None, [], None, initial_candidate=app
        )
        self.assertEqual(result.html, app.html.replace("</body>", changed + "</body>"))
        repair = provider.generate.await_args.args[0]
        self.assertIs(repair.response_schema, PrototypeAnchorChoice)
        self.assertEqual(provider.generate.await_count, 2)
        self.assertEqual(repair.sources, ())
        self.assertIn(target, repair.messages[0].text)

    async def test_rebased_anchor_must_be_in_the_supplied_excerpt(self):
        app = application_output()
        html = "analytics-status" + " " * 3000 + "<div>Unrelated</div>" + app.html
        app = app.model_copy(update={"html": html})
        patch = html_patch(app, "analytics-status old", "updated").output
        provider = AsyncMock()
        provider.generate.return_value = _agent_result(
            PrototypeAnchorChoice(
                occurrences=[], old_text="<div>Unrelated</div>", new_text="new"
            ),
            "bad",
        )
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        with self.assertRaises(ApplicationAnchorError):
            await apply_revision_with_anchor_repair(provider, request, app, patch, [])
        self.assertEqual(provider.generate.await_count, 1)
        self.assertEqual(app.html, html)

    async def test_missing_anchor_rejects_uncertainty_and_nearby_controls(self):
        original = application_output()
        target = '<span id="analytics-status">Pending</span>'
        nearby = '<span id="billing-status">Pending</span>'
        html = original.html.replace("</body>", target + nearby + "</body>")
        app = original.model_copy(update={"html": html})
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        patch = html_patch(
            app, target.replace("Pending", "Awaiting"), "Approved"
        ).output
        for choice in [
            PrototypeAnchorChoice(occurrences=[]),
            PrototypeAnchorChoice(occurrences=[], new_text="new"),
            PrototypeAnchorChoice(occurrences=[1], old_text=target),
            PrototypeAnchorChoice(occurrences=[], old_text=target, new_text=target),
            PrototypeAnchorChoice(occurrences=[], old_text=nearby, new_text="new"),
            PrototypeAnchorChoice(occurrences=[], old_text="Pending", new_text="new"),
        ]:
            with self.subTest(choice=choice):
                provider = AsyncMock()
                provider.generate.return_value = _agent_result(choice, "invalid")
                usage = []
                with self.assertRaises(ApplicationAnchorError):
                    await apply_revision_with_anchor_repair(
                        provider, request, app, patch, usage
                    )
                provider.generate.assert_awaited_once()
                self.assertEqual(len(usage), 1)
                self.assertEqual(app.html, html)

    def test_missing_anchor_response_bounds(self):
        for field, limit in [("old_text", 2048), ("new_text", 4096)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                PrototypeAnchorChoice(occurrences=[], **{field: "x" * (limit + 1)})

    async def test_missing_anchor_recovers_only_an_exact_excerpt(self):
        app = application_output()
        actual = '<span id="analytics-status">Pending</span>'
        # A control name is usually also referenced by its label or click handler.
        label = '<label for="analytics-status">State</label>'
        app = app.model_copy(
            update={"html": app.html.replace("</body>", label + actual + "</body>")}
        )
        incorrect = actual.replace("Pending", "Awaiting")
        approved = actual.replace("Pending", "Approved")
        provider = AsyncMock()
        provider.generate.side_effect = [
            html_patch(app, incorrect, approved),
            _agent_result(
                PrototypeAnchorChoice(occurrences=[], old_text=actual), "anchor"
            ),
        ]
        request = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )

        def check(candidate):
            if approved not in candidate.html:
                invalid("Show the updated analytics status.")

        result = await reviewed_draft(
            provider,
            request,
            check,
            None,
            [],
            None,
            initial_candidate=app,
            edit_prior=False,
        )
        self.assertEqual(result.html, app.html.replace(actual, approved))
        repair = provider.generate.await_args.args[0]
        self.assertIs(repair.response_schema, PrototypeAnchorChoice)
        self.assertIn(actual, repair.messages[0].text)
        self.assertFalse(repair.sources)

    def test_adaptive_prototype_repair_escalates_low_budget_requests(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.prototype.draft_cache import _adaptive_prototype_repair

        low_req = AIRequest(
            "Preview", (), (), PrototypeApplication, "fixture", "v1", "low"
        )
        med_req = replace(low_req, thinking_level="medium")
        with (
            patch.object(gemini_config, "GEMINI_PROTOTYPE_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_COMPLEX_THINKING_LEVEL", "medium"),
        ):
                self.assertEqual(
                    _adaptive_prototype_repair(low_req).thinking_level, "medium"
                )
                self.assertEqual(
                    _adaptive_prototype_repair(med_req).thinking_level, "medium"
                )
        with patch.object(gemini_config, "GEMINI_PROTOTYPE_THINKING_LEVEL", "inherit"):
            self.assertEqual(_adaptive_prototype_repair(low_req).thinking_level, "low")

    def test_first_plan_and_scoped_app_repairs_stay_low_in_adaptive_mode(self):
        from config.v1.metiq_config import gemini_config
        from core.v1.services.prototype.draft_cache import _draft_repair

        plan = prototype_plan()
        base_req = AIRequest(
            "Plan", (), (), PrototypePlan, "fixture", "v1", "medium"
        )
        with (
            patch.object(gemini_config, "GEMINI_PROTOTYPE_THINKING_LEVEL", "adaptive"),
            patch.object(gemini_config, "GEMINI_COMPLEX_THINKING_LEVEL", "medium"),
        ):
            first = _draft_repair(
                base_req, plan, ["TC-020 and its screens must share a requirement."]
            )
            repeated = _draft_repair(
                base_req,
                plan,
                ["First issue.", "Second issue."],
            )
        self.assertEqual(first.thinking_level, "low")
        self.assertEqual(repeated.thinking_level, "medium")
