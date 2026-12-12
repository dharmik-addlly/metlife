"""Record actual failed and successful requests without claiming business accuracy."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest
from core.v1.services.agents.runtime.structured_response import StructuredResponseError
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from core.v1.services.telemetry.observations import (
    ObservedProvider,
    WorkflowObservations,
    canonical_stage,
)
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture


class ObservationTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejected_text_is_saved_under_the_scoped_evidence_prefix_only(self):
        source = AsyncMock()
        failure = StructuredResponseError(
            ArchitectureDesign, "json", "Invalid JSON", raw="sensitive rejected text"
        )
        source.generate.side_effect = failure
        journal = WorkflowObservations()
        storage = AsyncMock()
        prefix = f"evidence/{uuid4()}/{uuid4()}/invalid-responses/{uuid4()}"
        journal.failure_evidence = (storage, prefix)
        request = AIRequest(
            "instruction", (), (), ArchitectureDesign, "model", "v1", "low"
        )
        for unavailable in (False, True):
            storage.save.side_effect = OSError("unavailable") if unavailable else None
            with self.assertRaises(StructuredResponseError) as raised:
                await ObservedProvider(source, journal).generate(request)
            row = journal.rows[-1]
            self.assertIs(raised.exception, failure)
            self.assertNotIn("sensitive rejected text", str(row))
            self.assertEqual(
                row["response_retention"],
                "unavailable" if unavailable else "restricted_evidence",
            )
            capture = storage.save.await_args.kwargs
            self.assertEqual(capture["object_key"], f"{prefix}/{row['id']}.json")
            self.assertEqual(
                await capture["content"].read(128), b"sensitive rejected text"
            )

    async def test_persist_checks_existing_observations_in_one_query(self):
        journal = WorkflowObservations()
        now = datetime.now(UTC).isoformat()
        existing_id, new_id = uuid4(), uuid4()
        journal.rows = [
            {
                "id": str(identity),
                "stage": "build",
                "step": "test",
                "status": "completed",
                "latency_ms": 1,
                "started_at": now,
                "completed_at": now,
            }
            for identity in (existing_id, new_id, new_id)
        ]
        session = SimpleNamespace(
            scalars=AsyncMock(return_value=[existing_id]),
            add=Mock(),
            commit=AsyncMock(),
        )
        await journal.persist(session, uuid4(), uuid4(), uuid4())
        session.scalars.assert_awaited_once()
        session.add.assert_called_once()
        self.assertEqual(session.add.call_args.args[0].id, new_id)

    async def test_failures_and_retries_are_preserved_with_latency_and_null_accuracy(
        self,
    ):
        source = AsyncMock()
        source.generate.side_effect = [
            RuntimeError("not persisted"),
            replace(_agent_result(architecture(), "a"), cached_input_token_count=7),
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
        self.assertEqual(journal.rows[1]["cached_input_tokens"], 7)
        self.assertNotIn("private prompt", str(journal.rows))
        self.assertNotIn("not persisted", str(journal.rows))
        self.assertEqual(canonical_stage("architecture_agent"), "solution_design")
        self.assertEqual(canonical_stage("data_model_agent"), "data_design")
