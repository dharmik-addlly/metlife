"""Exercise role and record prerequisites in the same offline browser as UAT."""

import asyncio
import base64
import json
import os
import runpy
import shutil
import sys
from io import StringIO
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import MagicMock, patch

from core.v1.services.prototype.browser_review import (
    _read_progress,
    _review_images,
    verify_rendered_navigation,
    verify_shared_revision,
)
from core.v1.services.prototype.schemas import PrototypePlan
from core.v1.services.prototype.validation import bind_screen_coverage
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.prototype_fixture import prototype_plan
from utils.v1.errors import ConflictError, ProviderUnavailableError

_HTML = """<!doctype html><html><head><title>Work items</title></head><body>
<section data-screen-id="SCR-001">
  <button data-demo-account>Employee</button>
  <button data-demo-account data-demo-role="Manager">Manager</button>
  <button data-screen-target="SCR-002" id="sign-in">Sign in</button>
</section>
<section data-screen-id="SCR-002" hidden><div id="rows"></div></section>
<section data-screen-id="SCR-003" hidden>
  <button data-screen-target="SCR-003" id="save">Save changes</button>
  <button data-screen-target="SCR-004" id="archive">Archive</button>
  <p id="result" role="status"></p>
</section>
<section data-screen-id="SCR-004" hidden>Archive</section>
<script>
let account = '', role = '', selected = false;
function navigate(id) {
  if (id === 'SCR-003' && !selected) id = 'SCR-002';
  document.querySelectorAll('[data-screen-id]').forEach(s => {
    s.hidden = s.dataset.screenId !== id;
  });
  if (id === 'SCR-002' && role) {
    document.querySelector('#rows').innerHTML =
      '<button data-screen-target="SCR-003" id="row">Check invoice</button>';
    document.querySelector('#row').onclick = () => {
      selected = true;
      navigate('SCR-003');
    };
  }
}
window.prototypePreview = {navigate};
document.querySelectorAll('[data-demo-account]').forEach(button => {
  button.onclick = () => { account = button.textContent; };
});
document.querySelector('#sign-in').onclick = () => {
  if (account) { role = account; navigate('SCR-002'); }
};
document.querySelector('#save').onclick = () => {
  document.querySelector('#result').textContent = 'Changes saved';
};
document.querySelector('#archive').onclick = () => {
  if (role === 'Manager' && selected) navigate('SCR-004');
};
</script></body></html>"""

_JOURNEYS = [
    ("Employee", ["SCR-001", "SCR-002", "SCR-003"]),
    ("Project Manager", ["SCR-001", "SCR-002", "SCR-003", "SCR-004"]),
]

_PASSWORD_HTML = (
    _HTML.replace(
        '<button data-screen-target="SCR-002" id="sign-in">Sign in</button>',
        '<input type="password" id="password"><p role="alert" id="sign-in-error"></p>'
        '<button data-screen-target="SCR-002" id="sign-in">Sign in</button>',
    )
    .replace(
        "account = button.textContent;",
        "account = button.textContent; "
        "document.querySelector('#password').value = 'demo';",
    )
    .replace(
        "if (account) { role = account; navigate('SCR-002'); }",
        "if (account && document.querySelector('#password').value === 'demo') { "
        "role = account; navigate('SCR-002'); } else { "
        "document.querySelector('#sign-in-error').textContent = 'Invalid password'; }",
    )
)


