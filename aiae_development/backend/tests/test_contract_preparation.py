"""Exercise private acceptance contract drafts across planning and Build."""

import asyncio
import json
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from config.v1.agent_run_config import agent_run_config
from config.v1.metiq_config import gemini_config
from core.v1.services.agents.runtime.contracts import AIMessage
from core.v1.services.agents.runtime.model_work import (
    PendingPreparations,
    pending_preparations,
)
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
