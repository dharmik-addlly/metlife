"""Regression tests for autonomous engine reliability, caching, and anti-loop fixes."""

from __future__ import annotations

import inspect
import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from google.genai import types
from pydantic import BaseModel

from core.v1.integrations.gemini.provider import GeminiAIProvider
from core.v1.services.agents.runtime.budget import Ledger
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.quality_review_models import (
    ReviewFinding,
    ScopedRepairReview,
)
from core.v1.services.agents.workflow.conversation_lock import ConversationExecutionLock
from core.v1.services.build.coding_agent import CodingProgress
from core.v1.services.build.coding_contracts import CodingObservation, CodingSession
from core.v1.services.build.outcome_review import open_repair_outcomes
from core.v1.services.build.profile_harness import _check_groups
from core.v1.services.build.schemas import (
    BuildProject,
    BuildReview,
    ProjectFile,
    TaskImplementation,
)
from core.v1.services.code_change import sandbox_pool
from core.v1.services.context.corpus_sections import write_receipt
from model.api.v1.code_change import CodeReviewAssessment, CodeReviewFinding
from tests.test_lifecycle_budget import FakeBudget


class _Reply(BaseModel):
    answer: str


class AutonomousEngineHardeningTests(unittest.IsolatedAsyncioTestCase):
    async def test_conversation_lock_sets_keepalives_and_terminates_on_close_error(
        self,
    ):
        connection = AsyncMock()
        connection.terminate = Mock()
        connection.fetchval.side_effect = [True, True]
        connection.close.side_effect = OSError("broken pipe")
        lock = ConversationExecutionLock(uuid4())
        with patch(
            "core.v1.services.agents.workflow.conversation_lock.asyncpg.connect",
            new=AsyncMock(return_value=connection),
        ) as connect:
            await lock.acquire()
            settings = connect.await_args.kwargs["server_settings"]
            self.assertEqual(settings["tcp_keepalives_idle"], "30")
            self.assertEqual(settings["tcp_keepalives_interval"], "10")
            self.assertEqual(settings["tcp_keepalives_count"], "3")
            self.assertIn("aiae.workspace_key", settings)
            await lock.release()
            connection.terminate.assert_called_once()

    async def test_conversation_lock_terminates_when_cancelled_during_unlock(self):
        import asyncio

        connection = AsyncMock()
        connection.terminate = Mock()
        connection.fetchval.side_effect = [True, asyncio.CancelledError()]
        lock = ConversationExecutionLock(uuid4())
        with patch(
            "core.v1.services.agents.workflow.conversation_lock.asyncpg.connect",
            new=AsyncMock(return_value=connection),
        ):
            await lock.acquire()
            with self.assertRaises(asyncio.CancelledError):
                await lock.release()
            connection.terminate.assert_called_once()

    async def test_budget_release_frees_slot_and_repeat_count(self):
        budget = FakeBudget()
        row = {"id": "c1", "recovery": False, "recovery_scope": "s", "input_hash": "h"}
        req = AIRequest("sys", (), (), _Reply, "m", "v1", "low")
        await budget.admit(row, "build_agent", req)
        await budget.release("c1")
        charge = budget.ledger.charges["c1"]
        self.assertTrue(charge.settled)
        self.assertEqual((charge.incoming, charge.outgoing), (0, 0))
        ledger = Ledger(started=0.0, authorized_extension=False)
        for i in range(4):
            key = f"r{i}"
            ledger.reserve(key, "build_agent", "s", "same", False, 10, 10, 0.0)
            ledger.charges[key].incoming = 0
            ledger.charges[key].outgoing = 0
            ledger.charges[key].settled = True
        # Zero-cost settled pre-dispatch failures must not trip unchanged-request cap.
        reused = ledger.reserve("r4", "build_agent", "s", "same", False, 10, 10, 0.0)
        self.assertEqual(reused.pool, "primary")

    def test_gemini_thought_parts_and_signatures_roundtrip(self):
        sig = b"\x01\x02sig"
        resp = types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    content=types.Content(
                        parts=[
                            types.Part(
                                text="step 1", thought=True, thought_signature=sig
                            ),
                            types.Part(text='{"answer":"ok"}'),
                        ]
                    )
                )
            ]
        )
        extracted = GeminiAIProvider._extract_reasoning_parts(resp)
        self.assertEqual(extracted, (("step 1", sig),))
        req = AIRequest(
            "sys",
            (
                AIMessage("user", "go"),
                AIMessage("assistant", "done", reasoning_parts=extracted),
            ),
            (),
            _Reply,
            "m",
            "v1",
            "low",
        )
        contents = GeminiAIProvider._build_contents(req)
        model_parts = contents[1].parts
        self.assertTrue(model_parts[0].thought)
        self.assertEqual(model_parts[0].thought_signature, sig)
        self.assertEqual(model_parts[0].text, "step 1")
        self.assertEqual(model_parts[1].text, "done")

    def test_repair_outcome_key_dedupes_severity_and_recommendation_edits(self):
        project = BuildProject(
            title="t",
            runtime_id="python-stdlib",
            tasks=[
                TaskImplementation(
                    task_id="TASK-001",
                    requirement_ids=["REQ-001"],
                    paths=["app.py"],
                    explanation="impl",
                )
            ],
            limitations=[],
            files=[ProjectFile(path="app.py", content="x = 1\n")],
        )
        f1 = CodeReviewFinding(
            severity="high",
            path="app.py",
            evidence="Missing auth check on POST /items",
            recommendation="Add guard",
        )
        f2 = CodeReviewFinding(
            severity="medium",
            path="app.py",
            evidence="Missing  auth check on POST /items",
            recommendation="Enforce role guard before write",
        )
        r1 = BuildReview(
            attempt=1,
            project_sha256="a" * 64,
            assessment=CodeReviewAssessment(
                summary="s", verdict="needs_attention", findings=[f1]
            ),
        )
        r2 = BuildReview(
            attempt=2,
            project_sha256="a" * 64,
            assessment=CodeReviewAssessment(
                summary="s", verdict="needs_attention", findings=[f2]
            ),
        )
        pending = open_repair_outcomes((r1, r2), project)
        self.assertEqual(len(pending), 1)

    def test_defect_anchors_ignore_severity_confidence_and_source_ids(self):
        a = ScopedRepairReview(
            coverage=[],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="/requirements/0",
                    issue="issue a",
                    evidence="Missing denial",
                    correction="fix",
                    severity="material",
                    confidence="high",
                    repair_source_ids=["id-1"],
                )
            ],
        )
        b = ScopedRepairReview(
            coverage=[],
            decision_checks=[],
            findings=[
                ReviewFinding(
                    item_key="REQ-001",
                    location="/requirements/0",
                    issue="issue b",
                    evidence="Missing  denial",
                    correction="other fix",
                    severity="minor",
                    confidence="medium",
                    repair_source_ids=["id-2"],
                )
            ],
        )
        self.assertEqual(a.defect_anchors(), b.defect_anchors())

    def test_evidence_reads_cannot_reset_stall_clock_forever(self):
        session = CodingSession()
        progress = CodingProgress(session)
        for i in range(6):
            obs = CodingObservation(
                sequence=i,
                source_sha256="s" * 64,
                decision="continue",
                latency_ms=1,
                observations_json=json.dumps(
                    {
                        "evidence_reads": [
                            {
                                "artifact_id": "a",
                                "section": "s",
                                "offset": i,
                                "text": f"page {i}",
                            }
                        ]
                    }
                ),
            )
            progress.observe(obs)
        # First 3 evidence-only pages reset stalled; remaining 3 must accumulate.
        self.assertEqual(progress.stalled, 3)

    def test_check_groups_batches_non_adjacent_static_checks_with_build_barrier(self):
        commands = [
            {"stage": "install", "cwd": "."},
            {"stage": "lint", "cwd": "."},
            {"stage": "lint", "cwd": "frontend"},
            {"stage": "build", "cwd": "frontend"},
            {"stage": "lint", "cwd": "backend"},
            {"stage": "test", "cwd": "."},
        ]
        # Post-build static checks stay after build; pre-build static checks batch.
        groups = list(_check_groups(commands, True))
        self.assertEqual([len(g) for g in groups], [1, 2, 1, 1, 1])

    async def test_sandbox_pool_caches_only_digest_pinned_images(self):
        digest = "sha256:" + "a" * 64
        sandbox_pool._IMAGE_CACHE.clear()
        mock_run = AsyncMock(return_value=(0, False, digest))
        with patch.object(sandbox_pool, "run_container", new=mock_run) as run:
            pinned = f"img@{digest}"
            self.assertEqual(await sandbox_pool.installed("ctx", pinned), digest)
            self.assertEqual(await sandbox_pool.installed("ctx", pinned), digest)
            self.assertEqual(run.await_count, 1)
            self.assertEqual(await sandbox_pool.installed("ctx", "img:latest"), digest)
            self.assertEqual(await sandbox_pool.installed("ctx", "img:latest"), digest)
            self.assertEqual(run.await_count, 3)

    async def test_write_receipt_writes_single_serialized_payload(self):
        saved = {}

        async def save(*, object_key, content, content_type):
            saved[object_key] = (await content.read(4096), content_type)

        storage = SimpleNamespace(save=save)
        await write_receipt(storage, "k.json", {"a": 1})
        raw, ctype = saved["k.json"]
        self.assertEqual(ctype, "application/json")
        self.assertEqual(json.loads(raw)["body"], {"a": 1})
        self.assertTrue(inspect.iscoroutinefunction(storage.save))
