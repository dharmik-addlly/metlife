"""Reject incomplete requirements, broken navigation and unsafe generated resources."""

import unittest

from core.v1.services.prototype.application_revision import ScreenRoute, assignment_hint
from core.v1.services.prototype.controls import brand_mark
from core.v1.services.prototype.preview import (
    render_preview,
    render_screen_tour,
    runnable_application_html,
    standalone_html,
)
from core.v1.services.prototype.schemas import (
    PrototypeBrowserCheck,
    PrototypeBrowserStep,
    PrototypeBundle,
    PrototypePlan,
)
from core.v1.services.prototype.validation import (
    bind_shared_navigation,
    complete_scoped_actions,
    validate_navigation,
    validate_plan,
)
from tests.prototype_fixture import application_output, prototype_plan, screen_output
from utils.v1.errors import ProviderUnavailableError


class PrototypeValidationTests(unittest.TestCase):
    def test_local_selector_overrides_shared_navigation_without_a_peer(self):
        plan = prototype_plan()
        action = plan.screens[0].interactions[0]
        action.shared_navigation = True
        selector = "[data-screen-id='SCR-001'] > button[data-action=review]"
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Review",
                steps=[
                    PrototypeBrowserStep(action="click", selector=selector),
                    PrototypeBrowserStep(action="visible", selector="#result"),
                ],
            )
        ]
        bind_shared_navigation(plan)
        self.assertFalse(action.shared_navigation)
        self.assertEqual(plan.browser_checks[0].steps[0].selector, selector)
        validate_plan(plan, {"REQ-001"})
        plan.browser_checks[0].steps[0].selector = selector.replace(
            "SCR-001", "SCR-999"
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("unknown screen SCR-999", error.exception.detail)

    def test_native_dialog_button_values_are_checked_before_browser_start(self):
        from core.v1.services.prototype.controls import assemble_controls

        plan = prototype_plan()
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Confirm",
                steps=[
                    PrototypeBrowserStep(
                        action="click", selector='[data-action="confirm"]'
                    ),
                    PrototypeBrowserStep(action="visible", selector="#result"),
                ],
            )
        ]
        app = application_output()
        app.html = app.html.replace(
            "</body>",
            '<dialog><form method="dialog"><button data-action="confirm" '
            'value="yes">Confirm</button></form></dialog><!--aiae:decision--></body>',
        )
        app = assemble_controls(app)
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_navigation(app, plan, defer_rendered_navigation=True)
        self.assertIn("previewDecision", error.exception.detail)
        app.html = app.html.replace('value="yes"', 'value="accept"')
        validate_navigation(app, plan, defer_rendered_navigation=True)
        plan.browser_checks[0].steps[
            0
        ].selector = '[data-screen-id="SCR-001"] dialog button[data-action="confirm"]'
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_navigation(app, plan, defer_rendered_navigation=True)
        self.assertIn("outside SCR-001", error.exception.detail)

    def test_screen_scoped_action_is_reused_without_changing_the_browser_check(self):
        plan = prototype_plan()
        action = plan.screens[0].interactions[0]
        action.shared_navigation = True
        peer = plan.screens[0].model_copy(deep=True, update={"screen_id": "SCR-003"})
        plan.screens.append(peer)
        selector = '[data-screen-id="SCR-001"] [data-action="review"]'
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Review",
                steps=[
                    PrototypeBrowserStep(action="click", selector=selector),
                    PrototypeBrowserStep(action="visible", selector="#result"),
                ],
            )
        ]
        bind_shared_navigation(plan)
        self.assertFalse(action.shared_navigation)
        self.assertFalse(peer.interactions[0].shared_navigation)
        self.assertEqual(plan.browser_checks[0].steps[0].selector, selector)
        app = application_output()
        button = (
            '<button type="button" data-action="review" '
            'data-screen-target="SCR-002">Review</button>'
        )
        app.html = app.html.replace(
            '<button data-screen-target="SCR-002">Review</button>', button
        ).replace(
            "</body>",
            '<section data-screen-id="SCR-003" hidden>'
            "<h1>Details</h1></section></body>",
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_navigation(app, plan, defer_rendered_navigation=True)
        patched = complete_scoped_actions(plan, app.html)
        self.assertIn("<h1>Details</h1>" + button, patched)
        self.assertEqual(complete_scoped_actions(plan, patched), patched)
        app.html = patched
        validate_navigation(app, plan, defer_rendered_navigation=True)
        ambiguous = app.html.replace(
            button, button.replace("type=", 'id="fixed" type='), 1
        )
        ambiguous = ambiguous.replace("<h1>Details</h1>" + button, "<h1>Details</h1>")
        self.assertEqual(complete_scoped_actions(plan, ambiguous), ambiguous)

    def test_missing_assignment_hint_needs_an_explicit_plan_requirement(self):
        plan = prototype_plan()
        action = plan.screens[0].interactions[0]
        html = "<p>Assigned to me</p><script>review.reviewer_id = user.id</script>"
        self.assertFalse(assignment_hint(plan, html))
        action.behavior = "Check exact assignment before approval"
        self.assertIn(action.label, assignment_hint(plan, html))
        self.assertFalse(
            assignment_hint(plan, "<script>review.owner === user.id</script>")
        )
        self.assertTrue(
            assignment_hint(
                plan, "<script>show(lead.owner, ref.assigned_advisor)</script>"
            )
        )
        self.assertFalse(assignment_hint(plan, "<p>Static record</p>"))

    def test_plan_returns_multiple_independent_repairs_in_one_pass(self):
        plan = prototype_plan()
        plan.screens[0].states = []
        plan.screens[0].interactions[0].target_screen_id = "SCR-999"
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(plan, {item.requirement_id for item in plan.coverage})
        self.assertIn("normal and unique", caught.exception.detail)
        self.assertIn("unknown screen", caught.exception.detail)

    def test_row_action_uses_the_record_instead_of_the_button_position(self):
        from core.v1.services.prototype.drafting import _check_fresh_entry

        plan = prototype_plan()
        click = PrototypeBrowserStep(
            action="click", selector='[data-action="restore"]:first-child'
        )
        plan.browser_checks = [
            PrototypeBrowserCheck(
                title="Restore record",
                steps=[click, PrototypeBrowserStep(action="visible", selector="#done")],
            )
        ]
        for selector in (click.selector, '[data-task-row] [data-action="restore"]'):
            click.selector = selector
            with self.assertRaises(ProviderUnavailableError):
                _check_fresh_entry(plan)
        click.selector = '[data-id="record-1"] [data-action="restore"]'
        _check_fresh_entry(plan)

    def test_private_first_click_requires_its_own_sign_in_setup(self):
        from core.v1.services.prototype.drafting import _check_fresh_entry

        plan = prototype_plan()
        first = PrototypeBrowserStep(action="click", selector="#private-menu")
        result = PrototypeBrowserStep(action="visible", selector="#record")
        plan.browser_checks = [
            PrototypeBrowserCheck(title="Open record", steps=[first, result])
        ]
        _check_fresh_entry(plan)
        plan.screens[0].fields[0].name = "password"
        with self.assertRaises(ProviderUnavailableError):
            _check_fresh_entry(plan)
        for selector in ("[data-demo-account]", '[data-screen-id="SCR-001"] #help'):
            first.selector = selector
            _check_fresh_entry(plan)
        first.selector = "#private-menu"
        plan.browser_checks[0].steps.insert(
            0,
            PrototypeBrowserStep(
                action="fill", selector="#email", value="user@example.test"
            ),
        )
        _check_fresh_entry(plan)

    def test_login_uses_entry_markup_even_with_an_unknown_password_alias(self):
        plan = prototype_plan()
        app = application_output()
        plan.screens[0].fields[0].name = "transient_credential"
        app.html = app.html.replace(
            '<input name="draft">',
            '<input type="password" autocomplete="current-password">'
            "<button data-demo-account>Fill</button>",
        )

        def login():
            return validate_navigation(app, plan, defer_rendered_navigation=True)[1]

        self.assertTrue(login())
        app.html = app.html.replace("current-password", "new-password")
        self.assertFalse(login())

    def test_passwordless_demo_entry_requires_a_real_account_picker(self):
        plan = prototype_plan()
        app = application_output()
        app.html = app.html.replace(
            '<input name="draft">',
            '<select name="account_id"><option>Employee</option></select>'
            "<button data-demo-account>Fill</button>",
        )
        self.assertTrue(
            validate_navigation(app, plan, defer_rendered_navigation=True)[1]
        )
        app.html = app.html.replace("account_id", "item_id")
        self.assertFalse(
            validate_navigation(app, plan, defer_rendered_navigation=True)[1]
        )

    def test_clock_is_bounded_and_field_assertion_accepts_empty_drafts(self):
        for value in ["", "0", "-1", "86401", "1.2", "1e3", "later"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                PrototypeBrowserStep(
                    action="idle_seconds", selector="#list", value=value
                )
        advance = PrototypeBrowserStep(
            action="idle_seconds", selector="#list", value="1800"
        )
        blank = PrototypeBrowserStep(action="value", selector="#draft", value="")
        PrototypeBrowserCheck(title="Expiry", steps=[advance, blank])
        with self.assertRaises(ValueError):
            PrototypeBrowserCheck(title="Missing proof", steps=[blank, advance])
        with self.assertRaises(ValueError):
            PrototypeBrowserCheck(title="No action", steps=[blank, blank])

    def test_local_routes_accept_double_escaped_slashes_in_plans_and_patches(self):
        data = prototype_plan().model_dump()
        data["screens"][0]["route"] = r"\/leads\/detail"
        plan = PrototypePlan.model_validate(data)
        self.assertEqual(plan.screens[0].route, "/leads/detail")
        for route in (r"\/profile", "./profile", "/profile"):
            self.assertEqual(
                ScreenRoute(screen_id="SCR-001", route=route).route, "/profile"
            )
        for route in (
            r"\/\/external",
            "//external",
            "../other",
            r"\/..\//other",
            "https://example.com",
        ):
            with self.assertRaises(ValueError):
                ScreenRoute(screen_id="SCR-001", route=route)
            data["screens"][0]["route"] = route
            self.assertIn(
                "SCR-001", PrototypePlan.model_validate(data).invalid_routes()
            )

    def test_sidebar_links_require_a_shared_destination_and_browser_proof(self):
        plan = prototype_plan()
        app = application_output()
        link = '<button data-screen-target="SCR-002">Review</button>'
        app.html = app.html.replace(link, "").replace(
            "<body>", f"<body><nav data-primary-nav>{link}</nav>"
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_navigation(app, plan, defer_rendered_navigation=True)
        plan.screens[0].interactions[0].shared_navigation = True
        self.assertEqual(
            validate_navigation(app, plan, defer_rendered_navigation=True)[0],
            [("SCR-001", "SCR-002")],
        )

    def test_independent_role_checks_share_a_fixed_execution_budget(self):
        data = prototype_plan().model_dump()
        checks = [
            dict(
                title=f"Approval as role {i}",
                steps=[
                    dict(action="click", selector=f"#role-{i}"),
                    dict(action="visible", selector="#decision"),
                ],
            )
            for i in range(9)
        ]
        data["browser_checks"] = checks
        plan = PrototypePlan.model_validate(data)
        validate_plan(plan, {"REQ-001"})
        self.assertEqual(len(plan.browser_checks), 9)
        plan.browser_checks[8].steps = plan.browser_checks[0].steps
        self.assertIn(
            "duplicates browser_checks[0]", " ".join(plan.browser_check_issues())
        )
        with self.assertRaises(ValueError):
            PrototypeBundle(plan=plan, inputs=[], prompt_version="test")
        for check in checks:
            check["steps"] = check["steps"][:1] * 21 + check["steps"][1:]
        plan = PrototypePlan.model_validate(data)
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("198 total steps (maximum 192)", caught.exception.detail)
        with self.assertRaises(ValueError):
            PrototypePlan.model_validate(dict(data, browser_checks=checks * 2))

    def test_overlong_browser_checks_remain_editable_but_cannot_be_published(self):
        data = prototype_plan().model_dump()
        data["screens"][0]["route"] = "./contact"
        data["browser_checks"] = [
            dict(
                title="x" * 121,
                steps=[dict(action="click", selector="#open")] * 24
                + [dict(action="visible", selector="#result")],
            )
        ]
        plan = PrototypePlan.model_validate(data)
        self.assertEqual(plan.screens[0].route, "/contact")
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("maximum 24", caught.exception.detail)
        self.assertIn("maximum 120", caught.exception.detail)
        with self.assertRaises(ValueError):
            PrototypeBundle(plan=plan, inputs=[], prompt_version="test")
        plan.screens[0].interactions.clear()
        plan.screens[0].route = "#invalid"
        with self.assertRaises(ProviderUnavailableError) as combined:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("maximum 24", combined.exception.detail)
        self.assertIn("Invalid screen routes", combined.exception.detail)
        self.assertIn("has no planned transition", combined.exception.detail)

    def test_connected_preview_reports_independent_markup_defects_in_one_pass(self):
        app = application_output()
        app.html = app.html.replace(
            '<button data-screen-target="SCR-002">Review</button>',
            '<button onclick="notice()">Review</button>',
        ).replace("</body>", '<script>alert("Notice")</script></body>')
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)
        detail = caught.exception.detail
        self.assertIn("inline event attributes", detail)
        self.assertIn("Browser alert/confirm/prompt", detail)
        self.assertIn('data-screen-target="SCR-002"', detail)

    def test_navigation_router_must_let_forms_submit(self):
        app = application_output()
        form = '<form><button data-screen-target="SCR-002">Sign In</button></form>'
        router = """<script>document.addEventListener('click', event => {
          const link = event.target.closest('[data-screen-target]');
          if (link) { event.preventDefault(); navigate(link.dataset.screenTarget); }
        });</script>"""
        app.html = app.html.replace("</body>", form + router + "</body>")
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)
        self.assertIn("cancels form submissions", caught.exception.detail)
        app.html = app.html.replace(
            "if (link)", "if (link && !(link.form && link.type === 'submit'))"
        )
        validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)

    def test_tour_uses_saved_inventory_and_escapes_screen_text(self):
        plan = prototype_plan()
        plan.screens[0].title = "</script><aside>Review</aside>"
        bundle = PrototypeBundle(
            prompt_version="test",
            inputs=[],
            plan=plan,
            application=application_output(),
        )
        tour = render_screen_tour(bundle)
        self.assertIn('sandbox="allow-scripts allow-forms"', tour)
        self.assertNotIn(plan.screens[0].title, tour)
        self.assertIn(r"\u003c/script>", tour)
        for screen in plan.screens:
            self.assertIn(f'"id": "{screen.screen_id}"', tour)
        self.assertNotIn("prototype-tour-screen", render_preview(bundle))

    def test_sandbox_storage_is_rejected_while_visible_text_remains_allowed(self):
        plan = prototype_plan()
        original = application_output()
        for script in (
            'localStorage.setItem("secret", "value")',
            'window["localStorage"].getItem("records")',
            'sessionStorage["token"] = "value"',
            'indexedDB.open("records")',
            'document.cookie = "session=value"',
            'document["cookie"]',
        ):
            changed = original.model_copy(
                update={
                    "html": original.html.replace(
                        "</body>", f"<script>{script}</script></body>"
                    )
                }
            )
            with (
                self.subTest(script=script),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_navigation(changed, plan, defer_rendered_navigation=False)
        text_only = original.model_copy(
            update={
                "html": original.html.replace(
                    "</body>", "<p>Do not use localStorage.getItem here.</p></body>"
                )
            }
        )
        validate_navigation(text_only, plan, defer_rendered_navigation=False)

    def test_connected_application_requires_exact_views_while_host_owns_tools(self):
        application = application_output()
        validate_navigation(
            application, prototype_plan(), defer_rendered_navigation=False
        )
        for before, after in [
            ('data-screen-id="SCR-002"', 'data-screen-id="SCR-999"'),
            ('data-screen-id="SCR-002"', 'data-screen-id="SCR-001"'),
            ('data-screen-target="SCR-002"', 'data-screen-target="SCR-999"'),
        ]:
            changed = application.model_copy(
                update={"html": application.html.replace(before, after)}
            )
            with (
                self.subTest(before=before, after=after),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_navigation(
                    changed, prototype_plan(), defer_rendered_navigation=False
                )

    def test_connected_preview_rejects_css_only_initial_hiding(self):
        """The validator and prompt require a literal hidden attribute."""
        app = application_output()
        app.html = app.html.replace(
            'data-screen-id="SCR-002" hidden',
            'data-screen-id="SCR-002" style="display:none"',
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)
        self.assertIn("Use the hidden attribute", caught.exception.detail)

    def test_connected_export_keeps_one_document_and_shared_state(self):
        bundle = PrototypeBundle(
            prompt_version="test",
            inputs=[],
            plan=prototype_plan(),
            application=application_output(),
        )
        html = render_preview(bundle)
        self.assertIn(brand_mark(), html)
        self.assertIn("data:image/svg+xml;base64,", standalone_html(bundle))
        self.assertEqual(bundle.application.html, application_output().html)
        self.assertNotIn("<iframe", html)
        self.assertIn("window.prototypePreview", html)
        self.assertIn("form-action &#x27;none&#x27;", html)
        self.assertIn("data-preview-tools hidden", html)
        self.assertIn('name="aiae-preview-notice"', html)
        self.assertIn("[data-preview-tools]:not([hidden])", html)
        self.assertIn("'submit',event=>event.preventDefault()", html)

    def test_exported_application_keeps_form_free_navigation_bridge(self):
        html = runnable_application_html(application_output().html)
        self.assertEqual(html.count("<script data-aiae-navigation>"), 1)
        self.assertIn("if(button&&!button.form)button.type='button';", html)
        self.assertLess(
            html.index("<script data-aiae-navigation>"), html.index("</body>")
        )

    def test_connected_application_needs_navigation_on_the_originating_screen(self):
        application = application_output()
        review = '<button data-screen-target="SCR-002">Review</button>'
        application.html = application.html.replace(review, "")
        application.html = application.html.replace(
            'data-screen-id="SCR-002" hidden><h1>Confirmation</h1>',
            f'data-screen-id="SCR-002" hidden><h1>Confirmation</h1>{review}',
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_navigation(
                application, prototype_plan(), defer_rendered_navigation=False
            )
        self.assertIn(
            "SCR-001 (Contact review), action 'Review'", caught.exception.detail
        )
        self.assertIn('data-screen-target="SCR-002"', caught.exception.detail)

    def test_script_templates_require_browser_evidence_not_an_attribute_match(self):
        plan = prototype_plan()
        application = application_output()
        button = '<button data-screen-target="SCR-002">Review</button>'
        application.html = application.html.replace(button, "")
        with self.assertRaises(ProviderUnavailableError):
            validate_navigation(application, plan, defer_rendered_navigation=True)
        application.html = application.html.replace(
            "</body>", f"<script>const rowButton = '{button}';</script></body>"
        )
        with self.assertRaises(ProviderUnavailableError):
            validate_navigation(application, plan, defer_rendered_navigation=False)
        self.assertEqual(
            validate_navigation(application, plan, defer_rendered_navigation=True)[0],
            [("SCR-001", "SCR-002")],
        )

    def test_complete_project_specific_inventory_and_documents_pass(self):
        plan = prototype_plan("Different project journey")
        validate_plan(plan, {"REQ-001"})
        validate_navigation(
            application_output(plan.screens[0].title),
            plan,
            defer_rendered_navigation=False,
        )
        self.assertEqual(plan.screens[0].title, "Different project journey")

    def test_journeys_must_connect_supported_actors_and_planned_screens(self):
        for change, expected in (
            ({"actor": "administrator"}, "SCR-001's exact role labels: advisor"),
            ({"screen_ids": ["SCR-001", "SCR-003"]}, "unknown screens"),
            ({"screen_ids": ["SCR-002", "SCR-001"]}, "no planned transition"),
            ({"screen_ids": ["SCR-001"]}, "Connect these planned screens"),
        ):
            with self.subTest(change=change):
                plan = prototype_plan()
                plan.journeys[0] = plan.journeys[0].model_copy(update=change)
                with self.assertRaises(ProviderUnavailableError) as caught:
                    validate_plan(plan, {"REQ-001"})
                self.assertIn(expected, caught.exception.detail)
        plan = prototype_plan()
        plan.journeys.clear()
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("Include user journeys", caught.exception.detail)

    def test_journey_repair_reports_each_role_mismatch_together(self):
        plan = prototype_plan()
        first = plan.journeys[0]
        plan.journeys = [
            first.model_copy(update={"goal": "Review a lead", "actor": "Lead advisor"}),
            first.model_copy(
                update={"goal": "Review a draft", "actor": "Draft advisor"}
            ),
        ]
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(plan, {"REQ-001"})
        self.assertIn("Review a lead", caught.exception.detail)
        self.assertIn("Review a draft", caught.exception.detail)
        self.assertIn("exact role labels: advisor", caught.exception.detail)
        self.assertEqual(plan.screens[0].roles, ["advisor"])

    def test_preview_opens_on_primary_entry_and_old_plans_can_still_be_read(self):
        plan = prototype_plan()
        application = application_output()
        validate_navigation(application, plan, defer_rendered_navigation=False)
        application.html = application.html.replace(
            'data-screen-id="SCR-002" hidden', 'data-screen-id="SCR-002"'
        )
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_navigation(application, plan, defer_rendered_navigation=False)
        self.assertIn("primary journey's entry screen SCR-001", caught.exception.detail)
        legacy = PrototypePlan.model_validate(plan.model_dump(exclude={"journeys"}))
        self.assertEqual(legacy.journeys, [])
        validate_navigation(
            application_output(), legacy, defer_rendered_navigation=False
        )

    def test_missing_requirement_and_inconsistent_screen_coverage_are_rejected(self):
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(prototype_plan(), {"REQ-001", "REQ-002"})
        plan = prototype_plan()
        plan.coverage[0].screen_ids = ["SCR-001"]
        with self.assertRaises(ProviderUnavailableError):
            validate_plan(plan, {"REQ-001"})

    def test_remote_content_embeds_and_unknown_links_are_rejected(self):
        for markup in [
            '<script src="https://example.com/x.js"></script>',
            '<iframe srcdoc="anything"></iframe>',
            '<meta http-equiv="refresh" content="0;url=https://example.com">',
            '<img src="https://example.com/track">',
            '<form action="/api/submit">',
            '<script>alert("Preview action")</script>',
            '<script>window.confirm("Preview action")</script>',
            "<button onclick=\"prompt('Preview action')\">Action</button>",
            '<button onclick="localHandler()">Unavailable global handler</button>',
            '<button data-screen-target="SCR-999">Bad target</button>',
            '<a data-screen-target="SCR-002">Unfocusable link</a>',
        ]:
            app = application_output()
            app.html = app.html.replace("</body>", markup + "</body>")
            with (
                self.subTest(markup=markup),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_navigation(
                    app, prototype_plan(), defer_rendered_navigation=False
                )

    def test_applicable_screen_states_require_normal_and_unique_values(self):
        for states in (["denied"], ["normal", "normal"]):
            plan = prototype_plan()
            plan.screens[0].states = states
            with (
                self.subTest(states=states),
                self.assertRaises(ProviderUnavailableError) as caught,
            ):
                validate_plan(plan, {"REQ-001"})
            self.assertIn(
                "include normal and unique applicable states", caught.exception.detail
            )

    def test_invalid_navigation_feedback_names_the_offending_form(self):
        app = application_output()
        app.html = app.html.replace(
            "</body>", '<form data-screen-target="SCR-002"></form></body>'
        )
        with self.assertRaises(ProviderUnavailableError) as raised:
            validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)
        self.assertIn("on <form>", raised.exception.detail)
        self.assertIn("SCR-002", raised.exception.detail)

    def test_plan_rejects_unexpected_screen_states(self):
        data = prototype_plan().model_dump()
        data["screens"][0]["states"] = ["normal", "not-supported"]
        with self.assertRaises(ValueError) as caught:
            PrototypePlan.model_validate(data)
        self.assertIn("not-supported", str(caught.exception))
        self.assertIn("screens.0.states", str(caught.exception))

    def test_navigation_feedback_names_origin_and_missing_action(self):
        """A missing control identifies the exact intended transition."""
        app = application_output()
        app.html = app.html.replace('data-screen-target="SCR-002"', "")
        with self.assertRaises(ProviderUnavailableError) as raised:
            validate_navigation(app, prototype_plan(), defer_rendered_navigation=False)
        self.assertIn("SCR-001", raised.exception.detail)
        self.assertIn("Review", raised.exception.detail)
        self.assertIn('data-screen-target="SCR-002"', raised.exception.detail)

    def test_markup_and_commentary_outside_the_document_are_rejected(self):
        for prefix, suffix in [("<", ""), ("", " model reasoning")]:
            app = application_output()
            app.html = prefix + app.html + suffix
            with (
                self.subTest(prefix=prefix, suffix=suffix),
                self.assertRaises(ProviderUnavailableError),
            ):
                validate_navigation(
                    app, prototype_plan(), defer_rendered_navigation=False
                )

    def test_export_escapes_script_payload_and_keeps_generated_documents_isolated(self):
        bundle = PrototypeBundle(
            prompt_version="test",
            inputs=[],
            plan=prototype_plan(),
            screens=[screen_output(), screen_output("SCR-002")],
        )
        html = render_preview(bundle)
        self.assertIn(brand_mark(), html)
        self.assertIn('sandbox="allow-scripts allow-forms"', html)
        self.assertIn("form-action &#x27;none&#x27;", html)
        self.assertNotIn("allow-same-origin", html)
        self.assertIn("\\u003c", html)
        self.assertIn("event.source===frame.contentWindow", html)

    def test_conflicting_browser_checks_reject_opposite_outcomes(self):
        base_steps = [
            dict(action="click", selector='[data-demo-account="reviewer"]'),
            dict(action="click", selector='[data-action="sign-in"]'),
            dict(
                action="click",
                selector='nav[data-primary-nav] a[data-screen-target="SCR-002"]',
            ),
        ]
        data = prototype_plan().model_dump()
        # Same mutating prefix (ignoring the read-only visible step) expects both
        # a next-step action button and an authorisation error banner.
        data["browser_checks"] = [
            dict(
                title="Assigned reviewer confirms item",
                steps=[
                    *base_steps,
                    dict(action="visible", selector='[data-record-id="REC-1"]'),
                    dict(
                        action="click",
                        selector='[data-record-id="REC-1"] [data-action="confirm"]',
                    ),
                    dict(
                        action="visible",
                        selector='[data-record-id="REC-1"] [data-action="return"]',
                    ),
                ],
            ),
            dict(
                title="Unassigned reviewer blocked",
                steps=[
                    *base_steps,
                    dict(
                        action="click",
                        selector="[data-record-id='REC-1'] [data-action='confirm']",
                    ),
                    dict(
                        action="visible",
                        selector='[data-error="authorisation-failed"]',
                    ),
                ],
            ),
        ]
        with self.assertRaises(ProviderUnavailableError) as caught:
            validate_plan(PrototypePlan.model_validate(data), {"REQ-001"})
        self.assertIn("Check 1", caught.exception.detail)
        self.assertIn("Check 2", caught.exception.detail)
        self.assertIn("authorisation-failed", caught.exception.detail)

        # Distinct account setup passes cleanly.
        data["browser_checks"][1]["steps"][0] = dict(
            action="click", selector='[data-demo-account="revoked-reviewer"]'
        )
        validate_plan(PrototypePlan.model_validate(data), {"REQ-001"})

        # Both checks asserting errors at the same prefix pass cleanly.
        data["browser_checks"][0]["steps"][-1] = dict(
            action="visible", selector='[data-error="reason-required"]'
        )
        data["browser_checks"][1]["steps"][0] = base_steps[0]
        validate_plan(PrototypePlan.model_validate(data), {"REQ-001"})

        # Conflicting exact field values after identical actions are rejected.
        data["browser_checks"][0]["steps"][-1] = dict(
            action="text",
            selector='[data-record-id="REC-1"] [data-field="status"]',
            value="approved",
        )
        data["browser_checks"][1]["steps"][-1] = dict(
            action="text",
            selector='[data-record-id="REC-1"] [data-field="status"]',
            value="open",
        )
        with self.assertRaises(ProviderUnavailableError) as value_conflict:
            validate_plan(PrototypePlan.model_validate(data), {"REQ-001"})
        self.assertIn("approved", value_conflict.exception.detail)
        self.assertIn("open", value_conflict.exception.detail)

        # An error status selector paired with an error banner does not conflict.
        data["browser_checks"][0]["steps"][-1] = dict(
            action="visible", selector='[data-status="request-failed"]'
        )
        data["browser_checks"][1]["steps"][-1] = dict(
            action="visible", selector='[data-error="authorisation-failed"]'
        )
        validate_plan(PrototypePlan.model_validate(data), {"REQ-001"})
