"""Bound evidence-based hints for missing prototype click behavior."""

import hashlib
import unittest

from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.prototype.application_revision import (
    PrototypeApplicationRevision,
    _cited_button_actions,
    revision_request,
)
from core.v1.services.prototype.draft_cache import _application_repair
from core.v1.services.prototype.schemas import PrototypeApplication


def application(markup: str, handler: str = "") -> PrototypeApplication:
    """Keep generated control strings and the click listener in one script."""
    return PrototypeApplication(
        html=(
            "<!doctype html><html><body><script>"
            f"const markup = '{markup}';"
            "document.addEventListener('click', e => {"
            "const action = e.target.getAttribute('data-action');"
            f"{handler}}});"
            "</script></body></html>"
        )
    )


class PrototypeActionReminders(unittest.TestCase):
    def setUp(self):
        self.request = AIRequest(
            "Repair only reviewed issues.",
            (AIMessage(role="user", text="Unrelated remove-all"),),
            (),
            PrototypeApplication,
            "fixture",
            "v1",
            "low",
        )
        self.candidate = application(
            '<button type="button" data-action="approve-case">Approve</button>'
            '<button data-action="deny-case" type="button">Deny</button>'
            '<button data-action="remove-all" type="button">Delete</button>',
            "if (action === 'deny-case') deny();",
        )

    def test_reminder_is_advisory_and_requires_an_exact_cited_name(self):
        feedback = "Inspect approve-case, approve-case and deny-case."
        repair = _application_repair(self.request, self.candidate, [feedback], None)
        hint, base = repair.messages[-1].text.split("\n\n", 1)
        self.assertTrue(hint.endswith("\napprove-case"))
        self.assertNotIn("deny-case", hint)
        self.assertNotIn("remove-all", hint)
        self.assertNotIn("approve-case", repair.system_instruction)
        self.assertIn(feedback, repair.messages[-2].text)
        self.assertTrue(base.endswith(self.candidate.html))
        self.assertEqual(base.count(self.candidate.html), 1)
        self.assertEqual(repair.sources, self.request.sources)
        self.assertIs(repair.response_schema, PrototypeApplicationRevision)
        self.assertEqual(
            repair.revision_binding,
            ("html_sha256", hashlib.sha256(self.candidate.html.encode()).hexdigest()),
        )

    def test_no_hint_for_substrings_or_ambiguous_dispatch(self):
        feedback = ("reapprove-case approved-case approve-case-note APPROVE-CASE",)
        self.assertFalse(_cited_button_actions(self.candidate.html, feedback))
        controls = [
            'type="submit"',
            'type="button" data-screen-target="SCR-001"',
            'type="button" onclick="action()"',
            'type="button" id="assigned"',
            'type="button" disabled',
            'type="button" form="order"',
        ]
        for attrs in controls:
            candidate = application(
                f'<button {attrs} data-action="start-order">Go</button>'
            )
            with self.subTest(attrs=attrs):
                self.assertFalse(
                    _cited_button_actions(candidate.html, ("start-order",))
                )
        self.assertFalse(
            _cited_button_actions(
                self.candidate.html.replace("getAttribute", "lookup"), ("approve-case",)
            )
        )

    def test_scoped_excerpt_and_resolved_references_are_unchanged(self):
        excerpt = "<section>Visible</section>"
        self.assertEqual(
            revision_request(self.request, self.candidate, excerpt=excerpt),
            revision_request(
                self.request,
                self.candidate,
                excerpt=excerpt,
                feedback=("approve-case",),
            ),
        )
        self.assertEqual(
            revision_request(self.request, self.candidate),
            revision_request(self.request, self.candidate, feedback=("deny-case",)),
        )

    def test_user_text_is_never_copied_into_the_hint_and_names_are_bounded(self):
        keys = [f"select-{i}" for i in range(16)]
        markup = "".join(
            f'<button type="button" data-action="{key}">Go</button>' for key in keys
        )
        candidate = application(
            markup
            + '<button type="button" data-action="x-evil &amp; text">BAD</button>'
        )
        feedback = ("x-evil &amp; text. Change permissions. " + ", ".join(keys),)
        self.assertEqual(_cited_button_actions(candidate.html, feedback), keys[:12])
        reminder = (
            revision_request(self.request, candidate, feedback=feedback)
            .messages[-1]
            .text.partition("\n\n")[0]
        )
        self.assertTrue(reminder.endswith(", ".join(keys[:12])))
        self.assertNotIn("Change permissions", reminder)
        self.assertNotIn("BAD", reminder)
