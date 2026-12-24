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
from tests.agent_stream_fakes import MemoryArtifactStorage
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
    def test_capture_limits_exclude_sign_in_and_oversize_views(self):
        api = MagicMock(Error=RuntimeError, TimeoutError=TimeoutError)
        with patch.dict(sys.modules, {"playwright.sync_api": api}):
            capture = runpy.run_module("core.v1.services.prototype.browser_probe")[
                "capture_view"
            ]
        page, frame, views = MagicMock(), MagicMock(), {}
        page.screenshot.return_value = b"\xff\xd8\xfftest\xff\xd9"
        for screen in (None, "SCR-002", "SCR-002", "SCR-003", "SCR-004"):
            frame.evaluate.return_value = screen
            for width in (1440, 768, 390):
                capture(page, frame, views, width)
        self.assertEqual(list(views), ["SCR-002-1440", "SCR-002-390", "SCR-003-1440"])
        self.assertEqual(page.screenshot.call_count, 3)
        page.screenshot.return_value = b"x" * 84_001
        views.clear()
        capture(page, frame, views, 1440)
        self.assertFalse(views)
        self.assertFalse(_review_images('{"SCR-001-390":"??"}'))
        self.assertFalse(_review_images('{"SCR-001-390":"dGVzdA=="}'))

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
        images = await verify_rendered_navigation(
            html.replace("visibility:hidden", "display:none"), []
        )
        self.assertEqual(
            [s.display_name for s in images], ["SCR-001-1440.jpg", "SCR-001-390.jpg"]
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
        fixed = html.replace(
            'navigate("SCR-004");', 'navigate("SCR-004"); showMenu(false);'
        )
        await verify_rendered_navigation(fixed, [], entry_transitions=entry)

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

    async def test_logged_in_rows_and_record_actions_work_from_real_journey(self):
        await verify_rendered_navigation(
            _HTML,
            [("SCR-002", "SCR-003"), ("SCR-003", "SCR-003"), ("SCR-003", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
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
