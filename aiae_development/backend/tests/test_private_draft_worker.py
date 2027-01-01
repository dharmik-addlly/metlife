"""Exercise private drafting across workflow lanes.

The worker uses in-memory providers and sessions to isolate its background work.
"""

import asyncio
from contextlib import asynccontextmanager, nullcontext
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.jobs.worker import AgentRunWorker
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
    preparation_scope,
)
from core.v1.services.agents.runtime.preparation import (
    SpareCapacity,
    compose_private,
    preview_context,
    private_drafts,
    take_prepared_requirements,
)
from core.v1.services.telemetry.observations import workflow_slots
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import LifecycleProvider, requirements_result
from utils.v1.enum import ArtifactClassification


class PrivateDraftWorkerTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.key = (uuid4(), uuid4(), uuid4())
        self.args = (*self.key, uuid4(), ArtifactClassification.INTERNAL)
        self.enterContext(
            patch.object(agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", None)
        )
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 4)
        )

    async def test_no_decision_lookup_or_commit_outside_eligible_worker(self):
        session = AsyncMock()
        self.assertIsNone(await preview_context(session, *self.args))
        with private_drafts.set(Mock()):
            for config, field, value in (
                (gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 2),
                (agent_run_config, "AIAE_AGENT_TOKEN_LIMIT", 1000),
                (
                    agent_run_config,
                    "AIAE_SMALL_BUDGET_VERSION_IDS",
                    frozenset({self.key[1]}),
                ),
            ):
                with self.subTest(field=field), patch.object(config, field, value):
                    self.assertIsNone(await preview_context(session, *self.args))
        session.execute.assert_not_awaited()
        session.commit.assert_not_awaited()

    async def test_only_revoked_private_calls_marked_before_approval(self):
        from core.v1.services.requirements.generation_service import (
            RequirementsGenerationService,
        )
        from core.v1.services.telemetry.observations import WorkflowObservations

        for approved in (False, True):
            package = SimpleNamespace(
                system_id=self.key[0],
                conversation_id=self.key[2],
                evidence=SimpleNamespace(system_version_id=self.key[1]),
                correlation_id=uuid4(),
                milestone=Mock(),
                approval=asyncio.Event(),
            )
            if approved:
                package.approval.set()
            journal = WorkflowObservations()
            journal.rows.extend(
                [
                    {"kind": "model_request", "input_tokens": 50, "background": True},
                    {"kind": "step"},
                ]
            )
            journal.persist = AsyncMock()
            with (
                patch(
                    "core.v1.services.telemetry.observations.WorkflowObservations",
                    return_value=journal,
                ),
                patch.object(
                    RequirementsGenerationService,
                    "_compose",
                    side_effect=asyncio.CancelledError,
                ),
                self.assertRaises(asyncio.CancelledError),
            ):
                await compose_private(
                    package,
                    slots=None,
                    database=SimpleNamespace(session=nullcontext),
                    provider_factory=nullcontext,
                    storage=MemoryArtifactStorage(),
                )
            journal.persist.assert_awaited_once()
            field = "preparation_cancelled_before_approval"
            self.assertEqual(field in journal.rows[0], not approved)
            self.assertEqual(journal.rows[0]["input_tokens"], 50)
            self.assertEqual(journal.rows[0]["speculation"], "discarded")
            self.assertNotIn("speculation", journal.rows[1])
            self.assertNotIn(field, journal.rows[1])

    async def test_two_workflow_lanes_share_private_work_without_inheriting_claim(self):
        calls, drafts, events = [], [], []
        owner = AsyncMock()
        owner.execute.return_value = []
        owner.commit.side_effect = lambda: events.append("release")
        journal = SimpleNamespace(
            scalars=AsyncMock(return_value=[]), add=Mock(), commit=AsyncMock()
        )

        @asynccontextmanager
        async def telemetry_session():
            events.append("journal")
            yield journal
            events.append("close")

        provider = LifecycleProvider([])
        generate = provider.generate

        async def track(request):
            events.append("model")
            expected_levels = (
                {gemini_config.GEMINI_REVIEW_THINKING_LEVEL, "medium", "high"}
                if request.response_schema.__name__ == "ArtifactQualityReview"
                else {"medium", "high"}
            )
            self.assertIn(request.thinking_level, expected_levels)
            calls.append(
                (
                    current_claim.get(),
                    private_drafts.get(),
                    pending_preparations.get(),
                    preparation_scope.get(),
                    workflow_slots.get(),
                )
            )
            return await generate(request)

        provider.generate = track

        @asynccontextmanager
        async def provider_factory():
            events.append("open")
            yield provider
            events.append("done")

        worker = AgentRunWorker(
            SimpleNamespace(session=telemetry_session),
            None,
            provider_factory,
            MemoryArtifactStorage(),
            worker_id="worker",
            lease_seconds=90,
            poll_seconds=0.1,
        )
        worker._signals = SimpleNamespace(listen=AsyncMock())
        offered = asyncio.Event()
        lanes = {}
        text = (
            "# Context Package\n\n## Scope\n\n"
            f"- **Supported:** Contact requires consent. [brief.md | {uuid4()}]\n"
        )

        async def run_lane(lane, *, chat_only):
            pool = private_drafts.get()
            lanes["chat" if chat_only else lane._worker_id] = pool, workflow_slots.get()
            if chat_only:
                return
            if lane is worker:
                with (
                    current_claim.set((uuid4(), lane._worker_id, 1)),
                    pending_preparations.set(PendingPreparations()),
                ):
                    preview = await preview_context(owner, *self.args)
                    provider.results.append(requirements_result(preview.artifact_id))
                    preview.offer(text)
                    preview.finish(text)
                    offered.set()
                return
            await offered.wait()
            evidence = pool.jobs[self.key].package.evidence
            drafts.append(
                await take_prepared_requirements(
                    self.key[0], self.key[2], evidence, "requirement_baseline"
                )
            )

        with (
            patch.object(agent_run_config, "AIAE_AGENT_WORKFLOW_LANES", 2),
            patch.object(AgentRunWorker, "_poll_lane", run_lane),
            patch.object(AgentRunWorker, "_poll_notifications", AsyncMock()),
        ):
            await asyncio.wait_for(worker.run_forever(), 5)

        self.assertEqual(lanes["chat"], (None, None))
        self.assertEqual(lanes["worker"], lanes["worker:1"])
        pool, shared = lanes["worker"]
        self.assertFalse(pool.jobs)
        self.assertIsNone(private_drafts.get())
        self.assertIsNone(workflow_slots.get())
        owner.execute.assert_not_awaited()
        owner.commit.assert_awaited_once()
        self.assertTrue(calls)
        for claim, inherited_pool, pending, scope, slots in calls:
            self.assertEqual((claim, inherited_pool, pending), (None, None, None))
            self.assertEqual(scope, "prepare_requirements")
            self.assertIsInstance(slots, SpareCapacity)
            self.assertIs(slots.shared, shared)
        self.assertEqual(
            events,
            ["release", "open", *(["model"] * len(calls)), "done", "journal", "close"],
        )
        self.assertEqual(len(drafts), 1)
        self.assertIsNotNone(drafts[0])
        self.assertEqual(drafts[0].output.requirements[0].requirement_id, "REQ-001")
        journal.commit.assert_awaited_once()
        self.assertEqual(journal.add.call_count, len(calls))
        for saved in journal.add.call_args_list:
            row = saved.args[0]
            self.assertEqual(row.run_type, "workflow_observation")
            self.assertEqual(row.agent_key, "requirements")
            self.assertEqual(row.system_id, self.key[0])
            self.assertEqual(row.system_version_id, self.key[1])
            self.assertEqual(row.correlation_id, self.args[3])
