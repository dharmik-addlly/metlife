"""Check reviewed draft reuse and prompt-based repair without a live AI provider."""

import hashlib
import unittest
from dataclasses import replace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIMessage, AISource
from core.v1.services.prototype.drafting import draft_prototype
from core.v1.services.requirements.evidence_service import ApprovedEvidence
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, _agent_result
from tests.prototype_fixture import application_output, prototype_plan
from utils.v1.enum import ArtifactClassification


class PrototypeDraftingTests(unittest.IsolatedAsyncioTestCase):
    async def test_review_budget_can_be_extended_for_complex_obligations(self):
        from core.v1.services.agents.runtime.contracts import AIRequest
        from core.v1.services.prototype.draft_cache import reviewed_draft
        from core.v1.services.prototype.schemas import PrototypePlan
        from core.v1.services.prototype.validation import validate_plan
        from utils.v1.errors import ProviderUnavailableError

        broken = prototype_plan()
        broken.coverage[0].screen_ids = []
        provider = LifecycleProvider([_agent_result(broken, str(i)) for i in range(5)])
        request = AIRequest(
            system_instruction="Prototype fixture",
            messages=(),
            sources=(),
            response_schema=PrototypePlan,
            model="fixture",
            prompt_version="fixture",
            max_output_tokens=None,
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

    async def test_exhausted_draft_resumes_with_last_rejected_candidate_and_feedback(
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
            max_output_tokens=None,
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
        # Every retry preserves the original instructions and only the latest
        # rejected candidate; earlier failed HTML must not grow the context.
        self.assertEqual([len(r.messages) for r in failing.requests], [0, 2, 2])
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
        self.assertIn("Continue repairing", recovered.requests[0].messages[-1].text)
        self.assertEqual(recovered.requests[0].messages[-2].role, "assistant")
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
                content="# REQ-001\nBackground processing only; no UI.",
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
            max_output_tokens=None,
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
        self.assertTrue(
            any(
                "corrected complete replacement" in message.text
                for current in provider.requests
                for message in current.messages
            )
        )
