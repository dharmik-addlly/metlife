"""Record actual failed and successful requests without claiming business accuracy."""

import unittest
from unittest.mock import AsyncMock

from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    canonical_stage,
)
from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture


class ObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_failures_and_retries_are_preserved_with_latency_and_null_accuracy(
        self,
    ):
        source = AsyncMock()
        source.generate.side_effect = [
            RuntimeError("not persisted"),
            _agent_result(architecture(), "a"),
        ]
        journal = WorkflowObservations()
        provider = ObservedProvider(source, journal)
        request = AIRequest(
            system_instruction="private prompt",
            messages=(),
            sources=(),
            response_schema=ArchitectureDesign,
            model="evaluation",
            prompt_version="arch-v1",
            max_output_tokens=100,
            thinking_level="low",
        )
        with self.assertRaises(RuntimeError):
            await provider.generate(request)
        await provider.generate(request)
        self.assertEqual([r["attempt"] for r in journal.rows], [1, 2])
        self.assertEqual([r["status"] for r in journal.rows], ["failed", "completed"])
        self.assertTrue(
            all(r["latency_ms"] >= 0 and r["accuracy"] is None for r in journal.rows)
        )
        self.assertNotIn("private prompt", str(journal.rows))
        self.assertNotIn("not persisted", str(journal.rows))
        self.assertEqual(canonical_stage("architecture_agent"), "solution_design")
