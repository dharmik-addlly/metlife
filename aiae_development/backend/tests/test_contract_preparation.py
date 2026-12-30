"""Exercise private acceptance contract drafts across planning and Build."""

import asyncio
import json
import re
import tempfile
import unittest
from contextlib import asynccontextmanager, nullcontext
from dataclasses import replace
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.claim import current_claim
from core.v1.services.agents.runtime.contract_work import ContractWorkers
from core.v1.services.agents.runtime.contracts import AIMessage, AIRequest
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
)
from core.v1.services.agents.runtime.preparation import ModelSlots, SpareCapacity
from core.v1.services.build.contract_preparation import prepare_build_contract
from core.v1.services.build.runtime_selection import initial_request
from core.v1.services.build.schemas import VerificationSuite
from core.v1.services.build.verification_generation import (
    VerificationContract,
    draft_verification,
)
from core.v1.services.planning.generation import draft_with_verification
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.build_fixture import build_evidence
from tests.native_build_fixture import native_profile

BUILD = "core.v1.services.build.contract_preparation"
QA = "core.v1.services.build.verification_generation"


class ContractPreparationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.profile = native_profile("python")
        self.profile.allow_project_commands = False
        self.profile.verification_batch_size = 2
        self.cases = {f"TC-{i:03d}": "REQ-001: Case" for i in range(1, 5)}
        evidence = build_evidence(cases=self.cases)
        self.approved = replace(
            evidence,
            additional=tuple(
                replace(
                    row,
                    source=replace(
                        row.source,
                        content=json.dumps({"build_profile_id": self.profile.id}),
                    ),
                )
                if row.source.category == "architecture_design"
                else row
                for row in evidence.additional
            ),
        )
        self.planning = replace(self.approved, additional=self.approved.additional[:-1])
        self.assertEqual(
            self.approved.additional[-1].source.category, "implementation_plan"
        )
        self.provider = SimpleNamespace(generate=AsyncMock(side_effect=self.generate))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 3)
        )
        self.enterContext(
            patch.object(agent_run_config, "AIAE_PREPARE_BUILD_CONTRACT", True)
        )
        self.enterContext(
            patch(
                f"{BUILD}.BuildConfig",
                return_value=SimpleNamespace(
                    AIAE_BUILD_ENABLED=True,
                    AIAE_BUILD_PROFILES=[self.profile],
                    AIAE_BUILD_ROOT=self.root,
                ),
            )
        )
        self.enterContext(patch(f"{BUILD}._installed", return_value="sha256:one"))
        self.review = self.enterContext(
            patch(f"{QA}.review_artifact", new_callable=AsyncMock)
        )
        self.check_suite = self.enterContext(
            patch(f"{QA}.check_verification", new_callable=AsyncMock)
        )
        self.ready = asyncio.Event()

    async def generate(self, request):
        if issubclass(request.response_schema, VerificationContract):
            return _agent_result(
                request.response_schema(
                    contract="Fixed API",
                    interfaces="Read tasks",
                    configuration="No external configuration",
                    storage="Stateless",
                    test_lifecycle="Isolated startup and cleanup",
                ),
                "c",
            )
        self.assertIs(request.response_schema, VerificationSuite)
        selected = re.findall(r"TC-\d{3}", request.messages[-1].text)
        return _agent_result(
            VerificationSuite(
                contract="Fixed API",
                files=[
                    dict(
                        path="test_api.py",
                        content="def test_api():\n    assert status == 200\n",
                    )
                ],
                cases=[
                    dict(
                        test_id=key,
                        requirement_ids=["REQ-001"],
                        test_name=f"test_{key}",
                    )
                    for key in selected
                ],
            ),
            "s",
        )

    async def plan(self):
        async def drafting(*args, **kwargs):
            await asyncio.wait_for(self.ready.wait(), 2)
            return _agent_result("plan", "p")

        def progress(event):
            if event["step"] == "prepare_build_contract":
                self.ready.set()

        with patch(
            "core.v1.services.planning.generation.draft_implementation_plan", drafting
        ):
            return await draft_with_verification(
                self.provider,
                self.planning,
                progress,
                storage=MemoryArtifactStorage(),
                source_documents=(),
            )

    async def build(self, evidence=None, image="sha256:one"):
        request = initial_request(evidence or self.approved)
        from core.v1.services.agents.prompts import AgentPromptName, load_agent_prompt
        from core.v1.services.build.prompt_context import runtime_instruction

        request = replace(
            request,
            system_instruction=runtime_instruction(self.profile)
            + "\n\n"
            + load_agent_prompt(AgentPromptName.BUILD_VERIFICATION),
        )
        return await draft_verification(
            self.provider,
            request,
            set(self.cases),
            {"REQ-001"},
            self.profile,
            cache_root=self.root / "verification-cache",
            image_id=image,
        )

    async def test_planning_and_build_share_an_inflight_contract(self):
        for build_first in (False, True):
            with self.subTest(build_first=build_first):
                image = f"sha256:build-first-{build_first}"
                entered, release = asyncio.Event(), asyncio.Event()

                async def generate(request, entered=entered, release=release):
                    if issubclass(request.response_schema, VerificationContract):
                        entered.set()
                        await release.wait()
                    return await self.generate(request)

                self.provider.generate.reset_mock()
                self.review.reset_mock()
                self.provider.generate.side_effect = generate
                with patch(f"{BUILD}._installed", return_value=image):
                    planning = prepare_build_contract(self.provider, self.planning)
                    build = self.build(image=image)
                    first, second = (
                        (build, planning) if build_first else (planning, build)
                    )
                    async with asyncio.TaskGroup() as tasks:
                        tasks.create_task(first)
                        await asyncio.wait_for(entered.wait(), timeout=2)
                        tasks.create_task(second)
                        await asyncio.sleep(0)
                        release.set()
                self.assertEqual(self.provider.generate.await_count, 3)
                self.assertEqual(self.review.await_count, 1)

    async def test_build_reuses_only_contract_and_still_reviews_both_batches(self):
        result = await self.plan()
        self.assertEqual(result.input_token_count, 24)
        self.assertEqual(self.provider.generate.await_count, 1)
        self.assertEqual(self.check_suite.await_count, 0)
        suite = await self.build()
        self.assertEqual(self.provider.generate.await_count, 3)
        self.assertEqual(self.review.await_count, 1)
        self.assertEqual(self.check_suite.await_count, 3)
        self.assertEqual({row.test_id for row in suite.cases}, set(self.cases))

    async def test_interruption_reuses_draft_and_repeats_unfinished_review(self):
        async def interrupted(*args, **kwargs):
            self.ready.set()
            await asyncio.Future()

        self.review.side_effect = interrupted
        await self.plan()
        self.review.side_effect = None
        await self.build()
        self.assertEqual(self.provider.generate.await_count, 3)
        self.assertEqual(self.review.await_count, 2)

    async def test_build_resumes_review_after_background_owner_is_cancelled(self):
        async def review(*args, **kwargs):
            if self.review.await_count == 1:
                self.ready.set()
                await asyncio.Future()

        self.review.side_effect = review
        async with asyncio.TaskGroup() as tasks:
            planning = tasks.create_task(
                prepare_build_contract(self.provider, self.planning)
            )
            await asyncio.wait_for(self.ready.wait(), timeout=2)
            build = tasks.create_task(self.build())
            await asyncio.sleep(0)
            planning.cancel()
            suite = await asyncio.wait_for(build, timeout=2)
        self.assertEqual({row.test_id for row in suite.cases}, set(self.cases))
        self.assertEqual(self.provider.generate.await_count, 3)
        self.assertEqual(self.review.await_count, 2)

    async def test_worker_finishes_admitted_review_without_replaying_on_build(self):
        pending = PendingPreparations()
        release = asyncio.Event()

        async def review(*args, **kwargs):
            self.ready.set()
            await release.wait()

        self.review.side_effect = review
        with pending_preparations.set(pending):
            result = await self.plan()
            self.assertEqual(result.output, "plan")
            self.assertFalse(pending.tasks["prepare_build_contract"].done())
            release.set()
            await pending.drain(completed=True)
        await self.build()
        self.assertEqual(self.review.await_count, 1)
        self.assertEqual(self.provider.generate.await_count, 3)
        self.assertEqual(self.check_suite.await_count, 3)

    async def test_changed_decisions_and_image_require_fresh_contracts(self):
        await self.plan()
        await self.build(
            replace(
                self.approved, decision_messages=(AIMessage("user", "New decision"),)
            )
        )
        await self.build(image="sha256:two")
        self.assertEqual(self.review.await_count, 3)

    async def test_background_failure_and_single_slot_leave_planning_available(self):
        async def fail(*args, **kwargs):
            self.ready.set()
            raise RuntimeError("private detail")

        with (
            patch("core.v1.services.build.prepare_build_contract", fail),
            self.assertLogs("core.v1.services.planning.generation", "WARNING") as logs,
        ):
            result = await self.plan()
        self.assertEqual(result.output, "plan")
        self.assertNotIn("private detail", str(logs.output))
        self.provider.generate.reset_mock()
        with patch.object(gemini_config, "GEMINI_EVIDENCE_MAX_CONCURRENCY", 1):
            await self.plan()
        self.provider.generate.assert_not_awaited()

    async def test_worker_releases_plan_and_meters_only_admitted_verification(self):
        release, closed = asyncio.Event(), asyncio.Event()
        captured = []
        system, correlation = uuid4(), uuid4()
        session = object()
        database = SimpleNamespace(session=lambda: nullcontext(session))
        configure = Mock()

        async def model(request):
            self.assertIsNone(current_claim.get())
            self.ready.set()
            await release.wait()
            return await self.generate(request)

        private = SimpleNamespace(generate=AsyncMock(side_effect=model))

        @asynccontextmanager
        async def factory():
            try:
                yield private
            finally:
                closed.set()

        async def verify(provider, evidence):
            request = AIRequest(
                "Fixed", (), (), VerificationContract, "test", "v1", "low"
            )
            await provider.generate(request)
            # The first call crossed the gate. A later reviewer belongs to Build.
            await provider.generate(replace(request, system_instruction="Review"))

        async def persist(journal, db_session, system_id, version_id, correlation_id):
            self.assertIs(db_session, session)
            self.assertEqual(
                (system_id, version_id, correlation_id),
                (system, self.planning.system_version_id, correlation),
            )
            captured.extend(journal.rows)

        with (
            patch("core.v1.services.build.prepare_build_contract", verify),
            patch(
                "core.v1.services.telemetry.observations.WorkflowObservations.persist",
                persist,
            ),
            current_claim.set((uuid4(), "test", 1)),
        ):
            async with asyncio.TaskGroup() as group:
                sponsor = ContractWorkers(
                    group, SpareCapacity(ModelSlots(3), 3), database, factory
                )
                pending = PendingPreparations(
                    partial(
                        sponsor.start, system, correlation, configure_provider=configure
                    )
                )
                with pending_preparations.set(pending):
                    result = await self.plan()
                    self.assertEqual(result.output, "plan")
                    task = pending.tasks["prepare_build_contract"]
                    pending.release_planning()
                    await pending.drain(completed=True)
                    self.assertFalse(task.done())
                    self.assertFalse(closed.is_set())
                release.set()
        self.assertTrue(closed.is_set())
        configure.assert_called_once_with(private)
        private.generate.assert_awaited_once()
        self.provider.generate.assert_not_awaited()
        [row] = captured
        self.assertEqual(
            (row["execution_stage"], row["consuming_stage"], row["status"]),
            ("planning", "build", "completed"),
        )
        self.assertTrue(row["background"])

    async def test_preparation_cancelled_on_foreground_failure_or_expired_grace(self):
        async def verify(provider, evidence):
            self.ready.set()
            await asyncio.Future()

        with patch("core.v1.services.build.prepare_build_contract", verify):
            for completed in (False, True):
                with self.subTest(completed=completed):
                    self.ready.clear()
                    async with asyncio.TaskGroup() as group:
                        sponsor = ContractWorkers(
                            group,
                            SpareCapacity(ModelSlots(3), 3),
                            None,
                            lambda: nullcontext(self.provider),
                        )
                        pending = PendingPreparations(
                            partial(sponsor.start, uuid4(), uuid4())
                        )
                        pending.grace_seconds = 0
                        with pending_preparations.set(pending):
                            await self.plan()
                            task = pending.tasks["prepare_build_contract"]
                            if completed:
                                pending.release_planning()
                            await pending.drain(completed=completed)
                    self.assertTrue(task.cancelled())
