"""Check conservative reuse of shared links before full plan validation."""

import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.lifecycle.evidence_service import ApprovedEvidence, PriorEvidence
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.prototype.schemas import PrototypeBundle, PrototypeInteraction
from core.v1.services.prototype.validation import (
    bind_screen_coverage,
    bind_shared_navigation,
    validate_plan,
)
from tests.prototype_fixture import prototype_plan
from utils.v1.enum import ArtifactClassification
from utils.v1.errors import ProviderUnavailableError


class SharedNavigationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.plan = prototype_plan()
        self.plan.criterion_coverage = []
        self.entry, self.menu = self.plan.screens
        self.source, self.target = [
            self.menu.model_copy(
                deep=True,
                update={"screen_id": sid, "title": title, "route": "/" + title.lower()},
            )
            for sid, title in [("SCR-003", "Queue"), ("SCR-004", "Reports")]
        ]
        self.plan.screens.extend([self.source, self.target])
        self.menu.interactions = [
            PrototypeInteraction(
                label=screen.title,
                behavior="Navigate to " + screen.title,
                target_screen_id=screen.screen_id,
                shared_navigation=True,
            )
            for screen in (self.source, self.target)
        ]
        self.link = self.menu.interactions[1]
        self.plan.journeys[0].screen_ids = [s.screen_id for s in self.plan.screens]
        bind_screen_coverage(self.plan)

    def test_copy_is_exact_independent_and_idempotent(self):
        with self.assertRaises(ProviderUnavailableError) as error:
            validate_plan(self.plan, {"REQ-001"})
        self.assertIn("has no planned transition", error.exception.detail)
        bind_shared_navigation(self.plan)
        bind_shared_navigation(self.plan)
        self.assertEqual(self.source.interactions, [self.link])
        self.assertIsNot(self.source.interactions[0], self.link)
        validate_plan(self.plan, {"REQ-001"})

    async def test_only_fresh_drafting_can_bind_the_link(self):
        key = uuid4()
        baseline = AISource(
            key,
            "requirements.md",
            "requirement_baseline",
            "text/markdown",
            "# REQ-001\nReview permission before contact.",
        )
        evidence = ApprovedEvidence(
            uuid4(),
            key,
            key,
            "abc",
            ArtifactClassification.INTERNAL,
            "sample",
            baseline,
            (),
            None,
        )
        saved = PrototypeBundle(plan=self.plan, inputs=[], prompt_version="old")
        prior = PriorEvidence(
            uuid4(),
            uuid4(),
            "def",
            ArtifactClassification.INTERNAL,
            replace(
                baseline,
                category="prior_html_prototype",
                content=saved.model_dump_json(),
            ),
        )

        async def check_inventory(provider, request, check, *args, **kwargs):
            check(self.plan)
            raise RuntimeError("Inventory accepted")

        with patch(
            "core.v1.services.prototype.drafting.reviewed_draft", check_inventory
        ):
            for update in (
                replace(evidence, prior=prior),
                replace(evidence, review_messages=(AIMessage("user", "Revise"),)),
            ):
                with self.assertRaises(ProviderUnavailableError) as error:
                    await draft_prototype(AsyncMock(), update)
                self.assertIn("has no planned transition", error.exception.detail)
                self.assertFalse(self.source.interactions)
            with self.assertRaisesRegex(RuntimeError, "Inventory accepted"):
                await draft_prototype(AsyncMock(), evidence)
        self.assertEqual(self.source.interactions, [self.link])

    def test_ambiguous_or_unauthorized_link_needs_normal_repair(self):
        for item, field, value in (
            (self.menu, "roles", ["advisor", "manager"]),
            (self.target, "roles", ["viewer"]),
            (self.source, "roles", ["advisor", "manager"]),
            (self.plan.journeys[0], "actor", "manager"),
            (self.target, "open_decisions", ["Who may use Reports?"]),
            (self.link, "shared_navigation", False),
            (self.menu.interactions[0], "shared_navigation", False),
            (self.link, "label", "Submit approval"),
            (self.plan.journeys[0], "screen_ids", ["SCR-002", "SCR-003", "SCR-004"]),
            (self.plan.journeys[0], "screen_ids", ["SCR-001", "SCR-999", "SCR-004"]),
            (
                self.source,
                "interactions",
                [self.link.model_copy(update={"target_screen_id": None})],
            ),
            (
                self.entry,
                "interactions",
                [self.link.model_copy(update={"behavior": "Other"})],
            ),
        ):
            old = getattr(item, field)
            with self.subTest(field=field, value=value):
                setattr(item, field, value)
                original = self.plan.model_dump_json()
                bind_shared_navigation(self.plan)
                self.assertEqual(self.plan.model_dump_json(), original)
                setattr(item, field, old)
