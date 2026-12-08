"""Solution Design reports real work boundaries, including reuse and failures."""

import unittest
from unittest.mock import AsyncMock, patch

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture


class ArchitectureProgressTests(unittest.IsolatedAsyncioTestCase):
    def request(self):
        return AIRequest(
            system_instruction="Architecture fixture",
            messages=(),
            sources=(),
            response_schema=ArchitectureDesign,
            model="fixture",
            prompt_version="progress-fixture",
            max_output_tokens=None,
            thinking_level="low",
        )

    async def test_reports_generation_validation_review_and_cache_at_real_boundaries(
        self,
    ):
        events = []
        output = architecture()

        async def generate(request):
            self.assertEqual(events[-1]["step"], "generating")
            self.assertEqual(events[-1]["status"], "running")
            return _agent_result(output, "draft")

        def validate(candidate):
            self.assertEqual(candidate, output)
            self.assertEqual(events[-1]["step"], "validating")
            self.assertEqual(events[-1]["status"], "running")

        async def review(*args, **kwargs):
            self.assertEqual(events[-1]["step"], "reviewing")
            self.assertEqual(events[-1]["status"], "running")
            return _agent_result(output, "review")

        provider = AsyncMock()
        provider.generate.side_effect = generate
        storage = MemoryArtifactStorage()
        with patch("core.v1.services.prototype.draft_cache.review_artifact", review):
            await reviewed_draft(
                provider,
                self.request(),
                validate,
                "architecture",
                [],
                events.append,
                storage,
                stage="architecture",
            )
        self.assertEqual(
            [(event["step"], event["status"]) for event in events],
            [
                (step, status)
                for step in ("generating", "validating", "reviewing")
                for status in ("running", "completed")
            ],
        )
        events.clear()
        await reviewed_draft(
            provider,
            self.request(),
            lambda candidate: None,
            "architecture",
            [],
            events.append,
            storage,
            stage="architecture",
        )
        provider.generate.assert_awaited_once()
        self.assertEqual(
            [(event["step"], event["status"]) for event in events],
            [("cached", "completed")],
        )

    async def test_failed_generation_does_not_claim_completed_work(self):
        events = []
        provider = AsyncMock()
        provider.generate.side_effect = RuntimeError("Provider stopped")
        with self.assertRaises(RuntimeError):
            await reviewed_draft(
                provider,
                self.request(),
                lambda candidate: None,
                "architecture",
                [],
                events.append,
                stage="architecture",
            )
        self.assertEqual(
            [(event["step"], event["status"]) for event in events],
            [("generating", "running")],
        )
