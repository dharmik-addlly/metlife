"""Exercise role and record prerequisites in the same offline browser as UAT."""

import os
import shutil
from unittest import IsolatedAsyncioTestCase, skipUnless

from core.v1.services.prototype.browser_review import verify_rendered_navigation
from utils.v1.errors import ProviderUnavailableError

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


@skipUnless(
    os.environ.get("AIAE_RUN_CONTAINER_TESTS") == "1" and shutil.which("docker"),
    "Set AIAE_RUN_CONTAINER_TESTS=1 to run offline Chromium.",
)
class PrototypeNavigationTests(IsolatedAsyncioTestCase):
    async def test_logged_in_rows_and_record_actions_work_from_real_journey(self):
        await verify_rendered_navigation(
            _HTML,
            [("SCR-002", "SCR-003"), ("SCR-003", "SCR-003"), ("SCR-003", "SCR-004")],
            entry_transitions=[("SCR-001", "SCR-002"), ("SCR-002", "SCR-003")],
            journeys=_JOURNEYS,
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