class BrowserProbeStartupTests(TestCase):
    def test_repair_identifies_actions_trapped_inside_another_action(self):
        from core.v1.services.prototype.application_revision import nested_action_hint

        def hint(body):
            return nested_action_hint(
                '<script>const action = el.getAttribute("data-action");'
                + body
                + "</script>"
            )

        nested = 'if (ok) save(); else if (action==="reject") reject();'
        outer = 'if (action==="accept")'
        self.assertIn('action==="reject"', hint(outer + "{" + nested + "}"))
        self.assertEqual(hint(outer + ' save(); else if(action==="x") cancel();'), "")
        self.assertEqual(hint(outer + "{const action = next();" + nested + "}"), "")
        self.assertEqual(hint(outer + "{later(()=>{" + nested + "})}"), "")
        self.assertEqual(hint(outer + "{"), "")

    def test_explicit_demo_role_preserves_account_id_and_resolves_label_overlap(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            choose = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "demo_account"
            ]
        frame = MagicMock()
        alice, bob = MagicMock(), MagicMock()
        alice.get_attribute.side_effect = {
            "data-demo-account": "alice_owner",
            "data-demo-role": "Registered User",
        }.get
        bob.get_attribute.side_effect = {"data-demo-account": "bob_empty"}.get
        bob.inner_text.return_value = "Fill Bob Empty"
        frame.locator.return_value.all.return_value = [bob, alice]
        choose(frame, "SCR-001", "Registered User")
        bob.inner_text.return_value = "Registered User"
        choose(frame, "SCR-001", "Registered User")
        self.assertEqual(alice.click.call_count, 2)
        bob.click.assert_not_called()
        bob.get_attribute.side_effect = {
            "data-demo-account": "bob_empty",
            "data-demo-role": "Registered User",
        }.get
        with self.assertRaisesRegex(RuntimeError, "No unique demo account"):
            choose(frame, "SCR-001", "Registered User")
        self.assertEqual(alice.click.call_count, 2)
        bob.click.assert_not_called()

    def test_shared_link_keeps_actor_who_visited_target_before_origin(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            options = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "route_options"
            ]
        journeys = [
            ("Manager", ["Login", "Home", "Tasks", "Edit", "Tasks"]),
            ("Employee", ["Login", "Home", "Tasks", "Edit"]),
            ("Manager", ["Tasks", "Archive", "Tasks"]),
            ("Administrator", ["Login", "Home", "Users", "Tasks"]),
        ]
        routes = options(journeys, "Tasks", "Users", shared=True)
        self.assertEqual(routes[0], ("Administrator", journeys[-1][1]))
        self.assertLessEqual(len(routes), 3)
        local = options(journeys, "Tasks", "Edit")
        self.assertIn(local[0][0], {"Employee", "Manager"})
        revisit = ["Tasks", "Edit", "Tasks", "Archive"]
        self.assertEqual(
            options([("Manager", revisit)], "Tasks", "Archive"),
            [("Manager", revisit[:-1])],
        )

    def test_local_route_uses_only_planned_actors_allowed_on_both_screens(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            options = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "route_options"
            ]
        journeys = [
            ("Clerk", ["Login", "Home", "List"]),
            ("Reviewer", ["Login", "Home", "Approvals"]),
            ("Viewer", ["Login", "Home", "List"]),
            ("Auditor", ["Login", "Home", "Approvals"]),
        ]
        roles = {
            "List": ["Clerk", "Reviewer", "Viewer"],
            "Approvals": ["Reviewer", "Auditor"],
        }
        self.assertEqual(
            options(journeys, "List", "Approvals", screen_roles=roles),
            [("Reviewer", ["List"])],
        )
        journeys.append(("Clerk", ["Login", "Home", "List", "Approvals"]))
        # A conflicting explicit journey must not be hidden by a reviewer login.
        self.assertEqual(options(journeys, "List", "Approvals", screen_roles=roles), [])
        journeys.pop()
        roles["Approvals"] = ["Auditor"]
        self.assertEqual(options(journeys, "List", "Approvals", screen_roles=roles), [])

    def test_repeated_visible_fields_keep_exact_count_assertions(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            check = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "verify_business_check"
            ]
        frame = MagicMock()
        target = frame.locator.return_value.filter.return_value
        selector = '[data-field="reference"]'
        steps = [
            {"action": "visible", "selector": selector},
            {"action": "count", "selector": selector, "value": "0"},
        ]
        api.expect.return_value.to_have_count.side_effect = AssertionError()
        with self.assertRaisesRegex(RuntimeError, "step 2"):
            check(frame, {"title": "Records", "steps": steps}, [])
        frame.locator.return_value.filter.assert_called_with(visible=True)
        api.expect.assert_any_call(target.first)
        api.expect.return_value.to_be_visible.assert_called_once_with(timeout=2500)
        api.expect.assert_called_with(target)
        api.expect.return_value.to_have_count.assert_called_once_with(0, timeout=2500)

    def test_phone_layout_checks_the_final_result_after_the_desktop_action(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            probe = runpy.run_module("core.v1.services.prototype.browser_probe")
        page, frame = MagicMock(), MagicMock()
        frame.evaluate.return_value = {
            "id": "SCR-001",
            "activeRows": [],
            "lostRows": [],
            "clipped": False,
            "offscreen": False,
            "closed": False,
            "overflow": 0,
        }
        result = frame.locator.return_value.filter.return_value
        result.count.return_value = 0
        selector = '[data-field="status"]'
        issues = probe["viewport_issues"](page, frame, outcome=selector)
        self.assertIn("Phone layout hides the final checked result", issues[0])
        frame.locator.assert_called_once_with(f"css={selector}")
        result.count.return_value = 1
        self.assertEqual(probe["viewport_issues"](page, frame, outcome=selector), [])
        self.assertEqual(probe["viewport_issues"](page, frame), [])

    def test_screen_links_are_derived_without_dropping_browser_contracts(self):
        fields = PrototypePlan.model_json_schema()["$defs"]
        self.assertNotIn("screen_ids", fields["PrototypeCoverage"]["properties"])
        self.assertIn("screen_ids", fields["PrototypeCriterion"]["properties"])
        plan = prototype_plan()
        original = plan.model_dump_json()
        wire = plan.model_dump_json(
            exclude={"coverage": {"__all__": {"screen_ids"}}}, exclude_defaults=True
        )
        restored = PrototypePlan.model_validate_json(wire)
        bind_screen_coverage(restored)
        self.assertEqual(restored, plan)
        self.assertLess(len(wire), len(original))

    def test_capture_limits_exclude_sign_in_and_oversize_views(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            capture = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "capture_view"
            ]
        page, views = MagicMock(), {}
        page.screenshot.return_value = b"\xff\xd8\xfftest\xff\xd9"
        for screen in (None, "SCR-002", "SCR-002", "SCR-003", "SCR-004"):
            for width in (1440, 768, 390):
                capture(page, screen, views, width)
        self.assertEqual(list(views), ["SCR-002-1440", "SCR-002-390", "SCR-003-1440"])
        self.assertEqual(page.screenshot.call_count, 3)
        page.screenshot.return_value = b"x" * 84_001
        views.clear()
        capture(page, "SCR-001", views, 1440)
        self.assertFalse(views)
        self.assertFalse(_review_images('{"SCR-001-390":"??"}'))
        self.assertFalse(_review_images('{"SCR-001-390":"dGVzdA=="}'))

    def test_layout_hints_are_bounded_and_exclude_arbitrary_page_text(self):
        hints = {
            f"SCR-{i:03}-390": ["small_target", "small_target", "private"]
            for i in range(12)
        }
        hints.update(
            {"untrusted": ["field_name"], "SCR-123-390": [{"field_name": "value"}]}
        )
        (source,) = _review_images(json.dumps({"_layout": hints}))
        self.assertEqual(source.category, "prototype_layout")
        self.assertFalse(source.cacheable)
        self.assertEqual(json.loads(source.content), {"small_target": list(hints)[:8]})
        self.assertFalse(_review_images('{"_layout":{"SCR-001-390":["unknown"]}}'))

    def test_fold_measurements_accept_only_bounded_geometry_for_flagged_screens(self):
        good = {"primary_tag": "BUTTON", "top_px": 957, "viewport_px": 850}
        bad = [
            dict(good, primary_tag="private"),
            dict(good, top_px=True),
            dict(good, top_px=100001),
            dict(good, top_px=150),
            dict(good, metrics_top_px=2),
            dict(good, metrics_top_px=99, metrics_bottom_px=12),
            dict(good, text="private"),
            dict(good, viewport_px="850"),
        ]
        hints = {
            "SCR-001-390": ["primary_below_fold", *bad, good],
            "SCR-002-390": ["primary_below_fold", *bad],
            "SCR-003-390": [good],
        }
        (item,) = _review_images(json.dumps({"_layout": hints}))
        self.assertEqual(
            json.loads(item.content)["primary_bounds"], {"SCR-001-390": good}
        )

    def test_layout_slot_is_explicit_and_idempotent(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        original = PrototypeApplication(html=_HTML)
        self.assertIs(assemble_controls(original), original)
        template = _HTML.replace("</head>", "<!--aiae:layout-->" * 2 + "</head>")
        result = assemble_controls(PrototypeApplication(html=template))
        self.assertEqual(result.html.count('data-aiae-control="layout"'), 1)
        self.assertIn("prefers-reduced-motion", result.html)
        self.assertIn('hidden="until-found"', result.html)
        self.assertNotIn("<script", result.html.partition("</head>")[0])
        self.assertEqual(assemble_controls(result), result)

    def test_wrong_total_reports_the_value_without_prescribing_a_layout_fix(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            probe = runpy.run_module("core.v1.services.prototype.browser_probe")
        frame = MagicMock()
        target = frame.locator.return_value.filter.return_value
        target.count.return_value = 1
        target.inner_text.return_value = "0"
        api.expect.return_value.to_have_text.side_effect = AssertionError()
        check = {
            "title": "Run batch",
            "steps": [{"selector": "#count", "action": "text", "value": "1"}],
        }
        with self.assertRaises(RuntimeError) as caught:
            probe["verify_business_check"](frame, check, [])
        message = str(caught.exception)
        self.assertIn("Expected exact text '1'. Observed '0'.", message)
        self.assertNotIn("Separate status", message)

        # Keep the assertion and expose a separate, bounded denial diagnostic.
        target.evaluate_all.return_value = "Missing approval.\n" + "A" * 120
        with self.assertRaises(RuntimeError) as caught:
            probe["verify_business_check"](frame, check, [])
        message = str(caught.exception)
        self.assertIn("Expected exact text '1'. Observed '0'.", message)
        self.assertIn("Untrusted alert: 'Missing approval. A", message)
        self.assertNotIn("\n", message)
        self.assertNotIn("A" * 97, message)
        target.evaluate_all.side_effect = RuntimeError("Frame detached")
        with self.assertRaisesRegex(RuntimeError, "Expected exact text"):
            probe["verify_business_check"](frame, check, [])

    def test_item_mismatch_reports_visible_list_text_but_requires_exact_match(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            probe = runpy.run_module("core.v1.services.prototype.browser_probe")
        frame = MagicMock()
        target = frame.locator.return_value.filter.return_value
        target.count.return_value = 1
        target.inner_text.return_value = "ID-1 Quarterly review"
        matched = target.get_by_text.return_value.filter.return_value
        matched.count.return_value = 0
        api.expect.return_value.to_have_count.side_effect = AssertionError()
        check = {
            "title": "Archived records",
            "steps": [{"selector": "#list", "action": "item_text", "value": "ID-1"}],
        }
        with self.assertRaisesRegex(RuntimeError, "Matches: 0.*ID-1 Quarterly review"):
            probe["verify_business_check"](frame, check, [])
        target.get_by_text.assert_called_once_with("ID-1", exact=True)
        api.expect.return_value.to_have_count.assert_called_once_with(1, timeout=2500)

    def test_script_feedback_identifies_syntax_and_blocked_evaluation(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            probe = runpy.run_module("core.v1.services.prototype.browser_probe")
        feedback = probe["script_failure"](
            [
                RuntimeError("Unexpected token 'var'"),
                RuntimeError("Content Security Policy disallows 'unsafe-eval'"),
            ]
        )
        self.assertIn("parse the preview JavaScript", feedback)
        self.assertIn("Replace eval", feedback)
        self.assertNotIn("Unexpected token 'var'", feedback)

    def test_only_a_pre_page_chromium_segfault_gets_one_retry(self):
        # Playwright is installed in the preview image. Simulate its launch
        # boundary here so this failure path also runs in the default suite.
        class LaunchTimeout(RuntimeError):
            pass

        api = MagicMock(Error=RuntimeError, TimeoutError=LaunchTimeout)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            probe = runpy.run_module("core.v1.services.prototype.browser_probe")
        launch = api.sync_playwright.return_value.__enter__.return_value.chromium.launch
        crash = RuntimeError("<process did exit: exitCode=null, signal=SIGSEGV>")
        browser = MagicMock()
        for outcomes, expected_error, count in [
            ([crash, browser], None, 2),
            ([crash, crash], RuntimeError, 2),
            ([RuntimeError("Missing executable")], RuntimeError, 1),
            ([LaunchTimeout(str(crash))], LaunchTimeout, 1),
        ]:
            with (
                self.subTest(outcomes=outcomes),
                patch("sys.stdin", StringIO('{"transitions":[]}')),
            ):
                launch.reset_mock()
                launch.side_effect = outcomes
                if expected_error:
                    with self.assertRaises(expected_error):
                        probe["main"]()
                else:
                    self.assertEqual(probe["main"](), 0)
                self.assertEqual(launch.call_count, count)

        launch.reset_mock()
        launch.side_effect = [browser]
        browser.__enter__.return_value.new_context.side_effect = crash
        with (
            patch("sys.stdin", StringIO('{"transitions":[]}')),
            self.assertRaises(RuntimeError),
        ):
            probe["main"]()
        launch.assert_called_once_with()


class PrototypeBrowserAvailabilityTests(IsolatedAsyncioTestCase):
    async def test_review_images_survive_parallel_browser_and_receipt_reuse(self):
        jpeg = b"\xff\xd8\xffsynthetic\xff\xd9"
        views = json.dumps({"SCR-002-390": base64.b64encode(jpeg).decode()})
        storage = MemoryArtifactStorage()
        options = dict(
            storage=storage,
            cache_scope="fixture",
            browser_image="sha256:test",
            checks=[{"steps": [{}] * 6}] * 4,
        )
        with patch(
            "core.v1.services.prototype.browser_review.run_container",
            side_effect=[(0, False, views), (0, False, "")],
        ) as run:
            images = await verify_rendered_navigation(_HTML, [], **options)
            self.assertEqual(len(images), 1)
            self.assertEqual(images[0].content, jpeg)
            self.assertFalse(images[0].cacheable)
            self.assertEqual(
                images, await verify_rendered_navigation(_HTML, [], **options)
            )
            self.assertEqual(run.await_count, 2)

    async def test_same_screen_acceptance_uses_the_existing_browser_review(self):
        checks = [
            {
                "title": "Save a record",
                "steps": [
                    {"action": "click", "selector": "#save"},
                    {"action": "text", "selector": "#result", "value": "Changes saved"},
                ],
            }
        ]
        with (
            patch(
                "core.v1.services.prototype.browser_review._run_probe",
                return_value=(2, "Save a record: expected Changes saved at #result"),
            ) as probe,
            self.assertRaises(ProviderUnavailableError) as error,
        ):
            await verify_rendered_navigation(_HTML, [], checks=checks)
        self.assertEqual(probe.await_args.args[0]["checks"], checks)
        self.assertIn("expected Changes saved at #result", error.exception.detail)

    async def test_few_routes_still_run_large_browser_suites_concurrently(self):
        payloads = []
        both_started = asyncio.Event()
        checks = [{"title": str(i), "steps": [{}] * 10} for i in range(8)]

        async def run_batch(payload, *_):
            payloads.append(payload)
            if len(payloads) == 2:
                both_started.set()
            await asyncio.wait_for(both_started.wait(), timeout=1)
            return 0, ""

        with patch("core.v1.services.prototype.browser_review._run_batch", run_batch):
            await verify_rendered_navigation(
                _HTML, [], checks=checks, browser_image="browser"
            )
        first, second = payloads
        self.assertEqual(first["checks"] + second["checks"], checks)
        self.assertEqual(second["check_offset"], 4)
        self.assertTrue(second["business_only"])
        passed = set()
        _, last = _read_progress("token check_ok 0 0", "token", second, passed, set())
        self.assertEqual(last, "business check 5")
        self.assertEqual(passed, {0})

    async def test_many_routes_keep_primary_tour_and_offload_remaining_checks(self):
        routes = [("SCR-001", f"SCR-{i:03}") for i in range(2, 16)]
        checks = [
            {"title": str(i), "steps": [{}] * steps}
            for i, steps in enumerate((10, 9, 8, 6, 7, 9, 6, 12))
        ]
        options = dict(
            checks=checks,
            journeys=[("Manager", ["SCR-001", "SCR-002"])],
            storage=MemoryArtifactStorage(),
            cache_scope="route-heavy",
            browser_image="sha256:test",
        )
        payloads = []

        async def capture(*args, stdin):
            payloads.append(json.load(stdin))
            return 0, False, ""

        with patch("core.v1.services.prototype.browser_review.run_container", capture):
            await verify_rendered_navigation(_HTML, routes, **options)
            await verify_rendered_navigation(_HTML, routes, **options)
            first, second = payloads
            self.assertEqual(first["transitions"], list(map(list, routes)))
            self.assertEqual(first["journeys"], list(map(list, options["journeys"])))
            self.assertEqual(first["checks"], checks[:1])
            self.assertTrue(second["business_only"])
            self.assertEqual(second["transitions"], [])
            self.assertEqual(second["checks"], checks[1:])
            passed = set()
            _, last = _read_progress("t check_ok 6 0", "t", second, passed, set())
            self.assertEqual(last, "business check 8")
            self.assertEqual(passed, {6})

            # Only the second batch lost its exact-input receipt.
            checks[-1]["title"] = "Changed assertion"
            await verify_rendered_navigation(_HTML, routes, **options)
            self.assertEqual(len(payloads), 3)
            self.assertEqual(payloads[-1]["checks"], checks[1:])

    async def test_browser_unavailability_is_not_a_navigation_defect(self):
        unavailable = ConflictError("The isolated browser is unavailable.")
        with (
            patch(
                "core.v1.services.prototype.browser_review._run_probe",
                side_effect=unavailable,
            ),
            self.assertRaises(ConflictError) as error,
        ):
            await verify_rendered_navigation(_HTML, [("SCR-002", "SCR-003")])
        self.assertIs(error.exception, unavailable)


@skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Set AIAE_RUN_CONTAINER_TESTS=1 to run offline Chromium.",
)
class PrototypeNavigationTests(IsolatedAsyncioTestCase):
    async def test_brand_follows_login_and_shared_navigation_without_duplicate_marks(
        self,
    ):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        source = """<!doctype html><html><head><title>Claims</title>
        <!--aiae:layout--><style>
        body {--brand-height:32px;background:#16202b;color:white}
        </style></head><body><header hidden><!--aiae:brand-->Claims</header>
        <section data-screen-id="SCR-001"><h1>Sign in</h1>
        <button id="open">Open</button></section>
        <section data-screen-id="SCR-002" hidden><h1>Inbox</h1>
        <button id="exit">Exit</button></section>
        <script>
        const [login, inbox] = document.querySelectorAll('section');
        function navigate(id){
          login.hidden=id!=='SCR-001';
          inbox.hidden=!login.hidden;
          document.querySelector('header').hidden=!login.hidden;
        }
        window.prototypePreview={navigate};
        document.querySelector('#open').addEventListener('click',()=>navigate('SCR-002'));
        document.querySelector('#exit').addEventListener('click',()=>navigate('SCR-001'));
        window.addEventListener('load',()=>{
          const icon = login.querySelector('img');
          if (!icon?.naturalWidth || icon.height!==32) throw new Error('Brand missing');
        });
        </script></body></html>"""
        icon = "img[alt=MetLife]"
        unique = {"action": "count", "selector": icon, "value": "1"}
        for slot, target in (("<!--aiae:brand-->", "header"), ("", "h1")):
            html = source.replace("<!--aiae:brand-->", slot)
            app = assemble_controls(PrototypeApplication(html=html))
            check = {
                "title": "Keep the product mark visible across sign-in and sign-out",
                "steps": [
                    {"action": "visible", "selector": f"h1 {icon}"},
                    unique,
                    {"action": "click", "selector": "#open"},
                    {"action": "visible", "selector": f"{target} {icon}"},
                    unique,
                    {"action": "click", "selector": "#exit"},
                    {"action": "visible", "selector": f"h1 {icon}"},
                    unique,
                ],
            }
            await verify_rendered_navigation(app.html, [], checks=[check])

    async def test_status_layout_checks_320_and_respects_custom_badge_palette(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = """<!doctype html><html><head><title>Availability</title>
        <!--aiae:layout--><style>
        body {margin:0}
        [data-screen-id] {--tone-neutral-ink:#e2e8f0;--tone-neutral-bg:#172033}
        </style></head><body><!--aiae:status-icons-->
        <section data-screen-id="SCR-001">
        <span data-tone="neutral"><svg width="24" height="24" aria-hidden="true">
        <use href="#aiae-question-mark-circle"></use></svg>Unknown</span>
        <output role="status">Last reading unavailable</output></section>
        <script>
        window.prototypePreview={navigate(){}};
        const label = document.querySelector('[data-tone]');
        if (getComputedStyle(label).color !== 'rgb(226, 232, 240)' ||
            getComputedStyle(label).backgroundColor !== 'rgb(23, 32, 51)' ||
            !document.querySelector('use').getBBox().width)
          throw new Error('Status icon or custom theme missing');
        </script></body></html>"""
        app = assemble_controls(PrototypeApplication(html=html))
        evidence = await verify_rendered_navigation(
            app.html, [], status_screens=["SCR-001"]
        )
        self.assertFalse([s for s in evidence if s.category == "prototype_layout"])
        faint = app.html.replace("#e2e8f0", "#202840").replace(
            "rgb(226, 232, 240)", "rgb(32, 40, 64)"
        )
        evidence = await verify_rendered_navigation(
            faint, [], status_screens=["SCR-001"]
        )
        layout = next(s for s in evidence if s.category == "prototype_layout")
        self.assertIn("SCR-001-1440", json.loads(layout.content)["text_contrast"])
        overflow = app.html.replace(
            "body {margin:0}", "body {margin:0;min-width:350px}"
        )
        await verify_rendered_navigation(overflow, [])
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(overflow, [], status_screens=["SCR-001"])
        self.assertIn("320px on SCR-001", caught.exception.detail)

    async def test_reload_restores_an_isolated_record_then_resets_the_next_preview(
        self,
    ):
        html = """<!doctype html><html><head><title>Record</title></head><body>
          <section data-screen-id="SCR-001"><button id="save">Save</button>
          <output></output></section>
          <script>window.prototypePreview={navigate(){}};
          (async () => {
            const result=document.querySelector('output');
            result.textContent=(await prototypeFixture.read())?.id || 'initial';
            document.querySelector('#save').onclick=async () => {
              await prototypeFixture.save({id:'sample-42'});
              result.textContent='committed';
            };
          })();</script></body></html>"""
        check = {
            "title": "Recover the committed sample",
            "steps": [
                {"action": "text", "selector": "output", "value": "initial"},
                {"action": "click", "selector": "#save"},
                {"action": "text", "selector": "output", "value": "committed"},
                {"action": "reload", "selector": "#save"},
                {"action": "text", "selector": "output", "value": "sample-42"},
            ],
        }
        await verify_rendered_navigation(
            html, [], checks=[check, {**check, "title": "A fresh preview"}]
        )
        with self.assertRaises(ProviderUnavailableError):
            await verify_rendered_navigation(
                html.replace("await prototypeFixture.save({id:'sample-42'})", "void 0"),
                [],
                checks=[check],
            )

    async def test_dialog_cancel_then_confirm_in_sandbox(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = """<!doctype html><html><head><title>Tasks</title></head><body>
        <section data-screen-id="SCR-001">
          <h1>Tasks</h1><button id="remove">Remove task</button>
          <dialog aria-label="Remove task"><form method="dialog">
            <button id="cancel" value="cancel">Cancel</button>
            <button id="accept" value="accept">Delete</button>
          </form></dialog>
        </section>
        <!--aiae:decision-->
        <script>
        window.prototypePreview = {navigate() {}};
        const remove = document.querySelector('#remove');
        remove.onclick = async () => {
          if (await previewDecision(document.querySelector('dialog'))) remove.remove();
        };
        </script></body></html>"""
        app = assemble_controls(PrototypeApplication(html=html))
        steps = [
            {"action": "click", "selector": "#remove"},
            {"action": "click", "selector": "#cancel"},
            {"action": "visible", "selector": "#remove"},
            {"action": "click", "selector": "#remove"},
            {"action": "click", "selector": "#accept"},
            {"action": "count", "selector": "#remove", "value": "0"},
        ]
        await verify_rendered_navigation(
            app.html, [], checks=[{"title": "Cancel and confirm", "steps": steps}]
        )

    async def test_created_record_fields_are_checked_on_the_submitted_row(self):
        html = """<!doctype html><html><head><title>Tasks</title></head><body>
        <section data-screen-id="SCR-001">
          <input id="title"><button id="save-row">Add</button>
          <ul id="list"><li><span>Existing task</span><span>Pending</span></li></ul>
        </section>
        <script>
        window.prototypePreview = {navigate() {}};
        document.querySelector('#save-row').onclick = () => {
          const row = document.createElement('li');
          row.innerHTML = '<span></span><span>Pending</span>';
          row.firstChild.textContent = document.querySelector('#title').value;
          document.querySelector('#list').append(row);
        };
        </script></body></html>"""
        check = {
            "title": "New record",
            "steps": [
                {"action": "fill", "selector": "#title", "value": "New task"},
                {"action": "click", "selector": "#save-row"},
                {"action": "item_text", "selector": "#list", "value": "New task"},
                {"action": "item_text", "selector": "#list", "value": "Pending"},
            ],
        }
        await verify_rendered_navigation(html, [], checks=[check])
        with self.assertRaisesRegex(ProviderUnavailableError, "step 4"):
            await verify_rendered_navigation(
                html.replace("<span></span><span>Pending", "<span></span><span>Done"),
                [],
                checks=[check],
            )

    async def test_ninth_independent_journey_is_executed_and_reported(self):
        html = _HTML.replace(
            '<div id="rows"></div>',
            '<div id="rows"></div><select id="role">'
            + "".join(f'<option value="{i}">Role {i}</option>' for i in range(9))
            + "</select>",
        )
        checks = [
            {
                "title": f"Choose role {i}",
                "steps": [
                    {"action": "click", "selector": "[data-demo-account]:first-child"},
                    {"action": "click", "selector": "#sign-in"},
                    {"action": "select", "selector": "#role", "value": f"Role {i}"},
                    {"action": "value", "selector": "#role", "value": str(i)},
                ],
            }
            for i in range(9)
        ]
        await verify_rendered_navigation(html, [], checks=checks)
        checks[8]["steps"][-1]["value"] = "0"
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [], checks=checks)
        self.assertIn("Check 9", caught.exception.detail)
        self.assertIn("step 4", caught.exception.detail)

    async def test_hidden_phone_column_must_preserve_a_way_to_act(self):
        html = """<!doctype html><html><head><title>Queue</title><style>
        @media (max-width: 600px) {td:nth-child(2){display:none}}
        </style></head><body><section data-screen-id="SCR-001">
        <table><tr><td>Request</td><td><button data-action="restore">Restore</button>
        </td></tr></table></section>
        <script>window.prototypePreview={navigate(){}}</script></body></html>"""
        with self.assertRaises(ProviderUnavailableError) as error:
            await verify_rendered_navigation(html, [])
        self.assertIn("loses all actions", error.exception.detail)
        alternative = html.replace(
            "</table>", '</table><button data-action="restore">Restore</button>'
        )
        await verify_rendered_navigation(alternative, [])

    async def test_hidden_sidebar_releases_grid_space_until_sign_in(self):
        html = """<!doctype html><html><head><title>Accounts</title><style>
        .workspace{display:grid;grid-template-columns:220px 1fr}
        section{max-width:480px;margin:auto}
        </style></head><body>
        <div class="workspace"><nav data-primary-nav hidden>Menu</nav>
        <main><section data-screen-id="SCR-001">
        <button id="sign-in">Sign in</button><output></output>
        </section></main></div>
        <script>window.prototypePreview={navigate(){}};
        document.querySelector('button').onclick=()=>{
          const main=document.querySelector('main');
          const full=main.clientWidth===main.parentNode.clientWidth;
          document.querySelector('nav').hidden=false;
          const beside=main.clientWidth===main.parentNode.clientWidth-220;
          document.querySelector('output').textContent=full&&beside?'Pass':'Fail';
        }</script></body></html>"""
        await verify_rendered_navigation(
            html,
            [],
            checks=[
                {
                    "title": "Sign-in form spans the grid only before sign-in",
                    "steps": [
                        {"action": "click", "selector": "#sign-in"},
                        {"action": "text", "selector": "output", "value": "Pass"},
                    ],
                }
            ],
        )

    async def test_layout_signals_use_existing_visit_without_returning_field_data(self):
        html = """<!doctype html><html><head><title>Inbox</title>
        <style>button{height:30px;color:white;background:white}</style>
        </head><body>
        <nav data-primary-nav hidden style="display:flex!important">Private links</nav>
        <section data-screen-id="SCR-001"><input value="private field">
        <button>Open</button></section>
        <script>window.prototypePreview={navigate(){}}</script></body></html>"""
        evidence = await verify_rendered_navigation(html, [])
        (item,) = [s for s in evidence if s.category == "prototype_layout"]
        self.assertNotIn("private", item.content)
        self.assertNotIn("Open", item.content)
        hints = json.loads(item.content)
        self.assertEqual(hints["field_name"], ["SCR-001-1440"])
        self.assertEqual(hints["text_contrast"], ["SCR-001-1440"])
        self.assertEqual(hints["small_target"], ["SCR-001-390"])
        self.assertIn("SCR-001-1440", hints["hidden_nav"])

    async def test_primary_work_is_checked_on_the_active_screen_by_width(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = """<!doctype html><html><head><title>Service request</title>
        <!--aiae:layout--><style>
        @media (max-width: 600px) { #work {padding-top: 950px} }
        </style></head><body><section data-screen-id="SCR-001">
        <div data-aiae-detail>
          <div data-aiae-metrics>Private metrics</div>
          <div id="work"><button data-aiae-primary>Confirm request</button></div>
          <ol data-aiae-steps><li aria-current="step">Stage one</li></ol>
        </div>
        <button hidden data-aiae-primary>Other</button></section>
        <script>window.prototypePreview={navigate(){}}</script></body></html>"""
        candidate = assemble_controls(PrototypeApplication(html=html))
        evidence = await verify_rendered_navigation(candidate.html, [])
        (item,) = [s for s in evidence if s.category == "prototype_layout"]
        self.assertEqual(
            json.loads(item.content)["primary_below_fold"], ["SCR-001-390"]
        )
        bounds = json.loads(item.content)["primary_bounds"]["SCR-001-390"]
        self.assertEqual(bounds["primary_tag"], "BUTTON")
        self.assertLess(bounds["metrics_bottom_px"], bounds["viewport_px"])
        self.assertGreaterEqual(bounds["top_px"], bounds["viewport_px"])
        self.assertNotIn("Confirm request", item.content)
        self.assertNotIn("Private metrics", item.content)

    async def test_layout_slot_protects_badges_and_grouped_phone_controls(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = """<!doctype html><html><head><title>Inbox</title>
        <!--aiae:layout--><style>
        .switcher button {min-height:32px}
        .badge[data-tone="warning"] {color:#d97706;background:#fffbeb}
        .badge[data-tone="danger"] {color:#dc2626;background:#fef2f2}
        </style></head><body><section data-screen-id="SCR-001">
        <div class="switcher"><button>List</button><button>Grid</button></div>
        <span class="badge" data-tone="warning">Due soon</span>
        <span class="badge" data-tone="danger">Overdue</span></section>
        <script>window.prototypePreview={navigate(){}}</script></body></html>"""
        candidate = assemble_controls(PrototypeApplication(html=html))
        evidence = await verify_rendered_navigation(candidate.html, [])
        self.assertFalse([s for s in evidence if s.category == "prototype_layout"])

    async def test_layout_pairs_only_unambiguous_adjacent_fields(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = """<!doctype html><html><head><title>Review</title>
        <!--aiae:layout--></head><body><section data-screen-id="SCR-001">
        <label>Decision</label><select id="choice"><option>Hold</option></select>
        <label>Reason</label><input aria-label="Existing reason">
        <label for="aiae-field-1">Owner</label><input id="aiae-field-1">
        <div id="rows"></div><button id="add">Add</button></section>
        <script>window.prototypePreview={navigate(){}};
        document.querySelector('#add').onclick=()=>{
          document.querySelector('#rows').innerHTML='<label>Notes</label><textarea></textarea>';
        };</script></body></html>"""
        candidate = assemble_controls(PrototypeApplication(html=html))
        self.assertEqual(candidate.html.count('data-aiae-control="labels"'), 1)
        checks = [
            {
                "title": "Associate new labels while preserving existing names",
                "steps": [
                    {"action": "click", "selector": "#add"},
                    {"action": "visible", "selector": "label[for=choice]"},
                    {"action": "visible", "selector": "label[for=aiae-field-1]"},
                    {"action": "visible", "selector": "#rows label[for=aiae-field-2]"},
                    {"action": "visible", "selector": "textarea#aiae-field-2"},
                    {
                        "action": "visible",
                        "selector": "label:not([for]) + input:not([id])",
                    },
                ],
            }
        ]
        await verify_rendered_navigation(candidate.html, [], checks=checks)

    async def test_dropdown_text_checks_one_available_label_without_selecting_it(self):
        html = _HTML.replace(
            '<div id="rows"></div>',
            '<div id="rows"></div><select id="assignee"><option>Unassigned</option>'
            '<option value="42">Taylor Morgan</option>'
            "<option disabled>Inactive</option></select>",
        )
        check = {
            "title": "Available assignees",
            "steps": [
                {"action": "click", "selector": "[data-demo-account]:first-child"},
                {"action": "click", "selector": "#sign-in"},
                {"action": "text", "selector": "#assignee", "value": "Taylor Morgan"},
                {"action": "value", "selector": "#assignee", "value": "Unassigned"},
            ],
        }
        await verify_rendered_navigation(html, [], checks=[check])
        for name in ("Taylor", "Inactive"):
            check["steps"][2]["value"] = name
            with self.assertRaises(ProviderUnavailableError):
                await verify_rendered_navigation(html, [], checks=[check])

    async def test_shared_link_uses_destination_role_outside_its_journey(self):
        html = _HTML.replace(
            "<body>",
            '<body><nav data-primary-nav><button data-screen-target="SCR-004" '
            'id="shared">Archive</button></nav>',
        ).replace(
            "function navigate(id) {",
            """document.querySelector('#shared').onclick = () => navigate('SCR-004');
            function navigate(id) {
              document.querySelector('#shared').hidden = role !== 'Manager';""",
        )
        html = html.replace("&& !selected", "&& !selected && role !== 'Manager'")
        routes = [("SCR-003", "SCR-004")]
        await verify_rendered_navigation(
            html,
            routes,
            shared_transitions=routes,
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=[
                _JOURNEYS[0],
                ("Manager", ["SCR-001", "SCR-002", "SCR-004"]),
            ],
        )

    async def test_role_variants_require_a_unique_matching_demo_account(self):
        html = _HTML.replace(
            '<button data-demo-account data-demo-role="Manager">',
            '<button data-demo-account="manager_limited" data-demo-role="Manager">'
            'Limited</button><button data-demo-account="manager" '
            'data-demo-role="Manager">',
        )
        options = dict(
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=[("Manager", _JOURNEYS[1][1])],
        )
        route = [("SCR-003", "SCR-004")]
        await verify_rendered_navigation(html, route, **options)
        ambiguous = html.replace(
            'data-demo-account="manager"', 'data-demo-account="other"'
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            await verify_rendered_navigation(ambiguous, route, **options)
        self.assertIn("No unique demo account", error.exception.detail)

    async def test_viewport_samples_and_collapsed_sidebar(self):
        html = _HTML.replace(
            "<body>",
            """<body>
        <style>
        @media(max-width:400px){
            body{display:flex}
            nav{width:220px;visibility:hidden}
            section{flex:1}
        }
        </style>
        <nav data-primary-nav></nav>""",
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            await verify_rendered_navigation(html, [])
        self.assertIn("closed navigation", error.exception.detail)
        evidence = await verify_rendered_navigation(
            html.replace("visibility:hidden", "display:none"), []
        )
        images = [s for s in evidence if s.category == "prototype_viewport"]
        self.assertEqual(
            [s.display_name for s in images], ["SCR-001-1440.jpg", "SCR-001-390.jpg"]
        )
        (layout,) = [s for s in evidence if s.category == "prototype_layout"]
        self.assertEqual(json.loads(layout.content), {"small_target": ["SCR-001-390"]})

    async def test_passwordless_demo_selector_respects_the_planned_role(self):
        html = (
            _HTML.replace(
                "<button data-demo-account>Employee</button>",
                '<select name="account_id"><option>Employee</option>'
                '<option value="Manager">Project Manager</option></select>',
            )
            .replace('data-demo-role="Manager">Manager', ">Fill default")
            .replace(
                "account = button.textContent;",
                "document.querySelector('select').value = 'Employee';",
            )
            .replace(
                "if (account)",
                "account = document.querySelector('select').value; if (account)",
            )
        )
        options = dict(
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=[_JOURNEYS[1]],
        )
        await verify_rendered_navigation(html, [("SCR-003", "SCR-004")], **options)
        with self.assertRaises(ProviderUnavailableError):
            await verify_rendered_navigation(
                html.replace("Manager", "Guest"), [], **options
            )

    async def test_role_picker_selects_planned_role_before_login(self):
        html = (
            _PASSWORD_HTML.replace(
                "<button data-demo-account>Employee</button>",
                '<select id="demo-account"><option>Employee</option>'
                '<option value="Manager">Manager (team)</option></select>',
            )
            .replace('data-demo-role="Manager">Manager', ">Fill credentials")
            .replace(
                "account = button.textContent;",
                "account = document.querySelector('#demo-account').value;",
            )
            .replace(
                "function navigate(id) {",
                "function navigate(id) {if(!role && id !== 'SCR-001') return;",
            )
        )
        options = dict(
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=[_JOURNEYS[1]],
        )
        await verify_rendered_navigation(html, [("SCR-003", "SCR-004")], **options)
        ambiguous = html.replace("</select>", "<option>Manager</option></select>")
        with self.assertRaises(ProviderUnavailableError) as err:
            await verify_rendered_navigation(ambiguous, [], **options)
        self.assertIn("multiple demo options", err.exception.detail)

    async def test_account_switch_and_expiry_use_real_values_and_an_isolated_clock(
        self,
    ):
        html = """<html><body><input id="draft"><button id="switch">Switch</button>
        <div id="private">Private</div><div id="signed-out" hidden>Sign in</div>
        <script>
        window.prototypePreview = {navigate(){}};
        document.querySelector('#switch').onclick = () => {
          document.querySelector('#draft').value = '';
        };
        setTimeout(() => {
          document.querySelector('#private').hidden = true;
          document.querySelector('#signed-out').hidden = false;
        }, 1800000);
        </script></body></html>"""
        checks = [
            dict(
                title="Account switch",
                steps=[
                    dict(action="fill", selector="#draft", value="Private"),
                    dict(action="click", selector="#switch"),
                    dict(action="value", selector="#draft", value=""),
                ],
            ),
            dict(
                title="Idle expiry",
                steps=[
                    dict(action="idle_seconds", selector="#private", value="1740"),
                    dict(action="visible", selector="#private"),
                    dict(action="idle_seconds", selector="#private", value="61"),
                    dict(action="count", selector="#private", value="0"),
                    dict(action="visible", selector="#signed-out"),
                ],
            ),
        ]
        await verify_rendered_navigation(html, [], checks=checks)
        broken = html.replace(".value = ''", ".value = 'Private'").replace(
            "1800000", "3600000"
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(broken, [], checks=checks)
        self.assertIn("Account switch", caught.exception.detail)
        self.assertIn("Idle expiry", caught.exception.detail)

    async def test_phone_menu_must_close_after_selecting_another_section(self):
        html = _HTML.replace(
            "</body>",
            """<style>@media(min-width:700px){#toggle{display:none}}</style>
            <button id="toggle" aria-controls="sidebar"
                    aria-expanded="false">Menu</button>
            <aside id="sidebar" hidden><nav data-primary-nav>
              <a href="#" data-screen-target="SCR-004">Archive</a>
            </nav></aside>
            <script>
            const button = document.getElementById("toggle");
            const sidebar = document.getElementById("sidebar");
            function showMenu(open) {
              sidebar.hidden = !open;
              button.setAttribute("aria-expanded", String(open));
            }
            button.onclick = () => showMenu(sidebar.hidden);
            button.onkeydown = e => { if (e.key === "Escape") showMenu(false); };
            sidebar.onclick = e => { e.preventDefault(); navigate("SCR-004"); };
            </script></body>""",
        )
        entry = [("SCR-001", "SCR-002")]
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [], entry_transitions=entry)
        self.assertIn("Phone layout", caught.exception.detail)
        self.assertIn("after selecting SCR-004", caught.exception.detail)
        fixed = html.replace(
            'navigate("SCR-004");', 'navigate("SCR-004"); showMenu(false);'
        )
        await verify_rendered_navigation(fixed, [], entry_transitions=entry)
        blocked = fixed.replace(
            "</aside>",
            '<header style="position:fixed;inset:0;z-index:99">'
            "Private banner</header></aside>",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(blocked, [], entry_transitions=entry)
        self.assertIn("SCR-004", caught.exception.detail)
        self.assertIn("<header> intercepts pointer events", caught.exception.detail)
        self.assertNotIn("Private banner", caught.exception.detail)

    async def test_horizontal_navigation_requires_working_destination(self):
        link = '<button id="shared" data-screen-target="SCR-004">Archive</button>'
        html = _HTML.replace(
            "<body>", f'<body><nav data-primary-nav style="display:flex">{link}</nav>'
        ).replace('<div id="rows"></div>', '<div id="rows">Invoices</div>')
        nav = [("SCR-002", "SCR-004")]
        with self.assertRaises(ProviderUnavailableError) as error:
            await verify_rendered_navigation(html, nav, shared_transitions=nav)
        self.assertIn("SCR-004", error.exception.detail)
        await verify_rendered_navigation(
            html.replace(
                "</script>",
                "document.querySelector('#shared').onclick=()=>navigate('SCR-004');</script>",
            ),
            nav,
            shared_transitions=nav,
        )

    async def test_record_action_after_shared_sidebar_navigation(self):
        html = (
            _HTML.replace(
                "<body>",
                '<body><nav data-primary-nav><button id="invoices" '
                'data-screen-target="SCR-002">Invoices</button></nav>'
                '<section data-screen-id="SCR-005" hidden>Dashboard</section>',
            )
            .replace(
                'data-screen-target="SCR-002" id="sign-in"',
                'data-screen-target="SCR-005" id="sign-in"',
            )
            .replace(
                "role = account; navigate('SCR-002');",
                "role = account; navigate('SCR-005');",
            )
            .replace(
                "</script>",
                "document.querySelector('#invoices').onclick=()=>navigate('SCR-002');</script>",
            )
        )
        await verify_rendered_navigation(
            html,
            [("SCR-003", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-005")],
            shared_transitions=[("SCR-005", "SCR-002")],
            journeys=[
                ("Manager", ["SCR-001", "SCR-005", "SCR-002", "SCR-003", "SCR-004"])
            ],
        )

    async def test_translation_gaps_are_grouped_before_ai_review(self):
        html = _HTML.replace(
            "<body>",
            """<body>
            <span data-i18n="heading">Inbox</span>
            <option data-i18n="pending">Pending</option>
            <script>const I18N = {
                en: {heading: 'Inbox', pending: 'Pending'}, ja: {heading: ''}
            };</script>""",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [])
        self.assertIn("heading (ja)", caught.exception.detail)
        self.assertIn("pending (ja)", caught.exception.detail)
        await verify_rendered_navigation(
            html.replace("heading: ''", "heading: '受信箱', pending: '保留中'"), []
        )

    async def test_primary_tour_must_reach_the_checked_outcome(self):
        html = _HTML.replace(
            "</script>",
            """window.prototypeTour = {journeys: [{steps: [{
              target: '#row', run() {
                document.querySelector('[data-demo-account]').click();
                document.querySelector('#sign-in').click();
              }
            }]}]};</script>""",
        )
        checks = [
            dict(
                title="Open invoice",
                steps=[
                    dict(action="click", selector="[data-demo-account]:first-child"),
                    dict(action="click", selector="#sign-in"),
                    dict(action="click", selector="#row"),
                    dict(action="visible", selector="#save"),
                ],
            )
        ]
        # New single-file applications need only the real workflow.
        await verify_rendered_navigation(_HTML, [], journeys=_JOURNEYS, checks=checks)
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                html, [], journeys=_JOURNEYS, checks=checks
            )
        self.assertIn("Guided walkthrough failed", caught.exception.detail)
        complete = html.replace(
            "}]}]};",
            "}, {target:'#save',run(){document.querySelector('#row').click()}}]}]};",
        )
        await verify_rendered_navigation(
            complete, [], journeys=_JOURNEYS, checks=checks
        )

    async def test_row_click_keeps_nested_navigation_separate(self):
        html = """<!doctype html><html><body>
        <section data-screen-id="SCR-001">
          <table style="width:320px;table-layout:fixed">
            <tr id="oldest"><td>First</td><td>
              <button id="detail" style="width:100%"
                data-screen-target="SCR-002">View</button>
            </td><td>Pending</td></tr>
          </table>
          <div id="draft"></div>
        </section>
        <section data-screen-id="SCR-002" hidden>Details</section>
        <script>
        const row = document.querySelector('#oldest');
        const draft = document.querySelector('#draft');
        let subject = '';
        row.addEventListener('click', () => {
          const field = document.createElement('input');
          field.id = 'subject';
          field.value = subject;
          field.oninput = () => { subject = field.value; };
          draft.replaceChildren(field);
        });
        document.querySelector('#detail').onclick = () => {
          document.querySelector('section').hidden = true;
          document.querySelector('section[hidden]:last-of-type').hidden = false;
        };
        window.prototypePreview = {navigate(){}};
        </script></body></html>"""
        checks = [
            dict(
                title="Edit selected row",
                steps=[
                    dict(action="click", selector="#oldest"),
                    dict(action="fill", selector="#subject", value="Unsaved"),
                    dict(action="click", selector="#oldest"),
                    dict(action="value", selector="#subject", value="Unsaved"),
                    dict(action="idle_seconds", selector="body", value="5"),
                    dict(action="click", selector="#detail"),
                    dict(action="visible", selector='[data-screen-id="SCR-002"]'),
                ],
            )
        ]
        await verify_rendered_navigation(html, [], checks=checks)
        # Removing the real row binding must fail. The harness cannot substitute
        # a nested button click or fabricate the missing subject field.
        broken = html.replace(
            "row.addEventListener('click'", "row.addEventListener('dblclick'"
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(broken, [], checks=checks)
        self.assertIn(
            "browser check 1 failed at step 2 (fill)", caught.exception.message
        )
        self.assertNotIn("#subject", caught.exception.message)
        self.assertIn("After click at #oldest", caught.exception.detail)
        self.assertIn("On SCR-001", caught.exception.detail)

    async def test_mobile_table_keeps_primary_action_visible_with_record(self):
        html = _HTML.replace(
            "<button data-demo-account>Employee",
            '<div style="overflow:auto"><table style="width:750px"><tr>'
            '<td style="width:600px">Invoice A</td><td><button>Open</button></td>'
            "</tr></table></div><button data-demo-account>Employee",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [])
        self.assertIn("Phone layout", caught.exception.detail)

    async def test_failed_render_points_to_the_action_before_the_stale_assertion(self):
        html = _HTML.replace(
            "if (account) {",
            "document.getElementById('missing').textContent = 'private detail';"
            "if (account) {",
        )
        checks = [
            dict(
                title="Start",
                steps=[
                    dict(action="click", selector="#sign-in"),
                    dict(action="text", selector="#sign-in", value="Signed in"),
                ],
            )
        ]
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [], checks=checks)
        self.assertIn("step 1 (click at #sign-in)", caught.exception.detail)
        self.assertIn("missing element", caught.exception.detail)
        self.assertNotIn("private detail", caught.exception.detail)

    async def test_click_reports_ancestor_collision_without_returning_record_values(
        self,
    ):
        html = (
            _HTML.replace(
                '<section data-screen-id="SCR-001"',
                '<section data-row-id="private-id" data-screen-id="SCR-001"',
            )
            .replace('id="sign-in"', 'id="sign-in" data-row-id="private-id"')
            .replace(
                "if (account) {",
                "document.querySelector('#sign-in').closest('[data-row-id]')"
                ".querySelector('input').value; if (account) {",
            )
        )
        checks = [
            dict(
                title="Open",
                steps=[
                    dict(action="click", selector="#sign-in"),
                    dict(action="visible", selector="#rows"),
                ],
            )
        ]
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [], checks=checks)
        self.assertIn("parentElement.closest()", caught.exception.detail)
        self.assertNotIn("private-id", caught.exception.detail)

    async def test_native_option_value_with_a_decorated_label(self):
        html = _HTML.replace(
            "<button data-demo-account>Employee",
            '<select id="event"><option>Choose</option>'
            '<option value="opened">Opened (+0.18)</option></select>'
            '<output id="selected"></output><button data-demo-account>Employee',
        ).replace(
            "let account",
            "document.querySelector('#event').onchange = e => {"
            "document.querySelector('#selected').textContent = e.target.value; };"
            "let account",
        )
        checks = [
            dict(
                title="Record event",
                steps=[
                    dict(action="select", selector="#event", value=value),
                    dict(action="text", selector="#selected", value="opened"),
                ],
            )
            for value in ("Opened (+0.18)", "opened")
        ]
        await verify_rendered_navigation(html, [], checks=checks)
        duplicate = html.replace(
            "</select>", '<option value="opened">Other action</option></select>'
        )
        with self.assertRaises(ProviderUnavailableError):
            await verify_rendered_navigation(duplicate, [], checks=checks[1:])

    async def test_phone_button_detects_clipping_but_allows_ellipsis(self):
        html = _HTML.replace(
            "</head>",
            "<style>@media(max-width:420px){#sign-in{white-space:nowrap;"
            "overflow:hidden;width:24px}}</style></head>",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [])
        self.assertIn("label is clipped at 390px on SCR-001", caught.exception.detail)
        await verify_rendered_navigation(
            html.replace("width:24px", "width:24px;text-overflow:ellipsis"), []
        )

    async def test_tablet_only_overflow_is_reported_with_the_screen(self):
        html = _HTML.replace(
            "</head>",
            "<style>@media(min-width:700px) and (max-width:900px)"
            "{body{min-width:960px}}</style></head>",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [])
        self.assertIn("768px on SCR-001", caught.exception.detail)

    async def test_phone_overflow_is_reported_with_the_screen(self):
        html = _HTML.replace(
            "</head>",
            "<style>@media(max-width:420px){body{min-width:700px}}</style></head>",
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(html, [])
        self.assertIn("390px on SCR-001", caught.exception.detail)

    async def test_independent_failures_are_reported_in_one_pass(self):
        checks = [
            {
                "title": title,
                "steps": [{"action": "count", "selector": selector, "value": "2"}],
            }
            for title, selector in [
                ("Login control", "#sign-in"),
                ("Role options", "[data-demo-role]"),
            ]
        ]
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(_HTML, [], checks=checks)
        for check in checks:
            self.assertIn(check["title"], caught.exception.detail)

    async def test_failed_action_outcome_rejects_an_otherwise_navigable_preview(self):
        checks = [
            {
                "title": "Save changes",
                "steps": [
                    {"action": "click", "selector": "[data-demo-account]:first-child"},
                    {"action": "click", "selector": "#sign-in"},
                    {"action": "click", "selector": "#row"},
                    {"action": "click", "selector": "#save"},
                    {"action": "text", "selector": "#result", "value": "Changes saved"},
                ],
            }
        ]
        await verify_rendered_navigation(_HTML, [], checks=checks)
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                _HTML.replace("'Changes saved'", "'Changes saved pending review'"),
                [],
                checks=checks,
            )
        self.assertIn("Save changes", caught.exception.detail)
        self.assertIn("#result", caught.exception.detail)
        self.assertIn("Changes saved pending review", caught.exception.detail)

    async def test_syntax_error_reports_the_missing_separator_location(self):
        invalid = _HTML.replace("<script>", "<script>console.log('preview')var marker;")
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                invalid, [], entry_transitions=[("SCR-001", "SCR-002")]
            )
        self.assertIn(
            "Check inline script 1, line 1, column 23", caught.exception.detail
        )
        self.assertIn("statement separator before var", caught.exception.detail)

    async def test_multiline_string_reports_syntax_failure_before_sign_in(self):
        invalid = _HTML.replace("<script>", "<script>const draft = 'first\nsecond';")
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                invalid, [], entry_transitions=[("SCR-001", "SCR-002")]
            )
        self.assertIn("parse the preview JavaScript", caught.exception.detail)

    async def test_duplicate_declaration_reports_the_identifier(self):
        invalid = _HTML.replace("<script>", "<script>const marker=1; const marker=1;")
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(invalid, [])
        self.assertIn("Parser error:", caught.exception.detail)
        self.assertIn(
            "Identifier 'marker' has already been declared", caught.exception.detail
        )

    async def test_shared_revision_replays_sign_in_before_comparing_protected_screens(
        self,
    ):
        previous = _HTML.replace(
            "function navigate(id) {",
            "function navigate(id) { if (id !== 'SCR-001' && !role) id = 'SCR-001';",
        )
        revised = previous.replace(
            "<title>Work items</title>", "<title>Task workspace</title>"
        )
        await verify_shared_revision(
            previous,
            revised,
            ["SCR-001", "SCR-002", "SCR-003", "SCR-004"],
            {"SCR-003"},
            sign_in=("SCR-001", "SCR-002"),
            journeys=_JOURNEYS,
        )

    async def test_preview_sign_in_checks_both_sample_selection_and_password(self):
        entry = [("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")]
        await verify_rendered_navigation(
            _PASSWORD_HTML, [], entry_transitions=entry, journeys=_JOURNEYS
        )
        for html, message in (
            (
                _PASSWORD_HTML.replace(
                    "account = button.textContent;", "navigate('SCR-002');"
                ),
                "sample account button left SCR-001 before Sign In",
            ),
            (
                _PASSWORD_HTML.replace(
                    "account && document.querySelector('#password').value === 'demo'",
                    "account",
                ),
                "accepted an incorrect demo password",
            ),
        ):
            with self.subTest(message=message):
                with self.assertRaises(ProviderUnavailableError) as caught:
                    await verify_rendered_navigation(
                        html, [], entry_transitions=entry, journeys=_JOURNEYS
                    )
                self.assertIn(message, caught.exception.detail)

    async def test_entry_defect_and_independent_assertion_share_one_repair(self):
        html = _PASSWORD_HTML.replace(
            "account && document.querySelector('#password').value === 'demo'",
            "account",
        )
        check = {
            "title": "Check available accounts",
            "steps": [
                {"action": "count", "selector": "[data-demo-account]", "value": "99"}
            ],
        }
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                html,
                [],
                entry_transitions=[("SCR-001", "SCR-002")],
                journeys=_JOURNEYS,
                checks=[check],
            )
        self.assertIn("accepted an incorrect demo password", caught.exception.detail)
        self.assertIn("Business interaction failed. Check 1", caught.exception.detail)

    async def test_logged_in_rows_and_record_actions_work_from_real_journey(self):
        await verify_rendered_navigation(
            _HTML,
            [("SCR-002", "SCR-003"), ("SCR-003", "SCR-003"), ("SCR-003", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=_JOURNEYS,
        )

    async def test_setup_uses_navigation_before_a_blank_form_for_the_same_route(self):
        html = _HTML.replace(
            '<button data-screen-target="SCR-003" id="row">',
            '<form><input required><button data-screen-target="SCR-003">'
            'Create</button></form><button data-screen-target="SCR-003" id="row">',
        )
        await verify_rendered_navigation(
            html,
            [("SCR-003", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=_JOURNEYS,
        )

    async def test_transition_setup_signs_in_at_the_planned_roles_landing(self):
        html = (
            _HTML.replace(
                '<button data-screen-target="SCR-002" id="sign-in">Sign in</button>',
                '<button data-screen-target="SCR-002" id="sign-in">Sign in</button>'
                '<button data-screen-target="SCR-005" id="manager-sign-in">'
                "Manager sign in</button>",
            )
            .replace(
                '<section data-screen-id="SCR-004" hidden>Archive</section>',
                '<section data-screen-id="SCR-004" hidden>Archive</section>'
                '<section data-screen-id="SCR-005" hidden>'
                '<button data-screen-target="SCR-004" id="manager-archive">'
                "Archive</button></section>",
            )
            .replace(
                "if (account) { role = account; navigate('SCR-002'); }",
                "if (account === 'Employee') { role = account; navigate('SCR-002'); }",
            )
            .replace(
                "document.querySelector('#save').onclick",
                "document.querySelector('#manager-sign-in').onclick = () => { "
                "if (account === 'Manager') { role = account; navigate('SCR-005'); } };"
                "document.querySelector('#manager-archive').onclick = () => { if (role "
                "=== 'Manager') navigate('SCR-004'); };"
                "document.querySelector('#save').onclick",
            )
        )
        await verify_rendered_navigation(
            html,
            [("SCR-005", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=[_JOURNEYS[0], ("Manager", ["SCR-001", "SCR-005", "SCR-004"])],
        )

    async def test_sidebar_refresh_is_not_triggered_during_sign_in_setup(self):
        html = _HTML.replace(
            "<body>",
            """<body><nav data-primary-nav>
            <button id="invoices" data-screen-target="SCR-002">Invoices</button>
            </nav>""",
        ).replace(
            "function navigate(id) {",
            """document.querySelector('#invoices').onclick = () => navigate('SCR-002');
            function navigate(id) {
              const list = document.querySelector('[data-screen-id="SCR-002"]');
              if (id === 'SCR-002' && !list.hidden) {
                document.querySelector('#result').textContent = 'Invoices refreshed';
              }""",
        )
        banner = '<p id="result" role="status"></p>'
        html = html.replace(banner, "").replace(
            '<div id="rows">', banner + '<div id="rows">'
        )
        nav = [("SCR-002", "SCR-002")]
        await verify_rendered_navigation(
            html,
            nav,
            shared_transitions=nav,
            entry_transitions=[("SCR-001", "SCR-002")],
            journeys=_JOURNEYS,
        )

    async def test_current_sidebar_link_must_reactivate_the_screen(self):
        from core.v1.services.prototype.controls import assemble_controls
        from core.v1.services.prototype.schemas import PrototypeApplication

        html = assemble_controls(
            PrototypeApplication(
                html="""<!doctype html>
          <html><head><title>Invoices</title></head><body>
          <nav data-primary-nav>
            <a href="#" data-screen-target="SCR-001">Invoices</a>
          </nav>
          <section data-screen-id="SCR-001"><h1>Invoices</h1></section>
          <!--aiae:runtime-->
          <script>
            const runtime = previewRuntime({
              create: () => ({}), canVisit: () => true, render: () => {}
            });
            runtime.navigate('SCR-001');
            document.querySelector('nav a').onclick = event => {
              event.preventDefault();
              runtime.navigate(event.currentTarget.dataset.screenTarget);
            };
          </script></body></html>"""
            )
        ).html
        nav = [("SCR-001", "SCR-001")]
        await verify_rendered_navigation(html, nav, shared_transitions=nav)

        # The active marker and heading focus already exist on entry.
        broken = html.replace(
            "runtime.navigate(event.currentTarget.dataset.screenTarget);", ""
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(broken, nav, shared_transitions=nav)
        self.assertIn("without visible feedback", caught.exception.detail)

    async def test_same_screen_action_can_confirm_in_a_global_status_banner(self):
        banner = '<p id="result" role="status"></p>'
        html = _HTML.replace(banner, "").replace("<body>", "<body>" + banner)
        await verify_rendered_navigation(
            html,
            [("SCR-003", "SCR-003")],
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=_JOURNEYS,
        )

    async def test_hidden_global_status_is_not_visible_feedback(self):
        banner = '<p id="result" role="status"></p>'
        html = _HTML.replace(banner, "").replace(
            "<body>", f"<body><div hidden>{banner}</div>"
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                html,
                [("SCR-003", "SCR-003")],
                entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
                journeys=_JOURNEYS,
            )
        self.assertIn("without visible feedback", caught.exception.detail)

    async def test_a_no_op_same_screen_action_still_fails(self):
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                _HTML.replace("textContent = 'Changes saved'", "textContent = ''"),
                [("SCR-003", "SCR-003")],
                entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
                journeys=_JOURNEYS,
            )
        self.assertIn("without visible feedback", caught.exception.detail)

    async def test_a_broken_archive_click_is_not_counted_as_success(self):
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                _HTML.replace("if (role === 'Manager' && selected)", "if (false)"),
                [("SCR-003", "SCR-004")],
                entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
                journeys=_JOURNEYS,
            )
        self.assertIn("did not open its destination", caught.exception.detail)

    async def test_missing_javascript_binding_is_reported_as_the_click_cause(self):
        with self.assertRaises(ProviderUnavailableError) as caught:
            await verify_rendered_navigation(
                _HTML.replace(
                    "if (role === 'Manager' && selected) navigate('SCR-004');",
                    "if (role === 'Manager' && selected) missingState.archive();",
                ),
                [("SCR-003", "SCR-004")],
                entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
                journeys=_JOURNEYS,
            )
        self.assertIn("undefined JavaScript name missingState", caught.exception.detail)
