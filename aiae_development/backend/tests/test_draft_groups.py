"""A failed parallel patch should not discard completed independent work."""

import asyncio
import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from core.v1.services.agents.runtime.contracts import AIRequest, request_digest
from core.v1.services.agents.runtime.draft_groups import repair_groups
from core.v1.services.delivery_stages.schemas import ArchitectureDesign
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import _agent_result
from tests.delivery_stage_results import architecture
from utils.v1.errors import ProviderUnavailableError


class RepairGroupsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.storage = MemoryArtifactStorage()
        self.provider = AsyncMock()
        self.requests = [
            AIRequest(label, (), (), ArchitectureDesign, "test", "v1", "low")
            for label in ("first", "second")
        ]

        async def generate(request):
            if request.system_instruction == "second":
                while not self.storage.values:
                    await asyncio.sleep(0)
                raise ProviderUnavailableError("provider_unavailable")
            return _agent_result(architecture(), "first")

        self.provider.generate.side_effect = generate
        with self.assertRaises(ProviderUnavailableError):
            await asyncio.wait_for(
                repair_groups(self.provider, self.requests, self.storage, "project"), 2
            )
        self.assertEqual(len(self.storage.values), 1)
        self.provider.generate.reset_mock()
        self.provider.generate.side_effect = None
        self.provider.generate.return_value = _agent_result(architecture(), "new")

    async def test_only_interrupted_work_restarts_and_checkpoints_are_consumed(self):
        results = await repair_groups(
            self.provider, self.requests, self.storage, "project"
        )
        self.provider.generate.assert_awaited_once_with(self.requests[1])
        self.assertEqual(results[0].output, architecture())
        self.assertEqual(results[0].input_token_count, 0)
        self.assertEqual(results[0].provider, "saved-draft")
        self.assertEqual(self.storage.values, {})
        await repair_groups(self.provider, self.requests, self.storage, "project")
        self.assertEqual(self.provider.generate.await_count, 3)

    async def test_changed_request_or_scope_cannot_reuse_another_patch(self):
        first = self.requests[0]
        for scope, request in (
            ("other-project", first),
            ("project", replace(first, prompt_version="v2")),
            ("project", replace(first, recovery_task="other-task")),
            (None, first),
        ):
            self.provider.generate.reset_mock()
            await repair_groups(self.provider, [request], self.storage, scope)
            self.provider.generate.assert_awaited_once_with(request)

    async def test_corruption_retries_only_affected_work(self):
        self.storage.values[next(iter(self.storage.values))] = (
            b'{"output":{},"hash":"bad"}'
        )
        await repair_groups(self.provider, self.requests, self.storage, "project")
        self.assertEqual(self.provider.generate.await_count, 2)

    async def test_completed_patch_cleanup_overlaps_and_drains(self):
        active = peak = 0
        delete = self.storage.delete

        async def delayed_delete(key):
            nonlocal active, peak
            active += 1
            peak = max(active, peak)
            try:
                await asyncio.sleep(0)
                await delete(key)
            finally:
                active -= 1

        self.storage.delete = delayed_delete
        await repair_groups(self.provider, self.requests, self.storage, "project")
        self.assertEqual((peak, active), (2, 0))
        self.assertEqual(self.storage.values, {})

    async def test_duplicate_waves_preserve_charge_and_mutation_isolation(self):
        request = self.requests[1]
        prior = self.storage.values.copy()
        results = await repair_groups(
            self.provider, [request] * 48, self.storage, "fresh"
        )
        self.provider.generate.assert_awaited_once()
        self.assertEqual(len({id(r.output) for r in results}), 48)
        self.assertEqual(
            sum(r.input_token_count for r in results), results[0].input_token_count
        )
        self.assertEqual(self.storage.values, prior)

    async def test_execution_policy_keeps_separate_recovery_outputs(self):
        request = self.requests[1]
        await repair_groups(
            self.provider,
            [
                request,
                replace(request, recovery=True),
                replace(request, timeout_seconds=20),
                replace(request, recovery_task="task"),
            ],
            self.storage,
            "fresh",
        )
        self.assertEqual(self.provider.generate.await_count, 4)

    async def test_fixture_scopes_cannot_share_running_or_persisted_work(self):
        request = self.requests[1]
        first = replace(request, fixture_case_ids=("TC-001",))
        second = replace(request, fixture_case_ids=("TC-002",))
        requests = [request, first, second, first]
        self.assertEqual(len({r.work_key() for r in requests}), 3)
        self.assertEqual(len({request_digest(r, self.provider) for r in requests}), 3)
        await repair_groups(self.provider, requests, self.storage, "fresh")
        self.assertEqual(self.provider.generate.await_count, 3)
