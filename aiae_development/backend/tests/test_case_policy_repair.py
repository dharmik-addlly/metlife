"""Exercise locally detected case defects before independent baseline review."""

import unittest
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from core.v1.services.agents.runtime.contracts import AIRequest, AISource
from core.v1.services.agents.runtime.schemas import (
    TestCaseBaselineOutput,
    TestCaseRevisionOutput,
)
from core.v1.services.requirements.generation_service import _apply_case_policy
from tests.agent_stream_fakes import MemoryArtifactStorage
from tests.agent_stream_results import (
    LifecycleProvider,
    _agent_result,
    test_cases_result,
)
from utils.v1.errors import ProviderUnavailableError


class CasePolicyRepairTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        """Keep a complete baseline, a single faulty owner check and its correction."""
        self.draft = test_cases_result()
        self.cases = self.draft.output.cases
        self.fault = self.cases[6]
        self.fault.title = "Prevent editing another user's record"
        self.fault.steps = ["Update User B's record title as User A."]
        self.correct = self.fault.model_copy(
            update={
                "steps": [
                    *self.fault.steps,
                    "Change the status of User B's record as User A.",
                    "Confirm the status is unchanged as User B.",
                ]
            }
        )
        self.source = AISource(
            uuid4(),
            "Stories",
            "requirement_baseline",
            "text/markdown",
            "## REQ-001 · Record management\n"
            "Users can manage only records belonging to their own account.\n"
            "An owner can change its status or update its title.\n",
        )
        self.request = AIRequest(
            "Create tests",
            (),
            (self.source,),
            TestCaseBaselineOutput,
            "fixture",
            "v1",
            "medium",
        )
        self.storage = MemoryArtifactStorage()
        self.provider = LifecycleProvider(
            [_agent_result(TestCaseBaselineOutput(cases=[self.correct]), "p")]
        )
        self.scenarios = {key for case in self.cases for key in case.scenario_ids}

    async def apply(self, *, prior=None, checking_prior=False):
        """Run the policy stage with the normal scoped writer and memory checkpoints."""
        return await _apply_case_policy(
            self.provider,
            self.draft,
            prior or {},
            0,
            checking_prior,
            self.request,
            (),
            None,
            self.storage,
            "fixture",
            SimpleNamespace(source=self.source),
            self.scenarios,
        )

    async def test_corrects_only_the_flagged_case_and_reuses_the_repair(self):
        candidate, result = await self.apply()
        self.assertEqual(candidate, result.output)
        self.assertEqual(candidate.cases[6], self.correct)
        self.assertEqual(candidate.cases[:6], self.cases[:6])
        self.assertEqual(candidate.cases[7:], self.cases[7:])
        self.assertEqual(result.input_token_count, 24)
        self.assertEqual(len(self.provider.requests), 1)
        message = self.provider.requests[0].messages[-1].text
        self.assertIn(self.fault.case_id, message)
        self.assertNotIn(self.cases[0].case_id, message)
        repeated, _ = await self.apply()
        self.assertEqual(repeated, candidate)
        self.assertEqual(len(self.provider.requests), 1)

    async def test_revision_keeps_only_the_edited_row_in_its_delta(self):
        prior = {case.case_id: case for case in self.cases}
        prior[self.fault.case_id] = self.fault.model_copy(update={"title": "Old title"})
        self.draft = replace(
            self.draft,
            output=TestCaseRevisionOutput(cases=[self.fault], retirements=[]),
        )
        candidate, result = await self.apply(prior=prior)
        self.assertEqual(candidate.cases[6], self.correct)
        self.assertEqual(result.output.cases, [self.correct])
        self.assertEqual(result.output.retirements, [])

    async def test_saved_or_unbound_defects_do_not_trigger_writes(self):
        with self.assertRaises(ProviderUnavailableError):
            await self.apply(checking_prior=True)
        prior = {case.case_id: case for case in self.cases}
        with self.assertRaises(ProviderUnavailableError):
            await self.apply(prior=prior)
        self.scenarios.add("REQ-001-SC-05")
        with self.assertRaises(ProviderUnavailableError):
            await self.apply()
        self.assertEqual(self.provider.requests, [])

    async def test_still_invalid_repair_fails_without_a_second_policy_pass_request(
        self,
    ):
        bad = self.fault.model_copy(update={"title": "Another user's record"})
        self.provider = LifecycleProvider(
            [_agent_result(TestCaseBaselineOutput(cases=[bad]), "bad")]
        )
        with self.assertRaises(ProviderUnavailableError) as error:
            await self.apply()
        self.assertIn("status changes", error.exception.detail)
        self.assertEqual(len(self.provider.requests), 1)
