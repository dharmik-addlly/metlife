"""Exercise role and record prerequisites in the same offline browser as UAT."""

import os
import runpy
import shutil
import sys
from io import StringIO
from unittest import IsolatedAsyncioTestCase, TestCase, skipUnless
from unittest.mock import MagicMock, patch

from core.v1.services.prototype.browser_review import (
    verify_rendered_navigation,
    verify_shared_revision,
)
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
