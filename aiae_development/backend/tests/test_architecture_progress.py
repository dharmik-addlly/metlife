"""Solution Design reports real work boundaries, including reuse and failures."""

import asyncio
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.delivery_stages import service
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.prototype.draft_cache import reviewed_draft
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.delivery_stage_results import architecture
from utils.v1.errors import ProviderUnavailableError


class ArchitectureProgressTests(unittest.IsolatedAsyncioTestCase):
    async def generate_stage(self, provider):
        with (
            patch.object(
                service.ArtifactEvidenceService, "load", return_value=build_evidence()
            ),
            patch.object(service, "saved_deliverable", return_value=None),
            patch.object(service.ExecutionService, "start"),
            patch.object(service, "approved_source_documents", return_value=None),
            patch.object(service.GeneratedArtifactService, "stage_json"),
            patch.object(service.ArtifactPersistence, "persist") as persist,
        ):
            await service.DeliveryStageService.generate(
                AsyncMock(),
                AsyncMock(),
                uuid4(),
                uuid4(),
                provider,
                MemoryArtifactStorage(),
                uuid4(),
                "architecture",
            )
        return persist.await_args.kwargs["result"]

    async def test_parallel_review_duration_counts_elapsed_time_and_all_tokens(self):
        barrier = asyncio.Barrier(2)
        output = architecture()

        async def review():
            await asyncio.wait_for(barrier.wait(), timeout=2)
            return replace(_agent_result(output, "review"), latency_ms=1000)

        async def draft(evidence, provider, storage, documents, usage, progress):
            usage.extend(await asyncio.gather(review(), review()))
            return output

        with (
            patch.object(service, "perf_counter", side_effect=(10.0, 11.25)),
            patch.object(service, "_draft_architecture", draft),
        ):
            result = await self.generate_stage(AsyncMock())
        self.assertEqual(result.latency_ms, 1250)
        self.assertEqual(result.input_token_count, 24)
        self.assertEqual(result.output_token_count, 16)

    async def test_missing_provider_closes_execution_before_drafting(self):
        with (
            patch.object(service.ExecutionService, "fail") as failed,
            patch.object(service, "_draft_architecture") as draft,
            self.assertRaises(ProviderUnavailableError) as caught,
        ):
            await self.generate_stage(None)
        self.assertEqual(caught.exception.error_code, "provider_not_configured")
        self.assertEqual(
            failed.await_args.kwargs["error_code"], "provider_not_configured"
        )
        draft.assert_not_awaited()

    def request(self):
        return AIRequest(
            system_instruction="Architecture fixture",
            messages=(),
            sources=(),
            response_schema=ArchitectureDesign,
            model="fixture",
            prompt_version="progress-fixture",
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
